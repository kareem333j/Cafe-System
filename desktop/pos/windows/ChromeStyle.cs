using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal static class ChromeStyle
{
    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr handle,int attribute,ref int value,int size);

    internal static void Round(Control c,bool square)
    {
        if(!c.IsHandleCreated || c.Width<20 || c.Height<20) return;
        int border=-2, corners=square?1:2;
        DwmSetWindowAttribute(c.Handle,34,ref border,4);
        bool native=DwmSetWindowAttribute(c.Handle,33,ref corners,4)==0;
        if(native || square) {
            if(c.Region!=null) c.Region=null;
            return;
        }
        using(var path=Box(0,0,c.Width,c.Height,9)) c.Region=new Region(path);
    }

    internal static GraphicsPath Box(int x,int y,int w,int h,int radius)
    {
        int d=radius*2;
        var path=new GraphicsPath();
        path.AddArc(x,y,d,d,180,90);
        path.AddArc(x+w-d,y,d,d,270,90);
        path.AddArc(x+w-d,y+h-d,d,d,0,90);
        path.AddArc(x,y+h-d,d,d,90,90);
        path.CloseFigure();
        return path;
    }

    // The title bar and menu share the same 24-unit line icons.
    internal static void Icon(Graphics g,int id,int x,int y,Color color)
    {
        var state=g.Save();
        g.TranslateTransform(x,y);
        g.SmoothingMode=SmoothingMode.AntiAlias;
        using(var p=new Pen(color,1.65f))
        using(var fill=new SolidBrush(color)) {
            p.StartCap=p.EndCap=LineCap.Round;
            p.LineJoin=LineJoin.Round;
            switch(id) {
                case 0:g.DrawLine(p,7,7,17,17);g.DrawLine(p,17,7,7,17);break;
                case 1:g.DrawLine(p,6,12,18,12);break;
                case 2:using(var box=Box(6,6,12,12,2)) g.DrawPath(p,box);break;
                case 3:
                    using(var box=Box(5,9,10,10,2)) g.DrawPath(p,box);
                    g.DrawLines(p,new[]{new Point(9,6),new Point(9,5),new Point(19,5),new Point(19,15),new Point(18,15)});break;
                case 4: case 5:
                    int tip=id==4?19:5;
                    g.DrawLine(p,5,12,19,12);
                    g.DrawLine(p,12,5,tip,12);g.DrawLine(p,12,19,tip,12);break;
                case 6: case 18:
                    g.DrawArc(p,5,5,14,14,-35,294);
                    g.DrawLine(p,18,4,18,9);g.DrawLine(p,13,9,18,9);break;
                case 7:
                    for(int i=0;i<3;i++)g.FillEllipse(fill,4.5f+i*6,10.5f,3,3);
                    break;
                case 40: case 8: case 9:
                    int head=id==9?4:14;
                    g.DrawLine(p,12,4,12,14);
                    g.DrawLine(p,7,9,12,head);g.DrawLine(p,17,9,12,head);
                    g.DrawLines(p,new[]{new Point(4,15),new Point(4,19),new Point(20,19),new Point(20,15)});break;
                case 10:
                    using(var box=Box(5,6,11,14,2))g.DrawPath(p,box);
                    g.DrawLines(p,new[]{new Point(9,3),new Point(19,3),new Point(19,16)});break;
                case 16: case 17:
                    g.DrawEllipse(p,4,4,12,12);g.DrawLine(p,15,15,20,20);
                    g.DrawLine(p,7,10,13,10);
                    if(id==16)g.DrawLine(p,10,7,10,13);break;
                case 19:
                    g.DrawEllipse(p,4,4,16,16);g.DrawLine(p,12,11,12,16);
                    g.FillEllipse(fill,11,7,2,2);break;
            }
        }
        g.Restore(state);
    }
}

internal sealed class CafeMenuRenderer : ToolStripProfessionalRenderer
{
    static readonly Color Paper=Color.FromArgb(255,253,250);
    protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e) { e.Graphics.Clear(Paper); }
    protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
    {
        e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
        using(var line=new Pen(Color.FromArgb(222,214,206)))
        using(var edge=ChromeStyle.Box(0,0,e.ToolStrip.Width-1,e.ToolStrip.Height-1,9))
            e.Graphics.DrawPath(line,edge);
    }
    protected override void OnRenderSeparator(ToolStripSeparatorRenderEventArgs e)
    {
        int y=e.Item.Height/2;
        using(var line=new Pen(Color.FromArgb(234,228,222))) e.Graphics.DrawLine(line,12,y,e.Item.Width-12,y);
    }
    protected override void OnRenderMenuItemBackground(ToolStripItemRenderEventArgs e)
    {
        if(!e.Item.Selected) return;
        e.Graphics.SmoothingMode=SmoothingMode.AntiAlias;
        using(var box=ChromeStyle.Box(2,1,e.Item.Width-5,e.Item.Height-3,7))
        using(var brush=new SolidBrush(Color.FromArgb(252,237,210))) e.Graphics.FillPath(brush,box);
    }
    protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
    {
        int w=e.Item.Width,h=e.Item.Height;
        ChromeStyle.Icon(e.Graphics,(int)e.Item.Tag,w-37,h/2-12,Color.FromArgb(135,88,44));
        TextRenderer.DrawText(e.Graphics,e.Text,e.TextFont,new Rectangle(8,0,w-51,h),WindowBar.Dark,
            TextFormatFlags.Right|TextFormatFlags.RightToLeft|TextFormatFlags.NoPrefix|
            TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter);
    }
}
