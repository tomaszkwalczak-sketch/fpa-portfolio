<#
.SYNOPSIS
  After "Publish" in Power BI Desktop: point the service copy of the semantic model at Azure SQL and refresh it.

.DESCRIPTION
  The committed model reads localhost (local development keeps working). Publishing from Desktop sends those values, and a
  republish resets the service parameters to them. This script sets the semantic model parameters Server and Database in the
  service, then starts a refresh and waits for it (5 minutes at most). Nothing personal is stored in this file: the workspace
  and the model are found by name at run time, the server name is read from your Azure login, and the Power BI sign-in token is
  never printed or saved by this script.

  Power BI sign-in: the Azure subscription of this project may belong to a different account than the Power BI Pro licence.
  So the script keeps its own Azure CLI profile for Power BI (folder .azure-powerbi in your home folder) and signs in there once
  (`az login --allow-no-subscriptions`, a browser window opens). Use -UseDefaultAzLogin when your normal `az login` is the
  Power BI account. No modules are installed: it uses `az` and the Power BI REST API only.

  Run from PowerShell, any folder:
    powershell -File powerbi\scripts\post_publish.ps1 -NoRefresh        # first time: set Server and Database only
    (service: Settings > Data source credentials: Basic, pbi_reader, see docs\DEPLOYMENT.md section 11)
    powershell -File powerbi\scripts\post_publish.ps1                   # set Server and Database, refresh, wait
    powershell -File powerbi\scripts\post_publish.ps1 -Status           # show parameters, schedule and refresh history
    powershell -File powerbi\scripts\post_publish.ps1 -Verify           # read-only: the published model equals Azure SQL (PASS/FAIL)

  -Verify runs a few DAX queries on the published model (Power BI REST API, executeQueries) and the same questions in SQL on the
  Azure database (sign-in of your normal az login, no password), and compares them: as-of month, row counts and the amount total of
  the main tables. Exit code 0 = all equal. It changes nothing. Run it after post_publish.ps1 (and any time you doubt the service).

  Note: on shared capacity (Power BI Pro) refreshes started through the REST API are limited to 8 a day.
#>
[CmdletBinding()]
param(
  [string]$WorkspaceName = 'FP&A Portfolio',
  [string]$ModelName = 'FinancialAnalysis',
  [string]$Server = '',
  [string]$Database = 'FinanceHub',
  [string]$ResourceGroup = 'rg-fpa-portfolio',
  [switch]$NoRefresh,
  [switch]$Status,
  [switch]$Verify,
  [switch]$UseDefaultAzLogin,
  [int]$WaitMinutes = 5
)
$ErrorActionPreference = 'Stop'
$api = 'https://api.powerbi.com/v1.0/myorg'

function Get-AzCli {
  $cmd = Get-Command az -ErrorAction SilentlyContinue
  if (-not $cmd) { throw 'Azure CLI (az) not found. Install it and run az login.' }
  return $cmd.Source
}

# Runs az and returns its standard output as one string ('' when az fails). Windows PowerShell 5.1 turns a native command's
# error output into a terminating error while $ErrorActionPreference is 'Stop', so it is relaxed for the call.
function Invoke-Az {
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $out = & (Get-AzCli) @args 2>$null
    if ($null -eq $out) { return '' }
    return (($out | ForEach-Object { "$_" }) -join "`n").Trim()
  } finally { $ErrorActionPreference = $previous }
}

# The server name comes from the normal Azure login (the subscription account), not from the Power BI account.
if (-not $Server -and -not $Status) {
  $Server = Invoke-Az sql server list --resource-group $ResourceGroup --query '[0].fullyQualifiedDomainName' --output tsv
  if (-not $Server) { throw "Could not read the SQL server name from your Azure login. Pass -Server <name>.database.windows.net." }
}

$originalAzConfigDir = $env:AZURE_CONFIG_DIR
if (-not $UseDefaultAzLogin) { $env:AZURE_CONFIG_DIR = Join-Path $HOME '.azure-powerbi' }

function Get-PbiToken {
  $resource = 'https://analysis.windows.net/powerbi/api'
  $token = Invoke-Az account get-access-token --resource $resource --query accessToken --output tsv
  if (-not $token) {
    if ($UseDefaultAzLogin) { throw 'No Power BI token from your az login. Run az login with the Power BI account.' }
    Write-Host 'Signing in to Power BI (a browser window opens; use the work account that has Power BI Pro)...'
    Invoke-Az login --allow-no-subscriptions --only-show-errors | Out-Null
    $token = Invoke-Az account get-access-token --resource $resource --query accessToken --output tsv
  }
  if (-not $token) { throw 'Could not get a Power BI token. Check that the sign-in finished in the browser.' }
  return $token
}

