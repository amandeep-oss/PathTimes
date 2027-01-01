"""Offline GEPA search and paired, uncached inference benchmark."""

import argparse
import json
import random
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import gepa
import requests

from src.llm.summarizer import AREA_RULES

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "evaluation"
SEED = (HERE / "seed.txt").read_text().strip()


def previous_prompt(speed):
    return (HERE / "previous" / f"{speed}.txt").read_text().strip()


def dataset():
    gold = json.loads((HERE / "gold.json").read_text())
    data = []
    for file in sorted((ROOT / "tests/fixtures").glob("ridepath_2026*.json")):
        for row in json.loads(file.read_text()):
            split, ideal, *facts = gold.pop(row["case"])
            data.append(dict(**row, split=split, ideal=ideal, facts=facts))
    if gold:
        raise ValueError("Orphan gold cases")
    return data


def grouped_dataset():
    from datetime import datetime
    from src.llm.group import Group, Update

    rows = json.loads((ROOT / "tests/fixtures/grouped.json").read_text())
    for row in rows:
        latest, *history = [
            Update(
                time=int(datetime.fromisoformat(x["time"]).timestamp() * 1000),
                text=x["text"],
            )
            for x in row["updates"]
        ]
        row["alert"] = Group(latest=latest, history=history).encode()
        row["ideal"] = ". ".join(row["facts"])
    return rows


def score(row, reply, grade, speed):
    result = reply["result"]
    tags = {
        key: (result.get(key) or {}).get(key, [])
        for key in ("affected_lines", "affected_stations")
    }
    match = all(set(row[key]) == set(values) for key, values in tags.items())
    cost = sum(
        float(result.get(key) or 0)
        for key in ("summary_cost", "affected_area_cost", "stadium_cost")
    )
    missing = set(grade["missing"])
    if not missing.issubset(range(1, len(row["facts"]) + 1)):
        raise ValueError("Invalid judge fact index")
    recall = 1 - len(missing) / len(row["facts"])
    cost_target, latency_target = (0.002, 1) if speed == "fast" else (0.01, 4)
    quality = (
        0.30 * grade["accurate"]
        + 0.20 * recall
        + 0.20 * match
        + 0.10 * grade["concise"]
        + 0.05 * grade["readable"]
    )
    efficiency = 0.10 / (1 + cost / cost_target) + 0.05 / (
        1 + reply["seconds"] / latency_target
    )
    passed = grade["accurate"] and match and not missing
    return dict(
        **reply,
        **grade,
        tags=tags,
        exact=match,
        recall=recall,
        cost=cost,
        passed=passed,
        score=quality + efficiency if grade["accurate"] else 0,
    )


