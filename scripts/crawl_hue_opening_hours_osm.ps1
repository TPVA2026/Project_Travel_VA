param(
  [string]$OutputCsv = "reports/hue_osm_opening_hours_review.csv"
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$paths = @(
  'backend/app/data/Hue/attractions/culture.json',
  'backend/app/data/Hue/attractions/nature.json',
  'backend/app/data/Hue/attractions/relaxation.json',
  'backend/app/data/Hue/attractions/sightseeing.json',
  'backend/app/data/Hue/restaurants.json'
)
$places = @()
foreach ($relative in $paths) {
  $file = Join-Path $root $relative
  $records = Get-Content -Raw -LiteralPath $file | ConvertFrom-Json
  foreach ($place in $records) {
    if ($null -ne $place.latitude -and $null -ne $place.longitude) {
      $places += [pscustomobject]@{
        Id = [string]$place.id; Name = [string]$place.name
        Lat = [double]$place.latitude; Lon = [double]$place.longitude
        File = $relative; CurrentHours = [string]$place.openingHours
      }
    }
  }
}

# OSM data license and attribution: https://www.openstreetmap.org/copyright
$query = '[out:json][timeout:180];(nwr(16.00,107.00,16.75,108.20)["opening_hours"];);out center tags;'
$response = $null
$lastError = $null
foreach ($endpoint in @('https://overpass.kumi.systems/api/interpreter', 'https://overpass-api.de/api/interpreter')) {
  try {
    $response = Invoke-RestMethod -Method Post -Uri $endpoint `
      -ContentType 'application/x-www-form-urlencoded; charset=UTF-8' `
      -Body @{ data = $query } -Headers @{ 'User-Agent' = 'TravelVA-Hue-OpeningHoursResearch/1.0 (educational project)' } `
      -TimeoutSec 240
    break
  } catch {
    $lastError = $_
    Start-Sleep -Seconds 4
  }
}
if ($null -eq $response) { throw $lastError }
$elements = @($response.elements)

function Normalize-Name([string]$value) {
  $normalized = $value.Normalize([Text.NormalizationForm]::FormD)
  $builder = [Text.StringBuilder]::new()
  foreach ($character in $normalized.ToCharArray()) {
    if ([Globalization.CharUnicodeInfo]::GetUnicodeCategory($character) -ne [Globalization.UnicodeCategory]::NonSpacingMark) {
      [void]$builder.Append($character)
    }
  }
  return (($builder.ToString().ToLowerInvariant() -replace '[đ]', 'd') -replace '[^a-z0-9]', '')
}
function Distance-Meters($aLat, $aLon, $bLat, $bLon) {
  $rad = [Math]::PI / 180
  $dLat = ($bLat - $aLat) * $rad; $dLon = ($bLon - $aLon) * $rad
  $x = [Math]::Sin($dLat/2)*[Math]::Sin($dLat/2) + [Math]::Cos($aLat*$rad)*[Math]::Cos($bLat*$rad)*[Math]::Sin($dLon/2)*[Math]::Sin($dLon/2)
  return 6371000 * 2 * [Math]::Atan2([Math]::Sqrt($x), [Math]::Sqrt(1-$x))
}

$candidates = foreach ($element in $elements) {
  $lat = if ($null -ne $element.lat) { [double]$element.lat } else { [double]$element.center.lat }
  $lon = if ($null -ne $element.lon) { [double]$element.lon } else { [double]$element.center.lon }
  $tags = $element.tags
  $names = @($tags.name, $tags.'name:vi', $tags.'name:en', $tags.alt_name, $tags.official_name) | Where-Object { $_ }
  [pscustomobject]@{ Type=$element.type; OSMId=$element.id; Lat=$lat; Lon=$lon; Hours=[string]$tags.opening_hours; Names=$names; Url="https://www.openstreetmap.org/$($element.type)/$($element.id)" }
}

$results = foreach ($place in $places) {
  $normalizedNames = @($place.Name | ForEach-Object { Normalize-Name $_ })
  $matches = foreach ($candidate in $candidates) {
    $distance = Distance-Meters $place.Lat $place.Lon $candidate.Lat $candidate.Lon
    $exactName = @($candidate.Names | Where-Object { $normalizedNames -contains (Normalize-Name $_) }).Count -gt 0
    if ($distance -le 200 -and $exactName) {
      [pscustomobject]@{ Candidate=$candidate; Distance=[Math]::Round($distance,1) }
    }
  }
  $ordered = @($matches | Sort-Object Distance)
  if ($ordered.Count) {
    $best = $ordered[0]
    $simple = $best.Candidate.Hours -match '^(24/7|(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH,?\s*)*\s*\d{1,2}:\d{2}-\d{1,2}:\d{2}(?:;\s*\d{1,2}:\d{2}-\d{1,2}:\d{2})*)$'
    [pscustomobject]@{
      placeId=$place.Id; name=$place.Name; file=$place.File; currentHours=$place.CurrentHours
      matchedNames=($best.Candidate.Names -join ' | '); osmHours=$best.Candidate.Hours
      distanceMeters=$best.Distance; osmUrl=$best.Candidate.Url
      matchCount=$ordered.Count; decision=if($ordered.Count -eq 1 -and $best.Distance -le 100 -and $simple){'HIGH_CONFIDENCE_SIMPLE'}elseif($ordered.Count -gt 1){'AMBIGUOUS'}else{'REVIEW'}
      attribution='© OpenStreetMap contributors (ODbL)'
    }
  } else {
    [pscustomobject]@{
      placeId=$place.Id; name=$place.Name; file=$place.File; currentHours=$place.CurrentHours
      matchedNames=''; osmHours=''; distanceMeters=''; osmUrl=''; matchCount=0
      decision='NO_OSM_MATCH'; attribution='© OpenStreetMap contributors (ODbL)'
    }
  }
}
$outputPath = Join-Path $root $OutputCsv
New-Item -ItemType Directory -Force -Path (Split-Path $outputPath) | Out-Null
$results | Export-Csv -NoTypeInformation -Encoding utf8 -LiteralPath $outputPath
Write-Output "Places in project: $($places.Count)"
Write-Output "OSM elements with opening_hours: $($elements.Count)"
Write-Output "Places listed in report: $(@($results).Count)"
Write-Output "Places matched to OSM: $(@($results | Where-Object { $_.matchCount -gt 0 }).Count)"
Write-Output "High-confidence simple hours: $(@($results | Where-Object decision -eq 'HIGH_CONFIDENCE_SIMPLE').Count)"
Write-Output "Review/ambiguous matches: $(@($results | Where-Object { $_.decision -in @('REVIEW','AMBIGUOUS') }).Count)"
Write-Output "No OSM match: $(@($results | Where-Object decision -eq 'NO_OSM_MATCH').Count)"
Write-Output "CSV: $OutputCsv"
