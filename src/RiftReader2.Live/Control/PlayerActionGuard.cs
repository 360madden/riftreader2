using System.Diagnostics;
using RiftReader2.Application;
using RiftReader2.Domain;

namespace RiftReader2.Live.Control;

internal sealed record PlayerActionObservation(bool Combat, ulong TargetKey, long Health,
    long MaximumHealth, ulong PlayerKey, DateTimeOffset SampledAtUtc);

// An authenticated observation that vetoes motion. Never use it as a combat
// preflight or turn an unavailable or inconsistent bracket into this signal.
internal sealed class PlayerIdleChangedException(PlayerActionObservation observation)
    : InvalidOperationException("combat-or-health-changed")
{
    internal PlayerActionObservation Observation { get; } = observation;
}

/// <summary>
/// Read-only candidate bracket for the pinned 1182 player. The caller owns
/// foreground, intervention and incoming-event checks. No input is issued.
/// </summary>
internal static class PlayerActionGuard
{
    private static readonly TimeSpan Limit = TimeSpan.FromMilliseconds(500);

    internal static async Task<PlayerActionObservation> ReadAsync(int pid, long startTicks,
        string expectedSha256, ulong playerKey, long maximumHealth, bool defending, CancellationToken token,
        VerifiedNativeExecutablePin? executable = null, bool reportIdleChange = false)
    {
        token.ThrowIfCancellationRequested();
        if (pid <= 0 || startTicks <= 0 || !CurrentBuildPlayerLookup.Is1182(expectedSha256)
            || playerKey == 0 || maximumHealth is <= 0 or > int.MaxValue
            || reportIdleChange && (executable is null || defending))
            throw new InvalidDataException("Exact build 1182, player and maximum health are required.");

        var started = DateTimeOffset.UtcNow;
        var elapsed = Stopwatch.StartNew();
        const string build = CurrentBuildPlayerLookup.Build1182Sha256;
        await using var lease = await NativeReadFileLease.AcquireAsync(pid, startTicks, build, Limit, token);
        await using var session = await WindowsNativeMemorySession.OpenAsync(pid, startTicks, build, executable, token);
        return await ReadInSessionAsync(session, pid, startTicks, playerKey, maximumHealth,
            defending, token, started, elapsed, reportIdleChange);
    }

    // A move-key trace worker waits for Begin() while its caller borrows the
    // exact same session. Do not open a second lease or race the trace reader.
    internal static Task<PlayerActionObservation> ReadIdleInSessionAsync(
        IReadOnlyNativeMemorySession session, int pid, long startTicks, ulong playerKey,
        long maximumHealth, CancellationToken token) =>
        ReadInSessionAsync(session, pid, startTicks, playerKey, maximumHealth,
            false, token, DateTimeOffset.UtcNow, Stopwatch.StartNew(), reportIdleChange: true);

    private static async Task<PlayerActionObservation> ReadInSessionAsync(
        IReadOnlyNativeMemorySession session, int pid, long startTicks, ulong playerKey, long maximumHealth,
        bool defending, CancellationToken token, DateTimeOffset started, Stopwatch elapsed, bool reportIdleChange)
    {
        var identity = session.Identity;
        if (pid <= 0 || startTicks <= 0 || playerKey == 0 || maximumHealth is <= 0 or > int.MaxValue
            || identity.ProcessId != pid || identity.ProcessStartUtcTicks != startTicks
            || !CurrentBuildPlayerLookup.Is1182(identity.ExecutableSha256))
            throw new InvalidDataException("Player observation process changed.");

        token.ThrowIfCancellationRequested();
        var before = CurrentBuildPlayerContextCandidateReader.Read(session);
        token.ThrowIfCancellationRequested();
        var vitals = CurrentBuildVitalsCandidateReader.Read(session);
        token.ThrowIfCancellationRequested();
        var after = CurrentBuildPlayerContextCandidateReader.Read(session);
        if (await session.RevalidateAsync(token) is not null || identity != session.Identity)
            throw new InvalidDataException("Player observation identity changed during capture.");
        token.ThrowIfCancellationRequested();
        return Validate(identity, playerKey, maximumHealth, defending, before, vitals, after,
            started, DateTimeOffset.UtcNow, elapsed.Elapsed, reportIdleChange);
    }

