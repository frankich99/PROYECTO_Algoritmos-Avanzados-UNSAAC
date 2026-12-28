"""
Casos adversos: manejo de entradas inválidas (lectura y validación).
"""
import json
from pathlib import Path

import pytest

from src.algorithms.dijkstra import dijkstra_solver
from src.algorithms.reference import NegativeCycleError, bellman_ford
from src.algorithms.registry import solve
from src.io.graph_io import (InvalidInstanceError, load_instance, parse_edge_list, parse_inline,
                             resolve_source, validate_graph)
from src.verification.certificate import verify_shortest_paths

INSTANCIAS_PRUEBAS = Path(__file__).resolve().parent.parent.parent / "instancias_pruebas"


# ---------------------------------------------------------------- validación del grafo
@pytest.mark.parametrize("nodes, adj, source, fragment", [
    ([], {}, None, "no tiene vértices"),
    (["A", "A"], {"A": []}, None, "repetidos"),
    (["A"], {"A": [("X", 1.0)]}, "A", "no existe"),
    (["A", "B"], {"A": [("B", -1.0)], "B": []}, "A", "peso negativo"),
    (["A", "B"], {"A": [("B", float("nan"))], "B": []}, "A", "finito"),
    (["A", "B"], {"A": [("B", float("inf"))], "B": []}, "A", "finito"),
    (["A", "B"], {"A": [("B", "diez")], "B": []}, "A", "no es numérico"),
    (["A", "B"], {"A": [("B",)], "B": []}, "A", "mal formada"),
    (["A"], {"A": [], "Q": []}, "A", "no declarado"),
    (["A"], {"A": []}, "Z", "origen"),
])
def test_validate_graph_rejects(nodes, adj, source, fragment):
    with pytest.raises(InvalidInstanceError, match=fragment):
        validate_graph(nodes, adj, source)


def test_dijkstra_refuses_negative_weights_for_every_queue():
    adj = {"A": [("B", 4.0), ("C", 2.0)], "C": [("B", -3.0)], "B": []}
    for q in ("binary_heap", "4ary_heap", "fibonacci_heap"):
        with pytest.raises(InvalidInstanceError):
            dijkstra_solver(["A", "B", "C"], adj, "A", queue_type=q)


def test_bellman_ford_handles_negative_weight_and_detects_negative_cycle(instances_dir):
    inst = load_instance(str(instances_dir / "invalidas" / "peso_negativo.txt"))
    res = solve(inst, "A", "bellman_ford")
    assert res["distances"] == {"A": 0.0, "B": -1.0, "C": 2.0}
    inst2 = load_instance(str(instances_dir / "invalidas" / "ciclo_negativo.txt"))
    with pytest.raises(NegativeCycleError):
        bellman_ford(inst2.nodes, inst2.adj, "A")


def test_unknown_queue_type():
    with pytest.raises(ValueError):
        dijkstra_solver(["A"], {"A": []}, "A", queue_type="cola_inexistente")


# ---------------------------------------------------------------- lectura de archivos
@pytest.mark.parametrize("fname, fragment", [
    ("peso_no_numerico.txt", "no es numérico"),
    ("campos_incompletos.txt", "3 campos"),
    ("nodo_inexistente.json", "no fue declarado"),
    ("json_mal_formado.json", "JSON mal formado"),
    ("nodos_duplicados.json", "repetidos"),
])
def test_invalid_files(instances_dir, fname, fragment):
    with pytest.raises(InvalidInstanceError, match=fragment):
        load_instance(str(instances_dir / "invalidas" / fname))


def test_missing_file_and_bad_extension(tmp_path):
    with pytest.raises(InvalidInstanceError, match="No existe"):
        load_instance(str(tmp_path / "no_existe.json"))
    bad = tmp_path / "grafo.xlsx"
    bad.write_text("x", encoding="utf-8")
    with pytest.raises(InvalidInstanceError, match="Extensión"):
        load_instance(str(bad))
    with pytest.raises(InvalidInstanceError, match="directorio"):
        load_instance(str(tmp_path))


def test_invalid_metric(instances_dir):
    with pytest.raises(InvalidInstanceError, match="Métrica"):
        load_instance(str(instances_dir / "cusco_centro.json"), metric="velocidad")


