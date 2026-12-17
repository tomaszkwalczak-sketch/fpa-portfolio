// Milestone 3.3: app hosting ready (docs/DEPLOYMENT.md, sections 2 and 12).
// Container Apps environment (Consumption, scale to zero), the two Container Apps Jobs, one managed identity per app and for the jobs,
// the Static Web App (Free), the storage account for invoices, the deploy identity's extra rights, and an e-mail alert when a job
// execution fails. Nothing here holds a password or a key: the jobs sign in to Azure SQL with a managed identity token.
// The three API apps are created by Phases 4 to 6: Forecast Studio's (ca-forecast-api) arrived in milestone 4.0, the other two come later.
targetScope = 'resourceGroup'

param location string
param suffix string

@description('Where the Static Web App resource lives. The Free plan is only offered in five regions (not Sweden Central). West Europe was refused for this subscription (locationineligible, 2026-12-02), Central US was accepted. The site is served from a global network, so this only places its settings.')
param swaLocation string = 'centralus'

@description('Browser origins of custom domains that may call the API (CORS), in addition to the Static Web App default host. No trailing slash.')
param corsExtraOrigins array = []

@description('Image of both jobs on GHCR, including the tag, for example ghcr.io/<owner>/fpa-jobs:<commit>. The deploy workflow moves the jobs to a new tag on every merge.')
param jobImage string

@description('Image of ca-forecast-api on GHCR, including the tag, for example ghcr.io/<owner>/fpa-forecast-api:<commit>. The deploy workflow moves the app to a new tag on every merge; pass the tag that runs when this template is deployed again.')
param forecastImage string

@description('Image of job-baseline (the nightly statistical forecast) on GHCR, including the tag, for example ghcr.io/<owner>/fpa-baseline-job:<commit>. The deploy workflow moves the job to a new tag on every merge.')
param baselineImage string

@description('Where the failed-job alert is e-mailed. A deploy-time value from an environment variable, never committed.')
@secure()
param alertEmail string

param sqlServerName string
param deployIdentityName string
param logWorkspaceName string = 'log-fpa'

var tags = {
  project: 'fpa-portfolio'
}

// Built-in role "Managed Identity Operator" (needed to deploy a resource that uses a user-assigned identity).
var roleManagedIdentityOperator = 'f1a07417-d97a-45cb-824c-7a7467783830'
// Built-in role "Key Vault Secrets User" (read secret values). Given to id-forecast on single secrets only, never on the vault.
var roleKeyVaultSecretsUser = '4633458b-17de-408a-b874-0445c86b69e6'

var jobs = [
  {
    name: 'job-rollforward'
    // The 1st of every month, 03:00 UTC (04:00 CET): the roll is done before Power BI's first refresh of the day (08:00 CET).
    cron: '0 3 1 * *'
    script: 'jobs/rollforward.py'
  }
  {
    name: 'job-cleanup'
    // Every night, 01:00 UTC (02:00 CET).
    cron: '0 1 * * *'
    script: 'jobs/nightly_cleanup.py'
  }
]

// ------------------------------------------------------------------------------------------------ existing foundation
resource logWorkspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logWorkspaceName
}

resource deployIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: deployIdentityName
}

// The Cloudflare Turnstile secret (milestone 4.1a). The owner creates it in Key Vault before this template is deployed
// (az keyvault secret set --vault-name kv-fpa-<suffix> --name turnstile-secret ...); it is never in git, a parameter or a chat.
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: 'kv-fpa-${suffix}'
}

resource turnstileSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: keyVault
  name: 'turnstile-secret'
}

// The Claude API key (milestone 4.8). Created by the owner (docs/DEPLOYMENT.md, step O-7), like the one above. "existing" reads only
// the secret's address, never its value.
resource anthropicSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = {
  parent: keyVault
  name: 'anthropic-api-key'
}

// ------------------------------------------------------------------------------------------------ identities (DATA_CONTRACT.md section 4)
// Their database users and roles are created by database/tools/grant_app_identities.py (no password, SID form).
resource idForecast 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-forecast'
  location: location
  tags: tags
}

