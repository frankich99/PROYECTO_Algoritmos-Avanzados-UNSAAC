"""Genera el paquete publicable de la web y la API en un solo servicio."""
from __future__ import annotations

import json
import shutil
import stat
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
NAME = f"rutas-cusco-v{VERSION}"
OUTPUT = ROOT / "dist_publicable"
TARGET = OUTPUT / NAME
BASE_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".env*")


def _ignore_entries(directory: str, names: list[str]) -> set[str]:
    ignored = set(BASE_IGNORE(directory, names))
    base = Path(directory)
    for name in names:
        if (base / name).is_symlink():
            ignored.add(name)
    return ignored


def copy_tree(source: Path, destination: Path) -> None:
    if not source.is_dir():
        raise SystemExit(f"Falta la carpeta requerida: {source}")
    shutil.copytree(source, destination, ignore=_ignore_entries)


def write(path: Path, content: str, executable: bool = False) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")
    if executable:
        path.chmod(0o755)


def create_archive(base_dir: Path, archive_path: Path) -> Path:
    if archive_path.exists():
        archive_path.unlink()
    with zipfile.ZipFile(archive_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(base_dir.rglob("*")):
            if item.is_symlink():
                continue
            arcname = item.relative_to(base_dir.parent).as_posix()
            if item.is_dir():
                dir_info = zipfile.ZipInfo(f"{arcname}/", date_time=time.localtime(item.stat().st_mtime)[:6])
                dir_info.external_attr = (stat.S_IFDIR | 0o755) << 16
                zf.writestr(dir_info, b"")
                continue
            st = item.stat()
            info = zipfile.ZipInfo(arcname, date_time=time.localtime(st.st_mtime)[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            is_exec = item.name == "iniciar.sh" or bool(st.st_mode & 0o111)
            mode = 0o100755 if is_exec else 0o100644
            info.external_attr = mode << 16
            zf.writestr(info, item.read_bytes())
    return archive_path


def build() -> Path:
    dist = ROOT / "web" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Falta web/dist. Ejecute primero: cd web && npm ci && npm run build")

    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.mkdir(parents=True)

    copy_tree(ROOT / "python" / "src", TARGET / "python" / "src")
    copy_tree(ROOT / "python" / "data" / "processed", TARGET / "python" / "data" / "processed")
    copy_tree(ROOT / "python" / "data" / "instances", TARGET / "python" / "data" / "instances")
    copy_tree(dist, TARGET / "web" / "dist")
    shutil.copy2(ROOT / "python" / "web_api.py", TARGET / "python" / "web_api.py")
    shutil.copy2(ROOT / "VERSION", TARGET / "VERSION")

    docs = TARGET / "docs"
    docs.mkdir()
    shutil.copy2(ROOT / "docs" / "DATOS_Y_MODELO.md", docs / "DATOS_Y_MODELO.md")

    write(TARGET / "requirements-runtime.txt", "\n".join([
        "fastapi>=0.115.0",
        "uvicorn>=0.30.0",
        "requests>=2.31.0",
        "networkx>=3.2.0",
        "tzdata>=2024.1",
        "",
    ]))
    write(TARGET / "Procfile",
          "web: uvicorn web_api:app --app-dir python --host 0.0.0.0 --port $PORT\n")
    write(TARGET / ".dockerignore", "\n".join([
        ".venv/",
        "__pycache__/",
        "*.py[cod]",
        ".pytest_cache/",
        "**/.env",
        "**/.env.*",
        "!.env.example",
        "",
    ]))
    write(TARGET / "Dockerfile", "\n".join([
        "FROM python:3.12-slim",
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000",
        "WORKDIR /app",
        "COPY requirements-runtime.txt ./",
        "RUN pip install --no-cache-dir -r requirements-runtime.txt",
        "COPY VERSION ./",
        "COPY python/web_api.py ./python/web_api.py",
        "COPY python/src ./python/src",
        "COPY python/data/processed ./python/data/processed",
        "COPY python/data/instances ./python/data/instances",
        "COPY web/dist ./web/dist",
        "RUN useradd --create-home --shell /bin/sh appuser",
        "USER appuser",
        "EXPOSE 8000",
        'HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD ["python", "-c", "import os, urllib.request; port = os.environ.get(\'PORT\', \'8000\'); urllib.request.urlopen(f\'http://127.0.0.1:{port}/api/v1/health\', timeout=3).read()"]',
        'CMD ["sh", "-c", "exec uvicorn web_api:app --app-dir python --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=\\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\\""]',
        "",
    ]))
    write(TARGET / "iniciar.ps1", "\n".join([
        '$ErrorActionPreference = "Stop"',
        "Set-Location $PSScriptRoot",
        'if (-not (Test-Path ".venv")) { python -m venv .venv }',
        r".\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements-runtime.txt",
        '$port = if ($env:PORT) { $env:PORT } else { "8000" }',
        r".\.venv\Scripts\python.exe -m uvicorn web_api:app --app-dir python --host 0.0.0.0 --port $port",
        "",
    ]))
    write(TARGET / "iniciar.sh", "\n".join([
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        'cd "$(dirname "$0")"',
        "if [ ! -d .venv ]; then python3 -m venv .venv; fi",
        ". .venv/bin/activate",
        "pip install --disable-pip-version-check -r requirements-runtime.txt",
        'exec uvicorn web_api:app --app-dir python --host 0.0.0.0 --port "${PORT:-8000}"',
        "",
    ]), executable=True)

    write(TARGET / "README.md", f"""# Rutas mínimas en Cusco · publicable v{VERSION}

Paquete autónomo con la API FastAPI y la interfaz React ya compilada. Un solo
proceso sirve la web en `/` y la API en `/api/v1`.

## Ejecutar en Windows

```powershell
.\\iniciar.ps1
```

## Ejecutar en Linux o macOS

```bash
chmod +x iniciar.sh
./iniciar.sh
```

Abrir <http://127.0.0.1:8000/>. Documentación de la API: `/docs`.

## Docker

```bash
docker build -t rutas-cusco:{VERSION} .
docker run --rm -p 8000:8000 -e PORT=8000 rutas-cusco:{VERSION}
```

## Proveedores cloud

Comando de arranque:

```text
uvicorn web_api:app --app-dir python --host 0.0.0.0 --port $PORT
```

El `Procfile` y el `Dockerfile` incluidos permiten desplegar en Render,
Railway, Fly.io o un VPS. Verifique `/api/v1/health` y `/api/v1/version`.

## Variables

- `PORT`: puerto de escucha (por defecto `8000`).
- `RUTAS_CORS_ORIGINS`: orígenes permitidos si la web está en otro dominio.
- `RUTAS_WEB_DIST`: ruta alternativa del build web.
- `FORWARDED_ALLOW_IPS`: IP/CIDR del proxy de confianza (por defecto `127.0.0.1`).

## Advertencia

La API ejecuta algoritmos que consumen CPU y puede consultar proveedores
externos. No la exponga a Internet sin autenticación y límites de tráfico.
No guarde claves en archivos del proyecto.

Los resultados canónicos están en `python/data/processed/` y no se modifican
al usar la web. Las consultas y experimentos nuevos son resultados de sesión.
""")

    manifest = {
        "name": NAME,
        "version": VERSION,
        "python": "3.12",
        "start": "uvicorn web_api:app --app-dir python --host 0.0.0.0 --port $PORT",
        "web": "web/dist",
        "data": "python/data/processed",
    }
    (TARGET / "publicable.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return create_archive(TARGET, OUTPUT / f"{NAME}.zip")


if __name__ == "__main__":
    archive = build()
    size_mb = archive.stat().st_size / (1024 * 1024)
    print(f"Paquete: {TARGET}")
    print(f"ZIP:     {archive} ({size_mb:.2f} MB)")
