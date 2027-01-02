import json
from pathlib import Path


def test_near_miss_dataset_schema_and_balance():
    path = Path("evals/golden_near_miss.json")
    cases = json.loads(path.read_text(encoding="utf-8"))
    assert len(cases) >= 5
    for c in cases:
        assert {"id", "question", "expected_abstain", "category"} <= set(c.keys())
        assert isinstance(c["expected_abstain"], bool)
    abstentions = [c for c in cases if c["expected_abstain"]]
    assert len(abstentions) >= 3
