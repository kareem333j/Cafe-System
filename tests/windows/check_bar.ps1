$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing,System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$assembly = [Reflection.Assembly]::LoadFile((Resolve-Path 'desktop/pos/windows/dist/CustomCafeSetup.exe').Path)
$instance = [Reflection.BindingFlags]'NonPublic, Instance'
$static = [Reflection.BindingFlags]'NonPublic, Static'
$setup = $assembly.GetType('Setup')
$form = [Activator]::CreateInstance($setup,$true)
$label = -join [char[]](0x642,0x647,0x648,0x629,32,0x627,0x644,0x646,0x64A,0x644)
function Show-TestWindow($window) {
    $window.ShowInTaskbar = $false
    $window.StartPosition = 'Manual'
    $window.Location = [Drawing.Point]::new(-3000,-3000)
    $window.Show()
    [Windows.Forms.Application]::DoEvents()
}
try {
    Show-TestWindow $form
    Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices;
    public static class CafeFrameChecks {
        [DllImport("user32.dll")] public static extern int GetWindowLong(IntPtr h, int index);
        [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l);
    }'
    $style = [CafeFrameChecks]::GetWindowLong($form.Handle,-16)
    [void][CafeFrameChecks]::SendMessage($form.Handle,0x112,[IntPtr]0xF030,[IntPtr]::Zero)
    if ($form.WindowState -ne 'Normal' -or ($style -band 0x50000) -or !($style -band 0x20000)) {
        throw 'Fixed frame allowed native maximize or lacked minimize'
    }
    $bar = $setup.BaseType.GetField('Bar',$instance).GetValue($form)
    if ($form.FormBorderStyle -ne 'None' -or $form.MaximizeBox -or !$bar.Visible) { throw 'Unexpected setup frame' }
    $bar.GetType().GetMethod('ShowMenu',$instance).Invoke($bar,$null)
    $menu = $bar.GetType().GetField('menu',$instance).GetValue($bar)
    [Windows.Forms.Application]::DoEvents()
    foreach ($item in $menu.Items) {
        if ($item.Bounds.Right -gt $menu.Width -or $item.Bounds.Left -lt 0) { throw 'Clipped RTL menu' }
    }
    $menu.Close()
    $work = [Activator]::CreateInstance($setup.BaseType,$instance,$null,@($true),$null)
    try {
        Show-TestWindow $work
        $body = [Windows.Forms.Panel]::new()
        $work.GetType().GetMethod('SetBody',$instance).Invoke($work,@($body))
        $header = $work.GetType().GetField('Bar',$instance).GetValue($work)
        foreach ($size in @(1080,720,950)) {
            $work.Size = [Drawing.Size]::new($size,540)
            [Windows.Forms.Application]::DoEvents()
            if ($body.Top -ne $header.Bottom -or $work.BackColor -ne $header.BackColor -or $work.Padding.Left -lt 1) {
                throw 'Frame mismatch or overlap'
            }
        }
        $join = $work.GetType().GetMethod('JoinToolbar',$instance)
        foreach ($size in @(1440,1280,1920)) {
            $work.Size = [Drawing.Size]::new($size,780)
            $join.Invoke($work,@($true))
            [Windows.Forms.Application]::DoEvents()
            if ($body.Top -ne $header.Top -or $header.Width -ne $body.Width -or
                $header.Region.IsVisible(500,22) -or !$header.Region.IsVisible(120,22) -or
                !$header.Region.IsVisible(($header.Width-50),22)) { throw 'Toolbar hit regions' }
        }
        $join.Invoke($work,@($false))
        if ($body.Top -ne $header.Bottom -or $header.Region) { throw 'Stacked toolbar overlap' }
    } finally { $work.Dispose() }
    $name = $setup.GetField('name',$instance).GetValue($form)
    $name.Text = $label
    if (!$form.Text.Contains($label)) { throw 'Missing live title' }
    $setup.GetField('submit',$instance).GetValue($form).PerformClick()
    $back = $bar.GetType().GetField('back',$instance).GetValue($bar)
    if (!$back.Visible -or $name.Visible) { throw 'Missing review' }
    $back.PerformClick()
    if ($back.Visible -or !$name.Visible -or $name.Text -ne $label) { throw 'Back lost edits' }
    $logo = $setup.GetField('logo',$instance).GetValue($form).Image
    $copy = $assembly.GetType('IdentityCopy')
    $bytes = $copy.GetMethod('Encode',$static).Invoke($null,@($label,$logo))
    $stream = [IO.MemoryStream]::new($bytes)
    $values = [object[]]@($stream,$null)
    $image = $copy.GetMethod('Decode',$static).Invoke($null,$values)
    if ($values[1] -ne $label -or $image.Width -ne 256) { throw 'Invalid restored identity' }
    $image.Dispose()
    $bytes[2] = 0
    $rejected = $false
    try {
        $values[0] = [IO.MemoryStream]::new($bytes)
        $copy.GetMethod('Decode',$static).Invoke($null,$values)
    } catch { $rejected = $true }
    if (!$rejected) { throw 'Broken backup accepted' }
    $bar.GetType().GetField('close',$instance).GetValue($bar).PerformClick()
    if (!$form.IsDisposed) { throw 'Close failed' }
} finally { $form.Dispose() }
Write-Output 'Custom frame, review, back, backup round-trip and close passed'
