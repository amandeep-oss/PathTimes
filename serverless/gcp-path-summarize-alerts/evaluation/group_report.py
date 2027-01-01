"""Portable paired report for grouped GEPA runs. No model calls."""

import json
import sys
from html import escape as h
from pathlib import Path

from evaluation.report import MODELS, labels, totals
from evaluation.run import grouped_dataset

HEADER = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PATH • Grouped alerts</title>
<style>
body{background:#f1f4f7;color:#142a46;font:16px/1.5 system-ui;margin:0 auto;padding:4vw;max-width:1090px}
h1{letter-spacing:-.045em;font-size:clamp(32px,5vw,55px);margin:4px 0}h2{margin:0 0 8px}
article,header{background:white;border-radius:15px;padding:24px;margin:20px 0}
header{border-top:7px solid #0246a3}
b,summary,a{color:#004da6}summary{cursor:pointer}small,footer{color:#445d76}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums}
td,th{padding:9px;text-align:right;border-bottom:1px solid #dfe5eb}td:first-child,th:first-child{text-align:left}
section{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:8px 0 18px}
section div{padding:14px;background:#f3f6f9;border-radius:9px}section div+div{background:#ecf8f6}
p{margin:8px 0 12px}.bad{color:#a43e08}details p{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:650px){section{grid-template-columns:1fr}article,header{padding:16px}}
</style>
<header><b>UNDER THE HUDSON &nbsp; / &nbsp; MODEL EVALUATION</b>
<h1>Grouped PATH alerts</h1>
<p>Each pair uses the same current update and up to three prior messages. The existing app shows agency copy for these groups. The comparison below tests the first grouped prompt against GEPA’s selection.</p>
<div style="overflow:auto"><table><tr><th>Model and prompt</th><th>Strict pass</th><th>Supported</th><th>Exact tags</th><th>Facts kept</th><th>Mean USD</th><th>Median</th></tr>"""


def render(folder):
    cases = {r["case"]: r for r in grouped_dataset() if r["split"] == "test"}
    pages = [HEADER]
    pairs = {}
    prompts = {}
    for speed, model in MODELS.items():
        d = folder / speed
        data = json.loads((d / "comparison.json").read_text())
        assert len(data) == 2 * len(cases)
        for phase, label in (("seed", "Starter"), ("gepa", "GEPA")):
            rows = [r for r in data if r["phase"] == phase]
            assert {r["case"] for r in rows} == set(cases)
            if phase == "gepa":
                assert all(
                    r["prompt"] == (d / "selected.txt").read_text().strip()
                    for r in rows
                )
            prompts[model + " / " + label] = rows[0]["prompt"]
            for row in rows:
                pairs[row["case"], speed, phase] = row
            t = totals(rows)
            print(model, label, t)
            pages.append(
                f"""<tr><td>{model} / {label}</td><td>{t["passed"]}/{t["n"]}</td><td>{t["accurate"]}/{t["n"]}</td><td>{t["exact"]}/{t["n"]}</td><td>{t["coverage"]:.0%}</td><td>${t["mean_usd"]:.6f}</td><td>{t["median_s"]:.3f} s</td></tr>"""
            )
    pages.append("""</table></div><p><small>Six training incidents, three for selection and ten for testing. One uncached generation per cell. GPT-6.2 Sol assessed support and required facts against manually labeled references. Strict passes require both and exact route and station sets. Tag errors here are model outputs before Android applies the latest route heading. Cost uses configured token prices. Timing excludes queueing, judging, client and network overhead outside the evaluation worker.</small></p>
    <details><summary>Compare prompts</summary>""")
    for title, prompt in prompts.items():
        pages.append(f"<h3>{h(title)}</h3><p>{h(prompt)}</p>")
    pages.append("</details></header>")
    for case, r in cases.items():
        latest, *history = r["updates"]
        pages.append(f"""<article><small>{h(latest["time"][:10])} &nbsp; / &nbsp; {labels(r)}</small>
        <h2>{h(case.replace("-", " ").capitalize())}</h2><b>Latest PATH message</b><p>{h(latest["text"])}</p>
        <details><summary>Sources, {len(history)} previous updates and grading criteria</summary>""")
        for u in r["updates"]:
            pages.append(
                f"""<p><a href="{h(u["url"])}">{h(u["time"])}</a> &nbsp; {h(u["text"])}</p>"""
            )
        pages.append(
            "<b>Required facts</b><ul>"
            + "".join(f"<li>{h(f)}</li>" for f in r["facts"])
            + "</ul></details>"
        )
        for speed, model in MODELS.items():
            pages.append(f"<h3>{model}</h3><section>")
            for phase, label in (("seed", "Before GEPA"), ("gepa", "After GEPA")):
                x = pairs[case, speed, phase]
                result = "Pass" if x["passed"] else "Review"
                issues = []
                if not x["exact"]:
                    issues.append("Expected tags: " + labels(r))
                if not x["accurate"]:
                    issues.append(h(x["feedback"]))
                issues.extend(h(r["facts"][i - 1]) + " missing" for i in x["missing"])
                pages.append(f"""<div><b>{label} · {result}</b><p>{h(x["result"]["text"])}</p>
                <small>{labels(x["tags"])}<br>${x["cost"]:.6f} · {x["seconds"]:.3f} s</small>
                <aside class="bad">{"<br>".join(issues)}</aside></div>""")
            pages.append("</section>")
        pages.append("</article>")
    pages.append(
        """<footer>Sources include an unofficial 2025 PATHAlerts mirror (mirror timestamps in UTC) and the Dec 31, 2026 RidePATH feed (Eastern time). The feed rotates. Incident boundaries and facts are human-authored evaluation labels. The Newark network case appeared in earlier single-alert evaluations. These scores measure this small grouped comparison only.</footer></html>"""
    )
    return "".join(pages)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    (folder / "grouped.html").write_text(render(folder))
