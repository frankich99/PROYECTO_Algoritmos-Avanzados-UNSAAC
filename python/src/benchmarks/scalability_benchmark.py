"""Benchmark canónico de Dijkstra con Binary, 4-ary y Fibonacci Heap."""
from datetime import datetime, timezone
import math
import platform
from pathlib import Path
import random
import statistics
import sys
from typing import Any, Dict, List, Optional

import networkx as nx

from src.algorithms.dijkstra import dijkstra_solver
from src.datastructures.registry import available_queues
from src.generators.instance_generator import benchmark_network
from src.io.graph_io import GraphInstance, _write_json_atomic
from src.utils.latex_exporter import _tex_escape, _tex_label
from src.utils.measurement import measure, summarize_samples
from src.verification.certificate import compare_results, verify_shortest_paths

QUEUE_LABELS = {
    "binary_heap": "Binary Heap",
    "4ary_heap": "4-ary Heap",
    "fibonacci_heap": "Fibonacci Heap",
}


def _networkx_oracle(instance: GraphInstance, source: Any) -> Dict[Any, float]:
    graph = nx.DiGraph()
    graph.add_nodes_from(instance.nodes)
    for u in instance.nodes:
        for v, weight in instance.adj.get(u, []):
            if not graph.has_edge(u, v) or weight < graph[u][v]["weight"]:
                graph.add_edge(u, v, weight=weight)
    found = nx.single_source_dijkstra_path_length(graph, source, weight="weight")
    return {node: float(found.get(node, math.inf)) for node in instance.nodes}


def _verify_instance(instance: GraphInstance, queue_types: List[str]) -> Dict[str, Dict[str, Any]]:
    source = instance.default_source if instance.default_source is not None else instance.nodes[0]
    outputs = {
        queue: dijkstra_solver(instance.nodes, instance.adj, source, queue_type=queue)
        for queue in queue_types
    }
    comparison = compare_results(instance.adj, instance.nodes, outputs)
    certificate = verify_shortest_paths(instance.nodes, instance.adj, source, outputs[queue_types[0]])
    oracle = _networkx_oracle(instance, source)
    oracle_ok = all(
        (math.isinf(oracle[node]) and math.isinf(outputs[queue_types[0]]["distances"][node]))
        or math.isclose(oracle[node], outputs[queue_types[0]]["distances"][node], rel_tol=1e-9, abs_tol=1e-9)
        for node in instance.nodes
    )
    if not comparison["distances_equal"] or not certificate["ok"] or not oracle_ok:
        raise AssertionError(
            f"Fallo de corrección en {instance.name}: "
            f"{comparison['distance_mismatches'][:3]} {certificate['violations'][:3]} oracle={oracle_ok}"
        )
    return outputs


def _average_operations(stats: List[Dict[str, Any]]) -> Dict[str, float]:
    keys = ["insert_ops", "extract_min_ops", "decrease_key_ops", "relax_attempts", "comparisons"]
    return {
        key: round(statistics.fmean(float(item.get(key, 0)) for item in stats), 3)
        for key in keys
    }


