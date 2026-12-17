// Resources of milestone 3.1 inside the resource group (docs/DEPLOYMENT.md, section 2).
// Container Apps, Static Web App and storage belong to milestone 3.3 and are not here. The budget exists already
// (billing-account scope, created in the portal) and is deliberately not created here.
targetScope = 'resourceGroup'

param location string
param suffix string
param entraAdminLogin string
param entraAdminObjectId string
param githubSubjectRepository string
param deployBranches array

var tags = {
  project: 'fpa-portfolio'
}

// Built-in role definition IDs (the same in every tenant).
var roleKeyVaultAdministrator = '00482a5a-887f-4fb3-b363-3b7fe8e74483'
var roleSqlServerContributor = '6d8ee4ec-f05a-4a1d-8b00-a9b17e38b437'

// ------------------------------------------------------------------------------------------------ Log Analytics + Application Insights
// The daily cap of a workspace-based Application Insights lives on its workspace, so 0.2 GB a day caps everything in
// it (milestone 3.3 adds Container Apps logs; raise the cap there if needed).
resource logWorkspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-fpa'
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: json('0.2')
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-fpa'
  location: location
  kind: 'web'
  tags: tags
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logWorkspace.id
    IngestionMode: 'LogAnalytics'
    RetentionInDays: 30
  }
}

// ------------------------------------------------------------------------------------------------ Azure SQL
// SQL authentication is ON (milestone 3.2) and used ONLY by the contained database user pbi_reader (member of role_reader,
// created by database/tools/create_pbi_reader.py; its password lives only in Key Vault). Everyone else signs in with Entra ID.
// The server's own SQL admin login is an Azure placeholder with an unknown password and is never used.
resource sqlServer 'Microsoft.Sql/servers@2023-08-01' = {
  name: 'sql-fpa-${suffix}'
  location: location
  tags: tags
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Enabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      principalType: 'User'
      login: entraAdminLogin
      sid: entraAdminObjectId
      tenantId: tenant().tenantId
      azureADOnlyAuthentication: false
    }
  }
}

// "Allow Azure services" (needed by the Power BI service). The owner's own IP is NOT managed here: it changes, so
// database/tools/allow_my_ip.ps1 maintains the rule "allow-owner-ip".
resource allowAzureServices 'Microsoft.Sql/servers/firewallRules@2023-08-01' = {
  parent: sqlServer
  name: 'AllowAllWindowsAzureIps'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource financeHub 'Microsoft.Sql/servers/databases@2023-08-01' = {
  parent: sqlServer
  name: 'FinanceHub'
  location: location
  tags: tags
  sku: {
    name: 'Basic'
    tier: 'Basic'
    capacity: 5
  }
  properties: {
    // The same collation as the local FinanceHub, so string comparison and sorting behave the same.
    collation: 'Polish_CI_AS'
    maxSizeBytes: 2147483648
    requestedBackupStorageRedundancy: 'Local'
    zoneRedundant: false
  }
}

// Compatibility level 160 cannot be set in Bicep: database/tools/set_compat_level.py does it (and a test checks it).

resource backupRetention 'Microsoft.Sql/servers/databases/backupShortTermRetentionPolicies@2023-08-01' = {
  parent: financeHub
  name: 'default'
  properties: {
    retentionDays: 7
    diffBackupIntervalInHours: 24 // what Azure applies to Basic; stated so what-if stays quiet
  }
}

// ------------------------------------------------------------------------------------------------ Key Vault
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'kv-fpa-${suffix}'
  location: location
  tags: tags
  properties: {
    tenantId: tenant().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource ownerKeyVaultAdmin 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: keyVault
  name: guid(keyVault.id, entraAdminObjectId, roleKeyVaultAdministrator)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleKeyVaultAdministrator)
    principalId: entraAdminObjectId
    principalType: 'User'
  }
}

// ------------------------------------------------------------------------------------------------ GitHub Actions deploy identity (OIDC, no secrets)
resource deployIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-gh-deploy'
  location: location
  tags: tags
}

// Credentials of one identity must be created one after the other.
@batchSize(1)
resource deployCredentials 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = [for branch in deployBranches: {
  parent: deployIdentity
  name: 'gh-${replace(replace(branch, '/', '-'), '.', '-')}'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: 'repo:${githubSubjectRepository}:ref:refs/heads/${branch}'
    audiences: [
      'api://AzureADTokenExchange'
    ]
  }
}]

// The deploy identity may manage this SQL server (its firewall) and nothing else in Azure. What it may do inside the
// database (db_owner) is granted in SQL by the one-time step in infra/README.md.
resource deploySqlContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: sqlServer
  name: guid(sqlServer.id, deployIdentity.id, roleSqlServerContributor)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleSqlServerContributor)
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

output sqlServerName string = sqlServer.name
output sqlServerFqdn string = sqlServer.properties.fullyQualifiedDomainName
output keyVaultName string = keyVault.name
output deployIdentityName string = deployIdentity.name
output deployIdentityClientId string = deployIdentity.properties.clientId
output appInsightsName string = appInsights.name
