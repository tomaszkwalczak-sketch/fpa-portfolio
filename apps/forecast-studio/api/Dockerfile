# Image of the Forecast Studio API (milestone 4.0, engine and sessions added in 4.1a, views, drafts and export in 4.1b). Build context = the repository root:
#   docker build -f apps/forecast-studio/api/Dockerfile .
#
# Same rules as the jobs image: an explicit COPY list (no "COPY .") and a deny-by-default ignore file (Dockerfile.dockerignore).
# No .env, no tests, no migrations, no seed data, no Power BI files, no git history, no secrets. The image is meant to be public.
# It holds no statsforecast, and the one AI library (anthropic) is imported only when a first AI call is made, so it starts fast
# (FORECAST_STUDIO.md section 8). The API key is never in the image: it arrives as a Key Vault reference at run time.
FROM python:3.12-slim-bookworm

LABEL org.opencontainers.image.source="https://github.com/tomaszkwalczak-sketch/fpa-portfolio" \
      org.opencontainers.image.description="Forecast Studio API of the FP&A portfolio (synthetic data, no secrets)" \
      org.opencontainers.image.licenses="NOASSERTION"

# Microsoft ODBC Driver 18 for SQL Server (the app signs in with a managed identity token, no password).
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl gnupg ca-certificates unixodbc \
 && curl -sSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
      > /etc/apt/sources.list.d/mssql-release.list \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
 && apt-get purge -y --auto-remove curl gnupg \
 && rm -rf /var/lib/apt/lists/*

# The folder layout of the repository is kept, so the code finds the shared sign-in helper the same way as on a PC.
WORKDIR /app/apps/forecast-studio/api
COPY apps/forecast-studio/api/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# api/app/ and api/engine/: listed one by one, so a new file never gets in by accident
COPY apps/forecast-studio/api/app/__init__.py apps/forecast-studio/api/app/ai_api.py apps/forecast-studio/api/app/ai_budget.py apps/forecast-studio/api/app/ai_client.py apps/forecast-studio/api/app/ai_models.py apps/forecast-studio/api/app/ai_scenario.py apps/forecast-studio/api/app/commentary.py apps/forecast-studio/api/app/ai_verify.py apps/forecast-studio/api/app/adjustments.py apps/forecast-studio/api/app/compare.py apps/forecast-studio/api/app/attention.py apps/forecast-studio/api/app/baseline.py apps/forecast-studio/api/app/baseline_api.py apps/forecast-studio/api/app/bootstrap.py apps/forecast-studio/api/app/calc_api.py apps/forecast-studio/api/app/cash.py apps/forecast-studio/api/app/cash_api.py apps/forecast-studio/api/app/context.py apps/forecast-studio/api/app/context_api.py apps/forecast-studio/api/app/db.py apps/forecast-studio/api/app/defaults.py apps/forecast-studio/api/app/drafts.py apps/forecast-studio/api/app/errors.py apps/forecast-studio/api/app/export.py apps/forecast-studio/api/app/history.py apps/forecast-studio/api/app/main.py apps/forecast-studio/api/app/official_job.py apps/forecast-studio/api/app/case_sync.py apps/forecast-studio/api/app/payload.py apps/forecast-studio/api/app/pl_api.py apps/forecast-studio/api/app/plview.py apps/forecast-studio/api/app/ratelimit.py apps/forecast-studio/api/app/rolls.py apps/forecast-studio/api/app/scenarios.py apps/forecast-studio/api/app/scenarios_api.py apps/forecast-studio/api/app/schemas.py apps/forecast-studio/api/app/series.py apps/forecast-studio/api/app/sessions.py apps/forecast-studio/api/app/settings.py apps/forecast-studio/api/app/turnstile.py apps/forecast-studio/api/app/checks.py apps/forecast-studio/api/app/publish_api.py apps/forecast-studio/api/app/saved_drafts.py apps/forecast-studio/api/app/view_api.py apps/forecast-studio/api/app/textfilter.py apps/forecast-studio/api/app/accuracy.py apps/forecast-studio/api/app/versions_api.py app/
COPY apps/forecast-studio/api/engine/__init__.py apps/forecast-studio/api/engine/calculate.py apps/forecast-studio/api/engine/core.py      apps/forecast-studio/api/engine/drivers.py apps/forecast-studio/api/engine/kpis.py apps/forecast-studio/api/engine/state.py engine/
# database/tools/ (the one shared password-free sign-in helper)
COPY database/tools/azure_auth.py /app/database/tools/azure_auth.py

# Compile the code once at build time (the first start of a cold replica then does not compile; 4.1a measured the Python start at about
# 3 s). The compiled files are the only extra files under /app and are allowed by the image check.
RUN python -m compileall -q app engine /app/database/tools

RUN useradd --system --uid 10001 --no-create-home api
USER 10001
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# --no-access-log: with --proxy-headers the access log would write every visitor's address; the app logs its own line without it
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
