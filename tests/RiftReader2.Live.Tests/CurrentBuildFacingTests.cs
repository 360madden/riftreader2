using System.Buffers.Binary;
using System.Text.Json;
using RiftReader2.Application;
using RiftReader2.Domain;
using RiftReader2.Infrastructure;

namespace RiftReader2.Live.Tests;

public sealed class CurrentBuildFacingTests
{
    private const ulong SystemAddress = 0x20050000;
    private const ulong Entity = 0x20040000;

    private static CurrentBuildFacingCandidate Read(Fake session) =>
        CurrentBuildFacingCandidateReader.Read(session, _ => new(42, Entity, SystemAddress,
            () => session.OwnerVerified = true), Orientation);

    private static CurrentBuildOrientationCandidate Orientation(IReadOnlyNativeMemorySession session)
    {
        float[] matrix = [0, 0, -1, 0, 1, 0, 1, 0, 0];
        var bytes = matrix.SelectMany(value => BitConverter.GetBytes(value)).ToArray();
        return new(session.Identity, DateTimeOffset.UtcNow, DateTimeOffset.UtcNow,
            42, 0x20060000, 0, 0, CurrentBuildOrientationCandidateReader.Decode(bytes, 0x60),
            CurrentBuildOrientationCandidateReader.Decode(bytes, 0x94));
    }

    [Fact]
    public void Build1182SelfFacingUsesEntityPositionWithoutOpticalOrTargetSources()
    {
        var session = new Fake { ComponentVptrRva = 0x26B68B0, ComponentPosition = new(101, 22, 203) };
        session.Identity = session.Identity with { ExecutableSha256 = CurrentBuildPlayerLookup.Build1182Sha256 };
        var value = Read(session);
        Assert.True(session.OwnerVerified);
        Assert.Equal(session.ComponentPosition, value.EntityPositionCandidate);
        Assert.Equal(new CurrentBuildXyz(100, 20, 200), value.PositionCandidate);
        Assert.Equal(-90, value.BodyBearingDegreesCandidate!.Value, 4);
        Assert.Null(value.OpticalCameraCandidate);
        Assert.Null(value.TargetPositionPairCandidate);
        Assert.False(value.HeadingQualified);
        Assert.False(value.CameraYawQualified);
    }

    [Theory]
    [InlineData(0x26B4FB0UL)]
    [InlineData(0x26C35C0UL)]
    public void Build1182SelfFacingRejectsHistoricalPositionType(ulong vptrRva)
    {
        var session = new Fake { ComponentVptrRva = vptrRva };
        session.Identity = session.Identity with { ExecutableSha256 = CurrentBuildPlayerLookup.Build1182Sha256 };
        Assert.Throws<InvalidDataException>(() => Read(session));
    }

    [Fact]
    public async Task Build1182RejectsTargetProjectionBeforeLeaseOrSession()
    {
        var options = new Dictionary<string, string>
        {
            ["--pid"] = "123",
            ["--start-ticks"] = "456",
            ["--output"] = "unused.json",
            ["--sha256"] = CurrentBuildPlayerLookup.Build1182Sha256,
            ["--include-target"] = "true"
        };
        var error = await Assert.ThrowsAsync<ArgumentException>(() =>
            CurrentBuildFacingSampleCommand.RunAsync(options, TextWriter.Null, CancellationToken.None,
                (_, _, _) => throw new InvalidOperationException("Unexpected lease."),
                (_, _, _) => throw new InvalidOperationException("Unexpected session."),
                _ => throw new InvalidOperationException("Unexpected observation."),
                _ => throw new InvalidOperationException("Unexpected target bracket.")));
        Assert.Contains("self-facing only", error.Message);
    }