$token = Get-PbiToken
$headers = @{ Authorization = "Bearer $token"; 'Content-Type' = 'application/json' }

function Invoke-Pbi([string]$Method, [string]$Path, $Body = $null) {
  try {
    if ($null -ne $Body) {
      return Invoke-RestMethod -Method $Method -Uri "$api$Path" -Headers $headers -Body ($Body | ConvertTo-Json -Depth 6) -UseBasicParsing
    }
    return Invoke-RestMethod -Method $Method -Uri "$api$Path" -Headers $headers -UseBasicParsing
  } catch {
    $detail = ''
    if ($_.ErrorDetails -and $_.ErrorDetails.Message) { $detail = $_.ErrorDetails.Message }
    elseif ($_.Exception.Response) {
      try { $detail = (New-Object IO.StreamReader($_.Exception.Response.GetResponseStream())).ReadToEnd() } catch { $detail = '' }
    }
    throw "Power BI REST $Method $Path failed: $($_.Exception.Message) $detail"
  }
}

# ---- find the workspace and the model by name --------------------------------------------------------------------------
$group = (Invoke-Pbi 'GET' '/groups').value | Where-Object { $_.name -eq $WorkspaceName } | Select-Object -First 1
if (-not $group) { throw "Workspace '$WorkspaceName' not found for this account. Create it in the service and publish from Desktop first." }
$dataset = (Invoke-Pbi 'GET' "/groups/$($group.id)/datasets").value | Where-Object { $_.name -eq $ModelName } | Select-Object -First 1
if (-not $dataset) { throw "Semantic model '$ModelName' not found in '$WorkspaceName'. Publish from Desktop first." }
$base = "/groups/$($group.id)/datasets/$($dataset.id)"

function Show-Status {
  Write-Host "`nParameters in the service:"
  (Invoke-Pbi 'GET' "$base/parameters").value | ForEach-Object { Write-Host ("  {0} = {1}" -f $_.name, $_.currentValue) }
  try {
    $s = (Invoke-Pbi 'GET' "$base/refreshSchedule")
    Write-Host ("`nSchedule: enabled={0}, time zone={1}, notify={2}" -f $s.enabled, $s.localTimeZoneId, $s.notifyOption)
    Write-Host ("  days:  {0}" -f ($s.days -join ', '))
    Write-Host ("  times: {0}" -f ($s.times -join ', '))
  } catch { Write-Host "`nSchedule: not readable ($($_.Exception.Message))" }
  Write-Host "`nLast refreshes (newest first):"
  (Invoke-Pbi 'GET' "$base/refreshes?`$top=12").value | ForEach-Object {
    $err = ''
    if ($_.serviceExceptionJson) { $err = '  ' + ($_.serviceExceptionJson.Substring(0, [Math]::Min(160, $_.serviceExceptionJson.Length))) }
    Write-Host ("  {0,-10} {1,-10} {2} -> {3}{4}" -f $_.refreshType, $_.status, $_.startTime, $_.endTime, $err)
  }
}

function Invoke-Dax([string]$Query) {
  $result = Invoke-Pbi 'POST' "$base/executeQueries" @{
    queries = @(@{ query = $Query })
    serializerSettings = @{ includeNulls = $true }
  }
  $row = $result.results[0].tables[0].rows[0]
  return $row.'[v]'
}

# Azure SQL token from the NORMAL az login (the subscription account), not from the Power BI profile.
function Get-SqlToken {
  $current = $env:AZURE_CONFIG_DIR
  if ($originalAzConfigDir) { $env:AZURE_CONFIG_DIR = $originalAzConfigDir } else { Remove-Item Env:\AZURE_CONFIG_DIR -ErrorAction SilentlyContinue }
  try { return (Invoke-Az account get-access-token --resource 'https://database.windows.net/' --query accessToken --output tsv) }
  finally { if ($current) { $env:AZURE_CONFIG_DIR = $current } }
}

function Invoke-SqlScalar([string]$SqlToken, [string]$Query) {
  $connection = New-Object System.Data.SqlClient.SqlConnection("Server=tcp:$Server,1433;Database=$Database;Encrypt=True;Connection Timeout=60")
  $connection.AccessToken = $SqlToken
  $connection.Open()
  try {
    $command = $connection.CreateCommand()
    $command.CommandText = $Query
    $command.CommandTimeout = 120
    return $command.ExecuteScalar()
  } finally { $connection.Close() }
}

