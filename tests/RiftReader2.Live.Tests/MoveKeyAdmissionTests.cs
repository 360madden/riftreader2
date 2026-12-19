using System.Text.Json;
using RiftReader2.Application;
using RiftReader2.Domain;
using RiftReader2.Live.Control;
using static RiftReader2.Live.Control.MoveKeyCommand;

namespace RiftReader2.Live.Tests;

// Pure admission tests. Neither reader, executor nor desktop is opened.
public sealed class MoveKeyAdmissionTests
{
    private const string Build = CurrentBuildPlayerLookup.Build1182Sha256;
    private static readonly DesktopTarget Ready = new("LEGION", 456, 789, "0xABC",
        @"C:\Game\rift_x64.exe", Build, true, 0, 0, 800, 600);
    private static readonly Options Pins = Parse(["--pid", "456", "--expect-start-ticks", "789",
        "--expect-sha256", Build, "--expect-hwnd", "0xABC", "--no-focus", "--execute", "--json",
        "--key", "w", "--measure-xyz", "--trace-xyz", "--xyz-settle-ms", "350", "--hold-ms", "150",
        "--interlock-stop-file", Path.GetFullPath("synthetic.stop"), "--expect-input-tick", "678",
        "--owner-pid", "123", "--owner-start-ticks", "456", "--expect-player-key", "789",
        "--max-health", "18208"]);
    private static readonly DateTimeOffset At = new(2026, 12, 20, 1, 2, 3, TimeSpan.Zero);
    private static readonly PlayerActionObservation Idle = new(false, 0, 18208, 18208, 789, At);

    private static readonly MoveKeyPositionCheck.Point Expected = new(7164.19189453125, 871.771484375, 3075.890625);
    private static readonly MoveKeyPositionCheck Check = MoveKeyPositionCheck.From(Expected,
        new(At.AddMilliseconds(-10), At.AddMilliseconds(-5), "789",
            (float)Expected.X, (float)Expected.Y, (float)Expected.Z, 2));
    private static readonly Options Located = Pins with { Interlock = Pins.Interlock! with { ExpectedPosition = Expected } };

    [Fact]
    public void PositionPinUsesAnExactInvariantTripleWithinTheInterlockOnly()
    {
        string[] args = ["--pid", "456", "--expect-start-ticks", "789", "--expect-sha256", Build,
            "--expect-hwnd", "0xABC", "--no-focus", "--execute", "--json", "--key", "a", "--hold-ms", "100"];
        string[] full = [.. args, "--interlock-stop-file", Path.GetFullPath("synthetic.stop"),
            "--expect-input-tick", "678", "--owner-pid", "123", "--owner-start-ticks", "456",
            "--expect-player-key", "789", "--max-health", "18208"];
        const string xyz = "7164.19189453125,871.771484375,3075.890625";
        Assert.Equal(Expected, Parse([.. full, "--expect-xyz", xyz]).Interlock?.ExpectedPosition);
        Assert.Throws<InvalidDataException>(() => Parse([.. args, "--expect-xyz", xyz]));
        Assert.Throws<InvalidDataException>(() => Parse([.. full, "--expect-xyz", xyz, "--expect-xyz", xyz]));
        foreach (var bad in new[] { "nan,0,0", "0,1e400,1", "0,0", "0,1,2,3", "0,1, 2", "0,1,-10000001", "0,,0" })
            Assert.Throws<InvalidDataException>(() => Parse([.. full, "--expect-xyz", bad]));
    }