@pytest.mark.parametrize("payload, fragment", [
    ([1, 2, 3], "objeto"),
    ({"nodes": ["A"]}, "edges"),
    ({"edges": "A-B"}, "lista"),
    ({"edges": [["A", "B"]]}, "origen, destino, peso"),
    ({"edges": [{"origin": "A"}]}, "destination"),
    ({"edges": [{"origin": "A", "destination": "B"}]}, "weight"),
    ({"nodes": [{"name": "sin id"}], "edges": []}, "id"),
    ({"edges": [{"origin": "A", "destination": "B", "length_m": -5}]}, "longitud negativa"),
    ({"edges": [["A", "B", 1]], "source": "Q"}, "origen por defecto"),
])
def test_invalid_json_structures(tmp_path, payload, fragment):
    f = tmp_path / "inst.json"
    f.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(InvalidInstanceError, match=fragment):
        load_instance(str(f))


def test_non_utf8_file(tmp_path):
    f = tmp_path / "bin.txt"
    f.write_bytes(b"\xff\xfe\x00A B 1")
    with pytest.raises(InvalidInstanceError, match="UTF-8"):
        load_instance(str(f))


@pytest.mark.parametrize("spec", ["", "   ", "A B", "A B 1 2", "A B x"])
def test_invalid_inline(spec):
    with pytest.raises(InvalidInstanceError):
        parse_inline(spec)


# ---------------------------------------------------------------- lectura válida
def test_cusco_json_matches_builtin_model(instances_dir):
    from src.models.cusco_network import get_cusco_adjacency
    for metric in ("time", "distance"):
        inst = load_instance(str(instances_dir / "cusco_centro.json"), metric=metric)
        _, adj = get_cusco_adjacency(metric)
        assert inst.adj == adj
        assert inst.names["A"] == "Plaza Mayor del Cusco"


def test_inline_and_undirected():
    inst = parse_inline("undirected; A B 4; B C 2")
    assert ("A", 4.0) in inst.adj["B"] and ("B", 2.0) in inst.adj["C"]
    assert inst.num_edges == 4


def test_json_generic_formats_roundtrip(tmp_path):
    f = tmp_path / "g.json"
    f.write_text(json.dumps({"directed": False, "source": 1, "nodes": [1, 2, 3],
                             "edges": [[1, 2, 5], {"u": 2, "v": 3, "weight": 1.5}]}), encoding="utf-8")
    inst = load_instance(str(f))
    assert inst.default_source == 1 and inst.num_edges == 4
    out = inst.save_json(str(tmp_path / "copia.json"))
    again = load_instance(str(out))
    assert again.adj == inst.adj


def test_resolve_source_by_string_for_numeric_ids(tmp_path):
    f = tmp_path / "g.json"
    f.write_text(json.dumps({"edges": [[1, 2, 5]]}), encoding="utf-8")
    inst = load_instance(str(f))
    assert resolve_source(inst, "2") == 2
    with pytest.raises(InvalidInstanceError):
        resolve_source(inst, "99")


# ---------------------------------------------------------------- verificador detecta salidas incorrectas
def test_certificate_detects_wrong_outputs():
    nodes = ["A", "B", "C"]
    adj = {"A": [("B", 1.0), ("C", 5.0)], "B": [("C", 1.0)], "C": []}
    good = dijkstra_solver(nodes, adj, "A")
    assert verify_shortest_paths(nodes, adj, "A", good)["ok"]

    too_long = {**good, "distances": {**good["distances"], "C": 5.0}}
    assert not verify_shortest_paths(nodes, adj, "A", too_long)["ok"]          # (b) relajación pendiente

    too_short = {**good, "distances": {**good["distances"], "C": 1.0}}
    assert not verify_shortest_paths(nodes, adj, "A", too_short)["ok"]         # (c) cota no alcanzable

    negative_infinity = {**good, "distances": {**good["distances"], "C": float("-inf")}}
    assert not verify_shortest_paths(nodes, adj, "A", negative_infinity)["ok"]

    bad_path = {**good, "paths": {**good["paths"], "C": ["A", "C"]}}
    assert not verify_shortest_paths(nodes, adj, "A", bad_path)["ok"]          # (d) costo de ruta != d

    bad_source = {**good, "distances": {**good["distances"], "A": 1.0}}
    assert not verify_shortest_paths(nodes, adj, "A", bad_source)["ok"]        # (a)