    [Fact]
    public void ReadsSeparateBodyAndAimBearingsFromMatchingSelfOwner()
    {
        var session = new Fake();
        var value = Read(session);
        Assert.True(session.OwnerVerified);
        Assert.Equal(-90, value.BodyBearingDegreesCandidate!.Value, 4);
        Assert.Equal(0, value.CameraAimBearingDegreesCandidate!.Value, 8);
        Assert.Equal(7, value.RawBits.Length);
        Assert.Equal(new CurrentBuildXyz(100, 20, 200), value.PositionCandidate);
        Assert.False(value.HeadingQualified);
        Assert.False(value.CameraYawQualified);
        Assert.Equal("unavailable", value.OpticalCameraCandidate!.Status);
        session.Float(0x304, 0);
        var divergent = Read(session);
        Assert.Equal(0, divergent.PlayerSystemBearingDegreesCandidate);
        Assert.Equal(-90, divergent.BodyBearingDegreesCandidate);
        Assert.Equal(90, divergent.PlayerSystemMinusBodyDegreesCandidate);
    }

    [Fact]
    public void PreservesDownstreamSnapshotSeparatelyFromEntityPosition()
    {
        var session = new Fake { ComponentPosition = new(101, 20, 200) };
        var value = Read(session);
        Assert.Equal(new CurrentBuildXyz(100, 20, 200), value.PositionCandidate);
        Assert.Equal(new CurrentBuildXyz(101, 20, 200), value.EntityPositionCandidate);
        Assert.Equal(BitConverter.SingleToUInt32Bits(101), value.EntityPositionRawBits![0]);
    }

    [Theory]
    [InlineData(0x304)]
    [InlineData(0x30C)]
    [InlineData(0x320)]
    [InlineData(0x3F8)]
    public void RejectsChangedConsumedBytes(int offset)
    {
        var session = new Fake { ChangeOnSecondRead = offset };
        Assert.Throws<InvalidDataException>(() => Read(session));
    }

    [Fact]
    public void PacedObservationReacquiresTheWholeSampleAfterPayloadDrift()
    {
        var session = new Fake { ChangeOnSecondRead = 0x320 };
        var calls = 0;
        var result = CurrentBuildFacingCandidateReader.ReadStableObservation(check =>
        {
            calls++;
            if (calls == 2) session.Float(0x320, 108);
            return CurrentBuildFacingCandidateReader.Read(session,
                _ => new(42, Entity, SystemAddress, () => { }), Orientation, check);
        }, default, new ManualClock());
        Assert.Equal(2, result.CaptureAttempts);
        Assert.Equal(2, calls);
        Assert.InRange(result.PositionCandidate.X, 107.99f, 108.01f);
    }

    [Theory]
    [InlineData(false, 0, 3)]
    [InlineData(false, 60, 2)]
    [InlineData(false, 100, 1)]
    [InlineData(true, 0, 1)]
    public void PacedObservationAbortsOnUnstablePayloadDeadlineOrOwnerLoss(
        bool ownerChanged, int millisecondsPerAttempt, int expectedAttempts)
    {
        var clock = new ManualClock();
        var calls = 0;
        var error = Assert.Throws<InvalidDataException>(() =>
            CurrentBuildFacingCandidateReader.ReadStableObservation(check =>
            {
                calls++;
                var session = new Fake { ChangeOnSecondRead = 0x320 };
                clock.Milliseconds += millisecondsPerAttempt;
                return CurrentBuildFacingCandidateReader.Read(session,
                    _ => new(42, Entity, SystemAddress, () =>
                    {
                        if (ownerChanged && check.ChangedField is not null)
                            throw new InvalidDataException("owner changed");
                    }), Orientation, check);
            }, default, clock));
        Assert.Equal(expectedAttempts, calls);
        if (ownerChanged) Assert.Equal("owner changed", error.Message);
    }

    private sealed class ManualClock : TimeProvider
    {
        public long Milliseconds { get; set; }
        public override long TimestampFrequency => 1000;
        public override long GetTimestamp() => Milliseconds;
    }