def _run_profile(
    profile: str,
    scales: List[int],
    runs: int,
    instances_per_size: int,
    seed: int,
    queue_types: List[str],
    verbose: bool,
) -> Dict[str, Any]:
    data = {queue: [] for queue in queue_types}
    winners = {queue: 0 for queue in queue_types}
    for n in scales:
        samples = {queue: [] for queue in queue_types}
        operations = {queue: [] for queue in queue_types}
        edge_counts = []
        instance_seeds = []
        for index in range(instances_per_size):
            instance_seed = seed + (10_000 if profile == "dense" else 0) + n * 31 + index
            instance_seeds.append(instance_seed)
            instance = benchmark_network(n, profile=profile, seed=instance_seed)
            edge_counts.append(instance.num_edges)
            outputs = _verify_instance(instance, queue_types)
            for queue in queue_types:
                operations[queue].append(outputs[queue]["stats"])

            order = list(queue_types)
            random.Random(instance_seed).shuffle(order)
            for queue in order:
                timing = measure(
                    lambda queue=queue: dijkstra_solver(
                        instance.nodes,
                        instance.adj,
                        instance.default_source,
                        queue_type=queue,
                        validate=False,
                        build_paths=False,
                    ),
                    runs=runs,
                    warmup=2,
                    disable_gc=True,
                    keep_samples=True,
                )
                samples[queue].extend(timing["samples_us"])

        median_edges = int(statistics.median(edge_counts))
        rows = {}
        for queue in queue_types:
            row = {
                "nodes": n,
                "edges": median_edges,
                "instance_count": instances_per_size,
                "runs_per_instance": runs,
                "instance_seeds": instance_seeds,
                **summarize_samples(samples[queue]),
                "samples_us": samples[queue],
                "operations_mean": _average_operations(operations[queue]),
            }
            data[queue].append(row)
            rows[queue] = row
        base_queue = "binary_heap" if "binary_heap" in rows else queue_types[0]
        baseline = rows[base_queue]["median_us"]
        for queue in queue_types:
            q_med = rows[queue]["median_us"]
            rows[queue]["speedup_vs_binary"] = round(baseline / q_med, 4) if q_med > 0 else 0.0
        winner = min(queue_types, key=lambda queue: rows[queue]["median_us"])
        winners[winner] += 1
        if verbose:
            times = ", ".join(f"{queue}={rows[queue]['median_us']:.1f} us" for queue in queue_types)
            print(f"[{profile}] V={n}, E={median_edges}: {times}; mejor={winner}")
    return {
        "description": (
            "E=4V" if profile == "sparse" else "E=0.08 V(V-1)"
        ),
        "scales": scales,
        "data": data,
        "winner_counts": winners,
    }


def run_canonical_benchmark(
    sparse_scales: Optional[List[int]] = None,
    dense_scales: Optional[List[int]] = None,
    runs: int = 15,
    instances_per_size: int = 3,
    seed: int = 12345,
    queue_types: Optional[List[str]] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    if runs < 1 or instances_per_size < 1:
        raise ValueError("runs e instances_per_size deben ser >= 1.")
    sparse_scales = sparse_scales if sparse_scales is not None else [100, 500, 1_000, 2_500, 5_000]
    dense_scales = dense_scales if dense_scales is not None else [50, 100, 200, 400, 800]
    queue_types = queue_types or available_queues()
    profiles = {}
    if sparse_scales:
        profiles["sparse"] = _run_profile(
            "sparse", sparse_scales, runs, instances_per_size, seed, queue_types, verbose
        )
    if dense_scales:
        profiles["dense"] = _run_profile(
            "dense", dense_scales, runs, instances_per_size, seed, queue_types, verbose
        )
    return {
        "schema_version": 2,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": {
            "clock": "time.perf_counter_ns",
            "gc": "desactivado durante cada muestra",
            "warmup": 2,
            "runs_per_instance": runs,
            "instances_per_size": instances_per_size,
            "seed": seed,
            "oracle": "NetworkX single_source_dijkstra_path_length + certificado O(V+E+longitud total de caminos)",
            "primary_statistic": "mediana; dispersión IQR",
        },
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor() or "no reportado",
        },
        "queue_types": queue_types,
        "profiles": profiles,
    }


