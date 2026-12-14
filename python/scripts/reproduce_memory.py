"""Reproduce el perfilado de memoria pico (tracemalloc) sin alterar el banco histórico."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from src.benchmarks.memory_benchmark import (
    export_memory_latex_table,
    generate_memory_plot,
    run_memory_benchmark,
    save_memory_benchmark,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=12345)
    parser.add_argument("--instances", type=int, default=3)
    parser.add_argument("--plot-only", action="store_true", help="Regenera tabla y figura desde el JSON existente.")
    args = parser.parse_args()

    out_json = ROOT / "python/data/processed/memory_benchmark_results.json"
    osm_path = ROOT / "python/data/processed/cusco_osm_drive.json"

    if args.plot_only:
        report = json.loads(out_json.read_text(encoding="utf-8"))
    else:
        report = run_memory_benchmark(
            instances_per_size=args.instances,
            seed=args.seed,
            osm_snapshot_path=osm_path,
        )
        save_memory_benchmark(report, out_json)

    for mirror in (
        ROOT / "web/public/data/memory_benchmark_results.json",
        ROOT / "data/memory_benchmark_results.json",
        ROOT / "mobile/assets/data/memory_benchmark_results.json",
    ):
        mirror.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_json, mirror)

    table_path = ROOT / "latex/tablas/memoria_colas.tex"
    fig_path = ROOT / "latex/figuras/memoria_colas.png"
    export_memory_latex_table(report, table_path)
    generate_memory_plot(report, fig_path)

    sm = report["summary"]
    print("Perfil de memoria generado correctamente:")
    for q in ("binary_heap", "4ary_heap", "fibonacci_heap"):
        row = sm[q]
        print(
            f"  - {row['label']}: {row['median_structure_bytes_per_node']:.1f} B/vertice "
            f"({row['median_structure_ratio_vs_binary']:.2f}x estructura, "
            f"{row['median_solver_ratio_vs_binary']:.2f}x solver)"
        )
    print(f"JSON:   {out_json}")
    print(f"Tabla:  {table_path}")
    print(f"Figura: {fig_path}")


if __name__ == "__main__":
    main()
