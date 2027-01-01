#!/usr/bin/env bash
# Work only with the local staging workspace. Never apply a plan to legacy state.
set -euo pipefail
cd "$(dirname "$0")/.."
action=${1:-plan}
case "$action" in
  plan|apply|import) ;;
  *) echo "Usage: $0 [plan|apply|import]" >&2; exit 2 ;;
esac
if [[ ${ENVIRONMENT:-staging} != staging || ${PROJECT_ID:-underthehudson} != underthehudson || ${REGION:-us-central1} != us-central1 ]]; then
  echo "This wrapper is for underthehudson staging in us-central1 only." >&2
  exit 2
fi

unset TF_WORKSPACE
terraform init -input=false -lockfile=readonly
terraform workspace select -or-create staging
if [[ -z ${GOOGLE_OAUTH_ACCESS_TOKEN:-} ]]; then
  GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token)
  export GOOGLE_OAUTH_ACCESS_TOKEN
fi
args=(-var-file=staging.tfvars)
if [[ $action == import ]]; then
  # An import must never deploy, edit access policies or delete resources.
  plan=$(mktemp)
  ln -s scripts/staging-imports.tf staging-imports.tf
  trap 'unlink staging-imports.tf; rm "$plan"' EXIT
  terraform plan -input=false "${args[@]}" -out="$plan"
  terraform show -json "$plan" | jq -e '
    (.resource_changes | length > 0) and
    all(.resource_changes[]; .change.actions == ["no-op"])' >/dev/null || {
    echo "Import refused because the plan would modify infrastructure." >&2
    exit 1
  }
  terraform apply -input=false "$plan"
  exit
fi

if ! terraform state show module.api.google_cloud_run_v2_service.this >/dev/null; then
  echo "Missing staging state. Restore it or run scripts/terraform_apply.sh import first." >&2
  exit 1
fi
if [[ -n ${STAGING_IMAGE_TAG:-} ]]; then
  [[ $STAGING_IMAGE_TAG =~ ^staging-[0-9]+$ ]] || exit 2
  args+=("-var=image_tag=$STAGING_IMAGE_TAG")
fi
if [[ $action == plan ]]; then
  terraform plan -input=false "${args[@]}"
else
  terraform apply "${args[@]}"
fi
