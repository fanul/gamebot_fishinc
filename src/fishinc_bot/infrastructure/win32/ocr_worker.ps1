$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($WinRtTask, $ResultType) {
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}

[void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType = WindowsRuntime]

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {
    Write-Output '{"ready":false,"error":"OcrEngine unavailable"}'
    exit 0
}

Write-Output ('{"ready":true,"lang":"' + $engine.RecognizerLanguage.LanguageTag + '"}')
[Console]::Out.Flush()

while ($null -ne ($line = [Console]::In.ReadLine())) {
    $path = $line.Trim()
    if ($path -eq 'EXIT' -or $path -eq '') {
        if ($path -eq 'EXIT') { break }
        continue
    }
    try {
        $file = Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Await-WinRT ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        try {
            $decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $result = Await-WinRT ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $items = @()
            foreach ($ocrLine in $result.Lines) {
                $minX = [int]::MaxValue; $minY = [int]::MaxValue
                $maxX = 0; $maxY = 0
                foreach ($w in $ocrLine.Words) {
                    $r = $w.BoundingRect
                    if ($r.X -lt $minX) { $minX = [int][Math]::Floor($r.X) }
                    if ($r.Y -lt $minY) { $minY = [int][Math]::Floor($r.Y) }
                    $rx = [int][Math]::Ceiling($r.X + $r.Width)
                    $ry = [int][Math]::Ceiling($r.Y + $r.Height)
                    if ($rx -gt $maxX) { $maxX = $rx }
                    if ($ry -gt $maxY) { $maxY = $ry }
                }
                if ($minX -eq [int]::MaxValue) { $minX = 0; $minY = 0 }
                $items += @{
                    text = $ocrLine.Text
                    x = $minX
                    y = $minY
                    w = [Math]::Max(1, $maxX - $minX)
                    h = [Math]::Max(1, $maxY - $minY)
                }
            }
            $payload = @{ ok = $true; lines = $items } | ConvertTo-Json -Compress -Depth 4
            Write-Output $payload
        } finally {
            $stream.Dispose()
        }
    } catch {
        $err = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
        Write-Output $err
    }
    [Console]::Out.Flush()
}
