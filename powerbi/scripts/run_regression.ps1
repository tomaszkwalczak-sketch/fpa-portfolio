<#
.SYNOPSIS
  Runs the regression DAX queries against ONE open Power BI Desktop model and writes the results to a JSON file.

.DESCRIPTION
  Read-only: it only sends DAX queries (EVALUATE) and never saves or changes the model.
  - tests/queries/*.dax        curated queries (key measures by year, quarter, month, region, product, segment, scenario)
  - tests/measure_list.json    every measure of the model, evaluated in each context of tests/sweep_contexts.json
  Numbers are written with full precision (round-trip format), so the comparison is exact.

.EXAMPLE
  .\run_regression.ps1 -Port 64011 -Out ..\tests\baseline_legacy.json -WriteMeasureList
  .\run_regression.ps1 -Port 52345 -Out ..\tests\baseline_new_nosamples.json

  Find the port with the modeling tools (ListLocalInstances) or in the task manager (msmdsrv.exe -> network connections).
#>
param(
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$Out,
    [string]$TestsDir = (Join-Path $PSScriptRoot "..\tests"),
    [switch]$WriteMeasureList,
    [int]$ChunkSize = 20,
    [int]$TimeoutSeconds = 300
)

$ErrorActionPreference = "Stop"
[System.Threading.Thread]::CurrentThread.CurrentCulture = [System.Globalization.CultureInfo]::InvariantCulture
$inv = [System.Globalization.CultureInfo]::InvariantCulture

$dll = "C:\Program Files (x86)\Microsoft.NET\ADOMD.NET\170\Microsoft.AnalysisServices.AdomdClient.dll"
if (-not (Test-Path $dll)) { throw "ADOMD client not found at $dll" }
Add-Type -Path $dll

$conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$Port")
$conn.Open()

function Invoke-Dax([string]$query) {
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = $query
    $cmd.CommandTimeout = $TimeoutSeconds
    $reader = $cmd.ExecuteReader()
    $cols = @(); for ($i = 0; $i -lt $reader.FieldCount; $i++) { $cols += $reader.GetName($i) }
    $rows = New-Object System.Collections.ArrayList
    while ($reader.Read()) {
        $r = New-Object object[] $reader.FieldCount
        for ($i = 0; $i -lt $reader.FieldCount; $i++) { $v = $reader.GetValue($i); if ($v -is [System.DBNull]) { $v = $null }; $r[$i] = $v }
        [void]$rows.Add($r)
    }
    $reader.Close()
    return @{ columns = $cols; rows = $rows }
}

function ConvertTo-JsonValue($v) {
    if ($null -eq $v) { return "null" }
    if ($v -is [double]) { if ([double]::IsNaN($v) -or [double]::IsInfinity($v)) { return "null" }; return $v.ToString("R", $inv) }
    if ($v -is [decimal]) { return $v.ToString($inv) }
    if ($v -is [int] -or $v -is [long] -or $v -is [int16] -or $v -is [byte]) { return ([long]$v).ToString($inv) }
    if ($v -is [bool]) { if ($v) { return "true" } else { return "false" } }
    if ($v -is [datetime]) { return '"' + $v.ToString("yyyy-MM-ddTHH:mm:ss", $inv) + '"' }
    $s = [string]$v
    $s = $s.Replace('\', '\\').Replace('"', '\"').Replace("`r", '\r').Replace("`n", '\n').Replace("`t", '\t')
    return '"' + $s + '"'
}

function ConvertTo-JsonString([string]$s) { return ConvertTo-JsonValue $s }

# ---- what are we connected to (so a result file says where it came from)
$meta = @{}
$meta.port = $Port
$meta.ran_at = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss", $inv)
$parts = Invoke-Dax "EVALUATE SELECTCOLUMNS(INFO.PARTITIONS(), ""Name"", [Name], ""Q"", [QueryDefinition])"
$schemas = @{}
foreach ($r in $parts.rows) { if ($r[1] -match 'Schema = "(\w+)"') { $schemas[$Matches[1]] = 1 } }
$meta.partition_schemas = ($schemas.Keys | Sort-Object) -join ","
$cult = Invoke-Dax "EVALUATE SELECTCOLUMNS(INFO.CULTURES(), ""Name"", [Name])"
$meta.culture = ($cult.rows | ForEach-Object { $_[0] }) -join ","

# ---- measure list
$listPath = Join-Path $TestsDir "measure_list.json"
if ($WriteMeasureList) {
    $ml = Invoke-Dax "EVALUATE SELECTCOLUMNS(INFO.VIEW.MEASURES(), ""Table"", [Table], ""Name"", [Name])"
    $sorted = $ml.rows | Sort-Object { $_[0] }, { $_[1] }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append("[`n")
    $first = $true
    foreach ($r in $sorted) {
        if (-not $first) { [void]$sb.Append(",`n") }
        $first = $false
        [void]$sb.Append('  {"table": ' + (ConvertTo-JsonString $r[0]) + ', "name": ' + (ConvertTo-JsonString $r[1]) + '}')
    }
    [void]$sb.Append("`n]`n")
    [System.IO.File]::WriteAllText($listPath, $sb.ToString(), (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "measure_list.json written: $($ml.rows.Count) measures"
}
$measures = Get-Content $listPath -Raw -Encoding UTF8 | ConvertFrom-Json
$contexts = (Get-Content (Join-Path $TestsDir "sweep_contexts.json") -Raw -Encoding UTF8 | ConvertFrom-Json).contexts

$sbOut = New-Object System.Text.StringBuilder
[void]$sbOut.Append("{`n""meta"": {")
$mf = $true
foreach ($k in ($meta.Keys | Sort-Object)) { if (-not $mf) { [void]$sbOut.Append(", ") }; $mf = $false; [void]$sbOut.Append((ConvertTo-JsonString $k) + ": " + (ConvertTo-JsonValue $meta[$k])) }
[void]$sbOut.Append("},`n""curated"": {`n")

# ---- curated queries
$files = Get-ChildItem (Join-Path $TestsDir "queries") -Filter "*.dax" | Sort-Object Name
$first = $true
$errors = New-Object System.Collections.ArrayList
$timer = [System.Diagnostics.Stopwatch]::StartNew()
foreach ($f in $files) {
    $text = Get-Content $f.FullName -Raw -Encoding UTF8
    $keys = 1; if ($text -match '//\s*keys:\s*(\d+)') { $keys = [int]$Matches[1] }
    $t0 = $timer.Elapsed.TotalSeconds
    try { $res = Invoke-Dax $text } catch { [void]$errors.Add("$($f.BaseName): $($_.Exception.Message)"); Write-Host "ERROR $($f.BaseName): $($_.Exception.Message)"; continue }
    if (-not $first) { [void]$sbOut.Append(",`n") }; $first = $false
    [void]$sbOut.Append("  " + (ConvertTo-JsonString $f.BaseName) + ": {""keys"": $keys, ""columns"": [" + (($res.columns | ForEach-Object { ConvertTo-JsonString $_ }) -join ", ") + "], ""rows"": [`n")
    $rf = $true
    foreach ($r in $res.rows) {
        if (-not $rf) { [void]$sbOut.Append(",`n") }; $rf = $false
        [void]$sbOut.Append("    [" + (($r | ForEach-Object { ConvertTo-JsonValue $_ }) -join ", ") + "]")
    }
    [void]$sbOut.Append("`n  ]}")
    Write-Host ("{0,-32} {1,5} rows  {2,6:N1}s" -f $f.BaseName, $res.rows.Count, ($timer.Elapsed.TotalSeconds - $t0))
}
[void]$sbOut.Append("`n},`n""sweep"": {`n")

# ---- sweep: every measure in every context
function Get-MeasureRef([string]$name) { return "[" + $name.Replace("]", "]]") + "]" }
$ctxFirst = $true
foreach ($ctxProp in $contexts.PSObject.Properties) {
    $ctxName = $ctxProp.Name; $filter = [string]$ctxProp.Value
    $t0 = $timer.Elapsed.TotalSeconds
    $values = [ordered]@{}
    for ($start = 0; $start -lt $measures.Count; $start += $ChunkSize) {
        $chunk = @($measures[$start..([Math]::Min($start + $ChunkSize, $measures.Count) - 1)])
        $row = for ($i = 0; $i -lt $chunk.Count; $i++) { """c$i"", " + (Get-MeasureRef $chunk[$i].name) }
        $rowQ = "ROW(" + ($row -join ", ") + ")"
        $query = if ($filter) { "EVALUATE CALCULATETABLE($rowQ, $filter)" } else { "EVALUATE $rowQ" }
        try {
            $res = Invoke-Dax $query
            for ($i = 0; $i -lt $chunk.Count; $i++) { $values[$chunk[$i].name] = $res.rows[0][$i] }
        } catch {
            foreach ($m in $chunk) {
                $q1 = "ROW(""c0"", " + (Get-MeasureRef $m.name) + ")"
                $query1 = if ($filter) { "EVALUATE CALCULATETABLE($q1, $filter)" } else { "EVALUATE $q1" }
                try { $res1 = Invoke-Dax $query1; $values[$m.name] = $res1.rows[0][0] }
                catch { $values[$m.name] = "#ERROR"; [void]$errors.Add("sweep/$ctxName/$($m.name): $($_.Exception.Message)") }
            }
        }
    }
    if (-not $ctxFirst) { [void]$sbOut.Append(",`n") }; $ctxFirst = $false
    [void]$sbOut.Append("  " + (ConvertTo-JsonString $ctxName) + ": {`n")
    $vf = $true
    foreach ($k in $values.Keys) {
        if (-not $vf) { [void]$sbOut.Append(",`n") }; $vf = $false
        [void]$sbOut.Append("    " + (ConvertTo-JsonString $k) + ": " + (ConvertTo-JsonValue $values[$k]))
    }
    [void]$sbOut.Append("`n  }")
    Write-Host ("sweep {0,-18} {1,4} measures  {2,6:N1}s" -f $ctxName, $values.Count, ($timer.Elapsed.TotalSeconds - $t0))
}
[void]$sbOut.Append("`n},`n""errors"": [" + (($errors | ForEach-Object { ConvertTo-JsonString $_ }) -join ", ") + "]`n}`n")
[System.IO.File]::WriteAllText((Resolve-Path -LiteralPath (Split-Path $Out -Parent)).Path + "\" + (Split-Path $Out -Leaf), $sbOut.ToString(), (New-Object System.Text.UTF8Encoding($false)))
$conn.Close()
Write-Host ("done in {0:N0}s, {1} errors -> {2}" -f $timer.Elapsed.TotalSeconds, $errors.Count, $Out)
