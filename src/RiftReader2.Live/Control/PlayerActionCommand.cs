using System.Globalization;

using RiftReader2.Application;

namespace RiftReader2.Live.Control;

internal static class PlayerActionCommand
{
    internal sealed record Options(TargetCycleCommand.Options Pins, string Operation,
        long MaximumHealth, string? Nonce, long ReviewTicks, uint InputTick, long? AttackTicks)
    {
        public bool Defending => Operation == "defend-4";
        public bool Drafting => Operation is "reload-draft" or "bind-draft";
    }

    internal static string Draft(string? nonce)
    {
        if (nonce is null) return "/reloadui";
        if (nonce.Length != 32 || !nonce.All(c => c is >= '0' and <= '9' or >= 'a' and <= 'f'))
            throw new InvalidDataException("Expected a 32-character lowercase hexadecimal session ID.");
        return "/rr2surv bind " + nonce;
    }

    internal static Options Parse(string[] args)
    {
        List<string> common = [];
        Dictionary<string, string> values = new(StringComparer.Ordinal);
        for (var i = 0; i < args.Length; ++i)
        {
            var name = args[i];
            if (name is "--operation" or "--max-health" or "--nonce" or "--review-ticks"
                or "--expect-input-tick" or "--attack-ticks")
            {
                if (++i >= args.Length || args[i].StartsWith("--", StringComparison.Ordinal)
                    || !values.TryAdd(name, args[i]))
                    throw new InvalidDataException("Repeated or incomplete " + name);
            }
            else common.Add(name);
        }
        long Number(string name, bool zero = false) =>
            values.TryGetValue(name, out var raw)
            && long.TryParse(raw, NumberStyles.None, CultureInfo.InvariantCulture, out var result)
            && (result > 0 || zero) ? result : throw new InvalidDataException("Invalid or missing " + name);
        var pins = TargetCycleCommand.Parse([.. common]);
        if (!CurrentBuildPlayerLookup.Is1182(pins.Sha) || !pins.OldTarget.HasValue)
            throw new InvalidDataException("Build 1182 and explicit previous selection required.");
        var op = values.GetValueOrDefault("--operation");
        if (op is not ("open-chat" or "reload-draft" or "bind-draft" or "confirm-reload" or "confirm-bind" or "defend-4" or "idle-check")
            || op == "idle-check" && pins.Execute)
            throw new InvalidDataException("Invalid player action.");
        var nonce = values.GetValueOrDefault("--nonce");
        if ((op is "bind-draft" or "confirm-bind") != (nonce is not null))
            throw new InvalidDataException("Session ID is required only for a bind step.");
        _ = Draft(nonce);
        if (values.ContainsKey("--attack-ticks") != (pins.Execute && op == "defend-4"))
            throw new InvalidDataException("Incoming-event timestamp required only for a defensive press.");
        return new(pins, op, Number("--max-health"), nonce, Number("--review-ticks"),
            checked((uint)Number("--expect-input-tick", true)),
            values.ContainsKey("--attack-ticks") ? Number("--attack-ticks") : null);
    }

    internal static void Validate(Options options, PlayerActionObservation sample, DateTimeOffset now, uint inputTick)
    {
        ValidatePins(options, sample, now, inputTick);
        if (sample.Combat != options.Defending || !options.Defending && sample.Health != sample.MaximumHealth)
            throw new InvalidOperationException("player-action-state-changed");
    }

    internal static void ValidatePins(Options options, PlayerActionObservation sample, DateTimeOffset now, uint inputTick)
    {
        var ticks = now.UtcTicks;
        if (options.InputTick != inputTick) throw new InvalidOperationException("external-input-since-review");
        if (options.ReviewTicks <= options.Pins.Start || options.ReviewTicks > ticks
            || ticks - options.ReviewTicks > TimeSpan.FromSeconds(30).Ticks)
            throw new InvalidOperationException("stale-foreground-review");
        if (options.AttackTicks is long attack && (attack > sample.SampledAtUtc.UtcTicks
            || attack <= options.Pins.Start || ticks - attack > TimeSpan.FromSeconds(1).Ticks))
            throw new InvalidOperationException("stale-incoming-attack");
        if (sample.PlayerKey != options.Pins.Player || sample.TargetKey != options.Pins.OldTarget
            || sample.MaximumHealth != options.MaximumHealth
            || sample.Health <= 0 || sample.Health > sample.MaximumHealth
            || sample.SampledAtUtc > now || now - sample.SampledAtUtc > TimeSpan.FromMilliseconds(250))
            throw new InvalidOperationException("player-action-state-changed");
    }

