"""
Verificación independiente de la salida (no vuelve a ejecutar Dijkstra).

1. verify_shortest_paths: comprueba que (d, pi) es un "certificado" de caminos
   mínimos. Para pesos no negativos, d es la distancia mínima si y solo si:
     (a) d[s] = 0;
     (b) para toda arista (u,v,w) con d[u] finito: d[v] <= d[u] + w   (no queda relajación posible);
      (c) los predecesores de todos los vértices con distancia finita forman
          cadenas de aristas ajustadas que terminan en s (no en ciclos de peso cero);
     (d) cada camino reportado empieza en s, termina en v, usa aristas
         existentes y su costo es d[v]; los inalcanzables tienen d = inf y [].
    Sin caminos explícitos, se valida en O(V + E). Si se reportan caminos,
    leerlos cuesta además O(suma de sus longitudes).

2. compare_results: compara varias alternativas sobre la misma instancia y
   clasifica cada diferencia como esperada o como error.
"""
import math
from typing import Any, Dict, Hashable, List, Optional, Tuple

INF = float("inf")
DEFAULT_EPS = 1e-6


def _close(a: float, b: float, eps: float) -> bool:
    if a == INF or b == INF:
        return a == b
    if not math.isfinite(a) or not math.isfinite(b):
        return False
    return abs(a - b) <= eps * max(1.0, abs(a), abs(b))


def _min_edge_weight(adj, u, v) -> Optional[float]:
    ws = [w for x, w in adj.get(u, []) if x == v]
    return min(ws) if ws else None


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _edge_weight_map(
    adj: Dict[Hashable, List[Tuple[Hashable, float]]],
    nodes: List[Hashable],
) -> Dict[Tuple[Hashable, Hashable], float]:
    edge_weights: Dict[Tuple[Hashable, Hashable], float] = {}
    for u in nodes:
        for item in adj.get(u, []):
            try:
                v, raw_w = item
            except (TypeError, ValueError):
                continue
            if not _is_valid_number(raw_w):
                continue
            w = float(raw_w)
            if not math.isfinite(w):
                continue
            try:
                pair = (u, v)
                if pair not in edge_weights or w < edge_weights[pair]:
                    edge_weights[pair] = w
            except TypeError:
                continue
    return edge_weights


def _path_cost_from_map(
    edge_weights: Dict[Tuple[Hashable, Hashable], float],
    path: List[Hashable],
) -> Optional[float]:
    total = 0.0
    for a, b in zip(path, path[1:]):
        try:
            w = edge_weights.get((a, b))
        except TypeError:
            return None
        if w is None:
            return None
        total += w
    return total


def path_cost(adj, path: List[Hashable]) -> Optional[float]:
    """Costo de un camino usando la arista paralela más barata; None si falta una arista."""
    total = 0.0
    for a, b in zip(path, path[1:]):
        w = _min_edge_weight(adj, a, b)
        if w is None:
            return None
        total += w
    return total


