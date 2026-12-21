using System.Diagnostics;
using System.IO;
using System.Text.Json;

namespace CamStudio.Services;

internal sealed record LastConnection(string Host, int Port)
{
    private static readonly string SettingsPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "CamStudio", "connection.json");

    public static LastConnection? Load()
    {
        try
        {
            var saved = JsonSerializer.Deserialize<LastConnection>(File.ReadAllText(SettingsPath));
            return saved is { Port: >= 1 and <= 65535 } &&
                Uri.CheckHostName(saved.Host) != UriHostNameType.Unknown ? saved : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException)
        {
            return null;
        }
    }

    public void Save()
    {
        var temp = SettingsPath + "." + Guid.NewGuid() + ".tmp";
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(SettingsPath)!);
            File.WriteAllText(temp, JsonSerializer.Serialize(this));
            File.Move(temp, SettingsPath, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Trace.WriteLine(e.Message);
            try { File.Delete(temp); }
            catch (Exception cleanup) when (cleanup is IOException or UnauthorizedAccessException)
            {
                Trace.WriteLine(cleanup.Message);
            }
        }
    }
}
