using System.Buffers.Binary;
using RiftReader2.Domain;
using RiftReader2.Live.Control;

namespace RiftReader2.Live.Tests;

public sealed class PlayerActionGuardTests
{
    private const ulong Player = 42;
    private const long Maximum = 18208;
    private static readonly DateTimeOffset Start = new(2026, 12, 19, 12, 0, 0, TimeSpan.Zero);
    private static readonly NativeProcessIdentity Identity = new(123, Start.AddMinutes(-1).UtcTicks,
        "rift_x64.exe", CurrentBuildPlayerLookup.Build1182Sha256, 0x140000000, 0x4000000);

    private static CurrentBuildPlayerContextObservation Context(int offset, bool defending = false,
        ulong target = 0) => new(Identity, Start.AddMilliseconds(offset), Start.AddMilliseconds(offset + 1),
            Player, 100, 200, 300, 200, target,
            target == 0 ? "raw-getter-zero-candidate" : "fallback-key-candidate", target,
            target == 0 ? null : $"u{target:X16}", 45, "numeric-getter-and-presentation-candidate",
            defending ? (byte)1 : (byte)0, "raw-byte-candidate", defending, 1, "warrior");

    private static CurrentBuildVitalsObservation Vitals(long health = Maximum) =>
        new(Identity, Start.AddMilliseconds(3), Start.AddMilliseconds(4), Player,
            new("calculated-candidate", null, health, Maximum), new("unavailable", "optional"));

    private static PlayerActionObservation Check(bool defending = false,
        CurrentBuildPlayerContextObservation? before = null, CurrentBuildVitalsObservation? vitals = null,
        CurrentBuildPlayerContextObservation? after = null, int elapsed = 7, int wall = 7) =>
        PlayerActionGuard.Validate(Identity, Player, Maximum, defending, before ?? Context(1, defending),
            vitals ?? Vitals(), after ?? Context(5, defending), Start, Start.AddMilliseconds(wall),
            TimeSpan.FromMilliseconds(elapsed));

    [Fact]
    public void SetupRequiresFullCalculatedHealthAndNoCombat()
    {
        var observed = Check();
        Assert.Equal(new PlayerActionObservation(false, 0, Maximum, Maximum, Player, Start.AddMilliseconds(1)),
            observed);
        Assert.Throws<InvalidDataException>(() => Check(vitals: Vitals(Maximum - 1)));
        Assert.Throws<InvalidDataException>(() => Check(before: Context(1, true)));
        Assert.Throws<InvalidDataException>(() => Check(after: Context(5, true)));
    }

    [Fact]
    public void DefenseRequiresBothCombatObservationsAndPositiveHealthWithoutNeedingSelection()
    {
        var observed = Check(true, vitals: Vitals(1));
        Assert.True(observed.Combat);
        Assert.Equal(0UL, observed.TargetKey);
        Assert.Equal(1, observed.Health);
        Assert.Throws<InvalidDataException>(() => Check(true, before: Context(1)));
        Assert.Throws<InvalidDataException>(() => Check(true, after: Context(5)));
        Assert.Throws<InvalidDataException>(() => Check(true, vitals: Vitals(0)));
    }

    [Fact]
    public void RetainedRegenerationInputsUseCalculatedCurrentAndRejectUnsynchronizedRevision()
    {
        // LEGION veto-02 inputs, replayed through the same bounded calculator.
        var raw = new byte[128];
        var cache = new byte[8];
        BinaryPrimitives.WriteInt64LittleEndian(raw.AsSpan(0x48), 17749);
        BinaryPrimitives.WriteInt64LittleEndian(raw.AsSpan(0x50), Maximum);
        BinaryPrimitives.WriteInt64LittleEndian(raw.AsSpan(0x60), 15271);
        BinaryPrimitives.WriteInt32LittleEndian(raw.AsSpan(0x68), 62);
        BinaryPrimitives.WriteSingleLittleEndian(raw.AsSpan(0x6C), 1);
        BinaryPrimitives.WriteSingleLittleEndian(raw.AsSpan(0x70), 1);
        BinaryPrimitives.WriteInt32LittleEndian(cache, 62);
        BinaryPrimitives.WriteSingleLittleEndian(cache.AsSpan(4), 9932.746f);
        CurrentBuildVitalsObservation At(float gameClock) => Vitals() with
        {
            Health = CurrentBuildVitalsCandidateReader.CalculateHealth(raw, cache, gameClock)
        };
        Assert.Equal(Maximum, Check(vitals: At(9962.213f)).Health);
        Assert.Throws<InvalidDataException>(() => Check(vitals: At(9932.746f)));
        BinaryPrimitives.WriteInt32LittleEndian(cache, 63);
        Assert.Throws<InvalidDataException>(() => Check(vitals: At(9962.213f)));
    }

