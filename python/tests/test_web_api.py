"""Contratos de la web: entradas arbitrarias, equivalencia y fuentes separadas."""
import json
import math
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from web_api import app


client = TestClient(app)
DATA = Path(__file__).resolve().parents[1] / "data" / "processed"


def test_catalog_and_openapi():
    assert client.get("/api/v1/health").json() == {"ok": True}
    catalog = client.get("/api/v1/catalog").json()
    assert catalog["networks"][0]["available"] is True
    assert set(catalog["queues"]) == {"binary_heap", "4ary_heap", "fibonacci_heap"}
    assert "/api/v1/routes/solve" in client.get("/openapi.json").json()["paths"]
    public = Path(__file__).resolve().parents[2] / "web" / "public" / "data"
    for name in ("cusco_osm_drive.json", "cusco_urbano_drive.json",
                 "benchmark_results.json", "pilot_benchmark_results.json"):
        assert (public / name).read_bytes() == (DATA / name).read_bytes()
    assert json.loads((public / "openapi.json").read_text(encoding="utf-8"))["info"]["version"] == app.version


def test_version_endpoint():
    payload = client.get("/api/v1/version").json()
    assert payload["name"] == "Rutas mínimas en Cusco"
    assert payload["version"] == "1.5.0"


def test_web_build_served_when_available():
    index = Path(__file__).resolve().parents[2] / "web" / "dist" / "index.html"
    if not index.is_file():
        pytest.skip("Build web no generado.")
    assert "Rutas mínimas en Cusco" in client.get("/").text
    assert '<div id="root"></div>' in client.get("/cualquier-ruta").text


