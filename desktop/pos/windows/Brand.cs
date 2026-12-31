using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32;

internal static class Brand
{
    private const string Key = @"HKEY_CURRENT_USER\Software\CafeSys\Station";
    internal static string Read(string field)
    {
        return Registry.GetValue(Key, field, "") as string ?? "";
    }

    internal static bool Valid(string name)
    {
        if (String.IsNullOrWhiteSpace(name) || name.Length > 40 || name.Trim() != name ||
            name.EndsWith(".") || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
            Regex.IsMatch(name, @"[\[\]#%\p{C}]|^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]) *(?:\.|$)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
            return false;
        var encoding = Encoding.GetEncoding(1256);
        return encoding.GetString(encoding.GetBytes(name)) == name;
    }

    internal static byte[] Png(Image input, int side)
    {
        using (var square = new Bitmap(side, side, PixelFormat.Format32bppArgb))
        using (var canvas = Graphics.FromImage(square))
        using (var result = new MemoryStream()) {
            canvas.InterpolationMode = InterpolationMode.HighQualityBicubic;
            canvas.PixelOffsetMode = PixelOffsetMode.HighQuality;
            float scale = (float)side / Math.Max(input.Width, input.Height);
            float w = input.Width * scale, h = input.Height * scale;
            canvas.DrawImage(input, (side-w)/2, (side-h)/2, w, h);
            square.Save(result, ImageFormat.Png);
            return result.ToArray();
        }
    }

    internal static byte[] IconBytes(Image input)
    {
        int[] sizes = {16,32,48,64,128,256};
        using (var buffer = new MemoryStream())
        using (var writer = new BinaryWriter(buffer)) {
            writer.Write((short)0); writer.Write((short)1); writer.Write((short)sizes.Length);
            var frames = new byte[sizes.Length][];
            int offset = 6 + sizes.Length * 16;
            for (int i = 0; i < sizes.Length; ++i) {
                int size = sizes[i];
                var png = frames[i] = Png(input,size);
                writer.Write((byte)size); writer.Write((byte)size);
                writer.Write((short)0); writer.Write((short)1); writer.Write((short)32);
                writer.Write(png.Length); writer.Write(offset);
                offset += png.Length;
            }
            foreach(var frame in frames) writer.Write(frame);
            return buffer.ToArray();
        }
    }

    internal static Bitmap SavedLogo()
    {
        string logo = Read("Logo");
        if (logo.Length > 32000 || logo.Length < 20) return null;
        try {
            using (var stream = new MemoryStream(Convert.FromBase64String(logo)))
            using (var image = Image.FromStream(stream,false,true))
                return new Bitmap(image);
        } catch (FormatException) { return null; }
          catch (ArgumentException) { return null; }
    }
}
