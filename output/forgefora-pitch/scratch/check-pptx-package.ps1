param(
  [Parameter(Mandatory = $true)]
  [string] $Pptx,
  [Parameter(Mandatory = $true)]
  [string] $Report
)

Add-Type -AssemblyName System.IO.Compression.FileSystem

$resolvedPptx = (Resolve-Path -LiteralPath $Pptx).Path
$zip = [System.IO.Compression.ZipFile]::OpenRead($resolvedPptx)
try {
  $slideEntries = @($zip.Entries | Where-Object { $_.FullName -match '^ppt/slides/slide\d+\.xml$' })
  $mediaEntries = @($zip.Entries | Where-Object { $_.FullName -like 'ppt/media/*' })
  $zeroMedia = @($mediaEntries | Where-Object { $_.Length -eq 0 } | ForEach-Object { $_.FullName })
  $invalidPng = @()
  $placeholderSlides = @()
  $slideNumberSlides = @()

  foreach ($entry in $mediaEntries) {
    if ($entry.FullName.ToLower().EndsWith(".png") -and $entry.Length -gt 0) {
      $stream = $entry.Open()
      try {
        $header = New-Object byte[] 8
        [void] $stream.Read($header, 0, 8)
        $magic = @(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)
        for ($i = 0; $i -lt 8; $i++) {
          if ($header[$i] -ne $magic[$i]) {
            $invalidPng += $entry.FullName
            break
          }
        }
      } finally {
        $stream.Dispose()
      }
    }
  }

  foreach ($entry in $slideEntries) {
    $stream = $entry.Open()
    try {
      $reader = New-Object System.IO.StreamReader($stream)
      $xml = $reader.ReadToEnd()
      $reader.Dispose()
    } finally {
      $stream.Dispose()
    }
    if ($xml -match '\b(Slide Number|Click to add|Lorem ipsum|Replace with|TODO|TBD)\b') {
      $placeholderSlides += $entry.FullName
    }
    if ($xml -match '\btype="sldNum"|\bplaceholderType: "sldNum"|Slide Number') {
      $slideNumberSlides += $entry.FullName
    }
  }

  $reportObject = [ordered] @{
    pptx = $resolvedPptx
    slide_count = $slideEntries.Count
    media_count = $mediaEntries.Count
    media = @($mediaEntries | ForEach-Object { [ordered] @{ name = $_.FullName; length = $_.Length } })
    zero_byte_media = $zeroMedia
    invalid_png_media = $invalidPng
    placeholder_slides = $placeholderSlides
    slide_number_slides = $slideNumberSlides
    failures = @()
  }

  if ($slideEntries.Count -eq 0) { $reportObject.failures += "No slide XML parts found." }
  if ($zeroMedia.Count -gt 0) { $reportObject.failures += "Zero-byte media found." }
  if ($invalidPng.Count -gt 0) { $reportObject.failures += "Invalid PNG media found." }
  if ($placeholderSlides.Count -gt 0) { $reportObject.failures += "Placeholder/debug text found." }
  if ($slideNumberSlides.Count -gt 0) { $reportObject.failures += "Slide-number placeholders found." }

  $reportObject | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Report -Encoding UTF8
  if ($reportObject.failures.Count -gt 0) {
    $reportObject.failures -join "`n" | Write-Error
    exit 1
  }
  Write-Output $Report
} finally {
  $zip.Dispose()
}