function Show-Verify {
  $sqlToken = Get-SqlToken
  if (-not $sqlToken) { throw 'No Azure SQL token from your az login. Run az login (the subscription account) first.' }
  $script:failures = 0
  function Test-Pair([string]$Name, [string]$Dax, [string]$Sql, [double]$Tolerance = 0, [switch]$Text) {
    $d = Invoke-Dax $Dax
    $s = Invoke-SqlScalar $sqlToken $Sql
    if ($Text) { $ok = ("$d" -ceq "$s") } else { $ok = ([math]::Abs([double]$d - [double]$s) -le $Tolerance) }
    if (-not $ok) { $script:failures++ }
    Write-Host ("  {0}  {1,-34} service: {2,-16} Azure SQL: {3}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $Name, $d, $s)
  }

  Write-Host "`nPublished model vs Azure SQL (read-only):"
  $params = @{}
  (Invoke-Pbi 'GET' "$base/parameters").value | ForEach-Object { $params[$_.name] = $_.currentValue }
  $paramsOk = ($params['Server'] -eq $Server -and $params['Database'] -eq $Database)
  if (-not $paramsOk) { $script:failures++ }
  Write-Host ("  {0}  {1,-34} service: {2} / {3}" -f $(if ($paramsOk) { 'PASS' } else { 'FAIL' }), 'Parameters point at Azure', $params['Server'], $params['Database'])

  Test-Pair 'As-of month' 'EVALUATE ROW("v", [Actuals Through])' `
    "SELECT TOP (1) YearMonth FROM rpt.[Date] WHERE [Date] = (SELECT MAX([Date]) FROM rpt.[Date] WHERE PeriodType = 'Actual')" -Text
  Test-Pair 'Rows: Financials' 'EVALUATE ROW("v", COUNTROWS(''Financials''))' 'SELECT COUNT_BIG(*) FROM rpt.Financials'
  Test-Pair 'Amount total: Financials' 'EVALUATE ROW("v", SUM(''Financials''[Amount]))' 'SELECT SUM(CAST(Amount AS float)) FROM rpt.Financials' 1
  Test-Pair 'Rows: Recurring Revenue' 'EVALUATE ROW("v", COUNTROWS(''Recurring Revenue''))' 'SELECT COUNT_BIG(*) FROM rpt.RecurringRevenue'
  Test-Pair 'Rows: Date' 'EVALUATE ROW("v", COUNTROWS(''Date''))' 'SELECT COUNT_BIG(*) FROM rpt.[Date]'
  Test-Pair 'Rows: AP Invoice' 'EVALUATE ROW("v", COUNTROWS(''AP Invoice''))' 'SELECT COUNT_BIG(*) FROM rpt.ApInvoice'

  $last = (Invoke-Pbi 'GET' "$base/refreshes?`$top=1").value | Select-Object -First 1
  Write-Host ("  last refresh: {0} {1} {2}" -f $last.refreshType, $last.status, $last.endTime)
  Write-Host ("`nRESULT: {0}" -f $(if ($script:failures -eq 0) { 'PASS' } else { "FAIL ($($script:failures) difference(s))" }))
  if ($script:failures -gt 0) { exit 1 }
}

if ($Verify) { Show-Verify; return }
if ($Status) { Show-Status; return }

# ---- set the parameters ------------------------------------------------------------------------------------------------
Write-Host "Setting parameters Server and Database on '$ModelName'..."
Invoke-Pbi 'POST' "$base/Default.UpdateParameters" @{
  updateDetails = @(
    @{ name = 'Server'; newValue = $Server },
    @{ name = 'Database'; newValue = $Database }
  )
} | Out-Null
Write-Host 'Parameters set.'

if ($NoRefresh) {
  Write-Host 'No refresh started (-NoRefresh). Enter the credentials in the service, then run this script again without -NoRefresh.'
  return
}

# ---- refresh and wait (5 minutes at most) ------------------------------------------------------------------------------
Write-Host 'Starting a refresh...'
Invoke-Pbi 'POST' "$base/refreshes" @{ notifyOption = 'MailOnFailure' } | Out-Null
$deadline = (Get-Date).AddMinutes($WaitMinutes)
$last = $null
do {
  Start-Sleep -Seconds 15
  $last = (Invoke-Pbi 'GET' "$base/refreshes?`$top=1").value | Select-Object -First 1
  Write-Host ("  {0}  status: {1}" -f (Get-Date -Format 'HH:mm:ss'), $last.status)
} while ($last.status -eq 'Unknown' -and (Get-Date) -lt $deadline)

if ($last.status -eq 'Completed') {
  Write-Host ("Refresh completed ({0} -> {1})." -f $last.startTime, $last.endTime)
} elseif ($last.status -eq 'Unknown') {
  Write-Host "Still running after $WaitMinutes minutes. Not waiting longer: check later with -Status."
  exit 2
} else {
  Write-Host "Refresh FAILED: $($last.serviceExceptionJson)"
  exit 1
}