def verify_shortest_paths(
    nodes: List[Hashable],
    adj: Dict[Hashable, List[Tuple[Hashable, float]]],
    source: Hashable,
    result: Dict[str, Any],
    eps: float = DEFAULT_EPS,
    allow_negative: bool = False,
) -> Dict[str, Any]:
    violations: List[str] = []
    if not isinstance(result, dict) or not isinstance(result.get("distances"), dict):
        return {
            "ok": False,
            "violations": ["Resultado inválido: falta el diccionario 'distances'."],
            "checked_edges": 0,
            "checked_paths": 0,
        }

    dist = result["distances"]
    raw_prev = result.get("predecessors", {})
    if raw_prev is None:
        violations.append("(c) tabla de predecesores ausente (None)")
        prev: Dict[Hashable, Optional[Hashable]] = {}
    elif not isinstance(raw_prev, dict):
        violations.append("(c) tabla de predecesores no es un diccionario")
        prev = {}
    else:
        prev = raw_prev

    raw_paths = result.get("paths", {})
    check_paths = False
    paths: Dict[Hashable, Any] = {}
    if raw_paths is None:
        paths = {}
    elif not isinstance(raw_paths, dict):
        violations.append("(d) tabla de caminos no es un diccionario")
    else:
        paths = raw_paths
        check_paths = bool(paths)

    if not nodes:
        violations.append("El grafo no tiene vértices.")
        return {"ok": False, "violations": violations, "checked_edges": 0, "checked_paths": 0}

    node_set = set(nodes)
    if source not in node_set:
        violations.append(f"(a) el origen {source!r} no pertenece al conjunto de vértices")
        return {"ok": False, "violations": violations, "checked_edges": 0, "checked_paths": 0}

    missing = [v for v in nodes if v not in dist]
    if missing:
        violations.append(f"Faltan distancias para: {missing}")
        return {"ok": False, "violations": violations, "checked_edges": 0, "checked_paths": 0}

    bad_dists = False
    for v in nodes:
        dv = dist[v]
        if not _is_valid_number(dv):
            violations.append(f"Distancia no numérica para {v!r}: {dv!r}")
            bad_dists = True
        elif math.isnan(float(dv)) or float(dv) == -INF:
            violations.append(f"Distancia inválida para {v!r}: {dv!r}")
            bad_dists = True
    if bad_dists:
        return {"ok": False, "violations": violations, "checked_edges": 0, "checked_paths": 0}

    if not _close(float(dist[source]), 0.0, eps):
        violations.append(f"(a) d[{source}] = {dist[source]} != 0")

    edge_weights: Dict[Tuple[Hashable, Hashable], float] = {}
    checked_edges = 0
    for u in nodes:
        du = float(dist[u])
        for item in adj.get(u, []):
            try:
                v, raw_w = item
            except (TypeError, ValueError):
                violations.append(f"Arista mal formada desde {u!r}: {item!r}")
                continue
            if not _is_valid_number(raw_w):
                violations.append(f"Peso no numérico en arista {u!r}->{v!r}: {raw_w!r}")
                continue
            w = float(raw_w)
            if not math.isfinite(w):
                violations.append(f"Peso no finito en arista {u!r}->{v!r}: {raw_w!r}")
                continue
            if w < 0.0 and not allow_negative:
                violations.append(f"Peso negativo en arista {u!r}->{v!r}: {w}")
                continue
            try:
                if v not in dist:
                    violations.append(f"Arista {u!r}->{v!r} apunta a vértice sin distancia")
                    continue
                pair = (u, v)
                if pair not in edge_weights or w < edge_weights[pair]:
                    edge_weights[pair] = w
            except TypeError:
                violations.append(f"Destino no hashable en arista {u!r}->{v!r}")
                continue
            dv = float(dist[v])
            if du != INF:
                checked_edges += 1
                if dv > du + w and not _close(dv, du + w, eps):
                    violations.append(f"(b) arista {u}->{v}: d[{v}]={dv} > d[{u}]+w={du + w}")

    if prev.get(source) is not None:
        violations.append(f"(c) el origen {source} no debe tener predecesor")

    anchored = {source}
    unanchored = set()
    for v in nodes:
        if v == source:
            continue
        if float(dist[v]) == INF:
            if prev.get(v) is not None:
                violations.append(f"(c) {v} es inalcanzable pero tiene predecesor {prev.get(v)!r}")
            continue
        chain = []
        in_chain = set()
        current = v
        while current not in anchored and current not in unanchored and current not in in_chain:
            in_chain.add(current)
            chain.append(current)
            parent = prev.get(current)
            try:
                weight = edge_weights.get((parent, current))
                parent_in_dist = parent in dist
            except TypeError:
                weight = None
                parent_in_dist = False
            if (not parent_in_dist or float(dist[parent]) == INF or weight is None
                    or not _close(float(dist[current]), float(dist[parent]) + weight, eps)):
                violations.append(f"(c) predecesor inválido para {current}: pi={parent}")
                unanchored.add(current)
                break
            current = parent
        if current in anchored:
            anchored.update(chain)
        else:
            if current in in_chain:
                violations.append(f"(c) ciclo de predecesores sin camino desde {source}: {v}")
            unanchored.update(chain)

    checked_paths = 0
    if check_paths:
        for v in nodes:
            if float(dist[v]) == INF:
                if paths.get(v):
                    violations.append(f"(d) {v} es inalcanzable pero se reportó el camino {paths[v]}")
                continue
            checked_paths += 1
            p = paths.get(v, [])
            if not isinstance(p, list) or not p or p[0] != source or p[-1] != v:
                violations.append(f"(d) camino a {v} no va de {source} a {v}: {p}")
                continue
            cost = _path_cost_from_map(edge_weights, p)
            if cost is None:
                violations.append(f"(d) camino a {v} usa una arista inexistente: {p}")
            elif not _close(cost, float(dist[v]), eps):
                violations.append(f"(d) camino a {v} cuesta {cost} pero d[{v}]={dist[v]}")

    return {"ok": not violations, "violations": violations,
            "checked_edges": checked_edges, "checked_paths": checked_paths}


