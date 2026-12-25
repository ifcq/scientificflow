using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// The virtual host maps to the compiled UI directory only. It has no listener.
sealed class ScientificFlow : Form
{
#if ACCEPTANCE
    const string Module = "tests.session09_desktop";
    const string AppName = "ScientificFlow Acceptance";
#else
    const string Module = "scientificflow.desktop";
    const string AppName = "ScientificFlow";
#endif
    const string Host = "app.scientificflow.invalid";
    const string Page = "https://" + Host + "/index.html";
    readonly string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"..\.."));
    readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill, AllowExternalDrop = false };
    readonly SemaphoreSlim serial = new SemaphoreSlim(1);
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 4194304, RecursionLimit = 32 };
    Process engine;
    StreamWriter input;
    bool closing, finished, changed;
    int draftCount;
    string lastError = "";
    string projectPath;

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new ScientificFlow());
    }

    ScientificFlow()
    {
        Text = AppName;
        MinimumSize = new Size(920, 600);
        StartPosition = FormStartPosition.CenterScreen;
        WindowState = FormWindowState.Maximized;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Controls.Add(web);
        Shown += Initialize;
        FormClosing += CloseSafely;
    }

    async void Initialize(object sender, EventArgs args)
    {
        try
        {
            string assets = Path.Combine(root, @"scientificflow\web_dist");
            string python = Path.Combine(root, @".venv\Scripts\python.exe");
            if (!File.Exists(python) || !File.Exists(Path.Combine(assets, "index.html")))
                throw new FileNotFoundException("Missing .venv or UI files. Run desktop/Build.ps1 from ScientificFlow.");
            var start = new ProcessStartInfo(python, "-E -s -B -u -m " + Module) {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            engine = Process.Start(start);
            engine.ErrorDataReceived += (s, e) => { if (e.Data != null) lastError = e.Data; };
            engine.BeginErrorReadLine();
            input = new StreamWriter(engine.StandardInput.BaseStream, new UTF8Encoding(false)) { AutoFlush = true };
            var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                      AppName, "WebView2");
            var environment = await CoreWebView2Environment.CreateAsync(null, folder);
            if (closing) return;
            await web.EnsureCoreWebView2Async(environment);
            if (closing) return;
            var core = web.CoreWebView2;
            core.SetVirtualHostNameToFolderMapping(Host, assets, CoreWebView2HostResourceAccessKind.Deny);
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = true;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.NavigationStarting += (s,e) => { if (e.Uri != Page) e.Cancel = true; };
            core.NewWindowRequested += (s,e) => e.Handled = true;
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += (s,e) => e.Cancel = true;
            core.WebMessageReceived += (s,e) => {
                if (closing || e.Source != Page || core.Source != Page) return;
                string message = e.WebMessageAsJson;
                // Never show modal file dialogs inside a WebView2 callback.
                BeginInvoke(new Action(() => HandleMessage(message)));
            };
            core.Navigate(Page);
        }
        catch (Exception e)
        {
            if (!closing) {
                MessageBox.Show(this, e.Message, "ScientificFlow startup", MessageBoxButtons.OK, MessageBoxIcon.Error);
                Close();
            }
        }
    }

    string ChooseFile(string op)
    {
        bool project = op == "open" || op == "save";
        bool snapshot = op == "save_snapshot";
        bool template = op == "save_template";
        bool flow = op == "import_flow";
        bool save = op == "link_load" || op == "save" || op == "export" || snapshot || template;
        bool script = op == "load_python" || op == "link_load";
        string ext = snapshot ? "sfsnapshot" : template || flow ? "sftemplate" : script ? "py" : project ? "sfproject" : "sfobj";
        using (FileDialog dialog = save
            ? (FileDialog)new SaveFileDialog { OverwritePrompt = true }
            : new OpenFileDialog { CheckFileExists = true, Multiselect = false })
        {
            dialog.RestoreDirectory = true;
            dialog.AddExtension = true;
            dialog.DefaultExt = ext;
            dialog.Filter = flow ? "Flow files (*.sftemplate, *.sfsnapshot)|*.sftemplate;*.sfsnapshot" :
                (snapshot ? "Flow snapshot" : template ? "Flow template" : script ? "Python node script" : project ? "ScientificFlow project" : "ScientificFlow object") + " (*." + ext + ")|*." + ext;
            if (save) dialog.FileName = script ? "custom_nodes.py" : project ? (projectPath ?? "ScientificFlow.sfproject") :
                snapshot || template ? "Selection." + ext : "Result.sfobj";
            if (dialog.ShowDialog(this) != DialogResult.OK) return null;
            if (!String.Equals(Path.GetExtension(dialog.FileName), "." + ext, StringComparison.OrdinalIgnoreCase)
                    && !(flow && dialog.FileName.EndsWith(".sfsnapshot", StringComparison.OrdinalIgnoreCase)))
                throw new InvalidDataException("Please choose a ." + ext + " file.");
            if (op == "link_load" && File.Exists(dialog.FileName))
                throw new InvalidDataException("Choose a new file. Generated scripts cannot overwrite an existing file.");
            return dialog.FileName;
        }
    }

    void Reply(string result)
    {
        if (!closing && web.CoreWebView2.Source == Page)
            web.CoreWebView2.PostWebMessageAsJson(result);
    }

    void UpdateTitle()
    {
        Text = (changed || draftCount > 0 ? "* " : "") +
            (projectPath == null ? "" : Path.GetFileName(projectPath) + " — ") + AppName;
    }

    async void HandleMessage(string raw)
    {
        await serial.WaitAsync();
        int id = 0;
        try
        {
            if (closing || web.CoreWebView2.Source != Page) return;
            var request = json.Deserialize<Dictionary<string,object>>(raw);
            string op = (string)request["op"];
            if (op == "draft_count") {
                draftCount = Math.Max(0, (int)request["count"]);
                UpdateTitle();
                return;
            }
            id = (int)request["id"];
            if ((op == "save" || op == "save_snapshot" || op == "save_template") && draftCount > 0 &&
                MessageBox.Show(this, draftCount + " unapplied parameter(s) across this project will not be saved. " +
                    "Cancel to review and apply them, or continue with only the applied values.",
                    "Save applied values only?", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) != DialogResult.OK) {
                Reply(json.Serialize(new { id, value = (object)null }));
                return;
            }
            if (op == "library_folder") {
                var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                       "ScientificFlow", "Nodes");
                Process.Start(new ProcessStartInfo(dir) { UseShellExecute = true });
                Reply(json.Serialize(new { id, value = true }));
                return;
            }
            bool trust = op == "library_trust" || op == "link_install";
            if (trust && MessageBox.Show(this,
                    "Register the reviewed Python file and remember these exact contents for this Python environment?\n\n" +
                    "Module code runs now and again on each node call with your Windows permissions. " +
                    "Only approve trusted scripts. New or changed code requires another review.",
                    "Trust library script?", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) != DialogResult.OK) {
                Reply(json.Serialize(new { id, value = (object)null }));
                return;
            }
            string file = null;
            if (op == "library_import" || op == "link_load" || op == "open" || op == "save" || op == "import" || op == "export" || op == "load_python"
                    || op == "import_flow" || op == "save_snapshot" || op == "save_template") {
                file = ChooseFile(op == "library_import" ? "load_python" : op);
                if (file != null && (op == "load_python" || op == "link_load") &&
                    MessageBox.Show(this, file + "\n\nOnly load trusted scripts. Module-level code runs now " +
                        "and again in a fresh process on each node call. It can access files and the network " +
                        "with your permissions. This is not a sandbox.\n\nLoad for this session?",
                        "Trust Python script?", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                        MessageBoxDefaultButton.Button2) != DialogResult.OK) file = null;
                if (file != null && op == "open" &&
                    MessageBox.Show(this, "Open " + Path.GetFileName(file) +
                        " and replace all current boards? Unsaved changes will be lost.",
                        "Open project", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                        MessageBoxDefaultButton.Button2) != DialogResult.OK) file = null;
                if (file == null) { Reply(json.Serialize(new { id, value = (object)null })); return; }
            }
            // File grants never come from JavaScript. SaveFileDialog asks before replacing an existing file.
            string grant = trust ? json.Serialize(new { trusted = true }) : file == null ? "null" : json.Serialize(new { path = file, overwrite = File.Exists(file) });
            string envelope = "{\"request\":" + raw + ",\"grant\":" + grant + "}";
            if (engine.HasExited) throw new IOException("Python stopped. " + lastError);
            await input.WriteLineAsync(envelope);
            string line = await engine.StandardOutput.ReadLineAsync();
            if (line == null) throw new IOException("Python stopped. " + lastError);
            // Replies contain either value or error immediately after the numeric id.
            if (line.StartsWith("{\"id\":" + id + ",\"value\":", StringComparison.Ordinal)) {
                if (op == "save" || op == "open") {
                    projectPath = file;
                    changed = false;
                } else if ((op == "library" && ((Dictionary<string,object>)request["args"])["action"] as string == "place") ||
                           op == "link_undo" || op == "link_load" ||
                           (op == "link_poll" && line.StartsWith("{\"id\":" + id + ",\"value\":{\"changed\":true,", StringComparison.Ordinal)) ||
                           op == "command" || op == "import" || op == "import_flow" ||
                           (op == "project" && !IsCopy(request))) changed = true;
                if ((op != "link_poll" && op != "library") || changed) UpdateTitle();
            }
            Reply(line);
        }
        catch (Exception e)
        {
            if (!closing) Reply(json.Serialize(new { id, error = e.Message }));
        }
        finally { serial.Release(); }
    }

    static bool IsCopy(Dictionary<string, object> request)
    {
        var args = request["args"] as Dictionary<string, object>;
        if (args == null || !args.ContainsKey("action")) return false;
        string action = args["action"] as string;
        return action == "copy_nodes" || action == "copy_snapshot";
    }

    async void CloseSafely(object sender, FormClosingEventArgs args)
    {
        if (finished) return;
        args.Cancel = true;
        if (closing) return;
        if ((changed || draftCount > 0 || serial.CurrentCount == 0) &&
            MessageBox.Show(this, (draftCount > 0 ? draftCount + " unapplied parameter(s) will be lost.\n" : "") +
                "Close ScientificFlow and stop any active run? Unsaved changes will be lost.",
                "ScientificFlow", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning,
                MessageBoxDefaultButton.Button2) != DialogResult.OK) return;
        closing = true;
        Text = "ScientificFlow — Waiting for Python to finish";
        web.Enabled = false;
        await serial.WaitAsync();
        try {
            if (engine != null) {
                if (input != null) input.Close();
                await Task.Run(() => engine.WaitForExit());
                engine.Dispose();
            }
        }
        finally {
            finished = true;
            BeginInvoke(new Action(Close));
        }
    }
}
