using System.Globalization;
using System.Diagnostics;

namespace RiftReader2.Live.Control;

/// <summary>
/// Keep a verified file pin, never a read lease or input semaphore, between
/// requests. No action on startup, timeout, EOF, error or an idle observation.
/// The parent holds the physical reservation and owns attack/selection evidence.
/// </summary>
internal sealed class PlayerDefenseWindow
{
    private readonly string[] template;
    private readonly bool execute;
    private long? readyTicks;
    private string[]? readyArguments;
    private int remaining = 64;
    private bool closed;
    private uint idleTick;
    private bool alerted;

    internal PlayerActionCommand.Options Options { get; }

    internal PlayerDefenseWindow(string[] args)
    {
        if (args.Count(value => value == "--standby") != 1 || !args.Contains("--json")
            || args.Count(value => value == "--execute") > 1)
            throw new InvalidDataException("One redirected JSON standby request required.");
        template = args.Where(value => value is not ("--standby" or "--execute")).ToArray();
        execute = args.Contains("--execute");
        Options = PlayerActionCommand.Parse(template);
        idleTick = Options.InputTick;
        if (!Options.Defending || Options.Pins.OldTarget != 0)
            throw new InvalidDataException("Standby requires defend-4 and an initially empty selection.");
    }

    internal string[] Initial => Replace(template, "--operation", "idle-check");

    // The guard may become aware of a hazard one generation before the
    // supervisor. Freeze the idle binding until it closes or asks for the
    // independently validated, single-use defense preflight.
    internal void LatchGuardAlert(PlayerActionCommand.Options request,
        PlayerActionObservation sample, DateTimeOffset now, uint inputTick)
    {
        if (closed || alerted || readyArguments is not null
            || request != (Options with { Operation = "idle-check", InputTick = idleTick })
            || !sample.Combat && sample.Health == sample.MaximumHealth)
            throw new InvalidOperationException("Unexpected standby alert.");
        PlayerActionCommand.ValidatePins(request, sample, now, inputTick);
        alerted = true;
    }

    private static string[] Replace(string[] args, string name, string value)
    {
        var copy = (string[])args.Clone();
        copy[Array.IndexOf(copy, name) + 1] = value;
        return copy;
    }

    internal string[]? Next(string line, long now)
    {
        if (closed || --remaining < 0 || line.Length > 64
            || now < Options.ReviewTicks || now - Options.ReviewTicks > TimeSpan.TicksPerSecond * 30)
            throw new InvalidOperationException("Standby window expired.");
        // Any exception terminates the protocol. Even a successful strike is single-use.
        closed = true;
        if (line == "close") return null;
        var parts = line.Split(' ');
        if (readyArguments is not null)
        {
            if (!execute || parts is not ["strike", var attack]
                || !long.TryParse(attack, NumberStyles.None, CultureInfo.InvariantCulture, out var ticks)
                || ticks <= Options.Pins.Start || ticks > now || now - ticks > TimeSpan.TicksPerSecond
                || now < readyTicks || now - readyTicks > TimeSpan.TicksPerMillisecond * 600)
                throw new InvalidDataException("Invalid or expired strike confirmation.");
            return [.. readyArguments, "--execute", "--attack-ticks", attack];
        }
        if (parts.Length < 2 || !uint.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out var tick))
            throw new InvalidDataException("Expected last reviewed input tick.");
        if (!alerted && parts is ["idle", _])
        {
            idleTick = tick;
            closed = false;
            return Replace(Initial, "--expect-input-tick", parts[1]);
        }
        if (parts is not ["ready", _, var selection]
            || !ulong.TryParse(selection, NumberStyles.None, CultureInfo.InvariantCulture, out var selected)
            || alerted && (tick != idleTick || selected != 0))
            throw new InvalidDataException("Expected one preflight with pinned selection.");
        readyTicks = now;
        readyArguments = Replace(Replace(template, "--expect-input-tick", parts[1]),
            "--expect-target-key", selection);
        closed = false;
        return readyArguments;
    }

    private static string ReadLine(TextReader input)
    {
        var buffer = new char[65];
        for (int i = 0; i < buffer.Length; ++i)
        {
            int value = input.Read();
            if (value == '\n') return new string(buffer, 0, i);
            if (value < 32 || value > 126) throw new InvalidDataException("Missing or invalid control request.");
            buffer[i] = (char)value;
        }
        throw new InvalidDataException("Oversized control request.");
    }

    internal static async Task<int> RunAsync(string[] args, CancellationToken token)
    {
        try
        {
            var plan = new PlayerDefenseWindow(args);
            var pins = plan.Options.Pins;
            if (!Console.IsInputRedirected || !Console.IsOutputRedirected
                || !string.Equals(pins.Host, Environment.MachineName, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Require a pinned local redirected controller.");
            var elapsed = Stopwatch.StartNew();
            using var owner = CombatClickCommand.ExactProcess(pins.OwnerPid, pins.OwnerStart, null);
            using var game = CombatClickCommand.ExactProcess(pins.Pid, pins.Start, "rift_x64");
            var path = game.MainModule?.FileName ?? throw new InvalidDataException("Game executable unavailable.");
            await using var executable = await VerifiedNativeExecutablePin.OpenAsync(path, pins.Sha, token);
            string[]? request = plan.Initial;
            while (request is not null)
            {
                if (owner.HasExited || game.HasExited || elapsed.Elapsed >= TimeSpan.FromSeconds(30))
                    throw new InvalidOperationException("Standby owner or game expired.");
                var code = await PlayerActionCommand.RunAsync(request, token, executable: executable, standby: plan);
                await Console.Out.FlushAsync(token);
                if (code != 0 || request.Contains("--execute")) return code;
                var remaining = TimeSpan.FromSeconds(30) - elapsed.Elapsed;
                if (remaining <= TimeSpan.Zero) throw new TimeoutException("Standby window expired.");
                var line = await Task.Run(() => ReadLine(Console.In), token).WaitAsync(remaining, token);
                request = plan.Next(line, DateTimeOffset.UtcNow.UtcTicks);
            }
            return 0;
        }
        catch (Exception error)
        {
            MoveKeyCommand.Report(true, new { status = "blocked", reason = error.Message, operation = "standby" });
            return 2;
        }
    }
}
