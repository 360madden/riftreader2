using System.Text.Json;
using System.Text.Json.Serialization.Metadata;

namespace RiftReader2.Infrastructure;

public static class JsonReportWriter
{
    /// <summary>Publishes a complete report without replacing existing evidence.</summary>
    public static Task WriteNewAsync<T>(string path, T report, CancellationToken cancellationToken = default) =>
        WriteNewAsync(path, report, null, cancellationToken);

    /// <summary>Only bounded reports should opt into buffered source-generated serialization.</summary>
    public static async Task WriteNewAsync<T>(string path, T report,
        JsonTypeInfo<T>? bufferedTypeInfo, CancellationToken cancellationToken)
    {
        var fullPath = Path.GetFullPath(path);
        var directory = Path.GetDirectoryName(fullPath)!;
        Directory.CreateDirectory(directory);
        var temporary = Path.Combine(directory, $".{Path.GetFileName(fullPath)}.{Guid.NewGuid():N}.tmp");
        try
        {
            await using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                if (bufferedTypeInfo is null)
                    await JsonSerializer.SerializeAsync(stream, report, JsonFormat.Options, cancellationToken);
                else
                {
                    cancellationToken.ThrowIfCancellationRequested();
                    var bytes = JsonSerializer.SerializeToUtf8Bytes(report, bufferedTypeInfo);
                    await stream.WriteAsync(bytes, cancellationToken);
                }
                await stream.FlushAsync(cancellationToken);
                stream.Flush(flushToDisk: true);
            }
            cancellationToken.ThrowIfCancellationRequested();
            File.Move(temporary, fullPath, overwrite: false);
        }
        finally
        {
            if (File.Exists(temporary))
                File.Delete(temporary);
        }
    }
}
