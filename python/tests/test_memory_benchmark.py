"""Pruebas unitarias y de integridad para el perfilado espacial (tracemalloc)."""
from __future__ import annotations

import json
from pathlib import Path

from src.benchmarks.memory_benchmark import (
    measure_structure_peak_bytes,
    run_memory_benchmark,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL_MEMORY_JSON = REPO_ROOT / "python" / "data" / "processed" / "memory_benchmark_results.json"
OSM_SNAPSHOT_PATH = REPO_ROOT / "python" / "data" / "processed" / "cusco_osm_drive.json"
MEMORY_MIRRORS = [
    REPO_ROOT / "data" / "memory_benchmark_results.json",
    REPO_ROOT / "web" / "public" / "data" / "memory_benchmark_results.json",
    REPO_ROOT / "mobile" / "assets" / "data" / "memory_benchmark_results.json",
]
EXPECTED_QUEUES = ("binary_heap", "4ary_heap", "fibonacci_heap")


def test_measure_structure_peak_bytes_positive_and_fibonacci_exceeds_binary():
    # Arrange
    nodes = [f"V{i}" for i in range(200)]

    # Act
    peaks = {
        alias: measure_structure_peak_bytes(nodes, alias)
        for alias in ("binary", "4ary", "fibonacci")
    }

    # Assert
    for alias, peak in peaks.items():
        assert isinstance(peak, int), f"{alias} debe devolver bytes enteros"
        assert peak > 0, f"{alias} debe reportar memoria pico positiva"
    assert peaks["fibonacci"] > peaks["binary"]


def test_run_memory_benchmark_synthetic_and_osm_center_structure():
    # Arrange & Act
    report = run_memory_benchmark(
        sparse_scales=[50],
        dense_scales=[30],
        instances_per_size=1,
        seed=12345,
        osm_snapshot_path=OSM_SNAPSHOT_PATH,
    )

    # Assert
    assert report["kind"] == "canonical_memory_profile_tracemalloc"
    assert report["schema_version"] == 1
    assert report["protocol"]["seed"] == 12345
    assert report["protocol"]["instances_per_size"] == 1

    for profile_name, expected_scale in (("sparse", 50), ("dense", 30)):
        profile = report["profiles"][profile_name]
        assert profile["scales"] == [expected_scale]
        for queue in EXPECTED_QUEUES:
            rows = profile["data"][queue]
            assert len(rows) == 1
            row = rows[0]
            assert row["nodes"] == expected_scale
            assert row["structure_peak_bytes_median"] > 0
            assert row["solver_peak_bytes_median"] > 0
            assert row["structure_bytes_per_node"] > 0
            assert row["structure_ratio_vs_binary"] > 0
            assert row["solver_ratio_vs_binary"] > 0

    summary = report["summary"]
    for queue in EXPECTED_QUEUES:
        assert summary[queue]["median_structure_bytes_per_node"] > 0
        assert summary[queue]["median_structure_ratio_vs_binary"] > 0
    assert (
        summary["fibonacci_heap"]["median_structure_bytes_per_node"]
        > summary["binary_heap"]["median_structure_bytes_per_node"]
    )

    osm = report["osm_center"]
    assert osm is not None
    assert osm["nodes"] == 891
    assert osm["edges"] == 2139
    for queue in EXPECTED_QUEUES:
        q_osm = osm["queues"][queue]
        assert q_osm["structure_peak_bytes_median"] > 0
        assert q_osm["solver_peak_bytes_median"] > 0


def test_run_memory_benchmark_without_osm_path_returns_valid_synthetic_only():
    # Arrange & Act
    report = run_memory_benchmark(
        sparse_scales=[50],
        dense_scales=[30],
        instances_per_size=1,
        seed=12345,
    )

    # Assert
    assert report["kind"] == "canonical_memory_profile_tracemalloc"
    assert report["osm_center"] is None
    assert set(report["profiles"].keys()) == {"sparse", "dense"}
    assert set(report["summary"].keys()) == set(EXPECTED_QUEUES)


def test_canonical_memory_benchmark_results_json_and_mirrors_match():
    # Arrange
    assert CANONICAL_MEMORY_JSON.is_file(), f"Falta {CANONICAL_MEMORY_JSON}"
    canonical_text = CANONICAL_MEMORY_JSON.read_text(encoding="utf-8")

    # Act
    data = json.loads(canonical_text)

    # Assert: estructura y resumen de bytes por vértice + caso OSM
    assert data["kind"] == "canonical_memory_profile_tracemalloc"
    assert "summary" in data and isinstance(data["summary"], dict)
    for queue in EXPECTED_QUEUES:
        entry = data["summary"][queue]
        assert "median_structure_bytes_per_node" in entry
        assert entry["median_structure_bytes_per_node"] > 0

    assert (
        data["summary"]["fibonacci_heap"]["median_structure_bytes_per_node"]
        > data["summary"]["binary_heap"]["median_structure_bytes_per_node"]
    )

    osm = data["osm_center"]
    assert isinstance(osm, dict)
    assert osm["nodes"] == 891
    assert osm["edges"] == 2139
    for queue in EXPECTED_QUEUES:
        assert osm["queues"][queue]["solver_peak_kib_median"] > 0
        assert osm["queues"][queue]["structure_bytes_per_node"] > 0

    # Assert: los espejos en data/, web/public/data/ y mobile/assets/data/ coinciden exactamente
    for mirror in MEMORY_MIRRORS:
        assert mirror.is_file(), f"Falta espejo sincronizado: {mirror}"
        mirror_data = json.loads(mirror.read_text(encoding="utf-8"))
        assert mirror_data == data, f"Desfase detectado en espejo {mirror}"


def test_memory_benchmark_preserves_tracemalloc_and_guards_inputs():
    import tracemalloc
    import pytest
    from src.benchmarks.memory_benchmark import measure_solver_peak_bytes
    from src.io.graph_io import GraphInstance

    was_tracing = tracemalloc.is_tracing()
    tracemalloc.start()
    try:
        peak = measure_structure_peak_bytes(["A", "B", "C"], "binary_heap")
        assert peak > 0
        assert tracemalloc.is_tracing()
    finally:
        if not was_tracing:
            tracemalloc.stop()

    report = run_memory_benchmark(sparse_scales=[], dense_scales=[10], instances_per_size=1, seed=5)
    assert "sparse" not in report["profiles"]
    assert "dense" in report["profiles"]

    with pytest.raises(ValueError):
        run_memory_benchmark(sparse_scales=[10], dense_scales=[], instances_per_size=0)
    with pytest.raises(ValueError):
        measure_solver_peak_bytes(GraphInstance(nodes=[], adj={}), "binary_heap")
