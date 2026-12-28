"""
Exportador de tablas LaTeX.
"""
import math
from pathlib import Path
import re
from typing import Any, Dict, List
from src.utils.cost_model import CuscoCostModel

_TEX_ESCAPE_MAP = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_TEX_ESCAPE_RE = re.compile("|".join(re.escape(k) for k in _TEX_ESCAPE_MAP))
_TEX_LABEL_RE = re.compile(r"[^a-zA-Z0-9:_-]")


def _tex_escape(value: Any) -> str:
    """Escapa caracteres especiales de LaTeX en celdas de texto."""
    return _TEX_ESCAPE_RE.sub(lambda match: _TEX_ESCAPE_MAP[match.group(0)], str(value))


def _tex_label(value: Any) -> str:
    """Sanea una clave de \\label{...} a caracteres seguros [a-zA-Z0-9:_-]."""
    cleaned = _TEX_LABEL_RE.sub("_", str(value)).strip("_")
    return cleaned or "tabla"


def export_road_segments_table(output_paths: List[str]) -> None:
    """Exporta tabla de tramos."""
    from src.models.cusco_network import ROAD_SEGMENTS
    lines = [
        r"\begin{table}[H]",
        r"    \centering",
        r"    \fontsize{10}{12.5}\selectfont",
        r"    \setlength{\tabcolsep}{4pt}",
        r"    \caption{Tramos viales, distancias y tiempos.}",
        rf"    \label{{{_tex_label('tab:road_segments')}}}",
        r"    \begin{tabular}{@{}cclrrr@{}}",
        r"        \toprule",
        r"        \textbf{Origen} & \textbf{Destino} & \textbf{Vía} & \textbf{Dist. (m)} & \textbf{Pend. (\%)} & \textbf{Tiempo (s)} \\",
        r"        \midrule"
    ]

    for seg in ROAD_SEGMENTS:
        t_sec = CuscoCostModel.calculate_cost(seg, metric='time')
        lines.append(
            f"        {_tex_escape(seg.origin)} & {_tex_escape(seg.destination)} & "
            f"{_tex_escape(seg.street_name)} & {seg.length_m:.0f} & {seg.gradient_pct:+.1f} & {t_sec:.1f} \\\\"
        )

    lines.extend([
        r"        \bottomrule",
        r"    \end{tabular}",
        r"    \vspace{0.15cm}",
        r"    \raggedright",
        r"    \textit{Nota.} Tiempo estimado con $\alpha = 2.5$.",
        r"\end{table}"
    ])

    content = "\n".join(lines) + "\n"
    for p in output_paths:
        out = Path(p)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(content)


def export_trace_table(history: List[Dict[str, Any]], output_paths: List[str]) -> None:
    """Exporta traza de Dijkstra."""
    from src.models.cusco_network import NODES_CUSCO
    nodes = list(NODES_CUSCO.keys())
    header_nodes = " & ".join([f"\\textbf{{{_tex_escape(n)}}}" for n in nodes])
    
    lines = [
        r"\begin{table}[H]",
        r"    \centering",
        r"    \fontsize{10}{12.5}\selectfont",
        r"    \setlength{\tabcolsep}{3pt}",
        r"    \caption{Traza de distancias y predecesores.}",
        rf"    \label{{{_tex_label('tab:traza_dijkstra')}}}",
        f"    \\begin{{tabular}}{{@{{}}ccl{'c' * len(nodes)}@{{}}}}",
        r"        \toprule",
        f"        \\textbf{{Iter.}} & \\textbf{{Nodo $u$}} & \\textbf{{Acción}} & {header_nodes} \\\\",
        r"        \midrule"
    ]

    init_cells = " & ".join(["0 / -" if n == "A" else r"$\infty$ / -" for n in nodes])
    lines.append(f"        $k=0$ & Inicial & Encolar & {init_cells} \\\\")

    closed_nodes = set()
    for step in history:
        # Formato de traza unificado de dijkstra_solver(record_trace=True)
        k = _tex_escape(step.get("k", "-"))
        u = step.get("extracted", "-")
        d_u = float(step.get("dist_extracted", float("inf")))
        d_u_str = f"{d_u:.0f}" if math.isfinite(d_u) else r"$\infty$"
        closed_nodes.add(u)

        rel_notes = []
        for r in step.get("relaxations", []):
            to_node = _tex_escape(r.get("to_node", "?"))
            if r.get("relaxed"):
                new_dist = float(r.get("new_dist", 0.0))
                rel_notes.append(f"Relaja {to_node} ({new_dist:.0f})")
            else:
                rel_notes.append(f"Descarta {to_node}")
        action_text = ", ".join(rel_notes) if rel_notes else "Sin aristas"

        distances = step.get("distances") or {}
        predecessors = step.get("predecessors") or {}
        row_cells = []
        for n in nodes:
            dist_val = float(distances.get(n, float('inf')))
            prev_val = _tex_escape(predecessors.get(n) if predecessors.get(n) is not None else "-")
            d_str = f"{dist_val:.0f}" if math.isfinite(dist_val) else r"$\infty$"
            cell_text = f"{d_str} / {prev_val}"
            if n in closed_nodes:
                cell_text = f"\\textbf{{{d_str}}} / {prev_val}"
            row_cells.append(cell_text)

        cells_joined = " & ".join(row_cells)
        lines.append(f"        $k={k}$ & {_tex_escape(u)} ($d={d_u_str}$) & {action_text} & {cells_joined} \\\\")

    lines.extend([
        r"        \bottomrule",
        r"    \end{tabular}",
        r"    \vspace{0.15cm}",
        r"    \raggedright",
        r"    \textit{Nota.} Formato: $d[v] / \pi[v]$. Negrita: cerrados.",
        r"\end{table}"
    ])

    content = "\n".join(lines) + "\n"
    for p in output_paths:
        out = Path(p)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(content)


