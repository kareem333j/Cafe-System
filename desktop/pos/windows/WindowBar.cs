using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly:System.Reflection.AssemblyVersion("1.0.9.0")]

internal class CafeWindow : Form
{
    internal readonly WindowBar Bar;
    readonly bool resizable;

    internal CafeWindow(bool workspace)
    {
        resizable=workspace;
        BackColor=WindowBar.Dark;
        FormBorderStyle=FormBorderStyle.None;
        MaximizeBox=workspace;
        DoubleBuffered=true;
        AutoScaleMode=AutoScaleMode.None;
        Bar=new WindowBar(this,workspace);
        Controls.Add(Bar);
        Resize+=delegate {
            Padding=workspace && WindowState==FormWindowState.Normal ? new Padding(4) : Padding.Empty;
            if(WindowState!=FormWindowState.Minimized) ChromeStyle.Round(this,WindowState==FormWindowState.Maximized);
            LayoutToolbar();
            Bar.UpdateMax();
        };
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        ChromeStyle.Round(this,WindowState==FormWindowState.Maximized);
    }

    internal void SetBody(Control body)
    {
        Controls.Add(body);
        body.Dock=DockStyle.Fill;
        body.BringToFront();
    }

    // Keep native drag and window buttons above WebView2, leaving its central
    // toolbar visible and interactive. No JavaScript-to-native commands.
    internal bool Joined { get; private set; }
    internal void JoinToolbar(bool join)
    {
        if(!resizable || Joined==join) return;
        SuspendLayout();
        Joined=join;
        Bar.Dock=join ? DockStyle.None : DockStyle.Top;
        if(join) {
            Bar.BringToFront();
            Bar.Bounds=new Rectangle(Padding.Left,Padding.Top,DisplayRectangle.Width,WindowBar.BarHeight);
        } else {
            Bar.Region=null;
            Bar.SendToBack();
        }
        ResumeLayout(true);
        LayoutToolbar();
        Bar.Invalidate();
    }

    void LayoutToolbar()
    {
        if(!Joined) return;
        Bar.Bounds=new Rectangle(Padding.Left,Padding.Top,DisplayRectangle.Width,WindowBar.BarHeight);
        var visible=new Region(Bar.ClientRectangle);
        visible.Exclude(new Rectangle(326,0,Math.Max(0,Bar.Width-326-204),Bar.Height));
        Bar.Region=visible;
    }

    internal Rectangle WorkArea { set {MaximizedBounds=value;} }

    internal void ToggleMax()
    {
        if(!resizable) return;
        MaximizedBounds=Screen.FromControl(this).WorkingArea;
        WindowState=WindowState==FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
    }

    // Borderless Forms can retain WS_MAXIMIZEBOX even when MaximizeBox is false.
    protected override CreateParams CreateParams
    {
        get {
            const int minimize=0x20000, maximize=0x10000, thickFrame=0x40000;
            var parameters=base.CreateParams;
            parameters.Style |= minimize;
            if(resizable) parameters.Style |= maximize;
            else parameters.Style &= ~(maximize | thickFrame);
            return parameters;
        }
    }

    protected override void WndProc(ref Message m)
    {
        const int systemCommand=0x112, size=0xF000, maximize=0xF030;
        if(!resizable && m.Msg==systemCommand) {
            long command=m.WParam.ToInt64() & 0xFFF0;
            if(command==size || command==maximize) return;
        }
        base.WndProc(ref m);
        if(m.Msg!=0x84 || !resizable || WindowState!=FormWindowState.Normal) return;
        Point p=PointToClient(Cursor.Position);
        bool left=p.X<5, right=p.X>=Width-5, top=p.Y<5, bottom=p.Y>=Height-5;
        if(top || bottom || left || right)
            m.Result=new IntPtr(top?(left?13:right?14:12):bottom?(left?16:right?17:15):left?10:11);
    }
}

internal sealed class WindowBar : Control
{
    internal const int BarHeight=52;
    internal static readonly string[] Words=Load();
    internal static readonly Color Dark=Color.FromArgb(41,27,24);
    readonly CafeWindow host;
    readonly Font menuFont=new Font("Segoe UI",10);
    readonly ToolTip tips=new ToolTip();
    readonly ContextMenuStrip menu=new ContextMenuStrip { RightToLeft=RightToLeft.Yes, ShowImageMargin=false };
    readonly BarButton close, minimize, maximize, options, back, forward, reload, backup;
    readonly Bitmap cup;
    Image mark;
    string title="Custom Cafe", detail="";
    internal Action Back {get;set;}
    internal Action Forward {get;set;}
    internal Action RefreshPage {get;set;}
    internal Action RestoreBrand {get;set;}
    internal Action OpenBackup {get;set;}
    internal Action Export {get;set;}
    internal Action SaveBrand {get;set;}
    internal Action<int> Zoom {get;set;}
    internal bool CanExport {get;set;}
    internal int Percent=100;

