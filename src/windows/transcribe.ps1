$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Speech
$installed = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
if (!$installed.Count) { throw 'Install a Windows desktop speech recognizer to use local transcription.' }
$recognizer = New-Object System.Speech.Recognition.SpeechRecognitionEngine($installed[0])
$stream = New-Object IO.MemoryStream(,[Convert]::FromBase64String([Console]::In.ReadToEnd()))
try {
    $recognizer.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $recognizer.SetInputToWaveStream($stream)
    while ($true) {
        try { $phrase = $recognizer.Recognize() }
        catch [System.InvalidOperationException] {
            # SAPI detaches an exhausted input stream after returning the final phrase.
            if ($stream.Position -ge $stream.Length) { break }
            throw
        }
        if ($null -eq $phrase) { break }
        [Console]::WriteLine($phrase.Text)
    }
} finally {
    $recognizer.Dispose()
    $stream.Dispose()
}