def compare_results(
    adj: Dict[Hashable, List[Tuple[Hashable, float]]],
    nodes: List[Hashable],
    results: Dict[str, Dict[str, Any]],
    reference: Optional[str] = None,
    eps: float = DEFAULT_EPS,
) -> Dict[str, Any]:
    """
    Compara las salidas de varias alternativas.

    Clasificación:
    - distances distintas                 -> ERROR (Dijkstra es exacto con pesos >= 0)
    - caminos distintos con igual costo   -> ESPERADO: hay varios caminos óptimos y
                                             cada estructura desempata distinto
    - contadores internos distintos       -> ESPERADO: propiedad de cada estructura
    """
    if not results:
        raise ValueError("Se requiere al menos un resultado para comparar.")
    names = list(results)
    if reference is not None and reference not in results:
        raise ValueError(f"Referencia desconocida: {reference!r}.")
    base = reference if reference is not None else names[0]
    edge_weights = _edge_weight_map(adj, nodes)
    base_paths = results[base].get("paths") or {}
    dist_mismatch: List[str] = []
    path_mismatch: List[str] = []
    tie_paths: List[Dict[str, Any]] = []

    for name in names:
        if name == base:
            continue
        other_paths = results[name].get("paths") or {}
        for v in nodes:
            a, b = results[base]["distances"][v], results[name]["distances"][v]
            if not _close(a, b, eps):
                dist_mismatch.append(f"{v}: {base}={a} vs {name}={b}")
                continue
            pa = base_paths.get(v) if isinstance(base_paths, dict) else None
            pb = other_paths.get(v) if isinstance(other_paths, dict) else None
            if pa and math.isfinite(a):
                cost_a = _path_cost_from_map(edge_weights, pa) if isinstance(pa, list) else None
                if cost_a is None or not _close(cost_a, a, eps):
                    path_mismatch.append(f"{v}: camino inválido en {base} (costo={cost_a}, d={a})")
            if pb and math.isfinite(b):
                cost_b = _path_cost_from_map(edge_weights, pb) if isinstance(pb, list) else None
                if cost_b is None or not _close(cost_b, b, eps):
                    path_mismatch.append(f"{v}: camino inválido en {name} (costo={cost_b}, d={b})")
            if pa is not None and pb is not None and pa != pb:
                cost_a = _path_cost_from_map(edge_weights, pa) if (isinstance(pa, list) and pa) else (0.0 if a == 0.0 else None)
                cost_b = _path_cost_from_map(edge_weights, pb) if (isinstance(pb, list) and pb) else (0.0 if b == 0.0 else None)
                same_cost = (
                    (not math.isfinite(a) and not pa and not pb)
                    or (cost_a is not None and cost_b is not None and _close(cost_a, a, eps) and _close(cost_b, b, eps))
                )
                tie_paths.append({"node": v, base: pa, name: pb,
                                  "cost": a, "same_cost": same_cost})

    op_keys = ["extract_min_ops", "decrease_key_ops", "relax_attempts", "comparisons"]
    ops = {
        name: {k: (results[name].get("stats") or {}).get(k) for k in op_keys if k in (results[name].get("stats") or {})}
        for name in names
    }
    ok = not dist_mismatch and not path_mismatch
    return {
        "baseline": base,
        "distances_equal": not dist_mismatch,
        "distance_mismatches": dist_mismatch,
        "path_mismatches": path_mismatch,
        "alternative_optimal_paths": tie_paths,
        "operation_counts": ops,
        "verdict": "EQUIVALENTES" if ok else "DIFERENCIA (ERROR)",
    }