def test_certificate_rejects_unreachable_zero_weight_cycle_with_finite_distances():
    nodes = ["s", "a", "b"]
    adj = {"s": [], "a": [("b", 0.0)], "b": [("a", 0.0)]}
    false_result = {
        "distances": {"s": 0.0, "a": 0.0, "b": 0.0},
        "predecessors": {"s": None, "a": "b", "b": "a"},
        "paths": {},
    }
    certificate = verify_shortest_paths(nodes, adj, "s", false_result)
    assert not certificate["ok"]
    assert any("ciclo" in message for message in certificate["violations"])


def test_certificate_rejects_reachable_zero_weight_predecessor_cycle():
    nodes = ["s", "a", "b"]
    adj = {"s": [("a", 0.0)], "a": [("b", 0.0)], "b": [("a", 0.0)]}
    false_result = {
        "distances": {"s": 0.0, "a": 0.0, "b": 0.0},
        "predecessors": {"s": None, "a": "b", "b": "a"},
        "paths": {},
    }
    assert not verify_shortest_paths(nodes, adj, "s", false_result)["ok"]


def test_certificate_checks_every_reported_finite_path():
    nodes = ["s", "a"]
    adj = {"s": [("a", 1.0)], "a": []}
    good = dijkstra_solver(nodes, adj, "s")
    assert not verify_shortest_paths(nodes, adj, "s", {**good, "paths": {"s": ["s"]}})["ok"]
    assert not verify_shortest_paths(nodes, adj, "s", {**good, "paths": {"s": ["a"], "a": ["s", "a"]}})["ok"]


def test_certificate_accepts_valid_zero_weight_path_without_materialized_paths():
    nodes = ["s", "a", "b"]
    adj = {"s": [("a", 0.0)], "a": [("b", 0.0)], "b": [("a", 0.0)]}
    result = dijkstra_solver(nodes, adj, "s", build_paths=False)
    assert verify_shortest_paths(nodes, adj, "s", result)["ok"]


def test_certificate_handles_long_predecessor_chain_iteratively():
    count = 2_000
    nodes = list(range(count))
    adj = {node: [(node + 1, 1.0)] if node + 1 < count else [] for node in nodes}
    result = {
        "distances": {node: float(node) for node in nodes},
        "predecessors": {node: node - 1 if node else None for node in nodes},
        "paths": {},
    }
    certificate = verify_shortest_paths(nodes, adj, 0, result)
    assert certificate["ok"]
    assert certificate["checked_paths"] == 0


def test_bellman_ford_detects_float64_underflow_negative_cycle():
    nodes = ["A", "B", "C"]
    adj = {"A": [("B", -1e308)], "B": [("C", -1e308)], "C": [("B", -1e308)]}
    with pytest.raises(NegativeCycleError):
        bellman_ford(nodes, adj, "A")
    with pytest.raises(InvalidInstanceError, match="no es numérico"):
        bellman_ford(["A", "B"], {"A": [("B", "5")], "B": []}, "A", validate=False)
    with pytest.raises(InvalidInstanceError, match="no es numérico"):
        bellman_ford(["A", "B"], {"A": [("B", True)], "B": []}, "A", validate=False)


@pytest.mark.parametrize("bad_weight", [True, False, "5"])
def test_validate_graph_rejects_bool_and_string_weights(bad_weight):
    with pytest.raises(InvalidInstanceError, match="no es numérico"):
        validate_graph(["A", "B"], {"A": [("B", bad_weight)], "B": []}, "A")


@pytest.mark.parametrize("payload", [
    {"directed": "false", "nodes": ["A"], "edges": []},
    {"nodes": [True], "edges": []},
    {"nodes": [None], "edges": []},
    {"nodes": [{"id": "A", "x": True, "y": 0.0}], "edges": []},
    {"nodes": [{"id": "A", "x": 0.0, "y": 1e309}], "edges": []},
    {"nodes": ["A", "B"], "edges": [{"origin": "A", "destination": "B", "length_m": 10, "street_type": "autopista"}]},
    {"nodes": [["unhashable"]], "edges": []},
    {"nodes": ["A", "B"], "edges": [["A", "B", "5"]]},
])
def test_json_loader_strict_validation(tmp_path, payload):
    f = tmp_path / "strict.json"
    raw = json.dumps(payload).replace("1e+309", "Infinity").replace("Infinity", "1e309")
    f.write_text(raw, encoding="utf-8")
    with pytest.raises(InvalidInstanceError):
        load_instance(str(f))


