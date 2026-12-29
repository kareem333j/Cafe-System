using System;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Station : Form
{
    private static readonly string Home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "CafeSys", "Station");
    private static readonly string Profile = Path.Combine(Home, "station.dat");
    private static readonly string[] Texts = LoadStrings();
    private readonly WebView2 view = new WebView2();
    private readonly Label notice = new Label();
    private readonly Button retry = new Button();
    private readonly Button pair = new Button();
    private readonly TableLayoutPanel card = new TableLayoutPanel();
    private Uri origin;
    private string token;
    private bool initialized;

    private static string[] LoadStrings()
    {
        using (var reader = new StreamReader(typeof(Station).Assembly.GetManifestResourceStream("ar.txt")))
            return reader.ReadToEnd().Replace("\r","").Split('\n');
    }

    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Station());
    }

    private Station()
    {
        Text = Texts[0];
        WindowState = FormWindowState.Maximized;
        MinimumSize = new Size(720, 540);
        BackColor = Color.FromArgb(252, 248, 239);
        Font = new Font("Segoe UI", 12);
        var panel = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 1 };
        card.AutoSize = true;
        card.Anchor = AnchorStyles.None;
        card.ColumnCount = 1;
        card.Padding = new Padding(28);
        card.BackColor = Color.White;
        card.RightToLeft = RightToLeft.Yes;
        card.Controls.Add(new Label { Text = Texts[0], Font = new Font(Font.FontFamily, 19, FontStyle.Bold), AutoSize = true, Padding = new Padding(0,0,0,18) });
        notice.MaximumSize = new Size(440,0);
        notice.AutoSize = true;
        notice.Padding = new Padding(0,0,0,18);
        card.Controls.Add(notice);
        foreach (var button in new [] { retry, pair }) {
            button.Width = 420;
            button.Height = 46;
            button.FlatStyle = FlatStyle.Flat;
            button.FlatAppearance.BorderSize = 0;
            button.BackColor = Color.FromArgb(57,30,22);
            button.ForeColor = Color.White;
            card.Controls.Add(button);
        }
        retry.Text = Texts[6];
        retry.Click += delegate { if (initialized) Navigate(); else Application.Restart(); };
        pair.Text = Texts[3];
        pair.Click += delegate { Pair(); };
        panel.Controls.Add(card);
        Controls.Add(panel);
        view.Dock = DockStyle.Fill;
        view.Visible = false;
        view.CreationProperties = new CoreWebView2CreationProperties {
            UserDataFolder = Path.Combine(Home,"Runtime"),
            IsInPrivateModeEnabled = true
        };
        Controls.Add(view);
        view.BringToFront();
        Shown += delegate {
            try {
                if (!File.Exists(Profile)) { Status(2,false); return; }
                byte[] plain = ProtectedData.Unprotect(File.ReadAllBytes(Profile),null,DataProtectionScope.CurrentUser);
                Connect(Encoding.UTF8.GetString(plain),false);
            } catch (Exception) { Status(4,false); }
        };
    }

    private void Status(int index, bool allowRetry)
    {
        view.Visible = false;
        notice.Text = Texts[index];
        retry.Visible = allowRetry;
        pair.Visible = index != 10;
    }

    private void Pair()
    {
        using (var dialog = new OpenFileDialog { Title = Texts[1], Filter = "Cafe Station (*.cafedesk)|*.cafedesk" }) {
            if (dialog.ShowDialog(this) != DialogResult.OK) return;
            try {
                if (new FileInfo(dialog.FileName).Length > 1024) throw new InvalidDataException();
                Connect(File.ReadAllText(dialog.FileName),true);
            } catch (Exception) { Status(4,false); }
        }
    }

    private void Connect(string config, bool save)
    {
        string[] parts = config.Trim().Split('\n');
        Uri uri;
        if (parts.Length != 2 || !Uri.TryCreate(parts[0].Trim(), UriKind.Absolute, out uri)
            || (uri.Scheme != "https" && uri.AbsoluteUri != "http://localhost:8000/")
            || uri.PathAndQuery != "/" || uri.Fragment != "" || uri.UserInfo != ""
            || !Regex.IsMatch(parts[1], "^[0-9a-f]{64}$")) throw new InvalidDataException();
        if (save) {
            if (MessageBox.Show(this, Texts[8] + Environment.NewLine + uri.AbsoluteUri, Texts[1],
                MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            Directory.CreateDirectory(Home);
            File.WriteAllBytes(Profile, ProtectedData.Protect(Encoding.UTF8.GetBytes(config),null,DataProtectionScope.CurrentUser));
            if (initialized) { Application.Restart(); return; }
        }
        origin = uri;
        token = parts[1];
        InitializeBrowser();
    }

    private bool Trusted(string url)
    {
        Uri target;
        return Uri.TryCreate(url,UriKind.Absolute,out target) && target.Scheme == origin.Scheme
            && target.IdnHost == origin.IdnHost && target.Port == origin.Port && target.UserInfo == "";
    }

    private void Navigate()
    {
        Status(10,false);
        view.CoreWebView2.Navigate(new Uri(origin,"manage/").AbsoluteUri);
    }

    private async void InitializeBrowser()
    {
        Status(10,false);
        try {
            await view.EnsureCoreWebView2Async(null);
            var core = view.CoreWebView2;
            var settings = core.Settings;
            settings.AreDevToolsEnabled = false;
            settings.AreDefaultContextMenusEnabled = false;
            settings.AreHostObjectsAllowed = false;
            settings.IsWebMessageEnabled = false;
            settings.IsStatusBarEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            settings.AreBrowserAcceleratorKeysEnabled = false;
            view.AllowExternalDrop = false;
            core.NewWindowRequested += (s,e) => e.Handled = true;
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            core.NavigationStarting += (s,e) => {
                if (!Trusted(e.Uri)) { e.Cancel = true; return; }
                string path = new Uri(e.Uri).AbsolutePath;
                if (path != "/manage/" && path != "/pos/") e.Cancel = true;
            };
            core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (s,e) => {
                if (Trusted(e.Request.Uri)) e.Request.Headers.SetHeader("X-Cafe-Device",token);
            };
            core.NavigationCompleted += (s,e) => {
                if (e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled) return;
                if (!e.IsSuccess || e.HttpStatusCode >= 400) {
                    Status(e.HttpStatusCode == 404 ? 9 : 5,true);
                    return;
                }
                view.Visible = true;
                view.Focus();
            };
            core.ProcessFailed += (s,e) => { initialized = false; Status(7,true); };
            initialized = true;
            Navigate();
        } catch (Exception) { Status(7,true); }
    }
}
