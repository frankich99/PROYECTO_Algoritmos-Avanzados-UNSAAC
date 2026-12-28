"""
Pruebas de integración de la interfaz común (comandos de main.py).
"""
import json

import pytest

from src.cli import cmd_menu, main as cli


def test_list(capsys):
    assert cli(["list"]) == 0
    out = capsys.readouterr().out
    for name in ("binary_heap", "4ary_heap", "fibonacci_heap", "bellman_ford"):
        assert name in out


def test_run_default_cusco(capsys):
    assert cli(["run"]) == 0
    out = capsys.readouterr().out
    assert "A -> B -> D -> E" in out and "Verificación: OK" in out


@pytest.mark.parametrize("q", ["binary", "4ary", "fib", "bellman_ford", "all", "binary,fib"])
def test_run_each_method(q, instances_dir, capsys):
    assert cli(["run", "-i", str(instances_dir / "clrs_24_6.txt"), "-q", q]) == 0
    assert "Verificación: OK" in capsys.readouterr().out


def test_run_target_and_trace(capsys):
    assert cli(["run", "--metric", "distance", "-t", "F", "--trace"]) == 0
    out = capsys.readouterr().out
    assert "Ruta A -> F: A -> C -> F" in out and "k= 1 extrae A" in out


def test_inline_instance_proposed_in_session(capsys):
    assert cli(["run", "--inline", "P Q 2; Q R 2; P R 5", "-s", "P", "-q", "all"]) == 0
    out = capsys.readouterr().out
    assert "P -> Q -> R" in out and "EQUIVALENTES" in out


def test_compare_with_ties(instances_dir, capsys):
    assert cli(["compare", "-i", str(instances_dir / "empates_grid_3x3.json")]) == 0
    out = capsys.readouterr().out
    assert "EQUIVALENTES" in out and "mismo costo" in out


@pytest.mark.parametrize("argv", [
    ["run", "-i", "no_existe.json"],
    ["run", "-s", "ZZ"],
    ["run", "-q", "pairing"],
    ["run", "--inline", "A B -1"],
    ["run", "--inline", "A B"],
    ["run", "-t", "QQ"],
])
def test_invalid_inputs_exit_code_2(argv, capsys):
    assert cli(argv) == 2
    assert "[ERROR]" in capsys.readouterr().err


def test_negative_cycle_exit_code(instances_dir, capsys):
    assert cli(["run", "-i", str(instances_dir / "invalidas" / "ciclo_negativo.txt"), "-q", "bf"]) == 2


def test_generate_run_and_verify_roundtrip(tmp_path, capsys):
    inst = tmp_path / "gen.json"
    res = tmp_path / "res.json"
    assert cli(["generate", "--type", "random", "--nodes", "40", "--seed", "3", "-o", str(inst)]) == 0
    assert cli(["run", "-i", str(inst), "-q", "fibonacci", "-o", str(res)]) == 0
    assert cli(["verify", "-i", str(inst), "-r", str(res)]) == 0
    # Manipular el resultado: el verificador debe rechazarlo
    data = json.loads(res.read_text(encoding="utf-8"))
    key = next(k for k, v in data["distances"].items() if v)
    data["distances"][key] = data["distances"][key] * 0.5
    res.write_text(json.dumps(data), encoding="utf-8")
    assert cli(["verify", "-i", str(inst), "-r", str(res)]) == 1


def test_generate_grid_types(tmp_path):
    assert cli(["generate", "--type", "grid", "--rows", "2", "--cols", "3", "-o", str(tmp_path / "g.json")]) == 0
    assert cli(["generate", "--type", "road-grid", "-o", str(tmp_path / "r.json")]) == 0
    assert cli(["generate", "--type", "grid", "--rows", "0", "-o", str(tmp_path / "x.json")]) == 2


