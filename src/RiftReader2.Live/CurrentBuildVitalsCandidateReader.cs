using System.Buffers.Binary;
using RiftReader2.Application;
using RiftReader2.Domain;

namespace RiftReader2.Live;

internal sealed record CurrentBuildVitalsOwnerSnapshot(ulong UnitKey, ulong ComponentAddress, Action VerifyUnchanged);
internal sealed record CurrentBuildVitalCandidate(string Status, string? UnavailableReason,
    long? Current = null, long? Maximum = null, object? Inputs = null);
internal sealed record CurrentBuildVitalsObservation(NativeProcessIdentity Identity,
    DateTimeOffset StartedAtUtc, DateTimeOffset CompletedAtUtc, ulong UnitKey,
    CurrentBuildVitalCandidate Health, CurrentBuildVitalCandidate Energy)
{
    public int? ResourceKindCandidate { get; init; }
    public CurrentBuildVitalCandidate Mana { get; init; } =
        new("unavailable", "not-mana-kind-three");
    public string Source => "native-process-memory";
    public string Qualification => "candidate-only; semantics/passive-freshness/restart-unverified";
}

/// <summary>
/// Exact-build passive HP/Mana/Energy candidate acquisition. The caller supplies the shared
/// current-player/dynamic-health-component snapshot; its required verification closure
/// must retain and compare the original lookup-path anchors across this capture.
/// No native getter is called and no revision, clock or reference count is written.
/// </summary>
internal static class CurrentBuildVitalsCandidateReader
{
    internal static CurrentBuildVitalsObservation Read(IReadOnlyNativeMemorySession session) =>
        Read(session, source =>
        {
            var snapshot = CurrentBuildPlayerLookup.Resolve(source);
            var component = snapshot.ResolveComponent(CurrentBuildPlayerLookup.IsUpdatedBuild(source.Identity.ExecutableSha256)
                ? 0x2F68850UL : 0x2F57850UL);
            return new(snapshot.PlayerKey, component, snapshot.VerifyUnchanged);
        });

