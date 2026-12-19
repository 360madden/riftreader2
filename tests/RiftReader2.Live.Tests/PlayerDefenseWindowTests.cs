using System.Globalization;
using RiftReader2.Live.Control;

namespace RiftReader2.Live.Tests;

public sealed class PlayerDefenseWindowTests
{
    const long Now = 639332950000000000;
    private static string[] Args(params string[] extra) =>
        ["--expected-host", "LEGION", "--pid", "5", "--expect-start-ticks", "100",
         "--expect-sha256", CurrentBuildPlayerLookup.Build1182Sha256, "--expect-hwnd", "0x8",
         "--expect-player-key", "42", "--expect-target-key", "0", "--max-health", "18208",
         "--owner-pid", "9", "--owner-start-ticks", "20", "--stop-file", Path.GetFullPath("strike.stop"),
         "--operation", "defend-4", "--review-ticks", Now.ToString(CultureInfo.InvariantCulture),
         "--expect-input-tick", "12", "--json", "--standby", ..extra];

    private static readonly DateTimeOffset At = new(Now, TimeSpan.Zero);
    private static readonly PlayerActionObservation Damage = new(false, 0, 18207, 18208, 42, At);

    [Fact]
    public void AlertFreezesTheLastIdlePinsUntilOneNewCombatPreflight()
    {
        var plan = new PlayerDefenseWindow(Args("--execute"));
        var idle = PlayerActionCommand.Parse(plan.Next("idle 25", Now)!);
        plan.LatchGuardAlert(idle, Damage, At, 25);
        var request = PlayerActionCommand.Parse(plan.Next("ready 25 0", Now)!);
        Assert.True(request.Defending);
        Assert.False(request.Pins.Execute);
        Assert.Equal(25u, request.InputTick);
        Assert.Equal(0UL, request.Pins.OldTarget);
        Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(request, Damage, At, 25));
        PlayerActionCommand.Validate(request, Damage with { Combat = true }, At, 25);
        var strike = PlayerActionCommand.Parse(plan.Next($"strike {Now}", Now)!);
        Assert.Equal(request with { AttackTicks = Now, Pins = request.Pins with { Execute = true } }, strike);
        Assert.Throws<InvalidOperationException>(() => plan.Next("idle 25", Now));
    }

    [Theory]
    [InlineData("idle 12")]
    [InlineData("idle 55")]
    [InlineData("ready 13 0")]
    [InlineData("ready 12 789")]
    [InlineData("strike 123")]
    public void AlertNeverPermitsNewIdleOrChangedPreflightPins(string line)
    {
        var plan = new PlayerDefenseWindow(Args("--execute"));
        var idle = PlayerActionCommand.Parse(plan.Initial);
        plan.LatchGuardAlert(idle, Damage with { Combat = true, Health = 18208 }, At, 12);
        Assert.Throws<InvalidDataException>(() => plan.Next(line, Now));
        Assert.Throws<InvalidOperationException>(() => plan.Next("ready 12 0", Now));
    }

    [Fact]
    public void AlertIsReadOnlyAndDryRunRemainsReadOnly()
    {
        var plan = new PlayerDefenseWindow(Args());
        var idle = PlayerActionCommand.Parse(plan.Initial);
        plan.LatchGuardAlert(idle, Damage, At, 12);
        Assert.Throws<InvalidOperationException>(() => plan.LatchGuardAlert(idle, Damage, At, 12));
        Assert.NotNull(plan.Next("ready 12 0", Now));
        Assert.Throws<InvalidDataException>(() => plan.Next($"strike {Now}", Now));
        var stopped = new PlayerDefenseWindow(Args("--execute"));
        stopped.LatchGuardAlert(idle, Damage, At, 12);
        Assert.Null(stopped.Next("close", Now));
    }

    [Fact]
    public void AlertRequiresCurrentIdleRequestUnchangedIdentityAndPositiveHealth()
    {
        var plan = new PlayerDefenseWindow(Args("--execute"));
        var idle = PlayerActionCommand.Parse(plan.Initial);
        foreach (var wrong in new[]
        {
            idle with { InputTick = 22 }, idle with { Operation = "open-chat" },
            idle with { Pins = idle.Pins with { OwnerStart = 21 } },
            idle with { Pins = idle.Pins with { Execute = true } },
            idle with { Pins = idle.Pins with { Hwnd = 10 } },
            idle with { MaximumHealth = 18209 }, plan.Options
        })
            Assert.Throws<InvalidOperationException>(() => plan.LatchGuardAlert(wrong, Damage, At, wrong.InputTick));
        foreach (var invalid in new[]
        {
            Damage with { Health = 18208 }, Damage with { MaximumHealth = 18209 },
            Damage with { Health = 0, Combat = true }, Damage with { TargetKey = 1 },
            Damage with { PlayerKey = 1 }, Damage with { SampledAtUtc = At.AddMilliseconds(1) },
            Damage with { SampledAtUtc = At.AddMilliseconds(-251) }
        })
            Assert.Throws<InvalidOperationException>(() => plan.LatchGuardAlert(idle, invalid, At, 12));
        Assert.Throws<InvalidOperationException>(() => plan.LatchGuardAlert(idle, Damage, At, 13));
        Assert.Throws<InvalidOperationException>(() =>
            plan.LatchGuardAlert(idle, Damage with { SampledAtUtc = At.AddSeconds(31) }, At.AddSeconds(31), 12));
        Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(idle, Damage, At, 12));
    }

    [Fact]
    public void CheckAndPrepareAreReadOnlyAndOnlyOneConfirmationCanExecute()
    {
        var plan = new PlayerDefenseWindow(Args("--execute"));
        var initial = PlayerActionCommand.Parse(plan.Initial);
        Assert.False(initial.Pins.Execute);
        Assert.False(initial.Defending);
        var idle = PlayerActionCommand.Parse(plan.Next("idle 123", Now)!);
        Assert.False(idle.Pins.Execute);
        Assert.Equal(123u, idle.InputTick);
        var ready = PlayerActionCommand.Parse(plan.Next("ready 128 8765", Now + 100)!);
        Assert.False(ready.Pins.Execute);
        Assert.True(ready.Defending);
        Assert.Equal(8765UL, ready.Pins.OldTarget);
        var strike = PlayerActionCommand.Parse(plan.Next($"strike {Now}", Now + 200)!);
        Assert.Equal(ready with { AttackTicks = Now, Pins = ready.Pins with { Execute = true } }, strike);
        Assert.Throws<InvalidOperationException>(() => plan.Next($"strike {Now}", Now + 250));
    }

    [Fact]
    public void DryRunCannotConfirmOrBypassPreflight()
    {
        var dry = new PlayerDefenseWindow(Args());
        dry.Next("ready 12 0", Now);
        Assert.Throws<InvalidDataException>(() => dry.Next($"strike {Now}", Now));
        var armed = new PlayerDefenseWindow(Args("--execute"));
        Assert.Throws<InvalidDataException>(() => armed.Next($"strike {Now}", Now));
        var close = new PlayerDefenseWindow(Args("--execute"));
        Assert.Null(close.Next("close", Now));
        Assert.Throws<InvalidOperationException>(() => close.Next("ready 12 0", Now));
    }

    [Theory]
    [InlineData("idle -1")]
    [InlineData("idle 0 1")]
    [InlineData("ready 1 -1")]
    [InlineData("ready 12 0\nstrike 1")]
    [InlineData("ready 1")]
    [InlineData("reload-draft 1")]
    [InlineData("4")]
    public void RejectsUnknownOrMalformedRequests(string line) =>
        Assert.Throws<InvalidDataException>(() => new PlayerDefenseWindow(Args("--execute")).Next(line, Now));

    [Fact]
    public void TimeoutAndReviewAndRequestLimitsAreIndependent()
    {
        var plan = new PlayerDefenseWindow(Args("--execute"));
        plan.Next("ready 12 0", Now);
        Assert.Throws<InvalidDataException>(() => plan.Next($"strike {Now}", Now + 6000001));
        Assert.Throws<InvalidOperationException>(() => new PlayerDefenseWindow(Args()).Next("idle 12", Now + 300000001));
        var flood = new PlayerDefenseWindow(Args());
        for (int i = 0; i < 64; i++) Assert.NotNull(flood.Next("idle 12", Now));
        Assert.Throws<InvalidOperationException>(() => flood.Next("idle 12", Now));
    }

    [Fact]
    public void CannotExecuteAnIdleCheckOrArmWithAnAttackOnStartup()
    {
        var args = Args("--execute");
        args[Array.IndexOf(args, "defend-4")] = "idle-check";
        Assert.Throws<InvalidDataException>(() => new PlayerDefenseWindow(args));
        Assert.Throws<InvalidDataException>(() => PlayerActionCommand.Parse(args.Where(a => a != "--standby").ToArray()));
        Assert.Throws<InvalidDataException>(() => new PlayerDefenseWindow(Args("--execute", "--attack-ticks", "1")));
        Assert.Throws<InvalidDataException>(() => new PlayerDefenseWindow(Args("--execute", "--execute")));
    }
}
