"""Comprobaciones de coherencia para el despliegue unificado (Docker / Render / publicable)."""
from pathlib import Path
import zipfile

from scripts import build_publicable

ROOT = Path(__file__).resolve().parents[2]


def test_runtime_deploy_files_are_present_and_consistent():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    requirements = (ROOT / "python" / "requirements-runtime.txt").read_text(encoding="utf-8")
    full_requirements = (ROOT / "python" / "requirements.txt").read_text(encoding="utf-8")
    render_raw = (ROOT / "render.yaml").read_text(encoding="utf-8")

    assert "npm run build" in dockerfile
    assert "exec uvicorn web_api:app --app-dir python" in dockerfile
    assert "FORWARDED_ALLOW_IPS:-127.0.0.1" in dockerfile
    assert "--forwarded-allow-ips=*" not in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "requirements-runtime.txt" in dockerfile
    assert "USER appuser" in dockerfile
    assert "chown -R appuser" not in dockerfile

    for pattern in ("**/.env", "**/.env.*", "!.env.example", "web/node_modules", "apk-mobile", "mobile", "PRESENTACION_*", "COMMITS_*", "NUEVOS*"):
        assert pattern in dockerignore

    for pkg in ("fastapi", "uvicorn", "requests", "networkx", "tzdata"):
        assert pkg in requirements
    assert "tzdata" in full_requirements

    assert "runtime: docker" in render_raw
    assert "healthCheckPath: /api/v1/health" in render_raw
    assert "autoDeployTrigger: commit" in render_raw


def test_build_publicable_hardens_outputs_and_preserves_zip_exec_mode(tmp_path, monkeypatch):
    fake_root = tmp_path / "repo"
    (fake_root / "python" / "src").mkdir(parents=True)
    (fake_root / "python" / "src" / "ok.py").write_text("X = 1\n", encoding="utf-8")
    (fake_root / "python" / "src" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (fake_root / "python" / "data" / "processed").mkdir(parents=True)
    (fake_root / "python" / "data" / "instances").mkdir(parents=True)
    (fake_root / "web" / "dist" / "assets").mkdir(parents=True)
    (fake_root / "web" / "dist" / "index.html").write_text("<div id='root'></div>", encoding="utf-8")
    (fake_root / "python" / "web_api.py").write_text("app = None\n", encoding="utf-8")
    (fake_root / "VERSION").write_text("1.5.0\n", encoding="utf-8")
    (fake_root / "docs").mkdir(parents=True)
    (fake_root / "docs" / "DATOS_Y_MODELO.md").write_text("# Docs\n", encoding="utf-8")

    # Simular un symlink si el sistema operativo lo permite sin privilegios elevados.
    outside = tmp_path / "outside.txt"
    outside.write_text("nope\n", encoding="utf-8")
    try:
        (fake_root / "python" / "src" / "link.py").symlink_to(outside)
    except OSError:
        pass

    output = fake_root / "dist_publicable"
    target = output / "rutas-cusco-v1.5.0"
    monkeypatch.setattr(build_publicable, "ROOT", fake_root)
    monkeypatch.setattr(build_publicable, "VERSION", "1.5.0")
    monkeypatch.setattr(build_publicable, "NAME", "rutas-cusco-v1.5.0")
    monkeypatch.setattr(build_publicable, "OUTPUT", output)
    monkeypatch.setattr(build_publicable, "TARGET", target)

    archive = build_publicable.build()
    assert archive.is_file()
    assert not (target / "python" / "src" / ".env").exists()
    assert not (target / "python" / "src" / "link.py").exists()

    dockerfile = (target / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (target / ".dockerignore").read_text(encoding="utf-8")
    ps1 = (target / "iniciar.ps1").read_text(encoding="utf-8")
    reqs = (target / "requirements-runtime.txt").read_text(encoding="utf-8")
    assert "USER appuser" in dockerfile
    assert "COPY . ." not in dockerfile
    assert "exec uvicorn web_api:app --app-dir python" in dockerfile
    assert "FORWARDED_ALLOW_IPS:-127.0.0.1" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "**/.env" in dockerignore and "!.env.example" in dockerignore
    assert "tzdata" in reqs
    assert r".\.venv\Scripts\python.exe" in ps1
    assert r".\\.venv\\" not in ps1

    with zipfile.ZipFile(archive) as zf:
        sh_info = zf.getinfo("rutas-cusco-v1.5.0/iniciar.sh")
        mode = (sh_info.external_attr >> 16) & 0o777
        assert mode == 0o755