    internal static async Task<int> RunAsync(string[] args, CancellationToken token, TextWriter? helpOutput = null,
        VerifiedNativeExecutablePin? executable = null, PlayerDefenseWindow? standby = null)
    {
        if (args is ["--help"] or ["-h"])
        {
            await (helpOutput ?? Console.Out).WriteLineAsync("""
                RiftReader2.Live player-action --operation OP --expected-host HOST --pid PID
                  --expect-start-ticks TICKS --expect-sha256 SHA256 --expect-hwnd HWND
                  --expect-player-key DECIMAL --expect-target-key DECIMAL --max-health DECIMAL
                  --owner-pid PID --owner-start-ticks TICKS --stop-file ABSOLUTE_PATH
                  --review-ticks UTC_TICKS --expect-input-tick DWORD [--nonce LOWERCASE_HEX_32]
                  [--attack-ticks UTC_TICKS] [--execute] [--json]

                Check a single reviewed, foreground-only operation for a level 45 warrior on build 1182.
                Execution requires --execute. STOP, focus change, stale state or held input veto delivery.
                For open-chat, review a closed chat first. Review an empty chat for reload-draft or
                bind-draft. Visually verify the exact draft before confirm-reload or confirm-bind.
                Both bind steps require --nonce. No setup, targeting, movement, or arbitrary text.
                defend-4 requires combat and a caller-verified fresh incoming attack before one 40 ms
                press. Supply --attack-ticks only with --execute for defend-4. Verify game response separately.
                idle-check is read-only. Add --standby to defend-4 with --json and redirected stdin/stdout
                for a single preflight and optional confirmed press inside the original 30 s review.
                Start with no attack timestamp or selection. Request 'idle INPUT_TICK' to recheck a released
                movement, 'ready INPUT_TICK TARGET_KEY' after an attack, then 'strike ATTACK_TICKS' once.
                A guard-alert ends idle checks. Only close or a fresh combat preflight with the same
                input tick and empty selection is possible. The alert alone never confirms an attack.
                --execute must have been supplied for a strike. Send 'close' to exit without input.
                """);
            return 0;
        }
        if (args.Contains("--standby"))
            return await PlayerDefenseWindow.RunAsync(args, token);

        Options? options = null;
        DesktopTarget? target = null;
        PlayerActionObservation? sample = null;
        TargetCycleCommand.PulseInput? pulse = null;
        var draftAttempted = false;
        var draftComplete = false;
        DateTimeOffset? insertedAtUtc = null;
        DateTimeOffset? releasedAtUtc = null;
        uint? releasedInputTick = null;
        string? fallback = null;
        int Report(string status, string? reason, string[] pressed)
        {
            var sent = pulse?.Attempted == true || draftAttempted;
            MoveKeyCommand.Report(args.Contains("--json"), new
            {
                status,
                reason,
                target,
                operation = options?.Operation,
                playerKey = sample?.PlayerKey.ToString(CultureInfo.InvariantCulture),
                selectedTargetKeyBefore = sample?.TargetKey.ToString(CultureInfo.InvariantCulture),
                combat = sample?.Combat,
                health = sample?.Health,
                maximumHealth = sample?.MaximumHealth,
                sampledAtUtc = sample?.SampledAtUtc,
                reviewTicks = options?.ReviewTicks,
                attackTicks = options?.AttackTicks,
                reviewedInputTick = options?.InputTick,
                insertedAtUtc,
                releasedAtUtc,
                releasedInputTick,
                stopFile = options?.Pins.StopFile,
                owner = options is null ? null : new { processId = options.Pins.OwnerPid, processStartUtcTicks = options.Pins.OwnerStart },
                inputSent = sent,
                keyDownInserted = pulse?.Inserted == true || draftComplete,
                releaseSucceeded = pressed.Length == 0 && (!sent || pulse?.Released == true || draftComplete),
                desktopInputsDown = pressed,
                releaseFallback = fallback,
                holdMilliseconds = options?.Drafting == true ? 0 : 40,
                responseVerified = false
            });
            return status is "ready" or "completed" or "guard-alert" ? 0 : status == "blocked" ? 2 : 3;
        }
        try
        {
            options = Parse(args);
            var pins = options.Pins;
            if (!string.Equals(pins.Host, Environment.MachineName, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("expected-host-mismatch");
            if (pins.StopFile.StartsWith(@"\\", StringComparison.Ordinal)
                || new DriveInfo(pins.StopFile).DriveType != DriveType.Fixed
                || pins.StopFile.AsSpan(2).Contains(':'))
                throw new InvalidOperationException("local-stop-path-required");
            using var owner = CombatClickCommand.ExactProcess(pins.OwnerPid, pins.OwnerStart, null);
            using var game = CombatClickCommand.ExactProcess(pins.Pid, pins.Start, "rift_x64");
            var path = game.MainModule?.FileName ?? throw new InvalidDataException("Game executable unavailable.");
            var sha = executable?.GetVerifiedSha256(path, pins.Sha) ?? WindowsControlDesktop.GetFreshExecutableSha256(path);
            if (sha != pins.Sha) throw new InvalidDataException("Executable mismatch.");
            target = WindowsControlDesktop.InspectPinned("rift_x64", path, sha, pins.Pid, pins.Start);
            MoveKeyCommand.ValidateExpectedWindow(pins.Hwnd, target.WindowHandle);
            using var pinned = WindowsControlDesktop.PinInputTarget(target);
            using var semaphore = new Semaphore(1, 1, MoveKeyCommand.ControlOwnerName);
            if (!semaphore.WaitOne(0)) throw new InvalidOperationException("control-owner-busy");
            try
            {
                string? Safety()
                {
                    if (token.IsCancellationRequested) return "cancelled";
                    if (owner.HasExited) return "owner-process-lost";
                    if (!pinned.IsCurrent()) return "foreground-or-window-identity-changed";
                    if (!Directory.Exists(Path.GetDirectoryName(pins.StopFile))) return "stop-path-unavailable";
                    try
                    {
                        _ = File.GetAttributes(pins.StopFile);
                        return "stop-file-requested";
                    }
                    catch (FileNotFoundException) { return null; }
                }
                if (Safety() is string refused) throw new InvalidOperationException(refused);
                bool watchIdle = standby is not null && executable is not null && options.Operation == "idle-check";
                try
                {
                    sample = await PlayerActionGuard.ReadAsync(pins.Pid, pins.Start, pins.Sha, pins.Player,
                        options.MaximumHealth, options.Defending, token, executable, watchIdle);
                }
                catch (PlayerIdleChangedException changed) when (watchIdle)
                {
                    sample = changed.Observation;
                    CheckEnvironment();
                    var tick = WindowsControlDesktop.LastInputTick();
                    standby!.LatchGuardAlert(options, sample, DateTimeOffset.UtcNow, tick);
                    return Report("guard-alert", changed.Message, []);
                }
                void CheckAgeAndInput()
                {
                    var tick = WindowsControlDesktop.LastInputTick();
                    Validate(options, sample, DateTimeOffset.UtcNow, tick);
                }
                void CheckEnvironment()
                {
                    if (Safety() is string reason) throw new InvalidOperationException(reason);
                    if (WindowsControlDesktop.ReadPlayerActionInputs().Length != 0)
                        throw new InvalidOperationException("external-input-held");
                }
                CheckEnvironment();
                CheckAgeAndInput();
                if (!pins.Execute) return Report("ready", null, []);
                if (options.Drafting)
                {
                    draftAttempted = true;
                    WindowsControlDesktop.SendSurvivalDraft(options.Nonce);
                    draftComplete = true;
                }
                else
                {
                    var key = options.Defending ? "4" : "\r";
                    var releaseWindow = pinned.CaptureKeyReleaseWindow();
                    pulse = new(Safety, WindowsControlDesktop.ReadPlayerActionInputs,
                        () =>
                        {
                            WindowsControlDesktop.SendKeys(key, true);
                            insertedAtUtc = DateTimeOffset.UtcNow;
                        },
                        () =>
                        {
                            try
                            {
                                WindowsControlDesktop.SendKeys(key, false);
                                releasedAtUtc = DateTimeOffset.UtcNow;
                                releasedInputTick = WindowsControlDesktop.LastInputTick();
                            }
                            finally { fallback = pinned.PostOwnedKeyUpIfBackground(key[0], releaseWindow); }
                            if (fallback.StartsWith("unavailable", StringComparison.Ordinal))
                                throw new InvalidOperationException("background-release-unverified");
                        }, expectedKey: options.Defending ? "4" : "enter", finalCheck: CheckAgeAndInput);
                    var executor = new BoundedControlExecutor(pulse);
                    var result = options.Defending ? await executor.TapDefensiveStrikeAsync(token)
                        : await executor.TapConsoleEnterAsync(token);
                    if (!result.DeliverySucceeded || !result.ReleaseSucceeded || !pulse.Inserted || !pulse.Released)
                        throw new InvalidOperationException(pulse.Refusal ?? result.Error ?? "press-failed");
                }
                var pressed = WindowsControlDesktop.ReadPlayerActionInputs();
                var failure = Safety() ?? (pressed.Length > 0 ? "post-release-input-held" : null);
                return Report(failure is null ? "completed" : "halted", failure, pressed);
            }
            finally { semaphore.Release(); }
        }
        catch (Exception error)
        {
            string[] pressed;
            try { pressed = WindowsControlDesktop.ReadPlayerActionInputs(); }
            catch { pressed = ["input-state-unavailable"]; }
            return Report(pulse?.Attempted == true || draftAttempted ? "halted" : "blocked", error.Message, pressed);
        }
    }
}
