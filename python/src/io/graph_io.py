"""
Lectura y validación de instancias (módulo reutilizado por todas las alternativas).

Formatos de entrada admitidos
-----------------------------
1. JSON "vial" (red del Cusco): aristas con length_m, street_type, gradient_pct;
   el peso se calcula con CuscoCostModel según la métrica ('time' o 'distance').
2. JSON genérico: {"nodes": [...], "edges": [{"origin","destination","weight"}]}
   o aristas como listas [u, v, w]. Campos opcionales: "name", "directed",
   "source" (origen por defecto).
3. Lista de aristas en texto (.txt / .csv): una arista "u v w" por línea
   (también "u,v,w"); '#' inicia comentario; la directiva "undirected" hace
   que cada arista se agregue en ambos sentidos; "node X" declara un vértice
   aislado.
4. Cadena en línea (CLI --inline): "A B 4; B C 2; A C 9".

Toda instancia pasa por validate_graph antes de ejecutar un algoritmo.
"""
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, Hashable, Iterable, List, Optional, Tuple

from src.utils.cost_model import CuscoCostModel, RoadSegment

Adjacency = Dict[Hashable, List[Tuple[Hashable, float]]]


class InvalidInstanceError(ValueError):
    """Entrada inválida: el mensaje explica qué falló y dónde."""


