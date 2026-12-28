import pytest

from src.benchmarks.scalability_benchmark import run_canonical_benchmark
from src.generators.instance_generator import benchmark_network
from src.utils.measurement import measure, summarize_samples


def test_measure_reports_robust_statistics_and_samples():
    result = measure(lambda: sum(range(20)), runs=4, warmup=1, keep_samples=True)
    assert result["sample_count"] == 4
    assert len(result["samples_us"]) == 4
    assert result["q1_us"] <= result["median_us"] <= result["q3_us"]


def test_summarize_samples_known_values():
    result = summarize_samples([1, 2, 3, 100])
    assert result["median_us"] == pytest.approx(2.5)
    assert result["min_us"] == 1
    assert result["max_us"] == 100


def test_profiles_have_expected_edge_regimes():
    sparse = benchmark_network(30, "sparse", seed=1)
    dense = benchmark_network(30, "dense", seed=1)
    assert sparse.num_edges == 120
    assert dense.num_edges == round(0.08 * 30 * 29)


def test_small_canonical_benchmark_schema_and_correctness():
    result = run_canonical_benchmark(
        sparse_scales=[8],
        dense_scales=[8],
        runs=1,
        instances_per_size=1,
        seed=7,
        verbose=False,
    )
    assert result["schema_version"] == 2
    assert set(result["profiles"]) == {"sparse", "dense"}
    for profile in result["profiles"].values():
        assert set(profile["data"]) == {"binary_heap", "4ary_heap", "fibonacci_heap"}
        assert sum(profile["winner_counts"].values()) == 1


def test_latex_exporters_escape_and_dynamic_notes(tmp_path):
    from src.benchmarks.scalability_benchmark import (
        export_benchmark_latex_table,
        export_benchmark_summary_table,
    )
    from src.utils.latex_exporter import _tex_escape, _tex_label, export_preliminary_benchmark_table

    assert _tex_escape(r"a&b%$#_{}~^\c") == r"a\&b\%\$\#\_\{\}\textasciitilde{}\textasciicircum{}\textbackslash{}c"
    assert _tex_label("tab:bad name/$1") == "tab:bad_name__1"

    empty_tex = tmp_path / "empty.tex"
    export_preliminary_benchmark_table([], [str(empty_tex)])
    assert "Sin datos" in empty_tex.read_text(encoding="utf-8")

    zero_tex = tmp_path / "zero.tex"
    export_preliminary_benchmark_table(
        [{"name": "Cola_A&B", "mean_us": 0.0, "std_us": 0.0, "obs": "100% ok"}],
        [str(zero_tex)],
    )
    content = zero_tex.read_text(encoding="utf-8")
    assert r"Cola\_A\&B" in content and r"100\% ok" in content

    synthetic = {
        "protocol": {"instances_per_size": 2, "runs_per_instance": 4},
        "queue_types": ["binary_heap", "4ary_heap", "fibonacci_heap"],
        "profiles": {
            "sparse": {
                "scales": [10],
                "data": {
                    "binary_heap": [{"edges": 40, "median_us": 20.0, "q1_us": 19.0, "q3_us": 21.0, "sample_count": 8}],
                    "4ary_heap": [{"edges": 40, "median_us": 18.0, "q1_us": 17.0, "q3_us": 18.5, "sample_count": 8}],
                    "fibonacci_heap": [{"edges": 40, "median_us": 10.0, "q1_us": 9.0, "q3_us": 11.0, "sample_count": 8}],
                },
            }
        },
    }
    bench_tex = tmp_path / "bench.tex"
    summary_tex = tmp_path / "summary.tex"
    export_benchmark_latex_table(synthetic, str(bench_tex))
    export_benchmark_summary_table(synthetic, str(summary_tex))
    assert "8 muestras" in bench_tex.read_text(encoding="utf-8")
    assert "solapados en 0 de 1" in bench_tex.read_text(encoding="utf-8")
    assert "Fibonacci obtuvo la menor mediana en 1 de 1" in summary_tex.read_text(encoding="utf-8")
