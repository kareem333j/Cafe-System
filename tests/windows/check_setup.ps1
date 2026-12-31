$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing,System.Windows.Forms
$setup = (Resolve-Path 'desktop/pos/windows/dist/CustomCafeSetup.exe').Path
$assembly = [Reflection.Assembly]::LoadFile($setup)
$photo = $assembly.GetManifestResourceStream('cafe.jpg')
if (!$photo -or $photo.Length -gt 400000) { throw 'Invalid installation artwork budget' }
try {
    $art = [Drawing.Image]::FromStream($photo)
    if ($art.Width * 3 -ne $art.Height * 2 -or $art.Width -lt 800) { throw 'Invalid installation artwork geometry' }
    $art.Dispose()
} finally { $photo.Dispose() }
$flags = [Reflection.BindingFlags]'NonPublic,Static'
$valid = $assembly.GetType('Brand').GetMethod('Valid',$flags)
$load = $assembly.GetType('Setup').GetMethod('LoadLogo',$flags)
$prepare = $assembly.GetType('Package').GetMethod('Prepare',$flags)
$label = -join [char[]](0x642,0x647,0x648,0x629,32,0x627,0x644,0x646,0x64A,0x644)
foreach ($bad in @('', '  ', 'CON', 'file.', 'A/B', '[INSTALLDIR]', ('a' * 41))) {
    if ($valid.Invoke($null,@($bad))) { throw "Invalid name accepted" }
}
$dir = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($dir)
$inputPath = Join-Path $dir 'sample.png'
$icon = Join-Path $dir 'station.ico'
try {
    [IO.File]::WriteAllText($inputPath,'not a PNG')
    $rejected = $false
    try { $load.Invoke($null,@($inputPath.ToString())) } catch { $rejected = $true }
    if (!$rejected) { throw 'Invalid logo accepted' }
    $source = [Drawing.Bitmap]::new(160,80)
    $canvas = [Drawing.Graphics]::FromImage($source)
    $canvas.Clear([Drawing.Color]::Teal)
    $canvas.Dispose()
    $source.Save($inputPath,[Drawing.Imaging.ImageFormat]::Png)
    $source.Dispose()
    $image = $load.Invoke($null,@($inputPath.ToString()))
    if ($image.Width -ne 256 -or $image.GetPixel(128,0).A -ne 0) { throw 'Unexpected logo crop' }
    $path = $prepare.Invoke($null,@($dir.ToString(),$label,$image))
    $image.Dispose()
    $testIcon = [Drawing.Icon]::new($icon,32,32)
    $copy = $testIcon.Clone()
    if ($copy.Width -ne 32) { throw 'Invalid icon size' }
    $copy.Dispose()
    $testIcon.Dispose()
    $wi = New-Object -ComObject WindowsInstaller.Installer
    $db = $wi.OpenDatabase($path,0)
    function Read-SetupField([string]$query) {
        $view = $db.OpenView($query)
        [void]$view.Execute()
        $row = $view.Fetch()
        if ($query.StartsWith('SELECT Data')) { $row.DataSize(1) } else { $row.StringData(1) }
        [void]$view.Close()
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($row)
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($view)
    }
    if ((Read-SetupField "SELECT Value FROM Property WHERE Property='ProductName'") -ne $label) { throw 'Wrong product' }
    if ((Read-SetupField "SELECT Value FROM Registry WHERE Registry='BrandName'") -ne $label) { throw 'Wrong display name' }
    foreach ($id in @('Menu','Desktop')) {
        if ((Read-SetupField "SELECT Name FROM Shortcut WHERE Shortcut='$id'") -ne "STATION.LNK|$label") { throw 'Wrong shortcut' }
    }
    if ((Read-SetupField "SELECT Data FROM Icon WHERE Name='StationIcon.ico'") -ne (Get-Item $icon).Length) { throw 'Wrong icon' }
    $data = Read-SetupField "SELECT Value FROM Registry WHERE Registry='BrandLogo'"
    if (!$data.StartsWith('iVBOR')) { throw 'Missing PNG' }
    Write-Output 'Arabic name, shortcuts, logo and icon passed'
} finally {
    if ($db) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($db) }
    [IO.File]::Delete($inputPath)
    [IO.File]::Delete($icon)
    [IO.File]::Delete((Join-Path $dir 'Station.msi'))
    [IO.Directory]::Delete($dir)
}
