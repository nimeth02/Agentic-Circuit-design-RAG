# Speaks each line of lines.json to audio\<id>.wav with Windows' built-in Zira voice
# (the same voice as the Hashtag Scout demo) and prints each file's length.
param([string]$Dir)

Add-Type -AssemblyName System.Speech
$lines = Get-Content -Raw -Encoding UTF8 (Join-Path $Dir "lines.json") | ConvertFrom-Json
$out = Join-Path $Dir "audio"
New-Item -ItemType Directory -Force $out | Out-Null

$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(44100, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$durations = @{}
foreach ($line in $lines) {
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $synth.SelectVoice("Microsoft Zira Desktop")
    $synth.Rate = 0
    $path = Join-Path $out ($line.id + ".wav")
    $synth.SetOutputToWaveFile($path, $format)
    $synth.Speak($line.speak)
    $synth.Dispose()
    $bytes = (Get-Item $path).Length
    $seconds = [math]::Round(($bytes - 44) / (44100 * 2), 2)
    $durations[$line.id] = $seconds
    Write-Output ("{0,-10} {1,6} s" -f $line.id, $seconds)
}
$durations | ConvertTo-Json | Out-File -Encoding utf8 (Join-Path $Dir "durations.json")
Write-Output ("total speech: {0} s" -f [math]::Round(($durations.Values | Measure-Object -Sum).Sum, 1))
