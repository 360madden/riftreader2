using System.Text.Json;
using RiftReader2.Application;
using RiftReader2.Domain;
using RiftReader2.Live.Control;
using static RiftReader2.Live.Control.MoveKeyCommand;

namespace RiftReader2.Live.Tests;

// Synthetic only. STOP fixtures use private temporary directories.
public sealed class MoveKeyInterlockTests
{
    private const string Build = CurrentBuildPlayerLookup.Build1182Sha256;
    private static readonly string Stop = Path.GetFullPath("synthetic.stop");
    private static readonly string[] Pins = ["--interlock-stop-file", Stop, "--expect-input-tick", "0",
        "--owner-pid", "123", "--owner-start-ticks", "456", "--expect-player-key", "789", "--max-health", "18208"];
    private static readonly string[] Common = ["--pid", "456", "--expect-start-ticks", "789", "--expect-sha256", Build,
        "--expect-hwnd", "0xABC", "--no-focus", "--json", "--execute", "--hold-ms", "150"];
    private static readonly string[] Walk = ["--key", "w", "--measure-xyz", "--trace-xyz", "--xyz-settle-ms", "200"];
    private static readonly DateTimeOffset At = new(2026, 12, 20, 1, 2, 3, TimeSpan.Zero);
    private static readonly PlayerActionObservation Idle = new(false, 0, 18208, 18208, 789, At);
    private static readonly DesktopTarget Target = new("LEGION", 456, 789, "0xABC",
        @"C:\Game\rift_x64.exe", Build, true, 0, 0, 800, 600);

