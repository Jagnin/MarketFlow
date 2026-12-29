// Native Windows entry point for the bundled, local-only workspace. C# 5 / .NET 4.8.
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace MarketFlow
{
    internal static class Program
    {
        private const string Instance = @"Local\MarketFlow.Desktop.1";
        private const string Activate = @"Local\MarketFlow.Desktop.Show.1";

        [STAThread]
        private static int Main(string[] args)
        {
            bool smoke = args.Length == 1 && args[0] == "--smoke-test";
            if (!smoke && args.Length != 0) return 2;
            try
            {
                // Create the event first so a second click during startup is never lost.
                using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, Activate))
                using (var mutex = new Mutex(false, Instance))
                {
                    bool acquired;
                    try { acquired = mutex.WaitOne(0); }
                    catch (AbandonedMutexException) { acquired = true; }
                    if (!acquired)
                    {
                        if (smoke) return ReportFailure(true, "running");
                        show.Set();
                        return 0;
                    }
                    try
                    {
                        using (var backend = new Backend())
                        {
                            backend.Start();
                            if (smoke) return backend.SmokeTest();
                            Application.EnableVisualStyles();
                            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
                            using (var tray = new Tray(backend, show))
                            {
                                Application.Run(tray);
                                return tray.ExitCode;
                            }
                        }
                    }
                    finally { mutex.ReleaseMutex(); }
                }
            }
            catch (Exception)
            {
                // Never expose a subprocess diagnostic, path, argument or credential.
                return ReportFailure(smoke, "startup");
            }
        }

        internal static int ReportFailure(bool smoke, string code)
        {
            if (smoke)
            {
                Console.WriteLine("ERROR " + code);
                return 1;
            }
            string message;
            switch (code)
            {
                case "data":
                    message = "无法打开本机数据。请检查磁盘空间和数据文件夹的读写权限，并关闭其他正在使用该工作区的程序。";
                    break;
                case "config":
                    message = "本机配置有误。请核对 MarketFlow 的设置文件后重新启动。";
                    break;
                case "port":
                    message = "未能打开本机服务端口。请稍后重试，并检查本机网络访问设置。";
                    break;
                case "timeout":
                    message = "启动工作区超时，已请求安全停止。请等待托盘图标消失后重试。";
                    break;
                case "exit":
                    message = "本机服务意外停止。请重新打开 MarketFlow，并在任务中心核对未完成的任务。";
                    break;
                default:
                    message = "无法启动本机工作区。请检查安装是否完整，必要时重新安装 MarketFlow。";
                    break;
            }
            MessageBox.Show(message, "MarketFlow", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }

    internal sealed class Backend : IDisposable
    {
        private readonly Process child = new Process();
        private readonly Stopwatch elapsed = new Stopwatch();
        private string answer;
        private bool started;
        private bool stopping;

        internal void Start()
        {
            string home = AppDomain.CurrentDomain.BaseDirectory;
            string runtime = Path.Combine(home, "runtime");
            string script = Path.Combine(home, "desktop.py");
            string python = Path.Combine(runtime, "python.exe");
            if (!File.Exists(python) || !File.Exists(script)) throw new FileNotFoundException();
            var start = new ProcessStartInfo
            {
                FileName = python,
                Arguments = "-I -B -u \"" + script + "\"",
                WorkingDirectory = home,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            // -I also disables user site-packages. Keep host Python installations
            // and their DLL search paths out of the embedded runtime.
            var environment = start.EnvironmentVariables;
            var names = new string[environment.Count];
            environment.Keys.CopyTo(names, 0);
            foreach (string key in names)
            {
                if (key.StartsWith("PYTHON", StringComparison.OrdinalIgnoreCase)
                    || key.Equals("__PYVENV_LAUNCHER__", StringComparison.OrdinalIgnoreCase)
                    || key.Equals("VIRTUAL_ENV", StringComparison.OrdinalIgnoreCase))
                    environment.Remove(key);
            }
            environment["PATH"] = String.Join(";", runtime, Environment.SystemDirectory,
                Environment.GetFolderPath(Environment.SpecialFolder.Windows));

            child.StartInfo = start;
            child.OutputDataReceived += Receive;
            started = child.Start();
            if (!started) throw new InvalidOperationException();
            elapsed.Start();
            child.BeginErrorReadLine(); // Drain without forwarding diagnostics.
            child.BeginOutputReadLine();
        }

        private void Receive(object sender, DataReceivedEventArgs args)
        {
            string line = args.Data;
            if (line == null) return;
            string result;
            if (line.StartsWith("READY ", StringComparison.Ordinal))
            {
                int port;
                if (!Int32.TryParse(line.Substring(6), NumberStyles.None, CultureInfo.InvariantCulture,
                    out port) || port < 1024 || port > 65535)
                    result = "startup";
                else
                    result = port.ToString(CultureInfo.InvariantCulture);
            }
            else if (line.StartsWith("ERROR ", StringComparison.Ordinal))
            {
                switch (line)
                {
                    case "ERROR data": result = "data"; break;
                    case "ERROR config": result = "config"; break;
                    case "ERROR port": result = "port"; break;
                    default: result = "startup"; break;
                }
            }
            else return;
            Interlocked.CompareExchange(ref answer, result, null);
        }

        internal bool Exited { get { return child.HasExited; } }
        internal int ExitCode { get { return child.ExitCode; } }

        // null while pending, a normalized port when ready, otherwise a safe error code.
        internal string StartupResult()
        {
            if (Exited)
            {
                child.WaitForExit(); // Finish reading a possible final ERROR line.
                string last = Volatile.Read(ref answer);
                return last != null && !Char.IsDigit(last[0]) ? last : "startup";
            }
            return Volatile.Read(ref answer) ?? (elapsed.Elapsed.TotalSeconds >= 90 ? "timeout" : null);
        }

        internal void Stop()
        {
            if (!started || stopping) return;
            stopping = true;
            try
            {
                // Write a literal ASCII line, independent of the parent console code page.
                using (var input = child.StandardInput.BaseStream)
                {
                    byte[] command = Encoding.ASCII.GetBytes("STOP\n");
                    input.Write(command, 0, command.Length);
                    input.Flush();
                }
            }
            catch (IOException) { } // The server may already have closed the pipe.
            catch (InvalidOperationException) { }
        }

        internal int SmokeTest()
        {
            string result;
            while ((result = StartupResult()) == null) Thread.Sleep(100);
            bool ready = Char.IsDigit(result[0]);
            if (ready) Console.WriteLine("READY " + result);
            Stop();
            child.WaitForExit();
            if (!ready) return Program.ReportFailure(true, result);
            return ExitCode == 0 ? 0 : Program.ReportFailure(true, "exit");
        }

        public void Dispose()
        {
            Stop();
            // Keep the single-instance mutex even if the tray closed unexpectedly.
            if (started && !Exited) child.WaitForExit();
            child.Dispose();
        }
    }

    internal sealed class Tray : ApplicationContext
    {
        private readonly Backend backend;
        private readonly EventWaitHandle show;
        private readonly NotifyIcon icon;
        private readonly Icon logo;
        private readonly ContextMenuStrip menu = new ContextMenuStrip();
        private readonly ToolStripItem open;
        private readonly ToolStripItem quit;
        private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        private readonly Stopwatch closing = new Stopwatch();
        private string address;
        private bool reminded;
        internal int ExitCode { get; private set; }

        internal Tray(Backend backend, EventWaitHandle show)
        {
            this.backend = backend;
            this.show = show;
            logo = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            open = menu.Items.Add("打开工作台", null, delegate { OpenWorkspace(); });
            open.Enabled = false;
            menu.Items.Add("打开数据文件夹", null, delegate { OpenData(); });
            menu.Items.Add(new ToolStripSeparator());
            quit = menu.Items.Add("安全退出", null, delegate { Stop(); });
            icon = new NotifyIcon
            {
                Icon = logo ?? SystemIcons.Application,
                ContextMenuStrip = menu,
                Text = "MarketFlow · 正在启动",
                Visible = true
            };
            icon.DoubleClick += delegate { OpenWorkspace(); };
            timer.Interval = 150;
            timer.Tick += Tick;
            timer.Start();
        }

        private void Notify(string message)
        {
            icon.ShowBalloonTip(6000, "MarketFlow", message, ToolTipIcon.Info);
        }

        private void OpenWorkspace()
        {
            if (closing.IsRunning) Notify("正在等待本机服务安全停止，请稍候。");
            else if (address == null) Notify("正在启动工作区，就绪后会自动打开。");
            else if (!Open(address)) Notify("无法打开默认浏览器。请在浏览器中访问 " + address);
        }

        private void OpenData()
        {
            string root = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string folder = Path.Combine(root, "MarketFlow", "UserData");
            if (String.IsNullOrEmpty(root) || !Directory.Exists(folder) || !Open(folder))
                Notify("无法打开数据文件夹，请确认工作区已就绪并检查访问权限。");
        }

        private static bool Open(string target)
        {
            try
            {
                using (Process.Start(new ProcessStartInfo(target) { UseShellExecute = true })) { }
                return true;
            }
            catch (Win32Exception) { return false; }
            catch (InvalidOperationException) { return false; }
        }

        private void Stop()
        {
            if (closing.IsRunning) return;
            closing.Start();
            open.Enabled = false;
            quit.Enabled = false;
            icon.Text = "MarketFlow · 正在安全退出";
            backend.Stop();
        }

        private void Tick(object sender, EventArgs args)
        {
            if (closing.IsRunning || address != null)
            {
                if (backend.Exited)
                {
                    timer.Stop();
                    if (ExitCode == 0 && (!closing.IsRunning || backend.ExitCode != 0))
                        ExitCode = Program.ReportFailure(false, "exit");
                    ExitThread();
                    return;
                }
                if (closing.IsRunning && !reminded && closing.Elapsed.TotalSeconds >= 8)
                {
                    reminded = true;
                    Notify("后台任务仍在收尾，完成后会自动退出。请勿强制结束进程。");
                }
                if (show.WaitOne(0)) OpenWorkspace();
                return;
            }
            show.WaitOne(0); // Repeated clicks during startup share the first browser launch.
            string result = backend.StartupResult();
            if (result == null) return;
            if (!Char.IsDigit(result[0]))
            {
                Stop();
                timer.Stop();
                ExitCode = Program.ReportFailure(false, result);
                timer.Start();
                return;
            }
            address = "http://127.0.0.1:" + result + "/?desktop=1";
            open.Enabled = true;
            icon.Text = "MarketFlow · 双击打开工作台";
            OpenWorkspace();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                timer.Dispose();
                icon.Visible = false;
                icon.Dispose();
                menu.Dispose();
                if (logo != null) logo.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
