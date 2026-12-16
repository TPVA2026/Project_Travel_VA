$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$files = @(
  'backend/app/data/Hue/attractions/culture.json',
  'backend/app/data/Hue/attractions/nature.json',
  'backend/app/data/Hue/attractions/relaxation.json',
  'backend/app/data/Hue/attractions/sightseeing.json',
  'backend/app/data/Hue/restaurants.json'
)
$guesses = @{
  'ATTR_H_06' = @{
    hours = '08:00 - 17:00'
    note = 'Estimated daytime visitor window for demo planning. The village has no single confirmed public schedule; household activity varies.'
  }
  'ATTR_H_07' = @{
    hours = '08:00 - 17:00'
    note = 'Estimated daytime visitor window for demo planning. The school is active; visitor access and permission may restrict entry.'
  }
}

function Get-JsonObjectEnd([string]$Text, [int]$Start) {
  $depth = 0; $inString = $false; $escaped = $false
  for ($i = $Start; $i -lt $Text.Length; $i++) {
    $c = $Text[$i]
    if ($inString) {
      if ($escaped) { $escaped = $false }
      elseif ($c -eq '\') { $escaped = $true }
      elseif ($c -eq '"') { $inString = $false }
      continue
    }
    if ($c -eq '"') { $inString = $true; continue }
    if ($c -eq '{') { $depth++ }
    elseif ($c -eq '}') { $depth--; if ($depth -eq 0) { return $i } }
  }
  throw 'Could not find end of JSON object.'
}

foreach ($relative in $files) {
  $path = Join-Path $root $relative
  $text = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
  $newline = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
  $records = ConvertFrom-Json -InputObject $text

  foreach ($record in $records) {
    $id = [string]$record.id
    if ([string]::IsNullOrWhiteSpace([string]$record.openingHours)) {
      throw "Missing openingHours on $id in $relative"
    }
    $status = [string]$record.openingHoursEvidence.status
    $needsEvidence = [string]::IsNullOrWhiteSpace($status)
    $needsUnverified = $status -in @('ESTIMATED', 'SOURCE_REPORTED_UNVERIFIED') -and @($record.unverifiedFields) -notcontains 'openingHours'
    $needsGuess = $guesses.ContainsKey($id) -and [string]$record.openingHours -ne [string]$guesses[$id].hours
    if (-not $needsEvidence -and -not $needsUnverified -and -not $needsGuess) { continue }

    $isReported = $id -eq 'REST_H_07' -and [string]$record.openingHoursNote -match 'MIA.vn'
    if ($needsEvidence -and -not $isReported) { $needsUnverified = $true }
    if ($needsEvidence) {
      $status = if ($isReported) { 'SOURCE_REPORTED_UNVERIFIED' } else { 'ESTIMATED' }
      $method = if ($isReported) { 'secondary_listing_not_venue_confirmed' } else { 'demo_planning_estimate' }
      $note = if ($isReported) {
        [string]$record.openingHoursNote + ' This secondary listing has not been checked with the venue.'
      } else {
        'Planning-only estimate for demo; not verified with the venue. Confirm before relying on it for a real visit.'
      }
      if ($guesses.ContainsKey($id)) { $note = $guesses[$id].note }
      $evidenceJson = [ordered]@{
        status = $status
        checkedOn = '2026-12-16'
        method = $method
        note = $note
      } | ConvertTo-Json -Compress
    }

    $idMatch = [regex]::Match($text, '"id"\s*:\s*"' + [regex]::Escape($id) + '"')
    if (-not $idMatch.Success) { throw "Could not locate $id in $relative" }
    $start = $text.LastIndexOf('{', $idMatch.Index)
    $end = Get-JsonObjectEnd $text $start
    $block = $text.Substring($start, $end - $start + 1)

    if ($needsGuess) {
      foreach ($field in @('openingHours', 'openingHoursEn')) {
        $fieldMatch = [regex]::Match($block, '(?m)^([ \t]*"' + $field + '"\s*:\s*)"(?:\\.|[^"\\])*"')
        if ($fieldMatch.Success) {
          $valueJson = ConvertTo-Json -InputObject $guesses[$id].hours -Compress
          $block = $block.Substring(0, $fieldMatch.Index) + $fieldMatch.Groups[1].Value + $valueJson + $block.Substring($fieldMatch.Index + $fieldMatch.Length)
        }
      }
    }

    $recordIndent = [regex]::Match($block, '(?m)^([ \t]*)\{').Groups[1].Value
    $fieldIndent = $recordIndent + '  '
    $arrayMatch = [regex]::Match($block, '(?s)("unverifiedFields"\s*:\s*\[)(.*?)(\])')
    if ($arrayMatch.Success) {
      if ($needsUnverified) {
        $arrayItems = $arrayMatch.Groups[2].Value.TrimEnd()
        $newItems = if ([string]::IsNullOrWhiteSpace($arrayItems)) {
          $newline + $fieldIndent + '  "openingHours"' + $newline + $fieldIndent
        } else {
          $arrayItems + ',' + $newline + $fieldIndent + '  "openingHours"' + $newline + $fieldIndent
        }
        $block = $block.Substring(0, $arrayMatch.Groups[2].Index) + $newItems + $block.Substring($arrayMatch.Groups[2].Index + $arrayMatch.Groups[2].Length)
      }
    }

    $additions = @()
    if ($needsUnverified -and -not $arrayMatch.Success) {
      $additions += '"unverifiedFields": ["openingHours"]'
    }
    if ($needsEvidence) { $additions += '"openingHoursEvidence": ' + $evidenceJson }
    if ($additions.Count -gt 0) {
      $insert = $block.LastIndexOf('}')
      $beforeClose = $block.Substring(0, $insert).TrimEnd()
      $block = $beforeClose + ',' + $newline + $fieldIndent + ($additions -join (',' + $newline + $fieldIndent)) + $newline + $recordIndent + '}'
    }

    $text = $text.Substring(0, $start) + $block + $text.Substring($end + 1)
  }

  $null = ConvertFrom-Json -InputObject $text
  [IO.File]::WriteAllText($path, $text, [Text.UTF8Encoding]::new($false))
}

Write-Output 'Added explicit estimate/source status and runtime unverified flags to Hue opening hours.'
