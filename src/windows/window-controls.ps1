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
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr handle);
  [DllImport("user32.dll")] public static extern void SwitchToThisWindow(System.IntPtr handle, bool altTab);
  [DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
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
    if ($process.ProcessName -eq 'mspaint' -and $window.Current.ClassName -eq 'MSPaintApp') { return 'paint' }
    if ($process.ProcessName -eq 'SystemSettings') { return 'settings' }
    if ($process.ProcessName -eq 'ApplicationFrameHost') {
        # Windows can host Calculator in a separate frame process.
        foreach ($child in $window.FindAll('Children', $all)) {
            $owner = Get-Process -Id $child.Current.ProcessId -ErrorAction SilentlyContinue
            if ($owner.ProcessName -in 'CalculatorApp','Calculator') { return 'calculator' }
            if ($owner.ProcessName -eq 'SystemSettings') { return 'settings' }
        }
    }
}

function Find-Target($window, $id) {
    if ($req.window.app -eq 'settings') {
        $hostCondition = New-Object Windows.Automation.PropertyCondition($ae::AutomationIdProperty, 'MenuItemsHost')
        $window = $window.FindFirst('Descendants', $hostCondition)
        if (!$window) { return }
        $condition = New-Object Windows.Automation.PropertyCondition($ae::NameProperty, $id)
    } else {
        $condition = New-Object Windows.Automation.PropertyCondition($ae::AutomationIdProperty, $id)
    }
    $scope = if ($req.window.app -eq 'settings') { 'Children' } else { 'Descendants' }
    $elements = $window.FindAll($scope, $condition)
    $visible = @($elements | Where-Object {
        !$_.Current.IsOffscreen -and $_.Current.IsEnabled -and !$_.Current.BoundingRectangle.IsEmpty
    })
    if ($visible.Count -eq 1) { return $visible[0] }
}

function Describe-Control($element) {
    $bounds = $element.Current.BoundingRectangle
    $id = if ($req.window.app -eq 'settings') { $element.Current.Name } else { $element.Current.AutomationId }
    return @{id=$id; name=$element.Current.Name;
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
if ($req.operation -eq 'activate') {
    $handle = [IntPtr]([int64]$req.window.handle)
    if ([DisplayCoordinates]::GetForegroundWindow() -ne $handle) {
        $null = [DisplayCoordinates]::SetForegroundWindow($handle)
        if ([DisplayCoordinates]::GetForegroundWindow() -ne $handle) {
            # Some packaged apps expose the focus transition through their UIA provider.
            try { $window.SetFocus() } catch [System.InvalidOperationException] {}
            if ([DisplayCoordinates]::GetForegroundWindow() -ne $handle) {
                [DisplayCoordinates]::SwitchToThisWindow($handle, $true)
            }
        }
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(2)
    while ([DisplayCoordinates]::GetForegroundWindow() -ne $handle -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Milliseconds 50
    }
    $null = Resolve-Window
    if ([DisplayCoordinates]::GetForegroundWindow() -ne $handle) {
        throw 'Windows did not grant foreground focus to the selected window. Bring it forward and retry.'
    }
    'true'
    return
}
if ($req.window.app -eq 'calculator') {
    $ids = @(0..9 | ForEach-Object { "num$($_)Button" })
    $type = [Windows.Automation.ControlType]::Button
} elseif ($req.window.app -eq 'paint') {
    $ids = @('PencilTool','EraserTool')
    $type = [Windows.Automation.ControlType]::Button
} elseif ($req.window.app -eq 'settings') {
    $ids = @('System','Personalization','Apps','Gaming','Accessibility','Network & internet')
    $type = [Windows.Automation.ControlType]::ListItem
} else {
    $ids = @('File','Edit','View')
    $type = [Windows.Automation.ControlType]::MenuItem
}
if ($req.operation -in 'controls','snapshot') {
    $state = switch ($req.window.app) {
        'paint' { @{selected_tool=$null} }
        'settings' { @{selected_category=$null} }
        'notepad' { @{expanded_menu=$null} }
        'calculator' { @{display=$null} }
    }
    $items = @(foreach ($id in $ids) {
        $element = Find-Target $window $id
        if (!$element -or $element.Current.ControlType -ne $type) { continue }
        Describe-Control $element
        if ($req.operation -eq 'snapshot') {
            switch ($req.window.app) {
                'paint' {
                    if ($element.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Current.ToggleState -eq 'On') {
                        $state.selected_tool = $id
                    }
                }
                'settings' {
                    if ($element.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected) {
                        $state.selected_category = $id
                    }
                }
                'notepad' {
                    if ($element.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Current.ExpandCollapseState -eq 'Expanded') {
                        $state.expanded_menu = $id
                    }
                }
            }
        }
    })
    if ($req.operation -eq 'snapshot') {
        if ($req.window.app -eq 'calculator') {
            $result = Find-Target $window 'CalculatorResults'
            if ($result) { $state.display = $result.Current.Name }
        }
        $null = Resolve-Window
        ConvertTo-Json -InputObject @{controls=$items;state=$state} -Depth 5 -Compress
        return
    }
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
if ($req.window.app -in 'paint','settings') {
    if ($req.window.app -eq 'paint') {
        $pattern = $element.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern)
        if ($pattern.Current.ToggleState -ne 'On') { $pattern.Toggle() }
    } else {
        $pattern = $element.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern)
        if (!$pattern.Current.IsSelected) { $pattern.Select() }
    }
    $deadline = [DateTime]::UtcNow.AddSeconds(3)
    do {
        $fresh = Find-Target (Resolve-Window) $req.control.id
        if ($fresh) {
            if ($req.window.app -eq 'paint') {
                $selected = $fresh.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Current.ToggleState -eq 'On'
            } else {
                $selected = $fresh.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Current.IsSelected
            }
            if ($selected) {
                ConvertTo-Json -InputObject ("Selected in " + $req.window.app + ": " + $current.name) -Compress
                return
            }
        }
        Start-Sleep -Milliseconds 100
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Could not verify the requested selection.'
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