    [Theory]
    [InlineData(0x320, false, 2)]
    [InlineData(0x320, true, 3)]
    [InlineData(0x3F8, false, 1)]
    public async Task SinglePoseReacquiresOnlyTransientPayloadAndPublishesOnlyCompleteObservation(
        int changedOffset, bool persistent, int expectedAttempts)
    {
        var path = Path.Combine(Path.GetTempPath(), $"rr2-single-facing-{Guid.NewGuid():N}.json");
        var session = new Fake { ChangeOnSecondRead = changedOffset, ChangeEveryReread = persistent };
        var attempts = 0;
        try
        {
            var options = new Dictionary<string, string>
            {
                ["--pid"] = "123",
                ["--start-ticks"] = "456",
                ["--samples"] = "1",
                ["--output"] = path
            };
            var result = CurrentBuildFacingSampleCommand.RunAsync(options, new StringWriter(), default,
                (_, _, _) => Task.FromResult<IAsyncDisposable>(new Lease(() => Assert.True(session.Disposed))),
                (_, _, _) => Task.FromResult<IReadOnlyNativeMemorySession>(session),
                source => CurrentBuildFacingCandidateReader.ReadStableObservation(check =>
                {
                    attempts++;
                    if (attempts == 2) session.Float(0x320, 108);
                    return CurrentBuildFacingCandidateReader.Read(source,
                        _ => new(42, Entity, SystemAddress, () => { }), Orientation, check);
                }, default, new ManualClock()),
                _ => throw new InvalidOperationException("Single pose entered target bracket."));

            if (changedOffset == 0x320 && !persistent)
            {
                Assert.Equal(0, await result);
                using var report = JsonDocument.Parse(await File.ReadAllTextAsync(path));
                var observation = report.RootElement.GetProperty("observation");
                Assert.Equal(expectedAttempts, observation.GetProperty("captureAttempts").GetInt32());
                Assert.InRange(observation.GetProperty("positionCandidate").GetProperty("x").GetDouble(),
                    107.99, 108.01);
                Assert.Equal(1, session.Revalidations);
            }
            else
            {
                await Assert.ThrowsAsync<InvalidDataException>(() => result);
                Assert.False(File.Exists(path));
            }
            Assert.Equal(expectedAttempts, attempts);
        }
        finally { File.Delete(path); }
    }

    [Fact]
    public void ReportsPrimaryGetterYawSeparatelyFromSecondaryBodyAngle()
    {
        var session = new Fake();
        float[] primary = [MathF.Cos(MathF.PI / 6), 0, -.5f,
                           0, 1, 0, .5f, 0, MathF.Cos(MathF.PI / 6)];
        var bytes = primary.SelectMany(value => BitConverter.GetBytes(value)).ToArray();
        var value = CurrentBuildFacingCandidateReader.Read(session,
            _ => new(42, Entity, SystemAddress, () => { }), source =>
                Orientation(source) with { Primary = CurrentBuildOrientationCandidateReader.Decode(bytes, 0x60) });
        Assert.Equal(-30, value.PrimaryBearingDegreesCandidate!.Value, 4);
        Assert.Equal(-90, value.BodyBearingDegreesCandidate!.Value, 4);
        Assert.Equal(-60, value.PlayerSystemMinusPrimaryDegreesCandidate!.Value, 4);
    }

    [Fact]
    public void RejectsWrongSelfNonfiniteAndEpochChanges()
    {
        var session = new Fake();
        BinaryPrimitives.WriteUInt64LittleEndian(session.Raw.AsSpan(0x3F8), Entity + 8);
        Assert.Throws<InvalidDataException>(() => Read(session));
        session = new Fake();
        session.Float(0x304, float.NaN);
        Assert.Throws<InvalidDataException>(() => Read(session));
        session = new Fake();
        Assert.Throws<InvalidDataException>(() => CurrentBuildFacingCandidateReader.Read(session,
            _ => new(42, Entity, SystemAddress, () =>
                session.Identity = session.Identity with { ProcessStartUtcTicks = 789 }), Orientation));
        session = new Fake();
        session.Identity = session.Identity with { ExecutableSha256 = new string('0', 64) };
        Assert.Throws<InvalidDataException>(() => CurrentBuildFacingCandidateReader.Read(session,
            _ => throw new Exception("Must reject the build before resolving ownership."), Orientation));
    }

