# PATH alert summaries on Cloud Run

Android calls the staging API when the developer option for AI summaries is enabled.
The API returns cached GPT-6.3 Astra (medium reasoning) results first. On a miss it queues a background
upgrade and returns a cached or newly generated Gemini Helium (minimal thinking) summary.
The fast cache lasts five minutes and the upgraded cache lasts one day.
Gemini calls use the global Vertex endpoint. Cloud Run and Cloud Tasks run in
`us-central1` in project `underthehudson`.

## Manage staging

Use Terraform 1.7 or later, authenticated gcloud, Git, uv and jq. Run the
following commands from this directory. The wrappers select the local
`staging` workspace for `underthehudson` in `us-central1`.

- `scripts/terraform_apply.sh plan` checks the running configuration. This is
  also the default when the script receives no arguments.
- `scripts/terraform_apply.sh apply` shows and applies infrastructure changes
  after confirmation. It uses the existing image pinned in `staging.tfvars`.
- `scripts/deploy_staging.sh` runs offline checks, builds the runtime Python
  sources with Cloud Build and uses Terraform to deploy the same image to
  the private worker and the public API. Review the plan before approving.
  Keep the resulting image tag change in `staging.tfvars` with the release.
  Regenerate dependencies when needed with
  `uv export --no-dev --frozen --format requirements-txt --no-hashes --output-file requirements.txt`.

State lives in `terraform.tfstate.d/staging/terraform.tfstate` and is excluded
from Git and builds. Use one working copy for updates. For recovery, restore
the local staging state or run `scripts/terraform_apply.sh import` in a clean
workspace with the deployed tag and settings. This reads the existing resources
and refuses to apply a plan that would change infrastructure. Never reuse
the old single-service state for this configuration.

Terraform manages the services, three identities, role grants, queue and
required API enablement. The existing Firestore database, Artifact Registry
repository, Secret Manager secret and legacy source bucket remain external.
The old source archive and local build provisioner are no longer used.

## Staging services

- `summarize-all-staging` exposes health and GET/POST `/summarize` publicly.
  The Android client uses `https://summarize-all-staging-wthdafgtpq-uc.a.run.app/`
  with query parameters `text` and `cache_key_prefix=b`. Live requests can incur
  model charges. Never send secrets or personal information.
- `summarize-worker-staging` requires Cloud Run invocation rights for all routes.
  It receives POST `/pro-worker` and hosts the GET/POST `/cache` viewer.
  Only this service mounts Secret Manager's `openai-api-key` version 1.
  Set `openai_secret_version` in `staging.tfvars` when rotating.
- Both use the default Firestore database and the existing `gcf-artifacts`
  repository. The API and worker identities (`path-staging-api` and
  `path-staging-worker`) have datastore.user and aiplatform.user.
  The API can enqueue on `staging-summarize-pro` and act as `path-staging-caller`
  for Cloud Tasks OIDC. The caller can invoke the worker. The queue allows
  two concurrent dispatches, one per second, with three attempts per task.
  Repeated requests share a task name within each five-minute window.

## Inspect staging

Use an authenticated operator account to proxy the private cache viewer,
then open http://localhost:8080/cache in a local browser. POST deletes entries.

```sh
gcloud run services proxy summarize-worker-staging --project underthehudson --region us-central1
```

The public health endpoint should return HTTP 200. A request to `/summarize`
without text returns 400. A valid request returns a structured `result` with
`text`, `affected_lines`, `affected_stations` and cost estimates. The top-level
`llm_type` is `fast` or `slow`. Check Cloud Run logs for `summarize_complete`,
`pro_task_enqueued` and `cache_store_expensive` to trace an upgrade.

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

## 2026 RidePATH evaluation cases

Keep one representative per rider impact or extraction problem. The `case`
field names the distinction each notice tests. Replace a representative
when a clearer one appears. Changes to dates, station names, platform
numbers or wording alone do not warrant another case.

Use `--include-ridepath-2026` with `scripts/run_gepa.py` for the `area` or
`elevator_area` target. This adds cases only to the final comparison. It
skips exact matches in that target's existing training and validation data.
GEPA uses live model calls. The offline unit tests validate the fixtures
and the selection logic without calling a model.

- `tests/fixtures/ridepath_2026.json` contains selected Dec 31 notices returned by
  the Android app's RidePATH `AppContent/fetch?contentKey=PathAlert` request
  on Jan 1, 2027 UTC. Identical posts share a list of Eastern publication times.
- `tests/fixtures/ridepath_2026_cache.json` contains January and February
  inputs from the staging Firestore summary caches under the Android
  `b:` prefix. These are app-processed texts. `cached_on` is the earliest
  observed cache date in New York time, not the original posting date.
  The cache does not independently verify the origin of each input.

Expected lines and stations are manually assigned evaluation labels.
An elevator case lists only stations with an elevator status change.
For example, a notice directing riders to working elevators during an
escalator outage has no affected elevator station. In general notices,
a named stop added or skipped is affected, while route endpoints alone
and suggested alternatives do not count.

## One-call pipeline and offline GEPA

The native worker makes one schema-constrained request per tier using the
original input and the model-specific instruction in `src/llm/prompts/`.
Area extraction is included in the summary price, so the separate area fee
is zero. The premium stadium lookup remains an additional step. DSPy and
LiteLLM are development dependencies used by the older component benchmarks.
The deployment script packages only the native runtime.

