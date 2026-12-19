using System.Diagnostics;
using static RiftReader2.Live.Control.MoveKeyCommand;

namespace RiftReader2.Live.Control;

/// <summary>
/// Single sequential reader. No queue shared with key dispatch, target checks or release.
/// Stop and join the worker before reusing its session or releasing the native lease.
/// </summary>
internal sealed class MoveKeyXyzTrace : IAsyncDisposable
{
    internal sealed record Sample(DateTimeOffset StartedAtUtc, DateTimeOffset CompletedAtUtc,
        string UnitKey, float X, float Y, float Z, string Phase, int CaptureAttempts = 1);
    internal sealed record Receipt(string Status, string? Reason, Sample[] Samples)
    {
        public string Schema => "rr2.move-key-xyz-trace/1";
        public bool GameResponseVerified => false;
    }

    private readonly TaskCompletionSource<XyzSample> ready = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private readonly TaskCompletionSource<bool> start = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private readonly TaskCompletionSource stop = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private readonly List<(XyzSample Point, long Begin, long End)> readings = [];
    private readonly Task worker;
    private volatile string? error;

    internal MoveKeyXyzTrace(Func<Task<XyzSample>> capture, CancellationToken token,
        CancellationTokenSource? abortHold = null)
    {
        // Do not pass token to Task.Run. Even on early cancellation, complete ready.
        worker = Task.Run(async () =>
        {
            try
            {
                token.ThrowIfCancellationRequested();
                var before = await capture();
                token.ThrowIfCancellationRequested();
                ready.SetResult(before);
                if (!await start.Task.WaitAsync(token)) return;
                var clock = Stopwatch.StartNew();
                var previous = before.CompletedAtUtc;
                while (readings.Count < 30 && clock.ElapsedMilliseconds < 800)
                {
                    token.ThrowIfCancellationRequested();
                    if (stop.Task.IsCompleted) break;
                    long begin = Stopwatch.GetTimestamp();
                    var point = await capture();
                    long end = Stopwatch.GetTimestamp();
                    if (point.UnitKey != before.UnitKey || point.StartedAtUtc <= previous
                        || point.CompletedAtUtc < point.StartedAtUtc)
                        throw new InvalidDataException("XYZ trace owner or time order changed.");
                    readings.Add((point, begin, end));
                    previous = point.CompletedAtUtc;
                    await Task.WhenAny(stop.Task, Task.Delay(20, token));
                }
            }
            catch (Exception ex)
            {
                error = ex.Message;
                ready.TrySetException(ex);
                // Signal the existing release watchdog without waiting on
                // the executor or touching the input from this worker.
                abortHold?.Cancel();
            }
        });
    }

    internal Task<XyzSample> Before => ready.Task;
    internal bool Failed => error is not null;
    internal void Begin() => start.SetResult(true);

    internal async Task StopAsync()
    {
        start.TrySetResult(false);
        stop.TrySetResult();
        await worker;
    }

    public async ValueTask DisposeAsync() => await StopAsync();

    internal static string Phase(XyzSample point, long begin, long end,
        KeySendEvent down, KeySendEvent up)
    {
        if (begin > down.MonotonicEndTick && end < up.MonotonicStartTick
            && point.StartedAtUtc > down.CallCompletedAtUtc && point.CompletedAtUtc < up.CallStartedAtUtc)
            return "held";
        if (begin > up.MonotonicEndTick && point.StartedAtUtc > up.CallCompletedAtUtc)
            return "settling";
        return "other";
    }

    internal Receipt Summarize(bool released, KeySendEvent[] events, XyzFeedback? feedback)
    {
        if (!worker.IsCompletedSuccessfully || error is not null || !released
            || feedback is not { Status: "candidate-native-xyz-feedback", AfterXYZ: { } after }
            || events is not [{ Phase: "key-down", Inserted: true } down, { Phase: "key-up", Inserted: true } up]
            || down.Key != up.Key || down.MonotonicEndTick >= up.MonotonicStartTick
            || down.CallCompletedAtUtc >= up.CallStartedAtUtc || readings.Count == 0
            || readings[^1].Point.CompletedAtUtc >= after.StartedAtUtc)
            return new("unavailable", error ?? "No verified trace window.", []);
        return new("candidate", null, readings.Select(r => new Sample(
            r.Point.StartedAtUtc, r.Point.CompletedAtUtc, r.Point.UnitKey,
            r.Point.X, r.Point.Y, r.Point.Z, Phase(r.Point, r.Begin, r.End, down, up),
            r.Point.CaptureAttempts)).ToArray());
    }
}
