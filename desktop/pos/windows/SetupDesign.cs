using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

internal static class Palette
{
    internal static readonly Color Ink = Color.FromArgb(47,29,23);
    internal static readonly Color Quiet = Color.FromArgb(109,100,94);
    internal static readonly Color Gold = Color.FromArgb(255,201,48);
    internal static readonly Color Border = Color.FromArgb(220,215,209);
    internal static readonly Color Green = Color.FromArgb(20,114,83);

    internal static GraphicsPath Box(Rectangle area,int radius)
    {
        var path=new GraphicsPath();
        int d=radius*2;
        path.AddArc(area.Left,area.Top,d,d,180,90);
        path.AddArc(area.Right-d,area.Top,d,d,270,90);
        path.AddArc(area.Right-d,area.Bottom-d,d,d,0,90);
        path.AddArc(area.Left,area.Bottom-d,d,d,90,90);
        path.CloseFigure();
        return path;
    }

    internal static void Rounded(Graphics g,Rectangle rect,int radius,Color fill,Color edge,bool dashed)
    {
        using(var path=Box(rect,radius))
        using(var brush=new SolidBrush(fill))
        using(var pen=new Pen(edge,1.3f)) {
            if(dashed) pen.DashPattern=new float[]{4,3};
            g.FillPath(brush,path);
            g.DrawPath(pen,path);
        }
    }

    internal static void Center(Graphics g,string text,Rectangle area,float size,Color color,bool bold)
    {
        using(var font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel))
            TextRenderer.DrawText(g,text,font,area,color,TextFormatFlags.HorizontalCenter |
                TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.SingleLine |
                TextFormatFlags.NoPrefix | TextFormatFlags.NoPadding);
    }

    internal static void Tick(Graphics g,int x,int y,int r)
    {
        using(var fill=new SolidBrush(Green)) g.FillEllipse(fill,x-r,y-r,2*r,2*r);
        using(var pen=new Pen(Color.White,Math.Max(2,r/7))) {
            pen.StartCap=pen.EndCap=LineCap.Round;
            g.DrawLines(pen,new[]{new Point(x-r/2,y),new Point(x-r/8,y+r/3),new Point(x+r/2,y-r/3)});
        }
    }
}

internal sealed class SetupButton : Button
{
    internal bool Primary;
    bool hover;
    internal SetupButton()
    {
        FlatStyle=FlatStyle.Flat;
        Cursor=Cursors.Hand;
        DoubleBuffered=true;
        UseMnemonic=false;
    }
    protected override void OnMouseEnter(EventArgs e) {base.OnMouseEnter(e);hover=true;Invalidate();}
    protected override void OnMouseLeave(EventArgs e) {base.OnMouseLeave(e);hover=false;Invalidate();}
    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.Clear(Parent.BackColor);
        var fill=Primary?(hover?Color.FromArgb(255,185,22):Palette.Gold):(hover?Color.FloralWhite:Color.White);
        if(!Enabled) fill=Color.WhiteSmoke;
        Palette.Rounded(g,new Rectangle(1,1,Width-3,Height-3),10,fill,
            Focused?Palette.Ink:(Primary?fill:Palette.Border),false);
        Palette.Center(g,Text,ClientRectangle,Primary?18:15,Enabled?Palette.Ink:Palette.Quiet,true);
        if(Primary && Enabled) {
            int y=Height/2;
            using(var pen=new Pen(Palette.Ink,2)) {
                g.DrawLine(pen,20,y,36,y);
                g.DrawLines(pen,new[]{new Point(27,y-7),new Point(20,y),new Point(27,y+7)});
            }
        }
    }
}

internal sealed class SetupArt : Control
{
    readonly Bitmap photo, cup;
    readonly string[] words;
    internal Image Logo;
    internal string Cafe;
    internal SetupArt(string[] text,Bitmap mark)
    {
        words=text;
        cup=mark;
        DoubleBuffered=true;
        using(var file=typeof(SetupArt).Assembly.GetManifestResourceStream("cafe.jpg"))
        using(var image=Image.FromStream(file)) photo=new Bitmap(image);
    }
    protected override void Dispose(bool disposing)
    {
        if(disposing) { photo.Dispose(); cup.Dispose(); }
        base.Dispose(disposing);
    }
    protected override void OnPaint(PaintEventArgs e)
    {
        Graphics g=e.Graphics;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        g.Clear(Color.FromArgb(24,6,2));
        int height=Width*photo.Height/photo.Width;
        g.DrawImage(photo,0,(Height-height)/2,Width,height);
        g.DrawImage(cup,28,29,38,38);
        Palette.Center(g,words[33],new Rectangle(76,24,142,46),22,Color.White,true);
        Palette.Center(g,words[28],new Rectangle(14,84,Width-28,44),Width<340?22:28,Color.White,true);
        Palette.Center(g,words[29],new Rectangle(14,127,Width-28,30),18,Color.FromArgb(255,218,146),false);
        var box=new Rectangle(24,Height-102,Width-48,78);
        Palette.Rounded(g,box,15,Color.FromArgb(176,51,34,26),Color.FromArgb(110,220,195,154),false);
        Palette.Rounded(g,new Rectangle(Width-91,Height-88,50,50),10,Color.White,Color.White,false);
        if(Logo!=null) g.DrawImage(Logo,Width-91,Height-88,50,50);
        Palette.Center(g,words[7],new Rectangle(34,Height-94,Width-137,28),Width<340?11:14,Color.FromArgb(230,207,182),false);
        Palette.Center(g,Cafe,new Rectangle(34,Height-68,Width-137,33),20,Color.White,true);
    }
}
