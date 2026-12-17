# Image of the baseline job (milestone 4.2a): the nightly statistical forecast (statsforecast), written to plan.ModelRun.
# Build context = the repository root:   docker build -f apps/forecast-studio/jobs/baseline/Dockerfile .
#
# Its own image, so the API image stays small and starts fast (FORECAST_STUDIO.md section 8). Same rules as the other images: an explicit
# COPY list (no "COPY .") and a deny-by-default ignore file (Dockerfile.dockerignore). No .env, no tests, no migrations, no seed data,
# no secrets. The image is meant to be public.
FROM python:3.12-slim-bookworm

LABEL org.opencontainers.image.source="https://github.com/tomaszkwalczak-sketch/fpa-portfolio" \
      org.opencontainers.image.description="Baseline (statistical forecast) job of Forecast Studio, FP&A portfolio (synthetic data, no secrets)" \
      org.opencontainers.image.licenses="NOASSERTION"

# Microsoft ODBC Driver 18 for SQL Server (the job signs in with a managed identity token, no password).
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl gnupg ca-certificates unixodbc \
 && curl -sSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
      > /etc/apt/sources.list.d/mssql-release.list \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
 && apt-get purge -y --auto-remove curl gnupg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app/jobs
COPY apps/forecast-studio/jobs/baseline/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# jobs/ (the job, its logic, the library adapter, and the helper shared with the database jobs: connection, JobRun rows, run lock)
COPY apps/forecast-studio/jobs/baseline/baseline_job.py apps/forecast-studio/jobs/baseline/baselinelib.py apps/forecast-studio/jobs/baseline/fitters.py database/jobs/jobcommon.py /app/jobs/
# tools/ (the connection helper that jobcommon imports, and the password-free sign-in)
COPY database/tools/migrate.py database/tools/azure_auth.py /app/tools/

RUN useradd --system --uid 10001 --no-create-home baseline
USER 10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# The Container Apps Job names the command; this is the default.
CMD ["python", "baseline_job.py"]
