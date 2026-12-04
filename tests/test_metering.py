"""Pure provider-metadata validation tests; no SDK or HTTP required."""
import sys

sys.path.insert(0, "src")

from gate.metering import (  # noqa: E402
    MAX_METADATA_DEPTH,
    MAX_METADATA_ITEMS,
    MAX_METADATA_VALUE_BYTES,
    MAX_METERING_CALLS,
    MAX_METERING_RECEIPT_BYTES,
    json_safe_copy,
    request_metadata,
    sanitize_metering,
)


def test_json_safe_copy_accepts_value_just_under_limit_and_rejects_over_limit():
    just_under = "x" * (MAX_METADATA_VALUE_BYTES - 3)
    over_limit = "x" * MAX_METADATA_VALUE_BYTES

    assert json_safe_copy(just_under) == just_under
    assert json_safe_copy(over_limit) is None


def test_sanitize_metering_rejects_too_many_calls():
    receipt = {"calls": [{"served_by": "local"}] * (MAX_METERING_CALLS + 1)}
    assert sanitize_metering(receipt) is None


def test_sanitize_metering_drops_unapproved_usage_before_receipt_size_check():
    usage_text = "x" * ((MAX_METERING_RECEIPT_BYTES // 2) - 1)
    receipt = {"calls": [
        {"served_by": "local", "usage": {"detail": usage_text}},
        {"served_by": "local", "usage": {"detail": usage_text}},
    ]}

    assert sanitize_metering(receipt) == {
        "calls": [{"served_by": "local"}, {"served_by": "local"}]
    }


def test_json_safe_copy_rejects_excessive_depth_and_nonfinite_values():
    value: object = "leaf"
    for _ in range(MAX_METADATA_DEPTH + 1):
        value = {"nested": value}

    assert json_safe_copy(value) is None
    assert json_safe_copy({"rate": float("nan")}) is None


def test_sanitize_metering_preserves_normal_usage():
    usage = {"input_tokens": 8, "breakdown": {"cached": 1}, "modes": ["guard"]}
    receipt = {"calls": [{"served_by": "local", "credits_debited": 3, "usage": usage}]}

    assert sanitize_metering(receipt) == {
        "calls": [{
            "served_by": "local",
            "credits_debited": 3,
            "usage": {"input_tokens": 8},
        }]
    }


def test_sanitize_metering_drops_unapproved_usage_metadata_but_keeps_counters():
    receipt = {
        "served_by": "local",
        "credits_debited": 2,
        "usage": {
            "input_tokens": 8,
            "debug_echo": "provider diagnostic text",
            "nested": {"detail": "must not persist"},
        },
    }

    assert sanitize_metering(receipt) == {
        "served_by": "local",
        "credits_debited": 2,
        "usage": {"input_tokens": 8},
    }


def test_sanitize_metering_preserves_approved_numeric_usage_counters_only():
    usage = {
        "input_tokens": 8,
        "output_tokens": 5,
        "prompt_tokens": 7,
        "completion_tokens": 4,
        "total_tokens": 11,
        "credits_charged": 2,
        "pairs": 3,
        "content_input_tokens": 6,
        "debug_echo": "provider diagnostic text",
        "unknown_counter": 9,
        "breakdown": {"cached": 1},
    }

    assert sanitize_metering({"usage": usage}) == {
        "usage": {
            "input_tokens": 8,
            "output_tokens": 5,
            "prompt_tokens": 7,
            "completion_tokens": 4,
            "total_tokens": 11,
            "credits_charged": 2,
            "pairs": 3,
            "content_input_tokens": 6,
        }
    }


def test_sanitize_metering_drops_json_safe_but_semantically_invalid_fields():
    receipt = {
        "served_by": "local",
        "upstream": ["not-a-route"],
        "fallback_reason": 7,
        "credits_debited": "3",
        "usage": ["not-a-map"],
    }

    assert sanitize_metering(receipt) == {"served_by": "local"}


def test_json_safe_copy_rejects_oversized_mapping_key_before_encoding():
    oversized_key = "x" * MAX_METADATA_VALUE_BYTES
    assert json_safe_copy({oversized_key: "value"}) is None


def test_json_safe_copy_rejects_nested_item_count_over_limit():
    usage = {f"field_{index}": index for index in range(MAX_METADATA_ITEMS + 1)}
    assert json_safe_copy({"usage": usage}) is None


def test_sanitize_metering_drops_huge_credits_without_dropping_valid_fields():
    huge_credits = 10 ** 10000
    receipt = {"served_by": "local", "credits_debited": huge_credits}
    assert sanitize_metering(receipt) == {"served_by": "local"}


def test_request_metadata_rejects_single_call_over_combined_receipt_limit():
    value = "x" * ((MAX_METERING_RECEIPT_BYTES // 2) - 1)
    response = {"request": {
        "served_by": "local",
        "upstream": value,
        "fallback_reason": value,
    }}

    assert request_metadata(response) is None
