"""API de demostración: adaptador HTTP del núcleo, sin alterar resultados históricos."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
import math
import os
from pathlib import Path
import threading
from typing import Any, Iterable, Literal
import time

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.algorithms.a_star import a_star_solver
from src.algorithms.dijkstra import dijkstra_solver
from src.benchmarks.applied_analysis import nearest_node
from src.generators.instance_generator import benchmark_network, grid_network, random_road_network
from src.io.graph_io import GraphInstance, InvalidInstanceError, parse_edge_list, parse_instance_json, validate_graph
from src.io.osm_loader import snapshot_to_instance
from src.models.cusco_network import COORDS_CUSCO, NODES_CUSCO, load_cusco_instance
from src.services.traffic import TomTomTrafficClient, calculate_traffic_multiplier, get_traffic_by_schedule
from src.services.provider_keys import provider_key
from src.services.weather import (CUSCO_LATITUDE, CUSCO_LONGITUDE, OpenMeteoClient, OpenWeatherMapClient,
                                  WeatherObservation, WeatherServiceError,
                                  load_snapshot as load_weather_snapshot,
                                  weather_contributions, weather_multiplier)
from src.utils.cost_model import CuscoCostModel, RoadSegment
from src.utils.measurement import summarize_samples

DATA = Path(__file__).resolve().parent / "data" / "processed"
OSM = DATA / "cusco_osm_drive.json"
URBAN = DATA / "cusco_urbano_drive.json"
BENCHMARK = DATA / "benchmark_results.json"
PILOT = DATA / "pilot_benchmark_results.json"
MEMORY_BENCHMARK = DATA / "memory_benchmark_results.json"
WEATHER = DATA / "weather_cusco.json"
MAX_NODES, MAX_EDGES = 5000, 30000
MAX_PAYLOAD_BYTES = 2_000_000
MAX_REQUEST_BODY_BYTES = 2_200_000
DISPLAY_MAX_EDGES = 3000
DISPLAY_MAX_NODES = 1200
GENERATOR_NODES_MIN, GENERATOR_NODES_MAX = 2, 500
GENERATOR_GRID_MIN, GENERATOR_GRID_MAX = 1, 30
EXPERIMENT_SIZES_MAX_COUNT = 4
EXPERIMENT_SIZE_MIN, EXPERIMENT_SIZE_MAX = 5, 200
EXPERIMENT_RUNS_MIN, EXPERIMENT_RUNS_MAX = 2, 10
SEED_MIN, SEED_MAX = 0, 2_147_483_647
QUEUES = ("binary_heap", "4ary_heap", "fibonacci_heap")


def _read_api_version(fallback: str = "1.5.0") -> str:
    try:
        value = (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
        return value or fallback
    except (OSError, UnicodeError):
        return fallback


def _parse_cors_origins(raw: str) -> list[str]:
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip().rstrip("/")]


def _lima_tz():
    try:
        return ZoneInfo("America/Lima")
    except (ZoneInfoNotFoundError, KeyError, OSError):
        return timezone(timedelta(hours=-5))


API_VERSION = _read_api_version()
DATA_VERSION = "2026-10-28"
DOCS_VERSION = "2026-11-06"
GENERATOR_VERSION = "1.0.0"
WEB_DIST = Path(os.environ.get(
    "RUTAS_WEB_DIST", Path(__file__).resolve().parent.parent / "web" / "dist"
)).resolve()
_SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"same-origin"),
)


class _SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {name.lower() for name, _value in headers}
                for name, value in _SECURITY_HEADERS:
                    if name not in existing:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class _BodySizeLimitMiddleware:
    def __init__(self, app, max_bytes: int = MAX_REQUEST_BODY_BYTES):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        content_length_raw = headers.get(b"content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw.decode("ascii").strip())
            except (UnicodeDecodeError, ValueError):
                response = JSONResponse(status_code=400, content={"detail": "Encabezado Content-Length inválido."})
                await response(scope, receive, send)
                return
            if content_length < 0:
                response = JSONResponse(status_code=400, content={"detail": "Encabezado Content-Length inválido."})
                await response(scope, receive, send)
                return
            if content_length > self.max_bytes:
                response = JSONResponse(
                    status_code=413,
                    content={"detail": f"El cuerpo de la solicitud supera el límite de {self.max_bytes} bytes."},
                )
                await response(scope, receive, send)
                return
        method = scope.get("method", "GET").upper()
        has_chunked = b"chunked" in headers.get(b"transfer-encoding", b"").lower()
        if method in ("GET", "HEAD", "OPTIONS") and content_length_raw is None and not has_chunked:
            await self.app(scope, receive, send)
            return
        chunks: list[bytes] = []
        total = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > self.max_bytes:
                response = JSONResponse(
                    status_code=413,
                    content={"detail": f"El cuerpo de la solicitud supera el límite de {self.max_bytes} bytes."},
                )
                await response(scope, receive, send)
                return
            if chunk:
                chunks.append(chunk)
            more_body = message.get("more_body", False)
        body = b"".join(chunks)
        sent = False

        async def replay_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


app = FastAPI(title="Rutas mínimas en Cusco", version=API_VERSION)
app.add_middleware(_BodySizeLimitMiddleware, max_bytes=MAX_REQUEST_BODY_BYTES)
app.add_middleware(_SecurityHeadersMiddleware)
_cors_origins = _parse_cors_origins(os.environ.get("RUTAS_CORS_ORIGINS", ""))
if _cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=_cors_origins, allow_methods=["*"], allow_headers=["*"])

_CACHE_LOCK = threading.Lock()
_MAX_OSM_CACHE_ENTRIES = 8
_MAX_JSON_CACHE_ENTRIES = 16
_OSM_SNAPSHOT_CACHE: OrderedDict[tuple[str, int, int, str], GraphInstance] = OrderedDict()
_JSON_CACHE: OrderedDict[tuple[str, int, int], Any] = OrderedDict()
_WEATHER_CACHE_LOCK = threading.Lock()
WEATHER_CACHE_TTL_SEC = 300.0
_MAX_WEATHER_CACHE_ENTRIES = 64
_WEATHER_CACHE: OrderedDict[tuple[Any, ...], tuple[float, WeatherObservation]] = OrderedDict()
_EXPERIMENT_SEMAPHORE = threading.BoundedSemaphore(2)


def _fetch_weather_with_cache(
    provider: Literal["open-meteo", "openweathermap"],
    lat: float,
    lon: float,
    caller_key: str | None = None,
) -> WeatherObservation:
    trimmed_caller_key = (caller_key or "").strip()
    use_cache = provider == "open-meteo" or not trimmed_caller_key
    key_for_owm = ""
    if provider == "openweathermap":
        key_for_owm = trimmed_caller_key or provider_key("openweathermap")
        if not key_for_owm:
            raise InvalidInstanceError("OpenWeatherMap requiere clave para esta consulta.")
    fetch_fn = OpenMeteoClient.fetch_current if provider == "open-meteo" else OpenWeatherMapClient.fetch_current
    cache_key: tuple[Any, ...] | None = None
    if use_cache:
        key_scope = hashlib.sha256(key_for_owm.encode("utf-8")).hexdigest()[:16] if key_for_owm else ""
        cache_key = (provider, round(lat, 4), round(lon, 4), fetch_fn, key_scope)
        now = time.monotonic()
        with _WEATHER_CACHE_LOCK:
            entry = _WEATHER_CACHE.get(cache_key)
            if entry is not None:
                expires_at, cached_obs = entry
                if now < expires_at:
                    _WEATHER_CACHE.move_to_end(cache_key)
                    return replace(cached_obs, cached=True)
                _WEATHER_CACHE.pop(cache_key, None)

    if provider == "openweathermap":
        with OpenWeatherMapClient(api_key=key_for_owm) as client:
            obs = client.fetch_current(lat, lon)
    else:
        with OpenMeteoClient() as client:
            obs = client.fetch_current(lat, lon)

    if use_cache and cache_key is not None:
        with _WEATHER_CACHE_LOCK:
            _WEATHER_CACHE[cache_key] = (time.monotonic() + WEATHER_CACHE_TTL_SEC, obs)
            _WEATHER_CACHE.move_to_end(cache_key)
            while len(_WEATHER_CACHE) > _MAX_WEATHER_CACHE_ENTRIES:
                _WEATHER_CACHE.popitem(last=False)
    return obs


def _lru_get(cache: dict, key: Any) -> Any:
    value = cache.get(key)
    if value is not None and isinstance(cache, OrderedDict):
        cache.move_to_end(key)
    return value


def _lru_set(cache: dict, key: Any, value: Any, max_entries: int) -> None:
    cache[key] = value
    if isinstance(cache, OrderedDict):
        cache.move_to_end(key)
        while len(cache) > max_entries:
            cache.popitem(last=False)
    else:
        while len(cache) > max_entries:
            cache.pop(next(iter(cache)))


def _load_cached_json(path: Path) -> Any:
    resolved = path.resolve()
    stat = resolved.stat()
    key = (str(resolved), stat.st_mtime_ns, stat.st_size)
    with _CACHE_LOCK:
        cached = _lru_get(_JSON_CACHE, key)
        if cached is not None:
            return cached
    payload = json.loads(resolved.read_text(encoding="utf-8"))
    with _CACHE_LOCK:
        _lru_set(_JSON_CACHE, key, payload, _MAX_JSON_CACHE_ENTRIES)
    return payload


def _load_cached_osm_snapshot(path: Path, metric: str) -> GraphInstance:
    resolved = path.resolve()
    stat = resolved.stat()
    key = (str(resolved), stat.st_mtime_ns, stat.st_size, metric)
    with _CACHE_LOCK:
        cached = _lru_get(_OSM_SNAPSHOT_CACHE, key)
        if cached is not None:
            return cached
    try:
        payload = _load_cached_json(resolved)
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidInstanceError(f"No se pudo leer el snapshot OSM: {resolved}.") from exc
    instance = snapshot_to_instance(payload, metric=metric)
    with _CACHE_LOCK:
        _lru_set(_OSM_SNAPSHOT_CACHE, key, instance, _MAX_OSM_CACHE_ENTRIES)
    return instance


def _urban_available() -> bool:
    if not URBAN.exists():
        return False
    try:
        inst = _load_cached_osm_snapshot(URBAN, metric="time")
        return (inst.metadata.get("coverage_reviewed") is True
                and inst.metadata.get("coordinate_kind") == "lon_lat_wgs84"
                and bool(inst.metadata.get("place_query"))
                and inst.num_nodes >= 10 and inst.num_edges >= 10
                and inst.num_nodes <= MAX_NODES and inst.num_edges <= MAX_EDGES
                and all(math.isfinite(x) and math.isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90
                        for x, y in inst.coords.values()))
    except (InvalidInstanceError, ValueError, TypeError, KeyError, OSError):
        return False


def _safe_error_detail(exc: Exception, secrets: Iterable[str] = ()) -> str:
    detail = str(exc)
    for secret in secrets:
        token = (secret or "").strip()
        if token and token in detail:
            detail = detail.replace(token, "[REDACTED]")
    return detail


def _known_secrets(*extra: str | None) -> tuple[str, ...]:
    values = [item.strip() for item in extra if item and item.strip()]
    for name in ("openweathermap", "tomtom"):
        key = provider_key(name)
        if key:
            values.append(key)
    return tuple(dict.fromkeys(values))


class InstanceSpec(BaseModel):
    kind: Literal["example", "center", "urban", "custom", "text", "generated"] = "center"
    data: dict[str, Any] | None = None
    text: str | None = None
    generator: Literal["random", "grid", "sparse", "dense"] = "random"
    nodes: int = Field(default=30, ge=GENERATOR_NODES_MIN, le=GENERATOR_NODES_MAX)
    seed: int = Field(default=42, ge=SEED_MIN, le=SEED_MAX)
    rows: int = Field(default=5, ge=GENERATOR_GRID_MIN, le=GENERATOR_GRID_MAX)
    cols: int = Field(default=5, ge=GENERATOR_GRID_MIN, le=GENERATOR_GRID_MAX)


class Point(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class SessionWeather(BaseModel):
    observed_at: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=120)
    timezone: str = Field(min_length=1, max_length=60)
    grid_point: Point
    temperature_c: float = Field(ge=-100, le=65, allow_inf_nan=False)
    precipitation_mm: float = Field(ge=0, le=1000, allow_inf_nan=False)
    visibility_m: float = Field(ge=0, le=100000, allow_inf_nan=False)
    wind_gusts_kmh: float = Field(ge=0, le=400, allow_inf_nan=False)
    relative_humidity_pct: float = Field(ge=0, le=100, allow_inf_nan=False)
    weather_code: int = 0
    weather_description: str = Field(default="", max_length=120)
    surface_pressure_hpa: float | None = Field(default=None, ge=0, le=2000, allow_inf_nan=False)


class Scenario(BaseModel):
    weather: Literal["none", "historical", "snapshot", "live", "saved"] = "none"
    weather_provider: Literal["open-meteo", "openweathermap"] = "open-meteo"
    weather_key: str | None = Field(default=None, max_length=200)
    weather_observation: SessionWeather | None = None
    weather_request_point: Point | None = None
    traffic_hour: float | None = Field(default=None, ge=0, lt=24, allow_inf_nan=False)
    traffic_mode: Literal["simulated", "current"] | None = None
    traffic_live: bool = False
    traffic_live_key: str | None = Field(default=None, max_length=200)


class RouteRequest(BaseModel):
    instance: InstanceSpec
    metric: Literal["time", "distance"] = "time"
    source: str | int | None = None
    target: str | int | None = None
    source_point: Point | None = None
    target_point: Point | None = None
    algorithm: Literal["dijkstra", "astar"] = "dijkstra"
    queue: Literal["binary_heap", "4ary_heap", "fibonacci_heap"] = "binary_heap"
    compare: bool = True
    scenario: Scenario = Field(default_factory=Scenario)


class ExperimentRequest(BaseModel):
    profile: Literal["sparse", "dense"] = "sparse"
    sizes: list[int] = Field(default_factory=lambda: [30, 60, 100], min_length=1, max_length=EXPERIMENT_SIZES_MAX_COUNT)
    seed: int = Field(default=42, ge=SEED_MIN, le=SEED_MAX)
    runs: int = Field(default=5, ge=EXPERIMENT_RUNS_MIN, le=EXPERIMENT_RUNS_MAX)

    @field_validator("sizes")
    @classmethod
    def _validate_sizes(cls, values: list[int]) -> list[int]:
        if len(set(values)) != len(values) or any(n < EXPERIMENT_SIZE_MIN or n > EXPERIMENT_SIZE_MAX for n in values):
            raise ValueError(f"Use hasta {EXPERIMENT_SIZES_MAX_COUNT} tamaños distintos entre {EXPERIMENT_SIZE_MIN} y {EXPERIMENT_SIZE_MAX}.")
        return values


class ConditionRequest(BaseModel):
    point: Point = Field(default_factory=lambda: Point(lat=-13.5165, lon=-71.9788))
    provider: Literal["open-meteo", "openweathermap", "tomtom"] = "open-meteo"
    key: str | None = Field(default=None, max_length=200)


class HealthResponse(BaseModel):
    ok: bool


class VersionResponse(BaseModel):
    name: str
    version: str
    api_version: str
    data_version: str
    docs_version: str
    generator_version: str
    web_build: bool


class CatalogNetworkItem(BaseModel):
    kind: Literal["center", "urban"]
    label: str
    available: bool


class ProviderKeysAvailability(BaseModel):
    openweathermap: bool
    tomtom: bool


class ApiLimits(BaseModel):
    max_nodes: int
    max_edges: int
    max_payload_bytes: int
    display_max_nodes: int
    display_max_edges: int
    generator_nodes_min: int
    generator_nodes_max: int
    generator_grid_min: int
    generator_grid_max: int
    experiment_sizes_max_count: int
    experiment_size_min: int
    experiment_size_max: int
    experiment_runs_min: int
    experiment_runs_max: int
    seed_min: int
    seed_max: int


class CatalogResponse(BaseModel):
    networks: list[CatalogNetworkItem]
    queues: list[Literal["binary_heap", "4ary_heap", "fibonacci_heap"]]
    example: str
    provider_keys: ProviderKeysAvailability
    limits: ApiLimits


class InstanceValidateResponse(BaseModel):
    valid: bool
    name: str
    nodes: int
    edges: int
    ids: list[str | int]
    coords: dict[str, tuple[float, float]]
    metric: str
    geographic: bool
    display_edges: list[tuple[str | int, str | int, float | int]]
    display_limited: bool
    labels: dict[str, str] | None = None


class InstanceExportResponse(BaseModel):
    format: Literal["rutas-cusco-instance-v1"] = "rutas-cusco-instance-v1"
    api_version: str
    generator_version: str
    nodes: int
    edges: int
    metric: str
    instance: dict[str, Any]


class RouteSnap(BaseModel):
    requested: Point
    node: str | int
    snapped: Point
    offset_m_approx: float


class RouteEdgeDetail(BaseModel):
    from_node: str | int = Field(alias="from")
    to: str | int
    cost: float
    length_m: float | None = None
    time_sec: float | None = None
    street: str | None = None

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)


class RouteRowModel(BaseModel):
    algorithm: Literal["dijkstra", "astar"]
    queue: Literal["binary_heap", "4ary_heap", "fibonacci_heap"]
    cost: float | None = None
    path: list[str | int]
    edges: list[RouteEdgeDetail]
    length_m: float | None = None
    time_sec: float | None = None
    path_geometry: list[list[float]]
    expanded: int
    relaxations: int
    decrease_key: int
    elapsed_ms_single_run: float


class RouteCounts(BaseModel):
    nodes: int
    edges: int


class RouteScenarioModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    kind: str
    factor: float


class RouteSolveResponse(BaseModel):
    network: str
    coverage: Literal["example", "center", "urban", "custom", "text", "generated"]
    counts: RouteCounts
    metric: Literal["time", "distance"]
    unit: Literal["peso", "s", "m"]
    source: str | int
    target: str | int
    source_snap: RouteSnap | None = None
    target_snap: RouteSnap | None = None
    result: RouteRowModel
    comparisons: list[RouteRowModel]
    path_coords: list[tuple[float, float]]
    scenario: RouteScenarioModel
    geometry_quality: Literal["road_polyline", "node_chords_only", "abstract"]
    warning: str | None = None


class BenchmarkRowModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    nodes: int
    edges: int
    median_us: float
    q1_us: float
    q3_us: float
    sample_count: int | None = None
    instance_seeds: list[int] | None = None


class BenchmarkSeries(BaseModel):
    model_config = ConfigDict(extra="allow")

    scales: list[int]
    data: dict[Literal["binary_heap", "4ary_heap", "fibonacci_heap"], list[BenchmarkRowModel]]


class BenchmarkResponse(BaseModel):
    generated_at_utc: str | None = None
    protocol: dict[str, Any]
    environment: dict[str, Any] | None = None
    profile: Literal["sparse", "dense"]
    results: BenchmarkSeries


class PilotResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: int | None = None
    generated_at_utc: str
    protocol: dict[str, Any]
    environment: dict[str, Any] | None = None
    profiles: dict[Literal["sparse", "dense"], BenchmarkSeries]


class MemoryQueueMetricsModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    solver_peak_kib_median: float
    solver_bytes_per_node: float
    solver_ratio_vs_binary: float
    structure_peak_kib_median: float
    structure_bytes_per_node: float
    structure_ratio_vs_binary: float


class MemoryRowModel(MemoryQueueMetricsModel):
    nodes: int
    edges: float


class MemorySeriesModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    scales: list[int]
    data: dict[Literal["binary_heap", "4ary_heap", "fibonacci_heap"], list[MemoryRowModel]]


class MemoryOsmCenterModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    nodes: int
    edges: int
    queues: dict[Literal["binary_heap", "4ary_heap", "fibonacci_heap"], MemoryQueueMetricsModel]


class MemorySummaryItemModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    label: str
    median_structure_bytes_per_node: float
    median_structure_ratio_vs_binary: float
    median_solver_ratio_vs_binary: float


class MemoryBenchmarkResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_version: int | None = None
    kind: str | None = None
    generated_at_utc: str
    protocol: dict[str, Any]
    environment: dict[str, Any] | None = None
    profiles: dict[Literal["sparse", "dense"], MemorySeriesModel]
    osm_center: MemoryOsmCenterModel | None = None
    summary: dict[Literal["binary_heap", "4ary_heap", "fibonacci_heap"], MemorySummaryItemModel]


class ExperimentRowModel(BaseModel):
    nodes: int
    edges: int
    queue: Literal["binary_heap", "4ary_heap", "fibonacci_heap"]
    median_us: float
    q1_us: float
    q3_us: float
    samples_us: list[float]
    instance_seeds: list[int]


class ExperimentProtocol(BaseModel):
    runs_per_instance: int
    instances_per_size: int
    warmup: int
    clock: str
    gc: str
    timing_scope: str


class ExperimentResponse(BaseModel):
    kind: Literal["session_experiment_not_canonical"]
    profile: Literal["sparse", "dense"]
    generated_at_utc: str
    protocol: ExperimentProtocol
    rows: list[ExperimentRowModel]


class WeatherObservationModel(BaseModel):
    temperature_c: float
    relative_humidity_pct: float
    precipitation_mm: float
    visibility_m: float
    wind_gusts_kmh: float
    observed_at: str
    timezone: str
    grid_point: Point
    source: str
    weather_code: int
    weather_description: str
    surface_pressure_hpa: float | None = None


class TrafficFlowModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    current_speed_kmh: float
    free_flow_speed_kmh: float
    multiplier: float
    confidence: float | None = None
    road_closure: bool | None = None


class ConditionsResponse(BaseModel):
    kind: Literal["point_traffic_not_network", "model_weather_not_station"]
    requested: Point
    fetched_at_utc: str
    cached: bool = False
    multiplier: float | None = None
    contributions: dict[str, float] | None = None
    observation: WeatherObservationModel | None = None
    flow: TrafficFlowModel | None = None


def _api_limits() -> ApiLimits:
    return ApiLimits(
        max_nodes=MAX_NODES,
        max_edges=MAX_EDGES,
        max_payload_bytes=MAX_PAYLOAD_BYTES,
        display_max_nodes=DISPLAY_MAX_NODES,
        display_max_edges=DISPLAY_MAX_EDGES,
        generator_nodes_min=GENERATOR_NODES_MIN,
        generator_nodes_max=GENERATOR_NODES_MAX,
        generator_grid_min=GENERATOR_GRID_MIN,
        generator_grid_max=GENERATOR_GRID_MAX,
        experiment_sizes_max_count=EXPERIMENT_SIZES_MAX_COUNT,
        experiment_size_min=EXPERIMENT_SIZE_MIN,
        experiment_size_max=EXPERIMENT_SIZE_MAX,
        experiment_runs_min=EXPERIMENT_RUNS_MIN,
        experiment_runs_max=EXPERIMENT_RUNS_MAX,
        seed_min=SEED_MIN,
        seed_max=SEED_MAX,
    )


def _problem(exc: Exception, secrets: Iterable[str] = ()) -> HTTPException:
    return HTTPException(status_code=422, detail=_safe_error_detail(exc, secrets))


def _instance(spec: InstanceSpec, metric: str) -> GraphInstance:
    if spec.kind == "example":
        instance = load_cusco_instance(metric)
    elif spec.kind in ("center", "urban"):
        path = OSM if spec.kind == "center" else URBAN
        if not path.exists() or (spec.kind == "urban" and not _urban_available()):
            raise InvalidInstanceError("La red solicitada no está disponible o sus límites aún no fueron revisados. Use la cobertura del centro.")
        instance = _load_cached_osm_snapshot(path, metric=metric)
    elif spec.kind == "custom":
        if spec.data is None or len(json.dumps(spec.data, ensure_ascii=False).encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise InvalidInstanceError("Envíe una instancia JSON de hasta 2 MB.")
        raw_nodes, raw_edges = spec.data.get("nodes"), spec.data.get("edges")
        if isinstance(raw_nodes, list) and len(raw_nodes) > MAX_NODES:
            raise InvalidInstanceError("Máximo 5000 nodos por instancia.")
        if isinstance(raw_edges, list) and len(raw_edges) > MAX_EDGES:
            raise InvalidInstanceError("Máximo 30000 aristas por instancia.")
        instance = parse_instance_json(spec.data, metric)
        if not raw_edges or not all(isinstance(edge, dict) and "length_m" in edge for edge in raw_edges):
            instance.metric = "weight"
    elif spec.kind == "text":
        if not spec.text or len(spec.text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise InvalidInstanceError("Envíe una lista de aristas de hasta 2 MB.")
        if spec.text.count("\n") > MAX_EDGES + MAX_NODES:
            raise InvalidInstanceError("La lista supera el límite de líneas de la interfaz.")
        lines = spec.text.splitlines()
        for index, line in enumerate(lines):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            fields = [part.strip().lower() for part in line.replace(",", " ").split()]
            if fields in (["origin", "destination", "weight"], ["origen", "destino", "peso"],
                          ["from", "to", "weight"], ["u", "v", "w"]):
                lines.pop(index)
            break
        instance = parse_edge_list("\n".join(lines))
    else:
        if spec.generator == "grid":
            instance = grid_network(spec.rows, spec.cols, weight_mode="random", seed=spec.seed)
        elif spec.generator in ("sparse", "dense"):
            instance = benchmark_network(spec.nodes, spec.generator, spec.seed)
        else:
            instance = random_road_network(spec.nodes, seed=spec.seed)
    if instance.num_nodes > MAX_NODES or instance.num_edges > MAX_EDGES:
        raise InvalidInstanceError("Instancia demasiado grande para la interfaz; máximo 5000 nodos y 30000 aristas.")
    validate_graph(instance.nodes, instance.adj, instance.default_source)
    return instance


def _resolve_node(instance: GraphInstance, identifier: str | int | None, point: Point | None):
    if point is not None:
        if instance.metadata.get("coordinate_kind") != "lon_lat_wgs84":
            raise InvalidInstanceError("Las coordenadas geográficas requieren una red OSM georreferenciada.")
        if instance.metadata.get("radius_m") is not None:
            center_lat = float(instance.metadata.get("center_lat", -13.5165))
            center_lon = float(instance.metadata.get("center_lon", -71.9788))
            radius = float(instance.metadata["radius_m"])
            span_m = math.hypot((point.lon - center_lon) * 108_000, (point.lat - center_lat) * 111_000)
            if span_m > radius + 600:
                raise InvalidInstanceError("El punto está fuera de la cobertura aproximada de esta red.")
        node = nearest_node(instance, point.lon, point.lat)
        coords = instance.coords[node]
        offset = math.hypot((point.lon - coords[0]) * 108_000, (point.lat - coords[1]) * 111_000)
        if offset > 250:
            raise InvalidInstanceError(f"No hay nodo vial cercano: el más próximo está a {offset:.0f} m.")
        return node, {"requested": point.model_dump(), "node": node,
                      "snapped": {"lon": coords[0], "lat": coords[1]}, "offset_m_approx": round(offset, 1)}
    if identifier is None:
        raise InvalidInstanceError("Seleccione nodo o coordenadas para origen y destino.")
    if identifier in instance.adj:
        return identifier, None
    matches = [node for node in instance.nodes if str(node) == str(identifier)]
    if len(matches) != 1:
        raise InvalidInstanceError(f"El nodo {identifier!r} no existe o es ambiguo.")
    return matches[0], None


def _records(spec: InstanceSpec) -> list[dict[str, Any]]:
    if spec.kind in ("center", "urban"):
        path = OSM if spec.kind == "center" else URBAN
        return _load_cached_json(path)["edges"]
    if spec.kind == "custom" and spec.data is not None:
        records = []
        for item in spec.data.get("edges", []):
            if not isinstance(item, dict):
                continue
            record = dict(item)
            record["origin"] = item.get("origin", item.get("u", item.get("from")))
            record["destination"] = item.get("destination", item.get("v", item.get("to")))
            if "length_m" in record and "travel_time_sec" not in record:
                try:
                    segment = RoadSegment(record["origin"], record["destination"], float(record["length_m"]),
                                          record.get("street_type", "calle_centro"), float(record.get("gradient_pct", 0.0)),
                                          record.get("street_name", ""))
                    record["travel_time_sec"] = CuscoCostModel.calculate_cost(segment, metric="time")
                except (ValueError, TypeError, KeyError, ZeroDivisionError):
                    pass
            records.append(record)
            if spec.data.get("directed") is False:
                records.append({**record, "origin": record["destination"], "destination": record["origin"]})
        return records
    if spec.kind == "example":
        return _load_cached_json(Path(__file__).resolve().parent / "data" / "instances" / "cusco_centro.json")["edges"]
    return []


def _route_edges(path: list[Any], records: list[dict[str, Any]], metric: str,
                 adj: dict, factor: float) -> tuple[list[dict[str, Any]], float | None, float | None, list[list[float]]]:
    if len(path) == 1:
        has_physical = any("length_m" in record for record in records)
        return [], 0.0 if has_physical else None, 0.0 if has_physical else None, []
    pairs = {(u, v) for u, v in zip(path, path[1:])}
    selected = {}
    cost_field = "travel_time_sec" if metric == "time" else "length_m"
    for edge in records:
        u, v = edge.get("origin"), edge.get("destination")
        if (u, v) not in pairs:
            continue
        try:
            cost = float(edge[cost_field])
        except (KeyError, ValueError, TypeError):
            continue
        if not math.isfinite(cost):
            continue
        if (u, v) not in selected or cost < selected[(u, v)][0]:
            selected[(u, v)] = (cost, edge)
    segments = []
    length, time_s = 0.0, 0.0
    has_length, has_time = True, True
    polyline: list[list[float]] = []
    has_geometry = True
    for u, v in zip(path, path[1:]):
        weight = min(w for neighbor, w in adj[u] if neighbor == v)
        record = selected.get((u, v), (0, {}))[1]
        shape = record.get("geometry_lonlat")
        if isinstance(shape, list) and len(shape) >= 2:
            if polyline:
                first, last = shape[0], shape[-1]
                if math.dist(polyline[-1], last) < math.dist(polyline[-1], first):
                    shape = list(reversed(shape))
                polyline.extend(shape[1:])
            else:
                polyline.extend(shape)
        else:
            has_geometry = False
        distance = None
        try:
            distance = float(record["length_m"])
            has_length &= math.isfinite(distance) and distance >= 0
            length += distance
        except (KeyError, TypeError, ValueError):
            has_length = False
        seconds = None
        try:
            seconds = float(record["travel_time_sec"]) * factor
            has_time &= math.isfinite(seconds) and seconds >= 0
            time_s += seconds
        except (KeyError, TypeError, ValueError):
            has_time = False
        segments.append({"from": u, "to": v, "cost": weight * factor,
                         "length_m": distance if distance is not None and math.isfinite(distance) and distance >= 0 else None,
                         "time_sec": seconds if seconds is not None and math.isfinite(seconds) and seconds >= 0 else None,
                         "street": record.get("street_name") or None})
    return (segments, round(length, 3) if has_length and segments else None,
            round(time_s, 3) if has_time and segments else None, polyline if has_geometry else [])


def _scenario(value: Scenario, metric: str, source_point: Point | None) -> tuple[float, dict[str, Any]]:
    if metric != "time":
        if value.weather != "none" or value.traffic_hour is not None or value.traffic_mode is not None or value.traffic_live or value.traffic_live_key:
            raise InvalidInstanceError("Clima y horario solo afectan la métrica tiempo.")
        return 1.0, {"kind": "nominal"}
    factor = 1.0
    detail: dict[str, Any] = {"kind": "nominal"}
    if value.weather != "none":
        requested: Point | None = None
        if value.weather in ("live", "saved") and value.weather_observation is not None:
            reading = value.weather_observation
            effective_point = source_point or Point(lat=CUSCO_LATITUDE, lon=CUSCO_LONGITUDE)
            if not value.weather_request_point or (
                abs(effective_point.lat - value.weather_request_point.lat) > 0.00001 or
                abs(effective_point.lon - value.weather_request_point.lon) > 0.00001
            ):
                raise InvalidInstanceError("La lectura meteorológica no corresponde al origen actual. Actualícela.")
            requested = value.weather_request_point
            obs = WeatherObservation(observed_at=reading.observed_at,
                latitude=reading.grid_point.lat, longitude=reading.grid_point.lon,
                temperature_c=reading.temperature_c, precipitation_mm=reading.precipitation_mm,
                visibility_m=reading.visibility_m, wind_speed_kmh=0,
                wind_gusts_kmh=reading.wind_gusts_kmh, weather_code=reading.weather_code,
                relative_humidity_pct=reading.relative_humidity_pct,
                surface_pressure_hpa=reading.surface_pressure_hpa,
                weather_description=reading.weather_description,
                source=f"Lectura aportada por el navegador ({reading.source})", cached=True)
            timezone_label = reading.timezone
        elif value.weather == "saved":
            raise InvalidInstanceError("No hay una lectura local válida para aplicar.")
        elif value.weather == "historical":
            payload = _load_cached_json(DATA / "applied_results.json")
            obs = WeatherObservation.from_dict(payload["weather_sensitivity"]["observation"], cached=True)
            requested = Point(lat=CUSCO_LATITUDE, lon=CUSCO_LONGITUDE)
        elif value.weather == "snapshot":
            if not WEATHER.exists():
                raise InvalidInstanceError("No existe el snapshot climático local.")
            obs = load_weather_snapshot(WEATHER)
        else:
            coords = source_point or Point(lat=CUSCO_LATITUDE, lon=CUSCO_LONGITUDE)
            requested = coords
            obs = _fetch_weather_with_cache(value.weather_provider, coords.lat, coords.lon, value.weather_key)
        if value.weather not in ("live", "saved") or value.weather_observation is None:
            timezone_label = "America/Lima" if "Open-Meteo" in obs.source else "UTC"
        weather_factor = weather_multiplier(obs)
        factor *= weather_factor
        detail = {"kind": "uniform_scenario", "weather_source": obs.source,
                  "weather_factor": weather_factor,
                  "weather_session_supplied": value.weather in ("live", "saved") and value.weather_observation is not None,
                  "weather_observed_at": obs.observed_at,
                  "weather_timezone": timezone_label,
                  "weather_cached": obs.cached,
                  "weather_contributions": weather_contributions(obs),
                  "weather_reading": {"temperature_c": obs.temperature_c,
                                      "relative_humidity_pct": obs.relative_humidity_pct,
                                      "precipitation_mm": obs.precipitation_mm,
                                      "visibility_m": obs.visibility_m,
                                      "wind_gusts_kmh": obs.wind_gusts_kmh,
                                      "weather_code": obs.weather_code,
                                      "surface_pressure_hpa": obs.surface_pressure_hpa},
                  "requested_point": requested.model_dump() if requested else None,
                  "weather_grid_point": {"lat": obs.latitude, "lon": obs.longitude}}
    if value.traffic_mode == "current":
        if value.traffic_hour is not None:
            raise InvalidInstanceError("La hora actual se obtiene del servidor; no envíe una hora simulada.")
        now = datetime.now(_lima_tz())
        hour = now.hour + now.minute / 60 + now.second / 3600
        traffic = get_traffic_by_schedule(hour)
        traffic_factor = calculate_traffic_multiplier(traffic)
        detail.update({"traffic_mode": "current", "traffic_observed_at": now.isoformat(),
                       "traffic_hour": round(hour, 4), "traffic_source": "Horario supuesto a la hora actual de Cusco",
                       "traffic_level": traffic.level, "traffic_description": traffic.description})
        if value.traffic_live or value.traffic_live_key:
            if source_point is None:
                raise InvalidInstanceError("TomTom requiere un origen geográfico para la lectura puntual.")
            key = (value.traffic_live_key or "").strip() or provider_key("tomtom")
            if not key:
                raise InvalidInstanceError("TomTom requiere una clave configurada para esta consulta.")
            with TomTomTrafficClient(api_key=key) as client:
                flow = client.fetch_flow(lat=source_point.lat, lon=source_point.lon)
            if flow is None:
                raise InvalidInstanceError("No se obtuvo tráfico puntual de TomTom. Revise la clave y la cobertura, o desactive esa opción.")
            if flow.get("road_closure") is True:
                raise InvalidInstanceError("TomTom indica cierre del segmento cercano. No se puede extrapolar ese cierre a toda la ruta.")
            traffic_factor = flow["multiplier"]
            detail.update({"traffic_source": "TomTom: segmento cercano al origen, no toda la ruta",
                           "traffic_flow": flow, "traffic_flow_fetched_at_utc": datetime.now(timezone.utc).isoformat(),
                           "traffic_point": source_point.model_dump()})
        factor *= traffic_factor
        detail.update({"kind": "uniform_scenario", "traffic_factor": traffic_factor})
    elif value.traffic_hour is not None:
        if value.traffic_live or value.traffic_live_key:
            raise InvalidInstanceError("TomTom solo se consulta en el modo de hora actual.")
        traffic = get_traffic_by_schedule(value.traffic_hour)
        traffic_factor = calculate_traffic_multiplier(traffic)
        factor *= traffic_factor
        detail.update({"kind": "uniform_scenario", "traffic_mode": "simulated",
                       "traffic_source": "Horario supuesto, no medido", "traffic_factor": traffic_factor,
                       "traffic_level": traffic.level, "traffic_description": traffic.description,
                       "traffic_hour": value.traffic_hour})
    elif value.traffic_mode == "simulated" or value.traffic_live or value.traffic_live_key:
        raise InvalidInstanceError("Seleccione la hora simulada o el modo de hora actual antes de aplicar tráfico.")
    return round(factor, 4), detail


def _export_instance_payload(spec: InstanceSpec, metric: str, inst: GraphInstance) -> dict[str, Any]:
    if spec.kind == "example":
        raw = _load_cached_json(Path(__file__).resolve().parent / "data" / "instances" / "cusco_centro.json")
        return {
            "name": inst.name,
            "directed": True,
            "metric": metric,
            "source": inst.default_source or "A",
            "nodes": [
                {
                    "id": node,
                    "name": NODES_CUSCO.get(str(node), str(node)),
                    "x": COORDS_CUSCO[str(node)][0],
                    "y": COORDS_CUSCO[str(node)][1],
                }
                if str(node) in COORDS_CUSCO else inst._node_to_dict(node)
                for node in inst.nodes
            ],
            "edges": raw["edges"],
            "metadata": {**inst.metadata, "schema": "cusco_road_v1"},
        }
    if spec.kind in ("center", "urban"):
        path = OSM if spec.kind == "center" else URBAN
        raw = _load_cached_json(path)
        edges = [
            {k: e[k] for k in ("origin", "destination", "length_m", "travel_time_sec", "street_name", "highway", "maxspeed") if k in e}
            for e in raw.get("edges", [])
        ]
        return {
            "name": inst.name,
            "directed": True,
            "metric": metric,
            "nodes": [
                {"id": n["id"], "lon": n["lon"], "lat": n["lat"], **({"name": n["name"]} if "name" in n else {})}
                for n in raw.get("nodes", [])
            ],
            "edges": edges,
            "metadata": {**inst.metadata, "exported_from": spec.kind},
        }
    if spec.kind == "custom" and spec.data is not None:
        raw_edges = spec.data.get("edges")
        if isinstance(raw_edges, list) and raw_edges and all(isinstance(edge, dict) and "length_m" in edge for edge in raw_edges):
            payload: dict[str, Any] = {
                "name": inst.name,
                "directed": bool(spec.data.get("directed", True)),
                "metric": inst.metric,
                "nodes": [inst._node_to_dict(n) for n in inst.nodes],
                "edges": raw_edges,
            }
            if inst.default_source is not None:
                payload["source"] = inst.default_source
            if inst.metadata:
                payload["metadata"] = inst.metadata
            return payload
    payload = inst.to_dict()
    if spec.kind == "generated":
        meta = dict(payload.get("metadata") or {})
        meta.update({
            "generator": spec.generator,
            "generator_version": GENERATOR_VERSION,
            "seed": spec.seed,
            **({"rows": spec.rows, "cols": spec.cols} if spec.generator == "grid" else {"nodes": spec.nodes}),
        })
        payload["metadata"] = meta
    return payload


@app.get("/api/v1/health", response_model=HealthResponse)
def health():
    return {"ok": True}


@app.get("/api/v1/version", response_model=VersionResponse)
def version():
    return {
        "name": "Rutas mínimas en Cusco",
        "version": API_VERSION,
        "api_version": API_VERSION,
        "data_version": DATA_VERSION,
        "docs_version": DOCS_VERSION,
        "generator_version": GENERATOR_VERSION,
        "web_build": (WEB_DIST / "index.html").is_file(),
    }


@app.get("/api/v1/catalog", response_model=CatalogResponse)
def catalog():
    return {
        "networks": [
            {"kind": "center", "label": "Centro, snapshot OSM (radio 1,5 km)", "available": OSM.exists()},
            {"kind": "urban", "label": "Centro ampliado, snapshot OSM (radio 3 km)", "available": _urban_available()},
        ],
        "queues": list(QUEUES),
        "example": "Seis nodos ilustrativos, no vías medidas",
        "provider_keys": {name: bool(provider_key(name)) for name in ("openweathermap", "tomtom")},
        "limits": _api_limits(),
    }


@app.post("/api/v1/instances/validate", response_model=InstanceValidateResponse)
def instance_validate(spec: InstanceSpec, metric: Literal["time", "distance"] = "time"):
    try:
        inst = _instance(spec, metric)
        stride = max(1, math.ceil(inst.num_edges / DISPLAY_MAX_EDGES))
        display_edges = [
            [u, v, int(w) if isinstance(w, (int, float)) and float(w).is_integer() else round(float(w), 2)]
            for index, (u, v, w) in enumerate(
                (u, v, w) for u in inst.nodes for v, w in inst.adj.get(u, [])
            )
            if index % stride == 0
        ]
        return {
            "valid": True,
            "name": inst.name,
            "nodes": inst.num_nodes,
            "edges": inst.num_edges,
            "ids": inst.nodes,
            "coords": {str(k): v for k, v in inst.coords.items()},
            "metric": inst.metric,
            "geographic": spec.kind in ("center", "urban") and inst.metadata.get("coordinate_kind") == "lon_lat_wgs84",
            "display_edges": display_edges[:DISPLAY_MAX_EDGES],
            "display_limited": inst.num_nodes > DISPLAY_MAX_NODES or inst.num_edges > DISPLAY_MAX_EDGES,
            "labels": {str(k): str(v) for k, v in inst.names.items()} if inst.names else None,
        }
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="No se pudo leer el recurso de red solicitado.") from None
    except (InvalidInstanceError, ValueError, KeyError, TypeError) as exc:
        raise _problem(exc) from None


@app.post("/api/v1/instances/export", response_model=InstanceExportResponse)
def instance_export(spec: InstanceSpec, metric: Literal["time", "distance"] = "time"):
    try:
        inst = _instance(spec, metric)
        payload = _export_instance_payload(spec, metric, inst)
        return {
            "format": "rutas-cusco-instance-v1",
            "api_version": API_VERSION,
            "generator_version": GENERATOR_VERSION,
            "nodes": inst.num_nodes,
            "edges": inst.num_edges,
            "metric": inst.metric,
            "instance": payload,
        }
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="No se pudo leer el recurso de red solicitado.") from None
    except (InvalidInstanceError, ValueError, KeyError, TypeError) as exc:
        raise _problem(exc) from None


@app.post("/api/v1/routes/solve", response_model=RouteSolveResponse)
def route_solve(request: RouteRequest):
    secrets = _known_secrets(request.scenario.weather_key, request.scenario.traffic_live_key)
    try:
        inst = _instance(request.instance, request.metric)
        if inst.metric == "weight" and (request.scenario.weather != "none" or request.scenario.traffic_hour is not None
                                        or request.scenario.traffic_mode is not None or request.scenario.traffic_live
                                        or request.scenario.traffic_live_key):
            raise InvalidInstanceError("Los escenarios meteorológicos solo se aplican a instancias con tiempos viales.")
        if (request.scenario.traffic_live or request.scenario.traffic_live_key) and request.instance.kind not in ("center", "urban"):
            raise InvalidInstanceError("La lectura puntual de TomTom requiere una red OSM de Cusco.")
        if (request.source_point or request.target_point) and request.instance.kind not in ("center", "urban"):
            raise InvalidInstanceError("El ajuste por coordenadas geográficas solo admite snapshots OSM verificados.")
        source, start = _resolve_node(inst, request.source, request.source_point)
        target, end = _resolve_node(inst, request.target, request.target_point)
        query_point = request.source_point
        if query_point is None and inst.metadata.get("coordinate_kind") == "lon_lat_wgs84" and source in inst.coords:
            lon, lat = inst.coords[source]
            query_point = Point(lat=lat, lon=lon)
        factor, scenario = _scenario(request.scenario, request.metric, query_point)
        # Un factor global positivo no altera el orden de las rutas. Se resuelve
        # el grafo base para que redondear cada arista no rompa esa propiedad.
        network = inst
        records = _records(request.instance)

        def execute(algorithm: str, queue: str) -> dict[str, Any]:
            if algorithm == "dijkstra":
                result = dijkstra_solver(network.nodes, network.adj, source, queue_type=queue,
                                         target=target, build_paths=False)
                cost = result["distances"][target]
                path = []
                if math.isfinite(cost):
                    at = target
                    while at is not None:
                        path.append(at)
                        at = result["predecessors"][at]
                    path.reverse()
                stats = result["stats"]
                elapsed = result["elapsed_ms"]
                expanded = stats["visited_count"]
            else:
                result = a_star_solver(network.nodes, network.adj, source, target,
                                       coords=network.coords, queue_type=queue)
                cost, path, stats = result["target_distance"], result["path"], result["stats"]
                elapsed, expanded = result["elapsed_ms"], stats["expanded_nodes"]
            edges, length, nominal_time, geometry = _route_edges(path, records, request.metric,
                                                                  network.adj, factor)
            return {"algorithm": algorithm, "queue": queue, "cost": cost * factor if math.isfinite(cost) else None,
                    "path": path, "edges": edges, "length_m": length, "time_sec": nominal_time,
                    "path_geometry": geometry,
                    "expanded": expanded, "relaxations": stats["relax_attempts"],
                    "decrease_key": stats.get("decrease_key_ops", 0),
                    "elapsed_ms_single_run": round(elapsed, 4)}

        if request.compare:
            comparisons = [execute("dijkstra", queue) for queue in QUEUES]
            costs = [item["cost"] for item in comparisons]
            if any((a is None) != (costs[0] is None) or
                   (a is not None and not math.isclose(a, costs[0], abs_tol=1e-6, rel_tol=1e-9))
                   for a in costs[1:]):
                raise RuntimeError("Las tres colas no produjeron el mismo costo.")
            astar = execute("astar", request.queue)
            if (astar["cost"] is None) != (costs[0] is None) or (astar["cost"] is not None and
                not math.isclose(astar["cost"], costs[0], abs_tol=1e-6, rel_tol=1e-9)):
                raise RuntimeError("A* y Dijkstra no produjeron el mismo costo.")
            comparisons.append(astar)
            chosen = next(
                item for item in comparisons
                if item["algorithm"] == request.algorithm and item["queue"] == request.queue
            )
        else:
            chosen = execute(request.algorithm, request.queue)
            comparisons = []
        has_geometry = bool(chosen["path_geometry"])
        return {"network": inst.name, "coverage": request.instance.kind,
                "counts": {"nodes": inst.num_nodes, "edges": inst.num_edges},
                "metric": request.metric, "unit": "peso" if inst.metric == "weight" else "s" if inst.metric == "time" else "m",
                "source": source, "target": target, "source_snap": start, "target_snap": end,
                "result": chosen, "comparisons": comparisons,
                "path_coords": [inst.coords[node] for node in chosen["path"]] if
                all(node in inst.coords for node in chosen["path"]) else [],
                "scenario": {**scenario, "factor": factor},
                "geometry_quality": "road_polyline" if has_geometry else "node_chords_only" if request.instance.kind in ("center", "urban") else "abstract",
                "warning": "La geometría vial no está guardada: el trazo une nodos, no sigue curvas de calles."
                           if request.instance.kind in ("center", "urban") and not has_geometry else
                           "Pesos abstractos: las unidades físicas no están acreditadas." if inst.metric == "weight" else None}
    except WeatherServiceError as exc:
        raise HTTPException(status_code=502, detail=_safe_error_detail(exc, secrets)) from None
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="No se pudo leer un recurso de datos del servidor.") from None
    except (InvalidInstanceError, ValueError, KeyError, TypeError) as exc:
        raise _problem(exc, secrets) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=_safe_error_detail(exc, secrets)) from None


@app.get("/api/v1/benchmarks/memory", response_model=MemoryBenchmarkResponse, response_model_exclude_none=True)
def memory_benchmark():
    if not MEMORY_BENCHMARK.exists():
        raise HTTPException(404, "No existe el perfil de memoria.")
    try:
        return _load_cached_json(MEMORY_BENCHMARK)
    except (OSError, json.JSONDecodeError):
        raise HTTPException(503, "No se pudo leer el perfil de memoria.") from None


@app.get("/api/v1/benchmarks/{profile}", response_model=BenchmarkResponse)
def benchmark(profile: Literal["sparse", "dense"]):
    if not BENCHMARK.exists():
        raise HTTPException(404, "No existe el benchmark canónico.")
    try:
        data = _load_cached_json(BENCHMARK)
    except (OSError, json.JSONDecodeError):
        raise HTTPException(503, "No se pudo leer el benchmark canónico.") from None
    return {"generated_at_utc": data.get("generated_at_utc"), "protocol": data["protocol"],
            "environment": data.get("environment"), "profile": profile, "results": data["profiles"][profile]}


@app.get("/api/v1/benchmarks/pilot/summary", response_model=PilotResponse)
def pilot():
    if not PILOT.exists():
        raise HTTPException(404, "No existe el piloto.")
    try:
        return _load_cached_json(PILOT)
    except (OSError, json.JSONDecodeError):
        raise HTTPException(503, "No se pudo leer el piloto.") from None


@app.post("/api/v1/experiments", response_model=ExperimentResponse)
def experiment(request: ExperimentRequest):
    if not _EXPERIMENT_SEMAPHORE.acquire(blocking=False):
        raise HTTPException(
            status_code=503,
            detail="Hay experimentos en curso; reintente en unos segundos.",
            headers={"Retry-After": "2"},
        )
    try:
        rows = []
        for size in sorted(request.sizes):
            samples = {queue: [] for queue in QUEUES}
            seeds = [request.seed + size * 31 + i for i in range(2)]
            edges = None
            for seed in seeds:
                instance = benchmark_network(size, request.profile, seed)
                edges = instance.num_edges
                answers = [dijkstra_solver(instance.nodes, instance.adj, instance.nodes[0], queue_type=q,
                                           build_paths=False) for q in QUEUES]
                for node in instance.nodes:
                    values = [answer["distances"][node] for answer in answers]
                    if any(not math.isclose(values[0], value, abs_tol=1e-6) for value in values[1:]):
                        raise HTTPException(500, "El experimento detectó costos distintos.")
                for queue in QUEUES:
                    for _ in range(2):
                        dijkstra_solver(instance.nodes, instance.adj, instance.nodes[0], queue_type=queue,
                                        validate=False, build_paths=False)
                    for _ in range(request.runs):
                        started = time.perf_counter_ns()
                        dijkstra_solver(instance.nodes, instance.adj, instance.nodes[0], queue_type=queue,
                                        validate=False, build_paths=False)
                        samples[queue].append((time.perf_counter_ns() - started) / 1000)
            for queue in QUEUES:
                ordered = sorted(samples[queue])
                summary = summarize_samples(ordered)
                rows.append({"nodes": size, "edges": edges, "queue": queue,
                             "median_us": summary["median_us"],
                             "q1_us": summary["q1_us"],
                             "q3_us": summary["q3_us"],
                             "samples_us": [round(value, 3) for value in ordered],
                             "instance_seeds": seeds})
        return {"kind": "session_experiment_not_canonical", "profile": request.profile,
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "protocol": {"runs_per_instance": request.runs, "instances_per_size": 2,
                             "warmup": 2, "clock": "perf_counter_ns", "gc": "normal",
                             "timing_scope": "solo solver, sin validación ni reconstrucción de caminos"}, "rows": rows}
    finally:
        _EXPERIMENT_SEMAPHORE.release()


@app.post("/api/v1/conditions", response_model=ConditionsResponse)
def conditions(request: ConditionRequest):
    lat, lon, provider = request.point.lat, request.point.lon, request.provider
    secrets = _known_secrets(request.key)
    key = (request.key or "").strip() or (provider_key(provider) if provider != "open-meteo" else None)
    try:
        if provider == "tomtom":
            if not key:
                raise InvalidInstanceError("TomTom requiere clave para la consulta puntual.")
            with TomTomTrafficClient(api_key=key) as client:
                flow = client.fetch_flow(lat=lat, lon=lon)
            if not flow:
                raise WeatherServiceError("No se obtuvo una lectura de tráfico puntual.")
            return {"kind": "point_traffic_not_network", "requested": {"lat": lat, "lon": lon},
                    "fetched_at_utc": datetime.now(timezone.utc).isoformat(), "flow": flow}
        obs = _fetch_weather_with_cache(provider, lat, lon, request.key)
        return {"kind": "model_weather_not_station", "requested": {"lat": lat, "lon": lon},
                "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
                "cached": obs.cached,
                "multiplier": weather_multiplier(obs), "contributions": weather_contributions(obs),
                "observation": {"temperature_c": obs.temperature_c, "relative_humidity_pct": obs.relative_humidity_pct,
                                "precipitation_mm": obs.precipitation_mm, "visibility_m": obs.visibility_m,
                                "wind_gusts_kmh": obs.wind_gusts_kmh, "observed_at": obs.observed_at,
                                "timezone": "America/Lima" if provider == "open-meteo" else "UTC",
                                "grid_point": {"lat": obs.latitude, "lon": obs.longitude}, "source": obs.source,
                                "weather_code": obs.weather_code, "weather_description": obs.weather_description,
                                "surface_pressure_hpa": obs.surface_pressure_hpa}}
    except WeatherServiceError as exc:
        raise HTTPException(status_code=502, detail=_safe_error_detail(exc, secrets)) from None
    except (OSError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="No se pudo leer un recurso de datos del servidor.") from None
    except (InvalidInstanceError, ValueError, KeyError, TypeError) as exc:
        raise _problem(exc, secrets) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=_safe_error_detail(exc, secrets)) from None


if (WEB_DIST / "index.html").is_file() and (WEB_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web-assets")

    @app.get("/", include_in_schema=False)
    def web_index():
        return FileResponse(WEB_DIST / "index.html")

    @app.get("/{path:path}", include_in_schema=False)
    def web_spa(path: str):
        normalized = path.lstrip("/").lower()
        if normalized == "api" or normalized.startswith("api/"):
            raise HTTPException(404, "Endpoint de API no encontrado.")
        parts = path.replace("\\", "/").split("/")
        if ".." in parts:
            raise HTTPException(404, "Recurso no encontrado.")
        try:
            candidate = (WEB_DIST / path).resolve()
        except (ValueError, OSError):
            raise HTTPException(404, "Recurso no encontrado.") from None
        if not candidate.is_relative_to(WEB_DIST):
            raise HTTPException(404, "Recurso no encontrado.")
        if candidate.is_file():
            return FileResponse(candidate)
        if normalized in ("data", "assets") or normalized.startswith(("data/", "assets/")):
            raise HTTPException(404, "Recurso estático no encontrado.")
        return FileResponse(WEB_DIST / "index.html")
