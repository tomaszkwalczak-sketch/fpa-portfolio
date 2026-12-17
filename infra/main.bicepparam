using './main.bicep'

// Non-personal values only. The personal values come from environment variables at deploy time (see infra/README.md)
// and are never written to a file in this repository.
param location = 'swedencentral'
param suffix = 'e6054'
// The OIDC token of this repository names it with the owner and repository IDs (immutable subject format).
param githubSubjectRepository = 'tomaszkwalczak-sketch@348963220/fpa-portfolio@1500832202'
// Release step 7: the repository was replaced by a new one (one clean snapshot), so the repository ID in the line above is the
// new one. The owner ID is unchanged.
// Custom domains that may call the API from a browser (CORS), next to the Static Web App's default host, which hosting.bicep adds itself.
param corsExtraOrigins = [
  'https://www.fpa-portfolio.com'
  'https://fpa-portfolio.com'
]
// Only main may log in to Azure. The temporary credentials of the milestone 4.0 to 4.2a branches were removed after their merges
// (docs/DEPLOYMENT.md sections 13 to 15 and 18). An incremental deployment never deletes a credential: that is a command by hand.
param deployBranches = [
  'main'
]
// Milestone 3.3: the first image (a commit tag built from the branch); later deploys keep whatever tag runs (see infra/README.md).
param jobImage = readEnvironmentVariable('FPA_JOBS_IMAGE', 'ghcr.io/tomaszkwalczak-sketch/fpa-jobs:latest')

// Milestone 4.0: the first image of ca-forecast-api (a commit tag built from the branch); later deploys keep whatever tag runs.
param forecastImage = readEnvironmentVariable('FPA_FORECAST_IMAGE', 'ghcr.io/tomaszkwalczak-sketch/fpa-forecast-api:latest')

// Milestone 4.2a: the first image of job-baseline (a commit tag built from the branch); later deploys keep whatever tag runs.
param baselineImage = readEnvironmentVariable('FPA_BASELINE_IMAGE', 'ghcr.io/tomaszkwalczak-sketch/fpa-baseline-job:latest')

param entraAdminLogin = readEnvironmentVariable('FPA_ENTRA_ADMIN_LOGIN')
param entraAdminObjectId = readEnvironmentVariable('FPA_ENTRA_ADMIN_OBJECT_ID')
param alertEmail = readEnvironmentVariable('FPA_ALERT_EMAIL')
