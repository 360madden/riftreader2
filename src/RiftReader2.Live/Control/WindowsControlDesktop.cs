using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace RiftReader2.Live.Control;

public sealed record DesktopTarget(
    string MachineName,
    int ProcessId,
    long ProcessStartUtcTicks,
    string WindowHandle,
    string ExecutablePath,
    string ExecutableSha256,
    bool IsForeground,
    int ClientX,
    int ClientY,
    int ClientWidth,
    int ClientHeight);

public readonly record struct DesktopPoint(int X, int Y);

public readonly record struct CursorPreparation(
    DesktopPoint OriginalPosition,
    DesktopPoint PreparedPosition,
    bool Repositioned);

public enum MouseButton
{
    Left,
    Right
}

public static class WindowsControlDesktop
{
    private const int MaxCaptureWidth = 4096;
    private const int MaxCaptureHeight = 2160;
    private const int BitmapFileHeaderSize = 14;
    private const int BitmapInfoHeaderSize = 40;
    private const uint DibRgbColors = 0;
    private const uint SourceCopy = 0x00CC0020;
    private const uint WindowOwner = 4;
    private const uint RootWindow = 2;

    private const uint InputMouse = 0;
    private const uint InputKeyboard = 1;
    private const uint KeyEventKeyUp = 0x0002;
    private const uint KeyEventScanCode = 0x0008;
    private const uint MouseEventMove = 0x0001;
    private const uint MouseEventLeftDown = 0x0002;
    private const uint MouseEventLeftUp = 0x0004;
    private const uint MouseEventRightDown = 0x0008;
    private const uint MouseEventRightUp = 0x0010;
    private const uint MouseEventWheel = 0x0800;
    private const int WheelDelta = 120;
    private const int VirtualKeyLeftMouse = 0x01;
    private const int VirtualKeyRightMouse = 0x02;
    private const int VirtualKeyMiddleMouse = 0x04;
    private const int VirtualKeyShift = 0x10;
    private const int VirtualKeyControl = 0x11;
    private const int VirtualKeyAlt = 0x12;
    private const int VirtualKeyLeftWindows = 0x5B;
    private const int VirtualKeyRightWindows = 0x5C;
    private const int KeyStateDownMask = 0x8000;
    private const int CursorSafetyPixels = 32;
    private const uint WindowMessageMouseWheel = 0x020A;
    private const uint SendMessageTimeoutBlock = 0x0001;
    private const uint SendMessageTimeoutAbortIfHung = 0x0002;
    private const uint SendMessageTimeoutErrorOnExit = 0x0020;
    private const uint WheelMessageTimeoutFlags =
        SendMessageTimeoutBlock | SendMessageTimeoutAbortIfHung | SendMessageTimeoutErrorOnExit;
    private const uint WheelMessageTimeoutMilliseconds = 100;

    private static readonly (int VirtualKey, string Name)[] DiagnosticInputs =
    [
        (0x09, "tab"),
        (0x0D, "enter"),
        ('4', "4"),
        (VirtualKeyShift, "shift"),
        (VirtualKeyControl, "control"),
        (VirtualKeyAlt, "alt"),
        (VirtualKeyLeftWindows, "left-win"),
        (VirtualKeyRightWindows, "right-win"),
        (VirtualKeyLeftMouse, "mouse-left"),
        (VirtualKeyRightMouse, "mouse-right"),
        (VirtualKeyMiddleMouse, "mouse-middle"),
        ('W', "w"),
        ('A', "a"),
        ('S', "s"),
        ('D', "d"),
        ('Q', "q"),
        ('E', "e")
    ];

    private static readonly ConcurrentDictionary<ExecutableCacheKey, string> ExecutableHashes = new();

    public static DesktopTarget Inspect(
        string expectedProcessName,
        string expectedExecutablePath,
        string expectedExecutableSha256)
        => InspectCore(expectedProcessName, expectedExecutablePath, expectedExecutableSha256, null);

    internal static DesktopTarget InspectPinned(
        string expectedProcessName,
        string expectedExecutablePath,
        string expectedExecutableSha256,
        int processId,
        long processStartUtcTicks)
    {
        if (processId <= 0 || processStartUtcTicks <= 0
            || processStartUtcTicks > DateTime.MaxValue.Ticks)
            throw new InvalidDataException("A valid exact process PID and start epoch are required.");
        return InspectCore(expectedProcessName, expectedExecutablePath,
            expectedExecutableSha256, null, processId, processStartUtcTicks);
    }