def test_parse_edge_list_directed_reset_and_bom_and_allow_nan_false(tmp_path):
    from src.io.graph_io import parse_edge_list
    inst = parse_edge_list("undirected\nA B 1\ndirected\nB\tC\t2\nnode,D\nsource,A\n")
    assert ("A", 1.0) in inst.adj["B"]
    assert ("B", 2.0) not in inst.adj["C"]
    assert "D" in inst.nodes and inst.default_source == "A"

    bom_file = tmp_path / "bom.txt"
    bom_file.write_bytes(b"\xef\xbb\xbfA B 3\n")
    loaded = load_instance(str(bom_file))
    assert loaded.adj["A"] == [("B", 3.0)]

    loaded.adj["A"] = [("B", float("nan"))]
    with pytest.raises(ValueError):
        loaded.save_json(str(tmp_path / "nan.json"))


def test_certificate_and_compare_edge_cases():
    from src.verification.certificate import compare_results
    nodes = ["A", "B"]
    adj = {"A": [("B", 2.0)], "B": []}
    good = dijkstra_solver(nodes, adj, "A")

    for bad_w in (True, "2", float("nan"), float("inf"), -1.0):
        res = verify_shortest_paths(nodes, {"A": [("B", bad_w)], "B": []}, "A", good)
        assert not res["ok"]

    assert verify_shortest_paths(nodes, {"A": [("B", -1.0)], "B": []}, "A",
                                 {"distances": {"A": 0.0, "B": -1.0}, "predecessors": {"A": None, "B": "A"}, "paths": {}},
                                 allow_negative=True)["ok"]
    assert not verify_shortest_paths(nodes, adj, "MISSING", good)["ok"]
    assert not verify_shortest_paths(nodes, adj, "A", {**good, "predecessors": None})["ok"]
    assert not verify_shortest_paths(["A", "B"], {"A": [], "B": []}, "A", {
        "distances": {"A": 0.0, "B": float("inf")},
        "predecessors": {"A": None, "B": "A"},
        "paths": {},
    })["ok"]
    assert not verify_shortest_paths(nodes, adj, "A", {**good, "paths": {"A": ["A"], "B": ["A", ["unhashable"], "B"]}})["ok"]

    with pytest.raises(ValueError):
        compare_results(adj, nodes, {})
    with pytest.raises(ValueError):
        compare_results(adj, nodes, {"a": good}, reference="missing")

    no_paths = {"distances": good["distances"]}
    assert compare_results(adj, nodes, {"a": no_paths, "b": no_paths})["distances_equal"]

    fake_path = {**good, "paths": {"A": ["A"], "B": ["A", "Z", "B"]}}
    cmp_bad = compare_results(adj, nodes, {"a": good, "b": fake_path})
    assert cmp_bad["path_mismatches"]
    assert cmp_bad["verdict"] == "DIFERENCIA (ERROR)"


def test_presentation_and_measurement_guards(tmp_path):
    from src.utils import presentation as pres
    from src.utils.measurement import measure, summarize_samples

    assert pres._jsonable_dist(float("-inf")) is None
    assert pres._jsonable_dist(float("nan")) is None
    rendered = pres.table(["H1", "H2", "H3"], [["only-one"]])
    assert "only-one" in rendered

    bom_res = tmp_path / "res.json"
    bom_res.write_bytes(b"\xef\xbb\xbf" + json.dumps({
        "source": "A",
        "distances": {"A": 0.0},
        "predecessors": {"A": None},
        "paths": {"A": ["A"]},
    }).encode("utf-8"))
    inst = parse_inline("node A")
    loaded = pres.load_results_json(str(bom_res), inst)
    assert "resultado" in loaded

    for bad in ([float("nan")], [float("inf")], [True]):
        with pytest.raises(ValueError):
            summarize_samples(bad)
    with pytest.raises(ValueError):
        measure(lambda: 1, runs=1, warmup=-1)


