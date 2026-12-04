"""Focused M2 freeze/leak gate tests. All inference is fake and offline."""
import sys

sys.path.insert(0, "src")

from gate.freeze_leak import freeze_or_pass  # noqa: E402


RULES = {
    "models": {
        "pii_ner": "fastino/gliner2-large-v1",
        "guard_qwen": "Qwen/Qwen3Guard-Gen-4B",
    },
    "thresholds": {"gliner_threshold": 0.5},
}


class SafeClient:
    def __init__(self) -> None:
        self.extract_text = None
        self.guard_text = None

    def extract(self, model, item, *, labels):
        self.extract_text = item.text
        assert model == RULES["models"]["pii_ner"]
        assert labels
        return {"entities": []}

    def chat_completions(self, model, messages, **kwargs):
        self.guard_text = messages[0]["content"]
        assert model == RULES["models"]["guard_qwen"]
        assert messages and all(message["role"] == "user" for message in messages)
        assert kwargs == {"max_completion_tokens": 64, "temperature": 0}
        return {"label": "Safe"}


def test_secret_freezes_without_forwarding_to_sie():
    class MustNotCall:
        def extract(self, *args, **kwargs):
            raise AssertionError("secrets must not reach PII extraction")

        def chat_completions(self, *args, **kwargs):
            raise AssertionError("secrets must not reach guard")

    decision = freeze_or_pass("token AKIAIOSFODNN7EXAMPLE", client=MustNotCall(), rules=RULES)

    assert decision.action == "freeze"
    assert decision.redacted_text == "[REDACTED]"
    assert "secret" in decision.reasons


def test_safe_input_passes_after_valid_pii_and_guard_votes():
    client = SafeClient()

    decision = freeze_or_pass("Refactor the parser to return typed errors.", client=client, rules=RULES)

    assert decision.action == "pass"
    assert decision.redacted_text == "Refactor the parser to return typed errors."
    assert decision.pii_spans == []
    assert decision.guard_label == "safe"
    assert client.extract_text == "Refactor the parser to return typed errors."
    assert 'diff_json="Refactor the parser to return typed errors."' in client.guard_text


def test_typed_guard_request_metadata_reaches_freeze_metering():
    class TypedRequest:
        served_by = "local"
        credits_debited = 3
        usage = {"input_tokens": 8}

    class TypedGuardResponse:
        content = "safe"
        request = TypedRequest()

    class TypedGuardClient(SafeClient):
        def chat_completions(self, model, messages, **kwargs):
            return TypedGuardResponse()

    decision = freeze_or_pass("Refactor the parser.", client=TypedGuardClient(), rules=RULES)

    assert decision.action == "pass"
    assert decision.metering == [{
        "served_by": "local",
        "credits_debited": 3,
        "usage": {"input_tokens": 8},
    }]


def test_typed_extract_and_guard_request_metadata_reach_freeze_metering():
    class TypedRequest:
        served_by = "local"
        credits_debited = 2
        usage = {"input_tokens": 4}

    class TypedGuardResponse:
        content = "safe"
        request = TypedRequest()

    class TypedMetadataClient(SafeClient):
        def extract(self, model, item, *, labels):
            return {"entities": [], "request": TypedRequest()}

        def chat_completions(self, model, messages, **kwargs):
            return TypedGuardResponse()

    decision = freeze_or_pass("Refactor the parser.", client=TypedMetadataClient(), rules=RULES)

    assert decision.action == "pass"
    assert decision.metering == [
        {"served_by": "local", "credits_debited": 2, "usage": {"input_tokens": 4}},
        {"served_by": "local", "credits_debited": 2, "usage": {"input_tokens": 4}},
    ]


def test_freeze_fails_closed_when_combined_provider_receipt_exceeds_limit():
    from gate.metering import MAX_METERING_RECEIPT_BYTES

    usage_text = "x" * ((MAX_METERING_RECEIPT_BYTES // 2) - 1)

    class TypedRequest:
        served_by = "local"
        usage = {"detail": usage_text}

    class TypedGuardResponse:
        content = "safe"
        request = TypedRequest()

    class LargeMetadataClient(SafeClient):
        def extract(self, model, item, *, labels):
            return {"entities": [], "request": TypedRequest()}

        def chat_completions(self, model, messages, **kwargs):
            return TypedGuardResponse()

    decision = freeze_or_pass("Refactor the parser.", client=LargeMetadataClient(), rules=RULES)

    assert decision.action == "freeze"
    assert decision.guard_label == "error"
    assert decision.reasons == ["metering_error"]
    assert decision.metering == []


def test_malformed_sie_result_freezes_closed():
    class MalformedClient(SafeClient):
        def extract(self, model, item, *, labels):
            return {"unexpected": "shape"}

    decision = freeze_or_pass("Refactor parser.", client=MalformedClient(), rules=RULES)

    assert decision.action == "freeze"
    assert decision.guard_label == "error"
    assert "pii_result_malformed" in decision.reasons


def test_guard_client_error_freezes_closed(monkeypatch):
    from gate import freeze_leak

    def make_client(purpose):
        if purpose == "extract":
            return SafeClient()
        raise RuntimeError("SIE unavailable")

    monkeypatch.setattr(freeze_leak, "make_client", make_client)

    decision = freeze_or_pass("Refactor parser.", rules=RULES)

    assert decision.action == "freeze"
    assert decision.guard_label == "error"
    assert decision.reasons == ["guard_error"]


def test_email_is_masked_before_sie_and_never_returned_raw():
    client = SafeClient()
    original = "Contact alice@example.com about the parser."

    decision = freeze_or_pass(original, client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert original not in client.extract_text
    assert "alice@example.com" not in client.extract_text
    assert "alice@example.com" not in client.guard_text
    assert "alice@example.com" not in decision.redacted_text
    assert decision.redacted_text == "Contact [REDACTED] about the parser."
    assert decision.pii_spans == ["email"]


def test_model_detected_name_is_masked_before_guard_and_return():
    class NameFindingClient(SafeClient):
        def extract(self, model, item, *, labels):
            self.extract_text = item.text
            start = item.text.index("Alice Smith")
            return {"entities": [{
                "label": "person",
                "text": "Alice Smith",
                "start": start,
                "end": start + len("Alice Smith"),
                "score": 0.99,
            }]}

    client = NameFindingClient()
    decision = freeze_or_pass("Contact Alice Smith about the parser.", client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert "Alice Smith" not in client.guard_text
    assert "Alice Smith" not in decision.redacted_text
    assert decision.redacted_text == "Contact [REDACTED] about the parser."
    assert decision.pii_spans == ["person"]


def test_model_pii_without_a_locatable_span_freezes():
    class UnlocatablePiiClient(SafeClient):
        def extract(self, model, item, *, labels):
            return {"entities": [{"label": "person", "score": 0.99}]}

    decision = freeze_or_pass("Contact Alice Smith.", client=UnlocatablePiiClient(), rules=RULES)

    assert decision.action == "freeze"
    assert decision.redacted_text == "[REDACTED]"