    [Fact]
    public void MissingOrInconsistentHealthIsNeverAdmitted()
    {
        var hp = Vitals().Health;
        foreach (var invalid in new[]
        {
            hp with { Status = "unavailable" }, hp with { UnavailableReason = "unknown" },
            hp with { Current = null }, hp with { Maximum = null }, hp with { Current = -1 },
            hp with { Current = Maximum + 1 }, hp with { Maximum = Maximum + 1 }
        })
            Assert.Throws<InvalidDataException>(() => Check(true, vitals: Vitals() with { Health = invalid }));
    }

    [Fact]
    public void SelectionMustBeKnownAndRemainIdentical()
    {
        var before = Context(1, true, 84);
        var after = Context(5, true, 84);
        Assert.Equal(84UL, Check(true, before, after: after).TargetKey);
        foreach (var invalid in new[]
        {
            Context(5, true), Context(5, true, 85), after with { TargetStatus = "override-unavailable" },
            after with { TargetKeyCandidate = null }, after with { TargetUnitIdCandidate = null },
            after with { RawFallbackKey = 9 }
        })
            Assert.Throws<InvalidDataException>(() => Check(true, before, after: invalid));
    }

    [Fact]
    public void PlayerOwnerEpochAndStateMustAgreeOnBothSides()
    {
        var after = Context(5);
        foreach (var invalid in new[]
        {
            after with { Identity = Identity with { ProcessStartUtcTicks = 1 } },
            after with { UnitKey = Player + 1 }, after with { Entity = 101 }, after with { Owner = 301 },
            after with { HealthComponent = 201 }, after with { CachedContext = 0 },
            after with { RawLevel = 44 }, after with { LevelStatus = "alternate-component-unavailable" },
            after with { RawCalling = 2 }, after with { CallingCandidate = null },
            after with { CombatStatus = "unavailable" }, after with { CombatCandidate = true },
            after with { RawCombat = 2 }
        })
            Assert.Throws<InvalidDataException>(() => Check(after: invalid));
        Assert.Throws<InvalidDataException>(() => Check(vitals: Vitals() with { UnitKey = 7 }));
        Assert.Throws<InvalidDataException>(() => Check(vitals: Vitals() with
        {
            Identity = Identity with { ExecutableSha256 = CurrentBuildPlayerLookup.GameSha256 }
        }));
    }

    [Fact]
    public void AnInternallyConsistentOlderBuildIsStillRejected()
    {
        var old = Identity with { ExecutableSha256 = CurrentBuildPlayerLookup.UpdatedGameSha256 };
        Assert.Throws<InvalidDataException>(() => PlayerActionGuard.Validate(old, Player, Maximum, false,
            Context(1) with { Identity = old }, Vitals() with { Identity = old },
            Context(5) with { Identity = old }, Start, Start.AddMilliseconds(7), TimeSpan.FromMilliseconds(7)));
    }

    [Fact]
    public void ReplayedOutOfOrderAndLateObservationsAreRejected()
    {
        Assert.Throws<InvalidDataException>(() => Check(before: Context(-1)));
        Assert.Throws<InvalidDataException>(() => Check(after: Context(1)));
        Assert.Throws<InvalidDataException>(() => Check(after: Context(7)));
        Assert.Throws<InvalidDataException>(() => Check(vitals: Vitals() with
        {
            CompletedAtUtc = Start.AddMilliseconds(3)
        }));
        Assert.Throws<InvalidDataException>(() => Check(elapsed: 501, wall: 501));
        Assert.Throws<InvalidDataException>(() => Check(elapsed: 250));
        Assert.Throws<InvalidDataException>(() => Check(wall: 250));
    }
}
