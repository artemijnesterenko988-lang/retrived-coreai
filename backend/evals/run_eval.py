"""Reference-based offline grader for COREVA model evaluation predictions.

Input: one JSON object per line with case_id and answer.
This tool does not call a model or execute generated code. It scores responses
against deterministic gold references and required assertions.
"""
import argparse
import json
import re
from pathlib import Path


def normalize(value: str) -> str:
    return re.sub(r"\\s+", " ", value.strip())


def grade(case: dict, answer: str) -> dict:
    reference = case["reference_answer"]
    if case.get("exact_match"):
        passed = normalize(answer) == normalize(reference)
        return {"passed": passed, "score": 1.0 if passed else 0.0, "criterion": "normalized_exact_match"}
    required = case.get("required_all", [])
    missing = [part for part in required if part.casefold() not in answer.casefold()]
    score = (len(required) - len(missing)) / max(1, len(required))
    return {"passed": not missing, "score": score, "missing": missing, "criterion": "reference_assertions"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(Path(__file__).with_name("cases.jsonl")))
    parser.add_argument("--predictions", required=True, help="JSONL: {case_id, answer}")
    args = parser.parse_args()
    cases = [json.loads(line) for line in Path(args.cases).read_text().splitlines() if line.strip()]
    predictions = {row["case_id"]: row["answer"] for row in
                   (json.loads(line) for line in Path(args.predictions).read_text().splitlines() if line.strip())}
    results = []
    for case in cases:
        answer = predictions.get(case["id"])
        result = grade(case, answer or "") if answer is not None else {"passed": False, "score": 0.0, "missing_prediction": True}
        results.append({"case_id": case["id"], "category": case["category"], **result})
    total = sum(row["score"] for row in results) / max(1, len(results))
    print(json.dumps({"score": round(total, 4), "passed": sum(r["passed"] for r in results),
                      "total": len(results), "results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
