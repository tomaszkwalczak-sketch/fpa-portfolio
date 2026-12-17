<#
.SYNOPSIS
  Runs the TMSL commands of model_changes_24.py (--emit-tmsl) against the model of ONE open Power BI Desktop instance (ADOMD client),
  then calculates only the new calculated tables. No data refresh, no access to the source database.

.EXAMPLE
  python model_changes_24.py --emit-tmsl tmsl.json
  powershell -File apply_model_changes_24.ps1 -Port 52131 -Spec tmsl.json
#>
param(
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$Spec
)
$ErrorActionPreference = "Stop"
$dll = "C:\Program Files (x86)\Microsoft.NET\ADOMD.NET\170\Microsoft.AnalysisServices.AdomdClient.dll"
Add-Type -Path $dll
$cmds = Get-Content $Spec -Raw -Encoding UTF8 | ConvertFrom-Json
$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
$conn.Open()
$c0 = $conn.CreateCommand(); $c0.CommandText = "SELECT [CATALOG_NAME] FROM `$SYSTEM.DBSCHEMA_CATALOGS"
$r = $c0.ExecuteReader(); [void]$r.Read(); $db = $r.GetString(0); $r.Close()
Write-Host "database: $db"
$i = 0
foreach ($c in $cmds) {
    $i++
    $json = ($c | ConvertTo-Json -Depth 20 -Compress).Replace("__DB__", $db)
    $cmd = $conn.CreateCommand()
    $cmd.CommandTimeout = 120
    $cmd.CommandText = $json
    try { [void]$cmd.ExecuteNonQuery(); $first = ($c.PSObject.Properties | Select-Object -First 1).Name; Write-Host ("{0,3} ok   {1}" -f $i, $first) }
    catch { Write-Host ("{0,3} FAIL {1}" -f $i, $_.Exception.Message); Write-Host $json.Substring(0, [Math]::Min(300, $json.Length)); throw }
}
$conn.Close()
Write-Host "done"
