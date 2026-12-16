$ErrorActionPreference = 'Stop'
$file = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..')).Path 'backend/app/data/Hue/attractions/culture.json'
$text = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8)
$sourceUrl = 'https://phongdien.hue.gov.vn/Portals/0/Uploads/00.00.H57/Nam2026/Thang4/Thong_tin_ve_tham_quan.pdf#page=5'
$newSource = [ordered]@{
  url = $sourceUrl
  publisher = 'Hue World Heritage; posted by Phong Dien District Portal'
  accessedOn = '2026-12-16'
  fields = @('openingHours', 'openingHoursBySeason')
  notes = 'Official visitor-hours notice effective 2026-01-04. Summer (Mar 16-Oct 15): ticket counter 06:30-17:30, site entry closes 18:00. Winter (Oct 16-Mar 15): ticket counter 07:00-17:00, site entry closes 17:30. Applied to this Hue World Heritage managed monument.'
}
$updates = @{
  'ATTR_H_01' = @{ name='Tomb of Khai Dinh'; default='07:00 - 17:30' }
  'ATTR_H_02' = @{ name='An Dinh Palace'; default='07:00 - 17:30' }
  'ATTR_H_03' = @{ name='Hue Imperial City'; default='07:00 - 17:30' }
}
foreach ($id in $updates.Keys) {
  $match = [regex]::Match($text, '"id"\s*:\s*"' + [regex]::Escape($id) + '"')
  if (-not $match.Success) { throw "Could not find $id" }
  $start = $text.LastIndexOf('{', $match.Index)
  $depth = 0; $inString = $false; $escaped = $false; $end = -1
  for ($i=$start; $i -lt $text.Length; $i++) {
    $c = $text[$i]
    if ($inString) {
      if ($escaped) { $escaped=$false }
      elseif ($c -eq '\') { $escaped=$true }
      elseif ($c -eq '"') { $inString=$false }
      continue
    }
    if ($c -eq '"') { $inString=$true; continue }
    if ($c -eq '{') { $depth++ }
    elseif ($c -eq '}') { $depth--; if ($depth -eq 0) { $end=$i; break } }
  }
  if ($end -lt $start) { throw "Could not find end of $id object" }
  $record = $text.Substring($start, $end-$start+1) | ConvertFrom-Json
  if ($record.name -ne $updates[$id].name) { throw "Unexpected record name for ${id}: $($record.name)" }
  $record.openingHours = $updates[$id].default
  $record.openingHoursEn = $updates[$id].default
  $record.openingHoursBySeason = [pscustomobject][ordered]@{
    summer = [pscustomobject][ordered]@{ from='03-16'; to='10-15'; hours='06:30 - 18:00'; ticketSalesHours='06:30 - 17:30' }
    winter = [pscustomobject][ordered]@{ from='10-16'; to='03-15'; hours='07:00 - 17:30'; ticketSalesHours='07:00 - 17:00' }
  }
  $record.openingHoursNote = 'Default openingHours is the winter schedule. Apply openingHoursBySeason for the visit date; source distinguishes ticket sales from site closing.'
  $evidence = [pscustomobject][ordered]@{
    status='VERIFIED'; sourceUrl=$sourceUrl; checkedOn='2026-12-16'
    method='official_hue_world_heritage_visiting_hours_notice'
    note='Official public notice effective 2026-01-04; seasonal hours transcribed from the visitor-hours section. The source separates ticket counter closing from monument access closing.'
  }
  $record | Add-Member -NotePropertyName openingHoursEvidence -NotePropertyValue $evidence -Force
  $sources = @($record.sources)
  if (-not ($sources | Where-Object { $_.url -eq $sourceUrl })) { $sources += [pscustomobject]$newSource }
  $record.sources = $sources
  $replacement = $record | ConvertTo-Json -Depth 100
  $text = $text.Substring(0,$start) + $replacement + $text.Substring($end+1)
}
$null = $text | ConvertFrom-Json
[IO.File]::WriteAllText($file, $text, [Text.UTF8Encoding]::new($false))
Write-Output 'Updated official seasonal hours and evidence for ATTR_H_01, ATTR_H_02, ATTR_H_03.'
