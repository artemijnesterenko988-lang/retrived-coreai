"""Validate and split COREVA SFT JSONL data without third-party dependencies.

Input records must include:
  source_id, license, license_status="approved", category, messages
Messages use the standard {role, content} shape.
This script never downloads data or starts model training.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ALLOWED_ROLES = {"system", "user", "assistant"}
REQUIRED_FIELDS = {"source_id", "license", "license_status", "category", "messages"}
SECRET_PATTERNS = [
    re.compile(r"(?i)\bsk-[a-z0-9_-]{16,}\b"),
    re.compile(r"(?i)\bgh[pousr]_[a-z0-9]{20,}\b"),
    re.compile(r"(?i)\b(cv|api)[_-](live|prod)?[_-]?[a-z0-9]{20,}\b"),
    re.compile(r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]


def canonical_messages(messages: list[dict[str, str]]) -> str:
    return json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def validate_record(row: Any, line_number: int) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    if not isinstance(row, dict):
        return None, [f"line {line_number}: record must be a JSON object"]

    missing = sorted(REQUIRED_FIELDS - row.keys())
    if missing:
        errors.append(f"line {line_number}: missing fields: {', '.join(missing)}")
    if missing:
        return None, errors

    for field in ("source_id", "license", "category"):
        if not isinstance(row[field], str) or not row[field].strip():
            errors.append(f"line {line_number}: {field} must be a non-empty string")

    if row["license_status"] != "approved":
        errors.append(f"line {line_number}: license_status must be 'approved'")

    messages = row["messages"]
    if not isinstance(messages, list) or len(messages) < 2:
        errors.append(f"line {line_number}: messages must contain at least two turns")
        return None, errors

    roles: list[str] = []
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            errors.append(f"line {line_number}: message {index} must be an object")
            continue
        role, content = message.get("role"), message.get("content")
        if not isinstance(role, str) or role not in ALLOWED_ROLES:
            errors.append(f"line {line_number}: message {index} has unsupported role")
        else:
            roles.append(role)
        if not isinstance(content, str) or not content.strip():
            errors.append(f"line {line_number}: message {index} content must be non-empty text")
            continue
        if any(pattern.search(content) for pattern in SECRET_PATTERNS):
            errors.append(f"line {line_number}: possible secret detected in message {index}")

    if "user" not in roles or "assistant" not in roles:
        errors.append(f"line {line_number}: conversation needs user and assistant messages")
    if errors:
        return None, errors

    clean = {
        "source_id": row["source_id"].strip(),
        "license": row["license"].strip(),
        "category": row["category"].strip(),
        "messages": messages,
    }
    return clean, []


def split_for_record(record: dict[str, Any], seed: str) -> str:
    key = canonical_messages(record["messages"])
    digest = hashlib.sha256(f"{seed}:{key}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 100
    if bucket < 90:
        return "train"
    if bucket < 95:
        return "validation"
    return "test"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Input JSONL file")
    parser.add_argument("--output-dir", required=True, help="Directory for split JSONL files")
    parser.add_argument("--seed", default="coreva-v1", help="Stable split seed")
    args = parser.parse_args()

    source = Path(args.input)
    output_dir = Path(args.output_dir)
    if not source.is_file():
        parser.error(f"input file does not exist: {source}")

    valid: list[dict[str, Any]] = []
    errors: list[str] = []
    seen: set[str] = set()
    duplicates = 0

    for line_number, raw in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"line {line_number}: invalid JSON ({exc.msg})")
            continue
        record, record_errors = validate_record(row, line_number)
        errors.extend(record_errors)
        if record is None:
            continue
        fingerprint = hashlib.sha256(canonical_messages(record["messages"]).encode("utf-8")).hexdigest()
        if fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)
        valid.append(record)

    if errors:
        print(json.dumps({"status": "rejected", "errors": errors, "valid_before_write": len(valid)},
                         ensure_ascii=False, indent=2))
        return 2
    if not valid:
        print(json.dumps({"status": "rejected", "error": "no valid records found"}, ensure_ascii=False))
        return 2

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}
    categories: Counter[str] = Counter()
    for record in valid:
        splits[split_for_record(record, args.seed)].append({"messages": record["messages"]})
        categories[record["category"]] += 1

    output_dir.mkdir(parents=True, exist_ok=True)
    file_hashes: dict[str, str] = {}
    for split_name, records in splits.items():
        path = output_dir / f"{split_name}.jsonl"
        payload = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records)
        path.write_text(payload, encoding="utf-8")
        file_hashes[path.name] = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    manifest = {
        "status": "prepared",
        "seed": args.seed,
        "input": source.name,
        "records": len(valid),
        "duplicates_removed": duplicates,
        "split_counts": {name: len(items) for name, items in splits.items()},
        "category_counts": dict(sorted(categories.items())),
        "sha256": file_hashes,
        "note": "Review source provenance and licenses manually; this is a format/metadata gate, not legal advice or a privacy audit.",
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
