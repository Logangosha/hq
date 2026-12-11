// Start HQ.exe: double-click to start HQ with no window (like the sign-in launcher, hq/startup.py) and open it in the browser.
// Built on this PC with: C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:winexe /out:"Start HQ.exe" start-hq.cs
using System;
using System.Diagnostics;
using System.IO;
using System.Net.Sockets;
using System.Threading;
using System.Windows.Forms;

class StartHQ
{
    const string Url = "http://localhost:8765";

    static bool Running()
    {
        try { using (var c = new TcpClient()) return c.ConnectAsync("127.0.0.1", 8765).Wait(1000) && c.Connected; }
        catch { return false; }
    }

    static void Main()
    {
        if (!Running())
        {
            var folder = AppDomain.CurrentDomain.BaseDirectory;
            try
            {
                Process.Start(new ProcessStartInfo("pythonw", "-m hq") { WorkingDirectory = folder, UseShellExecute = false, CreateNoWindow = true });
            }
            catch (Exception e)
            {
                MessageBox.Show("Couldn't start HQ: " + e.Message, "HQ");
                return;
            }
            for (int i = 0; i < 30 && !Running(); i++) Thread.Sleep(1000);
            if (!Running())
            {
                MessageBox.Show("HQ didn't start. See " + Path.Combine(folder, "data", "hq.log"), "HQ");
                return;
            }
        }
        Process.Start(Url);
    }
}
