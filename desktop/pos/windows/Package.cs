using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;

internal static class Package
{
    [DllImport("msi.dll", CharSet=CharSet.Unicode)] static extern uint MsiOpenDatabase(string path, IntPtr mode, out uint db);
    [DllImport("msi.dll", CharSet=CharSet.Unicode)] static extern uint MsiDatabaseOpenView(uint db, string sql, out uint view);
    [DllImport("msi.dll")] static extern uint MsiCreateRecord(uint count);
    [DllImport("msi.dll", CharSet=CharSet.Unicode)] static extern uint MsiRecordSetString(uint record, uint index, string value);
    [DllImport("msi.dll", CharSet=CharSet.Unicode)] static extern uint MsiRecordSetStream(uint record, uint index, string path);
    [DllImport("msi.dll")] static extern uint MsiViewExecute(uint view, uint record);
    [DllImport("msi.dll")] static extern uint MsiDatabaseCommit(uint db);
    [DllImport("msi.dll")] static extern uint MsiCloseHandle(uint handle);

    static void Check(uint status)
    {
        if (status != 0) throw new System.ComponentModel.Win32Exception((int)status);
    }

    static void Update(uint db, string sql, string text, bool stream = false)
    {
        uint view;
        Check(MsiDatabaseOpenView(db,sql,out view));
        uint record = MsiCreateRecord(1);
        try {
            Check(stream ? MsiRecordSetStream(record,1,text) : MsiRecordSetString(record,1,text));
            Check(MsiViewExecute(view,record));
        } finally { MsiCloseHandle(record); MsiCloseHandle(view); }
    }

    internal static string Prepare(string folder, string name, Image image)
    {
        if (!Brand.Valid(name)) throw new ArgumentException("name");
        var path = Path.Combine(folder,"Station.msi");
        var icon = Path.Combine(folder,"station.ico");
        using (var data = typeof(Package).Assembly.GetManifestResourceStream("Station.msi"))
        using (var output = File.Open(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            data.CopyTo(output);
        File.WriteAllBytes(icon,Brand.IconBytes(image));
        string logo = Convert.ToBase64String(Brand.Png(image,72));
        uint db;
        Check(MsiOpenDatabase(path,new IntPtr(1),out db));
        try {
            Update(db,"UPDATE `Property` SET `Value`=? WHERE `Property`='ProductName'",name);
            Update(db,"UPDATE `Property` SET `Value`=? WHERE `Property`='ProductCode'",Guid.NewGuid().ToString("B").ToUpperInvariant());
            Update(db,"UPDATE `Registry` SET `Value`=? WHERE `Registry`='BrandName'",name);
            Update(db,"UPDATE `Registry` SET `Value`=? WHERE `Registry`='BrandLogo'",logo);
            Update(db,"UPDATE `Shortcut` SET `Name`=? WHERE `Shortcut`='Desktop'","STATION.LNK|"+name);
            Update(db,"UPDATE `Shortcut` SET `Name`=? WHERE `Shortcut`='Menu'","STATION.LNK|"+name);
            Update(db,"UPDATE `Icon` SET `Data`=? WHERE `Name`='StationIcon.ico'",icon,true);
            Check(MsiDatabaseCommit(db));
        } finally { MsiCloseHandle(db); }
        return path;
    }

    internal static int Install(string name, Image image)
    {
        var dir = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),"Cafe-"+Guid.NewGuid().ToString("N")));
        try {
            string msi = Prepare(dir.FullName,name,image);
            var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"msiexec.exe"),
                "/i \""+msi+"\" /qn /norestart") { UseShellExecute=false, CreateNoWindow=true };
            using(var installer = Process.Start(info)) {
                installer.WaitForExit();
                return installer.ExitCode;
            }
        } finally {
            File.Delete(Path.Combine(dir.FullName,"Station.msi"));
            File.Delete(Path.Combine(dir.FullName,"station.ico"));
            dir.Delete();
        }
    }
}