def test_compare_output_report(tmp_path, capsys):
    out = tmp_path / "rep.json"
    assert cli(["compare", "--metric", "distance", "-o", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["comparison"]["distances_equal"] and set(rep["results"]) >= {"binary_heap", "bellman_ford"}


def test_benchmark_small(tmp_path, capsys):
    assert cli(["benchmark", "--scales", "10", "20", "--runs", "1", "--output-dir", str(tmp_path)]) == 0
    assert (tmp_path / "benchmark_results.json").exists()
    assert (tmp_path / "tabla_benchmark_escalabilidad.tex").exists()


def test_menu_scripted(capsys):
    answers = iter(["4", "A B 1; B C 1; A C 5", "6", "A", "all", "n", "7", "", "4", "A B x", "9", "0"])
    assert cmd_menu(None, input_fn=lambda _p: next(answers)) == 0
    out = capsys.readouterr().out
    assert "A -> B -> C" in out and "[ERROR] Entrada inválida" in out and "Opción no válida" in out

def test_graphviz_export(tmp_path, capsys):
    dot_file = tmp_path / "test_graph.dot"
    assert cli(["graphviz", "-o", str(dot_file), "-t", "E"]) == 0
    assert dot_file.exists()
    content = dot_file.read_text(encoding="utf-8")
    assert "digraph CuscoRoadNetwork" in content
    assert "A -> B" in content

def test_astar_cli(capsys):
    assert cli(["astar", "-t", "E"]) == 0
    out = capsys.readouterr().out
    assert "A* (scaled_euclidean)" in out
    assert "Corrección observada: costos idénticos" in out


def test_validate_cli_valid_and_invalid(instances_dir, capsys):
    assert cli(["validate", "-i", str(instances_dir / "cusco_centro.json")]) == 0
    out = capsys.readouterr().out
    assert "[OK] Instancia válida:" in out and "|V|=6" in out and "|E|=9" in out

    assert cli(["validate", "-i", str(instances_dir / "invalidas" / "peso_negativo.txt")]) == 2
    err = capsys.readouterr().err
    assert "[ERROR] Entrada inválida:" in err


def test_astar_cli_integer_ids_and_generated_road_grid(tmp_path, capsys):
    int_graph = tmp_path / "int_ids.json"
    int_graph.write_text(json.dumps({
        "name": "grafo_enteros",
        "source": 101,
        "nodes": [
            {"id": 101, "x": 0.0, "y": 0.0},
            {"id": 102, "x": 100.0, "y": 0.0},
            {"id": 103, "x": 200.0, "y": 0.0},
            {"id": 104, "x": 100.0, "y": 100.0},
        ],
        "edges": [
            [101, 102, 10.0],
            [102, 103, 10.0],
            [101, 104, 15.0],
            [104, 103, 15.0],
        ],
    }), encoding="utf-8")

    assert cli(["astar", "-i", str(int_graph), "-t", "103"]) == 0
    out = capsys.readouterr().out
    assert "101 -> 102 -> 103" in out
    assert "A* (scaled_euclidean)" in out

    assert cli(["astar", "-i", str(int_graph), "-t", "999"]) == 2
    err = capsys.readouterr().err
    assert "El vértice destino '999' no existe en la instancia." in err

    road_grid = tmp_path / "road_grid.json"
    assert cli(["generate", "--type", "road-grid", "--rows", "5", "--cols", "5", "--seed", "7", "-o", str(road_grid)]) == 0
    assert cli(["astar", "-i", str(road_grid)]) == 0
    out_grid = capsys.readouterr().out
    assert "A* (scaled_euclidean)" in out_grid
    assert "Corrección observada: costos idénticos" in out_grid


def test_verify_checks_all_methods_in_compare_output(tmp_path, capsys):
    report = tmp_path / "compare_report.json"
    assert cli(["compare", "--metric", "distance", "-o", str(report)]) == 0
    assert cli(["verify", "--metric", "distance", "-r", str(report)]) == 0
    out_ok = capsys.readouterr().out
    assert "OK: todos los métodos verificados (4/4)." in out_ok

    payload = json.loads(report.read_text(encoding="utf-8"))
    methods = list(payload["results"])
    second_method = methods[1]
    target_node = next(k for k, v in payload["results"][second_method]["distances"].items() if v)
    payload["results"][second_method]["distances"][target_node] *= 0.5
    report.write_text(json.dumps(payload), encoding="utf-8")

    assert cli(["verify", "--metric", "distance", "-r", str(report)]) == 1
    out_fail = capsys.readouterr().out
    assert f"[FALLÓ] {second_method}" in out_fail


def test_cli_edge_cases_and_src_main_exit_code(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    import src.cli as cli_mod
    from src.io.graph_io import GraphInstance
    from src.visualization.generate_figures import _dot_escape, _dot_id, generate_osm_route_plot

    # src/main.py debe propagar código de salida con sys.exit(main())
    src_main_text = (Path(__file__).resolve().parents[1] / "src" / "main.py").read_text(encoding="utf-8")
    assert "sys.exit(main())" in src_main_text

    # cmd_demo debe propagar el código de retorno del pipeline
    import main as root_main
    monkeypatch.setattr(root_main, "run_demo_pipeline", lambda: 7)
    assert cli_mod.cmd_demo(None) == 7

    # --inline "" no debe caer al grafo del Cusco
    assert cli(["run", "--inline", ""]) == 2
    assert "[ERROR]" in capsys.readouterr().err

    # verify rechaza source null
    res_null = tmp_path / "null_source.json"
    res_null.write_text(json.dumps({"source": None, "distances": {"A": 0.0}}), encoding="utf-8")
    assert cli(["verify", "--inline", "node A", "-r", str(res_null)]) == 2

    # cmd_menu maneja EOFError y NegativeCycleError
    assert cmd_menu(None, input_fn=lambda _p: (_ for _ in ()).throw(EOFError())) == 0
    menu_inputs = iter(["4", "A B -2; B A -2", "6", "A", "bellman_ford", "n", "0"])
    assert cmd_menu(None, input_fn=lambda _p: next(menu_inputs)) == 0
    assert "[ERROR]" in capsys.readouterr().out

    # DOT escaping conserva identificadores simples y escapa los especiales
    assert _dot_id("A") == "A"
    assert _dot_id("A->B;\"x") == '"A->B;\\"x"'
    assert _dot_escape("a\\b\"c\nd") == 'a\\\\b\\"c\\nd'

    # generate_osm_route_plot no falla con camino vacío
    import matplotlib
    matplotlib.use("Agg")
    inst = GraphInstance(nodes=["A"], adj={"A": []}, coords={"A": (-71.97, -13.52)})
    out_png = tmp_path / "empty_route.png"
    generate_osm_route_plot(inst, [], [str(out_png)])
    assert out_png.exists()
