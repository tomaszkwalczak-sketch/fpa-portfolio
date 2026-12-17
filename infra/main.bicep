// Milestones 3.1 (foundation), 3.3 (app hosting) and 4.0 (Forecast Studio API app). Subscription-scope entry point: creates the resource group, then everything inside it.
// Deploy (see infra/README.md):  az deployment sub create --location swedencentral --template-file infra/main.bicep --parameters infra/main.bicepparam
targetScope = 'subscription'

@description('Azure region for every resource. West Europe, North Europe and Germany West Central refuse new Azure SQL servers for this subscription (RegionDoesNotAllowProvisioning), so Sweden Central.')
param location string = 'swedencentral'

@description('Resource group name.')
param resourceGroupName string = 'rg-fpa-portfolio'

@description('Short random suffix that makes the globally unique names unique (SQL server, Key Vault).')
@minLength(3)
@maxLength(8)
param suffix string

@description('Display name (sign-in name) of the Microsoft Entra administrator of the SQL server. Deploy-time value, never committed.')
param entraAdminLogin string

@description('Object ID of the Entra administrator. It also receives Key Vault Administrator. Deploy-time value, never committed.')
param entraAdminObjectId string

@description('How GitHub names this repository inside its OIDC token subject. This repository uses the immutable form owner@ownerId/name@repoId (shown in the failed azure/login log); the plain owner/name does not match. Both IDs are public.')
param githubSubjectRepository string

@description('Branches of that repository allowed to log in to Azure (OIDC). Keep only main when no milestone branch needs a check.')
param deployBranches array = [
  'main'
]

@description('Browser origins of custom domains that may call the API (CORS), in addition to the Static Web App default host. No trailing slash.')
param corsExtraOrigins array = []

@description('Image of both jobs on GHCR with its tag. The deploy workflow moves the jobs to a new tag on every merge; pass the tag that is running when this template is deployed again.')
param jobImage string = 'ghcr.io/tomaszkwalczak-sketch/fpa-jobs:latest'

@description('Image of ca-forecast-api on GHCR with its tag (milestone 4.0). The deploy workflow moves the app to a new tag on every merge; pass the tag that is running when this template is deployed again.')
param forecastImage string = 'ghcr.io/tomaszkwalczak-sketch/fpa-forecast-api:latest'

@description('Image of job-baseline on GHCR with its tag (milestone 4.2a). The deploy workflow moves the job to a new tag on every merge; pass the tag that is running when this template is deployed again.')
param baselineImage string = 'ghcr.io/tomaszkwalczak-sketch/fpa-baseline-job:latest'

@description('E-mail address that receives the failed-job alert. Deploy-time value from an environment variable, never committed.')
@secure()
param alertEmail string

@description('Region of the Static Web App resource. West Europe was refused for this subscription (locationineligible); Central US was accepted. The site is served from a global network.')
param swaLocation string = 'centralus'

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: {
    project: 'fpa-portfolio'
  }
}

module resources 'resources.bicep' = {
  name: 'fpa-resources'
  scope: rg
  params: {
    location: location
    suffix: suffix
    entraAdminLogin: entraAdminLogin
    entraAdminObjectId: entraAdminObjectId
    githubSubjectRepository: githubSubjectRepository
    deployBranches: deployBranches
  }
}

module hosting 'hosting.bicep' = {
  name: 'fpa-hosting'
  scope: rg
  params: {
    location: location
    suffix: suffix
    swaLocation: swaLocation
    corsExtraOrigins: corsExtraOrigins
    jobImage: jobImage
    forecastImage: forecastImage
    baselineImage: baselineImage
    alertEmail: alertEmail
    sqlServerName: resources.outputs.sqlServerName
    deployIdentityName: resources.outputs.deployIdentityName
  }
}

output resourceGroup string = rg.name
output sqlServerName string = resources.outputs.sqlServerName
output sqlServerFqdn string = resources.outputs.sqlServerFqdn
output keyVaultName string = resources.outputs.keyVaultName
output deployIdentityName string = resources.outputs.deployIdentityName
output deployIdentityClientId string = resources.outputs.deployIdentityClientId
output staticWebAppName string = hosting.outputs.staticWebAppName
output staticWebAppHostname string = hosting.outputs.staticWebAppHostname
output storageAccountName string = hosting.outputs.storageAccountName
output jobNames array = hosting.outputs.jobNames
output baselineJobName string = hosting.outputs.baselineJobName
output forecastApiName string = hosting.outputs.forecastApiName
output forecastApiFqdn string = hosting.outputs.forecastApiFqdn
