<#
.SYNOPSIS
  Runs a list of DAX queries against ONE open Power BI Desktop model (ADOMD client) and writes every result to a JSON file.
  Read-only: only EVALUATE queries are sent.

.DESCRIPTION
  -In   JSON file: [ { "id": "name", "dax": "EVALUATE ..." }, ... ]
  -Out  JSON file: { "name": { "ok": true, "rows": [ ["value", ...], ... ] } | { "ok": false, "error": "..." } }
  Numbers are written with the round-trip format and the invariant culture, so the comparison with SQL is exact.

.EXAMPLE
  powershell -File run_dax.ps1 -Port 52131 -In queries.json -Out results.json
#>
param(
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$In,
    [Parameter(Mandatory = $true)][string]$Out,
    [int]$TimeoutSeconds = 120
)
$ErrorActionPreference = "Stop"
[System.Threading.Thread]::CurrentThread.CurrentCulture = [System.Globalization.CultureInfo]::InvariantCulture
$inv = [System.Globalization.CultureInfo]::InvariantCulture
Add-Type -Path "C:\Program Files (x86)\Microsoft.NET\ADOMD.NET\170\Microsoft.AnalysisServices.AdomdClient.dll"
$queries = Get-Content $In -Raw -Encoding UTF8 | ConvertFrom-Json
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
$conn.Open()
$result = [ordered]@{}
foreach ($q in $queries) {
    try {
        $cmd = $conn.CreateCommand()
        $cmd.CommandTimeout = $TimeoutSeconds
        $cmd.CommandText = $q.dax
        $r = $cmd.ExecuteReader()
        $rows = New-Object System.Collections.ArrayList
        while ($r.Read()) {
            $vals = New-Object System.Collections.ArrayList
            for ($i = 0; $i -lt $r.FieldCount; $i++) {
                $v = $r.GetValue($i)
                if ($v -is [DBNull] -or $null -eq $v) { [void]$vals.Add($null) }
                elseif ($v -is [double]) { [void]$vals.Add($v.ToString("R", $inv)) }
                elseif ($v -is [decimal]) { [void]$vals.Add($v.ToString($inv)) }
                else { [void]$vals.Add([string]$v) }
            }
            [void]$rows.Add($vals)
        }
        $r.Close()
        $result[$q.id] = [ordered]@{ ok = $true; rows = $rows }
    }
    catch { $result[$q.id] = [ordered]@{ ok = $false; error = $_.Exception.Message } }
}
$conn.Close()
($result | ConvertTo-Json -Depth 8) | Set-Content -Path $Out -Encoding UTF8
Write-Host "ran $($queries.Count) queries -> $Out"
