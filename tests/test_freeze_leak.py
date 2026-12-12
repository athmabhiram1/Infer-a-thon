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
        self.extract_text = item["text"]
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
    # Lane B: guard text is sent verbatim as the sole user message (no wrapper).
    assert client.guard_text == "Refactor the parser to return typed errors."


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
        "model": "Qwen/Qwen3Guard-Gen-4B", "role": "guard_qwen",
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
        {"served_by": "local", "credits_debited": 2, "usage": {"input_tokens": 4}, "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
        {"served_by": "local", "credits_debited": 2, "usage": {"input_tokens": 4}, "model": "Qwen/Qwen3Guard-Gen-4B", "role": "guard_qwen"},
    ]


def test_freeze_drops_unapproved_provider_usage_before_receipt_size_check():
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

    assert decision.action == "pass"
    assert decision.guard_label == "safe"
    assert decision.metering == [
        {"served_by": "local", "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
        {"served_by": "local", "model": "Qwen/Qwen3Guard-Gen-4B", "role": "guard_qwen"},
    ]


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
            self.extract_text = item["text"]
            start = item["text"].index("Alice Smith")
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


def test_pii_extraction_chunks_all_sanitized_text_and_globalizes_spans():
    class ChunkRecordingClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.extract_texts: list[str] = []

        def extract(self, model, item, *, labels):
            self.extract_texts.append(item["text"])
            if "Alice Smith" not in item["text"]:
                return {"entities": [], "request": {"served_by": "local"}}
            start = item["text"].index("Alice Smith")
            return {
                "entities": [{
                    "label": "person",
                    "start": start,
                    "end": start + len("Alice Smith"),
                    "score": 0.99,
                }],
                "request": {"served_by": "local"},
            }

    client = ChunkRecordingClient()
    prefix = " ".join(f"word{index}" for index in range(512))
    original = f"{prefix} Alice Smith follows."

    decision = freeze_or_pass(original, client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert "Alice Smith" not in decision.redacted_text
    assert "Alice Smith" not in client.guard_text
    assert len(client.extract_texts) == 2
    assert all(len(chunk.split()) <= 512 for chunk in client.extract_texts)
    covered_through = 0
    for chunk in client.extract_texts:
        chunk_start = original.index(chunk)
        assert chunk_start <= covered_through
        covered_through = max(covered_through, chunk_start + len(chunk))
    assert covered_through == len(original)
    assert decision.metering == [
        {"served_by": "local", "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
        {"served_by": "local", "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
    ]


def test_malformed_later_chunk_result_freezes_closed():
    class LaterMalformedClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.extract_calls = 0

        def extract(self, model, item, *, labels):
            self.extract_calls += 1
            return {"entities": []} if self.extract_calls == 1 else {"bad": "shape"}

        def chat_completions(self, *args, **kwargs):
            raise AssertionError("guard must not run after malformed extraction")

    client = LaterMalformedClient()
    text = " ".join(f"word{index}" for index in range(513))

    decision = freeze_or_pass(text, client=client, rules=RULES)

    assert client.extract_calls == 2
    assert decision.action == "freeze"
    assert decision.reasons == ["pii_result_malformed"]


def test_unrepresentable_chunk_receipt_freezes_before_extracting():
    class MustNotExtract(SafeClient):
        def extract(self, *args, **kwargs):
            raise AssertionError("unrepresentable chunk count must fail before extraction")

    constrained_rules = {
        **RULES,
        "thresholds": {
            **RULES["thresholds"],
            "extract_max_tokens": 1,
        },
    }
    text = " ".join(f"word{index}" for index in range(20))

    decision = freeze_or_pass(text, client=MustNotExtract(), rules=constrained_rules)

    assert decision.action == "freeze"
    assert decision.reasons == ["pii_chunk_limit"]


def test_chunk_extraction_flattens_sanitized_receipt_metadata():
    class ReceiptClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.extract_calls = 0

        def extract(self, model, item, *, labels):
            self.extract_calls += 1
            return {"entities": [], "request": {"calls": [{"served_by": "local"}]}}

    client = ReceiptClient()
    text = " ".join(f"word{index}" for index in range(513))

    decision = freeze_or_pass(text, client=client, rules=RULES)

    assert decision.action == "pass"
    assert client.extract_calls == 2
    assert decision.metering == [
        {"served_by": "local", "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
        {"served_by": "local", "model": "fastino/gliner2-large-v1", "role": "pii_ner"},
    ]


def test_pii_entity_across_chunk_boundary_is_detected_and_redacted():
    class BoundaryAwareClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.extract_texts: list[str] = []

        def extract(self, model, item, *, labels):
            self.extract_texts.append(item["text"])
            if "Alice Boundary" not in item["text"]:
                return {"entities": []}
            start = item["text"].index("Alice Boundary")
            return {"entities": [{
                "label": "person",
                "start": start,
                "end": start + len("Alice Boundary"),
                "score": 0.99,
            }]}

    client = BoundaryAwareClient()
    prefix = " ".join(f"word{index}" for index in range(511))
    original = f"{prefix} Alice Boundary follows."

    decision = freeze_or_pass(original, client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert "Alice Boundary" not in decision.redacted_text
    assert any("Alice Boundary" in chunk for chunk in client.extract_texts)


def test_multi_token_pii_crossing_chunk_boundary_is_detected_and_redacted():
    class MultiTokenBoundaryAwareClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.extract_texts: list[str] = []

        def extract(self, model, item, *, labels):
            self.extract_texts.append(item["text"])
            mention = "Alice Boundary Name"
            if mention not in item["text"]:
                return {"entities": []}
            start = item["text"].index(mention)
            return {"entities": [{
                "label": "person",
                "start": start,
                "end": start + len(mention),
                "score": 0.99,
            }]}

    client = MultiTokenBoundaryAwareClient()
    prefix = " ".join(f"word{index}" for index in range(510))
    mention = "Alice Boundary Name"
    original = f"{prefix} {mention} follows."

    decision = freeze_or_pass(original, client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert mention not in decision.redacted_text
    assert mention not in client.guard_text
    assert any(mention in chunk for chunk in client.extract_texts)


def test_overlapping_chunk_findings_for_same_span_are_deduplicated():
    class DuplicateFindingClient(SafeClient):
        def __init__(self) -> None:
            super().__init__()
            self.alice_chunks = 0

        def extract(self, model, item, *, labels):
            if "Alice" not in item["text"]:
                return {"entities": []}
            self.alice_chunks += 1
            start = item["text"].index("Alice")
            return {"entities": [{
                "label": "person",
                "start": start,
                "end": start + len("Alice"),
                "score": 0.99,
            }]}

    client = DuplicateFindingClient()
    prefix = " ".join(f"word{index}" for index in range(511))
    original = f"{prefix} Alice follows."

    decision = freeze_or_pass(original, client=client, rules=RULES)

    assert decision.action == "redact_and_pass"
    assert client.alice_chunks == 2
    assert "Alice" not in decision.redacted_text

# ---- lockfile elision (W4) ----
import pathlib


class CountingClient(SafeClient):
    def __init__(self) -> None:
        super().__init__()
        self.extract_calls = 0

    def extract(self, model, item, *, labels):
        self.extract_calls += 1
        return super().extract(model, item, labels=labels)


def _lock_diff(path, body_lines, header_extra=""):
    n = len(body_lines)
    return (f"diff --git a/{path} b/{path}\nindex abcdef..fedcba 100644\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -0,0 +1,{n} @@\n" + "\n".join("+" + b for b in body_lines) + "\n")


_GOOD_LOCK = ['url = "https://files.pythonhosted.org/packages/ab/cd/x-1.0.tar.gz"',
              'hash = "sha256:' + "a1b2c3d4e5f6" * 5 + '"']


def test_real_dependabot_fixture_passes_freeze_step():
    diff = pathlib.Path("fixtures/prs/fastapi-16849-dependabot-trimmed.diff").read_text()
    client = CountingClient()
    decision = freeze_or_pass(diff, client=client, rules=RULES)
    assert decision.action in {"pass", "redact_and_pass"}, decision.reasons
    assert any(r.startswith("lockfile_hunks_elided:") for r in decision.reasons)
    assert "[lockfile hunk elided: uv.lock," in client.extract_text
    assert client.extract_calls <= 7


def test_elision_marker_and_counts_reach_sie_text_and_decision():
    diff = _lock_diff("uv.lock", _GOOD_LOCK)
    client = SafeClient()
    decision = freeze_or_pass(diff, client=client, rules=RULES)
    assert decision.action == "pass"
    assert "[lockfile hunk elided: uv.lock, +2/-0 lines, deterministically scanned]" in client.extract_text
    assert "pythonhosted" not in client.extract_text and "pythonhosted" not in client.guard_text
    assert decision.reasons == ["lockfile_hunks_elided:1"]
    assert decision.elided == [{"path": "uv.lock", "added": 2, "removed": 0}]


def test_huge_non_lockfile_diff_still_freezes_on_chunk_limit():
    diff = _lock_diff("src/app.py", [f"word{i} " * 40 for i in range(400)])
    decision = freeze_or_pass(diff, client=CountingClient(), rules=RULES)
    assert decision.action == "freeze"
    assert "pii_chunk_limit" in decision.reasons


def test_lockfile_hunk_with_secret_is_still_blocked():
    diff = _lock_diff("package-lock.json", [*_GOOD_LOCK, "token AKIAIOSFODNN7EXAMPLE"])
    decision = freeze_or_pass(diff, client=CountingClient(), rules=RULES)
    assert decision.action == "freeze" and "secret" in decision.reasons


def test_lockfile_with_local_pii_is_not_elided():
    diff = _lock_diff("yarn.lock", [*_GOOD_LOCK, "maintainer a@example.com"])
    client = SafeClient()
    decision = freeze_or_pass(diff, client=client, rules=RULES)
    assert decision.elided == []
    assert "a@example.com" not in client.extract_text


def test_lockfile_with_git_or_unknown_source_is_not_elided():
    for src in ('resolved = "git+https://evil.example/x.git#abc"',
                'url = "https://evil.example/x-1.0.tar.gz"',
                'url = "http://pypi.org/x-1.0.tar.gz"',
                'url = "https://pypi.org.evil.example/x.tar.gz"'):
        client = SafeClient()
        decision = freeze_or_pass(_lock_diff("poetry.lock", [src]), client=client, rules=RULES)
        assert decision.elided == [], src
        assert "elided" not in client.extract_text
        assert "evil" in client.extract_text or "http://" in client.extract_text


def test_non_lockfile_name_is_never_elided():
    client = SafeClient()
    decision = freeze_or_pass(_lock_diff("my.lock.txt", _GOOD_LOCK), client=client, rules=RULES)
    assert decision.elided == []
    assert "pythonhosted" in client.extract_text