    [Theory]
    [InlineData(1)]
    [InlineData(30)]
    public async Task Build1182FacingMatchesOriginalReportBytes(int count)
    {
        var directory = Directory.CreateTempSubdirectory("rr2-facing-json-");
        try
        {
            var session = new Fake { ComponentVptrRva = 0x26B68B0, ComponentPosition = new(101, 22, 203) };
            var identity = session.Identity = session.Identity with
            {
                ExecutableSha256 = CurrentBuildPlayerLookup.Build1182Sha256
            };
            var path = Path.Combine(directory.FullName, "facing.json");
            var observations = new List<CurrentBuildFacingCandidate>();
            var options = new Dictionary<string, string>
            {
                ["--pid"] = "123",
                ["--start-ticks"] = "456",
                ["--sha256"] = identity.ExecutableSha256,
                ["--output"] = path,
                ["--samples"] = count.ToString(),
                ["--interval-ms"] = "0"
            };
            Assert.Equal(0, await CurrentBuildFacingSampleCommand.RunAsync(options, TextWriter.Null, default,
                (_, _, _) => Task.FromResult<IAsyncDisposable>(new Lease(() => Assert.True(session.Disposed))),
                (_, _, _) => Task.FromResult<IReadOnlyNativeMemorySession>(session),
                _ => { observations.Add(Read(session)); return observations[^1]; },
                _ => throw new InvalidOperationException()));
            var expected = Path.Combine(directory.FullName, "legacy.json");
            await JsonReportWriter.WriteNewAsync(expected, new
            {
                schemaVersion = 1,
                contractVersion = "native-current-facing-candidate-samples/1",
                status = "complete",
                identity,
                requestedSamples = count,
                completedSamples = count,
                observation = observations[^1],
                observations,
                limitations = new[]
                {
                    "Owner and consumed bytes are rechecked; sequential reads cannot exclude ABA.",
                    "The player-system scalar can differ from the position orientation during and after input.",
                    "Source-specific current-session evidence does not establish restart recovery or alternate view modes.",
                    "Optional target projection uses sequential positions bracketed by camera reads; it is not atomic or an occlusion test.",
                    "Executable SHA256 identifies on-disk bytes; loaded module bytes are not hashed."
                }
            });
            Assert.Equal(await File.ReadAllBytesAsync(expected), await File.ReadAllBytesAsync(path));
        }
        finally { directory.Delete(true); }
    }

    [Fact]
    public async Task BufferedFacingPublicationRejectsCancellationNullFieldsAndReplacement()
    {
        var directory = Directory.CreateTempSubdirectory("rr2-facing-json-");
        try
        {
            var path = Path.Combine(directory.FullName, "report.json");
            var sample = Read(new Fake());
            var report = new FacingSampleReport(1, "test", "complete", sample.Identity, 1, 1, sample, [sample], []);
            var json = new FacingSampleJson(new JsonSerializerOptions(JsonFormat.Options));
            Task Write(FacingSampleReport value, CancellationToken ct = default) =>
                JsonReportWriter.WriteNewAsync(path, value, json.FacingSampleReport, ct);
            await Assert.ThrowsAnyAsync<OperationCanceledException>(() => Write(report, new CancellationToken(true)));
            await Assert.ThrowsAsync<JsonException>(() => Write(report with { Observation = null! }));
            Assert.Empty(directory.GetFiles());
            await File.WriteAllTextAsync(path, "prior evidence");
            await Assert.ThrowsAsync<IOException>(() => Write(report));
            Assert.Single(directory.GetFiles());
            Assert.Equal("prior evidence", await File.ReadAllTextAsync(path));
        }
        finally { directory.Delete(true); }
    }