def run_scalability_experiment(
    scales: Optional[List[int]] = None,
    num_runs: int = 20,
    seed: int = 12345,
    avg_degree: float = 3.5,
    queue_types: Optional[List[str]] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Compatibilidad CLI: ejecuta ambos perfiles sobre las escalas indicadas."""
    del avg_degree
    selected = scales if scales is not None else [100, 500, 1_000]
    return run_canonical_benchmark(
        sparse_scales=selected,
        dense_scales=selected,
        runs=num_runs,
        instances_per_size=1,
        seed=seed,
        queue_types=queue_types,
        verbose=verbose,
    )


def save_benchmark(results: Dict[str, Any], output_path: str | Path) -> Path:
    return _write_json_atomic(output_path, results, indent=2)


PROFILE_LABELS = {"sparse": "disperso", "dense": "denso"}
PROFILE_DESCRIPTIONS = {
    "sparse": r"$|E|=4|V|$",
    "dense": r"$|E|=0.08|V|(|V|-1)$",
}
QUEUE_SHORT_LABELS = {
    "binary_heap": "Binary",
    "4ary_heap": "4-ary",
    "fibonacci_heap": "Fibonacci",
}


def _iqr_overlap(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    """Dos intervalos [Q1, Q3] se solapan si comparten al menos un punto."""
    return max(left["q1_us"], right["q1_us"]) <= min(left["q3_us"], right["q3_us"])


def _median_ratio(numerator: Dict[str, Any], denominator: Dict[str, Any]) -> float:
    denom = float(denominator["median_us"])
    return float(numerator["median_us"]) / denom if denom > 0 else 0.0


def _fmt_int_tex(value: int) -> str:
    """Formatea enteros con separador de miles tipográfico (\\,) para LaTeX."""
    return f"{int(value):,}".replace(",", r"\,")


def _fmt_us_tex(value: float) -> str:
    """Formatea microsegundos con un decimal y separador de miles tipográfico."""
    return f"{float(value):,.1f}".replace(",", r"\,")


def export_benchmark_latex_table(results: Dict[str, Any], output_path: str) -> None:
    """Escribe tablas APA 7 limpias (solo 3 reglas horizontales) con mediana e IQR legibles."""
    profiles = results.get("profiles") or {}
    protocol = results.get("protocol") or {}
    instances_per_size = int(protocol.get("instances_per_size", 0) or 0)
    runs_per_instance = int(protocol.get("runs_per_instance", 0) or 0)
    configured_queues = list(results.get("queue_types") or [])
    lines: List[str] = []

    for profile, profile_data in profiles.items():
        data = profile_data.get("data") or {}
        queues = [q for q in configured_queues if q in data] or list(data)
        if not queues:
            continue
        label = _tex_escape(PROFILE_LABELS.get(profile, profile))
        col_spec = "@{}rr" + ("c" * len(queues)) + "l@{}"
        headers = [rf"\textbf{{{_tex_escape(QUEUE_LABELS.get(q, q))}}}" for q in queues]
        lines.extend([
            r"\begin{table}[H]",
            r"\centering",
            r"\fontsize{9.2}{11}\selectfont",
            r"\renewcommand{\arraystretch}{1.08}",
            r"\setlength{\tabcolsep}{7.5pt}",
            rf"\caption{{Dijkstra con {len(queues)} cola(s), perfil {label}: mediana e IQR en $\mu$s.}}",
            rf"\label{{{_tex_label(f'tab:benchmark_{profile}')}}}",
            rf"\begin{{tabular}}{{{col_spec}}}",
            r"\toprule",
            r"\textbf{$|V|$} & \textbf{$|E|$} & " + " & ".join(headers) + r" & \textbf{Menor mediana} \\",
            r"\midrule",
        ])
        scales = profile_data.get("scales") or []
        pair_overlaps = 0
        pair_total = 0
        sample_counts = set()
        base_edge_queue = "binary_heap" if "binary_heap" in queues else queues[0]
        for index, n in enumerate(scales):
            rows = {queue: data[queue][index] for queue in queues}
            for row in rows.values():
                count = row.get("sample_count")
                if count is not None:
                    sample_counts.add(int(count))
                elif "samples_us" in row:
                    sample_counts.add(len(row["samples_us"]))
            winner = min(rows, key=lambda queue: rows[queue]["median_us"])
            if "binary_heap" in rows and "4ary_heap" in rows:
                pair_total += 1
                if _iqr_overlap(rows["binary_heap"], rows["4ary_heap"]):
                    pair_overlaps += 1
            cells = []
            for queue in queues:
                row = rows[queue]
                med_str = _fmt_us_tex(row["median_us"])
                if queue == winner:
                    med_str = rf"\textbf{{{med_str}}}"
                q1_str = _fmt_us_tex(row["q1_us"])
                q3_str = _fmt_us_tex(row["q3_us"])
                cells.append(
                    rf"\makecell{{{med_str}\\[-1pt]{{\scriptsize\textcolor{{black!65}}{{[{q1_str}--{q3_str}]}}}}}}"
                )
            winner_label = _tex_escape(QUEUE_SHORT_LABELS.get(winner, winner))
            row_line = (
                f"{_fmt_int_tex(n)} & {_fmt_int_tex(rows[base_edge_queue]['edges'])} & "
                + " & ".join(cells)
                + f" & {winner_label} \\\\"
            )
            lines.append(row_line)
            if index < len(scales) - 1:
                lines.append(r"\addlinespace[4.5pt]")

        if len(sample_counts) == 1:
            n_samples = next(iter(sample_counts))
            sample_desc = f"{n_samples} muestras"
            if instances_per_size and runs_per_instance and instances_per_size * runs_per_instance == n_samples:
                sample_desc += rf" ({instances_per_size} instancia(s) $\times$ {runs_per_instance} réplicas)"
        elif sample_counts:
            sample_desc = f"{min(sample_counts)}--{max(sample_counts)} muestras"
        elif instances_per_size and runs_per_instance:
            n_samples = instances_per_size * runs_per_instance
            sample_desc = rf"{n_samples} muestras ({instances_per_size} instancia(s) $\times$ {runs_per_instance} réplicas)"
        else:
            sample_desc = "las muestras registradas"

        overlap_note = ""
        if pair_total:
            overlap_note = (
                f" (IQR de Binary y 4-ary solapados en {pair_overlaps} de {pair_total} escalas)"
            )
        lines.extend([
            r"\bottomrule",
            r"\end{tabular}",
            r"\par\vspace{0.15cm}",
            (
                r"\raggedright\fontsize{8.5}{10.5}\selectfont\textit{Nota.} "
                rf"Cada celda reporta la mediana en microsegundos ($\mu$s) sobre {sample_desc} y, "
                r"debajo entre corchetes, el intervalo intercuartílico [Q1--Q3]. "
                rf"En negrita se resalta la menor mediana observada por escala{overlap_note}."
            ),
            r"\end{table}",
            "",
        ])
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def export_benchmark_summary_table(
    results: Dict[str, Any],
    output_path: str,
    applied: Optional[Dict[str, Any]] = None,
) -> None:
    """Sintetiza razones medianas, victorias e intersección de intervalos."""
    profiles = results.get("profiles") or {}
    profile_stats: Dict[str, Dict[str, Any]] = {}
    all_ary: List[float] = []
    all_fib: List[float] = []
    total_wins_ary = 0
    total_wins_binary = 0
    total_wins_fib = 0
    total_overlap = 0

    for profile in ("sparse", "dense"):
        if profile not in profiles:
            continue
        data = profiles[profile].get("data") or {}
        if not all(q in data for q in ("binary_heap", "4ary_heap", "fibonacci_heap")):
            continue
        ratios_ary: List[float] = []
        ratios_fib: List[float] = []
        wins_ary = 0
        wins_binary = 0
        wins_fib = 0
        overlaps = 0
        for binary, ary, fib in zip(data["binary_heap"], data["4ary_heap"], data["fibonacci_heap"]):
            ratios_ary.append(_median_ratio(ary, binary))
            ratios_fib.append(_median_ratio(fib, binary))
            best_med = min(binary["median_us"], ary["median_us"], fib["median_us"])
            if fib["median_us"] == best_med and fib["median_us"] < min(binary["median_us"], ary["median_us"]):
                wins_fib += 1
            elif ary["median_us"] < binary["median_us"]:
                wins_ary += 1
            elif binary["median_us"] < ary["median_us"]:
                wins_binary += 1
            if _iqr_overlap(ary, binary):
                overlaps += 1
        if not ratios_ary:
            continue
        profile_stats[profile] = {
            "ratio_ary": statistics.median(ratios_ary),
            "ratio_fib": statistics.median(ratios_fib),
            "wins_ary": wins_ary,
            "wins_binary": wins_binary,
            "wins_fib": wins_fib,
            "overlaps": overlaps,
            "scales": len(ratios_ary),
        }
        all_ary.extend(ratios_ary)
        all_fib.extend(ratios_fib)
        total_wins_ary += wins_ary
        total_wins_binary += wins_binary
        total_wins_fib += wins_fib
        total_overlap += overlaps

    total_scales = len(all_ary)
    lines = [
        r"\begin{table}[H]",
        r"\centering",
        r"\fontsize{8.5}{10.5}\selectfont",
        r"\renewcommand{\arraystretch}{1.15}",
        r"\setlength{\tabcolsep}{4pt}",
        r"\caption{Síntesis por perfil y consulta: conteo de menores medianas observadas, sin declarar diferencias concluyentes donde se solapan los IQR.}",
        rf"\label{{{_tex_label('tab:sintesis_colas')}}}",
        r"\begin{tabular}{@{}lrrrrr@{}}",
        r"\toprule",
        r"\textbf{Perfil} & \textbf{4-ary/Binary} & \textbf{Fibonacci/Binary} & \makecell{\textbf{Menor mediana}\\\textbf{4-ary}} & \makecell{\textbf{Menor mediana}\\\textbf{Binary}} & \textbf{IQR solap.} \\",
        r"\midrule",
    ]
    for profile in ("sparse", "dense"):
        if profile not in profile_stats:
            continue
        stat = profile_stats[profile]
        lines.append(
            f"{_tex_escape(PROFILE_LABELS[profile].capitalize())} ({PROFILE_DESCRIPTIONS[profile]}) & "
            f"{stat['ratio_ary']:.3f} & {stat['ratio_fib']:.3f} & "
            f"{stat['wins_ary']} de {stat['scales']} & {stat['wins_binary']} de {stat['scales']} & "
            f"{stat['overlaps']} de {stat['scales']} \\\\"
        )
    lines.append(r"\midrule")
    if total_scales:
        lines.append(
            f"Total sintético & {statistics.median(all_ary):.3f} & {statistics.median(all_fib):.3f} & "
            f"{total_wins_ary} de {total_scales} & {total_wins_binary} de {total_scales} & "
            f"{total_overlap} de {total_scales} \\\\"
        )
    else:
        lines.append(r"Total sintético & -- & -- & 0 de 0 & 0 de 0 & 0 de 0 \\")

    if applied and isinstance(applied.get("queues", {}).get("timings"), dict):
        timings = applied["queues"]["timings"]
        if all(q in timings for q in ("binary_heap", "4ary_heap", "fibonacci_heap")):
            binary = timings["binary_heap"]
            ary = timings["4ary_heap"]
            fib = timings["fibonacci_heap"]
            wins_ary = int(ary["median_us"] < binary["median_us"])
            wins_binary = int(binary["median_us"] < ary["median_us"])
            lines.append(
                f"Consulta OSM & {_median_ratio(ary, binary):.3f} & {_median_ratio(fib, binary):.3f} & "
                f"{wins_ary} & {wins_binary} & {int(_iqr_overlap(ary, binary))} de 1 \\\\"
            )
    if total_wins_fib == 0:
        fib_note = "Fibonacci no obtuvo la menor mediana en ninguna escala sintética."
    else:
        fib_note = f"Fibonacci obtuvo la menor mediana en {total_wins_fib} de {total_scales} escalas sintéticas."
    lines.extend([
        r"\bottomrule",
        r"\end{tabular}",
        r"\par\vspace{0.1cm}",
        rf"\raggedright\fontsize{{8}}{{10}}\selectfont\textit{{Nota.}} Razón 4-ary/Binary menor que 1: menor mediana del 4-ario. IQR solap. compara 4-ary frente a Binary; el solapamiento impide afirmar superioridad inequívoca. {fib_note}",
        r"\end{table}",
        "",
    ])
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        output.write("\n".join(lines))
