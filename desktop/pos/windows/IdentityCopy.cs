using System;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class IdentityCopy
{
    static readonly string[] W=WindowBar.Words;
    const int Side=256;
    internal static byte[] Encode(string name,Image logo)
    {
        if(!Brand.Valid(name)) throw new InvalidDataException();
        using(var output=new MemoryStream())
        using(var writer=new BinaryWriter(output,Encoding.UTF8)) {
            writer.Write("CustomCafe.Identity.1");
            writer.Write(name);
            writer.Write(Brand.Png(logo,Side));
            return output.ToArray();
        }
    }

    internal static Bitmap Decode(Stream input,out string name)
    {
        if(input.Length>400000) throw new InvalidDataException();
        using(var reader=new BinaryReader(input,new UTF8Encoding(false,true))) {
            if(reader.ReadString()!="CustomCafe.Identity.1") throw new InvalidDataException();
            name=reader.ReadString();
            if(!Brand.Valid(name)) throw new InvalidDataException();
            byte[] png=reader.ReadBytes((int)(input.Length-input.Position));
            if(png.Length<33 || BitConverter.ToString(png,0,24)!=
                "89-50-4E-47-0D-0A-1A-0A-00-00-00-0D-49-48-44-52-00-00-01-00-00-00-01-00")
                throw new InvalidDataException();
            using(var stream=new MemoryStream(png))
            using(var image=Image.FromStream(stream,false,true)) return new Bitmap(image);
        }
    }

    internal static void Save(Form owner,string name,Image image)
    {
        if(!Brand.Valid(name)) {MessageBox.Show(owner,W[15]);return;}
        using(var dialog=new SaveFileDialog { Title=W[33], Filter=W[12]+"|*.cafebrand",
            FileName=name+"-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".cafebrand",DefaultExt="cafebrand" }) {
            if(dialog.ShowDialog(owner)!=DialogResult.OK) return;
            try {
                if(!String.Equals(Path.GetExtension(dialog.FileName),".cafebrand",StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException();
                byte[] data=Encode(name,image);
                using(var output=new FileStream(dialog.FileName,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                    output.Write(data,0,data.Length);
                MessageBox.Show(owner,W[13],W[12]);
            } catch(Exception) { MessageBox.Show(owner,W[11],W[12]); }
        }
    }

    internal static void Restore(Form owner,Action<string,Bitmap> apply)
    {
        using(var dialog=new OpenFileDialog { Title=W[9],Filter=W[12]+"|*.cafebrand" }) {
            if(dialog.ShowDialog(owner)!=DialogResult.OK) return;
            try {
                string name;
                using(var input=File.OpenRead(dialog.FileName)) {
                    var image=Decode(input,out name);
                    apply(name,image);
                }
            } catch(Exception) {MessageBox.Show(owner,W[14],W[12]);}
        }
    }
}