    [Fact]
    public async Task BurstPublishesAfterFinalRevalidationAndReleasesLeaseAfterSession()
    {
        var directory = Path.Combine(Path.GetTempPath(), "rr2-facing-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(directory);
        try
        {
            var path = Path.Combine(directory, "facing.json");
            var session = new Fake();
            var leaseReleased = false;
            var options = new Dictionary<string, string>
            {
                ["--pid"] = "123",
                ["--start-ticks"] = "456",
                ["--output"] = path,
                ["--samples"] = "3",
                ["--interval-ms"] = "0"
            };
            var reads = 0;
            Task<int> Run(Func<IReadOnlyNativeMemorySession, CurrentBuildFacingCandidate> read) =>
                CurrentBuildFacingSampleCommand.RunAsync(options, new StringWriter(), CancellationToken.None,
                    (_, _, _) => Task.FromResult<IAsyncDisposable>(new Lease(() =>
                    {
                        Assert.True(session.Disposed);
                        leaseReleased = true;
                    })),
                    (_, _, _) => Task.FromResult<IReadOnlyNativeMemorySession>(session), read,
                    _ => throw new InvalidOperationException("Unpaced observations entered target bracket."));
            Assert.Equal(0, await Run(_ => { reads++; return Read(session); }));
            Assert.Equal(3, reads);
            Assert.Equal(1, session.Revalidations);
            Assert.True(leaseReleased);
            using var report = JsonDocument.Parse(await File.ReadAllTextAsync(path));
            Assert.Equal(3, report.RootElement.GetProperty("completedSamples").GetInt32());
            Assert.Equal("42", report.RootElement.GetProperty("observation")
                .GetProperty("playerKeyDecimal").GetString());
            File.Delete(path);
            session = new Fake { RevalidationError = "changed" };
            await Assert.ThrowsAsync<InvalidDataException>(() => Run(_ => Read(session)));
            Assert.False(File.Exists(path));
            session = new Fake();
            reads = 0;
            await Assert.ThrowsAsync<InvalidDataException>(() => Run(_ =>
                Read(session) with { PlayerKey = ++reads == 2 ? 99UL : 42UL }));
            Assert.False(File.Exists(path));
        }
        finally { Directory.Delete(directory, true); }
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    public async Task OptionalTargetChecksOwnerAndCameraAcrossAcquisition(int fault)
    {
        var path = Path.Combine(Path.GetTempPath(), "rr2-facing-target-" + Guid.NewGuid().ToString("N") + ".json");
        try
        {
            var session = new Fake { ComponentPosition = new(fault == 3 ? 110 : 100, 20, 200) };
            var options = new Dictionary<string, string>
            {
                ["--pid"] = "123",
                ["--start-ticks"] = "456",
                ["--output"] = path,
                ["--include-target"] = "true"
            };
            var reads = 0;
            CurrentBuildFacingCandidate Facing(IReadOnlyNativeMemorySession source)
            {
                reads++;
                float[] transform = [0, 0, -1, 0, 1, 0, 1, 0, 0, 3, 39, -8, 7424, 832, 2944];
                float[] projection = [-1, 0, 0, 3, 0, 1, 0, -39, 0, 0, 1, 8, 0, 0, 1, 8, 0, 1, 1, 0];
                var camera = new CurrentBuildOpticalCameraCandidate("available-candidate", null,
                    fault == 1 && reads == 2 ? "300008" : "300000", transform[..9], transform[9..12],
                    transform[12..15], transform.Select(BitConverter.SingleToUInt32Bits).ToArray(),
                    0, 0, [7427, 871, 2936])
                {
                    ProjectionRowMajor = projection[..16],
                    ViewportLeftRightTopBottom = projection[16..],
                    ProjectionRawBits = projection.Select(BitConverter.SingleToUInt32Bits).ToArray()
                };
                return Read((Fake)source) with { OpticalCameraCandidate = camera };
            }
            CurrentBuildPairedPositionObservation Target(IReadOnlyNativeMemorySession source)
            {
                var start = DateTimeOffset.UtcNow;
                var self = new PairedPositionCandidateSample("candidate", fault == 2 ? "43" : "42",
                    "u000000000000002A", session.ComponentPosition, start, start, 0, 0);
                var target = new PairedPositionCandidateSample("candidate", "99", "u0000000000000063",
                    new(110, 20, 210), start, DateTimeOffset.UtcNow, 0, 0);
                return new(source.Identity, start, DateTimeOffset.UtcNow, "test", self, target,
                    "candidate", "fallback-key-candidate", "fallback-key-candidate", 0, 0, 0);
            }
            var run = CurrentBuildFacingSampleCommand.RunAsync(options, new StringWriter(), CancellationToken.None,
                (_, _, _) => Task.FromResult<IAsyncDisposable>(new Lease(() => Assert.True(session.Disposed))),
                (_, _, _) => Task.FromResult<IReadOnlyNativeMemorySession>(session),
                _ => throw new InvalidOperationException("Target bracket entered pose reacquisition."), Facing, Target);
            if (fault == 2)
            {
                await Assert.ThrowsAsync<InvalidDataException>(() => run);
                Assert.False(File.Exists(path));
                return;
            }
            Assert.Equal(0, await run);
            Assert.Equal(2, reads);
            using var report = JsonDocument.Parse(await File.ReadAllTextAsync(path));
            var observation = report.RootElement.GetProperty("observation");
            Assert.Equal(fault != 1, observation.GetProperty("targetProjectionCameraStableCandidate").GetBoolean());
            Assert.Equal("99", observation.GetProperty("targetPositionPairCandidate").GetProperty("target")
                .GetProperty("unitKey").GetString());
        }
        finally { if (File.Exists(path)) File.Delete(path); }
    }

    [Theory]
    [InlineData("position-candidate", "none", true)]
    [InlineData("no-target", "none", true)]
    [InlineData("selection-override-unresolved", "none", true)]
    [InlineData("position-unavailable", "none", true)]
    [InlineData("position-candidate", "self", false)]
    [InlineData("position-candidate", "epoch", false)]
    [InlineData("position-candidate", "key", false)]
    [InlineData("position-candidate", "guard", false)]
    [InlineData("position-candidate", "camera", false)]
    [InlineData("position-candidate", "inner-camera", false)]
    [InlineData("position-candidate", "bits", false)]
    [InlineData("no-target", "bits", false)]
    public void UpdatedTargetLegRequiresCorroboratedGuardAndCamera(string status, string fault, bool accepted)
    {
        var id = new Fake().Identity with { ExecutableSha256 = CurrentBuildPlayerLookup.UpdatedGameSha256 };
        var now = DateTimeOffset.UtcNow;
        ulong? key = status == "no-target" ? 0UL : status == "selection-override-unresolved" ? null : 99UL;
        var guard = key switch { null => "override-unavailable", 0 => "raw-getter-zero-candidate", _ => "fallback-key-candidate" };
        var context = new CurrentBuildPlayerContextObservation(id, now, now, 42, Entity, 3, 4, 5, key ?? 99,
            fault == "guard" ? "override-unavailable" : guard, key, null, 1, "", 0, "", false);
        var camera = new CurrentBuildOpticalCameraCandidate("available-candidate", null, "300000",
            new float[9], new float[3], new float[3], new uint[15], 0, 0, new double[3])
        { ProjectionRowMajor = new float[16], ViewportLeftRightTopBottom = new float[4], ProjectionRawBits = new uint[20] };
        var selected = new CurrentBuildSelectedPositionObservation(
            fault == "epoch" ? id with { ProcessStartUtcTicks = 999 } : id, now, now, fault == "self" ? "41" : "42",
            status, "", key == 0 ? "0" : "99", fault == "key" ? "98" : key is > 0 ? "99" : null,
            key is > 0 ? "u0000000000000063" : null, status == "position-candidate" ? "131072" : null,
            status == "position-candidate" ? new(0, 0, 0) : null,
            fault == "bits" ? [1U, 0U, 0U] : status == "position-candidate" ? new uint[3] : null,
            camera, fault == "inner-camera" ? camera with { CameraAddressDecimal = "300008" } : camera, true);
        TargetPositionCandidate? Execute() => CurrentBuildPairedPositionCandidateReader.CheckUpdatedTarget(context,
            selected, fault == "camera" ? null : camera);
        if (!accepted) Assert.Throws<InvalidDataException>(() => Execute());
        else Assert.Equal(status == "position-candidate", Execute() is not null);
    }

    [Fact]
    public async Task CommandRouterAcceptsTargetFlagBeforeCheckingRequiredIdentity()
    {
        var error = new StringWriter();
        Assert.Equal(2, await NativeCommandRunner.RunAsync(
            ["sample-current-facing", "--include-target", "true"], TextWriter.Null, error));
        Assert.Contains("Facing requires --pid", error.ToString());
        Assert.DoesNotContain("Unknown option", error.ToString());
    }

    private sealed class Lease(Action release) : IAsyncDisposable
    {
        public ValueTask DisposeAsync() { release(); return ValueTask.CompletedTask; }
    }

    private sealed class Fake : IReadOnlyNativeMemorySession
    {
        public NativeProcessIdentity Identity { get; set; } = new(123, 456, "rift_x64.exe",
            CurrentBuildPlayerLookup.GameSha256, 0x140000000, 64 * 1024 * 1024);
        public byte[] Raw { get; } = new byte[0x400];
        public CurrentBuildXyz ComponentPosition { get; init; } = new(100, 20, 200);
        public ulong ComponentVptrRva { get; init; } = 0x26B4FB0;
        public int? ChangeOnSecondRead { get; init; }
        public bool ChangeEveryReread { get; init; }
        public bool OwnerVerified { get; set; }
        public bool Disposed { get; private set; }
        public int Revalidations { get; private set; }
        public string? RevalidationError { get; init; }
        private readonly Dictionary<int, int> counts = [];
        public Fake()
        {
            Float(0x304, -MathF.PI / 2);
            Float(0x30C, 100); Float(0x310, 20); Float(0x314, 210);
            Float(0x320, 100); Float(0x324, 20); Float(0x328, 200);
            BinaryPrimitives.WriteUInt64LittleEndian(Raw.AsSpan(0x3F8), Entity);
        }
        public void Float(int offset, float value) =>
            BinaryPrimitives.WriteUInt32LittleEndian(Raw.AsSpan(offset), BitConverter.SingleToUInt32Bits(value));
        public NativeReadResult Read(ulong address, int length)
        {
            const ulong component = 0x20060000;
            if (address >= component && address + (ulong)length <= component + 0x110)
            {
                var data = new byte[0x110];
                BinaryPrimitives.WriteUInt64LittleEndian(data, Identity.ModuleBaseAddress + ComponentVptrRva);
                BinaryPrimitives.WriteUInt64LittleEndian(data.AsSpan(0x10), Entity);
                BinaryPrimitives.WriteSingleLittleEndian(data.AsSpan(0x48), ComponentPosition.X);
                BinaryPrimitives.WriteSingleLittleEndian(data.AsSpan(0x4C), ComponentPosition.Y);
                BinaryPrimitives.WriteSingleLittleEndian(data.AsSpan(0x50), ComponentPosition.Z);
                return new("success", data.AsSpan((int)(address - component), length).ToArray(), null, null);
            }
            var offset = checked((int)(address - SystemAddress));
            var value = Raw.AsSpan(offset, length).ToArray();
            counts[offset] = counts.GetValueOrDefault(offset) + 1;
            if (offset == ChangeOnSecondRead && (ChangeEveryReread ? counts[offset] % 2 == 0 : counts[offset] > 1))
                value[0] ^= 1;
            return new("success", value, null, null);
        }
        public ValueTask<string?> RevalidateAsync(CancellationToken ct)
        {
            Revalidations++;
            return ValueTask.FromResult(RevalidationError);
        }
        public ValueTask DisposeAsync() { Disposed = true; return ValueTask.CompletedTask; }
    }
}