    static string[] Load()
    {
        using(var reader=new StreamReader(typeof(WindowBar).Assembly.GetManifestResourceStream("chrome.txt")))
            return reader.ReadToEnd().Replace("\r","").Split('\n');
    }

    internal WindowBar(CafeWindow owner,bool workspace)
    {
        host=owner;
        BackColor=Dark;
        menu.Font=menuFont;
        menu.Padding=new Padding(6);
        menu.Renderer=new CafeMenuRenderer();
        menu.Opened+=delegate {ChromeStyle.Round(menu,false);};
        ResizeRedraw=true;
        DoubleBuffered=true;
        RightToLeft=RightToLeft.No;
        Dock=DockStyle.Top;
        Height=BarHeight;
        using(var stream=typeof(WindowBar).Assembly.GetManifestResourceStream("cup.png"))
        using(var image=Image.FromStream(stream)) cup=new Bitmap(image);
        close=Add(0,delegate {host.Close();});
        minimize=Add(1,delegate {host.WindowState=FormWindowState.Minimized;});
        if(workspace) maximize=Add(2,host.ToggleMax);
        back=Add(4,delegate {if(Back!=null)Back();});
        forward=Add(5,delegate {if(Forward!=null)Forward();});
        reload=Add(6,delegate {if(RefreshPage!=null)RefreshPage();});
        backup=Add(8,delegate { if(SaveBrand!=null) SaveBrand(); });
        options=Add(7,ShowMenu);
        Navigation(false,false,false);
        MouseDown+=delegate(object sender,MouseEventArgs e) {
            if(e.Button==MouseButtons.Right) ShowMenu();
            if(e.Button!=MouseButtons.Left) return;
            if(e.Clicks>1) {host.ToggleMax();return;}
            ReleaseCapture();
            SendMessage(host.Handle,0xA1,new IntPtr(2),IntPtr.Zero);
        };
    }

    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd,int msg,IntPtr w,IntPtr l);

    BarButton Add(int index,Action handler)
    {
        var b=new BarButton { Glyph=index,AccessibleName=Words[index],BackColor=Dark };
        b.Click+=delegate {handler();};
        tips.SetToolTip(b,Words[index]);
        Controls.Add(b);
        return b;
    }

    internal void UpdateMax()
    {
        if(maximize==null) return;
        maximize.Glyph=host.WindowState==FormWindowState.Maximized?3:2;
        maximize.AccessibleName=Words[maximize.Glyph];
        tips.SetToolTip(maximize,maximize.AccessibleName);
        maximize.Invalidate();
    }

    internal void Identity(string label,Image image,string context)
    {
        title=String.IsNullOrWhiteSpace(label)?"Custom Cafe":label;
        detail=context;
        mark=image;
        host.Text=title+"  |  "+context;
        AccessibleName=host.Text;
        Invalidate();
    }

    internal void Navigation(bool canBack,bool canForward,bool canReload)
    {
        back.Visible=canBack;
        forward.Visible=canForward;
        reload.Visible=canReload;
        Arrange();
    }

    internal void Lock(bool value)
    {
        close.Enabled=options.Enabled=backup.Enabled=!value;
        back.Enabled=forward.Enabled=reload.Enabled=!value;
    }

    void Arrange()
    {
        if(backup!=null) backup.Visible=SaveBrand!=null;
        int x=7;
        foreach(var b in new[]{close,maximize,minimize}) {
            if(b==null) continue;
            b.SetBounds(x,8,36,36);
            x+=38;
        }
        x+=17;
        foreach(var b in new[]{back,forward,reload,backup,options}) {
            if(b==null || !b.Visible) continue;
            b.SetBounds(x,8,35,36);
            x+=37;
        }
        Invalidate();
    }

    protected override void OnVisibleChanged(EventArgs e)
    {
        base.OnVisibleChanged(e);
        if(options!=null) Arrange();
    }

    void Item(int i,Action handler)
    {
        var item=menu.Items.Add(Words[i]);
        item.Tag=i;
        item.AutoSize=false;
        item.Height=40;
        item.Click+=delegate {handler();};
    }

    void ShowMenu()
    {
        if(!options.Enabled) return;
        while(menu.Items.Count>0) {
            var previous=menu.Items[0];
            menu.Items.RemoveAt(0);
            previous.Dispose();
        }
        if(SaveBrand!=null) Item(8,SaveBrand);
        if(RestoreBrand!=null) Item(9,RestoreBrand);
        if(CanExport && OpenBackup!=null) Item(40,OpenBackup);
        if(CanExport && Export!=null) Item(10,Export);
        if(menu.Items.Count>0) menu.Items.Add(new ToolStripSeparator());
        if(Zoom!=null) {
            Item(16,delegate {Zoom(1);});
            Item(17,delegate {Zoom(-1);});
            Item(18,delegate {Zoom(0);});
            menu.Items[menu.Items.Count-1].Text+="  ("+Percent+"%)";
            menu.Items.Add(new ToolStripSeparator());
        }
        Item(19,delegate {
            MessageBox.Show(host,title+Environment.NewLine+detail+Environment.NewLine+
                Words[36]+"  "+Application.ProductVersion+Environment.NewLine+Words[37]+
                Environment.NewLine+"Developed by Custom Cafe",Words[34],MessageBoxButtons.OK,MessageBoxIcon.Information);
        });
        int width=276;
        foreach(ToolStripItem item in menu.Items)
            if(item.Tag!=null) width=Math.Max(width,TextRenderer.MeasureText(item.Text,menuFont).Width+70);
        menu.MinimumSize=new Size(width,0);
        foreach(ToolStripItem item in menu.Items) if(item.Tag!=null) item.Width=width;
        menu.Show(this,new Point(options.Left,Height-3),ToolStripDropDownDirection.BelowRight);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        int divider=minimize.Right+9;
        using(var line=new Pen(Color.FromArgb(90,69,59))) g.DrawLine(line,divider,15,divider,37);
        int left=host.Joined ? Width-198 : options.Right+12;
        int end=Width-61;
        if(end<left) return;
        using(var tile=ChromeStyle.Box(Width-50,8,36,36,10)) {
            var state=g.Save();
            g.FillPath(Brushes.White,tile);
            g.SetClip(tile);
            g.DrawImage(mark??cup,Width-50,8,36,36);
            g.Restore(state);
        }
        var flags=TextFormatFlags.Right|TextFormatFlags.RightToLeft|TextFormatFlags.NoPrefix|
            TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
        using(var bold=new Font("Segoe UI",16,FontStyle.Bold,GraphicsUnit.Pixel))
        using(var small=new Font("Segoe UI",13,GraphicsUnit.Pixel)) {
            int span=end-left;
            int labelWidth=TextRenderer.MeasureText(title,bold).Width+4;
            Color muted=Color.FromArgb(221,199,177);
            if(host.Joined) {
                TextRenderer.DrawText(g,title,bold,new Rectangle(left,0,span,Height),Color.White,flags);
                using(var line=new Pen(Color.FromArgb(88,65,57))) g.DrawLine(line,left-4,14,left-4,38);
            } else if(span>=labelWidth+160) {
                int split=end-labelWidth-10;
                TextRenderer.DrawText(g,title,bold,new Rectangle(end-labelWidth,0,labelWidth,Height),Color.White,flags);
                using(var dot=new SolidBrush(Color.FromArgb(223,177,100))) g.FillEllipse(dot,split-2,24,4,4);
                TextRenderer.DrawText(g,detail,small,new Rectangle(left,0,split-left-10,Height),muted,flags);
            } else {
                TextRenderer.DrawText(g,title,bold,new Rectangle(left,4,span,24),Color.White,flags);
                TextRenderer.DrawText(g,detail,small,new Rectangle(left,26,span,21),muted,flags);
            }
        }
    }

    protected override void Dispose(bool disposing)
    {
        if(disposing) {tips.Dispose();menu.Dispose();menuFont.Dispose();cup.Dispose();}
        base.Dispose(disposing);
    }

    sealed class BarButton : Button
    {
        internal int Glyph;
        readonly Timer fade=new Timer {Interval=16};
        int level;
        bool hot;
        internal BarButton()
        {
            FlatStyle=FlatStyle.Flat;
            DoubleBuffered=true;
            Cursor=Cursors.Hand;
            fade.Tick+=delegate {
                level=Math.Max(0,Math.Min(6,level+(hot?1:-1)));
                if(level==0 || level==6) fade.Stop();
                Invalidate();
            };
        }
        protected override void OnMouseEnter(EventArgs e) {base.OnMouseEnter(e);hot=true;fade.Start();}
        protected override void OnMouseLeave(EventArgs e) {base.OnMouseLeave(e);hot=false;fade.Start();}
        protected override void Dispose(bool disposing)
        {
            if(disposing) fade.Dispose();
            base.Dispose(disposing);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.Clear(Dark);
            int amount=Enabled && Focused && ShowFocusCues?6:level;
            if(Enabled && (amount>0 || Glyph==7)) {
                Color tone=Glyph==0?Color.FromArgb(amount*38,197,57,53):
                    Color.FromArgb((Glyph==7?22:0)+amount*6,255,243,221);
                using(var brush=new SolidBrush(tone))
                using(var box=ChromeStyle.Box(1,2,Width-3,Height-5,8))g.FillPath(brush,box);
            }
            ChromeStyle.Icon(g,Glyph,(Width-24)/2,(Height-24)/2,
                !Enabled?Color.Gray:Glyph==8?Color.FromArgb(255,215,136):Color.WhiteSmoke);
        }
    }
}