resource idInvoices 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-invoices'
  location: location
  tags: tags
}

resource idPlatform 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-platform'
  location: location
  tags: tags
}

resource idJobs 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-jobs'
  location: location
  tags: tags
}

// ------------------------------------------------------------------------------------------------ Container Apps environment
// Consumption only: no dedicated hardware, no base fee, replicas exist only while a job runs. Logs go to the existing workspace
// (its daily cap of 0.2 GB covers them). The workspace key is read by Azure while deploying; it is never written to a file.
resource containerEnvironment 'Microsoft.App/managedEnvironments@2025-01-01' = {
  name: 'cae-fpa'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logWorkspace.properties.customerId
        sharedKey: logWorkspace.listKeys().primarySharedKey
      }
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    zoneRedundant: false
  }
}

// ------------------------------------------------------------------------------------------------ the two jobs, both run as id-jobs
// FINANCEHUB_CONN has no UID and no password: "Authentication=ManagedIdentityToken" makes database/tools/azure_auth.py ask the
// Container Apps identity endpoint for a token of the identity named in AZURE_CLIENT_ID.
var sqlConnection = 'Driver={ODBC Driver 18 for SQL Server};Server=tcp:${sqlServerName}${environment().suffixes.sqlServerHostname},1433;Database=FinanceHub;Authentication=ManagedIdentityToken;Encrypt=yes;Connection Timeout=60'

resource jobResources 'Microsoft.App/jobs@2025-01-01' = [for job in jobs: {
  name: job.name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idJobs.id}': {}
    }
  }
  properties: {
    environmentId: containerEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      replicaTimeout: 1800
      replicaRetryLimit: 0
      scheduleTriggerConfig: {
        cronExpression: job.cron
        parallelism: 1
        replicaCompletionCount: 1
      }
    }
    template: {
      containers: [
        {
          name: 'job'
          image: jobImage
          command: [
            'python'
            job.script
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'FINANCEHUB_CONN'
              value: sqlConnection
            }
            {
              name: 'AZURE_CLIENT_ID'
              value: idJobs.properties.clientId
            }
          ]
        }
      ]
    }
  }
}]

// ------------------------------------------------------------------------------------------------ the baseline job (milestone 4.2a)
// The nightly statistical forecast (statsforecast, FORECAST_STUDIO.md section 8). Its own image (heavy libraries stay out of the API image),
// the same identity as the other jobs (id-jobs, role_jobs: SELECT on demo, INSERT and DELETE on plan.ModelRun, app.JobRun), so no new
// identity and no new database right. 04:00 UTC every day: after the monthly roll (03:00 UTC on the 1st) and before Power BI's first
// refresh (08:00 CET). A night with unchanged actuals ends in seconds and writes nothing. 1 vCPU / 2 GiB: pandas, scipy and statsmodels
// are too much for the 0.5 / 1 GiB of the other two jobs. The deploy workflow also starts it once after every image update.
resource baselineJob 'Microsoft.App/jobs@2025-01-01' = {
  name: 'job-baseline'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idJobs.id}': {}
    }
  }
  properties: {
    environmentId: containerEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      replicaTimeout: 1200
      replicaRetryLimit: 1 // one more try: the first start on 2026-12-07 failed before the container started; a rerun is safe (lock, one transaction, skip when unchanged)
      scheduleTriggerConfig: {
        cronExpression: '0 4 * * *'
        parallelism: 1
        replicaCompletionCount: 1
      }
    }
    template: {
      containers: [
        {
          name: 'job'
          image: baselineImage
          command: [
            'python'
            'baseline_job.py'
          ]
          resources: {
            cpu: json('1.0')
            memory: '2Gi'
          }
          env: [
            {
              name: 'FINANCEHUB_CONN'
              value: sqlConnection
            }
            {
              name: 'AZURE_CLIENT_ID'
              value: idJobs.properties.clientId
            }
          ]
        }
      ]
    }
  }
}

