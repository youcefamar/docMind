import json
from xml.etree import ElementTree

import pytest
from scripts.evaluate_search import build, evaluate
from scripts.report_search import (
    DATA,
    METHODS,
    ROOT,
    comparison,
    historical,
    interval,
    metrics,
    verified_cases,
)
from tests.test_dense_index import KeywordEmbedder


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf8"))


def test_fixture_contract_and_split_isolation():
    seen = set()
    for split in ("dev", "test"):
        data = read(f"{split}.json")
        documents = data["documents"]
        keys = [*documents, *(d["text"] for d in documents.values())]
        for case in data["cases"]:
            keys.extend([case["id"], case["query"]])
            assert set(case["expected"]) <= documents.keys()
            assert len(case["expected"]) == len(set(case["expected"]))
            assert case["language"] in {"ar", "en", "fr"}
            assert case["type"] == {0: "unsupported", 1: "answerable"}.get(
                len(case["expected"]), "ambiguous"
            )
        assert len(keys) == len(set(keys))
        assert not seen.intersection(keys)
        seen.update(keys)


def test_dev_runs_offline_through_office_extraction(tmp_path):
    data = read("dev.json")
    engine, names = build(tmp_path, data["documents"], KeywordEmbedder())
    assert set(names.values()) == set(data["documents"])
    row = evaluate(engine, names, data["cases"][0])
    assert row["ranks"]["keyword"] == ["cabin.txt"]
    assert row["ranks"]["bm25"] == ["cabin.txt"]
    assert set(row["ranks"]) == set(METHODS)


def test_metrics_keep_ambiguous_and_unanswerable_out_of_hit_rate():
    def row(kind, gold, hits):
        return dict(type=kind, expected=gold, ranks={"dense": hits})

    scores = metrics(
        [
            row("answerable", ["x"], ["x"]),
            row("answerable", ["x"], ["z", "x"]),
            row("answerable", ["x"], []),
            row("ambiguous", ["x", "y"], ["x", "y"]),
            row("ambiguous", ["x", "y"], ["x"]),
            row("unsupported", [], ["z"]),
        ],
        "dense",
    )
    assert (scores["n"], scores["first"], scores["top5"]) == (3, 1, 2)
    assert scores["mrr"] == 0.5
    assert scores["both"] == scores["returned"] == 1
    assert interval(12, 12)[0] == pytest.approx(0.7575, abs=0.001)


@pytest.mark.parametrize("split", ["dev", "test"])
def test_saved_runs_match_inputs_and_source_labels(split):
    data = read(split + ".json")
    run = read(split + "-run.json")
    rows = list(verified_cases(data, run))
    assert run["split"] == split
    for row in rows:
        assert ("answer" in row) == row["review"]
        for label, file in row.get("citations", {}).items():
            assert row["ranks"]["hybrid"][int(label[1:]) - 1] == file
            assert f"[{label}]" in row["answer"]
    if split == "test":
        for name, rendered in [("retrieval-v1", historical()), ("retrieval-v2", comparison(rows))]:
            ElementTree.fromstring(rendered)
            assert (ROOT / "docs" / "assets" / (name + ".svg")).read_text(
                encoding="utf8"
            ).strip() == rendered
    data["cases"][0]["query"] = "changed"
    with pytest.raises(ValueError, match="fingerprint"):
        list(verified_cases(data, run))
