"""
Generador de figuras científicas para el informe LaTeX y el análisis experimental.
Produce gráficos vectoriales/rasterizados en alta resolución (300 DPI) bajo paleta accesible.
Grupo 5 - Algoritmos Avanzados (UNSAAC)
"""
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

# Asegurar importaciones locales
from src.models.cusco_network import NODES_CUSCO, ROAD_SEGMENTS
from src.utils.cost_model import CuscoCostModel

_LOGGER = logging.getLogger(__name__)
_DOT_SIMPLE_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DOT_KEYWORDS = {"node", "edge", "graph", "digraph", "subgraph", "strict"}


def _dot_escape(value: Any) -> str:
    """Escapa texto para cadenas entre comillas dobles en Graphviz DOT."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


def _dot_id(value: Any) -> str:
    """Conserva identificadores simples sin comillas y cita/escapa cualquier otro."""
    text = str(value)
    if _DOT_SIMPLE_ID_RE.match(text) and text.lower() not in _DOT_KEYWORDS:
        return text
    return f'"{_dot_escape(text)}"'


def generate_network_plot(output_paths: List[str]) -> None:
    """Genera la visualización gráfica de la topología vial del Centro Histórico del Cusco."""
    pos = {
        "A": (0.0, 2.0),     # Plaza Mayor
        "B": (-2.8, 0.8),    # Plaza Regocijo
        "C": (2.8, 0.5),     # Qorikancha
        "D": (-4.2, -1.8),   # Plaza San Francisco
        "E": (-1.8, -3.5),   # Mercado San Pedro
        "F": (3.5, -2.5)     # Limacpampa
    }

    fig, ax = plt.subplots(figsize=(10, 8), dpi=300)
    try:
        ax.set_facecolor('#f8fafc')

        for seg in ROAD_SEGMENTS:
            x1, y1 = pos[seg.origin]
            x2, y2 = pos[seg.destination]

            # Flecha dirigida
            ax.annotate(
                "", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(
                    arrowstyle="-|>", color="#1e3a8a", lw=2.2,
                    shrinkA=22, shrinkB=22, mutation_scale=18
                )
            )

            mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
            cost_time = CuscoCostModel.calculate_cost(seg, metric='time')
            label = f"{int(seg.length_m)}m\n({cost_time:.1f}s, {seg.gradient_pct:+.1f}%)"
            ax.text(
                mid_x, mid_y, label,
                fontsize=8, ha='center', va='center',
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#cbd5e1", alpha=0.95),
                fontweight='bold', color="#0f172a"
            )

        for node_id, (x, y) in pos.items():
            color = "#10b981" if node_id == "A" else "#2563eb"
            circle = plt.Circle((x, y), 0.38, color=color, ec="#0f172a", lw=2.2, zorder=4)
            ax.add_patch(circle)
            ax.text(x, y, node_id, color="white", fontsize=14, weight="bold", ha="center", va="center", zorder=5)

            name = NODES_CUSCO[node_id]
            offset_y = 0.58 if y >= 0 else -0.58
            ax.text(x, y + offset_y, name, fontsize=9.5, weight="bold", ha="center", va="center", color="#0f172a",
                    bbox=dict(boxstyle="round,pad=0.15", fc="#f1f5f9", ec="none", alpha=0.8))

        ax.set_xlim(-5.5, 5.0)
        ax.set_ylim(-4.8, 3.2)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title("Red Vial Dirigida: Centro Histórico del Cusco\n(Distancias, Tiempos de Emergencia y Pendientes)",
                     fontsize=13, weight="bold", pad=20, color="#0f172a")

        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_cost_comparison_plot(output_paths: List[str]) -> None:
    """Genera gráfico comparativo entre Distancia Pura vs Costo de Tiempo de Emergencia con alta legibilidad."""
    segments_labels = [f"{s.origin} -> {s.destination}\n({s.street_name[:16]})" for s in ROAD_SEGMENTS]
    distances = [s.length_m for s in ROAD_SEGMENTS]
    times = [CuscoCostModel.calculate_cost(s, metric='time') for s in ROAD_SEGMENTS]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 5.8), dpi=300)
    try:
        # Gráfico 1: Distancia física
        ax1.barh(segments_labels, distances, color="#3b82f6", edgecolor="#1e40af", height=0.62)
        ax1.set_xlabel("Distancia Física (Metros)", fontsize=11.5, weight="bold")
        ax1.set_title("Longitud Métrica por Tramo Vial", fontsize=12.5, weight="bold", pad=10)
        ax1.tick_params(axis='x', labelsize=10.5)
        ax1.tick_params(axis='y', labelsize=10)
        ax1.grid(axis='x', linestyle='--', alpha=0.6)
        for i, v in enumerate(distances):
            ax1.text(v + 12, i, f"{int(v)} m", va='center', fontsize=10, weight='bold', color="#1e40af")
        ax1.set_xlim(0, max(distances) * 1.15 if distances else 1.0)

        # Gráfico 2: Tiempo estimado
        ax2.barh(segments_labels, times, color="#f59e0b", edgecolor="#b45309", height=0.62)
        ax2.set_xlabel("Tiempo Estimado de Viaje (Segundos)", fontsize=11.5, weight="bold")
        ax2.set_title("Costo de Desplazamiento con Impedancia Andina", fontsize=12.5, weight="bold", pad=10)
        ax2.tick_params(axis='x', labelsize=10.5)
        ax2.tick_params(axis='y', labelsize=10)
        ax2.grid(axis='x', linestyle='--', alpha=0.6)
        for i, v in enumerate(times):
            ax2.text(v + 3.5, i, f"{v:.1f} s", va='center', fontsize=10, weight='bold', color="#b45309")
        ax2.set_xlim(0, max(times) * 1.16 if times else 1.0)

        fig.tight_layout()
        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_scalability_plot(benchmark_results: Dict[str, Any], output_paths: List[str]) -> None:
    """Curvas de mediana e IQR para los perfiles disperso y denso."""
    profiles = benchmark_results["profiles"]
    names = [name for name in ("sparse", "dense") if name in profiles]
    if not names:
        raise ValueError("No hay perfiles disponibles para graficar.")
    fig, axes = plt.subplots(1, len(names), figsize=(7 * len(names), 5.5), dpi=300, squeeze=False)
    try:
        styles = {
            "binary_heap": ("#1f4e79", "o", "Binary Heap"),
            "4ary_heap": ("#2f6b3f", "s", "4-ary Heap"),
            "fibonacci_heap": ("#9b3a32", "^", "Fibonacci Heap"),
        }
        for axis, profile_name in zip(axes[0], names):
            profile = profiles[profile_name]
            scales = profile["scales"]
            for queue, (color, marker, label) in styles.items():
                if queue not in profile["data"]:
                    continue
                rows = profile["data"][queue]
                medians = np.array([row["median_us"] for row in rows])
                lower = medians - np.array([row["q1_us"] for row in rows])
                upper = np.array([row["q3_us"] for row in rows]) - medians
                axis.errorbar(
                    scales, medians, yerr=np.vstack([lower, upper]), marker=marker,
                    color=color, label=label, linewidth=2, capsize=3,
                )
            axis.set_xscale("log")
            axis.set_yscale("log")
            axis.set_xlabel(r"Vértices $|V|$")
            axis.set_ylabel(r"Tiempo, mediana [$\mu$s]")
            title = r"Disperso: $|E| = 4|V|$" if profile_name == "sparse" else r"Denso: $|E| = 0.08|V|(|V|-1)$"
            axis.set_title(title)
            axis.grid(True, which="both", linestyle=":", alpha=0.45)
            axis.legend(frameon=False)

        fig.tight_layout()
        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_pilot_plot(results: Dict[str, Any], output_path: str) -> None:
    """Visualiza las muestras reales del piloto, sin inferir un ganador."""
    queues = ("binary_heap", "4ary_heap", "fibonacci_heap")
    labels = ("Binario", "4-ario", "Fibonacci")
    colors = ("#1f4e79", "#2f6b3f", "#9b3a32")
    profiles = (("sparse", "Disperso"), ("dense", "Denso"))
    maximum = max(
        max(results["profiles"][profile]["data"][queue][0]["samples_us"])
        for profile, _ in profiles for queue in queues
    )
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), dpi=300, sharey=True)
    try:
        for ax, (profile, name) in zip(axes, profiles):
            data = results["profiles"][profile]["data"]
            first = data[queues[0]][0]
            for index, (queue, color) in enumerate(zip(queues, colors)):
                row = data[queue][0]
                samples = row["samples_us"]
                offsets = np.linspace(-0.13, 0.13, len(samples))
                ax.scatter(index + offsets, samples, s=48, color=color,
                           edgecolor="white", linewidth=0.5, zorder=3)
                ax.plot([index - 0.23, index + 0.23], [row["median_us"]] * 2,
                        color="#111827", linewidth=1.6, zorder=2)
            ax.set_title(f"{name}: {first['nodes']} nodos, {first['edges']} aristas", fontsize=12)
            ax.set_xticks(range(3), labels, fontsize=11)
            ax.tick_params(axis="y", labelsize=10)
            ax.set_ylim(0, maximum * 1.15)
            ax.grid(axis="y", linestyle=":", alpha=0.5)
            ax.set_axisbelow(True)
            ax.text(0.98, 0.96, f"Semilla {first['instance_seeds'][0]}",
                    transform=ax.transAxes, ha="right", va="top", fontsize=10)
        axes[0].set_ylabel("Tiempo por muestra (microsegundos)", fontsize=11)
        fig.tight_layout()
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(destination, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_operations_breakdown_plot(benchmark_results: Dict[str, Any], output_paths: List[str]) -> None:
    """Genera gráfico del desglose cuantitativo de operaciones elementales."""
    profile = benchmark_results["profiles"]["sparse"]
    scales = profile["scales"]
    ops_bin = [row["operations_mean"] for row in profile["data"]["binary_heap"]]

    inserts = [op.get("insert_ops", scales[i]) for i, op in enumerate(ops_bin)]
    extract_mins = [op.get("extract_min_ops", scales[i]) for i, op in enumerate(ops_bin)]
    decrease_keys = [op.get("decrease_key_ops", 0) for op in ops_bin]
    relax_attempts = [op.get("relax_attempts", 0) for op in ops_bin]

    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=300)
    try:
        x = np.arange(len(scales))
        width = 0.2

        ax.bar(x - 1.5 * width, inserts, width, label='Insert (|V|)', color='#3b82f6')
        ax.bar(x - 0.5 * width, extract_mins, width, label='Extract-Min (|V|)', color='#10b981')
        ax.bar(x + 0.5 * width, decrease_keys, width, label='Decrease-Key Efectivos', color='#f59e0b')
        ax.bar(x + 1.5 * width, relax_attempts, width, label='Intentos de Relajación (relax_attempts)', color='#8b5cf6')

        ax.set_xticks(x)
        ax.set_xticklabels([f"|V|={n}" for n in scales], fontsize=9, weight='bold')
        ax.set_ylabel("Número de Operaciones", fontsize=10, weight='bold')
        ax.set_yscale('log')
        ax.set_title("Distribución de Operaciones Elementales de Dijkstra (Perfil Disperso Sintético)",
                     fontsize=11, weight='bold', pad=15)
        ax.grid(axis='y', linestyle='--', alpha=0.6)
        ax.legend(frameon=True, facecolor='white', framealpha=0.95)

        fig.tight_layout()
        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_osm_route_plot(instance, path: List[Any], output_paths: List[str]) -> None:
    """Dibuja la topología OSM local y una ruta sin requerir teselas web."""
    fig, ax = plt.subplots(figsize=(8.2, 7.2), dpi=300)
    try:
        for u in instance.nodes:
            if u not in instance.coords:
                continue
            x1, y1 = instance.coords[u]
            for v, _weight in instance.adj.get(u, []):
                if v in instance.coords:
                    x2, y2 = instance.coords[v]
                    ax.plot([x1, x2], [y1, y2], color="#c9c2b7", linewidth=0.35, alpha=0.55)
        route_nodes = [node for node in (path or []) if node in instance.coords]
        if route_nodes:
            route_x = [instance.coords[node][0] for node in route_nodes]
            route_y = [instance.coords[node][1] for node in route_nodes]
            ax.plot(route_x, route_y, color="#681c32", linewidth=2.8, zorder=3, label="Ruta mínima")
            ax.scatter(route_x[0], route_y[0], color="#2f6b3f", s=55, zorder=4, label="Origen")
            ax.scatter(route_x[-1], route_y[-1], color="#8a6418", s=55, zorder=4, label="Destino")
            ax.legend(frameon=False)
        ax.set_xlabel("Longitud")
        ax.set_ylabel("Latitud")
        ax.set_title("Consulta representativa en la red vial OSM de Cusco")
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(False)
        fig.tight_layout()
        for path_str in output_paths:
            destination = Path(path_str)
            destination.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(destination, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_architecture_diagram(output_paths: List[str]) -> None:
    """Genera un diagrama gráfico de arquitectura del software en alta resolución."""
    fig, ax = plt.subplots(figsize=(12, 7), dpi=300)
    try:
        ax.set_facecolor('#f8fafc')

        # Capas horizontales
        layers = [
            ("4. Capa de Validación, Experimentación y Reportes\n(tests/test_dijkstra.py, scalability_benchmark.py, latex_exporter.py)", 5.2, "#8b5cf6", "#ede9fe"),
            ("3. Capa de Algoritmos de Caminos Mínimos\n(algorithms/dijkstra.py - Inyección de Colas y Telemetría)", 3.6, "#10b981", "#d1fae5"),
            ("2. Capa de Estructuras de Datos (Colas de Prioridad con Decrease-Key)\n(IndexedMinHeap, DAryHeap d=4, FibonacciHeap)", 2.0, "#f59e0b", "#fef3c7"),
            ("1. Capa de Modelos Viales y Datos Geoespaciales\n(models/cusco_network.py, utils/cost_model.py, data/cusco_centro_network.json)", 0.4, "#2563eb", "#dbeafe")
        ]

        for title, y, border_color, fill_color in layers:
            rect = patches.FancyBboxPatch(
                (-5.5, y - 0.55), 11.0, 1.1,
                boxstyle="round,pad=0.2",
                fc=fill_color, ec=border_color, lw=2.2
            )
            ax.add_patch(rect)
            ax.text(0, y, title, ha='center', va='center', fontsize=10.5, weight='bold', color="#0f172a")

        # Flechas de dependencia descendente
        for y_arrow in [4.4, 2.8, 1.2]:
            ax.annotate(
                "", xy=(0, y_arrow - 0.4), xytext=(0, y_arrow + 0.4),
                arrowprops=dict(arrowstyle="-|>", color="#475569", lw=2.5, mutation_scale=20)
            )

        ax.set_xlim(-6.5, 6.5)
        ax.set_ylim(-0.6, 6.4)
        ax.axis("off")
        ax.set_title("Diagrama de Arquitectura Modular del Sistema (4 Capas Desacopladas)",
                     fontsize=13, weight="bold", pad=20, color="#0f172a")

        fig.tight_layout()
        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_heaps_comparison_diagram(output_paths: List[str]) -> None:
    """Genera diagrama esquemático comparando las tres estructuras de montículos en memoria."""
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15, 5), dpi=300)
    try:
        for ax in [ax1, ax2, ax3]:
            ax.set_facecolor('#f8fafc')
            ax.axis('off')

        # 1. Binary Heap Indexado
        ax1.set_title("1. Binary Min-Heap Indexado\n(Arreglo Contiguo + Tabla Hash Inversa)", fontsize=10.5, weight='bold', color="#1e3a8a")
        # Nodos de árbol binario
        ax1.plot([0, -1], [2, 1], 'k-', lw=1.5)
        ax1.plot([0, 1], [2, 1], 'k-', lw=1.5)
        ax1.plot([-1, -1.5], [1, 0], 'k-', lw=1.5)
        ax1.plot([-1, -0.5], [1, 0], 'k-', lw=1.5)
        ax1.scatter([0, -1, 1, -1.5, -0.5], [2, 1, 1, 0, 0], s=350, c='#3b82f6', ec='#1e3a8a', lw=2, zorder=3)
        ax1.text(0, 2, "A:0", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax1.text(-1, 1, "B:180", ha='center', va='center', color='white', weight='bold', fontsize=7)
        ax1.text(1, 1, "C:450", ha='center', va='center', color='white', weight='bold', fontsize=7)
        ax1.text(-1.5, 0, "D:400", ha='center', va='center', color='white', weight='bold', fontsize=6.5)
        ax1.text(-0.5, 0, "E:650", ha='center', va='center', color='white', weight='bold', fontsize=6.5)
        ax1.text(0, -0.9, "Array: [A, B, C, D, E]\npos_map: {A:0, B:1, C:2, D:3, E:4}\nDecrease-Key: O(log |V|)",
                 ha='center', fontsize=8.5, bbox=dict(boxstyle="round", fc="#dbeafe", ec="#3b82f6"))

        # 2. 4-ary Heap
        ax2.set_title("2. 4-ary Heap Contiguo (d=4)\n(Alta localidad de caché L1/L2)", fontsize=10.5, weight='bold', color="#15803d")
        for dx in [-1.5, -0.5, 0.5, 1.5]:
            ax2.plot([0, dx], [2, 0.8], 'k-', lw=1.2)
        ax2.scatter([0, -1.5, -0.5, 0.5, 1.5], [2, 0.8, 0.8, 0.8, 0.8], s=350, c='#22c55e', ec='#15803d', lw=2, zorder=3)
        ax2.text(0, 2, "Raíz", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax2.text(-1.5, 0.8, "H1", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax2.text(-0.5, 0.8, "H2", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax2.text(0.5, 0.8, "H3", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax2.text(1.5, 0.8, "H4", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax2.text(0, -0.9, "Altura: ceil(log4 |V|) = 0.5 log2 |V|\n4 hijos adyacentes en memoria\nDecrease-Key: O(log4 |V|)",
                 ha='center', fontsize=8.5, bbox=dict(boxstyle="round", fc="#dcfce7", ec="#22c55e"))

        # 3. Fibonacci Heap
        ax3.set_title("3. Fibonacci Heap\n(Lista Circular + Consolidación Perezosa)", fontsize=10.5, weight='bold', color="#991b1b")
        # Raíces enlazadas horizontalmente con flechas bidireccionales
        ax3.annotate("", xy=(-0.35, 1.8), xytext=(-1.35, 1.8),
                     arrowprops=dict(arrowstyle="<->", color="#dc2626", lw=2))
        ax3.annotate("", xy=(1.15, 1.8), xytext=(-0.05, 1.8),
                     arrowprops=dict(arrowstyle="<->", color="#dc2626", lw=2))
        ax3.plot([-1.5, -1.5], [1.8, 0.8], 'k-', lw=1.5)
        ax3.plot([-0.2, -0.2], [1.8, 0.8], 'k-', lw=1.5)
        ax3.scatter([-1.5, -0.2, 1.3], [1.8, 1.8, 1.8], s=350, c='#ef4444', ec='#b91c1c', lw=2, zorder=3)
        ax3.scatter([-1.5, -0.2], [0.8, 0.8], s=280, c='#f87171', ec='#b91c1c', lw=1.5, zorder=3)
        ax3.text(-1.5, 1.8, "T1", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax3.text(-0.2, 1.8, "T2", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax3.text(1.3, 1.8, "Min", ha='center', va='center', color='white', weight='bold', fontsize=8)
        ax3.text(0, -0.9, "Árboles de grado dinámico\nCortes en cascada (cascading cuts)\nDecrease-Key: O(1) Amortizado",
                 ha='center', fontsize=8.5, bbox=dict(boxstyle="round", fc="#fee2e2", ec="#ef4444"))

        for ax in [ax1, ax2, ax3]:
            ax.set_xlim(-2.2, 2.2)
            ax.set_ylim(-1.5, 2.5)

        fig.tight_layout()
        for path_str in output_paths:
            p = Path(path_str)
            p.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(p, bbox_inches="tight")
    finally:
        plt.close(fig)


def generate_graphviz_dot(metric: str = "time", highlight_path: Optional[List[str]] = None) -> str:
    """
    Genera el código fuente DOT de Graphviz para la red vial del Cusco.
    Permite visualizar la red vial dirigida con atributos topográficos reales
    y opcionalmente resaltar un camino óptimo calculado por Dijkstra.
    """
    from src.models.cusco_network import ROAD_SEGMENTS, NODES_CUSCO
    from src.utils.cost_model import CuscoCostModel

    lines = [
        "digraph CuscoRoadNetwork {",
        '    graph [rankdir=LR, bgcolor="#f8fafc", fontname="Helvetica", pad="0.4", nodesep="0.6", ranksep="0.9"];',
        '    node [shape=box, style="filled,rounded", fontname="Helvetica-Bold", fontsize=10, margin="0.2,0.1", penwidth=1.8];',
        '    edge [fontname="Helvetica", fontsize=8.5, arrowsize=0.75, penwidth=1.5];',
        ""
    ]

    opt_edges = set()
    if highlight_path and len(highlight_path) >= 2:
        for i in range(len(highlight_path) - 1):
            opt_edges.add((highlight_path[i], highlight_path[i + 1]))

    for node_id, name in NODES_CUSCO.items():
        if node_id == "A":
            fill = "#10b981"
            fontcol = "white"
            bordercol = "#047857"
        elif highlight_path and node_id in highlight_path:
            fill = "#3b82f6"
            fontcol = "white"
            bordercol = "#1d4ed8"
        else:
            fill = "#ffffff"
            fontcol = "#0f172a"
            bordercol = "#94a3b8"

        label = f"{_dot_escape(node_id)}\\n{_dot_escape(name)}"
        lines.append(
            f'    {_dot_id(node_id)} [label="{label}", fillcolor="{fill}", fontcolor="{fontcol}", color="{bordercol}"];'
        )

    lines.append("")

    for seg in ROAD_SEGMENTS:
        cost = CuscoCostModel.calculate_cost(seg, metric=metric)
        unit = "s" if metric == "time" else "m"
        slope_sign = "+" if seg.gradient_pct > 0 else ""
        street_label = _dot_escape(seg.street_name[:18])
        edge_label = f"{int(seg.length_m)}m | {cost:.1f}{unit}\\n({street_label}, {slope_sign}{seg.gradient_pct:.1f}%)"

        is_opt = (seg.origin, seg.destination) in opt_edges
        if is_opt:
            edge_attrs = f'label="{edge_label}", color="#16a34a", fontcolor="#15803d", penwidth=3.2, weight=5'
        else:
            edge_attrs = f'label="{edge_label}", color="#64748b", fontcolor="#475569", penwidth=1.3'

        lines.append(f"    {_dot_id(seg.origin)} -> {_dot_id(seg.destination)} [{edge_attrs}];")

    lines.append("}")
    return "\n".join(lines)


def export_graphviz_dot(
    output_paths: List[str],
    metric: str = "time",
    highlight_path: Optional[List[str]] = None,
) -> str:
    """
    Exporta el archivo de especificación .dot para Graphviz y opcionalmente renderiza
    si la herramienta 'dot' o el paquete python 'graphviz' está disponible.
    """
    dot_content = generate_graphviz_dot(metric=metric, highlight_path=highlight_path)
    for p_str in output_paths:
        p = Path(p_str)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(dot_content)

        try:
            import graphviz
            src = graphviz.Source(dot_content)
            render_base = str(p.with_suffix(''))
            src.render(render_base, format='png', cleanup=True)
        except ImportError:
            _LOGGER.debug("Paquete opcional 'graphviz' no instalado; solo se exportó %s.", p)
        except (OSError, RuntimeError, ValueError) as exc:
            _LOGGER.warning("No se pudo renderizar %s con Graphviz: %s", p, exc)

    return dot_content
