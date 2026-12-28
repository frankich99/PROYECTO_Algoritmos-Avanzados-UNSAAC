"""Perfilado reproducible de memoria pico (tracemalloc) para colas de prioridad."""
from __future__ import annotations

from datetime import datetime, timezone
import gc
import os
from pathlib import Path
import platform
import statistics
import sys
import tracemalloc
from typing import Any, Dict, List, Optional

from src.algorithms.dijkstra import dijkstra_solver
from src.datastructures.registry import available_queues, create_queue
from src.generators.instance_generator import benchmark_network
from src.io.graph_io import GraphInstance, _write_json_atomic
from src.io.osm_loader import load_snapshot as load_osm_snapshot

QUEUE_LABELS = {
    "binary_heap": "Binary Heap",
    "4ary_heap": "4-ary Heap",
    "fibonacci_heap": "Fibonacci Heap",
}

DEFAULT_SPARSE_SCALES = [100, 500, 1000, 2500, 5000]
DEFAULT_DENSE_SCALES = [50, 100, 200, 400, 800]


def measure_structure_peak_bytes(nodes: List[Any], queue_type: str) -> int:
    """Mide memoria pico al insertar todos los vértices en la cola aislada."""
    gc.collect()
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    else:
        tracemalloc.reset_peak()
    try:
        queue = create_queue(queue_type)
        for idx, node in enumerate(nodes):
            queue.insert(node, float(idx))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    return int(peak)


def measure_solver_peak_bytes(instance: GraphInstance, queue_type: str) -> int:
    """Mide memoria pico de Dijkstra (solo núcleo, sin validación ni rutas)."""
    if not instance.nodes:
        raise ValueError("El grafo no tiene vértices.")
    source = instance.default_source if instance.default_source is not None else instance.nodes[0]
    gc.collect()
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    else:
        tracemalloc.reset_peak()
    try:
        dijkstra_solver(
            instance.nodes,
            instance.adj,
            source,
            queue_type=queue_type,
            validate=False,
            build_paths=False,
        )
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    return int(peak)


def _measure_profile(
    profile: str,
    scales: List[int],
    instances_per_size: int,
    seed: int,
    queue_types: List[str],
) -> Dict[str, Any]:
    if isinstance(instances_per_size, bool) or not isinstance(instances_per_size, int) or instances_per_size < 1:
        raise ValueError("instances_per_size debe ser un entero >= 1.")
    if not queue_types:
        raise ValueError("Se requiere al menos una cola de prioridad.")
    base_queue = "binary_heap" if "binary_heap" in queue_types else queue_types[0]
    data: Dict[str, List[Dict[str, Any]]] = {queue: [] for queue in queue_types}
    for n in scales:
        solver_samples = {queue: [] for queue in queue_types}
        struct_samples = {queue: [] for queue in queue_types}
        edge_counts = []
        instance_seeds = []
        for idx in range(instances_per_size):
            instance_seed = seed + (10_000 if profile == "dense" else 0) + n * 31 + idx
            instance_seeds.append(instance_seed)
            instance = benchmark_network(n, profile=profile, seed=instance_seed)
            edge_counts.append(instance.num_edges)
            for queue in queue_types:
                struct_samples[queue].append(measure_structure_peak_bytes(instance.nodes, queue))
                solver_samples[queue].append(measure_solver_peak_bytes(instance, queue))

        edges_mean = round(statistics.fmean(edge_counts), 1)
        binary_solver_med = statistics.median(solver_samples[base_queue])
        binary_struct_med = statistics.median(struct_samples[base_queue])

        for queue in queue_types:
            solver_med = float(statistics.median(solver_samples[queue]))
            struct_med = float(statistics.median(struct_samples[queue]))
            data[queue].append({
                "nodes": n,
                "edges": edges_mean,
                "instance_seeds": instance_seeds,
                "solver_peak_bytes_median": round(solver_med, 1),
                "solver_peak_kib_median": round(solver_med / 1024.0, 2),
                "solver_bytes_per_node": round(solver_med / max(1, n), 2),
                "solver_ratio_vs_binary": round(solver_med / max(1.0, binary_solver_med), 3),
                "structure_peak_bytes_median": round(struct_med, 1),
                "structure_peak_kib_median": round(struct_med / 1024.0, 2),
                "structure_bytes_per_node": round(struct_med / max(1, n), 2),
                "structure_ratio_vs_binary": round(struct_med / max(1.0, binary_struct_med), 3),
                "solver_samples_bytes": solver_samples[queue],
                "structure_samples_bytes": struct_samples[queue],
            })
    return {"profile": profile, "scales": scales, "data": data}


