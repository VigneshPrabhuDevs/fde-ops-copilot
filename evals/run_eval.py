from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

API_URL = "http://localhost:8000/query"
TOP_K = 3
MIN_RECALL_AT_K = 0.80
MIN_MRR = 0.70


def compute_recall_at_k(retrieved: list[tuple[str, int]], expected: set[tuple[str, int]], k: int) -> float:
    if not expected:
        return 1.0
    hits = set(retrieved[:k]) & expected
    return len(hits) / len(expected)


def compute_reciprocal_rank(retrieved: list[tuple[str, int]], expected: set[tuple[str, int]]) -> float:
    if not expected:
        return 1.0
    for rank, item in enumerate(retrieved, start=1):
        if item in expected:
            return 1.0 / rank
    return 0.0


def query_api(question: str, top_k: int = TOP_K) -> tuple[dict, float]:
    payload = json.dumps({"question": question, "top_k": top_k}).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    latency_ms = (time.perf_counter() - t0) * 1000.0
    return data, latency_ms


def main() -> int:
    dataset_path = Path("evals/golden_dataset.json")
    cases = json.loads(dataset_path.read_text())

    recalls: list[float] = []
    rrs: list[float] = []
    latencies: list[float] = []
    abstention_results: list[bool] = []

    print(f"{'ID':<28} {'CAT':<15} {'REC@3':>6} {'RR':>6} {'LAT(ms)':>8}  TOP_MATCH")
    print("-" * 88)

    for case in cases:
        data, latency_ms = query_api(case["question"], top_k=TOP_K)
        latencies.append(latency_ms)

        citations = data.get("citations", [])
        retrieved = [(c["source_filename"], int(c["page_number"])) for c in citations]
        expected = {(e["source_filename"], int(e["page_number"])) for e in case["expected_sources"]}

        top_info = f"{retrieved[0][0]}:p{retrieved[0][1]}" if retrieved else "NONE"

        if case.get("should_abstain"):
            abstained_ok = bool(data.get("abstained")) and len(citations) == 0
            status = "PASS" if abstained_ok else "FAIL"
            abstention_results.append(abstained_ok)
            print(f"{case['id']:<28} {case['category']:<15} {'N/A':>6} {'N/A':>6} {latency_ms:>8.1f}  abstained={status}")
            continue

        rec = compute_recall_at_k(retrieved, expected, k=TOP_K)
        rr = compute_reciprocal_rank(retrieved, expected)
        recalls.append(rec)
        rrs.append(rr)

        print(f"{case['id']:<28} {case['category']:<15} {rec:>6.2f} {rr:>6.2f} {latency_ms:>8.1f}  {top_info}")

    avg_recall = sum(recalls) / len(recalls) if recalls else 0.0
    mrr = sum(rrs) / len(rrs) if rrs else 0.0
    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0

    print("-" * 88)
    print(f"Summary -> Recall@{TOP_K}: {avg_recall:.3f} | MRR: {mrr:.3f} | Avg Latency: {avg_latency:.1f} ms")

    abstention_ok_all = all(abstention_results)
    print(f"Abstention checks: {sum(abstention_results)}/{len(abstention_results)} passed")
    passed = avg_recall >= MIN_RECALL_AT_K and mrr >= MIN_MRR and abstention_ok_all
    if not passed:
        print(f"GATE FAILED (targets: Recall@{TOP_K} >= {MIN_RECALL_AT_K}, MRR >= {MIN_MRR})")
        return 1

    print("GATE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