// ------------------------------------------------------------------------------------------------ the official-version job (milestone 4.7)
// Publishes the official forecast version of the month with the app's own engine, so it runs the API image (python -m app.official_job;
// deploy-forecast.yml moves it with the app). As id-jobs (role_jobs): no new identity and no new database right. Every day at 05:00 UTC,
// after the monthly roll (03:00 UTC on the 1st) and the baseline job (04:00 UTC); it publishes at most once a month and does nothing on
// the other days, so a failed night repairs itself.
resource officialJob 'Microsoft.App/jobs@2025-01-01' = {
  name: 'job-official'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idJobs.id}': {}
    }
  }
  properties: {
    environmentId: containerEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      replicaTimeout: 1200
      replicaRetryLimit: 1
      scheduleTriggerConfig: {
        cronExpression: '0 5 * * *'
        parallelism: 1
        replicaCompletionCount: 1
      }
    }
    template: {
      containers: [
        {
          name: 'job'
          image: forecastImage
          command: [
            'python'
            '-m'
            'app.official_job'
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'FINANCEHUB_CONN'
              value: sqlConnection
            }
            {
              name: 'AZURE_CLIENT_ID'
              value: idJobs.properties.clientId
            }
          ]
        }
      ]
    }
  }
}

// ------------------------------------------------------------------------------------------------ Static Web App (Free)
resource staticWebApp 'Microsoft.Web/staticSites@2023-12-01' = {
  name: 'swa-fpa-portfolio'
  location: swaLocation
  tags: tags
  sku: {
    name: 'Free'
    tier: 'Free'
  }
  properties: {}
}

// ------------------------------------------------------------------------------------------------ Forecast Studio API (milestone 4.0)
// Runs as id-forecast (database role role_forecast, no password): FINANCEHUB_CONN has no UID and no PWD, azure_auth.py asks the
// platform for a token of the identity named in AZURE_CLIENT_ID. The image is a public GHCR package (no registry password).
// min 0 replicas: nothing runs, and nothing is billed, while nobody uses it (the first request after a quiet period takes up to a
// minute). max 1 replica (owner decision, 4.0, confirmed in 4.1a after the rate limits arrived: raise it to 2 only if the measured
// /calculate times or the cold start show a need). The rate limits live in the database, so they hold for any number of replicas.
// The Turnstile secret is a Container App secret that points at the Key Vault secret and is read with id-forecast's own identity.
// The Claude API key arrives the same way (milestone 4.8). Without it the app still runs: the AI is off and pages show template text.
// Only this app gets the key; job-official runs the same image without it.
// CORS: the Static Web App's default origin plus the custom domains of the corsExtraOrigins parameter, comma separated (FastAPI reads CORS_ORIGINS).
resource forecastApi 'Microsoft.App/containerApps@2025-01-01' = {
  name: 'ca-forecast-api'
  location: location
  tags: tags
  // The right to read the key must exist before the new revision asks for it.
  dependsOn: [
    forecastReadsAnthropicSecret
  ]
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${idForecast.id}': {}
    }
  }
  properties: {
    environmentId: containerEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      secrets: [
        {
          name: 'turnstile-secret'
          keyVaultUrl: turnstileSecret.properties.secretUri
          identity: idForecast.id
        }
        {
          name: 'anthropic-api-key'
          keyVaultUrl: anthropicSecret.properties.secretUri
          identity: idForecast.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: forecastImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'FINANCEHUB_CONN'
              value: sqlConnection
            }
            {
              name: 'AZURE_CLIENT_ID'
              value: idForecast.properties.clientId
            }
            {
              name: 'CORS_ORIGINS'
              value: join(concat(['https://${staticWebApp.properties.defaultHostname}'], corsExtraOrigins), ',')
            }
            {
              name: 'TURNSTILE_SECRET'
              secretRef: 'turnstile-secret'
            }
            {
              name: 'ANTHROPIC_API_KEY'
              secretRef: 'anthropic-api-key'
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/api/forecast/health'
                port: 8000
              }
              initialDelaySeconds: 5
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/api/forecast/health'
                port: 8000
              }
              initialDelaySeconds: 3
              periodSeconds: 10
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
        rules: [
          {
            name: 'http'
            http: {
              metadata: {
                concurrentRequests: '20'
              }
            }
          }
        ]
      }
    }
  }
}

