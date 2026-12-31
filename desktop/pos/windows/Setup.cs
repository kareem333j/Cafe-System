using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class Setup : CafeWindow
{
    readonly string[] words;
    readonly TextBox name = new TextBox { MaxLength=40, BorderStyle=BorderStyle.None };
    readonly PictureBox logo = new PictureBox { SizeMode=PictureBoxSizeMode.Zoom, BackColor=Color.White };
    readonly SetupButton submit, choose, cancel;
    readonly LinkLabel reset;
    readonly Label status;
    readonly Panel entry = new Panel();
    readonly ProgressBar progress = new ProgressBar();
    readonly SetupArt art;
    readonly int left;
    bool busy, installed, dragging, restart, review;
    readonly Panel body=new Panel {AutoScroll=true};
    readonly Panel canvas=new Panel();
    readonly string[] labels=WindowBar.Words;

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        using (var form = new Setup()) Application.Run(form);
    }

    Label Caption(string text,int y,int height,int size,bool bold)
    {
        var label = new Label { Text=text, Font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel),
            ForeColor=bold?Palette.Ink:Palette.Quiet, AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,UseMnemonic=false };
        label.SetBounds(0,y,410,height);
        entry.Controls.Add(label);
        return label;
    }

    SetupButton ActionButton(int label,int x,int y,int width,bool primary)
    {
        var button = new SetupButton { Text=words[label],Primary=primary };
        button.SetBounds(x,y,width,primary?52:42);
        canvas.Controls.Add(button);
        return button;
    }

    internal Setup() : base(false)
    {
        using (var reader = new StreamReader(typeof(Setup).Assembly.GetManifestResourceStream("setup.txt")))
            words = reader.ReadToEnd().Replace("\r","").Split('\n');
        Text=words[0];
        Font=new Font("Segoe UI",15,FontStyle.Regular,GraphicsUnit.Pixel);
        StartPosition=FormStartPosition.CenterScreen;

        MaximizeBox=false;
        AutoScaleMode=AutoScaleMode.None;
        var screen=Screen.PrimaryScreen.WorkingArea.Size;
        left=screen.Width>=800?Math.Min(400,screen.Width-550):0;
        ClientSize=new Size(506+left,600+WindowBar.BarHeight);
        SetBody(body);
        body.Controls.Add(canvas);
        canvas.Size=new Size(506+left,600);
        canvas.Paint+=DrawStage;
        MaximumSize=screen;
        RightToLeft=RightToLeft.Yes;
        ForeColor=Palette.Ink;
        BackColor=Color.White;
        DoubleBuffered=true;
        art=new SetupArt(words,DefaultLogo()) { Visible=left>0 };
        art.SetBounds(0,0,left,600);
        canvas.Controls.Add(art);
        entry.SetBounds(left+48,84,410,355);
        canvas.Controls.Add(entry);
        Caption(words[1],0,52,32,true);
        Caption(words[2],53,30,16,false);
        Caption(words[3],105,28,16,true);
        name.Font=new Font("Segoe UI",18,FontStyle.Regular,GraphicsUnit.Pixel);
        name.AccessibleName=words[3];
        name.SetBounds(16,151,378,29);
        entry.Controls.Add(name);
        name.TabIndex=0;
        name.GotFocus+=delegate {entry.Invalidate();};
        name.LostFocus+=delegate {entry.Invalidate();};
        name.HandleCreated+=delegate {Cue(name.Handle,0x1501,new IntPtr(1),words[26]);};
        Caption(words[24],209,30,16,true);
        var hint=Caption(words[25],259,27,15,true);
        var format=Caption(words[8],288,28,13,false);
        foreach(var label in new[]{hint,format}) {
            label.SetBounds(147,label.Top,169,label.Height);
            label.BackColor=Color.FromArgb(251,249,246);
        }
        logo.SetBounds(331,257,62,62);
        logo.AccessibleName=words[24];
        logo.Cursor=Cursors.Hand;
        logo.TabStop=false;
        entry.Controls.Add(logo);
        logo.Click+=delegate {Choose();};
        choose=new SetupButton {Text=words[4]};
        choose.SetBounds(16,267,125,42);
        entry.Controls.Add(choose);
        choose.Click+=delegate {Choose();};
        reset=new LinkLabel {Text=words[5], LinkColor=Palette.Quiet,VisitedLinkColor=Palette.Quiet,
            TextAlign=ContentAlignment.MiddleRight,Font=new Font("Segoe UI",14,FontStyle.Regular,GraphicsUnit.Pixel),
            LinkBehavior=LinkBehavior.HoverUnderline};
        reset.SetBounds(0,209,200,30);
        entry.Controls.Add(reset);
        reset.LinkClicked+=delegate {SetLogo(DefaultLogo(),false);};
        entry.Paint+=DrawEntry;
        AllowDrop=true;
        DragEnter+=delegate(object sender,DragEventArgs e) {
            dragging=!review && !busy && !installed && e.Data.GetDataPresent(DataFormats.FileDrop);
            e.Effect=dragging?DragDropEffects.Copy:DragDropEffects.None;
            entry.Invalidate();
        };
        DragLeave+=delegate {dragging=false;entry.Invalidate();};
        DragDrop+=delegate(object sender,DragEventArgs e) {
            var files=e.Data.GetData(DataFormats.FileDrop) as string[];
            if(dragging && files!=null && files.Length==1) TryLogo(files[0]);
            dragging=false;
            entry.Invalidate();
        };
        status=new Label { ForeColor=Color.FromArgb(165,48,33),UseMnemonic=false,TextAlign=ContentAlignment.MiddleLeft };
        status.SetBounds(left+48,419,410,52);
        canvas.Controls.Add(status);
        status.BringToFront();
        progress.SetBounds(left+78,374,350,7);
        progress.Style=ProgressBarStyle.Marquee;
        progress.MarqueeAnimationSpeed=22;
        progress.Visible=false;
        canvas.Controls.Add(progress);
        submit=ActionButton(6,left+180,481,278,true);
        cancel=ActionButton(17,left+48,481,118,false);
        cancel.Height=52;
        name.TextChanged+=delegate {
            art.Cafe=String.IsNullOrWhiteSpace(name.Text)?words[3]:name.Text.Trim();
            status.Text="";
            UpdateIdentity();
            art.Invalidate();
        };
        var saved=Brand.Read("DisplayName");
        art.Cafe=words[3];
        if(Brand.Valid(saved)) name.Text=saved;
        var savedIcon=Brand.SavedLogo();
        SetLogo(savedIcon??DefaultLogo(),savedIcon!=null);
        Bar.Back=Edit;
        Bar.SaveBrand=delegate {IdentityCopy.Save(this,name.Text.Trim(),logo.Image);};
        Bar.RestoreBrand=Restore;
        RefreshStage();
        cancel.Click+=delegate {if(review && !installed) Edit(); else Close();};
        submit.Click+=delegate {Install();};
        FormClosing+=delegate(object sender,FormClosingEventArgs e) {e.Cancel=busy;};
        FormClosed+=delegate {logo.Image.Dispose();};
        CancelButton=cancel;
        Shown+=delegate {name.Focus();};
    }

    [System.Runtime.InteropServices.DllImport("user32.dll",EntryPoint="SendMessageW",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
    static extern IntPtr Cue(IntPtr window,int msg,IntPtr option,string text);

    void DrawEntry(object sender,PaintEventArgs e)
    {
        var g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        Palette.Rounded(g,new Rectangle(1,138,407,51),10,Color.White,
            name.Focused?Color.FromArgb(219,152,22):Palette.Border,false);
        Palette.Rounded(g,new Rectangle(1,244,407,88),12,Color.FromArgb(251,249,246),
            dragging?Palette.Gold:Color.FromArgb(198,181,161),true);
    }

    void DrawStage(object sender,PaintEventArgs e)
    {
        if(words==null) return;
        var g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        int step=installed?2:busy?1:0;
        for(int i=0;i<3;i++) {
            int x=left+443-i*155;
            if(i!=2) using(var line=new Pen(i<step?Palette.Green:Palette.Border,1.5f)) g.DrawLine(line,x-102,48,x-134,48);
            if(i<step || installed) Palette.Tick(g,x,48,14);
            else {
                using(var brush=new SolidBrush(i==step?Palette.Gold:Color.FromArgb(241,239,236))) g.FillEllipse(brush,x-14,34,28,28);
                Palette.Center(g,(i+1).ToString(),new Rectangle(x-14,34,28,28),14,Palette.Ink,true);
            }
            Palette.Center(g,words[21+i],new Rectangle(x-97,31,80,34),15,i<=step?Palette.Ink:Palette.Quiet,i==step);
        }
        if(review && !busy && !installed) {
            int mid=left+253;
            g.DrawImage(logo.Image,mid-48,137,96,96);
            Palette.Center(g,name.Text.Trim(),new Rectangle(left+38,246,430,55),25,Palette.Ink,true);
            TextRenderer.DrawText(g,labels[24],Font,new Rectangle(left+64,318,378,78),Palette.Quiet,TextFormatFlags.WordBreak|TextFormatFlags.HorizontalCenter|TextFormatFlags.RightToLeft);
        }
        if(busy || installed) {
            int mid=left+253;
            if(installed) Palette.Tick(g,mid,202,39);
            else g.DrawImage(logo.Image,mid-40,162,80,80);
            Palette.Center(g,words[installed?15:13],new Rectangle(left+28,266,450,57),30,Palette.Ink,true);
            Palette.Center(g,words[restart?36:installed?20:27],new Rectangle(left+20,322,466,40),17,Palette.Quiet,false);
        }
        using(var divider=new Pen(Color.FromArgb(237,233,229))) g.DrawLine(divider,left+48,552,left+458,552);
        Palette.Center(g,words[34],new Rectangle(left+38,558,177,32),13,Palette.Quiet,false);
        Palette.Center(g,words[35],new Rectangle(left+347,558,120,32),13,Palette.Quiet,false);
    }

    static Bitmap DefaultLogo()
    {
        using (var stream=typeof(Setup).Assembly.GetManifestResourceStream("cup.png"))
        using (var image=Image.FromStream(stream)) return new Bitmap(image);
    }

    void SetLogo(Bitmap bitmap,bool custom=true)
    {
        var prior=logo.Image;
        logo.Image=bitmap;
        art.Logo=bitmap;
        UpdateIdentity();
        art.Invalidate();
        reset.Visible=custom;
        choose.Text=words[custom?30:4];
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

    void TryLogo(string path)
    {
        try { SetLogo(LoadLogo(path)); }
        catch(Exception) { status.Text=words[10]; }
    }

    void Choose()
    {
        using(var dialog=new OpenFileDialog {Filter=words[18]+"|*.png;*.jpg;*.jpeg"}) {
            if(dialog.ShowDialog(this)!=DialogResult.OK) return;
            TryLogo(dialog.FileName);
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

    void UpdateIdentity()
    {
        Bar.Identity(name.Text.Trim(),logo.Image,installed?words[15]:busy?words[13]:review?labels[23]:labels[22]);
    }

    void Edit()
    {
        if(busy || installed) return;
        review=false;
        status.Text="";
        RefreshStage();
        name.Focus();
    }

    void Restore()
    {
        IdentityCopy.Restore(this,delegate(string label,Bitmap image) {
            Edit();
            name.Text=label;
            SetLogo(image);
        });
    }

    void RefreshStage()
    {
        UpdateIdentity();
        Bar.Lock(busy);
        Bar.Navigation(review && !busy && !installed,false,false);
        Bar.RestoreBrand=installed?null:(Action)Restore;
        entry.Visible=!review && !busy && !installed;
        submit.Text=review?(Brand.Valid(Brand.Read("DisplayName"))?words[19]:words[6]):labels[26];
        cancel.Text=review?labels[25]:words[17];
        progress.Visible=busy;
        submit.Visible=cancel.Visible=!busy;
        if(installed) {
            submit.Text=words[16];
            submit.Enabled=!restart;
            cancel.Text=words[31];
        }
        canvas.Invalidate();
    }

    async void Install()
    {
        if(busy) return;
        if(installed) {
            try { Process.Start(Target); Close(); }
            catch(Exception) { status.Text=words[32]; }
            return;
        }
        string label=name.Text.Trim();
        if(!Brand.Valid(label)) {status.Text=words[9];name.Focus();return;}
        if(!review) {review=true;status.Text="";RefreshStage();return;}
        if(Process.GetProcessesByName("CafeStation").Length!=0) {status.Text=words[12];return;}
        try {
            if(Conflict(label)) {status.Text=words[11];return;}
            busy=true;
            status.Text="";
            RefreshStage();
            using(var image=new Bitmap(logo.Image)) {
                int result=await Task.Run(()=>Package.Install(label,image));
                if(result!=0 && result!=3010) {status.Text=words[14]+" ("+result+")";return;}
                restart=result==3010;
            }
            installed=true;
        } catch(Exception) {status.Text=words[14];}
        finally {busy=false;RefreshStage();}
    }
}
