import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "gate_ci.py"


def invoke_cli(endpoint, diff="diff secret-content", *, args=(), env=None):
    environment = os.environ.copy()
    environment.pop("BATONGATE_URL", None)
    if env:
        environment.update(env)
    return subprocess.run(
        [sys.executable, str(CLI), "--endpoint", endpoint, *args],
        input=diff,
        text=True,
        capture_output=True,
        cwd=ROOT,
        env=environment,
        timeout=10,
    )


def serve(response, status=200):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.received_body = self.rfile.read(
                int(self.headers.get("Content-Length", "0"))
            )
            body = response if isinstance(response, bytes) else json.dumps(response).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}/gate"


def run_response(response, expected_code, expected_verdict=None, status=200):
    server, thread, endpoint = serve(response, status)
    try:
        result = invoke_cli(endpoint)
        if expected_verdict:
            assert expected_verdict in result.stdout
            assert "ev_test123" in result.stdout
            assert "secret-content" not in result.stdout
        assert result.returncode == expected_code, result.stderr
        if status == 200 and isinstance(response, dict):
            assert json.loads(server.received_body) == {"diff": "diff secret-content"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_green_prints_verdict_and_evidence_without_diff():
    run_response({"verdict": "GREEN", "evidence_id": "ev_test123"}, 0, "GREEN")


def test_yellow_returns_two():
    run_response({"verdict": "YELLOW", "evidence_id": "ev_test123"}, 2, "YELLOW")


def test_red_returns_one():
    run_response({"verdict": "RED", "evidence_id": "ev_test123"}, 1, "RED")


def test_malformed_or_unexpected_response_returns_three():
    run_response({"verdict": "green", "evidence_id": "ev_test123"}, 3)
    run_response({"verdict": [], "evidence_id": "ev_test123"}, 3)
    run_response(b"not-json", 3)
    run_response({"verdict": "GREEN"}, 3)


def test_invalid_utf8_response_returns_three_without_leaking_output() -> None:
    server, thread, endpoint = serve(b"\xff")
    try:
        result = invoke_cli(endpoint)
        combined_output = result.stdout + result.stderr

        assert result.returncode == 3
        assert "BatonGate returned a malformed response" in result.stderr
        assert "Traceback" not in combined_output
        assert "diff secret-content" not in combined_output
        assert "secret-content" not in combined_output
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_http_error_returns_four():
    run_response({"error": "bad request"}, 4, status=503)


def test_connection_failure_returns_five():
    server, _thread, endpoint = serve({"verdict": "GREEN", "evidence_id": "x"})
    server.shutdown()
    server.server_close()
    result = invoke_cli(endpoint)
    assert result.returncode == 5