def test_manual_example_all_queues_and_edges():
    response = client.post("/api/v1/routes/solve", json={
        "instance": {"kind": "example"}, "source": "A", "target": "E", "metric": "distance",
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["result"]["cost"] == 650
    assert data["result"]["length_m"] == 650
    assert len(data["comparisons"]) == 4
    assert all(row["cost"] == 650 for row in data["comparisons"])
    assert [edge["cost"] for edge in data["result"]["edges"]] == [180, 220, 250]


def test_osm_canonical_pair_keeps_distance_and_time_distinct():
    applied = json.loads((DATA / "applied_results.json").read_text(encoding="utf-8"))
    query = applied["query"]
    response = client.post("/api/v1/routes/solve", json={"instance": {"kind": "center"},
        "source": query["source"], "target": query["target"], "metric": "time"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["result"]["cost"] == pytest.approx(387.197)
    assert result["result"]["length_m"] == pytest.approx(2810.609)
    assert result["result"]["time_sec"] == pytest.approx(387.197)
    assert sum(edge["length_m"] for edge in result["result"]["edges"]) == pytest.approx(2810.609)
    assert sum(edge["time_sec"] for edge in result["result"]["edges"]) == pytest.approx(387.197)
    assert result["geometry_quality"] == "node_chords_only"
    assert result["counts"] == {"nodes": 891, "edges": 2139}


def test_arbitrary_new_instance_and_no_path():
    spec = {"kind": "custom", "data": {"nodes": ["X", "Y", "Z", "W"],
        "edges": [{"origin": "X", "destination": "Y", "weight": 1},
                  {"origin": "Y", "destination": "Z", "weight": 1},
                  {"origin": "X", "destination": "Z", "weight": 51}]}}
    assert client.post("/api/v1/instances/validate", json=spec).json()["nodes"] == 4
    response = client.post("/api/v1/routes/solve", json={"instance": spec, "source": "X", "target": "Z"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["unit"] == "peso" and data["result"]["cost"] == 2
    assert all(row["cost"] == 2 for row in data["comparisons"])
    assert data["result"]["length_m"] is None
    unreachable = client.post("/api/v1/routes/solve", json={"instance": spec, "source": "W", "target": "Z"}).json()
    assert unreachable["result"]["cost"] is None and unreachable["result"]["path"] == []
    assert all(row["cost"] is None for row in unreachable["comparisons"])


def test_custom_road_cost_units_and_parallel_edges():
    spec = {"kind": "custom", "data": {"directed": True, "nodes": ["A", "B", "C"],
        "edges": [{"origin": "A", "destination": "B", "length_m": 50, "street_type": "avenida", "gradient_pct": 0},
                  {"origin": "A", "destination": "B", "length_m": 200, "street_type": "avenida", "gradient_pct": 0},
                  {"origin": "B", "destination": "C", "length_m": 50, "street_type": "avenida", "gradient_pct": 0}]}}
    for metric in ("time", "distance"):
        response = client.post("/api/v1/routes/solve", json={"instance": spec, "source": "A", "target": "C", "metric": metric})
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        assert result["length_m"] == pytest.approx(100)
        assert result["cost"] == pytest.approx(result["time_sec"] if metric == "time" else result["length_m"])
    spec["data"]["directed"] = False
    reversed_route = client.post("/api/v1/routes/solve", json={"instance": spec, "source": "C", "target": "A", "metric": "distance"})
    assert reversed_route.status_code == 200 and reversed_route.json()["result"]["length_m"] == 100


def test_zero_length_route_and_bad_custom_ids():
    zero = client.post("/api/v1/routes/solve", json={"instance": {"kind": "example"}, "source": "A", "target": "A"})
    assert zero.status_code == 200
    assert zero.json()["result"]["cost"] == 0
    assert zero.json()["result"]["time_sec"] == 0
    bad = {"kind": "custom", "data": {"nodes": [{"id": ["list"]}], "edges": []}}
    assert client.post("/api/v1/instances/validate", json=bad).status_code == 422
    assert client.post("/api/v1/routes/solve", json={"instance": bad, "source": "A", "target": "A"}).status_code == 422


def test_csv_import_with_header():
    spec = {"kind": "text", "text": "origen,destino,peso\nA,B,2\nB,C,3\nA,C,10"}
    validated = client.post("/api/v1/instances/validate", json=spec)
    assert validated.status_code == 200 and validated.json()["edges"] == 3
    result = client.post("/api/v1/routes/solve", json={"instance": spec, "source": "A", "target": "C"})
    assert result.status_code == 200 and result.json()["result"]["cost"] == 5


def test_claimed_metric_does_not_turn_generic_weights_into_measured_time():
    spec = {"kind": "custom", "data": {"metric": "time", "nodes": ["A", "B"],
        "edges": [{"origin": "A", "destination": "B", "weight": 3}]}}
    route = {"instance": spec, "source": "A", "target": "B", "metric": "time"}
    response = client.post("/api/v1/routes/solve", json=route)
    assert response.status_code == 200 and response.json()["unit"] == "peso"
    assert client.post("/api/v1/routes/solve", json={**route, "scenario": {"traffic_hour": 8}}).status_code == 422


def test_unverified_urban_snapshot_remains_hidden(tmp_path, monkeypatch):
    data = json.loads((DATA / "cusco_osm_drive.json").read_text(encoding="utf-8"))
    data["metadata"]["place_query"] = "Cusco, Cusco, Perú"
    data["metadata"]["coverage_reviewed"] = False
    urban = tmp_path / "urban.json"
    urban.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr("web_api.URBAN", urban)
    assert client.get("/api/v1/catalog").json()["networks"][1]["available"] is False
    assert client.post("/api/v1/instances/validate", json={"kind": "urban"}).status_code == 422
    data["metadata"]["coverage_reviewed"] = True
    urban.write_text(json.dumps(data), encoding="utf-8")
    assert client.get("/api/v1/catalog").json()["networks"][1]["available"] is True
    assert client.post("/api/v1/instances/validate", json={"kind": "urban"}).status_code == 200


def test_new_osm_snapshot_preserves_road_geometry(tmp_path, monkeypatch):
    import networkx as nx
    from shapely.geometry import LineString
    from src.io.osm_loader import graph_to_snapshot
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=-71.98, y=-13.52)
    graph.add_node(2, x=-71.979, y=-13.52)
    graph.add_edge(1, 2, length=120, travel_time=12,
                   geometry=LineString([(-71.98, -13.52), (-71.9795, -13.5202), (-71.979, -13.52)]))
    payload = graph_to_snapshot(graph, metadata={"center_lat": -13.52, "center_lon": -71.98, "radius_m": 1500})
    path = tmp_path / "osm.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr("web_api.OSM", path)
    response = client.post("/api/v1/routes/solve", json={"instance": {"kind": "center"},
        "source": 1, "target": 2, "metric": "time"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["geometry_quality"] == "road_polyline"
    assert result["result"]["path_geometry"] == [[-71.98, -13.52], [-71.9795, -13.5202], [-71.979, -13.52]]
    assert result["result"]["length_m"] == 120
    assert result["result"]["time_sec"] == 12


def test_custom_metadata_cannot_impersonate_osm():
    spec = {"kind": "custom", "data": {"nodes": [{"id": "A", "lon": -71.98, "lat": -13.52}],
        "edges": [], "metadata": {"coordinate_kind": "lon_lat_wgs84"}}}
    response = client.post("/api/v1/routes/solve", json={"instance": spec,
        "source_point": {"lat": -13.52, "lon": -71.98}, "target": "A"})
    assert response.status_code == 422
    assert client.post("/api/v1/instances/validate", json=spec).json()["geographic"] is False


@pytest.mark.parametrize("payload", [
    {"nodes": ["A", "B"], "edges": [{"origin": "A", "destination": "B", "weight": -2}]},
    {"nodes": ["A", "B"], "edges": [{"origin": "A", "destination": "B", "weight": "NaN"}]},
    {"nodes": ["A", "A"], "edges": []},
    {"nodes": ["A"], "edges": [{"origin": "A", "destination": "B", "weight": 3}]},
])
def test_invalid_graph_rejected(payload):
    response = client.post("/api/v1/instances/validate", json={"kind": "custom", "data": payload})
    assert response.status_code == 422


def test_coordinates_snap_and_outside_rejected():
    applied = json.loads((DATA / "applied_results.json").read_text(encoding="utf-8"))
    lon, lat = applied["query"]["target_coords"]
    payload = {"instance": {"kind": "center"}, "source_point": {"lat": -13.5165, "lon": -71.9788},
               "target_point": {"lat": lat, "lon": lon}}
    response = client.post("/api/v1/routes/solve", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["source_snap"]["offset_m_approx"] >= 0
    payload["source_point"] = {"lat": -12.0, "lon": -71.9788}
    assert client.post("/api/v1/routes/solve", json=payload).status_code == 422


def test_uniform_scenario_does_not_claim_new_path():
    base = {"instance": {"kind": "example"}, "source": "A", "target": "E", "metric": "time"}
    raw = client.post("/api/v1/routes/solve", json=base).json()
    changed = client.post("/api/v1/routes/solve", json={**base,
        "scenario": {"weather": "historical", "traffic_hour": None}}).json()
    assert changed["scenario"]["factor"] > 1
    assert changed["scenario"]["weather_timezone"] == "America/Lima"
    assert changed["result"]["path"] == raw["result"]["path"]
    assert changed["result"]["cost"] > raw["result"]["cost"]


def test_current_cusco_hour_uses_server_clock_and_same_nominal_path(monkeypatch):
    from datetime import datetime, timezone
    import web_api

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 6, 13, 45, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(web_api, "datetime", FixedDatetime)
    base = {"instance": {"kind": "center"}, "metric": "time", "source": 1008097623,
            "target": 995446309}
    plain = client.post("/api/v1/routes/solve", json=base).json()
    current = client.post("/api/v1/routes/solve", json={**base,
        "scenario": {"traffic_mode": "current"}})
    assert current.status_code == 200, current.text
    result = current.json()
    assert result["scenario"]["traffic_hour"] == pytest.approx(8.75)
    assert result["scenario"]["traffic_observed_at"] == "2026-11-06T08:45:00-05:00"
    assert result["scenario"]["traffic_factor"] > 1
    assert result["result"]["cost"] > plain["result"]["cost"]
    assert result["result"]["path"] == plain["result"]["path"]
    assert client.post("/api/v1/routes/solve", json={**base,
        "scenario": {"traffic_mode": "current", "traffic_hour": 13}}).status_code == 422
    assert client.post("/api/v1/routes/solve", json={**base,
        "scenario": {"traffic_mode": "simulated"}}).status_code == 422


def test_current_tomtom_flow_is_point_sample_without_exposing_key(monkeypatch):
    calls = []
    def fake_flow(_self, lat, lon):
        calls.append((lat, lon))
        return {"current_speed_kmh": 12.0, "free_flow_speed_kmh": 24.0,
                "multiplier": 2.0, "confidence": 0.8, "road_closure": False}
    monkeypatch.setattr("web_api.TomTomTrafficClient.fetch_flow", fake_flow)
    request = {"instance": {"kind": "center"}, "source_point": {"lat": -13.5165, "lon": -71.9788},
               "target": 995446309, "metric": "time"}
    response = client.post("/api/v1/routes/solve", json={**request,
        "scenario": {"traffic_mode": "current", "traffic_live_key": "clave-ficticia"}})
    assert response.status_code == 200, response.text
    scenario = response.json()["scenario"]
    assert calls == [(-13.5165, -71.9788)]
    assert scenario["factor"] == scenario["traffic_factor"] == 2.0
    assert scenario["traffic_flow"]["current_speed_kmh"] == 12.0
    assert scenario["traffic_point"] == request["source_point"]
    assert "clave-ficticia" not in response.text
    monkeypatch.setattr("web_api.TomTomTrafficClient.fetch_flow", lambda _self, lat, lon: None)
    assert client.post("/api/v1/routes/solve", json={**request,
        "scenario": {"traffic_mode": "current", "traffic_live_key": "clave-ficticia"}}).status_code == 422
    monkeypatch.setattr("web_api.TomTomTrafficClient.fetch_flow", lambda _self, lat, lon: {
        "multiplier": 2.0, "road_closure": True})
    closed = client.post("/api/v1/routes/solve", json={**request,
        "scenario": {"traffic_mode": "current", "traffic_live_key": "clave-ficticia"}})
    assert closed.status_code == 422
    assert "cierre" in closed.json()["detail"]
    assert "clave-ficticia" not in closed.text


def test_server_keys_used_without_browser_key_and_optional_override(monkeypatch):
    import web_api
    from src.services.weather import WeatherObservation

    monkeypatch.setattr(web_api, "provider_key", lambda provider: {
        "tomtom": "clave-servidor-trafico", "openweathermap": "clave-servidor-clima"}[provider])
    used = []

    def fake_flow(self, lat, lon):
        used.append(("tomtom", self.api_key, lat, lon))
        return {"current_speed_kmh": 20, "free_flow_speed_kmh": 40,
                "multiplier": 2, "confidence": 0.9, "road_closure": False}

    def fake_weather(self, lat, lon):
        used.append(("openweathermap", self.api_key, lat, lon))
        return WeatherObservation("2026-11-06T11:00:00+00:00", lat, lon, 13, 0, 9000, 3, 5, 0,
                                  relative_humidity_pct=66, source="OpenWeatherMap")

    monkeypatch.setattr("web_api.TomTomTrafficClient.fetch_flow", fake_flow)
    monkeypatch.setattr("web_api.OpenWeatherMapClient.fetch_current", fake_weather)
    catalog = client.get("/api/v1/catalog").json()
    assert catalog["provider_keys"] == {"tomtom": True, "openweathermap": True}
    assert "clave-servidor" not in json.dumps(catalog)
    weather = client.post("/api/v1/conditions", json={"provider": "openweathermap"})
    traffic = client.post("/api/v1/conditions", json={"provider": "tomtom"})
    assert weather.status_code == traffic.status_code == 200
    request = {"instance": {"kind": "center"}, "metric": "time", "source": 1008097623,
               "target": 995446309, "scenario": {"traffic_mode": "current", "traffic_live": True}}
    route = client.post("/api/v1/routes/solve", json=request)
    assert route.status_code == 200, route.text
    assert route.json()["scenario"]["traffic_factor"] == 2
    assert used[0][1] == "clave-servidor-clima"
    assert all(item[1] == "clave-servidor-trafico" for item in used[1:])
    assert not any(key in weather.text + traffic.text + route.text for key in
                   ("clave-servidor-clima", "clave-servidor-trafico"))
    override = client.post("/api/v1/routes/solve", json={**request, "scenario": {
        "traffic_mode": "current", "traffic_live": True, "traffic_live_key": "clave-alternativa"}})
    assert override.status_code == 200
    assert used[-1][1] == "clave-alternativa"
    assert "clave-alternativa" not in override.text


def test_session_weather_reuses_exact_reading_without_second_provider_request(monkeypatch):
    from src.services.weather import WeatherObservation

    calls = []
    def fake_fetch(_self, lat, lon):
        calls.append((lat, lon))
        return WeatherObservation("2026-11-06T08:00", lat + .01, lon, 9, 2, 3000, 3, 15, 0,
                                  relative_humidity_pct=72)

    monkeypatch.setattr("web_api.OpenMeteoClient.fetch_current", fake_fetch)
    applied = json.loads((DATA / "applied_results.json").read_text(encoding="utf-8"))
    request = {"instance": {"kind": "center"}, "source": applied["query"]["source"],
               "target": applied["query"]["target"], "metric": "time"}
    # El punto consultado en el panel debe ser el mismo nodo de origen utilizado en la ruta.
    preview = client.post("/api/v1/instances/validate", json=request["instance"]).json()
    lon, lat = preview["coords"][str(request["source"])]
    origin = {"lat": lat, "lon": lon}
    reading = client.post("/api/v1/conditions", json={"point": origin}).json()
    assert reading["multiplier"] > 1
    assert reading["contributions"]["lluvia"] > 0
    assert reading["observation"]["temperature_c"] == 9
    scenario = {"weather": "live", "weather_observation": reading["observation"],
                "weather_request_point": origin}
    response = client.post("/api/v1/routes/solve", json={**request, "scenario": scenario})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scenario"]["factor"] == reading["multiplier"]
    assert result["scenario"]["weather_contributions"] == reading["contributions"]
    assert result["scenario"]["weather_observed_at"] == reading["observation"]["observed_at"]
    assert calls == [(lat, lon)]  # La ruta no vuelve a consultar al proveedor.
    assert len({row["cost"] for row in result["comparisons"]}) == 1

    saved = client.post("/api/v1/routes/solve", json={**request, "scenario": {**scenario, "weather": "saved"}})
    assert saved.status_code == 200 and saved.json()["scenario"]["factor"] == reading["multiplier"]
    assert calls == [(lat, lon)]
    wrong_point = {**scenario, "weather_request_point": {"lat": origin["lat"] + .01, "lon": origin["lon"]}}
    assert client.post("/api/v1/routes/solve", json={**request, "scenario": wrong_point}).status_code == 422
    bad_humidity = {**scenario, "weather_observation": {**reading["observation"], "relative_humidity_pct": 120}}
    assert client.post("/api/v1/routes/solve", json={**request, "scenario": bad_humidity}).status_code == 422
    assert client.post("/api/v1/routes/solve", json={**request, "scenario": {"weather": "saved"}}).status_code == 422


def test_preview_large_network_keeps_bounded_edges():
    response = client.post("/api/v1/instances/validate", json={"kind": "urban"})
    if response.status_code == 422:
        pytest.skip("No hay snapshot urbano revisado en este entorno")
    preview = response.json()
    assert preview["nodes"] > 1200
    assert 0 < len(preview["display_edges"]) <= 3000
    assert preview["display_limited"] is True


def test_uniform_factor_cannot_flip_near_tied_route_through_edge_rounding():
    spec = {"kind": "custom", "data": {"nodes": ["A", "B", "C"], "edges": [
        {"origin": "A", "destination": "B", "length_m": 1, "travel_time_sec": 0.00000049},
        {"origin": "B", "destination": "C", "length_m": 1, "travel_time_sec": 0.00000049},
        {"origin": "A", "destination": "C", "length_m": 3, "travel_time_sec": 0.000001},
    ]}}
    request = {"instance": spec, "source": "A", "target": "C"}
    nominal = client.post("/api/v1/routes/solve", json=request).json()
    adjusted = client.post("/api/v1/routes/solve", json={**request,
        "scenario": {"weather": "historical"}}).json()
    assert nominal["result"]["path"] == ["A", "B", "C"]
    assert adjusted["result"]["path"] == nominal["result"]["path"]
    assert adjusted["result"]["cost"] == pytest.approx(nominal["result"]["cost"] * adjusted["scenario"]["factor"])
    assert adjusted["result"]["cost"] == pytest.approx(sum(edge["cost"] for edge in adjusted["result"]["edges"]))


def test_live_condition_mock_without_network(monkeypatch):
    from src.services.weather import WeatherObservation
    def fake_fetch(_self, lat, lon):
        return WeatherObservation("2026-11-05T12:00", lat + .01, lon, 12, 0, 10000, 3, 5, 0,
                                  relative_humidity_pct=66)
    monkeypatch.setattr("web_api.OpenMeteoClient.fetch_current", fake_fetch)
    monkeypatch.setattr("web_api.provider_key", lambda _provider: "")
    response = client.post("/api/v1/conditions", json={"point": {"lat": -13.52, "lon": -71.98}})
    assert response.status_code == 200
    assert response.json()["observation"]["grid_point"]["lat"] != response.json()["requested"]["lat"]
    assert response.json()["observation"]["timezone"] == "America/Lima"
    assert client.post("/api/v1/conditions", json={"provider": "openweathermap"}).status_code == 422
    assert client.post("/api/v1/conditions", json={"provider": "tomtom"}).status_code == 422


def test_benchmark_read_only_and_new_experiment():
    before = (DATA / "benchmark_results.json").read_bytes()
    response = client.get("/api/v1/benchmarks/sparse")
    assert response.status_code == 200 and len(response.json()["results"]["scales"]) == 5
    experiment = client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": [10], "runs": 2})
    assert experiment.status_code == 200, experiment.text
    assert len(experiment.json()["rows"]) == 3
    assert all(len(r["samples_us"]) == 4 for r in experiment.json()["rows"])
    assert before == (DATA / "benchmark_results.json").read_bytes()


def test_contract_versions_limits_and_explicit_openapi_schemas():
    ver = client.get("/api/v1/version").json()
    assert ver["version"] == ver["api_version"] == "1.5.0"
    assert ver["data_version"] and ver["docs_version"] and ver["generator_version"]
    limits = client.get("/api/v1/catalog").json()["limits"]
    assert limits["experiment_size_min"] == 5 and limits["experiment_size_max"] == 200
    assert limits["experiment_sizes_max_count"] == 4
    assert limits["experiment_runs_min"] == 2 and limits["experiment_runs_max"] == 10
    assert limits["display_max_edges"] == 3000
    spec = client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    for name in ("VersionResponse", "CatalogResponse", "InstanceValidateResponse",
                 "InstanceExportResponse", "RouteSolveResponse", "BenchmarkResponse",
                 "PilotResponse", "MemoryBenchmarkResponse", "ExperimentResponse", "ConditionsResponse"):
        assert name in schemas
    assert "/api/v1/instances/export" in spec["paths"]
    for bad_sizes in ([4], [201], [10, 10], [5, 10, 15, 20, 25]):
        assert client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": bad_sizes, "runs": 2}).status_code == 422


def test_export_instance_is_complete_and_reimportable_without_truncation():
    # 1. Generador denso con > 3000 aristas: validate trunca display_edges, export conserva todas.
    dense_spec = {"kind": "generated", "generator": "dense", "nodes": 300, "seed": 42}
    preview = client.post("/api/v1/instances/validate", json=dense_spec).json()
    assert preview["edges"] > 3000 and len(preview["display_edges"]) < preview["edges"] and len(preview["display_edges"]) <= 3000 and preview["display_limited"] is True
    exported = client.post("/api/v1/instances/export", json=dense_spec)
    assert exported.status_code == 200, exported.text
    payload = exported.json()
    assert payload["edges"] == preview["edges"]
    assert len(payload["instance"]["edges"]) == preview["edges"]
    assert payload["instance"]["metadata"]["generator"] == "dense"
    assert payload["instance"]["metadata"]["seed"] == 42
    reimported = client.post("/api/v1/instances/validate", json={"kind": "custom", "data": payload["instance"]})
    assert reimported.status_code == 200 and reimported.json()["edges"] == preview["edges"]
    orig_route = client.post("/api/v1/routes/solve", json={"instance": dense_spec, "source": "N0", "target": "N299", "compare": False}).json()
    reimp_route = client.post("/api/v1/routes/solve", json={"instance": {"kind": "custom", "data": payload["instance"]}, "source": "N0", "target": "N299", "compare": False}).json()
    assert reimp_route["result"]["cost"] == pytest.approx(orig_route["result"]["cost"])

    # 2. Ejemplo de 6 nodos: exportado conserva atributos viales para time y distance.
    ex_export = client.post("/api/v1/instances/export?metric=time", json={"kind": "example"}).json()
    re_time = client.post("/api/v1/routes/solve", json={"instance": {"kind": "custom", "data": ex_export["instance"]}, "source": "A", "target": "F", "metric": "time", "compare": False}).json()
    re_dist = client.post("/api/v1/routes/solve", json={"instance": {"kind": "custom", "data": ex_export["instance"]}, "source": "A", "target": "E", "metric": "distance", "compare": False}).json()
    assert re_time["unit"] == "s" and re_time["result"]["cost"] == pytest.approx(144.45)
    assert re_dist["unit"] == "m" and re_dist["result"]["cost"] == pytest.approx(650)

    # 3. Instancia vial personalizada: conserva atributos viales y directed=False al exportar.
    road_custom = {"kind": "custom", "data": {"directed": False, "nodes": ["A", "B"], "edges": [
        {"origin": "A", "destination": "B", "length_m": 100, "street_type": "avenida", "gradient_pct": 0}
    ]}}
    road_export = client.post("/api/v1/instances/export?metric=time", json=road_custom).json()
    assert road_export["instance"]["directed"] is False
    assert "length_m" in road_export["instance"]["edges"][0]
    back = client.post("/api/v1/routes/solve", json={"instance": {"kind": "custom", "data": road_export["instance"]}, "source": "B", "target": "A", "metric": "distance", "compare": False}).json()
    assert back["unit"] == "m" and back["result"]["cost"] == pytest.approx(100)


def test_api_version_matches_version_file_and_example_labels():
    root_version = (Path(__file__).resolve().parents[2] / "VERSION").read_text(encoding="utf-8").strip()
    assert client.get("/api/v1/version").json()["version"] == root_version
    preview = client.post("/api/v1/instances/validate", json={"kind": "example"}).json()
    assert preview["labels"]["A"] == "Plaza Mayor del Cusco"


def test_security_headers_and_oversized_body_413():
    health = client.get("/api/v1/health")
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("referrer-policy") == "same-origin"

    oversized = b'{"x":"' + b"a" * 2_200_050 + b'"}'
    response = client.post(
        "/api/v1/instances/validate",
        content=oversized,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert "detail" in response.json()

    def chunked_body():
        for _ in range(23):
            yield b"a" * 100_000

    chunked_response = client.post(
        "/api/v1/instances/validate",
        content=chunked_body(),
        headers={"content-type": "application/json"},
    )
    assert chunked_response.status_code == 413
    assert "detail" in chunked_response.json()


def test_route_solve_compare_avoids_duplicate_execution(monkeypatch):
    import web_api

    calls = []
    real_dijkstra = web_api.dijkstra_solver
    real_astar = web_api.a_star_solver

    def counting_dijkstra(*args, **kwargs):
        calls.append(("dijkstra", kwargs.get("queue_type")))
        return real_dijkstra(*args, **kwargs)

    def counting_astar(*args, **kwargs):
        calls.append(("astar", kwargs.get("queue_type")))
        return real_astar(*args, **kwargs)

    monkeypatch.setattr(web_api, "dijkstra_solver", counting_dijkstra)
    monkeypatch.setattr(web_api, "a_star_solver", counting_astar)

    response = client.post("/api/v1/routes/solve", json={
        "instance": {"kind": "example"},
        "source": "A",
        "target": "E",
        "metric": "distance",
        "algorithm": "astar",
        "queue": "4ary_heap",
        "compare": True,
    })
    assert response.status_code == 200, response.text
    assert len(calls) == 4
    assert calls.count(("astar", "4ary_heap")) == 1
    assert response.json()["result"]["algorithm"] == "astar"
    assert response.json()["result"]["queue"] == "4ary_heap"


def test_upstream_error_returns_502_and_redacts_api_keys(monkeypatch):
    from src.services.weather import WeatherServiceError

    def failing_owm(_self, _lat, _lon):
        raise WeatherServiceError("Fallo con clave secreta-owm-123")

    monkeypatch.setattr("web_api.OpenWeatherMapClient.fetch_current", failing_owm)
    cond = client.post("/api/v1/conditions", json={"provider": "openweathermap", "key": "secreta-owm-123"})
    assert cond.status_code == 502
    assert "secreta-owm-123" not in cond.text
    assert "[REDACTED]" in cond.json()["detail"]

    route = client.post("/api/v1/routes/solve", json={
        "instance": {"kind": "example"},
        "source": "A",
        "target": "E",
        "metric": "time",
        "scenario": {"weather": "live", "weather_provider": "openweathermap", "weather_key": "secreta-owm-123"},
    })
    assert route.status_code == 502
    assert "secreta-owm-123" not in route.text
    assert "[REDACTED]" in route.json()["detail"]


def test_experiment_concurrency_semaphore_and_bounds(monkeypatch):
    import threading
    import web_api

    assert client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": [10], "runs": 1}).status_code == 422
    assert client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": [10], "runs": 11}).status_code == 422
    assert client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": [10], "seed": -1}).status_code == 422
    assert client.post("/api/v1/conditions", json={"point": {"lat": 91, "lon": 0}}).status_code == 422
    assert client.post("/api/v1/conditions", json={"key": "x" * 201}).status_code == 422

    saturated = threading.BoundedSemaphore(2)
    assert saturated.acquire(blocking=False)
    assert saturated.acquire(blocking=False)
    monkeypatch.setattr(web_api, "_EXPERIMENT_SEMAPHORE", saturated)
    res = client.post("/api/v1/experiments", json={"profile": "sparse", "sizes": [10], "runs": 2})
    assert res.status_code == 503
    assert res.headers.get("retry-after") == "2"


def test_lima_tz_fallback_when_tzdata_missing(monkeypatch):
    from datetime import timedelta, timezone
    from zoneinfo import ZoneInfoNotFoundError
    import web_api

    def missing_tz(_name):
        raise ZoneInfoNotFoundError("no tzdata")

    monkeypatch.setattr(web_api, "ZoneInfo", missing_tz)
    tz = web_api._lima_tz()
    assert tz == timezone(timedelta(hours=-5))


def test_cors_origins_trailing_slash_and_spa_hardening(tmp_path, monkeypatch):
    import importlib.util

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "data").mkdir(parents=True)
    (dist / "index.html").write_text("<div id='root'></div>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "data" / "ok.json").write_text('{"ok":true}', encoding="utf-8")

    monkeypatch.setenv("RUTAS_CORS_ORIGINS", "https://frankich99.github.io/ , https://otro.example.com//")
    monkeypatch.setenv("RUTAS_WEB_DIST", str(dist))
    module_path = Path(__file__).resolve().parents[1] / "web_api.py"
    spec = importlib.util.spec_from_file_location("web_api_isolated_test", module_path)
    assert spec is not None and spec.loader is not None
    isolated = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(isolated)

    assert isolated._cors_origins == ["https://frankich99.github.io", "https://otro.example.com"]
    iso_client = TestClient(isolated.app)

    allowed = iso_client.options(
        "/api/v1/instances/validate",
        headers={
            "Origin": "https://frankich99.github.io",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://frankich99.github.io"

    denied = iso_client.options(
        "/api/v1/instances/validate",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert denied.headers.get("access-control-allow-origin") is None

    assert iso_client.get("/..%2f..%2fVERSION").status_code == 404
    assert iso_client.get("/API/v1/missing").status_code == 404
    assert iso_client.get("/data/no-existe.json").status_code == 404
    assert iso_client.get("/assets/no-existe.js").status_code == 404
    assert iso_client.get("/data/ok.json").status_code == 200
    assert '<div id="root">' not in iso_client.get("/data/no-existe.json").text
    assert "<div id='root'></div>" in iso_client.get("/ruta-spa").text


def test_route_solve_oserror_returns_503(monkeypatch):
    def boom(*_args, **_kwargs):
        raise OSError("disco no legible")

    monkeypatch.setattr("web_api._load_cached_osm_snapshot", boom)
    res = client.post("/api/v1/routes/solve", json={
        "instance": {"kind": "center"},
        "source": 1008097623,
        "target": 995446309,
    })
    assert res.status_code == 503


def test_example_and_custom_time_accept_default_cusco_session_weather(monkeypatch):
    from src.services.weather import WeatherObservation

    calls = []

    def fake_fetch(_self, lat, lon):
        calls.append((lat, lon))
        return WeatherObservation("2026-11-06T09:00", lat, lon, 14, 1.5, 5000, 5, 18, 61,
                                  relative_humidity_pct=70)

    monkeypatch.setattr("web_api.OpenMeteoClient.fetch_current", fake_fetch)
    default_point = {"lat": -13.5165, "lon": -71.9788}
    reading = client.post("/api/v1/conditions", json={"point": default_point})
    assert reading.status_code == 200, reading.text
    payload = reading.json()
    scenario = {
        "weather": "live",
        "weather_observation": payload["observation"],
        "weather_request_point": default_point,
    }

    for instance_spec in (
        {"kind": "example"},
        {"kind": "custom", "data": {"nodes": ["A", "B"], "edges": [
            {"origin": "A", "destination": "B", "length_m": 120, "street_type": "avenida", "gradient_pct": 0},
        ]}},
    ):
        for mode in ("live", "saved"):
            solved = client.post("/api/v1/routes/solve", json={
                "instance": instance_spec,
                "source": "A",
                "target": "B",
                "metric": "time",
                "scenario": {**scenario, "weather": mode},
            })
            assert solved.status_code == 200, solved.text
            assert solved.json()["scenario"]["factor"] == payload["multiplier"]
            assert solved.json()["scenario"]["weather_session_supplied"] is True

        wrong_point = {**scenario, "weather_request_point": {"lat": default_point["lat"] + 0.01, "lon": default_point["lon"]}}
        rejected = client.post("/api/v1/routes/solve", json={
            "instance": instance_spec,
            "source": "A",
            "target": "B",
            "metric": "time",
            "scenario": wrong_point,
        })
        assert rejected.status_code == 422

    assert calls == [(-13.5165, -71.9788)]


def test_weather_cache_reuses_open_meteo_and_skips_caller_key(monkeypatch):
    import time as std_time
    import web_api
    from src.services.weather import WeatherObservation

    om_calls = []
    owm_calls = []

    def fake_om(_self, lat, lon):
        om_calls.append((lat, lon))
        return WeatherObservation("2026-11-06T10:00", lat, lon, 15, 0.5, 8000, 4, 12, 61,
                                  relative_humidity_pct=68)

    def fake_owm(self, lat, lon):
        owm_calls.append((self.api_key, lat, lon))
        return WeatherObservation("2026-11-06T10:00", lat, lon, 16, 0.0, 9000, 3, 10, 0,
                                  relative_humidity_pct=55, source="OpenWeatherMap REST API")

    monkeypatch.setattr("web_api.OpenMeteoClient.fetch_current", fake_om)
    monkeypatch.setattr("web_api.OpenWeatherMapClient.fetch_current", fake_owm)
    monkeypatch.setattr(web_api, "provider_key", lambda provider: "server-owm-key" if provider == "openweathermap" else "")

    first = client.post("/api/v1/conditions", json={"point": {"lat": -13.5165, "lon": -71.9788}})
    second = client.post("/api/v1/conditions", json={"point": {"lat": -13.5165, "lon": -71.9788}})
    route = client.post("/api/v1/routes/solve", json={
        "instance": {"kind": "example"},
        "source": "A",
        "target": "B",
        "metric": "time",
        "scenario": {"weather": "live", "weather_provider": "open-meteo"},
    })
    assert first.status_code == second.status_code == route.status_code == 200
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    assert route.json()["scenario"]["weather_cached"] is True
    assert len(om_calls) == 1

    # Expirar solo la entrada asociada a fake_om para validar TTL sin tocar el reloj global.
    with web_api._WEATHER_CACHE_LOCK:
        for key, (_exp, obs) in list(web_api._WEATHER_CACHE.items()):
            if key[3] is fake_om:
                web_api._WEATHER_CACHE[key] = (std_time.monotonic() - 1.0, obs)
    after_ttl = client.post("/api/v1/conditions", json={"point": {"lat": -13.5165, "lon": -71.9788}})
    assert after_ttl.status_code == 200
    assert after_ttl.json()["cached"] is False
    assert len(om_calls) == 2

    # Clave personal del cliente nunca se cachea.
    c1 = client.post("/api/v1/conditions", json={"provider": "openweathermap", "key": "caller-key-1"})
    c2 = client.post("/api/v1/conditions", json={"provider": "openweathermap", "key": "caller-key-1"})
    assert c1.status_code == c2.status_code == 200
    assert c1.json()["cached"] is False and c2.json()["cached"] is False
    assert len(owm_calls) == 2
    assert "caller-key-1" not in c1.text + c2.text

    # Clave configurada en el servidor sí reutiliza caché.
    s1 = client.post("/api/v1/conditions", json={"provider": "openweathermap"})
    s2 = client.post("/api/v1/conditions", json={"provider": "openweathermap"})
    assert s1.status_code == s2.status_code == 200
    assert s1.json()["cached"] is False and s2.json()["cached"] is True
    assert len(owm_calls) == 3
    assert "server-owm-key" not in s1.text + s2.text
