# GCP Summarize Function (Vertex + Firestore + Terraform)

Serverless HTTP Cloud Function that summarizes text with Gemini and caches results in Firestore. Includes Terraform for staging/prod deployments, TTL-based caching, and an async “pro” worker triggered via Cloud Tasks.

## Prereqs
- gcloud CLI authenticated (`gcloud auth login`).
- Application Default Credentials for Terraform: `gcloud auth application-default login` **or** pass an access token (below).
- Terraform 1.6+ (uses the globally installed `terraform` binary).
- Firestore Native database exists in the project.
- Secret Manager secret with your OpenAI key (default name `openai-api-key`):
  ```
  gcloud secrets create openai-api-key --replication=automatic
  echo -n "$OPENAI_API_KEY" | gcloud secrets versions add openai-api-key --data-file=-
  ```
  Override the secret name via `-var="openai_api_key_secret=your-secret-name"` if you prefer a different name.

## Python deps (local dev/testing)
```
uv sync   # installs into .venv from pyproject.toml (uses .python-version for 3.11)
source .venv/bin/activate
uv run pyright          # type check
uv run basedpyright     # stricter type check
uv run ruff check       # lint
uv run ruff format      # format (safe because it formats in place)
```

## Deploy (single-build Cloud Run)
```
# Build once, deploy single Cloud Run service (summarize, pro-worker, cache)
scripts/terraform_apply.sh   # full apply
# Set NO_EXPORT_REQS=1 if deps didn't change.
```
Endpoints:
- Summarize: `<run_service_uri>/summarize`
- Pro worker (Cloud Tasks target): `<run_service_uri>/pro-worker`
- Cache viewer: `<run_service_uri>/cache`
Outputs include:
- `function_url` (summarize HTTP endpoint)
- `cache_function_url` (cache viewer)
- `run_service_uri` (Cloud Run service)
- `source_bucket`
- `pro_queue` (Cloud Tasks queue for pro worker)

## Browser test
```
https://us-central1-underthehudson.cloudfunctions.net/summarize-staging?text=Your%20text%20here
```
Returns JSON with fields: `input`, `summary`, `cached`, `model`, `ttl_seconds`, `upgrading_to_expensive` (when applicable).

Response also includes `result`, which follows the Pydantic model:
```
AlertSummaryContainer(
  text: str,
  affected_stations: AffectedStations | None,  # {affected_stations: [PathStation]}
  affected_lines: AffectedLines | None,        # {affected_lines: [PathLine]}
  summary_cost: Decimal | None,
  affected_area_cost: Decimal | None,
)
```

## Prod deployment
Use a separate workspace/state and environment label:
```
# Export requirements.txt first (same as staging) before applying.
terraform workspace new prod || terraform workspace select prod
GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token) terraform apply \
  -auto-approve \
  -var="project_id=underthehudson" \
  -var="region=us-central1" \
  -var="environment=prod"
```

## API tips
- `cache_key_prefix` query/body param busts cache (e.g., `?text=...&cache_key_prefix=demo123`).
- Cheap call returns immediately and enqueues pro upgrade; re-call with the same prefix to see cached responses.

## Logs and tracing
- Cloud Run service name is suffixed by workspace (e.g., `summarize-staging`). View recent LLM call logs:
  ```
  gcloud logging read 'resource.type="cloud_run_revision" resource.labels.service_name="summarize-staging" textPayload:"llm_call"' --limit=20 --format="value(textPayload)"
  ```
- Filter all request events:
  ```
  gcloud logging read 'resource.type="cloud_run_revision" resource.labels.service_name="summarize-staging" textPayload:"request_complete"' --limit=20 --format="value(textPayload)"
  ```

## Notes
- APIs enabled automatically: Cloud Functions, Run, Artifact Registry, Cloud Build, Vertex AI, Firestore, Cloud Tasks.
- Buckets are environment-scoped and auto-destroyed with state (`force_destroy=true`).
- Function names are suffixed with `environment` (e.g., `summarize-staging`, `summarize-pro-worker-staging`).
- If you prefer ADC instead of an access token, run `gcloud auth application-default login` once locally.

## Stadium alerts and cache versions

The fast response uses the standard summarizer. For Sports Illustrated Stadium
or Red Bull Arena notices, the background worker also searches schedules using
the existing OpenAI key. It allows up to two built-in tool calls. If the model
identifies an event with a matching search source, the worker adds its name,
type, Eastern start time and Harrison station. Missing credentials, ambiguous
matches and search failures leave the standard summary intact.

The cache viewer shows estimated USD per stored result for summary generation,
affected areas and any stadium search, with a link to the event source when
available. A dash means no estimate was recorded. These are estimates based on
configured token and search rates, not a billing ledger. See
[OpenAI pricing](https://developers.openai.com/api/docs/pricing/) when updating rates.

At startup the backend fingerprints the model code, prompts, settings and
response schema. Both Firestore tiers use the fingerprint after any manual
prefixes. A new version triggers fresh generation without deleting old records.
The worker skips obsolete tasks. Stadium keys also include the Eastern date,
and HTTP freshness ends by midnight Eastern. Existing device caches refresh
independently.

Run the offline tests with `uv run --locked python -m unittest discover -s tests`.