    [Fact]
    public void BeforeDownRechecksAgeIdentityAndPositionEvenAfterTheIdleRead()
    {
        MoveKeyInterlock Gate(MoveKeyPositionCheck? check, int age = 0) =>
            new(Located.Interlock!, Ready, "w", Idle, () => true, () => false, _ => [], () => 678,
                () => At.AddMilliseconds(age), position: check);
        Gate(Check, 240).BeforeDown("w", true);
        Gate(Check with { Observed = Expected with { X = Expected.X + .019 } }).BeforeDown("w", true);
        foreach (var bad in new MoveKeyPositionCheck?[] {
            null, Check with { Expected = Expected with { Y = Expected.Y+.001 } },
            Check with { Observed = Expected with { Y = Expected.Y+.021 } },
            Check with { Observed = Expected with { X = Expected.X+.015, Z = Expected.Z+.015 } },
            Check with { Observed = Expected with { X = double.NaN } },
            Check with { UnitKey = "790" }, Check with { CaptureAttempts = 0 }, Check with { CaptureAttempts = 4 },
            Check with { StartedAtUtc = At }, Check with { CompletedAtUtc = At.AddTicks(1) }
        })
            Assert.Throws<InvalidOperationException>(() => Gate(bad).BeforeDown("w", true));
        Assert.Throws<InvalidOperationException>(() => Gate(Check, 241).BeforeDown("w", true));
        Assert.False((Check with { Expected = new(.020, 0, 0), Observed = new(0, 0, 0) }).Matches);
    }

    [Fact]
    public void MotionPositionEvidenceUsesWidenedSinglesAndRefusesIdleDriftWithoutAttempts()
    {
        var drift = Check with { Observed = Expected with { Z = Expected.Z + .125 } };
        object Refuse(MoveKeyPositionCheck point, PlayerActionObservation sample, int age = 0) =>
            MoveKeyInterlock.Withheld(Located, Ready, 678, [], At.AddMilliseconds(age), false, sample, point);
        var row = JsonDocument.Parse(SerializeReceipt(true, Refuse(drift, Idle), null)).RootElement;
        Assert.Equal("interlock-position-changed-before-admission", row.GetProperty("reason").GetString());
        Assert.Equal(0, row.GetProperty("keyDownAttempts").GetInt32());
        Assert.False(row.GetProperty("inputSent").GetBoolean());
        var gate = row.GetProperty("interlock");
        Assert.False(gate.TryGetProperty("idleChange", out _));
        Assert.False(gate.GetProperty("idle").GetProperty("combat").GetBoolean());
        Assert.Equal("position-changed", gate.GetProperty("reason").GetString());
        Assert.Equal(678, gate.GetProperty("lastInputTick").GetInt32());
        var position = gate.GetProperty("positionCheck");
        Assert.Equal(Expected.X, position.GetProperty("observed").GetProperty("x").GetDouble());
        Assert.Equal(Expected.Z, position.GetProperty("expected").GetProperty("z").GetDouble());
        Assert.Equal(2, position.GetProperty("captureAttempts").GetInt32());
        Assert.Equal(6, position.EnumerateObject().Count());
        Assert.Throws<InvalidDataException>(() => Refuse(Check, Idle));
        Assert.Throws<InvalidDataException>(() => Refuse(drift, Idle with { Combat = true }));
        Assert.Throws<InvalidDataException>(() => Refuse(drift, Idle with { Health = 18000 }));
        Assert.Throws<InvalidDataException>(() => Refuse(drift, Idle, 241));
        Assert.Throws<InvalidDataException>(() =>
            MoveKeyInterlock.Withheld(Pins, Ready, 678, [], At, false, Idle, drift));
    }

    [Theory]
    [InlineData(true, false, 0)]
    [InlineData(false, true, 1)]
    [InlineData(false, false, 1)]
    public async Task StopsOnEitherSideOfTheIdleRead(bool before, bool during, int expectedReads)
    {
        bool stop = before;
        int reads = 0;
        var (idle, changed) = await CheckIdleBeforeMotionAsync(() => stop, () =>
        {
            reads++;
            stop = during;
            return Task.FromResult(Idle);
        }, default);
        Assert.Equal(expectedReads, reads);
        Assert.Null(changed);
        Assert.Equal(before || during ? null : Idle, idle);
    }

