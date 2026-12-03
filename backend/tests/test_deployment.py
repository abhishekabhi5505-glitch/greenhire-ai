"""Phase 12: the setup and deployment files stay in step with the code."""
import re
from pathlib import Path

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def _example_vars() -> set[str]:
    text = (ROOT / ".env.example").read_text()
    return set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE))


def test_every_setting_is_documented_in_env_example():
    documented = _example_vars()
    missing = sorted(name.upper() for name in Settings.model_fields if name.upper() not in documented)
    assert not missing, f"Add these to .env.example: {missing}"


def test_env_example_has_no_values_for_secrets():
    text = (ROOT / ".env.example").read_text()
    for line in text.splitlines():
        m = re.match(r"^([A-Z0-9_]*(KEY|SECRET|PASSWORD)[A-Z0-9_]*)=(\S*)", line)
        if m and m.group(1) != "JWT_SECRET":
            assert m.group(3) == "", f"{m.group(1)} must be empty in .env.example"


def test_secret_files_are_ignored_by_git_and_docker():
    gitignore = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in gitignore
    for d in ("backend", "frontend"):
        ignore = (ROOT / d / ".dockerignore").read_text()
        assert ".env" in ignore, d


def test_containers_do_not_run_as_root():
    docker = (ROOT / "backend" / "Dockerfile").read_text()
    start = (ROOT / "backend" / "start.sh").read_text()
    # The backend starts through start.sh, which drops to the "app" user before running anything
    assert 'ENTRYPOINT ["/app/start.sh"]' in docker
    assert "exec setpriv --reuid=app --regid=app" in start
    assert start.index("setpriv") < start.index("alembic") < start.index("uvicorn")
    assert "USER node" in (ROOT / "frontend" / "Dockerfile").read_text()


def test_compose_runs_every_service():
    compose = (ROOT / "docker-compose.yml").read_text()
    for svc in ("db:", "redis:", "backend:", "worker:", "beat:", "frontend:"):
        assert f"\n  {svc}" in compose, svc


def test_free_render_blueprint_needs_no_card():
    # Render asks for a card for any service without "plan: free" (it defaults to the paid Starter plan)
    import yaml
    bp = yaml.safe_load((ROOT / "render.yaml").read_text())
    items = bp["databases"] + bp["services"]
    assert items and all(i.get("plan") == "free" for i in items), [(i["name"], i.get("plan")) for i in items]
    web = next(s for s in bp["services"] if s["type"] == "web")
    assert (ROOT / web["dockerfilePath"]).exists()
    assert not any(s.get("disk") for s in bp["services"])  # free services can't have disks
    paid = yaml.safe_load((ROOT / "render.paid.yaml").read_text())
    assert {s["name"] for s in paid["services"]} >= {"greenhire-api", "greenhire-web"}
