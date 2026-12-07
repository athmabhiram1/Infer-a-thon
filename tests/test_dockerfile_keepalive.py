from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dockerfile_keepalive_outlasts_proxy_idle_timeout() -> None:
    cmd = next(line for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
               if line.startswith("CMD"))
    assert '"--timeout-keep-alive", "75"' in cmd


def test_compose_does_not_override_the_uvicorn_command() -> None:
    assert "uvicorn" not in (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
