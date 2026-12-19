using System.Globalization;
using System.Text.Json.Serialization;

namespace RiftReader2.Live.Control;

/// <summary>Bind one guarded pulse to the position used to choose it.</summary>
internal sealed record MoveKeyPositionCheck(
    MoveKeyPositionCheck.Point Expected, MoveKeyPositionCheck.Point Observed, string UnitKey,
    DateTimeOffset StartedAtUtc, DateTimeOffset CompletedAtUtc, int CaptureAttempts)
{
    // Widen the native singles before JSON serialization. Shortest single
    // decimals can otherwise move a reconstructed point across the limit.
    internal sealed record Point(double X, double Y, double Z)
    {
        internal bool Valid => Math.Abs(X) <= 1e7 && Math.Abs(Y) <= 1e7 && Math.Abs(Z) <= 1e7;

        internal static Point Parse(string value)
        {
            const NumberStyles style = NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint
                | NumberStyles.AllowExponent;
            static double Number(string s) => double.TryParse(s, style, CultureInfo.InvariantCulture,
                out var d) ? d : double.NaN;
            if (value.Length <= 96 && !value.Contains('\0') && value.Split(',') is [var x, var y, var z])
            {
                var p = new Point(Number(x), Number(y), Number(z));
                if (p.Valid) return p;
            }
            throw new InvalidDataException("Expected finite --expect-xyz X,Y,Z coordinates.");
        }
    }

    internal static MoveKeyPositionCheck From(Point expected, MoveKeyCommand.XyzSample point) =>
        new(expected, new(point.X, point.Y, point.Z), point.UnitKey,
            point.StartedAtUtc, point.CompletedAtUtc, point.CaptureAttempts);

    internal bool Current(MoveKeyInterlock.Pins pins, DesktopTarget target,
        PlayerActionObservation sample, DateTimeOffset now) =>
        Expected == pins.ExpectedPosition && Expected.Valid && Observed.Valid
        && UnitKey == pins.PlayerKey.ToString(CultureInfo.InvariantCulture)
        && CaptureAttempts is >= 1 and <= 3
        && StartedAtUtc.UtcTicks > Math.Max(target.ProcessStartUtcTicks, pins.OwnerStartTicks)
        && StartedAtUtc <= CompletedAtUtc && CompletedAtUtc <= sample.SampledAtUtc
        && sample.SampledAtUtc <= now && now - StartedAtUtc <= TimeSpan.FromMilliseconds(250);

    [JsonIgnore]
    internal bool Matches
    {
        get
        {
            var dx = Expected.X - Observed.X;
            var dy = Expected.Y - Observed.Y;
            var dz = Expected.Z - Observed.Z;
            return Math.Sqrt(dx * dx + dy * dy + dz * dz) < .020;
        }
    }
}
