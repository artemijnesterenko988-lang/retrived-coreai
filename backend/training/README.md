# COREVA training data preparation

This directory prepares a clean supervised-fine-tuning (SFT) dataset. It does **not** download a base model, access a GPU, or start training.

## 1. Add approved examples

Create a JSONL file (one JSON object per line). Each record must include provenance and license metadata:

```json
{"source_id":"coreva-original-0001","license":"CC0-1.0","license_status":"approved","category":"python","messages":[{"role":"user","content":"Write a function that doubles an integer."},{"role":"assistant","content":"def double(value: int) -> int:\n    return value * 2"}]}
```

Only use examples you created or have verified permission to use for model training. Set `license_status` to `approved` only after that review. Do not copy the existing evaluation cases into training data; keep holdout evaluation isolated. Never include API keys, passwords, private user data, or confidential project information.

## 2. Prepare deterministic splits

From the repository root:

```bash
python backend/training/prepare_dataset.py \
  --input backend/training/my_dataset.jsonl \
  --output-dir backend/training/prepared
```

The script uses only the Python standard library. It validates required fields, message roles, obvious secret patterns, and duplicate conversations. It then writes `train.jsonl`, `validation.jsonl`, `test.jsonl`, and `manifest.json`.

The split is deterministic for the same data and seed. Small datasets may produce empty validation or test splits; that is expected and means more reviewed examples are needed before training.

## 3. Current limits

- Metadata checks cannot prove that a license permits training; review the original terms yourself.
- Secret-pattern checks are only a basic filter, not a complete privacy scanner.
- This prepares data only. No training framework or GPU dependency is installed by this step.
- Do not use the test split for training or prompt tuning.