    [Fact]
    public void PinGroupIsAtomicAndNarrowerThanLegacyMovement()
    {
        foreach (var key in new[] { "a", "d" })
        {
            var turn = Parse([.. Common, .. Pins, "--key", key]);
            Assert.NotNull(turn.Interlock);
            Assert.False(turn.MeasureActorPose || turn.MeasureXyz || turn.Focus);
        }
        var walk = Parse([.. Common, .. Pins, .. Walk]);
        Assert.Equal(new MoveKeyInterlock.Pins(Stop, 0, 123, 456, 789, 18208), walk.Interlock);
        Assert.Throws<InvalidDataException>(() => ValidateMeasurementBuild(walk, CurrentBuildPlayerLookup.GameSha256));
        Assert.Null(Parse([.. Common, .. Walk]).Interlock);
        Assert.Null(Parse([.. Common, "--key", "a"]).Interlock);
        Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. Pins, .. Walk, "--owner-pid", "123"]));
        for (int index = 0; index < Pins.Length; index += 2)
        {
            var partial = Pins.ToList();
            partial.RemoveRange(index, 2);
            Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. partial, .. Walk]));
        }
        foreach (var option in new[] { "--expect-hwnd", "--expect-start-ticks", "--expect-sha256",
                     "--no-focus", "--json", "--execute", "--hold-ms" })
        {
            var args = Common.ToList();
            args.RemoveRange(args.IndexOf(option), option is "--no-focus" or "--json" or "--execute" ? 1 : 2);
            Assert.Throws<InvalidDataException>(() => Parse([.. args, .. Pins, .. Walk]));
        }
        foreach (var key in new[] { "w", "s", "q", "e", "w,a" })
            Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. Pins, "--key", key]));
        Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. Pins, "--key", "w", "--measure-xyz"]));
        Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. Pins, "--key", "a", "--measure-actor-pose"]));
        Assert.Throws<InvalidDataException>(() => Parse([.. Common, .. Pins, .. Walk, "--measure-actor-pose"]));
    }

    [Theory]
    [InlineData("--interlock-stop-file", "relative.stop")]
    [InlineData("--interlock-stop-file", @"\\server\path\stop")]
    [InlineData("--interlock-stop-file", @"C:\path\stop:stream")]
    [InlineData("--owner-pid", "456")]
    [InlineData("--owner-start-ticks", "0")]
    [InlineData("--expect-input-tick", "4294967296")]
    [InlineData("--expect-input-tick", "-1")]
    [InlineData("--expect-player-key", "0")]
    [InlineData("--max-health", "2147483648")]
    [InlineData("--hold-ms", "151")]
    [InlineData("--hold-ms", "19")]
    [InlineData("--key", "q")]
    public void RejectsInvalidArguments(string option, string invalid)
    {
        string[] args = [.. Common, .. Pins, .. Walk];
        args[Array.IndexOf(args, option) + 1] = invalid;
        Assert.Throws<InvalidDataException>(() => Parse(args));
    }

    [Fact]
    public void StopProbeRequiresExistingDirectoryAndMissingFile()
    {
        var file = typeof(MoveKeyInterlockTests).Assembly.Location;
        Assert.True(MoveKeyInterlock.IsStopped(file));
        Assert.False(MoveKeyInterlock.IsStopped(file + ".uncreated"));
        Assert.Throws<IOException>(() => MoveKeyInterlock.IsStopped(Path.Combine(file, "stop")));
    }

    [Theory]
    [InlineData("motion.stop")]
    [InlineData("owner.stop")]
    public async Task EitherStopVetoesAdmissionAndReleasesAHeldKey(string signal)
    {
        var folder = Directory.CreateTempSubdirectory("rr2-interlock-");
        var motion = Path.Combine(folder.FullName, "motion.stop");
        var owner = Path.Combine(folder.FullName, "owner.stop");
        var stop = Path.Combine(folder.FullName, signal);
        try
        {
            bool Stopped() => MoveKeyInterlock.IsStopped(motion);
            Assert.False(Stopped());
            var input = new Pulse(motionStop: motion) { AfterInsert = () => File.WriteAllText(stop, "stop") };
            var result = await new BoundedControlExecutor(input).ExecuteAsync(new(["w"], 150));
            Assert.True(result.ReleaseSucceeded && result.TargetLost);
            Assert.False(result.DeliverySucceeded);
            Assert.Equal((1, 1), (input.Down, input.Up));
            Assert.True(input.Check.Finish(false, true).StopRequested);
            Assert.True(Stopped());
            Assert.Equal(signal == "owner.stop", MoveKeyInterlock.IsStopped(owner));
            Assert.False(MoveKeyInterlock.IsStopped(Path.Combine(folder.FullName, "other.stop")));

            var (idle, changed) = await CheckIdleBeforeMotionAsync(Stopped,
                () => throw new InvalidOperationException("unexpected idle read"), default);
            Assert.Null(idle);
            Assert.Null(changed);
            var options = Parse([.. Common, .. Pins, .. Walk]);
            options = options with { Interlock = options.Interlock! with { StopFile = motion } };
            var withheld = MoveKeyInterlock.Withheld(options, Target, 0, [], At, Stopped(), changed);
            var row = JsonDocument.Parse(SerializeReceipt(true, withheld, null)).RootElement;
            Assert.Equal("interlock-stop-before-admission", row.GetProperty("reason").GetString());
            Assert.False(row.GetProperty("inputSent").GetBoolean());
            Assert.Equal(0, row.GetProperty("keyDownAttempts").GetInt32());
            var before = new Pulse(motionStop: motion);
            Assert.Throws<InvalidOperationException>(() => before.KeyDown("w"));
            Assert.Equal(0, before.Down);
        }
        finally
        {
            File.Delete(stop);
            folder.Delete();
        }
    }

    private sealed class UnreadSession : IReadOnlyNativeMemorySession
    {
        public NativeProcessIdentity Identity { get; } = new(456, 789, "rift_x64.exe", Build, 100, 200);
        public NativeReadResult Read(ulong address, int byteLength) => throw new NotSupportedException();
        public ValueTask<string?> RevalidateAsync(CancellationToken token) => throw new NotSupportedException();
        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }

    [Fact]
    public async Task BorrowedSessionRejectsMismatchedOwnerOrEpochBeforeReading()
    {
        await using var session = new UnreadSession();
        await Assert.ThrowsAsync<InvalidDataException>(() =>
            PlayerActionGuard.ReadIdleInSessionAsync(session, 455, 789, 789, 18208, default));
        await Assert.ThrowsAsync<InvalidDataException>(() =>
            PlayerActionGuard.ReadIdleInSessionAsync(session, 456, 788, 789, 18208, default));
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() =>
            PlayerActionGuard.ReadIdleInSessionAsync(session, 456, 789, 789, 18208, new(true)));
    }

    private sealed class Pulse : IControlInput
    {
        public bool Stop, Held, Lost, FailedTick;
        public uint Tick;
        public int? Ignored;
        public int Down, Up;
        public DateTimeOffset Now = At.AddMilliseconds(40);
        public MoveKeyInterlock Check { get; }
        public Action? AfterInsert, AfterRelease;

        public Pulse(PlayerActionObservation? sample = null, Func<bool>? traceFailed = null, string? motionStop = null)
        {
            var stopFile = motionStop ?? MoveKeyInterlockTests.Stop;
            Check = new(new(StopFile: stopFile, 0, 123, 456, 789, 18208), Target, "w", sample ?? Idle,
                () => !Lost, () => Stop || motionStop is not null && MoveKeyInterlock.IsStopped(stopFile),
                ignored => { Ignored = ignored; return Held ? ["other"] : []; },
                () => FailedTick ? throw new IOException() : Tick, () => Now, traceFailed);
        }
        public bool IsTargetCurrent() => Check.Current(true);
        public void KeyDown(string key)
        {
            Check.BeforeDown(key, true);
            Down++;
            Tick = 10;
            Check.AfterDown();
            AfterInsert?.Invoke();
        }
        public void KeyUp(string key)
        {
            if (Down == 0) return;
            Check.BeforeUp();
            Up++;
            Tick = 25;
            Check.AfterUp();
            AfterRelease?.Invoke();
        }
        public void MoveRelative(int dx, int dy) => throw new NotSupportedException();
        public void ButtonDown(string button) => throw new NotSupportedException();
        public void ButtonUp(string button) => throw new NotSupportedException();
        public void Wheel(int notches) => throw new NotSupportedException();
    }

    private sealed class FrozenClock : TimeProvider
    {
        public override long GetTimestamp() => 0;
    }

    [Theory]
    [InlineData("owner")]
    [InlineData("order")]
    [InlineData("failure")]
    public async Task TraceFaultWakesReleaseEvenWhileExecutorIsStalled(string fault)
    {
        using var caller = new CancellationTokenSource();
        using var abortHold = CancellationTokenSource.CreateLinkedTokenSource(caller.Token);
        var capture = new TaskCompletionSource<XyzSample>(TaskCreationOptions.RunContinuationsAsynchronously);
        var resume = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var released = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var before = new XyzSample(At, At.AddMilliseconds(1), "789", 1, 2, 3);
        int reads = 0;
        await using var trace = new MoveKeyXyzTrace(
            () => ++reads == 1 ? Task.FromResult(before) : capture.Task, caller.Token, abortHold);
        Assert.Equal(before, await trace.Before);
        Assert.False(trace.Failed);
        var input = new Pulse(traceFailed: () => trace.Failed) { AfterRelease = () => released.TrySetResult() };
        // No deadline can expire on this clock. Neither normal completion nor
        // another target check can release W before the test resumes the hold.
        async Task Delay(TimeSpan interval, CancellationToken token)
        {
            if (fault == "failure") capture.SetException(new IOException("lost XYZ"));
            else capture.SetResult(fault == "order" ? before :
                new XyzSample(At.AddMilliseconds(2), At.AddMilliseconds(3), "other", 1, 2, 3));
            await resume.Task;
            token.ThrowIfCancellationRequested();
        }
        trace.Begin();
        var execution = new BoundedControlExecutor(input, new FrozenClock(), Delay)
            .ExecuteAsync(new(["w"], 150), abortHold.Token);
        try
        {
            await released.Task.WaitAsync(TimeSpan.FromSeconds(5));
            Assert.False(execution.IsCompleted);
            Assert.True(trace.Failed && abortHold.IsCancellationRequested);
            Assert.False(caller.IsCancellationRequested);
        }
        finally
        {
            capture.TrySetCanceled();
            resume.TrySetResult();
        }
        var result = await execution;
        await trace.StopAsync();
        Assert.True(result.Cancelled && result.ReleaseSucceeded);
        Assert.False(result.DeliverySucceeded);
        Assert.Equal((1, 1), (input.Down, input.Up));
        Assert.Equal(2, reads);
        Assert.Equal("xyz-trace-failed", input.Check.Finish(false, true).Reason);
        Assert.Equal("unavailable", trace.Summarize(false, [], null).Status);
    }

    [Fact]
    public void TraceFailureVetoesBeforeDownAndCannotBecomeAStopOnlyHandoff()
    {
        bool failed = true;
        var admission = new Pulse(traceFailed: () => failed);
        Assert.Throws<InvalidOperationException>(() => admission.KeyDown("w"));
        failed = false;
        Assert.False(admission.IsTargetCurrent());
        Assert.Equal(0, admission.Down);
        foreach (var issue in new[] { "clean", "trace", "both" })
        {
            failed = false;
            var input = new Pulse(traceFailed: () => failed);
            input.KeyDown("w");
            input.Stop = true;
            Assert.False(input.IsTargetCurrent());
            input.KeyUp("w");
            failed = issue != "clean";
            input.Held = issue == "both";
            var receipt = input.Check.Finish(false, true);
            Assert.True(receipt.StopRequested);
            Assert.Equal(issue == "both", receipt.ExternalInput);
            Assert.Equal(issue switch
            {
                "clean" => "stop-requested",
                "trace" => "xyz-trace-failed",
                _ => "external-input-held"
            }, receipt.Reason);
        }
    }

    [Fact]
    public void EarlyStopCannotClaimAnIdleSampleOrHideOtherIntervention()
    {
        var options = Parse([.. Common, .. Pins, .. Walk]);
        var early = MoveKeyInterlock.BlockedByStop(options, Target, 0, [], At);
        var row = JsonDocument.Parse(SerializeReceipt(true, early, null)).RootElement;
        Assert.Equal("interlock-stop-before-admission", row.GetProperty("reason").GetString());
        Assert.Equal(0, row.GetProperty("keyDownAttempts").GetInt32());
        var check = row.GetProperty("interlock");
        Assert.False(check.TryGetProperty("sampledAtUtc", out _));
        Assert.Equal("789", check.GetProperty("expectedPlayerKey").GetString());
        Assert.Equal(Target.WindowHandle, check.GetProperty("windowHandle").GetString());
        Assert.Equal(Target.ExecutablePath, check.GetProperty("executablePath").GetString());
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.BlockedByStop(options, Target, 1, [], At));
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.BlockedByStop(options, Target, 0, ["other"], At));
        var pulse = new Pulse { Stop = true };
        Assert.False(pulse.IsTargetCurrent());
        pulse.Lost = true;
        Assert.Equal("owner-lost", pulse.Check.Finish(false, true).Reason);
    }

    [Fact]
    public void FinalAdmissionRequiresFreshIdleOwnerAndEmptySelection()
    {
        foreach (var bad in new[] { Idle with { PlayerKey = 1 }, Idle with { Combat = true },
                     Idle with { TargetKey = 42 }, Idle with { Health = 100 }, Idle with { MaximumHealth = 100 },
                     Idle with { SampledAtUtc = At.AddSeconds(1) }, Idle with { SampledAtUtc = At.AddMilliseconds(-211) } })
        {
            var pulse = new Pulse(bad);
            Assert.Throws<InvalidOperationException>(() => pulse.KeyDown("w"));
            Assert.Equal(0, pulse.Down);
            Assert.False(pulse.IsTargetCurrent());
        }
        foreach (var pulse in new[] { new Pulse { Lost = true }, new Pulse { Held = true },
                     new Pulse { Tick = 1 }, new Pulse { Stop = true }, new Pulse { FailedTick = true } })
            Assert.Throws<InvalidOperationException>(() => pulse.KeyDown("w"));
        Assert.Throws<InvalidOperationException>(() => new Pulse().Check.BeforeDown("w", false));
        Assert.Throws<InvalidOperationException>(() => new Pulse().Check.BeforeDown("d", true));
    }

    [Theory]
    [InlineData("stop")]
    [InlineData("owner")]
    [InlineData("held")]
    [InlineData("tick")]
    [InlineData("failure")]
    public async Task InterruptionReleasesOnceEvenOnProbeFailure(string reason)
    {
        var input = new Pulse();
        input.AfterInsert = () =>
        {
            switch (reason)
            {
                case "stop": input.Stop = true; break;
                case "owner": input.Lost = true; break;
                case "held": input.Held = true; break;
                case "tick": input.Tick++; break;
                case "failure": input.FailedTick = true; break;
            }
        };
        var result = await new BoundedControlExecutor(input).ExecuteAsync(new(["w"], 150));
        Assert.True(result.ReleaseSucceeded && result.TargetLost);
        Assert.False(result.DeliverySucceeded);
        Assert.Equal((1, 1), (input.Down, input.Up));
        var receipt = input.Check.Finish(false, true);
        Assert.Equal("halted", receipt.Status);
        Assert.Equal(reason == "stop", receipt.StopRequested);
        Assert.Equal(reason is "held" or "tick", receipt.ExternalInput);
    }

    [Fact]
    public void PostReleaseTickAndInputChangesAreSticky()
    {
        foreach (var issue in new[] { "changed", "held", "failure", "stop", "blur" })
        {
            var input = new Pulse();
            input.KeyDown("w");
            input.KeyUp("w");
            if (issue == "changed") input.Tick++;
            input.Held = issue == "held";
            input.FailedTick = issue == "failure";
            input.Stop = issue == "stop";
            Assert.False(input.Check.Current(issue != "blur"));
            input.Held = input.FailedTick = input.Stop = false;
            input.Tick = 25;
            var receipt = input.Check.Finish(true, true);
            Assert.Equal("halted", receipt.Status);
            Assert.Equal(issue is "changed" or "held", receipt.ExternalInput);
        }
    }

    [Fact]
    public void UnobservedOrRegressedUpTicksCannotAuthorizeAnotherPulse()
    {
        foreach (uint value in new uint[] { 0, 9, 10 })
        {
            var input = new Pulse();
            input.KeyDown("w");
            input.Check.BeforeUp();
            input.Tick = value;
            input.Check.AfterUp();
            Assert.Equal("halted", input.Check.Finish(true, true).Status);
        }
    }

    [Fact]
    public void StableReceiptPreservesLegacyPayloadAndExplicitTickSamples()
    {
        var input = new Pulse();
        input.KeyDown("w");
        Assert.True(input.IsTargetCurrent());
        Assert.Equal((int)'W', input.Ignored);
        input.KeyUp("w");
        var receipt = input.Check.Finish(true, true);
        Assert.Null(input.Ignored);
        Assert.Equal("completed", receipt.Status);
        Assert.Equal(10U, receipt.DownInputTick);
        Assert.Equal(25U, receipt.UpInputTick);
        Assert.Equal(receipt.LastInputTick, receipt.UpInputTick);
        Assert.Equal(input.Now, receipt.UpSampledAtUtc);
        var old = new { status = "complete" };
        Assert.Equal("{\"status\":\"complete\"}", SerializeReceipt(true, old, null));
        var json = JsonDocument.Parse(SerializeReceipt(true, old, null, receipt)).RootElement;
        Assert.Equal("rr2.move-key-interlock/1", json.GetProperty("interlock").GetProperty("schema").GetString());
        Assert.False(json.TryGetProperty("xyzTrace", out _));
    }
}
