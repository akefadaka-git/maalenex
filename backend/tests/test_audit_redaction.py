from app.domains.audit.service import redact_metadata


def test_audit_metadata_redacts_sensitive_keys_recursively():
    result = redact_metadata({
        "action": "booking.created",
        "phone": "+251900000000",
        "nested": {"token": "synthetic-secret", "count": 2},
    })
    assert result["action"] == "booking.created"
    assert result["phone"] == "[REDACTED]"
    assert result["nested"]["token"] == "[REDACTED]"
    assert result["nested"]["count"] == 2


def test_audit_metadata_redacts_sensitive_keys_inside_lists_and_tuples():
    result = redact_metadata({
        "events": [
            {"email": "private@example.test", "status": "ok"},
            ({"access-token": "secret-value"}, {"phone": "+251900000000"}),
        ]
    })
    assert result["events"][0]["email"] == "[REDACTED]"
    assert result["events"][0]["status"] == "ok"
    assert result["events"][1][0]["access-token"] == "[REDACTED]"
    assert result["events"][1][1]["phone"] == "[REDACTED]"


def test_audit_metadata_bounds_depth_collection_size_and_strings():
    nested = {"value": "x" * 900}
    for _ in range(10):
        nested = {"child": nested}
    result = redact_metadata({
        "nested": nested,
        "items": list(range(150)),
    })
    current = result["nested"]
    while isinstance(current, dict) and "child" in current:
        current = current["child"]
    assert current == "[TRUNCATED]"
    assert len(result["items"]) == 101
    assert result["items"][-1] == "[TRUNCATED]"


def test_audit_metadata_does_not_stringify_arbitrary_objects():
    class SecretRepr:
        def __str__(self):
            return "do-not-leak-this-secret"

        __repr__ = __str__

    assert redact_metadata({"unknown": SecretRepr()})["unknown"] == "[UNSUPPORTED]"
    assert redact_metadata({"note": "x" * 900})["note"] == "x" * 512
