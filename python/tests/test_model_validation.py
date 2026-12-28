"""Pruebas de validación formal del modelo, precondiciones e instancias (AG-C7.1/C7.3)."""
from __future__ import annotations

from pathlib import Path
import pytest

from src.algorithms.a_star import a_star_solver, make_consistent_heuristic, validate_heuristic_consistency
from src.algorithms.dijkstra import dijkstra_solver
from src.algorithms.reference import bellman_ford
from src.cli import main as cli_main
from src.io.graph_io import InvalidInstanceError, load_instance, parse_edge_list
from src.models.cusco_network import load_cusco_instance
from src.utils.cost_model import CuscoCostModel, RoadSegment
from src.verification.certificate import verify_shortest_paths

ROOT = Path(__file__).resolve().parents[2]
INSTANCIAS_PRUEBAS = ROOT / "instancias_pruebas"


def test_cost_model_slope_and_uniform_climate_invariance():
    up = RoadSegment("A", "B", 300.0, "calle_centro", 4.0, "Tramo subida")
    down = RoadSegment("A", "B", 300.0, "calle_centro", -4.0, "Tramo bajada")
    flat = RoadSegment("A", "B", 300.0, "calle_centro", 0.0, "Tramo plano")

    t_flat = CuscoCostModel.calculate_cost(flat, metric="time")
    t_up = CuscoCostModel.calculate_cost(up, metric="time")
    t_down = CuscoCostModel.calculate_cost(down, metric="time")

    assert t_down == pytest.approx(t_flat)
    assert t_up == pytest.approx(t_flat * (1.0 + 2.5 * 0.04))

    base = load_cusco_instance("time", weather_multiplier=1.0)
    scaled = load_cusco_instance("time", weather_multiplier=1.0691)
    r_base = dijkstra_solver(base.nodes, base.adj, "A", queue_type="binary_heap")
    r_scaled = dijkstra_solver(scaled.nodes, scaled.adj, "A", queue_type="binary_heap")

    for node in base.nodes:
        assert r_scaled["paths"][node] == r_base["paths"][node]
        # Cada arista se redondea a 2 decimales en CuscoCostModel.calculate_cost
        assert r_scaled["distances"][node] == pytest.approx(r_base["distances"][node] * 1.0691, abs=0.05)


def test_preconditions_and_postconditions_for_dijkstra_and_astar():
    inst = load_cusco_instance("time")
    # Precondición: pesos negativos rechazados
    bad_adj = {v: list(edges) for v, edges in inst.adj.items()}
    bad_adj["A"].append(("B", -0.5))
    with pytest.raises(InvalidInstanceError):
        dijkstra_solver(inst.nodes, bad_adj, "A")

    # Precondición: heurística consistente y h(target) == 0
    h, scale = make_consistent_heuristic(inst.nodes, inst.adj, inst.coords, "E")
    assert scale > 0.0
    assert h("E") == 0.0
    validate_heuristic_consistency(inst.nodes, inst.adj, "E", h)

    # Poscondiciones: certificado O(V+E) y equivalencia con Bellman-Ford y A*
    d_res = dijkstra_solver(inst.nodes, inst.adj, "A", queue_type="4ary_heap")
    bf_res = bellman_ford(inst.nodes, inst.adj, "A")
    a_res = a_star_solver(inst.nodes, inst.adj, "A", "E", coords=inst.coords, queue_type="4ary_heap")

    cert = verify_shortest_paths(inst.nodes, inst.adj, "A", d_res)
    assert cert["ok"] is True
    assert d_res["distances"]["E"] == pytest.approx(bf_res["distances"]["E"], rel=1e-9)
    assert a_res["target_distance"] == pytest.approx(d_res["distances"]["E"], rel=1e-9)
    assert a_res["stats"]["expanded_nodes"] <= d_res["stats"]["visited_count"]


def test_cli_astar_handles_unreachable_target(capsys):
    rc = cli_main([
        "astar",
        "--inline",
        "A B 3; C D 2",
        "--source",
        "A",
        "--target",
        "D",
    ])
    out = capsys.readouterr().out
    assert rc == 0
    assert "costos idénticos" in out