    internal static PlayerActionObservation Validate(NativeProcessIdentity identity, ulong playerKey,
        long maximumHealth, bool defending, CurrentBuildPlayerContextObservation before,
        CurrentBuildVitalsObservation vitals, CurrentBuildPlayerContextObservation after,
        DateTimeOffset started, DateTimeOffset completed, TimeSpan elapsed, bool reportIdleChange = false)
    {
        if (!CurrentBuildPlayerLookup.Is1182(identity.ExecutableSha256)
            || identity.ProcessId <= 0 || identity.ProcessStartUtcTicks <= 0
            || identity.ProcessStartUtcTicks >= started.UtcTicks
            || before.Identity != identity || vitals.Identity != identity || after.Identity != identity
            || playerKey == 0 || before.UnitKey != playerKey || after.UnitKey != playerKey
            || vitals.UnitKey != playerKey || before.Entity == 0 || before.Owner == 0
            || before.HealthComponent == 0 || before.Entity != after.Entity
            || before.Owner != after.Owner || before.HealthComponent != after.HealthComponent)
            throw new InvalidDataException("Player observation owner changed or unavailable.");

        var wall = completed - started;
        if (elapsed <= TimeSpan.Zero || elapsed > Limit || wall > Limit
            || (elapsed - wall).Duration() > TimeSpan.FromMilliseconds(100)
            || started > before.StartedAtUtc || before.StartedAtUtc >= before.CompletedAtUtc
            || before.CompletedAtUtc > vitals.StartedAtUtc || vitals.StartedAtUtc >= vitals.CompletedAtUtc
            || vitals.CompletedAtUtc > after.StartedAtUtc || after.StartedAtUtc >= after.CompletedAtUtc
            || after.CompletedAtUtc > completed)
            throw new InvalidDataException("Player observation is stale or out of order.");

        var expectedCombat = reportIdleChange ? before.CombatCandidate : defending;
        var target = RequireContext(before, expectedCombat);
        if (RequireContext(after, expectedCombat) != target
            || reportIdleChange && (defending || target != 0))
            throw new InvalidDataException("Player selection changed across the health observation.");

        // CalculateHealth has already checked revisions, clocks and caps. Its
        // regeneration baseline may predate a full current health candidate.
        var health = vitals.Health;
        if (maximumHealth is <= 0 or > int.MaxValue || health.Status != "calculated-candidate"
            || health.UnavailableReason is not null || health.Maximum != maximumHealth
            || health.Current is not long current || current <= 0 || current > maximumHealth
            || (!reportIdleChange && !defending && current != maximumHealth))
            throw new InvalidDataException("Player health unavailable or outside the required state.");

        // Age the entire bracket at dispatch, including the first combat read.
        var sample = new PlayerActionObservation(after.CombatCandidate, target, current, maximumHealth,
            playerKey, before.StartedAtUtc);
        if (reportIdleChange && (sample.Combat || current < maximumHealth))
            throw new PlayerIdleChangedException(sample);
        return sample;
    }

    private static ulong RequireContext(CurrentBuildPlayerContextObservation context, bool defending)
    {
        if (context.RawLevel != 45 || context.LevelStatus != "numeric-getter-and-presentation-candidate"
            || context.CachedContext != context.HealthComponent
            || context.RawCalling != 1 || context.CallingCandidate != "warrior"
            || context.CombatStatus != "raw-byte-candidate"
            || context.RawCombat != (defending ? 1 : 0) || context.CombatCandidate != defending)
            throw new InvalidDataException("Player level, calling or combat state is unconfirmed.");

        // A confirmed zero is distinct from an unavailable or overridden selection.
        if (context.TargetKeyCandidate is not ulong key || key != context.RawFallbackKey
            || context.TargetStatus != (key == 0 ? "raw-getter-zero-candidate" : "fallback-key-candidate")
            || context.TargetUnitIdCandidate != (key == 0 ? null : $"u{key:X16}"))
            throw new InvalidDataException("Player selection is unconfirmed.");
        return key;
    }
}
