"""Produce a self-contained comparison from saved GEPA runs, without API calls."""

import json
import sys
from html import escape
from pathlib import Path
from statistics import mean, median

from evaluation.check import regressions
from evaluation.run import dataset, SEED, previous_prompt
from src.llm.summarizer import AREA_RULES, RULES

MODELS = {"fast": "Helium · minimal", "slow": "Astra · medium"}
PHASES = {
    "previous": "Before · prior GEPA",
    "seed": "Area fix · starter",
    "gepa": "After · new GEPA run",
}


def totals(rows):
    return dict(
        n=len(rows),
        **{
            key: sum(r[key] for r in rows)
            for key in ("passed", "exact", "accurate", "concise", "readable")
        },
        coverage=mean(r["recall"] for r in rows),
        mean_usd=mean(r["cost"] for r in rows),
        median_s=median(r["seconds"] for r in rows),
        mean_s=mean(r["seconds"] for r in rows),
    )


def collect(folder):
    cases = {r["case"]: r for r in dataset() if r["split"] in ("test", "regression")}
    data = dict(cases=cases, rules=RULES + "\n" + AREA_RULES, seed=SEED, models={})
    for speed in MODELS:
        d = folder / speed
        search = json.loads((d / "search.json").read_text())
        rows = json.loads((d / "comparison.json").read_text())
        chosen = search["candidates"][search["best"]]["prompt"]
        assert len(rows) == len(cases) * 3
        summary = {}
        for phase, expected in [
            ("previous", previous_prompt(speed)),
            ("seed", SEED),
            ("gepa", chosen),
        ]:
            subset = [r for r in rows if r["phase"] == phase]
            assert {r["case"] for r in subset} == set(cases)
            assert all(
                r["prompt"] == expected and r["cost"] > 0 and r["seconds"] > 0
                for r in subset
            )
            summary[phase] = totals(subset)
        trials = [json.loads(f.read_text()) for f in d.glob("search-*.json")]
        revisions = [json.loads(f.read_text()) for f in d.glob("revision-*.json")]
        judge = sum(
            (
                2 * r["judge_usage"]["input_tokens"]
                + 10 * r["judge_usage"]["output_tokens"]
            )
            / 1e6
            for r in trials + rows
        )
        reflection = sum(
            (8 * r["usage"]["input_tokens"] + 40 * r["usage"]["output_tokens"]) / 1e6
            for r in revisions
        )
        data["models"][speed] = dict(
            search=search,
            previous=RULES + "\n" + previous_prompt(speed),
            splits={
                split: {
                    phase: totals(
                        [
                            r
                            for r in rows
                            if r["phase"] == phase
                            and cases[r["case"]]["split"] == split
                        ]
                    )
                    for phase in PHASES
                }
                for split in ("test", "regression")
            },
            proposals=len(revisions),
            evaluations=len(trials),
            summary=summary,
            rows=rows,
            spend=dict(
                search=sum(r["cost"] for r in trials),
                comparison=sum(r["cost"] for r in rows),
                judge=judge,
                reflection=reflection,
            ),
        )
    return data


def labels(tags):
    return escape(
        " · ".join(tags["affected_lines"] + tags["affected_stations"]) or "No area tags"
    )


def render(data):
    out = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PATH | GEPA comparison</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui;background:#f3f5f8;color:#192c43;margin:auto;padding:4vw;max-width:1290px}
