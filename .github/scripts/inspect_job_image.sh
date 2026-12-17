#!/usr/bin/env bash
# Lists what is inside the job image and fails when anything that must not be there is found.
# Used by deploy-jobs.yml (owner condition for the public GHCR package, milestone 3.3).
# Usage: inspect_job_image.sh <image:tag> <output file> [regex of the allowed files under /app]
# Also used for the Forecast Studio API image (milestone 4.0), which passes its own allowed-file pattern.
set -euo pipefail
IMAGE="$1"
OUT="$2"
ALLOWED="${3:-^\./database/(jobs|seed|tools)/[a-z_]+\.(py|txt|json)\$}"

in_image() { docker run --rm --entrypoint sh "$IMAGE" -c "$1"; }

{
  echo "# Image ${IMAGE}"
  echo
  echo "## Size, layers, user"
  docker image inspect "$IMAGE" --format '{{.Size}} bytes, {{len .RootFS.Layers}} layers, user {{.Config.User}}'
  echo
  echo "## Environment variables baked into the image"
  docker image inspect "$IMAGE" --format '{{range .Config.Env}}{{println .}}{{end}}'
  echo "## Project files (everything under /app)"
  in_image 'cd /app && find . -type f | sort'
  echo
  echo "## Search the whole image for things that must not be there (expect nothing between the lines)"
  echo "-----"
  in_image "find / -xdev \\( -name '.env*' -o -name '*.csv' -o -name '*.csv.gz' -o -name '*.bak' -o -name '*.pem' -o -name '*.key' -o -name '*.sql' -o -name '.git' -o -name 'tests' -o -name 'legacy' \\) -not -path '/proc/*' -not -path '/usr/lib/python3*' -not -path '/usr/local/lib/python3*' -not -path '/usr/share/*' -not -path '/etc/ssl/*' -not -path '/usr/lib/ssl/*' 2>/dev/null | sort" || true
  echo "-----"
} | tee "$OUT"

# 1. /app holds only the files that match the allowed pattern (jobs image: .py, .txt and .json files of jobs/, seed/ and tools/).
UNEXPECTED=$(in_image 'cd /app && find . -type f' | grep -vE "$ALLOWED" || true)
if [ -n "$UNEXPECTED" ]; then
  echo "::error::Unexpected files in /app:"
  echo "$UNEXPECTED"
  exit 1
fi

# 2. Nothing from the forbidden list exists anywhere outside the operating system and the Python installation.
FOUND=$(awk '/^-----$/{n++; next} n==1' "$OUT" | grep -v '^$' || true)
if [ -n "$FOUND" ]; then
  echo "::error::Forbidden files found in the image:"
  echo "$FOUND"
  exit 1
fi

# 3. No variable of the image looks like a secret. Exception: GPG_KEY of the official python base image is the public fingerprint
#    (40 hex characters) of the key that signs Python releases; it is not a secret.
if docker image inspect "$IMAGE" --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -vE '^GPG_KEY=[0-9A-F]{40}$' | grep -iE 'password|secret|token|key' ; then
  echo "::error::An environment variable of the image looks like a secret"
  exit 1
fi

echo "Image check passed: $(in_image 'cd /app && find . -type f | wc -l') files in /app, nothing forbidden elsewhere."
