using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace CliAgentCs.Tools;

public record ToolResult(bool Ok, int? ExitCode, string Stdout, string Stderr);

public static class ShellTool
{
    private static readonly string[] DangerousPatterns = new[]
    {
        "rm -rf /", "rm -rf /*", "mkfs", "dd if=/dev/", ":\\(\\){ :|:& };:",
        "shutdown -h", "shutdown -r", "reboot", "halt",
        "format c:", "format d:", "diskpart", "bcdedit /delete", "reg delete ",
        "del /s /q c:\\", "rd /s /q c:\\", "Remove-Item -Path C:\\ -Recurse -Force"
    };

    private static bool IsDangerous(string cmd)
    {
        var lower = cmd.ToLowerInvariant();
        foreach (var pat in DangerousPatterns)
        {
            if (lower.Contains(pat.ToLowerInvariant())) return true;
        }
        return false;
    }

    public static ToolResult Run(string command, int timeoutSeconds = 300)
    {
        var allowWrite = (Environment.GetEnvironmentVariable("ALLOW_SHELL_WRITE") ?? "false").ToLowerInvariant() is "1" or "true" or "yes";
        if (!allowWrite && IsDangerous(command))
        {
            return new ToolResult(false, null, "", "Blocked potentially destructive command. Set ALLOW_SHELL_WRITE=true to override.");
        }

        try
        {
            var psi = DetectShell(command);
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.UseShellExecute = false;

            using var proc = new Process { StartInfo = psi };
            var sbOut = new StringBuilder();
            var sbErr = new StringBuilder();
            proc.OutputDataReceived += (_, e) => { if (e.Data is not null) sbOut.AppendLine(e.Data); };
            proc.ErrorDataReceived += (_, e) => { if (e.Data is not null) sbErr.AppendLine(e.Data); };

            proc.Start();
            proc.BeginOutputReadLine();
            proc.BeginErrorReadLine();

            if (!proc.WaitForExit(timeoutSeconds * 1000))
            {
                try { proc.Kill(true); } catch { /* ignore */ }
                return new ToolResult(false, null, "", $"Command timed out after {timeoutSeconds}s");
            }
            var code = proc.ExitCode;
            return new ToolResult(code == 0, code, sbOut.ToString().Trim(), sbErr.ToString().Trim());
        }
        catch (Exception ex)
        {
            return new ToolResult(false, null, "", ex.Message);
        }
    }

    private static ProcessStartInfo DetectShell(string command)
    {
        if (RuntimeInformation.IsOSPlatform(OSPlatform.Windows))
        {
            // Prefer pwsh if available
            var pwsh = FindOnPath("pwsh.exe");
            if (pwsh is not null) return new ProcessStartInfo(pwsh, $"-NoLogo -NoProfile -Command \"{command}\"");
            return new ProcessStartInfo("cmd.exe", "/C " + command);
        }
        // Unix
        if (File.Exists("/bin/bash")) return new ProcessStartInfo("/bin/bash", "-lc \"" + command.Replace("\"", "\\\"") + "\"");
        return new ProcessStartInfo("/bin/sh", "-lc '" + command.Replace("'", "'\\''") + "'");
    }

    private static string? FindOnPath(string exe)
    {
        var path = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
        foreach (var dir in path.Split(Path.PathSeparator))
        {
            try
            {
                var candidate = Path.Combine(dir.Trim(), exe);
                if (File.Exists(candidate)) return candidate;
            }
            catch { /* ignore */ }
        }
        return null;
    }
}