The end-to-end benchmark uses 30 real notices across three fixture files.
The 12 additional cases in `tests/fixtures/ridepath_2026_holdout.json`
come from the same Android cache as the January and February inputs above.
The cache date is an observation date. Some formats recur across sets.
The original six comparison notices are now regression cases because they
informed the replacement-service fix. Report them separately from the 12
new holdouts. No evaluation notice is used for search or prompt selection.
`evaluation/gold.json` gives the split, reference wording and essential facts
for each case. These references were authored for this benchmark. They are
not agency-approved summaries. The 23 task-specific examples used by older
GEPA scripts remain separate. Eight notices feed reflection, four select
prompts and 18 are withheld until the comparison. The new holdout measures
generalization within this library, not future performance on unseen formats.

Run from this directory with authorized Vertex application credentials,
`PROJECT_ID` and `OPENAI_API_KEY` available to the process. Both searches
make billable calls. The local evaluation worker uses Flask's in-process
test client. Never expose it on the Android service.

```sh
run="build/gepa-$(date +%s)"
uv run --locked python -m evaluation.run fast --budget 40 --output "$run"
uv run --locked python -m evaluation.run slow --budget 40 --output "$run"
uv run --locked python -m evaluation.report "$run"
uv run --locked python -m evaluation.check "$run/results.json"
```

Reuse the same directory to resume an interrupted run. Start a fresh one
for independent samples. The commands above set a 40-metric-call stopping budget,
checked between iterations. Repeated prompt/case pairs reuse saved results
within the same phase. The three final phases each make fresh calls in
shuffled order. Use `results.json` for raw data and `report.html` for review.
Neither command deploys a prompt.

Astra proposes revisions. Sol scores unsupported claims, missing facts,
readability and brevity without the model or pipeline name. We compare tags
by exact set equality. Any factual flag scores zero. Otherwise the weights
are 30% factual support, 20% essential fact coverage, 20% exact tags, 10%
brevity, 5% readability, 10% cost and 5% latency. The last two scores decay
as 1/(1 + measurement/target). Helium targets $0.002 and 1 s, Astra $0.01
and 4 s. Selection prioritizes supported results, then strict passes, then
weighted validation score. The check exits nonzero on any held-out factual
flag, missing fact, incorrect tag set, increased average cost or increased
median latency. Review failures before promotion. Never tune on the final
evaluation cases and then claim a fresh holdout result.

## Comparing area extraction changes

The previous pipeline (`evaluation/previous_native.py` and the frozen
`evaluation/previous/` prompts) reproduces the first native GEPA run. The
starter and selected phases both use the updated area rules and local
replacement-stop extraction. Both consume the same input as the previous
pipeline. No phase calls the public API or reads the summary cache.
The report separates fresh holdout results, regression results and combined
results. A selected prompt can equal the starter when GEPA finds no better
candidate. In that case the last two columns are independent samples of
the same instructions.

The replacement-service check only augments a multi-stop shuttle itinerary
in a suspension or replacement notice. It removes inferred route tags when
the notice gives no separate route evidence. Other extraction still depends
on the model. Cache versions include both the rules and the parser.

## Grouped alerts

Android groups updates before requesting summaries. The feed supplies no incident ID.
The app compares route sets, causes and incident locations. It closes a sequence at normal
service recovery and splits on conflicts or ambiguity. The maximum gap between consecutive
messages is 90 minutes, shortened to 45 for route follow-ups without a matching cause.
Freeform messages use their first sentence. The rules favor separate cards when evidence
is weak. They can still split a changing incident or merge two similar disruptions.

For an incident, POST JSON to `/summarize?cache_key_prefix=b`. Both `latest` and
`history` are required. Each update has a publication time in Unix milliseconds and
the full text before title extraction. Send up to three older updates, newest first.
The existing GET contract is unchanged. An example request body follows.

```json
{
  "latest": {"time": 1798765260000, "text": "NWK-WTC resuming normal service. The earlier network communication problem has been resolved at NWK."},
  "history": [{"time": 1798764000000, "text": "NWK-WTC delays continue. Network communication issue train removed from service at NWK."}]
}
```

The validated payload is serialized with a reserved group prefix for both caches and
Cloud Tasks. The inference fingerprint includes both group prompts. The latest notice
controls replacement-stop extraction and stadium enrichment. The app keeps the current
route heading, expands all originals (including the latest) and renders the original
group during loading or on failure. A tier upgrade appears on refresh.

### Group evaluation

The shared Android and Python fixture `tests/fixtures/grouped.json` contains 55
messages across 19 manually reconstructed sequences. Eighteen sequences come from
the [unofficial PATHAlerts mirror](https://bsky.app/profile/pathalerts.unofficialbots.com)
in November and December 2025. Each includes source links and mirror publication times,
which can lag the agency timestamps. The mirror reply prefix and trailing dot filler
were trimmed. The Newark network sequence comes directly from the rolling RidePATH
feed on December 31, 2026 and overlaps earlier single-message evaluations.
The grouped split keeps all messages of each incident together. Six sequences train,
three select prompts and ten test. Labels reflect current rider impact. A location
mentioned only as the site of a line disruption does not receive a station tag.

Run with the same credentials as the single-alert comparison above.

```sh
run="build/groups-$(date +%s)"
for tier in fast slow; do
  uv run --locked python -m evaluation.run "$tier" --grouped --budget 36 --output "$run"
done
uv run --locked python -m evaluation.group_report "$run"
```

Open `grouped.html` in the output directory. The starter and selected phases share
the fixed latest-update instructions. Both use fresh model calls. The prior app
skipped these groups entirely. Review cost, latency and factual failures before
copying selected prompts to `src/llm/prompts/group_{fast,slow}.txt`.
