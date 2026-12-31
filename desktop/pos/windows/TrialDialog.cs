using System;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class TrialDialog : CafeWindow
{
    private readonly TextBox server = new TextBox { MaxLength = 256 };
    private readonly TextBox secret = new TextBox { UseSystemPasswordChar = true, MaxLength = 64 };
    private readonly Button submit = new Button();
    private readonly Label status = new Label();
    private readonly string home;
    private readonly string[] words;
    private bool busy;

    internal TrialDialog(string stationHome, string[] texts) : base(false)
    {
        home = Path.Combine(stationHome, "Trial");
        words = texts;
        Text = words[12];
        StartPosition = FormStartPosition.CenterScreen;
        var badge=Brand.SavedLogo();
        Bar.Identity(Brand.Read("DisplayName"),badge,WindowBar.Words[27]);
        Disposed+=delegate { if(badge!=null) badge.Dispose(); };
        Bar.Back=Close;
        Bar.Navigation(true,false,false);
        MaximizeBox = false;

        Font = new Font("Segoe UI", 11);
        ClientSize = new Size(464, 464+WindowBar.BarHeight);
        RightToLeft = RightToLeft.Yes;
        BackColor = Color.FromArgb(248,245,239);
        ForeColor = Color.FromArgb(54,29,24);
        var panel = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1,
            Padding = new Padding(24, 16, 24, 16), AutoScroll = true };
        panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        SetBody(panel);
        panel.Controls.Add(new Label { Text = words[12], AutoSize = true,
            Font = new Font(Font.FontFamily, 19, FontStyle.Bold), Padding = new Padding(0,0,0,6) });
        int index = 13;
        foreach (var field in new [] { server, secret }) {
            panel.Controls.Add(new Label { Text = words[index++], AutoSize = true, Padding = new Padding(0,8,0,0) });
            field.Dock = DockStyle.Top;
            field.RightToLeft = RightToLeft.No;
            panel.Controls.Add(field);
        }
        submit.Text = words[15];
        submit.Height = 46;
        submit.Dock = DockStyle.Top;
        submit.FlatStyle = FlatStyle.Flat;
        submit.BackColor = Color.FromArgb(255,220,57);
        submit.Margin = new Padding(3,16,3,10);
        submit.Click += ActivateTrial;
        panel.Controls.Add(submit);
        status.AutoSize = true;
        status.MaximumSize = new Size(396,0);
        status.Text = words[16];
        panel.Controls.Add(status);
        var close = new Button { Text = words[25], Height = 36, Width = 100, DialogResult = DialogResult.Cancel };
        panel.Controls.Add(close);
        AcceptButton = submit;
        CancelButton = close;
        FormClosing += (s,e) => { if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
    }

    private async void ActivateTrial(object sender, EventArgs e)
    {
        if (busy) return;
        Uri origin;
        string token = secret.Text.Trim();
        try {
            origin = TrialActivation.Origin(server.Text.Trim());
            if (!TrialActivation.Valid(token)) throw new ArgumentException();
        } catch (ArgumentException) { status.Text = words[18]; return; }
        if (MessageBox.Show(this, words[17] + Environment.NewLine + origin.AbsoluteUri, Text,
            MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        busy = true;
        Bar.Lock(true);
        submit.Enabled = server.Enabled = secret.Enabled = false;
        status.Text = words[19];
        int message;
        try {
            await Task.Run(() => TrialActivation.Run(home, origin, token, TrialActivation.Send));
            message = 20;
        } catch (TrialActivation.Rejected) { message = 21; }
          catch (CryptographicException) { message = 22; }
          catch (TrialActivation.Limited) { message = 23; }
          catch (Exception) { message = 24; }
        busy = false;
        if (IsDisposed) return;
        Bar.Lock(false);
        status.Text = words[message];
        if (message == 20) {
            secret.Clear();
            AcceptButton = CancelButton;
        } else submit.Enabled = server.Enabled = secret.Enabled = true;
    }
}
