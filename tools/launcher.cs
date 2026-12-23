// Actorsmith Studio.exe: starts Studio on One Click Retarget's Python, as Actorsmith Studio.bat does, but with an icon and
// no console window. It must stay in its own folder. Build it with tools\build_launcher.bat.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("Actorsmith Studio")]
[assembly: AssemblyProduct("Actorsmith Studio")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

static class Launcher
{
    static string FindPython(string folder)
    {
        string chosen = Environment.GetEnvironmentVariable("STUDIO_PYTHON");
        if (!string.IsNullOrEmpty(chosen)) return chosen;
        string own = Path.Combine(folder, @"python\qt\pythonw.exe");  // a release carries its own
        if (File.Exists(own)) return own;
        string ocr = Environment.GetEnvironmentVariable("STUDIO_OCR");
        foreach (string program in new[] { ocr, Path.Combine(folder, @"..\OneClickRetargetStandalone") })
        {
            if (string.IsNullOrEmpty(program)) continue;
            string python = Path.GetFullPath(Path.Combine(program, @".venv\Scripts\pythonw.exe"));
            if (File.Exists(python)) return python;
        }
        return null;
    }

    static void Fail(string text)
    {
        MessageBox.Show(text, "Actorsmith Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }

    [STAThread]
    static int Main(string[] args)
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        if (!File.Exists(Path.Combine(folder, @"studio\__main__.py")))
        {
            Fail("Actorsmith Studio.exe must stay in its own folder.\nTo start it from elsewhere, make a shortcut to it.");
            return 1;
        }
        string python = FindPython(folder);
        if (python == null)
        {
            Fail("One Click Retarget's Python was not found next to this folder.\nSet up OneClickRetargetStandalone first, or set STUDIO_PYTHON.");
            return 1;
        }
        StringBuilder line = new StringBuilder("-m studio");
        foreach (string arg in args) line.Append(" \"").Append(arg.TrimEnd('\\')).Append('"');
        try
        {
            Process.Start(new ProcessStartInfo(python, line.ToString()) { WorkingDirectory = folder, UseShellExecute = false });
        }
        catch (Exception error)
        {
            Fail("Actorsmith Studio could not be started:\n" + error.Message);
            return 1;
        }
        return 0;
    }
}