    internal static CurrentBuildVitalsObservation Read(IReadOnlyNativeMemorySession session,
        Func<IReadOnlyNativeMemorySession, CurrentBuildVitalsOwnerSnapshot> resolveOwner)
    {
        ArgumentNullException.ThrowIfNull(session);
        ArgumentNullException.ThrowIfNull(resolveOwner);
        var identity = session.Identity;
        var build1182 = CurrentBuildPlayerLookup.Is1182(identity.ExecutableSha256);
        if (!CurrentBuildPlayerLookup.SupportsPlayerLookup(identity.ExecutableSha256) || identity.ProcessId <= 0 ||
            identity.ProcessStartUtcTicks <= 0 || identity.ModuleSize <
                (build1182 ? 0x355A048UL : CurrentBuildPlayerLookup.IsUpdatedBuild(identity.ExecutableSha256) ? 0x3572B38UL : 0x35AEB88UL))
            throw new InvalidDataException("Current-build vitals require exact build and process epoch.");
        var started = DateTimeOffset.UtcNow;
        var owner = resolveOwner(session);
        ArgumentNullException.ThrowIfNull(owner.VerifyUnchanged);
        if (owner.UnitKey == 0) throw new InvalidDataException("Missing current-player owner.");
        var anchors = new List<(ulong Address, byte[] Bytes)>();
        byte[] Take(ulong address, int length, bool bracket = true,
            List<(ulong Address, byte[] Bytes)>? group = null)
        {
            if (address < 0x10000 || length is < 1 or > 4096 || address > 0x7FFF_FFFF_FFFFUL - (ulong)length)
                throw new InvalidDataException("Vitals range is outside bounded user memory.");
            var result = session.Read(address, length);
            if (result.Status != "success" || result.Bytes.Length != length)
                throw new InvalidDataException("Vitals memory is unavailable or incomplete.");
            if (bracket) (group ?? anchors).Add((address, result.Bytes.ToArray()));
            return result.Bytes;
        }
        ulong Ptr(ulong address) => Pointer(U64(Take(address, 8)));
        var component = Pointer(owner.ComponentAddress);
        var module = Pointer(identity.ModuleBaseAddress);
        var clockOwner = Ptr(checked(module +
            (build1182 ? 0x33D9930UL : CurrentBuildPlayerLookup.IsUpdatedBuild(identity.ExecutableSha256) ? 0x33EDA70UL : 0x33DC2B0UL)));
        // Clock itself may advance normally; bracket the pointer, not its value.
        var clock = F32(Take(checked(clockOwner + 0x18), 4, false));
        // The HP owner pointer and HP cache are adjacent in this exact build.
        // Keep the full pair under one before/after anchor rather than four native reads.
        var healthOwnerAndCache = Take(checked(component + 0x28), 16);
        var healthOwner = Pointer(U64(healthOwnerAndCache));
        var container = Ptr(checked(healthOwner + 0x40));
        var healthRecord = Ptr(checked(container + 0x640));
        var healthRaw = Take(healthRecord, 128);
        var hpCache = healthOwnerAndCache[8..16];
        if (build1182)
            CheckType(healthRaw, 0x2C1F008, 0x20C1790, 0x355A040, 0x2C279E0, 0x20EF470);
        else if (CurrentBuildPlayerLookup.IsUpdatedBuild(identity.ExecutableSha256))
            CheckType(healthRaw, 0x2C2B330, 0x20C7AC0, 0x3572B30, 0x2C3A098, 0x20F8D10);
        else
            CheckType(healthRaw, 0x2C0EE88, 0x20CCC60, 0x355F430, 0x2C281B0, 0x20F2480);
        var health = CalculateHealth(healthRaw, hpCache, clock);
        if (build1182 || CurrentBuildPlayerLookup.IsUpdatedBuild(identity.ExecutableSha256))
        {
            // Optional resource reads cannot invalidate independent HP. Bracket kind across
            // the full field acquisition, then validate the original HP/player/epoch below.
            int? resourceKind = null;
            CurrentBuildVitalCandidate updatedMana = new("unavailable", "resource-kind-unavailable");
            CurrentBuildVitalCandidate updatedEnergy = new("unavailable", "resource-kind-unavailable");
            try
            {
                var kindOwnerAddress = checked(component + 0x40);
                var kindOwnerRaw = Take(kindOwnerAddress, 8, false);
                var resourceOwner = Pointer(U64(kindOwnerRaw));
                var kindAddress = checked(resourceOwner + 0x168);
                var kindRaw = Take(kindAddress, 4, false);
                var candidate = I32(kindRaw);
                if (candidate is >= 0 and <= 16)
                {
                    CurrentBuildVitalCandidate field = new("unavailable", "not-mana-kind-three");
                    CurrentBuildVitalCandidate energyField = new("unavailable", "not-energy-kind-four");
                    // HP has its own fingerprint. Never follow the older mana or
                    // energy descriptor chains just because the resource kind matches.
                    if (build1182 && candidate is 3 or 4)
                    {
                        if (candidate == 3) field = new("unavailable", "mana-build-unqualified");
                        else energyField = new("unavailable", "energy-build-unqualified");
                    }
                    else if (candidate == 3)
                    {
                        try
                        {
                            // The shared outer owner/epoch check runs after this optional bracket.
                            field = CurrentBuildManaCandidateField.ReadWithSharedVitalsInputs(
                                session, identity, component, healthRecord, static () => { }, clock, candidate);
                        }
                        catch (Exception ex) when (ex is InvalidDataException or OverflowException)
                        {
                            field = new("unavailable", "postpatch-mana-record-unverified");
                        }
                    }
                    else if (candidate == 4)
                    {
                        try
                        {
                            var energyAnchors = new List<(ulong Address, byte[] Bytes)>();
                            energyField = ReadEnergy(true, energyAnchors);
                            foreach (var anchor in energyAnchors)
                                if (!Take(anchor.Address, anchor.Bytes.Length, false).AsSpan().SequenceEqual(anchor.Bytes))
                                    throw new InvalidDataException("Energy inputs changed during capture.");
                        }
                        catch (Exception ex) when (ex is InvalidDataException or OverflowException)
                        {
                            energyField = new("unavailable", "postpatch-energy-record-unverified");
                        }
                    }
                    if (Take(kindOwnerAddress, 8, false).AsSpan().SequenceEqual(kindOwnerRaw) &&
                        Take(kindAddress, 4, false).AsSpan().SequenceEqual(kindRaw))
                    {
                        resourceKind = candidate;
                        updatedMana = field;
                        updatedEnergy = energyField;
                    }
                }
            }
            catch (InvalidDataException) { /* Optional resource path unavailable. */ }
            catch (OverflowException) { /* Unusable optional resource pointer. */ }
            // A failing optional branch must not suppress independently bracketed HP.
            foreach (var anchor in anchors)
                if (!Take(anchor.Address, anchor.Bytes.Length, false).AsSpan().SequenceEqual(anchor.Bytes))
                    throw new InvalidDataException("HP ownership, type or mutable inputs changed during capture.");
            owner.VerifyUnchanged();
            if (session.Identity != identity)
                throw new InvalidDataException("HP owner or process epoch changed during capture.");
            return new(identity, started, DateTimeOffset.UtcNow, owner.UnitKey, health, updatedEnergy)
            {
                Mana = updatedMana,
                ResourceKindCandidate = resourceKind
            };
        }
        var kindOwner = Ptr(checked(component + 0x40));
        var kind = I32(Take(checked(kindOwner + 0x168), 4));
        CurrentBuildVitalCandidate mana;
        CurrentBuildVitalCandidate energy;
        if (kind == 3)
        {
            mana = CurrentBuildManaCandidateField.ReadWithSharedVitalsInputs(
                session, identity, component, healthRecord, owner.VerifyUnchanged, clock, kind);
            energy = new("unavailable", "not-energy-kind-four");
        }
        else if (kind == 4)
        {
            mana = new("unavailable", "not-mana-kind-three");
            energy = ReadEnergy(false, anchors);
        }
        else
        {
            mana = new("unavailable", "not-mana-kind-three");
            energy = new("unavailable", "not-energy-kind-four");
        }
        foreach (var anchor in anchors)
            if (!Take(anchor.Address, anchor.Bytes.Length, false).AsSpan().SequenceEqual(anchor.Bytes))
                throw new InvalidDataException("Vitals ownership, type or mutable inputs changed during capture.");
        owner.VerifyUnchanged();
        if (session.Identity != identity)
            throw new InvalidDataException("Vitals player owner or process epoch changed during capture.");
        return new(identity, started, DateTimeOffset.UtcNow, owner.UnitKey, health, energy)
        {
            Mana = mana,
            ResourceKindCandidate = kind
        };

        CurrentBuildVitalCandidate ReadEnergy(bool updated, List<(ulong Address, byte[] Bytes)> group)
        {
            // 1179: getter 0x133F290 -> 0x232D9A0 checks 0x072B. Descriptor initializer
            // 0x233D230 sets the singleton; type helper 0x2342950 yields 0x10C4 ^ 0x17EF.
            var (vtable, getter, singleton, descriptor, typeGetter) = updated
                ? (0x2D235D0UL, 0x23214C0UL, 0x35C1E10UL, 0x2D30970UL, 0x234C020UL)
                : (0x2D19498UL, 0x231BEB0UL, 0x35AEB80UL, 0x2D1D420UL, 0x233E9B0UL);
            if (identity.ModuleSize < singleton + 8)
                throw new InvalidDataException("Energy descriptor falls outside the pinned module.");
            byte[] Field(ulong address, int length) => Take(address, length, true, group);
            var wrapper = Pointer(U64(Field(checked(component + 0x38), 8)));
            var referenceAndCache = Field(checked(wrapper + 0x10), 16);
            var reference = Pointer(U64(referenceAndCache));
            var record = Pointer(U64(Field(reference, 8)));
            if (record == healthRecord) throw new InvalidDataException("Health/resource record alias.");
            var raw = Field(record, 64);
            CheckType(raw, vtable, getter, singleton, descriptor, typeGetter, group);
            return CalculateEnergy(raw, referenceAndCache[8..16], clock);
        }

        void CheckType(byte[] raw, ulong vtable, ulong getter, ulong descriptor,
            ulong descriptorVtable, ulong typeGetter, List<(ulong Address, byte[] Bytes)>? group = null)
        {
            if (U64(raw) != checked(module + vtable) ||
                U64(Take(checked(module + vtable + 0x40), 8, true, group)) != checked(module + getter) ||
                U64(Take(checked(module + descriptor), 8, true, group)) != checked(module + descriptorVtable) ||
                U64(Take(checked(module + descriptorVtable + 8), 8, true, group)) != checked(module + typeGetter))
                throw new InvalidDataException("Vitals exact-build type fingerprint mismatch.");
        }
    }