// ------------------------------------------------------------------------------------------------ storage for invoices (Phase 5 uses it)
// Private, Entra sign-in only (no account keys), TLS 1.2, LRS, Hot. Uploaded invoices are deleted 30 days after they were written.
// No identity has a role on it yet: id-invoices gets "Storage Blob Data Contributor" on the container in Phase 5.
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stfpa${suffix}'
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Enabled'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource invoicesContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'invoices'
  properties: {
    publicAccess: 'None'
  }
}

resource lifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'delete-invoices-after-30-days'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                'invoices/'
              ]
            }
            actions: {
              baseBlob: {
                delete: {
                  daysAfterModificationGreaterThan: 30
                }
              }
            }
          }
        }
      ]
    }
  }
}

// ------------------------------------------------------------------------------------------------ rights of the GitHub deploy identity
// Only what deploy-jobs.yml, deploy-forecast.yml and deploy-site.yml do: change the two jobs and ca-forecast-api (new image tag), read the Static Web App's
// deployment token at run time (it is never stored). No built-in role covers a job's write rights, so one custom role is defined,
// valid in this resource group only. It cannot create resources, assign roles or touch SQL, Key Vault or storage.
resource deployerRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'fpa-app-deployer')
  properties: {
    roleName: 'fpa-app-deployer (${resourceGroup().name})'
    description: 'Update the Container Apps Jobs and the Forecast Studio API app (image tag), start the jobs, and read the Static Web App deployment token.'
    type: 'CustomRole'
    permissions: [
      {
        actions: [
          'Microsoft.App/jobs/read'
          'Microsoft.App/jobs/write'
          'Microsoft.App/jobs/start/action'
          'Microsoft.App/jobs/listSecrets/action'
          'Microsoft.App/jobs/executions/read'
          'Microsoft.App/containerApps/read'
          'Microsoft.App/containerApps/write'
          'Microsoft.App/containerApps/listSecrets/action'
          'Microsoft.App/containerApps/revisions/read'
          'Microsoft.App/containerApps/revisions/replicas/read'
          'Microsoft.App/managedEnvironments/read'
          'Microsoft.App/managedEnvironments/join/action'
          'Microsoft.App/locations/*/read'
          'Microsoft.Web/staticSites/read'
          'Microsoft.Web/staticSites/listSecrets/action'
          'Microsoft.Resources/subscriptions/resourceGroups/read'
        ]
      }
    ]
    assignableScopes: [
      resourceGroup().id
    ]
  }
}

resource deployerAssignment 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(resourceGroup().id, deployIdentity.id, deployerRole.id)
  properties: {
    roleDefinitionId: deployerRole.id
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// A job that uses id-jobs can only be changed by someone who may "assign" that identity.
resource deployerMayUseJobsIdentity 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: idJobs
  name: guid(idJobs.id, deployIdentity.id, roleManagedIdentityOperator)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleManagedIdentityOperator)
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// id-forecast may read the Turnstile secret and the Claude API key, each by its own assignment (not the Power BI reader's password).
// The version-less secret URI always gives the latest version; a new version takes effect with the next revision of the app.
resource forecastReadsTurnstileSecret 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: turnstileSecret
  name: guid(turnstileSecret.id, idForecast.id, roleKeyVaultSecretsUser)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleKeyVaultSecretsUser)
    principalId: idForecast.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource forecastReadsAnthropicSecret 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: anthropicSecret
  name: guid(anthropicSecret.id, idForecast.id, roleKeyVaultSecretsUser)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleKeyVaultSecretsUser)
    principalId: idForecast.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// The same for the API app, which runs as id-forecast.
