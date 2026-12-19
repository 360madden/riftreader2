using System.Globalization;
using RiftReader2.Application;
using RiftReader2.Live.Control;

namespace RiftReader2.Live.Tests;

public sealed class PlayerActionCommandTests
{
    private const string Nonce = "12345678901234567890abcdef012345";
    private static readonly DateTimeOffset Now = DateTimeOffset.UtcNow;
    private static string[] Args(string operation, params string[] extra) =>
        ["--expected-host","LEGION","--pid","5","--expect-start-ticks","100",
         "--expect-sha256",CurrentBuildPlayerLookup.Build1182Sha256,"--expect-hwnd","0x8",
         "--expect-player-key","42","--expect-target-key","0","--max-health","18208",
         "--owner-pid","9","--owner-start-ticks","20","--stop-file",Path.GetFullPath("strike.stop"),
         "--operation",operation,"--review-ticks",Now.AddSeconds(-1).UtcTicks.ToString(CultureInfo.InvariantCulture),
         "--expect-input-tick","12",..extra];

    [Fact]
    public async Task HelpDoesNotTouchDesktop()
    {
        using var output = new StringWriter();
        Assert.Equal(0, await PlayerActionCommand.RunAsync(["--help"], new CancellationToken(true), output));
        Assert.Contains("--attack-ticks", output.ToString());
        Assert.Contains("confirm-bind", output.ToString());
    }

    [Fact]
    public void ConsoleIsExactAndDoesNotSubmitADraft()
    {
        Assert.Equal("/reloadui", PlayerActionCommand.Draft(null));
        Assert.Equal("/rr2surv bind " + Nonce, PlayerActionCommand.Draft(Nonce));
        foreach (var bad in new[] { Nonce[..31], Nonce.ToUpperInvariant(), Nonce + " ", Nonce[..31] + "\r", Nonce[..31] + "g" })
            Assert.Throws<InvalidDataException>(() => PlayerActionCommand.Draft(bad));
        foreach (var op in new[] { "bind-draft", "confirm-bind" })
        {
            Assert.Throws<InvalidDataException>(() => PlayerActionCommand.Parse(Args(op)));
            var opts = PlayerActionCommand.Parse(Args(op, "--nonce", Nonce));
            Assert.False(opts.Pins.Execute);
            Assert.Equal(op == "bind-draft", opts.Drafting);
        }
    }

    [Theory]
    [InlineData("open-chat", "--operation", "defend-4")]
    [InlineData("confirm-reload", "--nonce", Nonce)]
    [InlineData("reload-draft", "--text", "/say abc")]
    [InlineData("defend-4", "--key", "2")]
    [InlineData("defend-4", "--attack-ticks", "42")]
    [InlineData("confirm-bind", "--nonce", "")]
    [InlineData("unknown", "--json", "--execute")]
    public void RejectUnknownOrOverbroadOperation(string op, string flag, string value) =>
        Assert.Throws<InvalidDataException>(() => PlayerActionCommand.Parse(Args(op, flag, value)));

    [Fact]
    public void DefenseNeedsFreshAttackAndExactPins()
    {
        Assert.Throws<InvalidDataException>(() => PlayerActionCommand.Parse(Args("defend-4", "--execute")));
        var opts = PlayerActionCommand.Parse(Args("defend-4", "--execute", "--attack-ticks", Now.UtcTicks.ToString(CultureInfo.InvariantCulture)));
        var sample = new PlayerActionObservation(true, 0, 17939, 18208, 42, Now);
        PlayerActionCommand.Validate(opts, sample, Now, 12);
        foreach (var invalid in new[]{opts with{AttackTicks=Now.AddSeconds(-1.1).UtcTicks},
            opts with{AttackTicks=Now.UtcTicks+1},opts with{ReviewTicks=Now.AddSeconds(-31).UtcTicks},
            opts with{ReviewTicks=Now.UtcTicks+1},opts with{InputTick=11}})
            Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(invalid, sample, Now, 12));
        foreach (var invalid in new[]{sample with{Combat=false},sample with{PlayerKey=53}, sample with{TargetKey=53},
            sample with{Health=0},sample with{SampledAtUtc=Now.AddMilliseconds(-251)},sample with{MaximumHealth=18209}})
            Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(opts, invalid, Now, 12));
    }

    [Fact]
    public void ConsoleRefusesCombatAndPartialHealth()
    {
        var opts = PlayerActionCommand.Parse(Args("open-chat", "--execute"));
        var sample = new PlayerActionObservation(false, 0, 18208, 18208, 42, Now);
        PlayerActionCommand.Validate(opts, sample, Now, 12);
        Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(opts, sample with { Combat = true }, Now, 12));
        Assert.Throws<InvalidOperationException>(() => PlayerActionCommand.Validate(opts, sample with { Health = 18207 }, Now, 12));
    }

    [Theory]
    [InlineData("4", '4', 5)]
    [InlineData("enter", '\r', 28)]
    public async Task DedicatedPulseChecksStopAndReleasesExactlyOnce(string key, char code, int scan)
    {
        Assert.Equal(scan, WindowsControlDesktop.ScanCodeFor(code));
        Assert.Throws<InvalidDataException>(() => BoundedControlExecutor.Validate(new([key], 40)));
        foreach (bool abort in new[] { false, true })
        {
            int downs = 0, ups = 0;
            var input = new TargetCycleCommand.PulseInput(() => abort && downs > 0 ? "stop-file-requested" : null,
                () => downs > ups ? [key] : [], () => ++downs, () => ++ups, expectedKey: key);
            var executor = new BoundedControlExecutor(input);
            var result = key == "4" ? await executor.TapDefensiveStrikeAsync() : await executor.TapConsoleEnterAsync();
            Assert.Equal(!abort, result.DeliverySucceeded);
            Assert.True(result.ReleaseSucceeded);
            Assert.True(input.Released);
            Assert.Equal(1, downs);
            Assert.Equal(1, ups);
        }
    }

    [Fact]
    public async Task LateSafetyProbeCannotLeaveAStaleAdmission()
    {
        var opts = PlayerActionCommand.Parse(Args("defend-4", "--execute", "--attack-ticks",
            Now.UtcTicks.ToString(CultureInfo.InvariantCulture)));
        var sample = new PlayerActionObservation(true, 0, 18208, 18208, 42, Now);
        var now = Now;
        int calls = 0;
        var input = new TargetCycleCommand.PulseInput(() => { now = Now.AddSeconds(1); return null; },
            () => [], () => ++calls, () => ++calls, expectedKey: "4",
            finalCheck: () => PlayerActionCommand.Validate(opts, sample, now, 12));
        var result = await new BoundedControlExecutor(input).TapDefensiveStrikeAsync();
        Assert.False(result.DeliverySucceeded);
        Assert.False(input.Attempted);
        Assert.Equal(0, calls);
    }

    [Fact]
    public async Task VetoDuringValidationNeverReleasesOperatorKey()
    {
        bool held = false;
        int calls = 0;
        var input = new TargetCycleCommand.PulseInput(() => null, () => held ? ["4"] : [], () => ++calls, () => ++calls, () => held = true, "4");
        var result = await new BoundedControlExecutor(input).TapDefensiveStrikeAsync();
        Assert.False(result.DeliverySucceeded);
        Assert.False(input.Attempted);
        Assert.Equal(0, calls);
    }
}