    [Theory]
    [InlineData(true, 18208)]
    [InlineData(true, 18000)]
    [InlineData(false, 18000)]
    public async Task OnlyConfirmedLossOfIdleCanPrecedeTheStopFile(bool combat, int hp)
    {
        var change = Idle with { Combat = combat, Health = hp };
        var (idle, observation) = await CheckIdleBeforeMotionAsync(() => false,
            () => Task.FromException<PlayerActionObservation>(new PlayerIdleChangedException(change)), default);
        Assert.Null(idle);
        Assert.Equal(change, observation);
        var receipt = MoveKeyInterlock.Withheld(Pins, Ready, 678, [], At.AddMilliseconds(30), false, observation);
        var row = JsonDocument.Parse(SerializeReceipt(true, receipt, null)).RootElement;
        Assert.Equal("interlock-idle-changed-before-admission", row.GetProperty("reason").GetString());
        Assert.False(row.GetProperty("inputSent").GetBoolean());
        Assert.Equal(0, row.GetProperty("keyDownAttempts").GetInt32());
        Assert.Empty(row.GetProperty("keySendEvents").EnumerateArray());
        var gate = row.GetProperty("interlock");
        Assert.Equal("player-idle-changed", gate.GetProperty("reason").GetString());
        Assert.False(gate.GetProperty("stopRequested").GetBoolean());
        Assert.Equal(678, gate.GetProperty("lastInputTick").GetInt32());
        var evidence = gate.GetProperty("idleChange");
        Assert.Equal("789", evidence.GetProperty("playerKey").GetString());
        Assert.Equal("0", evidence.GetProperty("selectedTargetKey").GetString());
        Assert.Equal(combat, evidence.GetProperty("combat").GetBoolean());
        Assert.Equal(hp, evidence.GetProperty("health").GetInt32());
        Assert.Equal(At, evidence.GetProperty("sampledAtUtc").GetDateTimeOffset());
        var stopped = MoveKeyInterlock.Withheld(Pins, Ready, 678, [], At, true, change);
        Assert.Equal(SerializeReceipt(true, MoveKeyInterlock.BlockedByStop(Pins, Ready, 678, [], At), null),
                     SerializeReceipt(true, stopped, null));
    }

    [Fact]
    public async Task GenericFailureAndCancellationCannotBecomeAuthenticatedInterruptions()
    {
        bool stop = false;
        await Assert.ThrowsAsync<InvalidDataException>(() => CheckIdleBeforeMotionAsync(() => stop, () =>
        {
            stop = true;
            throw new InvalidDataException("identity changed");
        }, default));
        using var cancellation = new CancellationTokenSource();
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => CheckIdleBeforeMotionAsync(
            () => false, () =>
            {
                cancellation.Cancel();
                throw new PlayerIdleChangedException(Idle with { Combat = true });
            }, cancellation.Token));
    }

    [Fact]
    public void ChangedObservationStillRequiresEveryPinAndAPositiveFreshVeto()
    {
        var changed = Idle with { Combat = true };
        foreach (var bad in new[] { Idle, changed with { Health = 0 }, changed with { Health = 18209 },
                 changed with { MaximumHealth = 18000 }, changed with { PlayerKey = 790 },
                 changed with { TargetKey = 1 }, changed with { SampledAtUtc = At.AddTicks(1) },
                 changed with { SampledAtUtc = At.AddMilliseconds(-251) } })
            Assert.Throws<InvalidDataException>(() =>
                MoveKeyInterlock.Withheld(Pins, Ready, 678, [], At, false, bad));
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.Withheld(Pins, Ready, 678, [], At, false, null));
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.Withheld(Pins, Ready, 679, [], At, false, changed));
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.Withheld(Pins, Ready, 678, ["other"], At, false, changed));
        Assert.Throws<InvalidOperationException>(() =>
            MoveKeyInterlock.Withheld(Pins, Ready with { IsForeground = false }, 678, [], At, false, changed));
    }
}
