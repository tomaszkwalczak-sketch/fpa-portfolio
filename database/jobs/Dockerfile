# Image of the two Container Apps Jobs (milestone 3.3): jobs/rollforward.py (monthly) and jobs/nightly_cleanup.py (nightly).
# Build context = the repository root:   docker build -f database/jobs/Dockerfile .
#
# The image holds ONLY what the jobs import: an explicit COPY list (no "COPY .") and a deny-by-default ignore file
# (Dockerfile.dockerignore). No .env, no tests, no migrations, no seed data files, no legacy copy, no git history, no secrets.
# tests/test_job_image.py checks this list against the real imports of the two jobs. The image is meant to be public.
FROM python:3.12-slim-bookworm

LABEL org.opencontainers.image.source="https://github.com/tomaszkwalczak-sketch/fpa-portfolio" \
      org.opencontainers.image.description="Roll-forward and nightly cleanup jobs of the FP&A portfolio (synthetic data, no secrets)" \
      org.opencontainers.image.licenses="NOASSERTION"

# Microsoft ODBC Driver 18 for SQL Server (the apps and jobs sign in with a managed identity token, no password).
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl gnupg ca-certificates unixodbc \
 && curl -sSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
      > /etc/apt/sources.list.d/mssql-release.list \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
 && apt-get purge -y --auto-remove curl gnupg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app/database
COPY database/jobs/requirements.txt jobs/requirements.txt
RUN pip install --no-cache-dir -r jobs/requirements.txt

# jobs/
COPY database/jobs/jobcommon.py database/jobs/rolllib.py database/jobs/rollforward.py database/jobs/nightly_cleanup.py jobs/
# seed/ (code the roll-forward imports; the seed data files are NOT copied)
COPY database/seed/derive_new_tables.py database/seed/load_seed.py database/seed/load_settings.py database/seed/seedlib.py \
     database/seed/plan_settings.json seed/
# tools/ (connection and sign-in helpers the jobs import)
COPY database/tools/migrate.py database/tools/azure_auth.py database/tools/guards.py tools/

RUN useradd --system --uid 10001 --no-create-home jobs
USER 10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# The job to run is set by the Container Apps Job (command), not here.
CMD ["python", "jobs/nightly_cleanup.py"]
