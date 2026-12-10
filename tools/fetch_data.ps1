param([switch]$Refresh)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$rawDir = Join-Path $repoRoot 'data/raw'
$manifestPath = Join-Path $rawDir 'manifest.json'
if ((Test-Path -LiteralPath $manifestPath) -and -not $Refresh) {
    throw 'A frozen snapshot already exists. Use -Refresh explicitly to replace it.'
}
New-Item -ItemType Directory -Force -Path $rawDir | Out-Null
$sources = @()
function Save-Snapshot($Url, $Name) {
    $target = Join-Path $rawDir $Name
    $temp = "$target.tmp"
    try {
        $response = Invoke-WebRequest -Uri $Url -TimeoutSec 45 -UseBasicParsing
        $content = $response.Content
        if ($content -is [byte[]]) { $content = [Text.Encoding]::UTF8.GetString($content) }
        $parsed = $content | ConvertFrom-Json
        [IO.File]::WriteAllText($temp, $content, [Text.UTF8Encoding]::new($false))
        Move-Item -LiteralPath $temp -Destination $target -Force
        $rowCount = @($parsed).Count
        if ($parsed.rounds) { $rowCount = $parsed.rounds.Count }
        return @{ path=$Name; url=$Url; sha256=(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLower(); rows=$rowCount; total=$response.Headers['X-Total-Count'] }
    } finally {
        if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
    }
}
$sources += Save-Snapshot 'https://casinodrop.com/tracker/lightningstorm-history.json' 'casinodrop-history.json'
# CasinoScores exposes a short rolling window. Do not interpret a large duration as a historical archive.
$outcomes = 'StormBonus,Fireball,MonsterMash,HotSpot,BatteryCharger,EvoLeaf'
$pageSize = 1000
for ($page = 0; $page -lt 8; $page++) {
    $url = "https://api-cs.casino.org/svc-evolution-game-events/api/lightningstorm?page=$page&size=$pageSize&sort=data.settledAt,desc&duration=72&wheelResults=$outcomes"
    $source = Save-Snapshot $url ('casinoscores-{0:d3}.json' -f $page)
    $sources += $source
    if ($source.rows -lt $pageSize) { break }
}
@{ fetched_at=[DateTimeOffset]::UtcNow.ToString('o'); sources=$sources; mirror_license='https://creativecommons.org/licenses/by/4.0/'; attribution='CasinoDrop (casinodrop.com), upstream CasinoScores; public round records, not Evolution internal probabilities.' } |
    ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding utf8
$sources | ForEach-Object { [pscustomobject]$_ } | Select-Object path,rows,total | Format-Table -AutoSize
