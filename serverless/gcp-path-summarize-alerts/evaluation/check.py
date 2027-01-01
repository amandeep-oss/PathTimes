"""Offline promotion checks. Review new misses even when aggregate totals tie."""

import json
import sys
from pathlib import Path


def regressions(data):
    issues = []
    for speed, item in data["models"].items():
        before = {r["case"]: r for r in item["rows"] if r["phase"] == "previous"}
        after = {r["case"]: r for r in item["rows"] if r["phase"] == "gepa"}
        if not before or set(before) != set(after) or set(after) != set(data["cases"]):
            raise ValueError("Comparison is incomplete")
        for case, r in after.items():
            if not r["accurate"]:
                issues.append(f"{speed} {case} has a factual flag")
            if not r["exact"]:
                issues.append(f"{speed} {case} has incorrect area tags")
            if r["missing"]:
                issues.append(f"{speed} {case} is missing essential facts")
        for key in ("mean_usd", "median_s"):
            if item["summary"]["gepa"][key] > item["summary"]["previous"][key]:
                issues.append(f"{speed} {key} increased")
    return issues


if __name__ == "__main__":
    issues = regressions(json.loads(Path(sys.argv[1]).read_text()))
    for issue in issues:
        print(issue)
    sys.exit(int(bool(issues)))
