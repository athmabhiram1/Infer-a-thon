"""Prewarm SIE models. Honors 503 PROVISIONING via wait_for_capacity. Never cold-call demo."""
from sie_sdk import SIEClient

MODELS = ["BAAI/bge-m3", "BAAI/bge-reranker-v2-m3", "urchade/gliner_multi-v2.1",
          "superlinked/pii-redact", "Qwen/Qwen3Guard-Gen-4B", "Qwen/Qwen3.5-4B"]


def main(base_url: str = "http://localhost:8080", timeout_s: int = 420) -> None:
    client = SIEClient(base_url)
    for m in MODELS:
        try:
            client.wait_for_capacity("l4", model=m, timeout_s=timeout_s)
            print(f"warm ok: {m}")
        except Exception as e:  # fail-closed: surface, never silently skip
            print(f"warm FAIL: {m}: {e}")
            raise


if __name__ == "__main__":
    main()
