"""Genera el gráfico de nodos y ruta óptima de la red ilustrativa del Centro Histórico de Cusco."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx


REPO_ROOT = Path(__file__).resolve().parents[2]


def generate_cusco_route_figure() -> None:
    fig, ax = plt.subplots(figsize=(11.5, 7.2), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Coordenadas esquemáticas inspiradas en la disposición del Centro Histórico
    coords = {
        "A": (0.20, 0.35),     # Plaza Mayor
        "B": (-1.80, 0.65),    # Regocijo
        "C": (1.90, -1.85),    # Qorikancha
        "D": (-3.70, -0.55),   # San Francisco
        "E": (-4.20, -2.55),   # Mercado San Pedro
        "F": (4.00, -3.10),    # Limacpampa
    }

    # Etiquetas descriptivas ubicadas fuera de los círculos para evitar recortes
    node_callouts = {
        "A": ("Plaza Mayor\n(3,399 m.s.n.m.)", (0.68, 0.56), "left", "center"),
        "B": ("Regocijo\n(Cusipata)", (-2.28, 1.18), "center", "bottom"),
        "C": ("Qorikancha\n(Santo Domingo)", (2.42, -1.52), "left", "center"),
        "D": ("San Francisco\n(Plaza)", (-4.22, -0.35), "right", "center"),
        "E": ("Mercado\nSan Pedro", (-4.20, -3.16), "center", "top"),
        "F": ("Limacpampa\n(Grande)", (4.00, -3.68), "center", "top"),
    }

    # Tiempos exactos consistentes con cusco_centro_network.json y CuscoCostModel
    edges = [
        ("A", "B", "Espaderos\n+1.5% (44.82 s)", (-0.70, 0.96), 0.10),
        ("A", "C", "Loreto\n-2.0% (108.0 s)", (1.92, -0.52), 0.05),
        ("B", "D", "Garcilaso\n+3.0% (56.76 s)", (-3.15, 0.42), 0.08),
        ("B", "C", "Almagro\n-1.0% (96.0 s)", (-0.18, -0.42), 0.06),
        ("C", "F", "Ahuacpinta\n+0.5% (36.45 s)", (3.72, -2.26), 0.05),
        ("C", "E", "Matará\n+2.0% (151.2 s)", (-0.55, -2.18), 0.07),
        ("D", "E", "Santa Clara\n+2.5% (63.75 s)", (-4.72, -1.55), 0.06),
        ("D", "C", "Marqués\n-2.5% (120.0 s)", (-1.42, -1.35), 0.06),
        ("E", "F", "Tullumayo\n-1.0% (72.0 s)", (1.15, -3.26), 0.10),
    ]

    G = nx.DiGraph()
    for node_id, pos in coords.items():
        G.add_node(node_id, pos=pos)
    for u, v, label, _, _ in edges:
        G.add_edge(u, v, label=label)

    optimal_edges = {("A", "C"), ("C", "F")}
    optimal_nodes = ["A", "C", "F"]
    other_nodes = [n for n in G.nodes() if n not in optimal_nodes]

    # Dibujar aristas por curvatura individual para que las flechas queden limpias
    for u, v, _, _, rad in edges:
        is_opt = (u, v) in optimal_edges
        nx.draw_networkx_edges(
            G,
            coords,
            edgelist=[(u, v)],
            edge_color="#681c32" if is_opt else "#877d77",
            width=3.6 if is_opt else 1.7,
            alpha=0.95 if is_opt else 0.65,
            arrowsize=20 if is_opt else 15,
            arrowstyle="-|>",
            node_size=1550 if is_opt else 1350,
            connectionstyle=f"arc3,rad={rad}",
            ax=ax,
        )

    # Dibujar nodos con tamaño uniforme y solo el identificador al centro
    nx.draw_networkx_nodes(
        G,
        coords,
        nodelist=other_nodes,
        node_color="#f7f3ea",
        edgecolors="#53484b",
        node_size=1350,
        linewidths=2.0,
        ax=ax,
    )
    nx.draw_networkx_nodes(
        G,
        coords,
        nodelist=optimal_nodes,
        node_color="#681c32",
        edgecolors="#8a6418",
        node_size=1550,
        linewidths=2.8,
        ax=ax,
    )

    for node_id, (x, y) in coords.items():
        is_opt = node_id in optimal_nodes
        ax.text(
            x,
            y,
            node_id,
            ha="center",
            va="center",
            fontsize=13.5,
            fontweight="bold",
            color="#ffffff" if is_opt else "#1f1b1c",
            zorder=10,
        )

        text, (lx, ly), ha, va = node_callouts[node_id]
        ax.text(
            lx,
            ly,
            text,
            ha=ha,
            va=va,
            fontsize=8.8,
            fontweight="bold",
            color="#341e25" if is_opt else "#2c2627",
            bbox=dict(
                boxstyle="round,pad=0.25",
                facecolor="#fff8ec" if is_opt else "#fbf9f5",
                edgecolor="#8a6418" if is_opt else "#cfc6bc",
                linewidth=1.1 if is_opt else 0.85,
                alpha=0.96,
            ),
            zorder=11,
        )

    # Etiquetas de aristas en posiciones verificadas sin solapamiento
    for u, v, label, (lx, ly), _ in edges:
        is_opt = (u, v) in optimal_edges
        ax.text(
            lx,
            ly,
            label,
            fontsize=7.8,
            fontweight="bold" if is_opt else "normal",
            ha="center",
            va="center",
            color="#341e25" if is_opt else "#2b2627",
            bbox=dict(
                boxstyle="round,pad=0.24",
                facecolor="#fff5e0" if is_opt else "#ffffff",
                edgecolor="#681c32" if is_opt else "#b8a99a",
                alpha=0.95,
                lw=1.2 if is_opt else 0.9,
            ),
            zorder=12,
        )

    ax.set_title(
        "Red Vial y Ruta Óptima en el Centro Histórico de Cusco\n"
        "Ruta mínima calculada: A (Plaza Mayor) → C (Qorikancha) → F (Limacpampa) | Costo: 144.45 s",
        fontsize=12.0,
        fontweight="bold",
        pad=14,
        color="#341e25",
    )

    info_text = (
        "Modelo Topográfico y de Relieve:\n"
        "• Penalización de subida: F_pendiente = 1 + 2.5 × max(0, pendiente/100)\n"
        "• Velocidades nominales: Calle colonial 15 km/h | Avenida 35 km/h\n"
        "• Certificación: Dijkstra (3 colas) y Bellman-Ford idénticos (brecha dual = 0)"
    )
    ax.text(
        0.015,
        0.02,
        info_text,
        transform=ax.transAxes,
        fontsize=8.1,
        verticalalignment="bottom",
        color="#1f1b1c",
        bbox=dict(
            boxstyle="round,pad=0.48",
            facecolor="#ffffff",
            edgecolor="#8a6418",
            lw=1.2,
            alpha=0.96,
        ),
        zorder=12,
    )

    ax.set_xlim(-5.65, 5.25)
    ax.set_ylim(-4.75, 1.85)
    ax.axis("off")
    plt.tight_layout()

    outputs = [
        REPO_ROOT / "latex" / "figuras" / "grafo_nodos_rutas_centro.png",
        REPO_ROOT / "data" / "grafo_nodos_rutas_centro.png",
        REPO_ROOT / "web" / "public" / "data" / "grafo_nodos_rutas_centro.png",
    ]
    dist_data_dir = REPO_ROOT / "web" / "dist" / "data"
    if dist_data_dir.is_dir():
        outputs.append(dist_data_dir / "grafo_nodos_rutas_centro.png")

    for out_path in outputs:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.12)
        print(f"Generado exitosamente: {out_path}")

    plt.close(fig)


if __name__ == "__main__":
    generate_cusco_route_figure()
