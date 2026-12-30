using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

internal static class TrialActivation
{
    internal sealed class Limited : Exception { }
    internal sealed class Rejected : Exception { }
    private const string KeyPrefix = "CustomCafe.Trial.";
    private static readonly Regex Token = new Regex(@"\ACCT1-[A-Za-z0-9_-]{43}\z");

    internal static Uri Origin(string input)
    {
        Uri value;
        if (!Regex.IsMatch(input, @"\Ahttps://[a-zA-Z0-9.-]+(:[0-9]{1,5})?/?\z")
            || !Uri.TryCreate(input, UriKind.Absolute, out value) || value.Port == 0
            || value.Scheme != Uri.UriSchemeHttps || value.PathAndQuery != "/"
            || value.UserInfo != "" || value.Fragment != "")
            throw new ArgumentException();
        return value;
    }

    internal static bool Valid(string token) { return Token.IsMatch(token); }

    internal static string Send(Uri url, string body)
    {
        using (var handler = new HttpClientHandler { AllowAutoRedirect = false, UseCookies = false })
        using (var client = new HttpClient(handler))
        using (var content = new StringContent(body, Encoding.UTF8, "application/json")) {
            client.Timeout = TimeSpan.FromSeconds(15);
            client.MaxResponseContentBufferSize = 4096;
            using (var response = client.PostAsync(url, content).GetAwaiter().GetResult()) {
                if (response.StatusCode == HttpStatusCode.Forbidden) throw new Rejected();
                if ((int)response.StatusCode == 429) throw new Limited();
                if (response.StatusCode != HttpStatusCode.OK || response.Content.Headers.ContentType == null ||
                    response.Content.Headers.ContentType.MediaType != "application/json")
                    throw new InvalidDataException();
                return response.Content.ReadAsStringAsync().GetAwaiter().GetResult();
            }
        }
    }

    private static string Hex(byte[] bytes)
    {
        return BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant();
    }

    // CNG returns two fixed-width unsigned integers. The server expects ASN.1 DER.
    private static string Signature(ECDsaCng signer, string message)
    {
        byte[] raw = signer.SignData(Encoding.ASCII.GetBytes(message));
        if (raw.Length != 64) throw new CryptographicException();
        var result = new List<byte> { 0x30, 0 };
        for (int end = 32; end <= 64; end += 32) {
            int start = end - 32;
            while (start < end - 1 && raw[start] == 0) start++;
            bool pad = (raw[start] & 0x80) != 0;
            result.Add(2);
            result.Add((byte)(end - start + (pad ? 1 : 0)));
            if (pad) result.Add(0);
            for (int i = start; i < end; i++) result.Add(raw[i]);
        }
        result[1] = (byte)(result.Count - 2);
        return Hex(result.ToArray());
    }

    private static void Save(string path, byte[] scope, string state)
    {
        byte[] bytes = ProtectedData.Protect(Encoding.ASCII.GetBytes(state), scope, DataProtectionScope.CurrentUser);
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try {
            using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
                file.Write(bytes, 0, bytes.Length);
                file.Flush(true);
            }
            if (File.Exists(path)) File.Replace(temp, path, null);
            else File.Move(temp, path);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }

    private static string Public(CngKey key)
    {
        byte[] blob = key.Export(CngKeyBlobFormat.EccPublicBlob);
        if (blob.Length != 72 || key.Algorithm != CngAlgorithm.ECDsaP256 ||
            key.ExportPolicy != CngExportPolicies.None) throw new CryptographicException();
        return "04" + Hex(blob).Substring(16);
    }

    private static string Field(Dictionary<string, object> response, string name)
    {
        object value;
        if (!response.TryGetValue(name, out value) || !(value is string)) throw new InvalidDataException();
        return (string)value;
    }

    internal static string Run(string home, Uri origin, string token, Func<Uri, string, string> send)
    {
        if (!Valid(token)) throw new ArgumentException();
        Uri endpoint = new Uri(Origin(origin.AbsoluteUri), "api/v1/platform/activation/");
        byte[] scope;
        using (var hash = SHA256.Create())
            scope = hash.ComputeHash(Encoding.ASCII.GetBytes(origin.AbsoluteUri + "\n" + token));
        Directory.CreateDirectory(home);
        string path = Path.Combine(home, Hex(scope) + ".dat");
        using (var guard = new FileStream(path + ".lock", FileMode.OpenOrCreate, FileAccess.Write, FileShare.None)) {
            Guid attempt;
            string saved;
            string previous = "";
            if (File.Exists(path)) {
                if (new FileInfo(path).Length > 4096) throw new CryptographicException();
                var parts = Encoding.ASCII.GetString(ProtectedData.Unprotect(
                    File.ReadAllBytes(path), scope, DataProtectionScope.CurrentUser)).Split('\n');
                if (parts.Length != 3 || !Guid.TryParseExact(parts[0], "D", out attempt))
                    throw new CryptographicException();
                saved = parts[1];
                previous = parts[2];
            } else {
                attempt = Guid.NewGuid();
                var options = new CngKeyCreationParameters {
                    KeyUsage = CngKeyUsages.Signing, ExportPolicy = CngExportPolicies.None
                };
                using (var created = CngKey.Create(CngAlgorithm.ECDsaP256, KeyPrefix + attempt.ToString("N"), options)) {
                    try {
                        saved = Public(created);
                        Save(path, scope, attempt + "\n" + saved + "\n");
                    } catch { created.Delete(); throw; }
                }
            }
            using (var key = CngKey.Open(KeyPrefix + attempt.ToString("N")))
            using (var signer = new ECDsaCng(key)) {
                if (Public(key) != saved) throw new CryptographicException();
                signer.HashAlgorithm = CngAlgorithm.Sha256;
                var json = new JavaScriptSerializer { MaxJsonLength = 4096, RecursionLimit = 5 };
                string challenge = "";
                foreach (string step in new[] { "reserve", "confirm" }) {
                    string message = string.Join("\n", "custom-cafe-trial-v1", step, attempt.ToString(), saved, token, challenge);
                    string body = json.Serialize(new {
                        step, attempt = attempt.ToString(), token, challenge, @public = saved, proof = Signature(signer, message)
                    });
                    var reply = json.Deserialize<Dictionary<string, object>>(send(endpoint, body));
                    if (reply == null) throw new InvalidDataException();
                    string state = Field(reply, "state");
                    if (state == "active") {
                        Guid receipt = Guid.ParseExact(Field(reply, "receipt"), "D");
                        if (previous != "" && previous != receipt.ToString()) throw new InvalidDataException();
                        if (previous == "") Save(path, scope, attempt + "\n" + saved + "\n" + receipt);
                        return receipt.ToString();
                    }
                    if (step != "reserve" || state != "reserved") throw new InvalidDataException();
                    challenge = Field(reply, "challenge");
                    if (!Regex.IsMatch(challenge, @"\A[0-9a-f]{64}\z")) throw new InvalidDataException();
                }
                throw new InvalidDataException();
            }
        }
    }
}
