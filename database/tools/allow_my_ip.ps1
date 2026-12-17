<#
.SYNOPSIS
  Replaces the firewall rule "allow-owner-ip" of the Azure SQL server with your CURRENT public IP address.

.DESCRIPTION
  Run it when you cannot connect to Azure SQL from home (your IP address changed). It needs `az login` as the owner.
  The IP address is looked up when the script runs and printed to your terminal only; it is never written to a file,
  and no file in the repository may contain it. The rule is not part of the Bicep (the IP changes), so the Bicep and
  this script never fight each other.

.EXAMPLE
  powershell -File database\tools\allow_my_ip.ps1
  powershell -File database\tools\allow_my_ip.ps1 -ServerName sql-fpa-xxxxx
#>
[CmdletBinding()]
param(
    [string]$ResourceGroup = 'rg-fpa-portfolio',
    [string]$ServerName,
    [string]$RuleName = 'allow-owner-ip'
)

$ErrorActionPreference = 'Stop'

if (-not $ServerName) {
    # The resource group holds exactly one SQL server.
    $servers = @(az sql server list --resource-group $ResourceGroup --query '[].name' --output tsv)
    if ($servers.Count -ne 1) {
        throw "Expected exactly one SQL server in $ResourceGroup, found $($servers.Count). Pass -ServerName."
    }
    $ServerName = $servers[0]
}

$ip = (Invoke-RestMethod -Uri 'https://api.ipify.org').Trim()
if ($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') {
    throw 'Could not read your public IP address.'
}

# "create" updates the rule when it exists, so one call replaces the old address.
az sql server firewall-rule create --resource-group $ResourceGroup --server $ServerName --name $RuleName `
    --start-ip-address $ip --end-ip-address $ip --output none
if ($LASTEXITCODE -ne 0) { throw 'az could not set the firewall rule.' }

Write-Host "Firewall rule '$RuleName' on $ServerName now allows $ip. It can take up to a minute to take effect."
