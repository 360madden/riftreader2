using System.Globalization;
using System.Text.Json.Serialization;

namespace RiftReader2.Live.Control;

/// <summary>
/// One foreground movement pulse owned by a supervised process. All vetoes
/// latch. A release never waits for the owner, STOP file or native reader.
/// Windows last-input ticks are interference checks, not proof of origin.
/// </summary>
internal sealed class MoveKeyInterlock(
    MoveKeyInterlock.Pins pins, DesktopTarget target, string key, PlayerActionObservation sample,
    Func<bool> ownerAlive, Func<bool> stopRequested,
    Func<int?, string[]> pressed, Func<uint> inputTick, Func<DateTimeOffset> utcNow,
    Func<bool>? traceFailed = null, MoveKeyPositionCheck? position = null)
{
    internal sealed record Pins(string StopFile, uint ExpectedInputTick, int OwnerPid,
        long OwnerStartTicks, ulong PlayerKey, long MaximumHealth,
        MoveKeyPositionCheck.Point? ExpectedPosition = null);

    internal sealed record Receipt(string Status, string? Reason, bool StopRequested,
        bool ExternalInput, uint ExpectedInputTick, uint? DownInputTick, uint? UpInputTick,
        DateTimeOffset? UpSampledAtUtc, uint? LastInputTick, DateTimeOffset SampledAtUtc,
        string PlayerKey, string SelectedTargetKey, long Health, long MaximumHealth, bool Combat,
        int OwnerPid, long OwnerStartTicks, string StopFile, string[]? DesktopInputsDown,
        string WindowHandle, string ExecutablePath,
        [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
        MoveKeyPositionCheck? PositionCheck = null)
    {
        public string Schema => "rr2.move-key-interlock/1";
    }

    internal static Pins? Parse(Dictionary<string, string> values)
    {
        if (values.Count == 0) return null;
        ulong Number(string name, ulong limit, bool zero = false) =>
            values.TryGetValue(name, out var raw)
            && ulong.TryParse(raw, NumberStyles.None, CultureInfo.InvariantCulture, out var number)
            && number <= limit && (number > 0 || zero)
                ? number : throw new InvalidDataException("Missing or invalid " + name);
        if (!values.TryGetValue("--interlock-stop-file", out var stop)
            || !Path.IsPathFullyQualified(stop) || stop.StartsWith(@"\\", StringComparison.Ordinal)
            || stop.StartsWith("//", StringComparison.Ordinal) || stop.AsSpan(2).Contains(':')
            || string.IsNullOrWhiteSpace(Path.GetFileName(stop)) || stop.EndsWith('.') || stop.EndsWith(' '))
            throw new InvalidDataException("A local absolute --interlock-stop-file is required.");
        return new(Path.GetFullPath(stop), (uint)Number("--expect-input-tick", uint.MaxValue, true),
            (int)Number("--owner-pid", int.MaxValue), (long)Number("--owner-start-ticks",
                (ulong)DateTime.MaxValue.Ticks), Number("--expect-player-key", ulong.MaxValue),
            (long)Number("--max-health", int.MaxValue),
            values.TryGetValue("--expect-xyz", out var point) ? MoveKeyPositionCheck.Point.Parse(point) : null);
    }

    internal static void Validate(MoveKeyCommand.Options options, string sha)
    {
        if (options.Interlock is not Pins requested) return;
        var turn = options.Keys is ["a" or "d"] && !options.MeasureXyz && !options.TraceXyz;
        var walk = options.Keys is ["w"] && options.MeasureXyz && options.TraceXyz;
        if (!CurrentBuildPlayerLookup.Is1182(sha) || !CurrentBuildPlayerLookup.Is1182(options.ExpectedSha256)
            || options.ExpectedHwnd is not > 0 || options.ExpectedStartTicks is not > 0
            || options.Pid == requested.OwnerPid || options.HoldMilliseconds is < 20 or > 150
            || !options.Execute || !options.Json || options.Focus || options.InspectOnly
            || options.FocusOnly || options.ReleaseOnly || options.MeasureActorPose || !(turn || walk))
            throw new InvalidDataException("Interlock requires a pinned foreground 1182 A/D or traced W pulse, 20..150 ms.");
    }

    internal static bool IsStopped(string stop)
    {
        var directory = Path.GetDirectoryName(stop);
        if (!Directory.Exists(directory))
            throw new IOException("Interlock STOP directory unavailable.");
        // The guarded owner can revoke everything even before it publishes
        // motion.stop. A motion-only hazard must still leave defense available.
        return Present(stop) || (string.Equals(Path.GetFileName(stop), "motion.stop", StringComparison.OrdinalIgnoreCase)
            && Present(Path.Combine(directory, "owner.stop")));

        static bool Present(string path)
        {
            try { _ = File.GetAttributes(path); return true; }
            catch (FileNotFoundException) { return false; }
        }
    }

    private enum Phase { Before, Held, Releasing, Released }
    private volatile Phase phase;
    private string? reason;
    private volatile bool stopped, external;
    private uint? down, up, last;
    private DateTimeOffset? released;
    private string[]? inputs;

    // A simultaneous failure must never look like a safe handoff caused only by STOP.
    private void Reject(string code)
    {
        Interlocked.CompareExchange(ref reason, code, null);
        if (code != "stop-requested") Interlocked.CompareExchange(ref reason, code, "stop-requested");
    }

    private void Interference(string code)
    {
        external = true;
        Reject(code);
    }

    // Called by the bounded executor before, throughout and after the hold.
    // The watchdog can release between any two observations. Never serialize
    // it behind a filesystem probe or interpret our own up as external input.
    internal bool Current(bool foreground)
    {
        try
        {
            if (!foreground) Reject("window-or-foreground-lost");
            if (!ownerAlive()) Reject("owner-lost");
            if (stopRequested()) { stopped = true; Reject("stop-requested"); }
            var state = phase;
            if (state != Phase.Releasing)
            {
                var held = pressed(state == Phase.Held ? char.ToUpperInvariant(key[0]) : null);
                var tick = inputTick();
                if (state == phase)
                {
                    inputs = held;
                    last = tick;
                    if (held.Length != 0) Interference("external-input-held");
                    var expected = state switch
                    {
                        Phase.Before => pins.ExpectedInputTick,
                        Phase.Held => down,
                        _ => up
                    };
                    if (tick != expected) Interference("last-input-changed");
                }
            }
            if (traceFailed?.Invoke() == true) Reject("xyz-trace-failed");
        }
        catch (Exception) { Reject("interlock-probe-failed"); }
        return reason is null;
    }

    internal void BeforeDown(string requestedKey, bool foreground)
    {
        Current(foreground);
        var now = utcNow();
        var age = now - sample.SampledAtUtc;
        if (pins.ExpectedPosition is not null || position is not null)
        {
            if (position is null || !position.Current(pins, target, sample, now) || !position.Matches)
                Reject("position-or-age-mismatch");
        }
        if (phase != Phase.Before || requestedKey != key || age < TimeSpan.Zero
            || age > TimeSpan.FromMilliseconds(250) || sample.Combat || sample.TargetKey != 0
            || sample.PlayerKey != pins.PlayerKey || sample.Health != pins.MaximumHealth
            || sample.MaximumHealth != pins.MaximumHealth)
            Reject("idle-player-or-age-mismatch");
        if (reason is not null) throw new InvalidOperationException(reason);
    }

    internal void AfterDown()
    {
        try
        {
            down = inputTick();
            if (down == pins.ExpectedInputTick) Reject("keydown-tick-unconfirmed");
        }
        catch (Exception) { Reject("keydown-tick-unavailable"); }
        finally { phase = Phase.Held; }
    }

    internal void BeforeUp()
    {
        phase = Phase.Releasing;
        try { if (inputTick() != down) Interference("input-before-release"); }
        catch (Exception) { Reject("pre-release-tick-unavailable"); }
    }

    internal void AfterUp()
    {
        try
        {
            up = inputTick();
            released = utcNow();
            if (down is null || up == down || up == pins.ExpectedInputTick
                || unchecked(up.Value - down.Value) > int.MaxValue || released <= sample.SampledAtUtc)
                Reject("keyup-tick-unconfirmed");
        }
        catch (Exception) { Reject("release-tick-unavailable"); }
        finally { phase = Phase.Released; }
    }

    internal Receipt Finish(bool completed, bool foreground)
    {
        inputs = null;
        last = null;
        Current(foreground);
        if (!completed || phase != Phase.Released || down is null || up is null || released is null
            || last != up || inputs is not { Length: 0 })
            Interlocked.CompareExchange(ref reason, "pulse-unconfirmed", null);
        return new(reason is null ? "completed" : "halted", reason, stopped, external,
            pins.ExpectedInputTick, down, up, released, last, sample.SampledAtUtc,
            sample.PlayerKey.ToString(CultureInfo.InvariantCulture),
            sample.TargetKey.ToString(CultureInfo.InvariantCulture), sample.Health, sample.MaximumHealth,
            sample.Combat, pins.OwnerPid, pins.OwnerStartTicks, pins.StopFile, inputs,
            target.WindowHandle, target.ExecutablePath, position);
    }

    // No executor call or key-down attempt has taken place at this point.
    internal static object BlockedByStop(MoveKeyCommand.Options options, DesktopTarget ready,
        uint tick, string[] held, DateTimeOffset checkedAtUtc) =>
        Withheld(options, ready, tick, held, checkedAtUtc, true, null);

    internal static object Withheld(MoveKeyCommand.Options options, DesktopTarget ready,
        uint tick, string[] held, DateTimeOffset checkedAtUtc, bool stopped, PlayerActionObservation? changed,
        MoveKeyPositionCheck? drift = null)
    {
        var pins = options.Interlock!;
        if (!ready.IsForeground || tick != pins.ExpectedInputTick || held.Length != 0
            || !stopped && changed is null)
            throw new InvalidOperationException("Intervention before movement admission.");
        if (drift is not null && (stopped || changed is null || drift.Matches
            || !drift.Current(pins, ready, changed, checkedAtUtc)))
            throw new InvalidDataException("Invalid position veto.");
        if (changed is not null && (changed.PlayerKey != pins.PlayerKey || changed.TargetKey != 0
            || changed.MaximumHealth != pins.MaximumHealth || changed.Health <= 0
            || changed.Health > pins.MaximumHealth
            || (!changed.Combat && changed.Health == pins.MaximumHealth) != (drift is not null)
            || changed.SampledAtUtc.UtcTicks <= Math.Max(ready.ProcessStartUtcTicks, pins.OwnerStartTicks)
            || changed.SampledAtUtc > checkedAtUtc
            || checkedAtUtc - changed.SampledAtUtc > TimeSpan.FromMilliseconds(250)))
            throw new InvalidDataException("Invalid idle-change observation.");
        var gate = new Dictionary<string, object>
        {
            ["schema"] = "rr2.move-key-interlock/1",
            ["status"] = "halted",
            ["reason"] = stopped ? "stop-requested" : drift is not null ? "position-changed" : "player-idle-changed",
            ["stopRequested"] = stopped,
            ["externalInput"] = false,
            ["expectedInputTick"] = pins.ExpectedInputTick,
            ["lastInputTick"] = tick,
            ["checkedAtUtc"] = checkedAtUtc,
            ["expectedPlayerKey"] = pins.PlayerKey.ToString(CultureInfo.InvariantCulture),
            ["expectedMaximumHealth"] = pins.MaximumHealth,
            ["ownerPid"] = pins.OwnerPid,
            ["ownerStartTicks"] = pins.OwnerStartTicks,
            ["stopFile"] = pins.StopFile,
            ["desktopInputsDown"] = held,
            ["windowHandle"] = ready.WindowHandle,
            ["executablePath"] = ready.ExecutablePath
        };
        if (drift is not null) gate["positionCheck"] = drift;
        if (!stopped && changed is not null)
            gate[drift is null ? "idleChange" : "idle"] = new
            {
                playerKey = changed.PlayerKey.ToString(CultureInfo.InvariantCulture),
                selectedTargetKey = changed.TargetKey.ToString(CultureInfo.InvariantCulture),
                changed.Health,
                changed.MaximumHealth,
                changed.Combat,
                changed.SampledAtUtc
            };
        return new
        {
            status = "blocked",
            reason = stopped ? "interlock-stop-before-admission"
                : drift is not null ? "interlock-position-changed-before-admission"
                : "interlock-idle-changed-before-admission",
            inputSent = false,
            machine = ready.MachineName,
            ready.ProcessId,
            ready.ProcessStartUtcTicks,
            ready.ExecutableSha256,
            options.Keys,
            options.HoldMilliseconds,
            options.XyzSettleMilliseconds,
            windowsInputAttempted = false,
            windowsInputInserted = false,
            keyDownAttempts = 0,
            keyDownInsertions = 0,
            keySendEvents = Array.Empty<object>(),
            keyReleaseFallbacks = Array.Empty<object>(),
            interlock = gate
        };
    }
}