resource deployerMayUseForecastIdentity 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: idForecast
  name: guid(idForecast.id, deployIdentity.id, roleManagedIdentityOperator)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleManagedIdentityOperator)
    principalId: deployIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// ------------------------------------------------------------------------------------------------ alert: a job execution failed
// Azure Monitor metric alert on "Job Executions" with state = Failed, one rule per job (2 time series, inside the first 10 that are
// free) and an action group that e-mails the owner (e-mail notifications are free at this volume).
resource ownerActionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-fpa-owner'
  location: 'global'
  tags: tags
  properties: {
    groupShortName: 'fpa-owner'
    enabled: true
    emailReceivers: [
      {
        name: 'owner'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

// One rule per job: Azure does not allow a multi-resource metric alert for Microsoft.App/jobs.
resource jobFailedAlerts 'Microsoft.Insights/metricAlerts@2018-03-01' = [for (job, i) in jobs: {
  name: 'alert-${job.name}-failed'
  location: 'global'
  tags: tags
  properties: {
    description: 'An execution of ${job.name} ended in state Failed.'
    severity: 2
    enabled: true
    autoMitigate: true
    scopes: [
      jobResources[i].id
    ]
    evaluationFrequency: 'PT15M'
    windowSize: 'PT1H'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'failed-executions'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.App/jobs'
          metricName: 'Executions'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
          dimensions: [
            {
              name: 'state'
              operator: 'Include'
              values: [
                'Failed'
              ]
            }
          ]
        }
      ]
    }
    actions: [
      {
        actionGroupId: ownerActionGroup.id
      }
    ]
  }
}]

// The same failed-execution alert as the two other jobs (one more metric time series: 3 in all, still inside the first 10 that are free).
resource baselineFailedAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-job-baseline-failed'
  location: 'global'
  tags: tags
  properties: {
    description: 'An execution of job-baseline ended in state Failed.'
    severity: 2
    enabled: true
    autoMitigate: true
    scopes: [
      baselineJob.id
    ]
    evaluationFrequency: 'PT15M'
    windowSize: 'PT1H'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'failed-executions'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.App/jobs'
          metricName: 'Executions'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
          dimensions: [
            {
              name: 'state'
              operator: 'Include'
              values: [
                'Failed'
              ]
            }
          ]
        }
      ]
    }
    actions: [
      {
        actionGroupId: ownerActionGroup.id
      }
    ]
  }
}

// The same failed-execution alert for the official-version job (4 metric time series in all, inside the first 10 that are free).
resource officialFailedAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-job-official-failed'
  location: 'global'
  tags: tags
  properties: {
    description: 'An execution of job-official ended in state Failed.'
    severity: 2
    enabled: true
    autoMitigate: true
    scopes: [
      officialJob.id
    ]
    evaluationFrequency: 'PT15M'
    windowSize: 'PT1H'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'failed-executions'
          criterionType: 'StaticThresholdCriterion'
          metricNamespace: 'Microsoft.App/jobs'
          metricName: 'Executions'
          operator: 'GreaterThan'
          threshold: 0
          timeAggregation: 'Total'
          dimensions: [
            {
              name: 'state'
              operator: 'Include'
              values: [
                'Failed'
              ]
            }
          ]
        }
      ]
    }
    actions: [
      {
        actionGroupId: ownerActionGroup.id
      }
    ]
  }
}

output environmentName string = containerEnvironment.name
output baselineJobName string = baselineJob.name
output officialJobName string = officialJob.name
output jobNames array = [for (job, i) in jobs: jobResources[i].name]
output staticWebAppName string = staticWebApp.name
output staticWebAppHostname string = staticWebApp.properties.defaultHostname
output storageAccountName string = storage.name
output forecastApiName string = forecastApi.name
output forecastApiFqdn string = forecastApi.properties.configuration.ingress.fqdn
output identityNames array = [
  idForecast.name
  idInvoices.name
  idPlatform.name
  idJobs.name
]