    internal static CurrentBuildVitalCandidate CalculateHealth(byte[] raw, byte[] cache, float clock)
    {
        if (raw.Length != 128 || cache.Length != 8) return Missing("health-input-size");
        var baseline = I64(raw.AsSpan(0x48));
        var maximum = I64(raw.AsSpan(0x50));
        var modifier = I64(raw.AsSpan(0x60));
        var revision = I32(raw.AsSpan(0x68));
        var cachedRevision = I32(cache);
        var cachedClock = F32(cache.AsSpan(4));
        var capA = F32(raw.AsSpan(0x6C));
        var capB = F32(raw.AsSpan(0x70));
        var inputs = new
        {
            baseRaw = baseline,
            maximumRaw = maximum,
            modifierRaw = modifier,
            unclampedRatePerClockUnitCandidate = modifier is >= int.MinValue and <= int.MaxValue
                ? -((double)(float)modifier * -0.009999999776482582)
                : (double?)null,
            recordRevision = revision,
            wrapperRevision = cachedRevision,
            wrapperClock = FiniteOrNull(cachedClock),
            gameClock = FiniteOrNull(clock),
            capA = FiniteOrNull(capA),
            capB = FiniteOrNull(capB)
        };
        if (revision != cachedRevision) return Missing("revision-mismatch-needs-native-cache-write", inputs);
        if (baseline is < int.MinValue or > int.MaxValue || maximum is <= 0 or > int.MaxValue ||
            modifier is < int.MinValue or > int.MaxValue) return Missing("outside-normal-integer-domain", inputs);
        if (!float.IsFinite(clock) || !float.IsFinite(cachedClock) || !float.IsFinite(capA) ||
            !float.IsFinite(capB) || capA is < 0 or > 1 || capB is < 0 or > 1)
            return Missing("invalid-float-input", inputs);
        var delta = clock - cachedClock;
        if (!float.IsFinite(delta) || delta < 0 || (double)delta >= int.MaxValue)
            return Missing("clock-delta-outside-normal-domain", inputs);
        var adjustment = Math.Truncate((double)(float)modifier * -0.009999999776482582 * (float)Math.Floor(delta));
        if (adjustment <= long.MinValue || adjustment >= long.MaxValue)
            return Missing("integer-conversion-or-subtraction-overflow", inputs);
        long adjusted;
        try { adjusted = checked(baseline - (long)adjustment); }
        catch (OverflowException) { return Missing("integer-conversion-or-subtraction-overflow", inputs); }
        var value = Math.Clamp(adjusted, 0, maximum);
        var cap = Math.Min(capA, capB);
        if (baseline == 0) value = 0;
        else if ((double)value / maximum > cap) value = (long)Math.Truncate(maximum * (double)cap);
        else if (baseline > 0 && value <= 0) value = 1;
        return new("calculated-candidate", null, value, maximum, inputs);
    }

