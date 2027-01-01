using System;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Station : ApplicationContext
{
    private static readonly string Home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "CafeSys", "Station");
    private static readonly string Profile = Path.Combine(Home, "station.dat");
    private static readonly string[] Texts = LoadStrings();
    private static readonly string DisplayName = Brand.Read("DisplayName");
    private static readonly Bitmap Logo = Brand.SavedLogo();
    private static readonly bool Branded = Brand.Valid(DisplayName) && Logo != null;
    private readonly Panel surface = new Panel { Dock = DockStyle.Fill };
    private bool workspace;
    private readonly WebView2 view = new WebView2();
    private readonly Label notice = new Label();
    private readonly Button retry = new Button();
    private readonly Button pair = new Button();
    private readonly TableLayoutPanel card = new TableLayoutPanel();
    private Uri origin;
    private string token;
    private bool initialized;
    private string draftScope;

    private static string[] LoadStrings()
    {
        using (var reader = new StreamReader(typeof(Station).Assembly.GetManifestResourceStream("ar.txt")))
            return reader.ReadToEnd().Replace("\r","").Split('\n');
    }

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 1 && args[0] == "--activation") {
            using (var trial = new TrialDialog(Home, Texts)) Application.Run(trial);
            return;
        }
        Application.Run(new Station());
    }

    private Station()
    {
        MainForm = CreateWindow(false, Screen.PrimaryScreen.WorkingArea);
        surface.BackColor = Color.FromArgb(246,243,238);
        view.DefaultBackgroundColor = surface.BackColor;
        surface.Font = new Font("Segoe UI", 12);
        ((CafeWindow)MainForm).SetBody(surface);
        var panel = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 1 };
        card.AutoSize = true;
        card.Anchor = AnchorStyles.None;
        card.ColumnCount = 1;
        card.Padding = new Padding(28);
        card.BackColor = Color.White;
        card.RightToLeft = RightToLeft.Yes;
        card.Controls.Add(new Label { Text = Texts[1], UseMnemonic = false, Font = new Font(surface.Font.FontFamily, 19, FontStyle.Bold), AutoSize = true, Padding = new Padding(0,0,0,18) });
        notice.MaximumSize = new Size(440,0);
        notice.AutoSize = true;
        notice.Padding = new Padding(0,0,0,18);
        card.Controls.Add(notice);
        var trial = new Button { Text = Texts[12] };
        trial.Click += delegate {
            using (var dialog = new TrialDialog(Home, Texts)) dialog.ShowDialog(MainForm);
        };
        foreach (var button in new [] { retry, pair, trial }) {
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
        surface.Controls.Add(panel);
        view.Dock = DockStyle.Fill;
        view.Visible = false;
        view.CreationProperties = new CoreWebView2CreationProperties {
            UserDataFolder = Path.Combine(Home,"Runtime"),
            IsInPrivateModeEnabled = true
        };
        surface.Controls.Add(view);
        view.BringToFront();
        surface.Controls.Add(new Label {
            Text = "Developed by Custom Cafe", Dock = DockStyle.Bottom, Height = 21,
            Font = new Font("Segoe UI", 9), TextAlign = ContentAlignment.MiddleCenter,
            ForeColor = Color.FromArgb(112,92,83), BackColor = Color.FromArgb(246,243,238)
        });
        MainForm.Shown += delegate {
            try {
                if (!File.Exists(Profile)) { Status(2,false); return; }
                byte[] plain = ProtectedData.Unprotect(File.ReadAllBytes(Profile),null,DataProtectionScope.CurrentUser);
                Connect(Encoding.UTF8.GetString(plain),false);
            } catch (Exception) { Status(4,false); }
        };
    }

    private void ConfigureBar(WindowBar bar,bool signedIn)
    {
        bar.Identity(Branded?DisplayName:null,Logo,WindowBar.Words[signedIn?29:28]);
        if(Branded) bar.SaveBrand=delegate { IdentityCopy.Save(MainForm,DisplayName,Logo); };
        if(!signedIn) return;
        bar.Back=delegate { Command("go(-1)"); };
        bar.Forward=delegate { Command("go(1)"); };
        bar.RefreshPage=delegate {
            if(initialized && Confirm(20)) view.Reload();
        };
        bar.OpenBackup=delegate { if(bar.CanExport) Command("openBackup()"); };
        bar.Export=delegate {
            if(bar.CanExport && Confirm(38)) {
                var json=new System.Web.Script.Serialization.JavaScriptSerializer();
                Command("backup("+json.Serialize(WindowBar.Words[32])+")");
            }
        };
        bar.Zoom=delegate(int delta) {
            if(!initialized || !workspace) return;
            bar.Percent=delta==0 ? 100 : Math.Max(80,Math.Min(160,bar.Percent+10*delta));
            view.ZoomFactor=bar.Percent/100.0;
        };
    }

    private bool Confirm(int index)
    {
        return MessageBox.Show(MainForm,WindowBar.Words[index],MainForm.Text,MessageBoxButtons.YesNo,
            MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
    }

    private async void Command(string action)
    {
        if(!initialized || !workspace || !view.Visible || !Trusted(view.CoreWebView2.Source)) return;
        try {
            await view.CoreWebView2.ExecuteScriptAsync("void window.cafeNavigation?."+action);
        } catch(InvalidOperationException) {
            if(MainForm!=null && !MainForm.IsDisposed) Status(7,true);
        }
    }

    private void UpdateBar()
    {
        if(!initialized || !workspace || MainForm==null || MainForm.IsDisposed) return;
        var bar=((CafeWindow)MainForm).Bar;
        var core=view.CoreWebView2;
        string value=core.DocumentTitle ?? "";
        bool valid=Trusted(core.Source) && Regex.IsMatch(value,@"^C[CJ]/[01]{3}/");
        bool management=new Uri(core.Source).AbsolutePath=="/manage/";
        ((CafeWindow)MainForm).JoinToolbar(valid && value.StartsWith("CJ/",StringComparison.Ordinal));
        bar.CanExport=valid && management && value[5]=='1';
        bar.Navigation(valid && value[3]=='1',valid && value[4]=='1',true);
        string section=WindowBar.Words[management?29:30];
        if(valid && value.Length>7) section+="   /   "+value.Substring(7);
        bar.Identity(Branded?DisplayName:null,Logo,section);
    }

    private CafeWindow CreateWindow(bool signedIn, Rectangle area)
    {
        var window = new CafeWindow(signedIn) {
            Text = Branded ? DisplayName + "  |  " + Texts[signedIn ? 26 : 27] : (signedIn ? Texts[0] : Texts[11]),
            StartPosition = FormStartPosition.Manual,
            WorkArea = area
        };
        ConfigureBar(window.Bar,signedIn);
        if (Branded) {
            using (var stream = new MemoryStream(Brand.IconBytes(Logo)))
            using (var icon = new Icon(stream,32,32))
                window.Icon = (Icon)icon.Clone();
        }
        if (signedIn) {
            window.MinimumSize = new Size(720,540);
            window.Size = new Size(Math.Min(1280,area.Width), Math.Min(850,area.Height));
            window.WindowState = FormWindowState.Maximized;
        } else {
            int side = Math.Min(540, Math.Min(area.Width,area.Height));
            window.Size = new Size(side,side);
        }
        window.Location = new Point(area.Left + (area.Width-window.Width)/2,
                                    area.Top + (area.Height-window.Height)/2);
        return window;
    }

    // Transfer the existing WebView and its private session before closing the old form.
    private void SwitchWindow(bool signedIn)
    {
        if (workspace == signedIn || MainForm == null || MainForm.IsDisposed) return;
        var previous = MainForm;
        var next = CreateWindow(signedIn, Screen.FromControl(previous).WorkingArea);
        workspace = signedIn;
        MainForm = next;
        next.SetBody(surface);
        next.Show();
        previous.Close();
        if(initialized) {view.ZoomFactor=1.0;UpdateBar();}
        view.Focus();
    }

    private void OnResponse(object sender, CoreWebView2WebResourceResponseReceivedEventArgs e)
    {
        if (!Trusted(e.Request.Uri)) return;
        string path = new Uri(e.Request.Uri).AbsolutePath;
        const string prefix = "/api/v1/management/";
        if (e.Request.Method == "GET" && path.StartsWith(prefix, StringComparison.Ordinal)) {
            string candidate = path.Substring(prefix.Length).TrimEnd('/');
            if (MenuDraft.Valid(candidate)) draftScope = e.Response.StatusCode == 200 ? candidate : null;
        }
        if (e.Request.Method != "POST") return;
        if (path.EndsWith("/logout/") || path.EndsWith("/login/")) draftScope = null;
        if (path == "/api/v1/management/login/" && e.Response.StatusCode == 200)
            surface.BeginInvoke(new Action(() => SwitchWindow(true)));
        else if ((path == "/api/v1/staff/logout/" || path == "/api/v1/management/logout/")
                 && e.Response.StatusCode == 204)
            surface.BeginInvoke(new Action(() => SwitchWindow(false)));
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
            if (dialog.ShowDialog(MainForm) != DialogResult.OK) return;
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
            if (MessageBox.Show(MainForm, Texts[8] + Environment.NewLine + uri.AbsoluteUri, Texts[1],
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
            core.WebResourceResponseReceived += OnResponse;
            core.DocumentTitleChanged += delegate { UpdateBar(); };
            using(var script=new StreamReader(typeof(Station).Assembly.GetManifestResourceStream("navigation.js")))
                await core.AddScriptToExecuteOnDocumentCreatedAsync(script.ReadToEnd());
            settings.IsZoomControlEnabled = false;
            settings.AreDevToolsEnabled = false;
            settings.AreDefaultContextMenusEnabled = false;
            settings.AreHostObjectsAllowed = false;
            settings.IsWebMessageEnabled = true;
            core.WebMessageReceived += (sender, args) => {
                if (!workspace || draftScope == null || !Trusted(args.Source) ||
                    !Trusted(core.Source) || new Uri(args.Source).AbsolutePath != "/manage/" ||
                    new Uri(core.Source).AbsolutePath != "/manage/") return;
                try {
                    string reply = MenuDraft.Handle(Path.Combine(Home, "MenuDrafts"),
                        origin.GetLeftPart(UriPartial.Authority), draftScope, args.WebMessageAsJson);
                    if (reply != null) core.PostWebMessageAsJson(reply);
                } catch (ArgumentException) { return; }
                  catch (InvalidOperationException) { return; }
            };
            await core.AddScriptToExecuteOnDocumentCreatedAsync(
                "if(self===top && location.pathname==='/manage/') Object.defineProperty(window,'cafeMenuDrafts',{value:true});");
            settings.IsStatusBarEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            settings.AreBrowserAcceleratorKeysEnabled = false;
            view.AllowExternalDrop = false;
            core.DownloadStarting += (sender,args) => {
                if(!args.ResultFilePath.EndsWith(".cafebackup",StringComparison.OrdinalIgnoreCase)) return;
                if(!workspace || !Trusted(core.Source) || !((CafeWindow)MainForm).Bar.CanExport) {
                    args.Cancel=true;
                    return;
                }
                var deferral=args.GetDeferral();
                surface.BeginInvoke(new Action(delegate {
                    try {
                        using(var save=new SaveFileDialog {
                            Title=WindowBar.Words[41],Filter="Custom Cafe (*.cafebackup)|*.cafebackup",
                            DefaultExt="cafebackup",OverwritePrompt=true,RestoreDirectory=true,
                            FileName="CustomCafe-"+DateTime.Now.ToString("yyyy-MM-dd-HHmmss")+".cafebackup"
                        }) {
                            if(save.ShowDialog(MainForm)==DialogResult.OK &&
                                save.FileName.EndsWith(".cafebackup",StringComparison.OrdinalIgnoreCase))
                                args.ResultFilePath=save.FileName;
                            else args.Cancel=true;
                        }
                    } finally {deferral.Complete();}
                }));
            };
            core.NewWindowRequested += (s,e) => e.Handled = true;
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            core.NavigationStarting += (s,e) => {
                if (!Trusted(e.Uri)) { e.Cancel = true; return; }
                string path = new Uri(e.Uri).AbsolutePath;
                if (path != "/manage/" && path != "/pos/") e.Cancel = true;
            };
            if (Branded) {
                var json = new System.Web.Script.Serialization.JavaScriptSerializer();
                await core.AddScriptToExecuteOnDocumentCreatedAsync(
                    "if(self===top && location.origin===" + json.Serialize(origin.GetLeftPart(UriPartial.Authority)) +
                    ") Object.defineProperty(window,'cafeStationName',{value:" + json.Serialize(DisplayName) + "});");
            }
            core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (s,e) => {
                if (!Trusted(e.Request.Uri)) return;
                if (Branded && new Uri(e.Request.Uri).AbsolutePath == "/station-logo.png") {
                    e.Response = core.Environment.CreateWebResourceResponse(
                        new MemoryStream(Brand.Png(Logo,72)),200,"OK","Content-Type: image/png\r\nCache-Control: no-store");
                    return;
                }
                e.Request.Headers.SetHeader("X-Cafe-Device",token);
            };
            core.NavigationCompleted += (s,e) => {
                if (e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled) return;
                if (!e.IsSuccess || e.HttpStatusCode >= 400) {
                    Status(e.HttpStatusCode == 404 ? 9 : 5,true);
                    return;
                }
                view.Visible = true;
                UpdateBar();
                view.Focus();
            };
            core.ProcessFailed += (s,e) => { initialized = false; Status(7,true); };
            initialized = true;
            Navigate();
        } catch (Exception) { Status(7,true); }
    }
}