def _write_json_atomic(
    path: str | Path,
    payload: Any,
    *,
    indent: int = 2,
    default: Any = None,
    trailing_newline: bool = False,
) -> Path:
    """Escribe JSON estricto (sin NaN/Infinity) de forma atómica con archivo temporal + os.replace."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(
        payload,
        indent=indent,
        ensure_ascii=False,
        allow_nan=False,
        default=default,
    )
    if trailing_newline:
        serialized += "\n"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=out.parent,
            prefix=f".{out.name}.",
            suffix=".tmp",
            delete=False,
            newline="\n",
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(serialized)
            tmp.flush()
        os.replace(tmp_path, out)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
    return out


@dataclass
class GraphInstance:
    nodes: List[Hashable]
    adj: Adjacency
    name: str = "instancia"
    names: Dict[Hashable, str] = field(default_factory=dict)
    default_source: Optional[Hashable] = None
    metric: str = "weight"
    coords: Dict[Hashable, Tuple[float, float]] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def num_nodes(self) -> int:
        return len(self.nodes)

    @property
    def num_edges(self) -> int:
        return sum(len(v) for v in self.adj.values())

    def label(self, node: Hashable) -> str:
        return f"{node}: {self.names[node]}" if node in self.names else str(node)

    def to_dict(self) -> Dict[str, Any]:
        """Serializa en el formato JSON genérico (formato 2)."""
        data: Dict[str, Any] = {
            "name": self.name,
            "directed": True,
            "metric": self.metric,
            "nodes": [self._node_to_dict(n) for n in self.nodes],
            "edges": [{"origin": u, "destination": v, "weight": w}
                      for u in self.nodes for v, w in self.adj[u]],
        }
        if self.default_source is not None:
            data["source"] = self.default_source
        if self.metadata:
            data["metadata"] = self.metadata
        return data

    def _node_to_dict(self, node: Hashable) -> Any:
        if node not in self.names and node not in self.coords:
            return node
        item: Dict[str, Any] = {"id": node}
        if node in self.names:
            item["name"] = self.names[node]
        if node in self.coords:
            item["x"], item["y"] = self.coords[node]
        return item

    def save_json(self, path: str) -> Path:
        return _write_json_atomic(path, self.to_dict(), indent=2)


# ---------------------------------------------------------------------------
# Validación
# ---------------------------------------------------------------------------
def _as_weight(raw: Any, where: str, *, allow_str: bool = False) -> float:
    if isinstance(raw, bool):
        raise InvalidInstanceError(f"{where}: el peso {raw!r} no es numérico.")
    if allow_str and isinstance(raw, str):
        try:
            w = float(raw)
        except ValueError:
            raise InvalidInstanceError(f"{where}: el peso {raw!r} no es numérico.") from None
    elif isinstance(raw, (int, float)):
        w = float(raw)
    else:
        raise InvalidInstanceError(f"{where}: el peso {raw!r} no es numérico.")
    if not math.isfinite(w):
        raise InvalidInstanceError(f"{where}: el peso debe ser finito (se recibió {raw!r}).")
    return w


def _as_node_id(raw: Any, where: str) -> Hashable:
    if raw is None or isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise InvalidInstanceError(f"{where}: identificador de vértice inválido ({raw!r}); debe ser texto o entero.")
    try:
        hash(raw)
    except TypeError:
        raise InvalidInstanceError(f"{where}: identificador de vértice no hashable ({raw!r}).") from None
    return raw


def _as_coord(raw: Any, where: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise InvalidInstanceError(f"{where}: coordenada no numérica ({raw!r}).")
    value = float(raw)
    if not math.isfinite(value):
        raise InvalidInstanceError(f"{where}: coordenada no finita ({raw!r}).")
    return value


def _as_bool(raw: Any, where: str) -> bool:
    if not isinstance(raw, bool):
        raise InvalidInstanceError(f"{where}: se esperaba un booleano JSON (se recibió {raw!r}).")
    return raw


def validate_graph(
    nodes: List[Hashable],
    adj: Adjacency,
    source: Optional[Hashable] = None,
    allow_negative: bool = False,
) -> None:
    """
    Verifica las precondiciones de los algoritmos:
    - al menos un vértice, sin identificadores repetidos;
    - toda arista conecta vértices declarados;
    - pesos numéricos y finitos; no negativos (precondición de Dijkstra)
      salvo allow_negative=True (Bellman-Ford);
    - el origen, si se indica, pertenece al grafo.
    """
    if not nodes:
        raise InvalidInstanceError("El grafo no tiene vértices.")
    node_set = set()
    dup_set = set()
    for n in nodes:
        if n is None or isinstance(n, bool):
            raise InvalidInstanceError(f"Identificador de vértice inválido: {n!r}.")
        try:
            is_dup = n in node_set
        except TypeError:
            raise InvalidInstanceError(f"Identificador de vértice no hashable: {n!r}.") from None
        if is_dup:
            dup_set.add(str(n))
        else:
            node_set.add(n)
    if dup_set:
        raise InvalidInstanceError(f"Identificadores de vértice repetidos: {', '.join(sorted(dup_set))}.")
    for u in adj:
        try:
            known_u = u in node_set
        except TypeError:
            known_u = False
        if not known_u:
            raise InvalidInstanceError(f"La lista de adyacencia contiene el vértice no declarado {u!r}.")
    for u in nodes:
        for item in adj.get(u, []):
            try:
                v, w = item
            except (TypeError, ValueError):
                raise InvalidInstanceError(f"Arista mal formada desde {u!r}: {item!r}.") from None
            where = f"Arista {u!r}->{v!r}"
            try:
                known_v = v in node_set
            except TypeError:
                known_v = False
            if not known_v:
                raise InvalidInstanceError(f"{where}: el destino {v!r} no existe en el grafo.")
            w = _as_weight(w, where)
            if w < 0 and not allow_negative:
                raise InvalidInstanceError(
                    f"{where}: peso negativo ({w}). Dijkstra requiere pesos no negativos; "
                    f"use el algoritmo de referencia 'bellman_ford' si la instancia los necesita."
                )
    if source is not None:
        try:
            known_source = source in node_set
        except TypeError:
            known_source = False
        if not known_source:
            raise InvalidInstanceError(f"El vértice origen {source!r} no existe en el grafo.")


# ---------------------------------------------------------------------------
# Construcción
# ---------------------------------------------------------------------------
def build_instance(
    edges: Iterable[Tuple[Hashable, Hashable, Any]],
    extra_nodes: Iterable[Hashable] = (),
    undirected: bool = False,
    name: str = "instancia",
    names: Optional[Dict[Hashable, str]] = None,
    default_source: Optional[Hashable] = None,
    declared_nodes: Optional[List[Hashable]] = None,
    metric: str = "weight",
    coords: Optional[Dict[Hashable, Tuple[float, float]]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> GraphInstance:
    """Construye la instancia a partir de aristas (u, v, w); los vértices se deducen si no se declaran."""
    edges = list(edges)
    if declared_nodes is not None:
        nodes = list(declared_nodes)
        node_set = set()
        dup_set = set()
        for n in nodes:
            if n is None or isinstance(n, bool):
                raise InvalidInstanceError(f"Identificador de vértice inválido: {n!r}.")
            try:
                is_dup = n in node_set
            except TypeError:
                raise InvalidInstanceError(f"Identificador de vértice no hashable: {n!r}.") from None
            if is_dup:
                dup_set.add(str(n))
            else:
                node_set.add(n)
        if dup_set:
            raise InvalidInstanceError(f"Identificadores de vértice repetidos: {', '.join(sorted(dup_set))}.")
        for i, (u, v, _) in enumerate(edges, 1):
            for x in (u, v):
                try:
                    known = x in node_set
                except TypeError:
                    known = False
                if not known:
                    raise InvalidInstanceError(f"Arista #{i} ({u!r}->{v!r}): el vértice {x!r} no fue declarado en 'nodes'.")
    else:
        nodes = []
        node_set = set()
        for u, v, _ in edges:
            for x in (u, v):
                if x is None or isinstance(x, bool):
                    raise InvalidInstanceError(f"Identificador de vértice inválido: {x!r}.")
                try:
                    seen = x in node_set
                except TypeError:
                    raise InvalidInstanceError(f"Identificador de vértice no hashable: {x!r}.") from None
                if not seen:
                    node_set.add(x)
                    nodes.append(x)
    for x in extra_nodes:
        if x is None or isinstance(x, bool):
            raise InvalidInstanceError(f"Identificador de vértice inválido: {x!r}.")
        try:
            seen = x in node_set
        except TypeError:
            raise InvalidInstanceError(f"Identificador de vértice no hashable: {x!r}.") from None
        if not seen:
            node_set.add(x)
            nodes.append(x)

    adj: Adjacency = {v: [] for v in nodes}
    for i, (u, v, w) in enumerate(edges, 1):
        weight = _as_weight(w, f"Arista #{i} ({u!r}->{v!r})")
        adj[u].append((v, weight))
        if undirected and u != v:
            adj[v].append((u, weight))

    inst = GraphInstance(
        nodes=nodes,
        adj=adj,
        name=name,
        names=dict(names or {}),
        default_source=default_source,
        metric=metric,
        coords=dict(coords or {}),
        metadata=dict(metadata or {}),
    )
    if default_source is not None:
        try:
            known_default = default_source in adj
        except TypeError:
            known_default = False
        if not known_default:
            raise InvalidInstanceError(f"El origen por defecto {default_source!r} no existe en el grafo.")
    return inst


def _parse_edge_line(line: str, lineno: int) -> Tuple[str, str, float]:
    parts = [p for p in line.replace(",", " ").replace(";", " ").split() if p]
    if len(parts) != 3:
        raise InvalidInstanceError(
            f"Línea {lineno}: se esperaban 3 campos 'origen destino peso' y se encontraron {len(parts)}: {line!r}."
        )
    weight = _as_weight(parts[2], f"Línea {lineno} ({parts[0]!r}->{parts[1]!r})", allow_str=True)
    return parts[0], parts[1], weight


_TABLE_NODES_SECTION_RE = re.compile(r"^\s*---\s*NODOS\b.*$", re.IGNORECASE | re.MULTILINE)
_TABLE_ARISTAS_SECTION_RE = re.compile(r"^\s*---\s*ARISTAS\b.*$", re.IGNORECASE | re.MULTILINE)
_TABLE_NAMES_HEADER_RE = re.compile(r"^nombres\b([^:]*):(.*)$", re.IGNORECASE)
_TABLE_TRAILING_RE = re.compile(
    r"^(?:resultado\b|costo\b|ruta\b|nota\b|desglose\b|observaci[oó]n\b|ejemplo\b|resumen\b|\*|=+)",
    re.IGNORECASE,
)
_TABLE_COORD_LAT_RE = re.compile(r"^(?:lat|latitud|latitude)\b", re.IGNORECASE)
_TABLE_COORD_LON_RE = re.compile(r"^(?:lon|lng|longitud|longitude|x)\b", re.IGNORECASE)
_TABLE_COORD_Y_RE = re.compile(r"^y\b", re.IGNORECASE)
_TABLE_NODE_HEADERS = frozenset(("id", "nodo", "node", "vertice", "vértice"))
_TABLE_EDGE_ORIGIN_HEADERS = frozenset(("origen", "origin", "from", "u", "source", "inicio"))
_TABLE_EDGE_DEST_HEADERS = frozenset(("destino", "destination", "to", "v", "target", "fin"))
_TABLE_EDGE_WEIGHT_HEADERS = frozenset((
    "peso", "weight", "costo", "cost", "tiempo", "time", "distancia", "distance", "w", "duracion", "duración",
))


def _split_table_row(line: str) -> List[str]:
    if "|" in line:
        return [part.strip() for part in line.split("|")]
    if "\t" in line:
        return [part.strip() for part in line.split("\t")]
    if "," in line:
        return [part.strip() for part in line.split(",")]
    return line.split()


def _normalize_header_token(token: str) -> str:
    return re.sub(r"\s*\(.*\)\s*$", "", token.strip()).strip().lower()


def _is_table_node_header(parts: List[str]) -> Optional[str]:
    if not parts:
        return None
    head = _normalize_header_token(parts[0])
    if head not in _TABLE_NODE_HEADERS:
        return None
    if len(parts) == 1:
        return "lat_lon"
    if len(parts) == 3:
        p1 = _normalize_header_token(parts[1])
        p2 = _normalize_header_token(parts[2])
        if _TABLE_COORD_LAT_RE.match(p1) and _TABLE_COORD_LON_RE.match(p2):
            return "lat_lon"
        if _TABLE_COORD_LON_RE.match(p1) and (_TABLE_COORD_LAT_RE.match(p2) or _TABLE_COORD_Y_RE.match(p2)):
            return "lon_lat"
    return None


def _is_table_edge_header(parts: List[str]) -> bool:
    if len(parts) != 3:
        return False
    return (
        _normalize_header_token(parts[0]) in _TABLE_EDGE_ORIGIN_HEADERS
        and _normalize_header_token(parts[1]) in _TABLE_EDGE_DEST_HEADERS
        and _normalize_header_token(parts[2]) in _TABLE_EDGE_WEIGHT_HEADERS
    )


def _parse_table_coord(raw: str, where: str) -> float:
    token = raw.strip()
    if not token or token.lower() in ("true", "false"):
        raise InvalidInstanceError(f"{where}: coordenada no numérica ({raw!r}).")
    try:
        value = float(token)
    except ValueError:
        raise InvalidInstanceError(f"{where}: coordenada no numérica ({raw!r}).") from None
    if not math.isfinite(value):
        raise InvalidInstanceError(f"{where}: coordenada no finita ({raw!r}).")
    return value


def _parse_name_assignments(content: str, lineno: int, names: Dict[Hashable, str]) -> None:
    if "|" in content:
        chunks = content.split("|")
    elif ";" in content:
        chunks = content.split(";")
    else:
        chunks = [content]
    for chunk in chunks:
        item = chunk.strip()
        if not item:
            continue
        if ":" not in item:
            raise InvalidInstanceError(
                f"Línea {lineno}: formato de nombre inválido ({item!r}); use 'ID: Nombre'."
            )
        nid, label = item.split(":", 1)
        nid = nid.strip()
        label = label.strip()
        if not nid or not label:
            raise InvalidInstanceError(
                f"Línea {lineno}: formato de nombre inválido ({item!r}); use 'ID: Nombre'."
            )
        names[nid] = label


def _parse_sectioned_table(
    text: str,
    name: str = "tabla_importada",
    *,
    allow_negative: bool = False,
) -> GraphInstance:
    """Lee tablas con secciones '--- NODOS ---' y '--- ARISTAS ---'."""
    nodes: List[Hashable] = []
    seen_nodes: set[str] = set()
    coords: Dict[Hashable, Tuple[float, float]] = {}
    names: Dict[Hashable, str] = {}
    edges: List[Tuple[str, str, float]] = []
    title: Optional[str] = None
    section: Optional[str] = None
    in_names = False
    undirected = False
    coord_order = "lat_lon"
    saw_edge = False

    for lineno, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if _TABLE_NODES_SECTION_RE.match(stripped):
            section = "nodes"
            in_names = False
            coord_order = "lat_lon"
            continue
        if _TABLE_ARISTAS_SECTION_RE.match(stripped):
            section = "edges"
            in_names = False
            low_header = stripped.lower()
            undirected = any(
                token in low_header
                for token in ("no dirigid", "no_dirigid", "nodirigid", "undirected")
            )
            continue

        if section is None:
            if title is None and re.match(r"^instancia\b", stripped, re.IGNORECASE):
                title = stripped
            continue

        if section == "nodes":
            names_match = _TABLE_NAMES_HEADER_RE.match(stripped)
            if names_match:
                in_names = True
                inline = names_match.group(2).strip()
                if inline:
                    _parse_name_assignments(inline, lineno, names)
                continue
            if in_names:
                if set(stripped) == {"="}:
                    in_names = False
                    continue
                _parse_name_assignments(stripped, lineno, names)
                continue
            clean_line = stripped.split("#", 1)[0].strip()
            if not clean_line:
                continue
            parts = _split_table_row(clean_line)
            if not nodes:
                header_order = _is_table_node_header(parts)
                if header_order is not None:
                    coord_order = header_order
                    continue
            if len(parts) not in (1, 3):
                raise InvalidInstanceError(
                    f"Línea {lineno}: fila de nodo inválida ({clean_line!r}); "
                    "use 'ID' o 'ID | Latitud | Longitud'."
                )
            node_id = parts[0].strip()
            if not node_id:
                raise InvalidInstanceError(f"Línea {lineno}: identificador de vértice vacío.")
            if node_id in seen_nodes:
                raise InvalidInstanceError(
                    f"Línea {lineno}: identificador de vértice repetido: {node_id!r}."
                )
            seen_nodes.add(node_id)
            nodes.append(node_id)
            if len(parts) == 3:
                first_coord = _parse_table_coord(parts[1], f"Línea {lineno} ({node_id!r})")
                second_coord = _parse_table_coord(parts[2], f"Línea {lineno} ({node_id!r})")
                lon, lat = (first_coord, second_coord) if coord_order == "lon_lat" else (second_coord, first_coord)
                coords[node_id] = (lon, lat)
            continue

        if saw_edge and _TABLE_TRAILING_RE.match(stripped):
            break
        clean_line = stripped.split("#", 1)[0].strip()
        if not clean_line:
            continue
        parts = _split_table_row(clean_line)
        if not saw_edge and _is_table_edge_header(parts):
            continue
        if len(parts) != 3:
            raise InvalidInstanceError(
                f"Línea {lineno}: se esperaban 3 campos 'Origen | Destino | Peso' "
                f"y se encontraron {len(parts)}: {clean_line!r}."
            )
        u, v, raw_weight = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if not u or not v:
            raise InvalidInstanceError(
                f"Línea {lineno}: origen o destino vacío en la arista {clean_line!r}."
            )
        weight = _as_weight(raw_weight, f"Línea {lineno} ({u!r}->{v!r})", allow_str=True)
        if weight < 0 and not allow_negative:
            raise InvalidInstanceError(
                f"Línea {lineno} ({u!r}->{v!r}): peso negativo ({weight}). "
                "Dijkstra requiere pesos no negativos."
            )
        edges.append((u, v, weight))
        if undirected and u != v:
            edges.append((v, u, weight))
        saw_edge = True

    if not nodes:
        raise InvalidInstanceError("La tabla no declara vértices en la sección '--- NODOS ---'.")
    if not edges:
        raise InvalidInstanceError("La tabla no declara aristas en la sección '--- ARISTAS ---'.")
    for nid in names:
        if nid not in seen_nodes:
            raise InvalidInstanceError(f"El nombre de referencia corresponde a un vértice no declarado: {nid!r}.")

    metadata: Dict[str, Any] = {"format": "nodos_aristas_tabla"}
    if coords and all(-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0 for lon, lat in coords.values()):
        metadata["coordinate_kind"] = "lon_lat_wgs84"

    return build_instance(
        edges,
        undirected=False,
        name=title or name,
        names=names or None,
        declared_nodes=nodes,
        coords=coords or None,
        metadata=metadata,
    )


def parse_edge_list(text: str, name: str = "lista_aristas") -> GraphInstance:
    if _TABLE_NODES_SECTION_RE.search(text) and _TABLE_ARISTAS_SECTION_RE.search(text):
        table_name = "tabla_importada" if name == "lista_aristas" else name
        return _parse_sectioned_table(text, name=table_name)
    edges, extra, undirected, source = [], [], False, None
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        directive_parts = [p for p in line.replace(",", " ").replace("\t", " ").split() if p]
        head = directive_parts[0].lower()
        rest = directive_parts[1:]
        if len(directive_parts) == 1 and head in ("undirected", "no_dirigido", "nodirigido"):
            undirected = True
            continue
        if len(directive_parts) == 1 and head in ("directed", "dirigido"):
            undirected = False
            continue
        if head in ("node", "nodo") and rest:
            extra.extend(rest)
            continue
        if head in ("source", "origen") and rest:
            if len(rest) != 1:
                raise InvalidInstanceError(
                    f"Línea {lineno}: la directiva '{head}' acepta un solo vértice origen."
                )
            source = rest[0]
            continue
        u, v, weight = _parse_edge_line(line, lineno)
        edges.append((u, v, weight))
        if undirected and u != v:
            edges.append((v, u, weight))
    if not edges and not extra:
        raise InvalidInstanceError("La lista de aristas está vacía.")
    return build_instance(edges, extra_nodes=extra, undirected=False, name=name, default_source=source)


def parse_inline(spec: str) -> GraphInstance:
    """'A B 4; B C 2' -> instancia. Pensado para proponer instancias en vivo durante la sesión."""
    if not spec or not spec.strip():
        raise InvalidInstanceError("La especificación en línea está vacía.")
    return parse_edge_list(spec.replace(";", "\n"), name="instancia_en_linea")


def _instance_from_json(data: Any, metric: str, name: str) -> GraphInstance:
    if not isinstance(data, dict):
        raise InvalidInstanceError("El JSON debe ser un objeto con las claves 'nodes' y 'edges'.")
    if "edges" not in data:
        raise InvalidInstanceError("El JSON no contiene la clave 'edges'.")
    directed = _as_bool(data["directed"], "Campo 'directed'") if "directed" in data else True
    raw_nodes = data.get("nodes")
    names: Dict[Hashable, str] = {}
    coords: Dict[Hashable, Tuple[float, float]] = {}
    declared: Optional[List[Hashable]] = None
    if raw_nodes is not None:
        if not isinstance(raw_nodes, list):
            raise InvalidInstanceError("'nodes' debe ser una lista.")
        declared = []
        for i, n in enumerate(raw_nodes, 1):
            if isinstance(n, dict):
                if "id" not in n:
                    raise InvalidInstanceError(f"Vértice #{i} sin campo 'id'.")
                nid = _as_node_id(n["id"], f"Vértice #{i}")
                declared.append(nid)
                if "name" in n:
                    names[nid] = str(n["name"])
                if "x" in n and "y" in n:
                    coords[nid] = (
                        _as_coord(n["x"], f"Vértice #{i} ('x')"),
                        _as_coord(n["y"], f"Vértice #{i} ('y')"),
                    )
                elif "lon" in n and "lat" in n:
                    coords[nid] = (
                        _as_coord(n["lon"], f"Vértice #{i} ('lon')"),
                        _as_coord(n["lat"], f"Vértice #{i} ('lat')"),
                    )
            else:
                declared.append(_as_node_id(n, f"Vértice #{i}"))

    if not isinstance(data["edges"], list):
        raise InvalidInstanceError("'edges' debe ser una lista.")
    edges = []
    road_based = False
    for i, e in enumerate(data["edges"], 1):
        if isinstance(e, (list, tuple)):
            if len(e) != 3:
                raise InvalidInstanceError(f"Arista #{i}: se esperaba [origen, destino, peso], se recibió {e!r}.")
            u = _as_node_id(e[0], f"Arista #{i} origen")
            v = _as_node_id(e[1], f"Arista #{i} destino")
            w = _as_weight(e[2], f"Arista #{i} ({u!r}->{v!r})")
            edges.append((u, v, w))
        elif isinstance(e, dict):
            u_raw = e.get("origin", e.get("u", e.get("from")))
            v_raw = e.get("destination", e.get("v", e.get("to")))
            if u_raw is None or v_raw is None:
                raise InvalidInstanceError(f"Arista #{i}: faltan 'origin'/'destination'.")
            u = _as_node_id(u_raw, f"Arista #{i} origen")
            v = _as_node_id(v_raw, f"Arista #{i} destino")
            if "length_m" in e and metric in ("time", "distance"):
                road_based = True
                length_m = _as_weight(e["length_m"], f"Arista #{i} ('length_m')")
                gradient_pct = _as_weight(e.get("gradient_pct", 0.0), f"Arista #{i} ('gradient_pct')")
                street_type = e.get("street_type", "calle_centro")
                if not isinstance(street_type, str) or street_type not in CuscoCostModel.NOMINAL_SPEED_KMH:
                    raise InvalidInstanceError(
                        f"Arista #{i} ({u!r}->{v!r}): street_type inválido ({street_type!r}); "
                        f"válidos: {', '.join(sorted(CuscoCostModel.NOMINAL_SPEED_KMH))}."
                    )
                if length_m < 0:
                    raise InvalidInstanceError(f"Arista #{i} ({u!r}->{v!r}): longitud negativa ({length_m}).")
                seg = RoadSegment(u, v, length_m, street_type, gradient_pct, str(e.get("street_name", "")))
                if metric == "time" and "travel_time_sec" in e:
                    edges.append((u, v, _as_weight(e["travel_time_sec"], f"Arista #{i} ('travel_time_sec')")))
                else:
                    try:
                        cost = CuscoCostModel.calculate_cost(seg, metric=metric)
                    except ValueError as exc:
                        raise InvalidInstanceError(f"Arista #{i} ({u!r}->{v!r}): {exc}") from None
                    edges.append((u, v, cost))
            elif "weight" in e:
                edges.append((u, v, _as_weight(e["weight"], f"Arista #{i} ('weight')")))
            elif "travel_time_sec" in e:
                edges.append((u, v, _as_weight(e["travel_time_sec"], f"Arista #{i} ('travel_time_sec')")))
            else:
                raise InvalidInstanceError(f"Arista #{i}: no tiene 'weight' ni atributos viales.")
        else:
            raise InvalidInstanceError(f"Arista #{i} con formato no reconocido: {e!r}.")

    default_source = None
    if data.get("source") is not None:
        default_source = _as_node_id(data["source"], "Campo 'source'")

    return build_instance(
        edges,
        undirected=not directed,
        name=str(data.get("name", name)),
        names=names,
        default_source=default_source,
        declared_nodes=declared,
        metric=metric if road_based else str(data.get("metric", "weight")),
        coords=coords,
        metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
    )


def parse_instance_json(data: Any, metric: str = "time") -> GraphInstance:
    """Carga y valida un objeto JSON en memoria, sin archivos temporales."""
    if metric not in ("time", "distance"):
        raise InvalidInstanceError(f"Métrica no soportada: {metric!r}.")
    instance = _instance_from_json(data, metric, "instancia_web")
    validate_graph(instance.nodes, instance.adj, instance.default_source)
    for node, point in instance.coords.items():
        if not all(math.isfinite(coordinate) for coordinate in point):
            raise InvalidInstanceError(f"Coordenadas no finitas del nodo {node!r}.")
    return instance


def load_instance(path: str, metric: str = "time") -> GraphInstance:
    """Carga una instancia desde .json, .txt o .csv. metric aplica a redes viales."""
    p = Path(path)
    if not p.exists():
        raise InvalidInstanceError(f"No existe el archivo de instancia: {path}")
    if p.is_dir():
        raise InvalidInstanceError(f"La ruta indicada es un directorio, no un archivo: {path}")
    if metric not in ("time", "distance"):
        raise InvalidInstanceError(f"Métrica no soportada: {metric!r} (use 'time' o 'distance').")
    suffix = p.suffix.lower()
    try:
        text = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidInstanceError(f"El archivo {path} no es texto UTF-8 válido.") from None
    if suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidInstanceError(f"JSON mal formado en {p.name} (línea {exc.lineno}, columna {exc.colno}): {exc.msg}.") from None
        return _instance_from_json(data, metric, p.stem)
    if suffix in (".txt", ".csv", ".edges", ""):
        return parse_edge_list(text, name=p.stem)
    raise InvalidInstanceError(f"Extensión no soportada: {suffix!r} (use .json, .txt o .csv).")


def resolve_source(instance: GraphInstance, source: Optional[str]) -> Hashable:
    """Elige el origen: el indicado, el declarado en la instancia o el primer vértice.

    Los identificadores leídos de texto son str; si la instancia usa enteros
    (JSON con ids numéricos) se intenta la conversión.
    """
    if source is None:
        return instance.default_source if instance.default_source is not None else instance.nodes[0]
    if source in instance.adj:
        return source
    for n in instance.nodes:
        if str(n) == str(source):
            return n
    raise InvalidInstanceError(f"El vértice origen {source!r} no existe en el grafo '{instance.name}'.")
