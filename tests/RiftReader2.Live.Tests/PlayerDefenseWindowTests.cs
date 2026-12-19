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
