using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class Setup : Form
{
    readonly string[] words;
    readonly Color ink = Color.FromArgb(53,29,25);
    readonly Color gold = Color.FromArgb(255,218,82);
    readonly TextBox name = new TextBox { MaxLength=40, BorderStyle=BorderStyle.FixedSingle };
    readonly PictureBox logo = new PictureBox { SizeMode=PictureBoxSizeMode.Zoom, BackColor=Color.White };
    readonly Button submit, choose, reset;
    readonly Label preview, status;
    bool busy, installed;

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        using (var form = new Setup()) Application.Run(form);
    }

    Label Caption(string text,int y,int height,int size,bool bold)
    {
        var label = new Label { Text=text, Font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular),
            AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,UseMnemonic=false };
        label.SetBounds(32,y,424,height);
        Controls.Add(label);
        return label;
    }

    Button ActionButton(int label,int x,int y,int width)
    {
        var button = new Button { Text=words[label],BackColor=Color.White,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand };
        button.FlatAppearance.BorderColor=Color.FromArgb(218,202,186);
        button.SetBounds(x,y,width,44);
        Controls.Add(button);
        return button;
    }

    internal Setup()
    {
        using (var reader = new StreamReader(typeof(Setup).Assembly.GetManifestResourceStream("setup.txt")))
            words = reader.ReadToEnd().Replace("\r","").Split('\n');
        Text=words[0];
        Font=new Font("Segoe UI",11);
        StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;
        ClientSize=new Size(488,550);
        AutoScroll=true;
        MaximumSize=Screen.PrimaryScreen.WorkingArea.Size;
        RightToLeft=RightToLeft.Yes;
        ForeColor=ink;
        BackColor=Color.FromArgb(249,246,241);
        var title=Caption(words[1],0,78,20,true);
        title.SetBounds(0,0,488,78);
        title.Padding=new Padding(0,0,32,0);
        title.ForeColor=gold;
        title.BackColor=ink;
        Caption(words[2],88,32,11,false);
        Caption(words[3],128,28,11,true);
        name.SetBounds(32,162,424,36);
        name.Font=new Font("Segoe UI",14);
        Controls.Add(name);
        logo.SetBounds(348,216,108,108);
        Controls.Add(logo);
        choose=ActionButton(4,181,216,146);
        reset=ActionButton(5,32,216,140);
        var hint=Caption(words[8],266,54,10,false);
        hint.Width=295;
        Caption(words[7],337,26,10,false);
        preview=Caption(words[3],365,40,14,true);
        preview.BackColor=Color.White;
        preview.Padding=new Padding(8,0,8,0);
        status=Caption("",409,48,10,false);
        status.ForeColor=Color.FromArgb(153,51,29);
        submit=ActionButton(6,152,462,304);
        submit.Font=new Font(Font,FontStyle.Bold);
        submit.BackColor=gold;
        var cancel=ActionButton(17,32,462,110);
        var credit=Caption("Developed by Custom Cafe",510,32,9,false);
        credit.TextAlign=ContentAlignment.MiddleCenter;
        credit.ForeColor=Color.FromArgb(120,104,96);
        name.TextChanged+=delegate { preview.Text=String.IsNullOrWhiteSpace(name.Text)?words[3]:name.Text.Trim(); status.Text=""; };
        var saved = Brand.Read("DisplayName");
        if (Brand.Valid(saved)) { name.Text=saved; submit.Text=words[19]; }
        SetLogo(Brand.SavedLogo() ?? DefaultLogo());
        choose.Click+=delegate { Choose(); };
        reset.Click+=delegate { SetLogo(DefaultLogo()); };
        cancel.Click+=delegate { Close(); };
        submit.Click+=delegate { Install(); };
        FormClosing+=delegate(object sender,FormClosingEventArgs e) { e.Cancel=busy; };
        FormClosed+=delegate { logo.Image.Dispose(); };
        CancelButton=cancel;
    }

    static Bitmap DefaultLogo()
    {
        using (var stream=typeof(Setup).Assembly.GetManifestResourceStream("cup.png"))
        using (var image=Image.FromStream(stream)) return new Bitmap(image);
    }

    void SetLogo(Bitmap bitmap)
    {
        var prior=logo.Image;
        logo.Image=bitmap;
        if (prior!=null) prior.Dispose();
        status.Text="";
    }

    internal static Bitmap LoadLogo(string path)
    {
        using (var file=File.OpenRead(path)) {
            if (file.Length>5*1024*1024) throw new InvalidDataException();
            using (var image=Image.FromStream(file,false,false)) {
                if (image.Width>4096 || image.Height>4096 ||
                    (image.RawFormat.Guid!=ImageFormat.Png.Guid && image.RawFormat.Guid!=ImageFormat.Jpeg.Guid))
                    throw new InvalidDataException();
                if (Array.IndexOf(image.PropertyIdList,274)>=0) {
                    int orientation=image.GetPropertyItem(274).Value[0];
                    int[] transform={0,0,4,2,6,5,1,7,3};
                    if(orientation<transform.Length) image.RotateFlip((RotateFlipType)transform[orientation]);
                }
                using(var png=new MemoryStream(Brand.Png(image,256)))
                using(var decoded=Image.FromStream(png)) return new Bitmap(decoded);
            }
        }
    }

    void Choose()
    {
        using(var dialog=new OpenFileDialog {Filter=words[18]+"|*.png;*.jpg;*.jpeg"}) {
            if(dialog.ShowDialog(this)!=DialogResult.OK) return;
            try { SetLogo(LoadLogo(dialog.FileName)); }
            catch(Exception) { status.Text=words[10]; }
        }
    }

    internal static bool Conflict(string label)
    {
        foreach (var dir in new[]{Environment.SpecialFolder.DesktopDirectory,Environment.SpecialFolder.Programs}) {
            string path=Path.Combine(Environment.GetFolderPath(dir),label+".lnk");
            if(!File.Exists(path)) continue;
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut=shell.CreateShortcut(path);
            if (!String.Equals((string)shortcut.TargetPath,Target,StringComparison.OrdinalIgnoreCase)
                || !String.IsNullOrEmpty((string)shortcut.Arguments)) return true;
        }
        return false;
    }

    static readonly string Target=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"CafeSys","App","CafeStation.exe");

    async void Install()
    {
        if(busy) return;
        if(installed) { Process.Start(Target); Close(); return; }
        string label=name.Text.Trim();
        if(!Brand.Valid(label)) {status.Text=words[9]; return;}
        if(Process.GetProcessesByName("CafeStation").Length!=0) {status.Text=words[12];return;}
        try {
            if(Conflict(label)) {status.Text=words[11];return;}
            busy=true;
            submit.Enabled=name.Enabled=choose.Enabled=reset.Enabled=false;
            status.Text=words[13];
            using(var image=new Bitmap(logo.Image)) {
                int result=await Task.Run(()=>Package.Install(label,image));
                if (result!=0 && result!=3010) {status.Text=words[14]+" ("+result+")";return;}
            }
            installed=true;
            status.ForeColor=Color.FromArgb(18,96,77);
            status.Text=words[15];
            submit.Text=words[16];
        } catch(Exception) { status.Text=words[14]; }
        finally {busy=false;submit.Enabled=true;name.Enabled=choose.Enabled=reset.Enabled=!installed;}
    }
}
