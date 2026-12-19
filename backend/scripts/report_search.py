"""Score saved search rankings and render comparison charts without model dependencies."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "evaluation" / "v2"
METHODS = ("keyword", "bm25", "dense", "hybrid")
LABELS = ("Keyword", "BM25", "Dense", "Hybrid")


def verified_cases(data, run):
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    if digest != run["dataset"]:
        raise ValueError("Dataset fingerprint mismatch")
    cases = data["cases"]
    if [c["id"] for c in cases] != [r["id"] for r in run["rows"]]:
        raise ValueError("Missing or reordered queries")
    for case, row in zip(cases, run["rows"]):
        for method in METHODS:
            names = row["ranks"][method]
            if (
                len(names) > 5
                or len(names) != len(set(names))
                or set(names) - data["documents"].keys()
            ):
                raise ValueError("Invalid ranking")
        scored = {**case, "ranks": row["ranks"]}
        scored["reference"] = scored.pop("answer")
        if "answer" in row:
            scored.update(answer=row["answer"], citations=row["citations"])
        yield scored


def interval(hits, total):
    """Wilson score interval for a binomial proportion (nominal 95%)."""
    z = 1.96
    p = hits / total
    center = hits + z**2 / 2
    spread = z * math.sqrt(total * p * (1 - p) + z**2 / 4)
    return (center - spread) / (total + z**2), (center + spread) / (total + z**2)


def rank(row, method):
    hits = row["ranks"][method]
    (gold,) = row["expected"]
    return hits.index(gold) + 1 if gold in hits else 0


def metrics(rows, method):
    ranks = [rank(row, method) for row in rows if row["type"] == "answerable"]
    first = ranks.count(1)
    n = len(ranks)
    return dict(
        n=n,
        first=first,
        top5=sum(bool(r) for r in ranks),
        mrr=sum(1 / r for r in ranks if r) / n,
        ci=interval(first, n),
        both=sum(
            set(row["expected"]) <= set(row["ranks"][method])
            for row in rows
            if row["type"] == "ambiguous"
        ),
        returned=sum(bool(row["ranks"][method]) for row in rows if row["type"] == "unsupported"),
    )


def summary(data, rows):
    answerable = [r for r in rows if r["type"] == "answerable"]
    print(
        "| Method | First | Top 5 | MRR@5 | First · 95% interval | All alternatives | Unsupported with hits |"
    )
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    ambiguous = sum(r["type"] == "ambiguous" for r in rows)
    missing = sum(r["type"] == "unsupported" for r in rows)
    for method, label in zip(METHODS, LABELS):
        m = metrics(rows, method)
        lo, hi = m["ci"]
        print(
            f"| {label} | {m['first']}/{m['n']} | {m['top5']}/{m['n']} | {m['mrr']:.3f} | {lo:.0%}–{hi:.0%} | {m['both']}/{ambiguous} | {m['returned']}/{missing} |"
        )
    print("\n| First result by slice | Keyword | BM25 | Dense | Hybrid |")
    print("| --- | ---: | ---: | ---: | ---: |")
    groups = {}
    for row in answerable:
        (name,) = row["expected"]
        cross = data["documents"][name]["language"] != row["language"]
        for key in (
            row["language"],
            Path(name).suffix,
            "cross-language" if cross else "same-language",
        ):
            groups.setdefault(key, []).append(row)
    for key, group in sorted(groups.items()):
        cells = [f"{sum(rank(r, m) == 1 for r in group)}/{len(group)}" for m in METHODS]
        print("| " + key + " | " + " | ".join(cells) + " |")


def box(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{color}"/>'


def text(x, y, value, size=17, color="#172b3c", weight=500):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(value)}</text>'


def chart(title, subtitle, height):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {height}" role="img" font-family="Arial, sans-serif">',
        f"<title>{escape(title)}</title>",
        box(0, 0, 880, height, "#f5f8fa"),
        text(30, 42, title, 25, weight=700),
        text(30, 72, subtitle, 16, "#43596c"),
    ]


def historical():
    source = (
        (ROOT / "notebooks/research-v1.md")
        .read_text(encoding="utf8")
        .split("# 15. Corrected")[1]
        .split("Important finding:")[0]
    )
    cells = {}
    for size, method, value in re.findall(
        r"\| (small|medium|large) (?:\+ )?([^|]+) \| \**(\d\.\d+)", source
    ):
        cells[method, size] = round(float(value) * 46)
    if len(cells) != 21:
        raise ValueError("Expected 21 historical results")
    svg = chart(
        "How often did the top five contain all required evidence?",
        "Historical DEV  /  46 questions  /  Each cell shows the number of complete results.",
        482,
    )
    for x, label in zip((319, 491, 663), ("192 tokens", "320 tokens", "448 tokens")):
        svg.append(text(x + 22, 113, label, 16, weight=700))
    for i, name in enumerate(
        ("Qwen dense", "E5 dense", "BGE dense", "Qwen hybrid", "E5 hybrid", "BGE hybrid", "BM25")
    ):
        y = 127 + i * 48
        svg.append(text(32, y + 26, name))
        for x, size in zip((319, 491, 663), ("small", "medium", "large")):
            n = cells[name, size]
            color = ["#e4ecf1", "#d3e6e7", "#b5dad7", "#85c6bd", "#51b2a2", "#126757"][n - 41]
            svg.extend(
                [
                    box(x, y, 159, 40, color),
                    text(x + 49, y + 26, f"{n} / 46", 17, "white" if n == 46 else "#102a39", 700),
                ]
            )
    return "\n".join(svg + ["</svg>"])


def comparison(rows):
    svg = chart(
        "Where did the correct source appear?",
        "Synthetic TEST  /  12 answerable questions  /  One passage per document",
        356,
    )
    for x, color, label in [
        (31, "#126757", "Rank 1"),
        (173, "#86cdc1", "Ranks 2–5"),
        (343, "#dce4eb", "Absent from top five"),
    ]:
        svg.extend([box(x, 94, 18, 18, color), text(x + 26, 109, label, 15)])
    for i, (method, label) in enumerate(zip(METHODS, LABELS)):
        y = 135 + 52 * i
        m = metrics(rows, method)
        svg.append(text(31, y + 25, label, 18, weight=700))
        for j in range(m["n"]):
            color = "#126757" if j < m["first"] else "#86cdc1" if j < m["top5"] else "#dce4eb"
            svg.append(box(155 + 45 * j, y, 39, 36, color))
        svg.append(text(712, y + 24, f"{m['first']} of {m['n']} first", 16, weight=700))
    return "\n".join(svg + ["</svg>"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--charts", type=Path)
    args = parser.parse_args()
    run = json.loads(args.run.read_text(encoding="utf8"))
    if run["split"] not in ("test", "dev"):
        parser.error("Unknown split")
    data = json.loads((DATA / (run["split"] + ".json")).read_text(encoding="utf8"))
    rows = list(verified_cases(data, run))
    summary(data, rows)
    if args.charts:
        if run["split"] != "test":
            parser.error("Charts require the test run")
        args.charts.mkdir(parents=True, exist_ok=True)
        for name, content in (("retrieval-v1", historical()), ("retrieval-v2", comparison(rows))):
            (args.charts / (name + ".svg")).write_text(content + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