    internal static CurrentBuildVitalCandidate CalculateEnergy(byte[] raw, byte[] cache, float clock)
    {
        if (raw.Length != 64 || cache.Length != 8) return Missing("energy-input-size");
        var baseline = I32(raw.AsSpan(0x20));
        var maximum = I32(raw.AsSpan(0x24));
        var rate = I32(raw.AsSpan(0x28));
        var revision = I32(raw.AsSpan(0x34));
        var cachedRevision = I32(cache);
        var cachedClock = F32(cache.AsSpan(4));
        var scaledRate = (float)rate * BitConverter.Int32BitsToSingle(unchecked((int)0xBC23D70A));
        var inputs = new
        {
            baseRaw = baseline,
            maximumRaw = maximum,
            rateRaw = rate,
            unclampedRatePerClockUnitCandidate = -(double)scaledRate,
            recordRevision = revision,
            wrapperRevision = cachedRevision,
            wrapperClock = FiniteOrNull(cachedClock),
            gameClock = FiniteOrNull(clock),
            verifiedTypeCode = "0x072B"
        };
        if (revision != cachedRevision) return Missing("revision-mismatch-needs-native-cache-write", inputs);
        if (baseline < 0 || maximum <= 0) return Missing("outside-normal-integer-domain", inputs);
        var elapsed = clock - cachedClock;
        if (!float.IsFinite(clock) || !float.IsFinite(cachedClock) || !float.IsFinite(elapsed) ||
            elapsed < 0 || (double)elapsed >= 2147483648d) return Missing("clock-delta-outside-normal-domain", inputs);
        // Keep the two native MULSS rounding steps separate; never fuse them.
        var product = scaledRate * elapsed;
        if (!float.IsFinite(product) || (double)product <= int.MinValue || (double)product >= int.MaxValue)
            return Missing("int32-conversion-overflow-or-sentinel", inputs);
        var adjusted = (long)baseline - (int)Math.Truncate(product);
        if (adjusted is < int.MinValue or > int.MaxValue) return Missing("signed32-subtraction-overflow", inputs);
        return new("calculated-candidate", null, Math.Clamp(adjusted, 0, maximum), maximum, inputs);
    }

    private static CurrentBuildVitalCandidate Missing(string reason, object? inputs = null) => new("unavailable", reason, Inputs: inputs);
    private static float? FiniteOrNull(float value) => float.IsFinite(value) ? value : null;
    private static ulong Pointer(ulong value) => value >= 0x10000 && value <= 0x7FFF_FFFF_FFFFUL - 8 && value % 8 == 0
        ? value : throw new InvalidDataException("Vitals pointer is invalid.");
    private static ulong U64(ReadOnlySpan<byte> bytes) => BinaryPrimitives.ReadUInt64LittleEndian(bytes);
    private static long I64(ReadOnlySpan<byte> bytes) => BinaryPrimitives.ReadInt64LittleEndian(bytes);
    private static int I32(ReadOnlySpan<byte> bytes) => BinaryPrimitives.ReadInt32LittleEndian(bytes);
    private static float F32(ReadOnlySpan<byte> bytes) => BitConverter.Int32BitsToSingle(I32(bytes));
}
