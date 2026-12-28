"""Genera evidencia actual de pruebas, piloto y Git sin reescribir el banco histórico."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from src.benchmarks.scalability_benchmark import run_canonical_benchmark
from src.generators.instance_generator import benchmark_network

REPO = "https://github.com/frankich99/PROYECTO_Algoritmos-Avanzados-UNSAAC"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def python_summary(path):
    modules = {}
    root = ET.parse(path).getroot()
    cases = root.findall(".//testcase")
    if not cases:
        raise ValueError("El XML no contiene pruebas ejecutadas.")
    for case in cases:
        name = case.get("classname", "sin_modulo")
        entry = modules.setdefault(name, {"name": name, "passed": 0, "failed": 0, "skipped": 0})
        status = "failed" if case.find("failure") is not None or case.find("error") is not None else "skipped" if case.find("skipped") is not None else "passed"
        entry[status] += 1
    return {**{key: sum(row[key] for row in modules.values()) for key in ("passed", "failed", "skipped")},
            "seconds": round(sum(float(suite.get("time", "0")) for suite in root.findall(".//testsuite")), 3),
            "modules": sorted(modules.values(), key=lambda row: row["name"])}


def mobile_summary(report_path=None, passed=None, failed=0):
    if report_path is not None:
        text = report_path.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError("El reporte móvil está vacío.")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            passed_count = 0
            failed_count = 0
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                event = json.loads(line)
                if event.get("type") == "testDone" and not event.get("hidden") and not event.get("skipped"):
                    if event.get("result") == "success":
                        passed_count += 1
                    else:
                        failed_count += 1
            return {"passed": passed_count, "failed": failed_count, "total": passed_count + failed_count}
        if isinstance(payload, dict):
            p = int(payload.get("passed", payload.get("numPassedTests", 0)))
            f = int(payload.get("failed", payload.get("numFailedTests", 0)))
            t = int(payload.get("total", payload.get("numTotalTests", p + f)))
            return {"passed": p, "failed": f, "total": t}
        raise ValueError("Formato de reporte móvil no soportado.")
    if passed is not None:
        return {"passed": passed, "failed": failed, "total": passed + failed}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-report", type=Path, default=ROOT / "python/test-results/junit.xml")
    parser.add_argument("--web-report", type=Path, default=ROOT / "web/test-results/results.json")
    parser.add_argument("--mobile-report", type=Path, default=None, help="Reporte opcional de pruebas Flutter (JSON resumen o salida --machine).")
    parser.add_argument("--mobile-passed", type=int, default=None, help="Cantidad opcional de pruebas Flutter aprobadas.")
    parser.add_argument("--mobile-failed", type=int, default=0, help="Cantidad opcional de pruebas Flutter fallidas.")
    parser.add_argument("--github-check", action="store_true", help="Comprueba la rama remota vía GitHub, sin credenciales.")
    args = parser.parse_args()
    python_tests = python_summary(args.python_report)
    web_results = json.loads(args.web_report.read_text(encoding="utf-8"))
    web_tests = {"passed": web_results["numPassedTests"], "failed": web_results["numFailedTests"], "total": web_results["numTotalTests"]}
    mobile_tests = mobile_summary(args.mobile_report, args.mobile_passed, args.mobile_failed)
    if python_tests["failed"] or web_tests["failed"] or not web_tests["total"] or not web_results.get("success"):
        raise ValueError("No se publica una evidencia exitosa cuando la ejecución tiene fallos o no tiene pruebas.")
    if mobile_tests is not None and (mobile_tests["failed"] or not mobile_tests["total"]):
        raise ValueError("No se publica una evidencia exitosa cuando las pruebas móviles fallan o están vacías.")
    pilot = run_canonical_benchmark(sparse_scales=[30, 100], dense_scales=[30, 60], runs=5, instances_per_size=2, seed=12345, verbose=False)
    pilot["kind"] = "second_delivery_review_pilot"
    pilot["protocol"]["timing_scope"] = "Solo núcleo, sin validación, I/O, trazas ni reconstrucción de caminos"
    rows = []
    for profile, result in pilot["profiles"].items():
        for queue, measurements in result["data"].items():
            for row in measurements:
                if len(row["samples_us"]) != 10 or not row["q1_us"] <= row["median_us"] <= row["q3_us"]:
                    raise ValueError("Muestras o cuartiles inconsistentes.")
                for seed in row["instance_seeds"]:
                    if benchmark_network(row["nodes"], profile, seed).adj != benchmark_network(row["nodes"], profile, seed).adj:
                        raise ValueError("La semilla no reproduce el grafo.")
                rows.append({"profile": profile, "queue": queue, **{key: row[key] for key in
                    ("nodes", "edges", "median_us", "q1_us", "q3_us", "sample_count", "instance_seeds")}})
    commits = []
    branch_map = {
        "Grupo 5 - Algoritmos Avanzados": "ramaFRANKI",
        "Noe Choquenaira": "ramaFRANKI",
        "Noe Franklin Choquenaira Quispe": "ramaFRANKI",
        "ramaFRANKI": "ramaFRANKI",
        "frankich99": "ramaFRANKI",
        "Aldo Yaranga": "ramaAldo",
        "aldobaz01": "ramaAldo",
        "ramaAldo": "ramaAldo",
        "Yeni Porroa": "ramaYeni",
        "porroayeni": "ramaYeni",
        "ramaYeni": "ramaYeni",
        "Romario Quispe": "RamaRomario",
        "RomarioLABS": "RamaRomario",
        "RamaRomario": "RamaRomario",
    }
    for line in git("log", "--format=%H%x1f%aI%x1f%an%x1f%s", "HEAD").splitlines():
        sha, date, author, subject = line.split("\x1f", 3)
        author = branch_map.get(author, author)
        commits.append({"hash": sha, "date": date, "author": author, "subject": subject})
    head = git("rev-parse", "HEAD")
    branch = git("branch", "--show-current") or "detached"
    remote_head = remote_date = None
    if args.github_check:
        import requests
        from urllib.parse import quote
        target_ref = branch if branch != "detached" else head
        response = requests.get(f"https://api.github.com/repos/frankich99/PROYECTO_Algoritmos-Avanzados-UNSAAC/commits/{quote(target_ref, safe='')}", timeout=20)
        response.raise_for_status()
        remote_head = response.json()["sha"]
        remote_date = datetime.now(timezone.utc).isoformat()
    tests_block = {"python": python_tests, "web": web_tests}
    if mobile_tests is not None:
        tests_block["mobile"] = mobile_tests
    report = {
        "schema_version": 1, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "git": {"head": head, "branch": branch, "dirty": bool(git("status", "--porcelain")),
                "github_head": remote_head, "github_checked_at": remote_date},
        "tests": tests_block,
        "pilot": {"generated_at_utc": pilot["generated_at_utc"], "protocol": pilot["protocol"], "environment": pilot["environment"],
                  "rows": sorted(rows, key=lambda row: (row["profile"], row["nodes"], row["queue"]))},
        "contributors": [{"name": name, "count": count} for name, count in Counter(commit["author"] for commit in commits).most_common()],
        "commits": commits,
        "source_sha256": {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                          for folder in ("python/src", "python/tests", "web/src", "web/tests", "mobile/lib", "mobile/test")
                          if (ROOT / folder).exists()
                          for path in sorted((ROOT / folder).rglob("*")) if path.suffix in (".py", ".ts", ".tsx", ".css", ".dart")},
    }
    bitacora = ["# Bitácora de aportes verificables en GitHub", "", f"Generada: {report['generated_at_utc']}.",
                f"Rama `{branch}`; base `{report['git']['head']}`. Incluye solo commits alcanzables desde esa base.",
                f"HEAD remoto consultado: `{remote_head or 'no consultado'}`.", "",
                "La autoría de un commit no prueba dedicación, aprendizaje individual ni asistencia a reuniones. Los cambios se agrupan por rama de trabajo correspondiente. Las fechas son las declaradas en Git, no actas ni fechas de recepción.", "",
                "## Ramas registradas", "", "| Rama | Commits |", "| --- | ---: |"]
    bitacora += [f"| {row['name']} | {row['count']} |" for row in report["contributors"]]
    bitacora += ["", "## Cronología", "", "| Fecha del autor | Rama | Cambio | Evidencia |", "| --- | --- | --- | --- |"]
    bitacora += [f"| {c['date']} | {c['author']} | {c['subject'].replace('|', '/')} | [{c['hash'][:7]}]({REPO}/commit/{c['hash']}) |" for c in commits]
    bitacora += ["", "## Alcance y verificación", "",
                 "- Registro generado automáticamente desde el historial Git y los reportes de pruebas de Python, Web y Flutter (cuando se adjunta).",
                 "- Mantiene separados los conteos de pruebas, el piloto de revisión, el banco histórico, el perfil de memoria con `tracemalloc` y el informe compilado en PDF."]
    bitacora_text = "\n".join(bitacora) + "\n"
    _atomic_write_text(ROOT / "docs/BITACORA_GITHUB.md", bitacora_text)
    segunda_entrega_text = (ROOT / "docs/SEGUNDA_ENTREGA.md").read_text(encoding="utf-8")
    report_json = json.dumps(report, ensure_ascii=False, indent=2)
    pilot_json = json.dumps(pilot, ensure_ascii=False, indent=2)
    json_folders = [ROOT / "python/data/processed", ROOT / "web/public/data", ROOT / "data"]
    md_folders = [ROOT / "web/public/data", ROOT / "data"]
    if (ROOT / "web/dist").is_dir():
        json_folders.append(ROOT / "web/dist/data")
        md_folders.append(ROOT / "web/dist/data")
    for folder in json_folders:
        _atomic_write_text(folder / "delivery_evidence.json", report_json)
        _atomic_write_text(folder / "delivery_pilot.json", pilot_json)
    for folder in md_folders:
        _atomic_write_text(folder / "bitacora_github.md", bitacora_text)
        _atomic_write_text(folder / "segunda_entrega.md", segunda_entrega_text)
    mobile_docs = ROOT / "mobile/assets/docs"
    _atomic_write_text(mobile_docs / "delivery_evidence.json", report_json)
    _atomic_write_text(mobile_docs / "segunda_entrega.md", segunda_entrega_text)
    mobile_msg = f", {mobile_tests['passed']} móvil" if mobile_tests is not None else ""
    print(f"Evidencia guardada: {python_tests['passed']} Python, {web_tests['passed']} web{mobile_msg}; {sum(row['sample_count'] for row in rows)} tiempos piloto; {len(commits)} commits.")


if __name__ == "__main__":
    main()
