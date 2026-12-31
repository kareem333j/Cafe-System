using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly:System.Reflection.AssemblyVersion("1.0.5.0")]

internal class CafeWindow : Form
{
    internal readonly WindowBar Bar;
    readonly bool resizable;

    internal CafeWindow(bool workspace)
    {
        resizable=workspace;
        FormBorderStyle=FormBorderStyle.None;
        MaximizeBox=workspace;
        DoubleBuffered=true;
        AutoScaleMode=AutoScaleMode.None;
        Bar=new WindowBar(this,workspace);
        Controls.Add(Bar);
        Resize+=delegate {
            Padding=workspace && WindowState==FormWindowState.Normal ? new Padding(5) : Padding.Empty;
            Bar.UpdateMax();
        };
    }

    internal void SetBody(Control body)
    {
        Controls.Add(body);
        body.Dock=DockStyle.Fill;
        body.BringToFront();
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
    internal static readonly Color Dark=Color.FromArgb(43,26,22);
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
        item.Padding=new Padding(10,7,10,7);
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
        menu.Show(this,new Point(options.Left,Height-3),ToolStripDropDownDirection.BelowRight);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        int divider=minimize.Right+9;
        using(var line=new Pen(Color.FromArgb(90,69,59))) g.DrawLine(line,divider,15,divider,37);
        int left=options.Right+12;
        int end=Width-61;
        if(end<left) return;
        g.DrawImage(mark??cup,Width-49,9,34,34);
        var flags=TextFormatFlags.Right|TextFormatFlags.RightToLeft|TextFormatFlags.NoPrefix|
            TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
        using(var bold=new Font("Segoe UI",16,FontStyle.Bold,GraphicsUnit.Pixel))
        using(var small=new Font("Segoe UI",12,GraphicsUnit.Pixel)) {
            TextRenderer.DrawText(g,title,bold,new Rectangle(left,4,end-left,24),Color.White,flags);
            TextRenderer.DrawText(g,detail,small,new Rectangle(left,26,end-left,21),Color.FromArgb(241,205,148),flags);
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
        bool hot;
        internal BarButton() { FlatStyle=FlatStyle.Flat;DoubleBuffered=true;Cursor=Cursors.Hand; }
        protected override void OnMouseEnter(EventArgs e) {base.OnMouseEnter(e);hot=true;Invalidate();}
        protected override void OnMouseLeave(EventArgs e) {base.OnMouseLeave(e);hot=false;Invalidate();}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.Clear(Dark);
            if((hot||Focused)&&Enabled) {
                using(var brush=new SolidBrush(Glyph==0?Color.FromArgb(186,62,53):Color.FromArgb(83,59,50)))
                    g.FillEllipse(brush,1,1,33,33);
            }
            using(var pen=new Pen(Enabled?Color.WhiteSmoke:Color.Gray,1.55f)) {
                pen.StartCap=pen.EndCap=LineCap.Round;
                switch(Glyph) {
                    case 0:g.DrawLine(pen,12,12,23,23);g.DrawLine(pen,12,23,23,12);break;
                    case 1:g.DrawLine(pen,11,18,24,18);break;
                    case 2:g.DrawRectangle(pen,12,12,11,11);break;
                    case 3:g.DrawRectangle(pen,11,15,10,10);g.DrawLines(pen,new[]{new Point(14,12),new Point(24,12),new Point(24,21)});break;
                    case 4:case 5:
                        int x=Glyph==4?25:10,dx=Glyph==4?-6:6;
                        g.DrawLine(pen,10,18,25,18);
                        g.DrawLines(pen,new[]{new Point(x+dx,12),new Point(x,18),new Point(x+dx,24)});break;
                    case 6:g.DrawArc(pen,11,11,14,14,-46,292);g.DrawLines(pen,new[]{new Point(19,14),new Point(24,14),new Point(24,9)});break;
                    case 8:
                        g.DrawLine(pen,18,9,18,20);
                        g.DrawLines(pen,new[]{new Point(13,16),new Point(18,21),new Point(23,16)});
                        g.DrawLines(pen,new[]{new Point(10,21),new Point(10,25),new Point(26,25),new Point(26,21)});break;
                    case 7:for(int i=0;i<3;i++)g.FillEllipse(Brushes.White,9+i*7,16,3,3);break;
                }
            }
        }
    }
}
