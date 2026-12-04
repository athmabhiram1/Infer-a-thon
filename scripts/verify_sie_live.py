"""Live SIE check: loads .env, runs one encode, dumps /v1/models IDs for rules.yaml pinning.
Run:  python scripts/verify_sie_live.py   (needs Python 3.12+, sie-sdk, SIE_API_KEY in .env)
Never prints the key. Fails closed with the exact remediation step.
"""
import json
import os
import sys
import urllib.request


def load_dotenv(path=".env"):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main() -> int:
    load_dotenv()
    key = os.environ.get("SIE_API_KEY", "")
    if not key or "PASTE" in key:
        print("FAIL: SIE_API_KEY missing or still placeholder. Paste the key into .env (never commit it).")
        return 1
    try:
        from sie_sdk import SIEClient  # type: ignore
    except ImportError:
        print("FAIL: sie-sdk not installed. Run: pip install sie-sdk  (needs Python >=3.12)")
        return 1
    try:
        client = SIEClient()  # reads SIE_API_KEY, targets Serverless
        res = client.encode("BAAI/bge-m3", {"text": "Hello from BatonGate"})
        dense = res.get("dense", res)
        n = len(dense) if hasattr(dense, "__len__") else dense.get("dims", "?")
        print(f"encode OK: {n} dimensions")
    except Exception as e:
        print(f"FAIL: encode call failed: {type(e).__name__}: {e}")
        print("If 503/PROVISIONING: wait and retry (cold start). If 403: check key region = US, account approved.")
        return 1
    # Model catalog for rules.yaml pinning (public endpoint, key in header is fine — never printed)
    try:
        req = urllib.request.Request("https://api.superlinked.com/v1/models",
                                     headers={"Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode()[:4000]
        print("--- /v1/models (truncated, compare IDs vs rules.yaml) ---")
        print(body)
        try:
            with open("evals/sie_models_live.json", "w", encoding="utf-8") as f:
                f.write(body)
            print("saved: evals/sie_models_live.json")
        except OSError:
            pass
    except Exception as e:
        print(f"NOTE: /v1/models list failed ({type(e).__name__}); encode above still proves the key works.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
