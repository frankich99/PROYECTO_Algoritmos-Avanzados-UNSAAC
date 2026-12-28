"""Pruebas focalizadas de caché OSM, rutas 404 de API y endpoint de memoria."""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

import web_api


client = TestClient(web_api.app)


def _write_minimal_osm_snapshot(path: Path) -> Path:
    payload = {
        "schema_version": 1,
        "name": "mini_osm_cache_test",
        "directed": True,
        "nodes": [
            {"id": 101, "lon": -71.9788, "lat": -13.5165},
            {"id": 102, "lon": -71.9780, "lat": -13.5160},
        ],
        "edges": [
            {
                "origin": 101,
                "destination": 102,
                "length_m": 100.0,
                "travel_time_sec": 12.0,
                "highway": "residential",
                "street_name": "Calle Prueba",
                "maxspeed": "30",
            }
        ],
        "metadata": {"coordinate_kind": "lon_lat_wgs84"},
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_osm_snapshot_cache_reuses_object_and_invalidates_on_mtime(tmp_path, monkeypatch):
    monkeypatch.setattr(web_api, "_OSM_SNAPSHOT_CACHE", {})
    snapshot = _write_minimal_osm_snapshot(tmp_path / "mini_osm.json")

    first = web_api._load_cached_osm_snapshot(snapshot, metric="time")
    second = web_api._load_cached_osm_snapshot(snapshot, metric="time")
    assert first is second
    assert len(web_api._OSM_SNAPSHOT_CACHE) == 1

    dist_instance = web_api._load_cached_osm_snapshot(snapshot, metric="distance")
    assert dist_instance is not first
    assert len(web_api._OSM_SNAPSHOT_CACHE) == 2

    stat = snapshot.stat()
    os.utime(snapshot, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))

    reloaded = web_api._load_cached_osm_snapshot(snapshot, metric="time")
    assert reloaded is not first
    assert reloaded.num_nodes == 2
    assert reloaded.num_edges == 1


def test_unknown_api_route_returns_json_404_not_spa_html():
    response = client.get("/api/v1/no-existe-esta-ruta")
    assert response.status_code == 404
    assert "application/json" in response.headers.get("content-type", "")
    assert '<div id="root">' not in response.text
    assert "detail" in response.json()


def test_memory_benchmark_endpoint_returns_200_when_file_exists(tmp_path, monkeypatch):
    queue_row = {
        "nodes": 100,
        "edges": 400.0,
        "solver_peak_kib_median": 28.82,
        "solver_bytes_per_node": 295.16,
        "solver_ratio_vs_binary": 1.0,
        "structure_peak_kib_median": 12.8,
        "structure_bytes_per_node": 131.12,
        "structure_ratio_vs_binary": 1.0,
    }
    summary_item = {
        "label": "Test",
        "median_structure_bytes_per_node": 131.12,
        "median_structure_ratio_vs_binary": 1.0,
        "median_solver_ratio_vs_binary": 1.0,
    }
    expected = {
        "schema_version": 1,
        "kind": "canonical_memory_profile_tracemalloc",
        "generated_at_utc": "2026-12-06T03:46:50+00:00",
        "protocol": {"tool": "tracemalloc"},
        "profiles": {
            "sparse": {
                "scales": [100],
                "data": {
                    "binary_heap": [queue_row],
                    "4ary_heap": [queue_row],
                    "fibonacci_heap": [queue_row],
                },
            },
            "dense": {
                "scales": [100],
                "data": {
                    "binary_heap": [queue_row],
                    "4ary_heap": [queue_row],
                    "fibonacci_heap": [queue_row],
                },
            },
        },
        "summary": {
            "binary_heap": summary_item,
            "4ary_heap": summary_item,
            "fibonacci_heap": summary_item,
        },
    }
    tmp_json = tmp_path / "memory_benchmark_results.json"
    tmp_json.write_text(json.dumps(expected), encoding="utf-8")
    monkeypatch.setattr(web_api, "MEMORY_BENCHMARK", tmp_json)

    response = client.get("/api/v1/benchmarks/memory")
    assert response.status_code == 200
    assert response.json() == expected


def test_json_cache_reuses_object_and_invalidates_on_mtime(tmp_path, monkeypatch):
    monkeypatch.setattr(web_api, "_JSON_CACHE", {})
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"value": 1}), encoding="utf-8")

    first = web_api._load_cached_json(sample)
    second = web_api._load_cached_json(sample)
    assert first is second
    assert len(web_api._JSON_CACHE) == 1

    stat = sample.stat()
    sample.write_text(json.dumps({"value": 22}), encoding="utf-8")
    os.utime(sample, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    reloaded = web_api._load_cached_json(sample)
    assert reloaded is not first
    assert reloaded == {"value": 22}


def test_memory_benchmark_endpoint_returns_404_when_file_missing(tmp_path, monkeypatch):
    missing_json = tmp_path / "inexistente_memory_benchmark.json"
    monkeypatch.setattr(web_api, "MEMORY_BENCHMARK", missing_json)

    response = client.get("/api/v1/benchmarks/memory")
    assert response.status_code == 404
    assert "memoria" in response.json()["detail"].lower()
