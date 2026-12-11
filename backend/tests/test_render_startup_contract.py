from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_render_startup_uses_dockerfile_command_without_nested_override() -> None:
    dockerfile = (REPOSITORY_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    blueprint = (REPOSITORY_ROOT / "render.yaml").read_text(encoding="utf-8")

    assert (
        'CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app '
        '--host 0.0.0.0 --port ${PORT:-10000}"]'
    ) in dockerfile
    assert "dockerCommand:" not in blueprint
    assert "healthCheckPath: /api/v1/health" in blueprint
