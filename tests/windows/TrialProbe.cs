using System;
using System.IO;
using System.Security.Cryptography;

// Standalone integration harness. Never built into the station or its installer.
internal static class TrialProbe
{
    private static int Main(string[] args)
    {
        string token = Console.ReadLine();
        Uri origin = TrialActivation.Origin("https://activation.invalid");
        if (args[0] == "cleanup") {
            using (var key = CngKey.Open("CustomCafe.Trial." + Guid.Parse(args[1]).ToString("N")))
                key.Delete();
            return 0;
        }
        foreach (string value in new[] { "http://localhost:8000", "https://user@host", "https://host/a", "https://host/?key=bad", "https://host/#frag" }) {
            try { TrialActivation.Origin(value); return 2; }
            catch (ArgumentException) { }
        }
        try {
            string result = TrialActivation.Run(args[1], origin, token, delegate(Uri uri, string body) {
                if (uri.AbsoluteUri != "https://activation.invalid/api/v1/platform/activation/") throw new InvalidDataException();
                Console.WriteLine(body);
                var reply = Console.ReadLine();
                if (reply == null) throw new EndOfStreamException();
                return reply;
            });
            Console.WriteLine(result);
            return 0;
        } catch (EndOfStreamException) { return 3; }
        catch (CryptographicException) { return 4; }
    }
}