def export_results_summary_table(
    dist_results: Dict[str, Any],
    time_results: Dict[str, Any],
    output_paths: List[str]
) -> None:
    """Exporta resultados de distancias y tiempos."""
    from src.models.cusco_network import NODES_CUSCO
    nodes = list(NODES_CUSCO.keys())

    lines = [
        r"\begin{table}[H]",
        r"    \centering",
        r"    \fontsize{10}{12.5}\selectfont",
        r"    \setlength{\tabcolsep}{4pt}",
        r"    \caption{Distancias y tiempos óptimos.}",
        rf"    \label{{{_tex_label('tab:resultados_distancias')}}}",
        r"    \begin{tabularx}{\textwidth}{@{}clrrX@{}}",
        r"        \toprule",
        r"        \textbf{Nodo} & \textbf{Intersección} & \textbf{Dist. (m)} & \textbf{Tiempo (s)} & \textbf{Ruta} \\",
        r"        \midrule"
    ]

    d_map = dist_results.get("distances") or {}
    t_map = time_results.get("distances") or {}
    p_map = dist_results.get("paths") or {}
    for node in nodes:
        name = _tex_escape(NODES_CUSCO[node])
        d_val = float(d_map.get(node, float("inf")))
        t_val = float(t_map.get(node, float("inf")))
        d_str = f"{d_val:.1f}" if math.isfinite(d_val) else r"$\infty$"
        t_str = f"{t_val:.1f}" if math.isfinite(t_val) else r"$\infty$"
        raw_path = p_map.get(node) or []
        path_str = _tex_escape(" -> ".join(map(str, raw_path))) if raw_path else "-"
        lines.append(
            f"        \\textbf{{{_tex_escape(node)}}} & {name} & {d_str} & {t_str} & \\texttt{{{path_str}}} \\\\"
        )

    lines.extend([
        r"        \bottomrule",
        r"    \end{tabularx}",
        r"    \vspace{0.15cm}",
        r"    \raggedright",
        r"    \textit{Nota.} Origen: A.",
        r"\end{table}"
    ])

    content = "\n".join(lines) + "\n"
    for p in output_paths:
        out = Path(p)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(content)


def export_preliminary_benchmark_table(
    bench_data: List[Dict[str, Any]],
    output_paths: List[str]
) -> None:
    """Exporta benchmark de Dijkstra."""
    lines = [
        r"\begin{table}[H]",
        r"    \centering",
        r"    \fontsize{10}{12.5}\selectfont",
        r"    \setlength{\tabcolsep}{4pt}",
        r"    \caption{Benchmark de colas de prioridad.}",
        rf"    \label{{{_tex_label('tab:benchmark_preliminar')}}}",
        r"    \begin{tabularx}{\textwidth}{@{}lrrrX@{}}",
        r"        \toprule",
        r"        \textbf{Cola} & \textbf{Tiempo ($\mu s$)} & \textbf{Desv. ($\mu s$)} & \textbf{Speedup} & \textbf{Observaciones} \\",
        r"        \midrule"
    ]

    if not bench_data:
        lines.append(r"        Sin datos & -- & -- & -- & No se registraron mediciones. \\")
    else:
        base_name = bench_data[0].get("name", "-")
        base_time = float(bench_data[0].get("mean_us", 0.0))
        for idx, row in enumerate(bench_data):
            raw_name = row.get("name", "-")
            q_name = _tex_escape(raw_name)
            mean_t = float(row.get("mean_us", 0.0))
            std_t = float(row.get("std_us", 0.0))
            obs = _tex_escape(row.get("obs", ""))
            if idx == 0 and raw_name == base_name:
                speedup = r"\textbf{1.00x}"
                name_fmt = f"\\textbf{{{q_name}}}"
            elif base_time > 0 and mean_t > 0 and math.isfinite(base_time) and math.isfinite(mean_t):
                speedup = f"{base_time / mean_t:.2f}x"
                name_fmt = q_name
            else:
                speedup = "--"
                name_fmt = q_name
            lines.append(f"        {name_fmt} & {mean_t:.1f} & $\\pm {std_t:.1f}$ & {speedup} & {obs} \\\\")

    lines.extend([
        r"        \bottomrule",
        r"    \end{tabularx}",
        r"    \vspace{0.15cm}",
        r"    \raggedright",
        r"    \textit{Nota.} Tiempos medidos en el entorno local; el protocolo y las semillas se registran en el JSON de resultados.",
        r"\end{table}"
    ])

    content = "\n".join(lines) + "\n"
    for p in output_paths:
        out = Path(p)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(content)