def run_memory_benchmark(
    sparse_scales: Optional[List[int]] = None,
    dense_scales: Optional[List[int]] = None,
    instances_per_size: int = 3,
    seed: int = 12345,
    osm_snapshot_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Ejecuta el perfilado completo de memoria con tracemalloc."""
    if isinstance(instances_per_size, bool) or not isinstance(instances_per_size, int) or instances_per_size < 1:
        raise ValueError("instances_per_size debe ser un entero >= 1.")
    queue_types = list(available_queues())
    sparse_scales = list(DEFAULT_SPARSE_SCALES) if sparse_scales is None else list(sparse_scales)
    dense_scales = list(DEFAULT_DENSE_SCALES) if dense_scales is None else list(dense_scales)

    profiles: Dict[str, Dict[str, Any]] = {}
    if sparse_scales:
        profiles["sparse"] = _measure_profile("sparse", sparse_scales, instances_per_size, seed, queue_types)
    if dense_scales:
        profiles["dense"] = _measure_profile("dense", dense_scales, instances_per_size, seed, queue_types)

    osm_summary: Optional[Dict[str, Any]] = None
    if osm_snapshot_path is not None and Path(osm_snapshot_path).is_file():
        osm_inst = load_osm_snapshot(Path(osm_snapshot_path), metric="time")
        osm_rows = {}
        raw_solver = {}
        raw_struct = {}
        for queue in queue_types:
            raw_struct[queue] = [measure_structure_peak_bytes(osm_inst.nodes, queue) for _ in range(3)]
            raw_solver[queue] = [measure_solver_peak_bytes(osm_inst, queue) for _ in range(3)]
        b_sol = float(statistics.median(raw_solver["binary_heap"]))
        b_str = float(statistics.median(raw_struct["binary_heap"]))
        for queue in queue_types:
            s_med = float(statistics.median(raw_solver[queue]))
            q_med = float(statistics.median(raw_struct[queue]))
            osm_rows[queue] = {
                "solver_peak_bytes_median": round(s_med, 1),
                "solver_peak_kib_median": round(s_med / 1024.0, 2),
                "solver_bytes_per_node": round(s_med / max(1, osm_inst.num_nodes), 2),
                "solver_ratio_vs_binary": round(s_med / max(1.0, b_sol), 3),
                "structure_peak_bytes_median": round(q_med, 1),
                "structure_peak_kib_median": round(q_med / 1024.0, 2),
                "structure_bytes_per_node": round(q_med / max(1, osm_inst.num_nodes), 2),
                "structure_ratio_vs_binary": round(q_med / max(1.0, b_str), 3),
            }
        osm_summary = {
            "name": "OSM Cusco Centro (1.5 km)",
            "nodes": osm_inst.num_nodes,
            "edges": osm_inst.num_edges,
            "queues": osm_rows,
        }

    summary = {}
    for queue in queue_types:
        struct_ratios = [row["structure_ratio_vs_binary"] for p in profiles.values() for row in p["data"][queue]]
        solver_ratios = [row["solver_ratio_vs_binary"] for p in profiles.values() for row in p["data"][queue]]
        all_bpn = [row["structure_bytes_per_node"] for p in profiles.values() for row in p["data"][queue]]
        summary[queue] = {
            "label": QUEUE_LABELS.get(queue, queue),
            "median_structure_bytes_per_node": round(float(statistics.median(all_bpn)), 2) if all_bpn else 0.0,
            "median_structure_ratio_vs_binary": round(float(statistics.median(struct_ratios)), 3) if struct_ratios else 0.0,
            "median_solver_ratio_vs_binary": round(float(statistics.median(solver_ratios)), 3) if solver_ratios else 0.0,
        }

    return {
        "schema_version": 1,
        "kind": "canonical_memory_profile_tracemalloc",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": {
            "tool": "tracemalloc (stdlib Python)",
            "metric": "peak allocated bytes (get_traced_memory()[1])",
            "instances_per_size": instances_per_size,
            "seed": seed,
            "gc_before_sample": True,
            "scope": "Estructura aislada (|V| inserciones) y núcleo de Dijkstra sin validación ni reconstrucción de caminos",
        },
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "profiles": profiles,
        "osm_center": osm_summary,
        "summary": summary,
    }


def save_memory_benchmark(report: Dict[str, Any], path: Path) -> None:
    _write_json_atomic(path, report, indent=2, trailing_newline=True)


def export_memory_latex_table(report: Dict[str, Any], path: Path) -> None:
    """Exporta tabla LaTeX sobria con memoria pico de estructura y solver."""
    lines = [
        r"\begin{table}[H]",
        r"    \centering",
        r"    \fontsize{8.6}{10.5}\selectfont",
        r"    \renewcommand{\arraystretch}{1.12}",
        r"    \setlength{\tabcolsep}{4pt}",
        r"    \caption{Memoria pico medida con \texttt{tracemalloc} por estructura de cola y núcleo de Dijkstra (mediana en KiB y bytes/vértice)}",
        r"    \label{tab:memoria_colas}",
        r"    \begin{tabularx}{\textwidth}{@{}>{\raggedright\arraybackslash}X r r r r r r@{}}",
        r"        \toprule",
        r"        \textbf{Escenario} & \multicolumn{2}{c}{\textbf{Binary Heap}} & \multicolumn{2}{c}{\textbf{4-ary Heap}} & \multicolumn{2}{c}{\textbf{Fibonacci Heap}} \\",
        r"        \cmidrule(lr){2-3} \cmidrule(lr){4-5} \cmidrule(lr){6-7}",
        r"        \textbf{(Perfil, $|V|$)} & \textbf{Cola (KiB)} & \textbf{Solver (KiB)} & \textbf{Cola (KiB)} & \textbf{Solver (KiB)} & \textbf{Cola (KiB)} & \textbf{Solver (KiB)} \\",
        r"        \midrule",
    ]
    profiles = report.get("profiles") or {}
    for profile_key, label in (("sparse", "Disperso"), ("dense", "Denso")):
        if profile_key not in profiles:
            continue
        pdata = profiles[profile_key]["data"]
        n_rows = len(pdata.get("binary_heap", []))
        for idx in range(n_rows):
            b = pdata["binary_heap"][idx]
            f4 = pdata["4ary_heap"][idx]
            fb = pdata["fibonacci_heap"][idx]
            def _kib(row: Dict[str, Any], bytes_key: str, kib_key: str) -> float:
                if bytes_key in row:
                    return float(row[bytes_key]) / 1024.0
                return float(row[kib_key])

            lines.append(
                f"        {label} ($|V|={b['nodes']:,}$) & "
                f"{_kib(b, 'structure_peak_bytes_median', 'structure_peak_kib_median'):.1f} & {_kib(b, 'solver_peak_bytes_median', 'solver_peak_kib_median'):.1f} & "
                f"{_kib(f4, 'structure_peak_bytes_median', 'structure_peak_kib_median'):.1f} & {_kib(f4, 'solver_peak_bytes_median', 'solver_peak_kib_median'):.1f} & "
                f"{_kib(fb, 'structure_peak_bytes_median', 'structure_peak_kib_median'):.1f} & {_kib(fb, 'solver_peak_bytes_median', 'solver_peak_kib_median'):.1f} \\\\"
            )
        lines.append(r"        \midrule")

    osm = report.get("osm_center")
    if osm:
        oq = osm["queues"]
        lines.append(
            f"        OSM Cusco ($|V|={osm['nodes']}$) & "
            f"{oq['binary_heap']['structure_peak_kib_median']:.1f} & {oq['binary_heap']['solver_peak_kib_median']:.1f} & "
            f"{oq['4ary_heap']['structure_peak_kib_median']:.1f} & {oq['4ary_heap']['solver_peak_kib_median']:.1f} & "
            f"{oq['fibonacci_heap']['structure_peak_kib_median']:.1f} & {oq['fibonacci_heap']['solver_peak_kib_median']:.1f} \\\\"
        )
        lines.append(r"        \midrule")

    sm = report["summary"]
    lines.append(
        "        \\textbf{Mediana (B/vértice, cola)} & "
        f"\\multicolumn{{2}}{{c}}{{\\textbf{{{sm['binary_heap']['median_structure_bytes_per_node']:.1f} B/v (1.00$\\times$)}}}} & "
        f"\\multicolumn{{2}}{{c}}{{\\textbf{{{sm['4ary_heap']['median_structure_bytes_per_node']:.1f} B/v ({sm['4ary_heap']['median_structure_ratio_vs_binary']:.2f}$\\times$)}}}} & "
        f"\\multicolumn{{2}}{{c}}{{\\textbf{{{sm['fibonacci_heap']['median_structure_bytes_per_node']:.1f} B/v ({sm['fibonacci_heap']['median_structure_ratio_vs_binary']:.2f}$\\times$)}}}} \\\\"
    )
    lines += [
        r"        \bottomrule",
        r"    \end{tabularx}",
        r"\end{table}",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def generate_memory_plot(report: Dict[str, Any], path: Path) -> None:
    """Genera gráfico de memoria pico (300 DPI) con paleta institucional UNSAAC."""
    import matplotlib
    if "matplotlib.pyplot" not in sys.modules and not os.environ.get("MPLBACKEND"):
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {
        "binary_heap": "#681C32",
        "4ary_heap": "#8A6418",
        "fibonacci_heap": "#2E5A88",
    }
    markers = {"binary_heap": "o", "4ary_heap": "s", "fibonacci_heap": "^"}

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=300)
    try:
        fig.patch.set_facecolor("white")

        # Panel izquierdo: memoria pico de la estructura aislada en perfil disperso (hasta 5000 nodos)
        ax0 = axes[0]
        profiles = report.get("profiles") or {}
        curve_profile = "sparse" if "sparse" in profiles else next(iter(profiles), None)
        if curve_profile is not None:
            sp = profiles[curve_profile]["data"]
            for q in ("binary_heap", "4ary_heap", "fibonacci_heap"):
                if q not in sp:
                    continue
                xs = [row["nodes"] for row in sp[q]]
                ys = [row["structure_peak_kib_median"] for row in sp[q]]
                ax0.plot(xs, ys, marker=markers[q], linewidth=2.0, markersize=5.5,
                         color=colors[q], label=QUEUE_LABELS[q])
            ax0.legend(frameon=True, facecolor="white", fontsize=8.5)
        ax0.set_title("Memoria pico de la estructura aislada (|V| vértices)", fontsize=10, fontweight="bold", color="#1F1B1C")
        ax0.set_xlabel("Número de vértices |V|", fontsize=9)
        ax0.set_ylabel("Memoria pico tracemalloc (KiB)", fontsize=9)
        ax0.grid(True, linestyle="--", alpha=0.35)

        # Panel derecho: bytes por vértice (estructura) vs solver
        ax1 = axes[1]
        queues = [q for q in ("binary_heap", "4ary_heap", "fibonacci_heap") if q in report["summary"]]
        labels = [QUEUE_LABELS[q] for q in queues]
        bpn = [report["summary"][q]["median_structure_bytes_per_node"] for q in queues]
        max_bpn = max(bpn) if bpn and max(bpn) > 0 else 1.0
        bars = ax1.bar(labels, bpn, color=[colors[q] for q in queues], width=0.52, edgecolor="#1F1B1C", linewidth=0.6)
        for bar, val in zip(bars, bpn):
            ax1.text(bar.get_x() + bar.get_width() / 2.0, val + max_bpn * 0.025,
                     f"{val:.0f} B/v", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1F1B1C")
        ax1.set_title("Costo espacial mediano por vértice en cola", fontsize=10, fontweight="bold", color="#1F1B1C")
        ax1.set_ylabel("Bytes por vértice (tracemalloc)", fontsize=9)
        ax1.set_ylim(0, max_bpn * 1.18)
        ax1.grid(True, axis="y", linestyle="--", alpha=0.35)

        fig.tight_layout()
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=300, bbox_inches="tight")
    finally:
        plt.close(fig)
