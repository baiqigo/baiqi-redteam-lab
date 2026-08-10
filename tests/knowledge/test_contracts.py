from __future__ import annotations

import pytest

from opentgtylab_knowledge.contracts import KnowledgeRecord, LicenseStatus, Provenance, RecordStatus
from opentgtylab_knowledge.ids import canonical_json, normalize_relative_path, stable_id
from opentgtylab_knowledge.validation import contains_secret, redact_mapping, validate_record


def test_canonical_serialization_and_stable_ids_are_order_independent():
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})
    assert stable_id("record", {"b": 1, "a": 2}) == stable_id("record", {"a": 2, "b": 1})


@pytest.mark.parametrize("value", ["../secret", "C:/secret", "\\\\server\\share", "/absolute", "a/../b"])
def test_relative_paths_reject_escapes(value):
    with pytest.raises(ValueError):
        normalize_relative_path(value)


def test_secret_detection_and_redaction():
    source = {"Authorization": "Bearer abcdefghijklmnopqrstuvwxyz", "safe": "ok"}
    assert contains_secret(source)
    assert redact_mapping(source)["Authorization"] == "<REDACTED>"
    assert contains_secret("api_key=sk_live_1234567890abcdef")
    assert "sk_live" not in redact_mapping("api_key=sk_live_1234567890abcdef")


def test_confirmed_record_cannot_be_blocker_text():
    record = KnowledgeRecord(
        record_id="record-1", kind="finding", title="blocked", content="WAF_BLOCK",
        status=RecordStatus.CONFIRMED, provenance=Provenance("case", "cases/demo"),
        license_status=LicenseStatus.UNKNOWN,
    )
    with pytest.raises(ValueError):
        validate_record(record)
