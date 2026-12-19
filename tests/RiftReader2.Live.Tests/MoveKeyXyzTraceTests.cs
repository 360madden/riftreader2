using System.Text.Json;
using RiftReader2.Live.Control;
using static RiftReader2.Live.Control.MoveKeyCommand;

namespace RiftReader2.Live.Tests;

public sealed class MoveKeyXyzTraceTests
{
    private static string[] Args => ["--pid", "123", "--expect-start-ticks", "123456",
        "--expect-sha256", CurrentBuildPlayerLookup.Build1182Sha256,
        "--expect-hwnd", "0x123", "--key", "s", "--hold-ms", "200", "--no-focus",
        "--measure-xyz", "--xyz-settle-ms", "450", "--json", "--trace-xyz"];

    [Fact]
    public void TraceOnlyOptsIntoExistingTranslationGate()
    {
        var request = Parse(Args);
        Assert.True(request.TraceXyz);
        Assert.False(request.Execute);
        Assert.False(Parse(Args[..^1]).TraceXyz);
        ValidateMeasurementBuild(request, CurrentBuildPlayerLookup.Build1182Sha256);
        Assert.Throws<InvalidDataException>(() =>
            ValidateMeasurementBuild(request, CurrentBuildPlayerLookup.GameSha256));
        foreach (var flag in new[] { "--measure-xyz", "--json", "--expect-sha256", "--xyz-settle-ms" })
        {
            var args = Args.ToList();
            args.RemoveRange(args.IndexOf(flag), flag is "--expect-sha256" or "--xyz-settle-ms" ? 2 : 1);
            Assert.Throws<InvalidDataException>(() => Parse(args.ToArray()));
        }
        Assert.Throws<InvalidDataException>(() => Parse([.. Args, "--trace-xyz"]));
        Assert.Throws<InvalidOperationException>(() => Parse([.. Args, "--measure-actor-pose"]));
        Assert.Throws<InvalidOperationException>(() => Parse(Args.Where(x => x != "--no-focus").ToArray()));
        foreach (var old in new[] { "s", "200" })
            Assert.Throws<InvalidOperationException>(() =>
                Parse(Args.Select(x => x == old ? (old == "s" ? "d" : "301") : x).ToArray()));
    }

    private static readonly DateTimeOffset Epoch = DateTimeOffset.UnixEpoch;
    private static XyzSample Point(int time, string key = "42") =>
        new(Epoch.AddMilliseconds(time), Epoch.AddMilliseconds(time + 1), key, time, 2, 3);
    private static KeySendEvent[] Events =>
    [
        new("s", "key-down", Epoch.AddMilliseconds(5), Epoch.AddMilliseconds(6), 1, true, 5, 6),
        new("s", "key-up", Epoch.AddMilliseconds(50), Epoch.AddMilliseconds(51), 1, true, long.MaxValue - 1, long.MaxValue)
    ];

    [Fact]
    public void RequiresBothClocksInsideTheSameWindow()
    {
        var down = Events[0];
        var up = Events[1] with { MonotonicStartTick = 50, MonotonicEndTick = 51 };
        Assert.Equal("held", MoveKeyXyzTrace.Phase(Point(10), 10, 11, down, up));
        Assert.Equal("other", MoveKeyXyzTrace.Phase(Point(6), 10, 11, down, up));
        Assert.Equal("other", MoveKeyXyzTrace.Phase(Point(10), 10, 50, down, up));
        Assert.Equal("other", MoveKeyXyzTrace.Phase(Point(49), 10, 11, down, up));
        Assert.Equal("other", MoveKeyXyzTrace.Phase(Point(52), 51, 53, down, up));
        Assert.Equal("settling", MoveKeyXyzTrace.Phase(Point(52), 52, 53, down, up));
    }

