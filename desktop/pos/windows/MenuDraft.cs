using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

// The station keeps cookies private. Only explicitly saved menu rows survive a restart.
internal static class MenuDraft
{
    private const string Id = "[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}";
    internal static bool Valid(string path)
    {
        return path != null && Regex.IsMatch(path, "\\A"+Id+"/catalog/"+Id+"\\z");
    }

    internal static string Handle(string folder, string authority, string allowed, string message)
    {
        if (message == null || message.Length > 600000) return null;
        var json = new JavaScriptSerializer { RecursionLimit = 4 };
        string[] args = json.Deserialize<string[]>(message);
        if (args == null || args.Length != 6 || args[0] != "bulk-v1" ||
            args[1] == null || !Regex.IsMatch(args[1], "\\A"+Id+"\\z") ||
            !Valid(args[2]) || args[2] != allowed) return null;
        string status = "error", result = null;
        try {
            byte[] entropy;
            using (var sha = SHA256.Create())
                entropy = sha.ComputeHash(Encoding.UTF8.GetBytes(authority + "/" + allowed));
            string name = BitConverter.ToString(entropy).Replace("-", "");
            string path = Path.Combine(folder, name + ".draft");
            using (var gate = new System.Threading.Mutex(false, "Local\\CafeMenu-" + name)) {
                try { if (!gate.WaitOne(500)) throw new IOException(); }
                catch (System.Threading.AbandonedMutexException) { /* The committed file is atomic. */ }
                try {
                    string old = File.Exists(path) ? Encoding.UTF8.GetString(
                        ProtectedData.Unprotect(File.ReadAllBytes(path), entropy, DataProtectionScope.CurrentUser)) : null;
                    if (args[3] == "read") {
                        result = old;
                        status = "ok";
                    } else if (args[3] == "write") {
                        if (old != args[4]) status = "conflict";
                        else {
                            string value = args[5];
                            if (value == null) {
                                if (old != null) File.Delete(path);
                            } else {
                                if (value.Length > 131072) throw new InvalidDataException();
                                Directory.CreateDirectory(folder);
                                string temp = path + ".tmp";
                                try {
                                    File.WriteAllBytes(temp, ProtectedData.Protect(
                                        Encoding.UTF8.GetBytes(value), entropy, DataProtectionScope.CurrentUser));
                                    if (old == null) File.Move(temp, path);
                                    else File.Replace(temp, path, null);
                                } finally { if (File.Exists(temp)) File.Delete(temp); }
                            }
                            status = "ok";
                        }
                    }
                } finally { gate.ReleaseMutex(); }
            }
        } catch (IOException) { status = "error"; }
          catch (CryptographicException) { status = "error"; }
          catch (UnauthorizedAccessException) { status = "error"; }
        return json.Serialize(new string[] { "bulk-v1", args[1], status, result });
    }
}
