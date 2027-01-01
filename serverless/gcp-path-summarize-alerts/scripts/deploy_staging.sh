#!/usr/bin/env bash
# Redeploy the two existing PathTimes staging services. Never upload local secrets or Terraform state.
set -euo pipefail
cd "$(dirname "$0")/.."
export CLOUDSDK_CORE_PROJECT=underthehudson
region=us-central1
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked python -m unittest discover -s tests
ctx=$(mktemp -d)
trap 'rm -r "$ctx"' EXIT
cp Dockerfile main.py pyproject.toml requirements.txt "$ctx/"
git ls-files -z src | tar -cf - --null -T - | tar -xf - -C "$ctx"
tag="staging-$(date +%s)"
img="$region-docker.pkg.dev/underthehudson/gcf-artifacts/summarize-all:$tag"
gcloud builds submit "$ctx" --region="$region" --timeout=1200s --tag="$img"
STAGING_IMAGE_TAG="$tag" scripts/terraform_apply.sh apply
# Keep subsequent plans pinned to the image just deployed.
sed -E "s/^(image_tag[[:space:]]*=).*/\1 \"$tag\"/" staging.tfvars > "$ctx/new.tfvars"
cp "$ctx/new.tfvars" staging.tfvars
