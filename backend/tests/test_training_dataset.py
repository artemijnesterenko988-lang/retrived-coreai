from training.prepare_dataset import split_for_record, validate_record


def valid_record():
    return {
        "source_id": "test-001",
        "license": "CC0-1.0",
        "license_status": "approved",
        "category": "python",
        "messages": [
            {"role": "user", "content": "Write a safe example."},
            {"role": "assistant", "content": "Here is the example."},
        ],
    }


def test_valid_record_is_accepted():
    record, errors = validate_record(valid_record(), 1)
    assert errors == []
    assert record is not None
    assert record["source_id"] == "test-001"


def test_unapproved_license_is_rejected():
    row = valid_record()
    row["license_status"] = "unknown"
    record, errors = validate_record(row, 1)
    assert record is None
    assert any("license_status" in error for error in errors)


def test_secret_like_content_is_rejected():
    row = valid_record()
    row["messages"][1]["content"] = "token sk-abcdefghijklmnopqrstuvwxyz012345"
    record, errors = validate_record(row, 1)
    assert record is None
    assert any("secret" in error for error in errors)


def test_invalid_role_type_is_rejected_without_crashing():
    row = valid_record()
    row["messages"][0]["role"] = []
    record, errors = validate_record(row, 1)
    assert record is None
    assert errors


def test_split_is_deterministic():
    row, errors = validate_record(valid_record(), 1)
    assert not errors
    assert split_for_record(row, "seed-a") == split_for_record(row, "seed-a")
