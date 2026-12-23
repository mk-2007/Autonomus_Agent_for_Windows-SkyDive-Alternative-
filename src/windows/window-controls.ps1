$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName WindowsBase
Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
public static class DisplayCoordinates {
  [DllImport("user32.dll")] public static extern System.IntPtr SetThreadDpiAwarenessContext(System.IntPtr context);
  [DllImport("user32.dll")] public static extern bool IsIconic(System.IntPtr handle);
}
'@
$null = [DisplayCoordinates]::SetThreadDpiAwarenessContext([IntPtr](-4))
$ae = [Windows.Automation.AutomationElement]
$all = [Windows.Automation.Condition]::TrueCondition
$root = $ae::RootElement

function App-Id($window) {
    $process = Get-Process -Id $window.Current.ProcessId -ErrorAction SilentlyContinue
    if ($process.ProcessName -eq 'Notepad' -and $window.Current.ClassName -eq 'Notepad') { return 'notepad' }
    if ($process.ProcessName -in 'CalculatorApp','Calculator') { return 'calculator' }
    if ($process.ProcessName -eq 'ApplicationFrameHost') {
        # Windows can host Calculator in a separate frame process.
        foreach ($child in $window.FindAll('Children', $all)) {
            $owner = Get-Process -Id $child.Current.ProcessId -ErrorAction SilentlyContinue
            if ($owner.ProcessName -in 'CalculatorApp','Calculator') { return 'calculator' }
        }
    }
}

function Find-Target($window, $id) {
    $condition = New-Object Windows.Automation.PropertyCondition($ae::AutomationIdProperty, $id)
    $elements = $window.FindAll('Descendants', $condition)
    $visible = @($elements | Where-Object {
        !$_.Current.IsOffscreen -and $_.Current.IsEnabled -and !$_.Current.BoundingRectangle.IsEmpty
    })
    if ($visible.Count -eq 1) { return $visible[0] }
}

function Describe-Control($element) {
    $bounds = $element.Current.BoundingRectangle
    return @{id=$element.Current.AutomationId; name=$element.Current.Name;
             rect=@($bounds.X,$bounds.Y,$bounds.Width,$bounds.Height)}
}

function Resolve-Window {
    $window = $ae::FromHandle([IntPtr]([int64]$req.window.handle))
    if (!$window -or !$window.Current.IsEnabled -or $window.Current.IsOffscreen -or
        [DisplayCoordinates]::IsIconic([IntPtr]([int64]$req.window.handle)) -or
        $window.Current.NativeWindowHandle -ne $req.window.handle -or
        $window.Current.ProcessId -ne $req.window.pid -or $window.Current.Name -cne $req.window.title -or
        (App-Id $window) -cne $req.window.app -or
        ![Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($window).Equals($root)) {
        throw 'The selected window changed or became unavailable.'
    }
    return $window
}

if ($req.operation -eq 'list') {
    $windows = @(foreach ($item in $root.FindAll('Children', $all)) {
        try {
            if (!$item.Current.NativeWindowHandle -or $item.Current.IsOffscreen -or !$item.Current.IsEnabled -or
                [DisplayCoordinates]::IsIconic([IntPtr]$item.Current.NativeWindowHandle)) { continue }
            $app = App-Id $item
            if ($app) {
                @{handle=$item.Current.NativeWindowHandle; pid=$item.Current.ProcessId; title=$item.Current.Name; app=$app}
            }
        } catch [Windows.Automation.ElementNotAvailableException] { continue }
    })
    ConvertTo-Json -InputObject $windows -Compress
    return
}
$window = Resolve-Window
if ($req.window.app -eq 'calculator') {
    $ids = @(0..9 | ForEach-Object { "num$($_)Button" })
    $type = [Windows.Automation.ControlType]::Button
} else {
    $ids = @('File','Edit','View')
    $type = [Windows.Automation.ControlType]::MenuItem
}
if ($req.operation -eq 'controls') {
    $items = @(foreach ($id in $ids) {
        $element = Find-Target $window $id
        if ($element -and $element.Current.ControlType -eq $type) { Describe-Control $element }
    })
    ConvertTo-Json -InputObject $items -Depth 4 -Compress
    return
}
if ($req.operation -ne 'invoke' -or $ids -cnotcontains $req.control.id) { throw 'Unsupported action.' }
$element = Find-Target $window $req.control.id
if (!$element -or $element.Current.ControlType -ne $type) { throw 'The selected control is unavailable.' }
$current = Describe-Control $element
if ($current.name -cne $req.control.name -or ($current.rect -join ',') -ne ($req.control.rect -join ',')) {
    throw 'The selected control changed after preview.'
}
if ($req.window.app -eq 'calculator') {
    $result = Find-Target $window 'CalculatorResults'
    if (!$result) { throw 'Calculator result is unavailable.' }
    $before = $result.Current.Name
    $digit = $req.control.id.Substring(3,1)
    $element.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $deadline = [DateTime]::UtcNow.AddSeconds(3)
    do {
        $after = $result.Current.Name
        # A leading zero is an idempotent input when the display already reads zero.
        $sameZero = $digit -eq '0' -and $after -ceq $before -and $after -match '(?:^|\s)0\s*$'
        if (($after -cne $before -or $sameZero) -and $after.TrimEnd().EndsWith($digit)) {
            ConvertTo-Json -InputObject "Calculator display: $after" -Compress
            return
        }
        Start-Sleep -Milliseconds 60
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Invoked the digit but could not verify a changed display ending in that digit.'
}
$pattern = $element.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern)
$pattern.Expand()
if ($pattern.Current.ExpandCollapseState -ne 'Expanded') { throw 'Could not verify that the menu expanded.' }
ConvertTo-Json -InputObject ("Expanded menu: " + $current.name) -Compress