header,section{margin-bottom:36px}h1,h2,h3{line-height:1.15;letter-spacing:-.03em;margin:12px 0}h1{font-size:clamp(34px,5vw,58px)}p{max-width:88ch;margin:10px 0}small,b,summary{font-size:14px;font-weight:650;color:#395778}table{background:white;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:10px;border-bottom:1px solid #e3e8ed;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#193551;color:white}section{border-top:2px solid #193551;padding-top:15px}div{overflow:auto}article{background:white;padding:18px;border-radius:9px;display:flex;flex-direction:column;min-width:0}article p{flex-grow:1}article:last-child,tr.after{background:#e0f3ee}aside{white-space:pre-line;overflow-wrap:anywhere}summary{cursor:pointer}details{margin:12px 0}main{display:grid;gap:12px;grid-template-columns:repeat(3,1fr)}em{color:#a0401a;font-style:normal;font-weight:650}span{font-size:14px;color:#526982}button{font:inherit;padding:8px 20px;border-radius:24px;background:white;color:#224666;border:1px solid #bccbd9;margin:4px;cursor:pointer}button[aria-pressed=true]{background:#193551;color:white}nav{position:sticky;top:0;background:#f3f5f8;padding:8px 0;z-index:1}
@media(max-width:800px){main{grid-template-columns:1fr}table{font-size:14px}button{font-size:13px;padding:6px 10px}}@media print{nav{display:none}section{break-inside:avoid}body{font-size:11px}}
select{padding:9px;font:inherit;color:#193551;border:1px solid #bccbd9;border-radius:8px}tr.group td{text-align:left;background:#dce4ee;color:#193551;font-weight:bold}section{scroll-margin-top:100px}</style>
<header><small>PATH TIMES &nbsp; / &nbsp; OFFLINE EVALUATION</small><h1>PATH alerts · Area extraction</h1>
<p>Twelve new real notices test generalization. Six previously reviewed notices check regressions, including the replacement shuttle. Each model ran once per notice per version. The first column reruns the previous native pipeline. The next two use revised extraction with a starter prompt and with the GEPA selection.</p>
<p><b>Strict pass</b> requires exact route and station sets, every listed fact and no unsupported claim. GPT-6.2 Sol graded the facts and wording without model or phase labels. Tags use exact set equality. Coverage averages each notice’s fraction of retained facts.</p>
<p>Cost is estimated USD per alert from token usage. Latency measures inference inside the inference worker, excluding queueing, HTTP transit to the service and grading. No Firestore cache or stadium searches. The source dates are feed timestamps or Android cache dates. This small sample gives directional estimates.</p></header>
<nav><button aria-pressed="true" data-choice="all">Both models</button><button data-choice="fast">Helium</button><button data-choice="slow">Astra</button><select aria-label="Alert set" id="set"><option value="all">All alerts</option><option value="test">New holdout</option><option value="regression">Prior six</option><option value="flags">After · flagged only</option></select></nav>"""
    ]
    issues = regressions(data)
    if issues:
        out.append(
            "<details><summary>Review before deployment · %s flags</summary><ul>"
            % len(issues)
        )
        out.extend(f"<li>{escape(issue)}</li>" for issue in issues)
        out.append("</ul></details>")
    out.append(
        f"<details><summary>Shared starter instruction</summary><aside>{escape(data['rules'] + chr(10) + data['seed'])}</aside></details>"
    )
    for speed, model in MODELS.items():
        item = data["models"][speed]
        search = item["search"]
        decision = (
            "The starter won selection. The middle and final columns repeat the same instructions independently."
            if search["best"] == 0
            else "GEPA selected a revised instruction over the starter."
        )
        out.append(
            f'<section data-speed="{speed}"><h2>{model}</h2><p>{decision}</p><div><table><tr><th>Pipeline</th><th>Strict pass</th><th>Supported</th><th>Exact tags</th><th>Coverage</th><th>Mean cost</th><th>Median</th><th>Mean</th></tr>'
        )
        for title, metrics in [
            ("New holdout", item["splits"]["test"]),
            ("Prior six", item["splits"]["regression"]),
            ("All alerts", item["summary"]),
        ]:
            out.append(f'<tr class="group"><td colspan="8">{title}</td></tr>')
            for phase, name in PHASES.items():
                a = metrics[phase]
                out.append(
                    f"""<tr class="{"after" if phase == "gepa" else ""}"><td>{name}</td><td>{a["passed"]}/{a["n"]}</td><td>{a["accurate"]}/{a["n"]}</td><td>{a["exact"]}/{a["n"]}</td><td>{a["coverage"]:.1%}</td><td>${a["mean_usd"]:.6f}</td><td>{a["median_s"]:.2f}s</td><td>{a["mean_s"]:.2f}s</td></tr>"""
                )
        prompt = search["candidates"][search["best"]]["prompt"]
        out.append(
            f"""</table></div><p>{item["proposals"]} revisions proposed · {item["evaluations"]} unique search evaluations · validation score {search["scores"][0]:.3f} → {search["scores"][search["best"]]:.3f}</p><details><summary>Previous instruction</summary><aside>{escape(item["previous"])}</aside></details><details><summary>Selected instruction</summary><aside>{escape(data["rules"] + chr(10) + prompt)}</aside></details></section>"""
        )
    for i, (case, gold) in enumerate(data["cases"].items(), 1):
        subset = "New holdout" if gold["split"] == "test" else "Prior six"
        failures = " ".join(
            speed
            for speed, item in data["models"].items()
            if any(
                r["case"] == case and r["phase"] == "gepa" and not r["passed"]
                for r in item["rows"]
            )
        )
        observed = (
            "Cached " + gold["cached_on"]
            if "cached_on" in gold
            else "Posted " + gold["posted_at"][0][:10]
        )
        out.append(
            f"""<section data-set="{gold["split"]}" data-flags="{failures}"><small>{i:02} &nbsp; / &nbsp; {subset} &nbsp; / &nbsp; {observed} &nbsp; / &nbsp; Expected · {labels(gold)}</small><h2>{escape(case.replace("-", " ").capitalize())}</h2><b>Original notice</b><aside>{escape(gold["alert"])}</aside><details><summary>Reference summary and essential facts</summary><p>{escape(gold["ideal"])}</p><ol>"""
        )
        out.extend(f"<li>{escape(f)}</li>" for f in gold["facts"])
        out.append("</ol></details>")
        for speed, model in MODELS.items():
            out.append(f'<div data-speed="{speed}"><h3>{model}</h3><main>')
            for phase, name in PHASES.items():
                r = next(
                    row
                    for row in data["models"][speed]["rows"]
                    if row["case"] == case and row["phase"] == phase
                )
                flags = []
                if not r["exact"]:
                    flags.append("Tag mismatch")
                if not r["accurate"]:
                    flags.append("Factual flag")
                if r["missing"]:
                    flags.append("Missing facts " + ", ".join(map(str, r["missing"])))
                status = (
                    "<em>" + " · ".join(flags) + "</em>" if flags else "<b>Pass</b>"
                )
                out.append(
                    f"""<article><b>{name}</b><span>{labels(r["tags"])}</span><p>{escape(r["result"]["text"])}</p>{status}<span>${r["cost"]:.6f} · {r["seconds"]:.2f}s</span><details><summary>Judge feedback</summary>{escape(r["feedback"])}</details></article>"""
                )
            out.append("</main></div>")
        out.append("</section>")
    out.append(
        """<script>
let model="all";
const filter=document.querySelector('#set');
function update(){
 for(const x of document.querySelectorAll('[data-speed]'))x.hidden=model!=='all'&&x.dataset.speed!==model;
 for(const y of document.querySelectorAll('button'))y.setAttribute('aria-pressed',String(y.dataset.choice===model));
 for(const x of document.querySelectorAll('[data-set]')){
  const flags=x.dataset.flags;
  x.hidden=filter.value==='flags'?!(model==='all'?flags:flags.includes(model)):filter.value!=='all'&&x.dataset.set!==filter.value;
 }
}
filter.onchange=update;
for(const b of document.querySelectorAll('button')) b.onclick=()=>{model=b.dataset.choice;update()};
</script></html>"""
    )
    return "".join(out)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    data = collect(path)
    (path / "results.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
    (path / "report.html").write_text(render(data))