    [Fact]
    public async Task FailedOrCancelledStartupCannotProduceBefore()
    {
        await using var failed = new MoveKeyXyzTrace(
            () => throw new InvalidDataException("wrong player"), default);
        await Assert.ThrowsAsync<InvalidDataException>(() => failed.Before);
        await using var cancelled = new MoveKeyXyzTrace(
            () => Task.FromResult(Point(1)), new CancellationToken(true));
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => cancelled.Before);
    }

    [Fact]
    public async Task DisposalBeforeDispatchOnlyReadsOnce()
    {
        int count = 0;
        var trace = new MoveKeyXyzTrace(() => Task.FromResult(Point(++count)), default);
        Assert.Equal(Point(1), await trace.Before);
        await trace.DisposeAsync();
        Assert.Equal(1, count);
    }

    [Fact]
    public async Task PendingReadIsDrainedAndOnlyReleasedWindowIsReported()
    {
        int count = 0;
        var entered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var pending = new TaskCompletionSource<XyzSample>(TaskCreationOptions.RunContinuationsAsynchronously);
        await using var trace = new MoveKeyXyzTrace(() =>
        {
            if (++count == 1) return Task.FromResult(Point(1));
            entered.TrySetResult();
            return pending.Task;
        }, default);
        var first = await trace.Before;
        trace.Begin();
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(5));
        var drain = trace.StopAsync();
        Assert.False(drain.IsCompleted);
        pending.SetResult(Point(10) with { CaptureAttempts = 2 });
        await drain;
        Assert.Equal(2, count);
        var feedback = CompareXyz(first, Point(100));
        Assert.Empty(trace.Summarize(false, Events, feedback).Samples);
        Assert.Empty(trace.Summarize(true, [], feedback).Samples);
        Assert.Empty(trace.Summarize(true, Events, null).Samples);
        var receipt = trace.Summarize(true, Events, feedback);
        Assert.Equal("candidate", receipt.Status);
        Assert.Equal("held", Assert.Single(receipt.Samples).Phase);
        var encoded = JsonSerializer.SerializeToElement(receipt, JsonSerializerOptions.Web);
        Assert.Equal("rr2.move-key-xyz-trace/1", encoded.GetProperty("schema").GetString());
        Assert.Equal("42", encoded.GetProperty("samples")[0].GetProperty("unitKey").GetString());
        Assert.Equal(2, encoded.GetProperty("samples")[0].GetProperty("captureAttempts").GetInt32());
        Assert.False(encoded.GetProperty("gameResponseVerified").GetBoolean());
    }

    [Theory]
    [InlineData("owner")]
    [InlineData("clock")]
    [InlineData("error")]
    public async Task PostDispatchFailureStaysInTraceReceipt(string failure)
    {
        int count = 0;
        var entered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        await using var trace = new MoveKeyXyzTrace(() =>
        {
            if (++count == 1) return Task.FromResult(Point(1));
            entered.TrySetResult();
            return failure switch
            {
                "owner" => Task.FromResult(Point(10, "other")),
                "clock" => Task.FromResult(Point(2)),
                _ => throw new InvalidDataException("invalidated")
            };
        }, default);
        var first = await trace.Before;
        trace.Begin();
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(5));
        await trace.StopAsync();
        var receipt = trace.Summarize(true, Events, CompareXyz(first, Point(100)));
        Assert.Equal("unavailable", receipt.Status);
        Assert.NotNull(receipt.Reason);
        Assert.Empty(receipt.Samples);
        Assert.Equal(2, count);
        var insertion = new { releaseSucceeded = true, windowsInputInserted = true };
        using var result = JsonDocument.Parse(SerializeReceipt(true, insertion, receipt));
        Assert.True(result.RootElement.GetProperty("releaseSucceeded").GetBoolean());
        Assert.True(result.RootElement.GetProperty("windowsInputInserted").GetBoolean());
        Assert.Equal("unavailable", result.RootElement.GetProperty("xyzTrace").GetProperty("status").GetString());
        using var plain = JsonDocument.Parse(SerializeReceipt(true, insertion, null));
        Assert.False(plain.RootElement.TryGetProperty("xyzTrace", out _));
    }
}