# ---------------------------------------------------------------- tablas por secciones (nodos_aristas)
@pytest.mark.parametrize("fname, expected_nodes, expected_edges, source, target, expected_cost, has_names", [
    ("01_simple_tabla.txt", 6, 9, "A", "F", 13.0, False),
    ("02_intermedio_tabla.txt", 6, 9, "A", "F", 144.45, True),
    ("03_complejo_tabla.txt", 10, 15, "A", "J", 187.0, True),
])
def test_sectioned_table_files_parse_and_solve(
    fname, expected_nodes, expected_edges, source, target, expected_cost, has_names
):
    path = INSTANCIAS_PRUEBAS / "nodos_aristas" / fname
    inst = load_instance(str(path))
    assert inst.num_nodes == expected_nodes
    assert inst.num_edges == expected_edges
    assert len(inst.coords) == expected_nodes
    assert inst.metadata["format"] == "nodos_aristas_tabla"
    assert inst.metadata["coordinate_kind"] == "lon_lat_wgs84"
    lon_a, lat_a = inst.coords["A"]
    assert -72.0 < lon_a < -71.9 and -13.6 < lat_a < -13.4
    assert bool(inst.names) is has_names
    res = dijkstra_solver(inst.nodes, inst.adj, source, target=target)
    assert res["distances"][target] == pytest.approx(expected_cost)
    assert verify_shortest_paths(inst.nodes, inst.adj, source, res)["ok"]


def test_sectioned_table_delimiters_undirected_and_optional_coords():
    tsv = (
        "--- NODOS ---\n"
        "ID\n"
        "A\n"
        "B\n"
        "--- ARISTAS NO DIRIGIDAS ---\n"
        "Origen\tDestino\tPeso\n"
        "A\tB\t3.5\n"
        "Nota: ejemplo sin coordenadas\n"
    )
    inst = parse_edge_list(tsv)
    assert inst.name == "tabla_importada"
    assert inst.coords == {}
    assert "coordinate_kind" not in inst.metadata
    assert inst.num_nodes == 2 and inst.num_edges == 2
    assert ("A", 3.5) in inst.adj["B"]

    csv_table = (
        "--- NODOS ---\n"
        "ID, Longitud, Latitud\n"
        "A, -71.978, -13.516\n"
        "B, -71.976, -13.515\n"
        "--- ARISTAS ---\n"
        "Origin, Destination, Weight\n"
        "A, B, 2\n"
    )
    inst_csv = parse_edge_list(csv_table)
    assert inst_csv.coords["A"] == (-71.978, -13.516)
    assert inst_csv.num_edges == 1


@pytest.mark.parametrize("text, fragment", [
    (
        "--- NODOS ---\nID | Latitud | Longitud\nA | -13.5 | -71.9\n"
        "--- ARISTAS ---\nOrigen | Destino | Peso\nA | Z | 4\n",
        "no fue declarado",
    ),
    (
        "--- NODOS ---\nA\nB\n"
        "--- ARISTAS ---\nA | B | -2\n",
        "peso negativo",
    ),
    (
        "--- NODOS ---\nA\nA\n"
        "--- ARISTAS ---\nA | A | 1\n",
        "repetido",
    ),
    (
        "--- NODOS ---\nA\nB\n"
        "--- ARISTAS ---\nOrigen | Destino | Peso\n",
        "no declara aristas",
    ),
    (
        "--- NODOS ---\nID | Latitud | Longitud\n"
        "--- ARISTAS ---\nA | B | 1\n",
        "no declara vértices",
    ),
    (
        "--- NODOS ---\nA | -13.5\nB\n"
        "--- ARISTAS ---\nA | B | 1\n",
        "fila de nodo inválida",
    ),
    (
        "--- NODOS ---\nA | nan | -71.9\nB\n"
        "--- ARISTAS ---\nA | B | 1\n",
        "coordenada no finita",
    ),
    (
        "--- NODOS ---\nA\nB\n"
        "--- ARISTAS ---\nA | B | inf\n",
        "finito",
    ),
])
def test_sectioned_table_rejects_invalid_inputs(text, fragment):
    with pytest.raises(InvalidInstanceError, match=fragment):
        parse_edge_list(text)


@pytest.mark.parametrize("subdir, fname", [
    ("csv_txt", "01_simple_lineal.txt"),
    ("csv_txt", "02_intermedio_cuadricula.csv"),
    ("csv_txt", "03_complejo_topografia_cusco.txt"),
    ("json", "01_simple_clrs.json"),
    ("json", "02_intermedio_cusco_centro.json"),
    ("json", "03_complejo_cusco_urbano.json"),
])
def test_existing_instancias_pruebas_csv_txt_and_json_pass(subdir, fname):
    inst = load_instance(str(INSTANCIAS_PRUEBAS / subdir / fname))
    validate_graph(inst.nodes, inst.adj, inst.default_source)
    assert inst.num_nodes > 0 and inst.num_edges > 0
