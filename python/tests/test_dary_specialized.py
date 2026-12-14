"""Pruebas especializadas del montículo d-ario (AG-C7.2) y costo espacial."""
from __future__ import annotations

import gc
import random
import tracemalloc
import pytest

from src.algorithms.dijkstra import dijkstra_solver
from src.datastructures.d_ary_heap import DAryHeap
from src.datastructures.registry import create_queue
from src.generators.instance_generator import benchmark_network


def _measure_structure_peak_bytes(num_nodes: int, queue_type: str) -> int:
    """Mide memoria pico al insertar num_nodes vértices en una cola aislada."""
    gc.collect()
    tracemalloc.start()
    try:
        queue = create_queue(queue_type)
        for i in range(num_nodes):
            queue.insert(i, float(i))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return int(peak)


@pytest.mark.parametrize("arity", [2, 3, 4, 8, 16])
def test_dary_heap_invariants_across_arities(arity: int):
    rng = random.Random(100 + arity)
    heap = DAryHeap(d=arity)
    keys = {}

    for i in range(120):
        k = rng.uniform(10.0, 500.0)
        heap.insert(i, k)
        keys[i] = k
        heap.check_invariants()

    for _ in range(250):
        node = rng.randrange(120)
        if node in keys:
            new_k = keys[node] - rng.uniform(0.1, 5.0)
            heap.decrease_key(node, new_k)
            keys[node] = new_k
    heap.check_invariants()

    extracted = []
    while not heap.is_empty():
        k, node = heap.extract_min()
        assert k == pytest.approx(keys.pop(node))
        extracted.append(k)
        heap.check_invariants()

    assert extracted == sorted(extracted)
    assert len(extracted) == 120


@pytest.mark.parametrize("bad_d", [0, 1, -4, True, False, 2.5, "4"])
def test_dary_heap_rejects_invalid_arity(bad_d):
    with pytest.raises(ValueError):
        DAryHeap(d=bad_d)


def test_dary_4_reduces_sift_up_comparisons_on_decrease_key_heavy_workload():
    n = 512
    h2 = DAryHeap(d=2)
    h4 = DAryHeap(d=4)
    for i in range(n):
        h2.insert(i, float(i + 1000))
        h4.insert(i, float(i + 1000))
    h2.comparisons = 0
    h4.comparisons = 0

    for i in range(n - 1, -1, -1):
        h2.decrease_key(i, float(n - i) * 0.01)
        h4.decrease_key(i, float(n - i) * 0.01)

    assert h4.comparisons < h2.comparisons


def test_dary_and_binary_use_less_structure_memory_than_fibonacci():
    mem_bin = _measure_structure_peak_bytes(600, "binary_heap")
    mem_4ary = _measure_structure_peak_bytes(600, "4ary_heap")
    mem_fib = _measure_structure_peak_bytes(600, "fibonacci_heap")

    assert mem_bin > 0 and mem_4ary > 0 and mem_fib > 0
    assert mem_fib > mem_bin
    assert mem_fib > mem_4ary


def test_dary_heap_dijkstra_equivalence_on_dense_graph():
    inst = benchmark_network(60, profile="dense", seed=77)
    ref = dijkstra_solver(inst.nodes, inst.adj, inst.nodes[0], queue_type="binary_heap")
    res = dijkstra_solver(inst.nodes, inst.adj, inst.nodes[0], queue_type="4ary_heap")
    for node in inst.nodes:
        assert res["distances"][node] == pytest.approx(ref["distances"][node], rel=1e-9, abs=1e-9)
