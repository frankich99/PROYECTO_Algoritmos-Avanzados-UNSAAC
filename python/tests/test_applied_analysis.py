import pytest

from src.benchmarks.applied_analysis import nearest_node, uniformly_scaled
from src.io.graph_io import GraphInstance


@pytest.fixture
def geo_instance():
    return GraphInstance(
        nodes=[1, 2, 3],
        adj={1: [(2, 5.0)], 2: [(3, 2.0)], 3: []},
        coords={1: (-72.0, -13.5), 2: (-71.9, -13.4), 3: (-71.8, -13.3)},
        default_source=1,
        metric="time",
    )


def test_nearest_node_uses_coordinates(geo_instance):
    assert nearest_node(geo_instance, -71.91, -13.41) == 2


def test_uniform_scaling_preserves_topology_and_scales_weights(geo_instance):
    adjusted = uniformly_scaled(geo_instance, 1.2)
    assert adjusted.nodes == geo_instance.nodes
    assert adjusted.adj[1][0] == (2, pytest.approx(6.0))
    assert adjusted.metadata["weather_multiplier"] == 1.2


def test_uniform_scaling_rejects_speedup(geo_instance):
    with pytest.raises(ValueError):
        uniformly_scaled(geo_instance, 0.9)


def test_nearest_node_cos_lat_and_nan_and_zero_cost_export(tmp_path):
    from src.benchmarks.applied_analysis import export_applied_latex

    # A lat=60 deg, cos(60)=0.5: dlon=1.6 pesa 0.8 (dist^2=0.64), dlat=1.0 pesa 1.0 (dist^2=1.0).
    inst = GraphInstance(
        nodes=["east", "north"],
        adj={"east": [], "north": []},
        coords={"east": (1.6, 60.0), "north": (0.0, 61.0)},
    )
    assert nearest_node(inst, 0.0, 60.0) == "east"

    for bad in (float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            uniformly_scaled(inst, bad)

    out_tex = tmp_path / "applied.tex"
    export_applied_latex({
        "query": {"base_time_sec": 0.0},
        "queues": {
            "winner_by_median": "binary_heap",
            "timings": {
                q: {"median_us": 10.0, "q1_us": 9.0, "q3_us": 11.0}
                for q in ("binary_heap", "4ary_heap", "fibonacci_heap")
            },
        },
        "weather_sensitivity": {"adjusted_time_sec": 0.0},
    }, out_tex)
    assert "0.00" in out_tex.read_text(encoding="utf-8")