def test_all_instancias_pruebas_files_are_valid_and_consistent():
    json_files = sorted((INSTANCIAS_PRUEBAS / "json").glob("*.json"))
    txt_files = sorted((INSTANCIAS_PRUEBAS / "csv_txt").glob("*"))
    table_files = sorted((INSTANCIAS_PRUEBAS / "nodos_aristas").glob("*.txt"))
    assert len(json_files) == 3
    assert len(txt_files) == 3
    assert len(table_files) == 3
    assert len(json_files) + len(txt_files) + len(table_files) == 9

    for path in json_files + txt_files:
        inst = load_instance(path, metric="time")
        source = inst.default_source or inst.nodes[0]
        res_bin = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="binary_heap")
        res_4 = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="4ary_heap")
        res_fib = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="fibonacci_heap")
        assert verify_shortest_paths(inst.nodes, inst.adj, source, res_bin)["ok"] is True
        for node in inst.nodes:
            assert res_4["distances"][node] == pytest.approx(res_bin["distances"][node], rel=1e-9)
            assert res_fib["distances"][node] == pytest.approx(res_bin["distances"][node], rel=1e-9)

    # Verifica los 3 archivos de instancias_pruebas/nodos_aristas/ (9/9 en total)
    def _parse_table_edges(path: Path) -> str:
        lines = ["directed"]
        in_edges = False
        for raw in path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if s.startswith("Origen | Destino"):
                in_edges = True
                continue
            if in_edges:
                if not s or s.startswith("Resultado"):
                    break
                parts = [p.strip() for p in s.split("|")]
                if len(parts) == 3:
                    lines.append(f"{parts[0]} {parts[1]} {parts[2]}")
        return "\n".join(lines)

    expected_tables = {
        "01_simple_tabla.txt": ("A", "F", 13.0, ["A", "B", "D", "E", "F"]),
        "02_intermedio_tabla.txt": ("A", "F", 144.45, ["A", "C", "F"]),
        "03_complejo_tabla.txt": ("A", "J", 187.0, ["A", "H", "F", "J"]),
    }
    assert {p.name for p in table_files} == set(expected_tables)

    for path in table_files:
        source, target, expected_dist, expected_path = expected_tables[path.name]
        inst = parse_edge_list(_parse_table_edges(path))
        res_bin = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="binary_heap")
        res_4 = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="4ary_heap")
        res_fib = dijkstra_solver(inst.nodes, inst.adj, source, queue_type="fibonacci_heap")
        assert verify_shortest_paths(inst.nodes, inst.adj, source, res_bin)["ok"] is True
        for node in inst.nodes:
            assert res_4["distances"][node] == pytest.approx(res_bin["distances"][node], rel=1e-9)
            assert res_fib["distances"][node] == pytest.approx(res_bin["distances"][node], rel=1e-9)
        assert res_bin["distances"][target] == pytest.approx(expected_dist, abs=1e-2)
        assert res_bin["paths"][target] == expected_path


def test_cost_model_overflow_and_generator_validation():
    from src.generators.instance_generator import (
        generate_synthetic_road_network,
        grid_network,
        random_directed_network,
        road_grid_network,
    )

    huge = RoadSegment("A", "B", 1e308, "peatonal", 100.0, "Overflow")
    with pytest.raises(ValueError, match="finito"):
        CuscoCostModel.calculate_cost(huge, metric="time", weather_multiplier=10.0)

    for bad_deg in (float("nan"), True, 0.0, -2.0):
        with pytest.raises(InvalidInstanceError):
            generate_synthetic_road_network(10, avg_degree=bad_deg)

    with pytest.raises(InvalidInstanceError):
        grid_network(3, 3, weight_mode="random", low=-1.0, high=5.0)
    with pytest.raises(InvalidInstanceError):
        grid_network(3, 3, weight_mode="random", low=10.0, high=5.0)
    with pytest.raises(InvalidInstanceError):
        road_grid_network(1, 1, metric="velocidad")

    complete = random_directed_network(12, 12 * 11, seed=9)
    assert complete.num_edges == 12 * 11