class Experiment:
    propose_new_texts = None

    def __init__(self, folder, speed, url, grouped=False):
        self.grouped = grouped
        self.seed = (HERE / "group_seed.txt").read_text().strip() if grouped else SEED
        self.path = folder / speed
        self.path.mkdir(parents=True, exist_ok=True)
        self.speed = speed
        self.url = url
        if url:
            if not re.fullmatch(
                r"https://path-eval-[0-9]+-[a-z0-9-]+\.a\.run\.app", url
            ):
                raise ValueError("Expected a private evaluation service URL")
            name = url.split("//")[1].rsplit("-", 2)[0]
            expected = subprocess.check_output(
                [
                    "gcloud",
                    "run",
                    "services",
                    "describe",
                    name,
                    "--region=us-central1",
                    "--project=underthehudson",
                    "--format=value(status.url)",
                ],
                text=True,
            ).strip()
            if url != expected:
                raise ValueError("Evaluation service does not match this project")
            token = subprocess.check_output(
                ["gcloud", "auth", "print-identity-token"], text=True
            ).strip()
            self.headers = {"Authorization": "Bearer " + token}
        else:
            from evaluation.worker import app

            self.app = app

    def call(self, action, **fields):
        data = dict(action=action, speed=self.speed, **fields)
        if self.url:
            r = requests.post(
                self.url,
                headers=self.headers,
                json=data,
                timeout=190,
                allow_redirects=False,
            )
            r.raise_for_status()
            return r.json()
        with self.app.test_client() as client:
            response = client.post("/", json=data)
            if response.status_code != 200:
                raise RuntimeError("Local evaluation failed")
            return response.get_json()

    def measure(self, row, prompt, phase):
        key = sha256(json.dumps([row, prompt, phase]).encode()).hexdigest()[:16]
        dest = self.path / f"{phase}-{key}.json"
        if dest.exists():
            return json.loads(dest.read_text())
        raw = dest.with_suffix(".raw")
        if not raw.exists():
            answer = self.call(
                "previous" if phase == "previous" else "native",
                text=row["alert"],
                prompt=prompt,
            )
            raw.write_text(json.dumps(answer))
        reply = json.loads(raw.read_text())
        result = reply["result"]
        payload = dict(
            source=row["alert"],
            facts=dict(enumerate(row["facts"], 1)),
            summary=result["text"],
            heading=[result.get("affected_lines"), result.get("affected_stations")],
        )
        verdict = self.call(
            "group_judge" if self.grouped else "judge", text=json.dumps(payload)
        )
        output = dict(
            case=row["case"],
            phase=phase,
            prompt=prompt,
            judge_usage=verdict["usage"],
            **score(row, reply, verdict["grade"], self.speed),
        )
        dest.write_text(json.dumps(output, indent=2))
        print(self.speed, phase, row["case"], round(output["score"], 3), flush=True)
        return output

    def evaluate(self, batch, candidate, capture_traces=False):
        with ThreadPoolExecutor(3) as pool:
            rows = list(
                pool.map(
                    lambda r: self.measure(r, candidate["prompt"], "search"), batch
                )
            )
        traces = [
            dict(
                input=x["alert"],
                expected=x["ideal"],
                facts=x["facts"],
                lines=x["affected_lines"],
                stations=x["affected_stations"],
                actual=y["result"],
                feedback=y["feedback"],
                missing=y["missing"],
                exact=y["exact"],
                usd=y["cost"],
                seconds=y["seconds"],
            )
            for x, y in zip(batch, rows, strict=True)
        ]
        return gepa.EvaluationBatch(
            outputs=rows,
            scores=[r["score"] for r in rows],
            trajectories=traces if capture_traces else None,
        )

    def make_reflective_dataset(self, candidate, eval_batch, components_to_update):
        return {"prompt": eval_batch.trajectories}

    def reflect(self, prompt):
        path = self.path / (
            "revision-" + sha256(prompt.encode()).hexdigest()[:16] + ".json"
        )
        if not path.exists():
            response = self.call(
                "reflect",
                text=f"Optimize for {self.speed} PATH summaries. These fixed rules already apply and need not be repeated: {AREA_RULES} Prioritize factual accuracy, coverage and exact tags, then clarity, brevity, lower token cost and latency.\n"
                + prompt,
            )
            path.write_text(json.dumps(response, indent=2))
        return json.loads(path.read_text())["prompt"].strip()

    def optimize(self, rows, budget):
        result = gepa.optimize(
            seed_candidate={"prompt": self.seed},
            trainset=[r for r in rows if r["split"] == "train"],
            valset=[r for r in rows if r["split"] == "dev"],
            adapter=self,
            reflection_lm=self.reflect,
            max_metric_calls=budget,
            reflection_minibatch_size=3,
            seed=42,
            track_best_outputs=True,
        )
        candidates = result.candidates
        dev = [r for r in rows if r["split"] == "dev"]

        def rank(i):
            scores = [self.measure(r, candidates[i]["prompt"], "search") for r in dev]
            return (
                sum(s["accurate"] for s in scores),
                sum(s["passed"] for s in scores),
                result.val_aggregate_scores[i],
            )

        best = max(range(len(candidates)), key=rank)
        (self.path / "search.json").write_text(
            json.dumps(
                dict(
                    candidates=candidates, scores=result.val_aggregate_scores, best=best
                ),
                indent=2,
            )
        )
        (self.path / "selected.txt").write_text(candidates[best]["prompt"] + "\n")

    def compare(self, rows):
        chosen = (self.path / "selected.txt").read_text().strip()
        jobs = [
            (row, prompt, phase)
            for row in rows
            if row["split"] in ("test", "regression")
            for phase, prompt in [
                ("previous", previous_prompt(self.speed)),
                ("seed", self.seed),
                ("gepa", chosen),
            ]
            if not self.grouped or phase != "previous"
        ]
        random.Random(42).shuffle(jobs)
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda job: self.measure(*job), jobs))
        (self.path / "comparison.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("speed", choices=["fast", "slow"])
    parser.add_argument("--url")
    parser.add_argument("--budget", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--grouped", action="store_true")
    args = parser.parse_args()
    rows = grouped_dataset() if args.grouped else dataset()
    exp = Experiment(args.output, args.speed, args.url, args.grouped)
    # Only resume runs with the same task, scoring rules and evaluation data.
    manifest = exp.path / "manifest.json"
    sources = [
        HERE / name
        for name in ("run.py", "worker.py", "previous_native.py", "seed.txt")
    ]
    if args.grouped:
        sources.append(HERE / "group_seed.txt")
    sources += sorted((HERE / "previous").glob("*.txt"))
    sources += sorted((ROOT / "src/llm").glob("*.py"))
    sources += [ROOT / "src/models.py", ROOT / "uv.lock"]
    signature = dict(
        budget=args.budget,
        dataset=sha256(json.dumps(rows).encode()).hexdigest(),
        sources={
            str(f.relative_to(ROOT)): sha256(f.read_bytes()).hexdigest()
            for f in sources
        },
    )
    if manifest.exists() and json.loads(manifest.read_text()) != signature:
        raise ValueError("Inputs changed. Use a fresh output directory.")
    manifest.write_text(json.dumps(signature, indent=2))
    if not (exp.path / "selected.txt").exists():
        exp.optimize(rows, args.budget)
    exp.compare(rows)