    internal static DesktopTarget InspectFreshIdentity(
        string expectedProcessName,
        string expectedExecutablePath,
        string expectedExecutableSha256,
        ControlIdentityRequest expectedIdentity)
    {
        expectedIdentity.Validate();
        if (!string.Equals(expectedIdentity.MachineName, Environment.MachineName, StringComparison.Ordinal)
            || !string.Equals(expectedIdentity.ExecutableSha256,
                expectedExecutableSha256, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Expected identity differs from the configured machine/build.");
        return InspectCore(expectedProcessName, expectedExecutablePath, expectedExecutableSha256, expectedIdentity);
    }

    private static DesktopTarget InspectCore(
        string expectedProcessName,
        string expectedExecutablePath,
        string expectedExecutableSha256,
        ControlIdentityRequest? freshIdentity,
        int? boundProcessId = null,
        long? boundProcessStartUtcTicks = null)
    {
        EnsureWindows();
        ArgumentException.ThrowIfNullOrWhiteSpace(expectedProcessName);
        ArgumentException.ThrowIfNullOrWhiteSpace(expectedExecutablePath);
        ArgumentException.ThrowIfNullOrWhiteSpace(expectedExecutableSha256);

        var processName = Path.GetFileNameWithoutExtension(expectedProcessName.Trim());
        var expectedPath = Path.GetFullPath(expectedExecutablePath);
        var expectedHash = NormalizeSha256(expectedExecutableSha256);
        var processes = Process.GetProcessesByName(processName);
        try
        {
            var selectedIndex = SelectProcessIndex(
                processes.Select(process => process.Id).ToArray(),
                freshIdentity?.ProcessId ?? boundProcessId, processName);
            var process = processes[selectedIndex];
            process.Refresh();
            if (process.HasExited)
                throw new InvalidOperationException($"The '{processName}' process exited during inspection.");

            var processId = process.Id;
            var startTicks = process.StartTime.ToUniversalTime().Ticks;
            if (boundProcessStartUtcTicks is long expectedStart && startTicks != expectedStart)
                throw new InvalidOperationException("The bound process start epoch changed.");
            var actualPath = process.MainModule?.FileName;
            if (string.IsNullOrWhiteSpace(actualPath))
                throw new InvalidOperationException("The process executable path is unavailable.");
            actualPath = Path.GetFullPath(actualPath);
            if (!string.Equals(expectedPath, actualPath, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException(
                    $"The executable path does not match the expected target. Expected '{expectedPath}', found '{actualPath}'.");

            if (freshIdentity is not null
                && (freshIdentity.ProcessId != processId || freshIdentity.ProcessStartUtcTicks != startTicks))
                throw new InvalidOperationException("The process does not match the expected identity.");
            if (freshIdentity is not null)
                RevalidateProcess(process, processId, startTicks, actualPath);
            var actualHash = freshIdentity is null
                ? GetExecutableSha256(processId, startTicks, actualPath)
                : GetFreshExecutableSha256(actualPath);
            if (freshIdentity is not null)
                RevalidateProcess(process, processId, startTicks, actualPath);
            if (!string.Equals(expectedHash, actualHash, StringComparison.Ordinal))
                throw new InvalidOperationException(
                    $"The executable SHA-256 does not match the expected target. Expected '{expectedHash}', found '{actualHash}'.");

            var window = FindProcessWindow(processId);
            var geometry = GetClientGeometry(window);
            RevalidateProcess(process, processId, startTicks, actualPath);

            return new DesktopTarget(
                Environment.MachineName,
                processId,
                startTicks,
                FormatWindowHandle(window),
                actualPath,
                actualHash,
                IsTargetForeground(window),
                geometry.X,
                geometry.Y,
                geometry.Width,
                geometry.Height);
        }
        finally
        {
            foreach (var process in processes)
                process.Dispose();
        }
    }

    // A pinned request may select one of several same-name physical instances;
    // unpinned discovery still refuses ambiguity. The caller subsequently validates
    // the selected process start, executable path/hash, and window identity.
    internal static int SelectProcessIndex(IReadOnlyList<int> processIds, int? expectedPid, string processName)
    {
        if (expectedPid is null)
        {
            if (processIds.Count != 1)
                throw new InvalidOperationException(
                    $"Expected exactly one '{processName}' process, but found {processIds.Count}.");
            return 0;
        }

        var index = -1;
        for (var i = 0; i < processIds.Count; i++)
        {
            if (processIds[i] != expectedPid.Value)
                continue;
            if (index >= 0)
                throw new InvalidOperationException("The expected process PID is not unique.");
            index = i;
        }
        if (index < 0)
            throw new InvalidOperationException("The expected process PID is not running.");
        return index;
    }

    // Pin the admitted process object before input; PID recycling cannot rebind this handle.
    internal static PinnedInputTarget PinInputTarget(DesktopTarget target)
    {
        EnsureWindows();
        var process = Process.GetProcessById(target.ProcessId);
        try
        {
            _ = process.Handle;
            var window = ParseWindowHandle(target.WindowHandle);
            RevalidateTarget(target, window);
            RevalidateProcess(process, target.ProcessId, target.ProcessStartUtcTicks, target.ExecutablePath);
            var pinned = new PinnedInputTarget(target, process, window);
            if (!pinned.IsCurrent())
                throw new InvalidOperationException("The bound input target changed before admission.");
            return pinned;
        }
        catch
        {
            process.Dispose();
            throw;
        }
    }

    internal sealed record KeyReleaseWindow(IntPtr Handle, uint ThreadId);

    internal sealed class PinnedInputTarget(
        DesktopTarget target, Process process, IntPtr window) : IDisposable
    {
        private int releaseObservedBlur;
        internal KeyReleaseWindow? CaptureKeyReleaseWindow()
        {
            var thread = NativeMethods.GetWindowThreadProcessId(window, out var pid);
            var info = new GuiThreadInfo { Size = (uint)Marshal.SizeOf<GuiThreadInfo>() };
            if (pid != target.ProcessId || thread == 0
                || !NativeMethods.GetGUIThreadInfo(thread, ref info)
                || info.Focus == IntPtr.Zero || NativeMethods.GetAncestor(info.Focus, RootWindow) != window)
                return null;
            var focusThread = NativeMethods.GetWindowThreadProcessId(info.Focus, out var focusPid);
            return focusPid == target.ProcessId && focusThread != 0
                ? new KeyReleaseWindow(info.Focus, focusThread) : null;
        }

        // Release-only fallback for a key owned by this pinned request. SendInput
        // still clears the OS state unconditionally; this message can also clear
        // a message-based client's latch after focus has moved. Queue insertion
        // is not acknowledgment that the game consumed the release.
        internal string PostOwnedKeyUpIfBackground(char key, KeyReleaseWindow? releaseWindow)
        {
            if (IsTargetForeground(window))
                return "not-needed-foreground";
            Interlocked.Exchange(ref releaseObservedBlur, 1);
            if (NativeMethods.WaitForSingleObject(process.SafeHandle, 0) != 0x00000102
                || !NativeMethods.IsWindow(window) || releaseWindow is null
                || !NativeMethods.IsWindow(releaseWindow.Handle))
                return "unavailable-target-ended";
            _ = NativeMethods.GetWindowThreadProcessId(window, out var pid);
            var focusThread = NativeMethods.GetWindowThreadProcessId(releaseWindow.Handle, out var focusPid);
            if (pid != target.ProcessId || focusPid != target.ProcessId
                || focusThread != releaseWindow.ThreadId
                || NativeMethods.GetAncestor(releaseWindow.Handle, RootWindow) != window)
                return "unavailable-window-owner-changed";
            var parameters = KeyUpMessageParameters(key);
            if (!NativeMethods.PostMessageW(releaseWindow.Handle, 0x0101,
                new IntPtr(char.ToUpperInvariant(key)), new IntPtr(unchecked((int)parameters))))
                throw LastWin32("Owned background key-up message could not be queued.");
            return "queued-game-consumption-unverified";
        }

        // Only constant-time OS/window queries here: no process enumeration, file/hash
        // reads, MainModule access, or replacement-window discovery while input is held.
        internal bool IsCurrent()
        {
            if (Volatile.Read(ref releaseObservedBlur) != 0
                || NativeMethods.WaitForSingleObject(process.SafeHandle, 0) != 0x00000102
                || !NativeMethods.IsWindow(window) || !NativeMethods.IsWindowVisible(window)
                || NativeMethods.IsIconic(window) || !IsTargetForeground(window))
                return false;
            _ = NativeMethods.GetWindowThreadProcessId(window, out var pid);
            if (pid != target.ProcessId)
                return false;
            var geometry = GetClientGeometry(window);
            return geometry.X == target.ClientX && geometry.Y == target.ClientY
                && geometry.Width == target.ClientWidth && geometry.Height == target.ClientHeight;
        }

        public void Dispose() => process.Dispose();
    }

    public static byte[] CaptureBmp(DesktopTarget target)
    {
        ArgumentNullException.ThrowIfNull(target);
        EnsureWindows();
        var window = ParseWindowHandle(target.WindowHandle);
        RevalidateTarget(target, window);
        if (!IsTargetForeground(window))
            throw new InvalidOperationException("The desktop target must be foreground before centering the cursor.");
        var geometry = GetClientGeometry(window);
        ValidateCaptureDimensions(geometry.Width, geometry.Height);

        var windowDc = NativeMethods.GetDC(window);
        if (windowDc == IntPtr.Zero)
            throw LastWin32("GetDC failed for the target window.");

        IntPtr memoryDc = IntPtr.Zero;
        IntPtr bitmap = IntPtr.Zero;
        IntPtr previousObject = IntPtr.Zero;
        try
        {
            memoryDc = NativeMethods.CreateCompatibleDC(windowDc);
            if (memoryDc == IntPtr.Zero)
                throw LastWin32("CreateCompatibleDC failed.");
            bitmap = NativeMethods.CreateCompatibleBitmap(windowDc, geometry.Width, geometry.Height);
            if (bitmap == IntPtr.Zero)
                throw LastWin32("CreateCompatibleBitmap failed.");
            previousObject = NativeMethods.SelectObject(memoryDc, bitmap);
            if (previousObject == IntPtr.Zero || previousObject == new IntPtr(-1))
                throw LastWin32("SelectObject failed.");
            if (!NativeMethods.BitBlt(
                    memoryDc, 0, 0, geometry.Width, geometry.Height, windowDc, 0, 0, SourceCopy))
                throw LastWin32("BitBlt failed.");

            return EncodeBitmap(bitmap, memoryDc, geometry.Width, geometry.Height);
        }
        finally
        {
            if (previousObject != IntPtr.Zero && memoryDc != IntPtr.Zero)
                _ = NativeMethods.SelectObject(memoryDc, previousObject);
            if (bitmap != IntPtr.Zero)
                _ = NativeMethods.DeleteObject(bitmap);
            if (memoryDc != IntPtr.Zero)
                _ = NativeMethods.DeleteDC(memoryDc);
            _ = NativeMethods.ReleaseDC(window, windowDc);
        }
    }

    public static void SendKeys(IEnumerable<char> keys, bool down)
    {
        ArgumentNullException.ThrowIfNull(keys);
        EnsureWindows();
        var materialized = keys.ToArray();
        if (materialized.Length == 0)
            throw new ArgumentException("At least one key is required.", nameof(keys));
        var inputs = new Input[materialized.Length];
        for (var index = 0; index < materialized.Length; index++)
            inputs[index] = Keyboard(ScanCodeFor(materialized[index]), down);
        Send(inputs, "keyboard");
    }

    // One paired Unicode packet per character. No clipboard, raw movement keys, or Enter.
    // A partial delivery can leave one down packet. Release only that packet and stop.
    internal static void SendSurvivalDraft(string? nonce)
    {
        EnsureWindows();
        var draft = PlayerActionCommand.Draft(nonce);
        var inputs = new Input[draft.Length * 2];
        for (var i = 0; i < inputs.Length; i++)
        {
            inputs[i] = Keyboard(draft[i / 2], i % 2 == 0);
            inputs[i].Data.Keyboard.Flags = 0x0004u | (i % 2 == 0 ? 0u : KeyEventKeyUp);
        }
        var count = NativeMethods.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf<Input>());
        if (count == inputs.Length) return;
        if ((count & 1) != 0 && count < inputs.Length)
            Send([inputs[count]], "partial console packet release");
        throw new InvalidOperationException("Partial console draft. Review required before any further input.");
    }

    internal static string[] ReadPlayerActionInputs() => ReadPlayerActionInputs(null);

    internal static string[] ReadPlayerActionInputs(int? ownedVirtualKey)
    {
        EnsureWindows();
        return Enumerable.Range(1, 254)
            .Where(key => key != ownedVirtualKey && (NativeMethods.GetAsyncKeyState(key) & KeyStateDownMask) != 0)
            .Select(key => key switch { 0x0D => "enter", '4' => "4", _ => "other" }).Distinct().ToArray();
    }

    internal static uint LastInputTick()
    {
        EnsureWindows();
        var state = new LastInput { Size = (uint)Marshal.SizeOf<LastInput>() };
        if (!NativeMethods.GetLastInputInfo(ref state)) throw LastWin32("Last input time unavailable.");
        return state.Tick;
    }

    [StructLayout(LayoutKind.Sequential)]
    internal struct LastInput
    {
        internal uint Size;
        internal uint Tick;
    }

    public static void SendMouseButton(MouseButton button, bool down)
    {
        EnsureWindows();
        var flags = (button, down) switch
        {
            (MouseButton.Left, true) => MouseEventLeftDown,
            (MouseButton.Left, false) => MouseEventLeftUp,
            (MouseButton.Right, true) => MouseEventRightDown,
            (MouseButton.Right, false) => MouseEventRightUp,
            _ => throw new ArgumentOutOfRangeException(nameof(button), button, "Unsupported mouse button.")
        };
        Send([Mouse(flags: flags)], "mouse button");
    }

    public static void MoveRelative(int dx, int dy)
    {
        EnsureWindows();
        if (dx == 0 && dy == 0)
            return;
        Send([Mouse(dx, dy, flags: MouseEventMove)], "relative mouse movement");
    }

    public static void Wheel(int notches)
    {
        EnsureWindows();
        if (notches == 0)
            return;
        var wheelData = checked(notches * WheelDelta);
        Send([Mouse(mouseData: unchecked((uint)wheelData), flags: MouseEventWheel)], "mouse wheel");
    }

    public static void WheelToWindow(DesktopTarget target, int notches)
    {
        ArgumentNullException.ThrowIfNull(target);
        EnsureWindows();
        var wheelParameter = EncodeWheelWParam(notches);
        var window = ParseWindowHandle(target.WindowHandle);
        ValidateWheelWindowTarget(target, window);
        if (ReadPressedInputs().Length != 0)
            throw new InvalidOperationException(
                "Targeted wheel dispatch is blocked while Windows reports a bounded input down.");
        var cursor = GetCursorPosition();
        EnsureCursorWithinClient(window, cursor);
        var pointParameter = EncodeScreenPointLParam(cursor);
        ValidateWheelWindowTarget(target, window);

        SendWheelMessage(
            window,
            wheelParameter,
            pointParameter,
            static (targetWindow, message, wParam, lParam, flags, timeout) =>
            {
                var dispatch = NativeMethods.SendMessageTimeout(
                    targetWindow,
                    message,
                    wParam,
                    lParam,
                    flags,
                    timeout,
                    out _);
                return (dispatch, Marshal.GetLastWin32Error());
            });
    }

    public static DesktopPoint GetCursorPosition()
    {
        EnsureWindows();
        if (!NativeMethods.GetCursorPos(out var point))
            throw LastWin32("GetCursorPos failed.");
        return new DesktopPoint(point.X, point.Y);
    }

    /// <summary>
    /// Samples the Windows asynchronous high-bit state for the bounded control inputs.
    /// This is an operator diagnostic, not attestation of RIFT's internal key state.
    /// </summary>
    public static string[] ReadPressedInputs()
    {
        EnsureWindows();
        return DecodePressedInputs(NativeMethods.GetAsyncKeyState);
    }

    public static void SetCursorPosition(int x, int y)
    {
        EnsureWindows();
        if (!NativeMethods.SetCursorPos(x, y))
            throw LastWin32("SetCursorPos failed.");
    }

    public static DesktopPoint CenterCursor(DesktopTarget target)
    {
        ArgumentNullException.ThrowIfNull(target);
        EnsureWindows();
        var window = ParseWindowHandle(target.WindowHandle);
        RevalidateTarget(target, window);
        var geometry = GetClientGeometry(window);
        var center = GetClientCenter(geometry.X, geometry.Y, geometry.Width, geometry.Height);
        var previous = GetCursorPosition();
        SetCursorPosition(center.X, center.Y);
        return previous;
    }

    public static DesktopPoint TargetedClickPoint(DesktopTarget target, RiftReader2.Domain.ClickTarget click)
    {
        if (click.X < 0 || click.Y < 0 || click.Width is < 4 or > 128 || click.Height is < 4 or > 128
            || (long)click.X + click.Width > target.ClientWidth
            || (long)click.Y + click.Height > target.ClientHeight)
            throw new InvalidOperationException("Targeted button is outside the reviewed client area.");
        return new(checked(target.ClientX + click.X + click.Width / 2),
            checked(target.ClientY + click.Y + click.Height / 2));
    }

    public static void ValidateTargetedClickPosition(
        DesktopTarget target, RiftReader2.Domain.ClickTarget click, DesktopPoint actual)
    {
        var expected = TargetedClickPoint(target, click);
        // Allow tiny cursor rounding, but never drift to another part of the button or screen.
        if (Math.Abs((long)actual.X - expected.X) > 1 || Math.Abs((long)actual.Y - expected.Y) > 1)
            throw new InvalidOperationException("Targeted click cursor drifted; no button press allowed.");
    }

    public static CursorPreparation PrepareTargetedClick(DesktopTarget target, RiftReader2.Domain.ClickTarget click)
    {
        var point = TargetedClickPoint(target, click);
        RequireTargetedClickWindow(target);
        EnsureNoMouseButtonDown(NativeMethods.GetAsyncKeyState);
        var original = GetCursorPosition();
        SetCursorPosition(point.X, point.Y);
        RequireTargetedClickWindow(target);
        ValidateTargetedClickPosition(target, click, GetCursorPosition());
        return new(original, point, original != point);
    }

    public static void RequireTargetedClickWindow(DesktopTarget target)
    {
        var window = ParseWindowHandle(target.WindowHandle);
        RevalidateTarget(target, window);
        var geometry = GetClientGeometry(window);
        if (!IsTargetForeground(window) || geometry.X != target.ClientX || geometry.Y != target.ClientY
            || geometry.Width != target.ClientWidth || geometry.Height != target.ClientHeight)
            throw new InvalidOperationException("Targeted click window changed after review.");
    }

    public static CursorPreparation PrepareCursor(DesktopTarget target, int deltaX, int deltaY)
    {
        ArgumentNullException.ThrowIfNull(target);
        EnsureWindows();
        var window = ParseWindowHandle(target.WindowHandle);
        RevalidateTarget(target, window);
        if (!IsTargetForeground(window))
            throw new InvalidOperationException("The desktop target must be foreground before preparing the cursor.");

        var geometry = GetClientGeometry(window);
        var original = GetCursorPosition();
        var plan = PlanCursorPreparation(
            original,
            geometry.X,
            geometry.Y,
            geometry.Width,
            geometry.Height,
            deltaX,
            deltaY);
        EnsureNoMouseButtonDown(NativeMethods.GetAsyncKeyState);
        if (!plan.Repositioned)
            return plan;

        SetCursorPosition(plan.PreparedPosition.X, plan.PreparedPosition.Y);
        var actual = GetCursorPosition();
        if (actual != plan.PreparedPosition)
            throw new InvalidOperationException(
                $"Cursor placement verification failed. Expected {plan.PreparedPosition}, found {actual}.");
        RevalidateTarget(target, window);
        if (!IsTargetForeground(window))
            throw new InvalidOperationException("The desktop target lost foreground during cursor preparation.");
        return plan;
    }

    public static ushort ScanCodeFor(char key) => char.ToLowerInvariant(key) switch
    {
        '\t' => 0x0F,
        '\r' => 0x1C,
        '4' => 0x05,
        'q' => 0x10,
        'w' => 0x11,
        'e' => 0x12,
        'a' => 0x1E,
        's' => 0x1F,
        'd' => 0x20,
        _ => throw new ArgumentOutOfRangeException(nameof(key), key, "Only W, A, S, D, Q, and E are supported.")
    };

    internal static uint KeyUpMessageParameters(char key) =>
        1u | ((uint)ScanCodeFor(key) << 16) | 0xC0000000u;

    private static void EnsureWindows()
    {
        if (!OperatingSystem.IsWindows())
            throw new PlatformNotSupportedException("Windows desktop control requires Windows.");
    }

    private static string NormalizeSha256(string value)
    {
        var normalized = value.Trim().ToUpperInvariant();
        if (normalized.Length != 64 || normalized.Any(character => !Uri.IsHexDigit(character)))
            throw new ArgumentException("Expected executable SHA-256 must be 64 hexadecimal characters.", nameof(value));
        return normalized;
    }

    private static string GetExecutableSha256(int processId, long startTicks, string executablePath)
    {
        var info = new FileInfo(executablePath);
        var key = new ExecutableCacheKey(
            processId,
            startTicks,
            executablePath,
            info.Length,
            info.LastWriteTimeUtc.Ticks);
        return ExecutableHashes.GetOrAdd(key, static item =>
        {
            using var stream = new FileStream(
                item.Path, FileMode.Open, FileAccess.Read, FileShare.Read, 128 * 1024, FileOptions.SequentialScan);
            return Convert.ToHexString(SHA256.HashData(stream));
        });
    }

    // Keep the handle open throughout the byte read and stability checks. FileShare.Read
    // denies concurrent writes and replacement; no metadata-keyed cache is consulted.
    internal static string GetFreshExecutableSha256(string executablePath)
    {
        var before = new FileInfo(executablePath);
        var length = before.Length;
        var writeTicks = before.LastWriteTimeUtc.Ticks;
        var creationTicks = before.CreationTimeUtc.Ticks;
        using var stream = new FileStream(executablePath, FileMode.Open, FileAccess.Read,
            FileShare.Read, 128 * 1024, FileOptions.SequentialScan);
        var hash = Convert.ToHexString(SHA256.HashData(stream));
        var after = new FileInfo(executablePath);
        if (stream.Length != length || after.Length != length
            || after.LastWriteTimeUtc.Ticks != writeTicks || after.CreationTimeUtc.Ticks != creationTicks)
            throw new InvalidOperationException("Executable file changed during fresh-byte identity inspection.");
        return hash;
    }

    private static IntPtr FindProcessWindow(int processId)
    {
        IntPtr selected = IntPtr.Zero;
        long selectedArea = -1;
        if (!NativeMethods.EnumWindows((window, parameter) =>
            {
                _ = parameter;
                _ = NativeMethods.GetWindowThreadProcessId(window, out var candidateProcessId);
                if (candidateProcessId != processId ||
                    !NativeMethods.IsWindowVisible(window) ||
                    NativeMethods.IsIconic(window) ||
                    NativeMethods.GetWindow(window, WindowOwner) != IntPtr.Zero ||
                    !NativeMethods.GetClientRect(window, out var rect))
                    return true;
                var width = rect.Right - rect.Left;
                var height = rect.Bottom - rect.Top;
                var area = (long)width * height;
                if (width > 0 && height > 0 && area > selectedArea)
                {
                    selected = window;
                    selectedArea = area;
                }
                return true;
            }, IntPtr.Zero))
            throw LastWin32("EnumWindows failed.");
        if (selected == IntPtr.Zero)
            throw new InvalidOperationException("No visible top-level client window belongs to the target process.");
        return selected;
    }

    private static ClientGeometry GetClientGeometry(IntPtr window)
    {
        if (!NativeMethods.GetClientRect(window, out var rect))
            throw LastWin32("GetClientRect failed for the target window.");
        var origin = new Point();
        if (!NativeMethods.ClientToScreen(window, ref origin))
            throw LastWin32("ClientToScreen failed for the target window.");
        return new ClientGeometry(origin.X, origin.Y, rect.Right - rect.Left, rect.Bottom - rect.Top);
    }

    private static DesktopPoint GetClientCenter(int x, int y, int width, int height)
    {
        if (width <= 0 || height <= 0)
            throw new InvalidOperationException("The target client area is empty.");
        return new DesktopPoint(checked(x + (width / 2)), checked(y + (height / 2)));
    }

    private static CursorPreparation PlanCursorPreparation(
        DesktopPoint cursor,
        int clientX,
        int clientY,
        int clientWidth,
        int clientHeight,
        int deltaX,
        int deltaY)
    {
        ValidateCaptureDimensions(clientWidth, clientHeight);
        var right = checked((long)clientX + clientWidth - 1);
        var bottom = checked((long)clientY + clientHeight - 1);
        if (right is < int.MinValue or > int.MaxValue || bottom is < int.MinValue or > int.MaxValue)
            throw new InvalidOperationException("The target client geometry exceeds desktop coordinate bounds.");

        var maximumDelta = Math.Max(Math.Abs((long)deltaX), Math.Abs((long)deltaY));
        var requiredHeadroom = CursorSafetyPixels + maximumDelta;
        var hasHeadroom = HasRequiredHeadroom(
            cursor, clientX, clientY, right, bottom, requiredHeadroom);
        if (hasHeadroom)
            return new CursorPreparation(cursor, cursor, Repositioned: false);

        var center = GetClientCenter(clientX, clientY, clientWidth, clientHeight);
        if (!HasRequiredHeadroom(center, clientX, clientY, right, bottom, requiredHeadroom))
            throw new InvalidOperationException(
                $"The target client area cannot provide {requiredHeadroom} pixels of cursor headroom.");
        return new CursorPreparation(cursor, center, Repositioned: true);
    }

    private static bool HasRequiredHeadroom(
        DesktopPoint point,
        int clientX,
        int clientY,
        long right,
        long bottom,
        long requiredHeadroom) =>
        (long)point.X - clientX >= requiredHeadroom &&
        right - point.X >= requiredHeadroom &&
        (long)point.Y - clientY >= requiredHeadroom &&
        bottom - point.Y >= requiredHeadroom;

    private static string[] DecodePressedInputs(Func<int, short> getState)
    {
        ArgumentNullException.ThrowIfNull(getState);
        return DiagnosticInputs
            .Where(input => (getState(input.VirtualKey) & KeyStateDownMask) != 0)
            .Select(input => input.Name)
            .ToArray();
    }

    private static bool IsAnyMouseButtonDown(Func<int, short> getState)
    {
        ArgumentNullException.ThrowIfNull(getState);
        return (getState(VirtualKeyLeftMouse) & KeyStateDownMask) != 0 ||
            (getState(VirtualKeyRightMouse) & KeyStateDownMask) != 0 ||
            (getState(VirtualKeyMiddleMouse) & KeyStateDownMask) != 0;
    }

    private static void EnsureNoMouseButtonDown(Func<int, short> getState)
    {
        if (IsAnyMouseButtonDown(getState))
            throw new InvalidOperationException(
                "Cursor preparation is blocked while Windows reports a mouse button down.");
    }

    private static UIntPtr EncodeWheelWParam(int notches)
    {
        if (notches is < -3 or > 3 or 0)
            throw new ArgumentOutOfRangeException(
                nameof(notches), notches, "Targeted wheel notches must be from -3 through -1 or 1 through 3.");
        var delta = checked((short)(notches * WheelDelta));
        var packed = (uint)(ushort)delta << 16;
        return new UIntPtr(packed);
    }

    private static IntPtr EncodeScreenPointLParam(DesktopPoint point)
    {
        if (point.X is < short.MinValue or > short.MaxValue ||
            point.Y is < short.MinValue or > short.MaxValue)
            throw new InvalidOperationException(
                "The cursor screen coordinates cannot be represented in a WM_MOUSEWHEEL message.");
        var packed = (uint)(ushort)(short)point.X | ((uint)(ushort)(short)point.Y << 16);
        return new IntPtr(unchecked((int)packed));
    }

    private static void ValidateWheelWindowTarget(DesktopTarget target, IntPtr window)
    {
        RevalidateTarget(target, window);
        if (!IsTargetForeground(window))
            throw new InvalidOperationException(
                "The exact desktop target must be foreground before targeted wheel dispatch.");
        var geometry = GetClientGeometry(window);
        if (!HasReviewedGeometry(
                target,
                geometry.X,
                geometry.Y,
                geometry.Width,
                geometry.Height))
            throw new InvalidOperationException(
                "The target client geometry changed after visual review.");
    }

    private static bool HasReviewedGeometry(
        DesktopTarget target,
        int clientX,
        int clientY,
        int clientWidth,
        int clientHeight) =>
        target.ClientX == clientX &&
        target.ClientY == clientY &&
        target.ClientWidth == clientWidth &&
        target.ClientHeight == clientHeight;

    private static void EnsureCursorWithinClient(IntPtr window, DesktopPoint cursor)
    {
        var geometry = GetClientGeometry(window);
        var right = checked((long)geometry.X + geometry.Width);
        var bottom = checked((long)geometry.Y + geometry.Height);
        if (geometry.Width <= 0 || geometry.Height <= 0 ||
            cursor.X < geometry.X || cursor.X >= right ||
            cursor.Y < geometry.Y || cursor.Y >= bottom)
            throw new InvalidOperationException(
                "The cursor must be inside the target client area before targeted wheel dispatch.");
    }

    private static void SendWheelMessage(
        IntPtr window,
        UIntPtr wheelParameter,
        IntPtr pointParameter,
        Func<IntPtr, uint, UIntPtr, IntPtr, uint, uint, (IntPtr ReturnValue, int Error)> sender)
    {
        ArgumentNullException.ThrowIfNull(sender);
        var outcome = sender(
            window,
            WindowMessageMouseWheel,
            wheelParameter,
            pointParameter,
            WheelMessageTimeoutFlags,
            WheelMessageTimeoutMilliseconds);
        if (outcome.ReturnValue == IntPtr.Zero)
            throw new Win32Exception(
                outcome.Error,
                "Targeted wheel dispatch failed or timed out; dispatch outcome is unknown and must not be retried automatically.");
    }

    private static bool IsTargetForeground(IntPtr targetWindow)
    {
        var foreground = NativeMethods.GetForegroundWindow();
        if (foreground == IntPtr.Zero)
            return false;
        if (foreground == targetWindow)
            return true;
        return NativeMethods.GetAncestor(foreground, RootWindow) == targetWindow;
    }

    private static void ValidateCaptureDimensions(int width, int height)
    {
        if (width is <= 0 or > MaxCaptureWidth || height is <= 0 or > MaxCaptureHeight)
            throw new InvalidOperationException(
                $"Client capture dimensions {width}x{height} are outside the supported 1..{MaxCaptureWidth} by 1..{MaxCaptureHeight} bounds.");
    }

    private static void RevalidateTarget(DesktopTarget target, IntPtr window)
    {
        if (!string.Equals(target.MachineName, Environment.MachineName, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("The desktop target belongs to a different machine.");
        if (!NativeMethods.IsWindow(window))
            throw new InvalidOperationException("The desktop target window no longer exists.");
        if (!NativeMethods.IsWindowVisible(window) || NativeMethods.IsIconic(window))
            throw new InvalidOperationException("The desktop target window is hidden or minimized.");
        _ = NativeMethods.GetWindowThreadProcessId(window, out var windowProcessId);
        if (windowProcessId != target.ProcessId)
            throw new InvalidOperationException("The desktop target window no longer belongs to the bound process.");

        using var process = Process.GetProcessById(target.ProcessId);
        RevalidateProcess(process, target.ProcessId, target.ProcessStartUtcTicks, target.ExecutablePath);
        var currentHash = GetExecutableSha256(
            target.ProcessId,
            target.ProcessStartUtcTicks,
            target.ExecutablePath);
        if (!string.Equals(NormalizeSha256(target.ExecutableSha256), currentHash, StringComparison.Ordinal))
            throw new InvalidOperationException("The desktop target executable hash changed.");
    }

    private static void RevalidateProcess(
        Process process,
        int expectedProcessId,
        long expectedStartTicks,
        string expectedPath)
    {
        process.Refresh();
        var actualPath = process.MainModule?.FileName;
        if (process.HasExited ||
            process.Id != expectedProcessId ||
            process.StartTime.ToUniversalTime().Ticks != expectedStartTicks ||
            string.IsNullOrWhiteSpace(actualPath) ||
            !string.Equals(Path.GetFullPath(actualPath), expectedPath, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("The desktop target process identity changed during inspection.");
    }

    private static byte[] EncodeBitmap(IntPtr bitmap, IntPtr memoryDc, int width, int height)
    {
        ValidateCaptureDimensions(width, height);
        var pixelLength = checked(width * height * 4);
        var pixels = new byte[pixelLength];
        var info = new BitmapInfo
        {
            Header = new BitmapInfoHeader
            {
                Size = BitmapInfoHeaderSize,
                Width = width,
                Height = -height,
                Planes = 1,
                BitCount = 32,
                Compression = 0,
                SizeImage = (uint)pixelLength
            }
        };
        var scanLines = NativeMethods.GetDIBits(
            memoryDc, bitmap, 0, (uint)height, pixels, ref info, DibRgbColors);
        if (scanLines != height)
            throw LastWin32($"GetDIBits returned {scanLines} of {height} scan lines.");

        var result = new byte[checked(BitmapFileHeaderSize + BitmapInfoHeaderSize + pixelLength)];
        WriteBitmapHeader(result, width, height, pixelLength);
        pixels.CopyTo(result, BitmapFileHeaderSize + BitmapInfoHeaderSize);
        return result;
    }

    private static void WriteBitmapHeader(Span<byte> output, int width, int height, int pixelLength)
    {
        ValidateCaptureDimensions(width, height);
        if (pixelLength != checked(width * height * 4) ||
            output.Length < BitmapFileHeaderSize + BitmapInfoHeaderSize + pixelLength)
            throw new ArgumentException("The bitmap buffer size does not match its dimensions.", nameof(output));

        output[0] = (byte)'B';
        output[1] = (byte)'M';
        BinaryPrimitives.WriteUInt32LittleEndian(output[2..], (uint)output.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(output[10..], BitmapFileHeaderSize + BitmapInfoHeaderSize);
        BinaryPrimitives.WriteUInt32LittleEndian(output[14..], BitmapInfoHeaderSize);
        BinaryPrimitives.WriteInt32LittleEndian(output[18..], width);
        BinaryPrimitives.WriteInt32LittleEndian(output[22..], -height);
        BinaryPrimitives.WriteUInt16LittleEndian(output[26..], 1);
        BinaryPrimitives.WriteUInt16LittleEndian(output[28..], 32);
        BinaryPrimitives.WriteUInt32LittleEndian(output[34..], (uint)pixelLength);
    }

    private static Input Keyboard(ushort scanCode, bool down) => new()
    {
        Type = InputKeyboard,
        Data = new InputUnion
        {
            Keyboard = new KeyboardInput
            {
                ScanCode = scanCode,
                Flags = KeyEventScanCode | (down ? 0u : KeyEventKeyUp)
            }
        }
    };

    private static Input Mouse(int dx = 0, int dy = 0, uint mouseData = 0, uint flags = 0) => new()
    {
        Type = InputMouse,
        Data = new InputUnion
        {
            Mouse = new MouseInput { Dx = dx, Dy = dy, MouseData = mouseData, Flags = flags }
        }
    };

    private static void Send(Input[] inputs, string operation)
    {
        var sent = NativeMethods.SendInput((uint)inputs.Length, inputs, Marshal.SizeOf<Input>());
        if (sent != inputs.Length)
            throw LastWin32(
                $"SendInput delivered {sent} of {inputs.Length} events for {operation}; the caller must release the full intended input set.");
    }

    private static string FormatWindowHandle(IntPtr window) => $"0x{window.ToInt64():X}";

    private static IntPtr ParseWindowHandle(string value)
    {
        if (string.IsNullOrWhiteSpace(value) ||
            !long.TryParse(
                value.AsSpan().StartsWith("0x", StringComparison.OrdinalIgnoreCase) ? value.AsSpan(2) : value.AsSpan(),
                System.Globalization.NumberStyles.AllowHexSpecifier,
                System.Globalization.CultureInfo.InvariantCulture,
                out var parsed) ||
            parsed == 0)
            throw new InvalidOperationException("The desktop target window handle is invalid.");
        return new IntPtr(parsed);
    }

    private static Win32Exception LastWin32(string message) =>
        new(Marshal.GetLastWin32Error(), message);

    private sealed record ExecutableCacheKey(
        int ProcessId,
        long ProcessStartUtcTicks,
        string Path,
        long Length,
        long LastWriteUtcTicks);

    private readonly record struct ClientGeometry(int X, int Y, int Width, int Height);

    [StructLayout(LayoutKind.Sequential)]
    private struct Point
    {
        public int X;
        public int Y;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Rect
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BitmapInfoHeader
    {
        public uint Size;
        public int Width;
        public int Height;
        public ushort Planes;
        public ushort BitCount;
        public uint Compression;
        public uint SizeImage;
        public int XPixelsPerMeter;
        public int YPixelsPerMeter;
        public uint ColorsUsed;
        public uint ColorsImportant;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BitmapInfo
    {
        public BitmapInfoHeader Header;
    }

    [StructLayout(LayoutKind.Explicit, Size = 40)]
    private struct Input
    {
        [FieldOffset(0)] public uint Type;
        [FieldOffset(8)] public InputUnion Data;
    }

    [StructLayout(LayoutKind.Explicit, Size = 32)]
    private struct InputUnion
    {
        [FieldOffset(0)] public MouseInput Mouse;
        [FieldOffset(0)] public KeyboardInput Keyboard;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MouseInput
    {
        public int Dx;
        public int Dy;
        public uint MouseData;
        public uint Flags;
        public uint Time;
        public UIntPtr ExtraInfo;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct KeyboardInput
    {
        public ushort VirtualKey;
        public ushort ScanCode;
        public uint Flags;
        public uint Time;
        public UIntPtr ExtraInfo;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct GuiThreadInfo
    {
        public uint Size, Flags;
        public IntPtr Active, Focus, Capture, MenuOwner, MoveSize, Caret;
        public int CaretLeft, CaretTop, CaretRight, CaretBottom;
    }

    private static class NativeMethods
    {
        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool GetGUIThreadInfo(uint threadId, ref GuiThreadInfo info);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool PostMessageW(IntPtr window, uint message, IntPtr wParam, IntPtr lParam);

        [DllImport("kernel32.dll", SetLastError = true)]
        internal static extern uint WaitForSingleObject(
            Microsoft.Win32.SafeHandles.SafeProcessHandle handle, uint milliseconds);

        internal delegate bool EnumWindowsProc(IntPtr window, IntPtr parameter);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool EnumWindows(EnumWindowsProc callback, IntPtr parameter);

        [DllImport("user32.dll")]
        internal static extern uint GetWindowThreadProcessId(IntPtr window, out int processId);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool IsWindowVisible(IntPtr window);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool IsIconic(IntPtr window);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool IsWindow(IntPtr window);

        [DllImport("user32.dll")]
        internal static extern IntPtr GetWindow(IntPtr window, uint command);

        [DllImport("user32.dll")]
        internal static extern IntPtr GetAncestor(IntPtr window, uint flags);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool GetClientRect(IntPtr window, out Rect rect);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool ClientToScreen(IntPtr window, ref Point point);

        [DllImport("user32.dll")]
        internal static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool GetCursorPos(out Point point);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetCursorPos(int x, int y);

        [DllImport("user32.dll")]
        internal static extern short GetAsyncKeyState(int virtualKey);

        [DllImport("user32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool GetLastInputInfo(ref LastInput state);

        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", SetLastError = true)]
        internal static extern IntPtr SendMessageTimeout(
            IntPtr window,
            uint message,
            UIntPtr wParam,
            IntPtr lParam,
            uint flags,
            uint timeoutMilliseconds,
            out UIntPtr result);

        [DllImport("user32.dll", SetLastError = true)]
        internal static extern IntPtr GetDC(IntPtr window);

        [DllImport("user32.dll", SetLastError = true)]
        internal static extern int ReleaseDC(IntPtr window, IntPtr deviceContext);

        [DllImport("user32.dll", SetLastError = true)]
        internal static extern uint SendInput(uint inputCount, [In] Input[] inputs, int inputSize);

        [DllImport("gdi32.dll", SetLastError = true)]
        internal static extern IntPtr CreateCompatibleDC(IntPtr deviceContext);

        [DllImport("gdi32.dll", SetLastError = true)]
        internal static extern IntPtr CreateCompatibleBitmap(IntPtr deviceContext, int width, int height);

        [DllImport("gdi32.dll", SetLastError = true)]
        internal static extern IntPtr SelectObject(IntPtr deviceContext, IntPtr value);

        [DllImport("gdi32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool DeleteObject(IntPtr value);

        [DllImport("gdi32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool DeleteDC(IntPtr deviceContext);

        [DllImport("gdi32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool BitBlt(
            IntPtr destination,
            int destinationX,
            int destinationY,
            int width,
            int height,
            IntPtr source,
            int sourceX,
            int sourceY,
            uint rasterOperation);

        [DllImport("gdi32.dll", SetLastError = true)]
        internal static extern int GetDIBits(
            IntPtr deviceContext,
            IntPtr bitmap,
            uint startScan,
            uint scanLines,
            [Out] byte[] bits,
            ref BitmapInfo bitmapInfo,
            uint usage);
    }
}
