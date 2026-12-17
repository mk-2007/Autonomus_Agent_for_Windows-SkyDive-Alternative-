# Edit a freshly reserved document through modern Notepad's accessibility controls.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$path = [string]$request.path
$text = [string]$request.text
$stage = [string]$request.stage
if (!$stage) { $stage = 'all' }
if ($stage -notin 'all','open','edit','save','observe') { throw 'Unknown Notepad operation.' }
$titleToken = [IO.Path]::GetFileNameWithoutExtension($path)
if ($titleToken -notmatch '^[a-f0-9-]{36}$' -or
    ($stage -in 'all','open','edit' -and (Get-Item -LiteralPath $path).Length -ne 0)) {
    throw 'Expected a newly reserved empty note.'
}

Add-Type -AssemblyName UIAutomationClient
$root = [Windows.Automation.AutomationElement]::RootElement
$ae = [Windows.Automation.AutomationElement]
function Find-Control($parent, $property, $value) {
    $condition = New-Object Windows.Automation.PropertyCondition($property, $value)
    $parent.FindFirst([Windows.Automation.TreeScope]::Descendants, $condition)
}

function Find-Window {
    $condition = New-Object Windows.Automation.PropertyCondition($ae::ClassNameProperty, 'Notepad')
    foreach ($candidate in $root.FindAll([Windows.Automation.TreeScope]::Children, $condition)) {
        if ($candidate.Current.Name.Contains($titleToken) -and
            (Get-Process -Id $candidate.Current.ProcessId).ProcessName -eq 'Notepad') {
            return $candidate
        }
    }
}

function Assert-Selected {
    if (!$window.Current.Name.Contains($titleToken) -or !$window.Current.IsEnabled) {
        throw 'The target document is no longer selected or a dialog is open.'
    }
}

if ($stage -in 'all','open') {
    Start-Process -FilePath (Join-Path $env:SystemRoot 'System32/notepad.exe') -ArgumentList ('"' + $path + '"')
}
function Normalize-Lines([string]$content) { $content.Replace("`r`n", "`n").Replace("`r", "`n") }
$deadline = [DateTime]::UtcNow.AddSeconds(12)
$ready = $false
do {
    $window = Find-Window
    if ($window) {
        $editor = Find-Control $window $ae::ClassNameProperty 'RichEditD2DPT'
        if ($editor -and !$editor.Current.IsOffscreen) {
            # A new tab can update its window title before the editor finishes switching.
            $value = $editor.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
            if ($stage -in 'observe','save' -or $value.Current.Value.Length -eq 0) {
                $ready = $true
                break
            }
        }
    }
    if ($stage -in 'observe','save','edit') { break }
    Start-Sleep -Milliseconds 150
} while ([DateTime]::UtcNow -lt $deadline)
if (!$ready) { throw 'Could not locate the expected visible editor in modern Windows Notepad.' }

Assert-Selected
$value = $editor.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern)
if ($stage -eq 'observe') {
    if ((Normalize-Lines $value.Current.Value) -ceq (Normalize-Lines $text)) { 'matches proposal' }
    elseif ($value.Current.Value.Length -eq 0) { 'empty' }
    else { 'contains different text' }
    return
}
if ($stage -eq 'open') { return }
if ($stage -in 'edit','all') {
    if ($value.Current.Value.Length -gt 0) { throw 'The target editor already contains text.' }
    $value.SetValue($text)
}
if ((Normalize-Lines $value.Current.Value) -cne (Normalize-Lines $text)) {
    throw 'The text in the target editor did not match the proposal.'
}

if ($stage -eq 'edit') { return }
Assert-Selected
$file = Find-Control $window $ae::AutomationIdProperty 'File'
$file.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern).Expand()
try {
    $deadline = [DateTime]::UtcNow.AddSeconds(3)
    do {
        $save = Find-Control $window $ae::AcceleratorKeyProperty 'Ctrl+S'
        if ($save) { break }
        Start-Sleep -Milliseconds 100
    } while ([DateTime]::UtcNow -lt $deadline)
    if (!$save) { throw 'Could not locate the Save command.' }
    Assert-Selected
    $save.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
} finally {
    $menu = $file.GetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern)
    if ($menu.Current.ExpandCollapseState -eq 'Expanded') { $menu.Collapse() }
}
