"""Condiciones meteorológicas de Cusco y escenario de sensibilidad vial.

Open-Meteo entrega estimaciones de modelos meteorológicos, no lecturas de una
estación física. La etiqueta `station_name` heredada de la interfaz no acredita
una estación en Perayoc. Cada consulta puede guardarse como snapshot JSON
para repetir una demostración sin depender de Internet.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Dict, Optional

import requests

OPEN_METEO_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
CUSCO_LATITUDE = -13.5165
CUSCO_LONGITUDE = -71.9788
WEATHER_USER_AGENT = "RutasCuscoUNSAAC/1.5.0"
MAX_RETRY_AFTER_SEC = 2.0


class WeatherServiceError(RuntimeError):
    pass


WMO_WEATHER_CODES = {
    0: "Cielo despejado",
    1: "Principalmente despejado",
    2: "Parcialmente nublado",
    3: "Nublado / Cubierto",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna densa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia fuerte",
    71: "Nevada ligera / Granizo fino",
    73: "Nevada moderada",
    75: "Nevada intensa",
    80: "Chubascos de lluvia ligeros",
    81: "Chubascos de lluvia moderados",
    82: "Chubascos de lluvia violentos",
    95: "Tormenta eléctrica",
    96: "Tormenta eléctrica con granizo ligero",
    99: "Tormenta eléctrica con granizo fuerte",
}


def _finite_float(value: Any, field: str, default: Optional[float] = None) -> float:
    if value is None:
        if default is not None:
            return default
        raise ValueError(f"{field} es nulo.")
    if isinstance(value, bool):
        raise ValueError(f"{field} no es numérico.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field} no es finito.")
    return number


def _optional_finite_float(value: Any, field: str) -> Optional[float]:
    if value is None:
        return None
    return _finite_float(value, field)


def _int_value(value: Any, field: str, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        raise ValueError(f"{field} no es entero.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{field} no es finito.")
    return int(value)


def _safe_float_or_default(value: Any, default: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number) or number < 0:
        return default
    return number


def _is_retryable_http_status(status_code: Optional[int]) -> bool:
    if status_code is None:
        return True
    return status_code == 429 or status_code >= 500


def _retry_delay_seconds(exc: Exception, attempt: int) -> float:
    if isinstance(exc, requests.HTTPError):
        response = getattr(exc, "response", None)
        if getattr(response, "status_code", None) == 429:
            headers = getattr(response, "headers", None)
            if headers is not None and hasattr(headers, "get"):
                raw_retry = headers.get("Retry-After")
                if raw_retry is None:
                    raw_retry = headers.get("retry-after")
                if raw_retry is not None:
                    try:
                        parsed = float(str(raw_retry).strip())
                        if math.isfinite(parsed) and parsed >= 0:
                            return min(parsed, MAX_RETRY_AFTER_SEC)
                    except (TypeError, ValueError):
                        pass
    return 0.25 * (2**attempt)


def _safe_error_reason(exc: Optional[Exception]) -> str:
    if isinstance(exc, requests.HTTPError):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status == 429:
            return "HTTP 429 (límite temporal del proveedor)"
        if isinstance(status, int) and not isinstance(status, bool):
            return f"HTTP {status}"
        return "error HTTP del proveedor"
    if isinstance(exc, requests.Timeout):
        return "tiempo de espera agotado"
    if isinstance(exc, requests.ConnectionError):
        return "error de conexión"
    if isinstance(exc, requests.RequestException):
        return "error de red"
    if isinstance(exc, (KeyError, TypeError, ValueError, OverflowError)):
        return "respuesta inválida"
    return "error inesperado"


def _atomic_write_text(destination: Path, content: str) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, destination)
        return destination
    except BaseException:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def weather_code_to_description(code: int) -> str:
    return WMO_WEATHER_CODES.get(code, f"Condición meteorológica (código {code})")


@dataclass(frozen=True)
class WeatherObservation:
    observed_at: str
    latitude: float
    longitude: float
    temperature_c: float
    precipitation_mm: float
    visibility_m: float
    wind_speed_kmh: float
    wind_gusts_kmh: float
    weather_code: int
    relative_humidity_pct: float = 50.0
    rain_mm: float = 0.0
    surface_pressure_hpa: Optional[float] = None
    cloud_cover_pct: float = 20.0
    weather_description: str = "Despejado"
    station_name: str = "Consulta meteorológica para Cusco (Open-Meteo)"
    source: str = "Open-Meteo (datos de modelo)"
    cached: bool = False

    @classmethod
    def from_dict(cls, data: Dict[str, Any], cached: bool = False) -> "WeatherObservation":
        if not isinstance(data, dict):
            raise ValueError("La observación meteorológica debe ser un objeto JSON.")
        allowed = {field.name for field in cls.__dataclass_fields__.values()}
        payload = {key: value for key, value in data.items() if key in allowed}
        payload["cached"] = cached
        if "weather_description" not in payload and "weather_code" in payload:
            payload["weather_description"] = weather_code_to_description(
                _int_value(payload["weather_code"], "weather_code")
            )
        return cls(**payload)


@dataclass(frozen=True)
class WeatherImpactCoefficients:
    """Coeficientes de escenario no calibrados con tiempos de viaje observados."""

    precipitation: float = 0.20
    low_visibility: float = 0.15
    wind_gust: float = 0.10
    humidity: float = 0.08
    reference_precipitation_mm: float = 10.0
    reference_visibility_m: float = 10_000.0
    reference_gust_kmh: float = 80.0
    humidity_threshold_pct: float = 65.0


def weather_multiplier(
    observation: WeatherObservation,
    coefficients: WeatherImpactCoefficients = WeatherImpactCoefficients(),
) -> float:
    """Devuelve Omega>=1 para comparar el escenario base con el meteorológico.

    Incorpora precipitación pluvial, visibilidad reducida por neblina, ráfagas
    de viento andino y humedad relativa alta sobre calzada de adoquín/asfalto.
    """
    return round(1.0 + sum(weather_contributions(observation, coefficients).values()), 4)


def weather_contributions(
    observation: WeatherObservation,
    coefficients: WeatherImpactCoefficients = WeatherImpactCoefficients(),
) -> Dict[str, float]:
    """Aportes aditivos al factor hipotético; temperatura no interviene."""
    precip = _finite_float(observation.precipitation_mm, "precipitation_mm")
    vis = _finite_float(observation.visibility_m, "visibility_m")
    gust_kmh = _finite_float(observation.wind_gusts_kmh, "wind_gusts_kmh")
    humidity = _finite_float(observation.relative_humidity_pct, "relative_humidity_pct")

    rain = min(max(precip, 0.0) / coefficients.reference_precipitation_mm, 1.0)
    visibility = max(
        0.0,
        1.0 - min(max(vis, 0.0), coefficients.reference_visibility_m)
        / coefficients.reference_visibility_m,
    )
    gust = min(max(gust_kmh, 0.0) / coefficients.reference_gust_kmh, 1.0)

    # Factor de humedad relativa solo cuando supera el umbral (pérdida de adherencia en calzadas cusqueñas)
    humidity_factor = 0.0
    if humidity > coefficients.humidity_threshold_pct:
        humidity_factor = min(
            1.0,
            (humidity - coefficients.humidity_threshold_pct)
            / (100.0 - coefficients.humidity_threshold_pct),
        )

    return {"lluvia": coefficients.precipitation * rain,
            "visibilidad": coefficients.low_visibility * visibility,
            "rafagas": coefficients.wind_gust * gust,
            "humedad": coefficients.humidity * humidity_factor}


def _snapshot_payload(observation: WeatherObservation, raw_response: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema_version": 1,
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "observation": asdict(observation),
        "raw_response": raw_response,
    }


def save_snapshot(
    path: str | Path,
    observation: WeatherObservation,
    raw_response: Optional[Dict[str, Any]] = None,
) -> Path:
    destination = Path(path)
    return _atomic_write_text(
        destination,
        json.dumps(_snapshot_payload(observation, raw_response or {}), ensure_ascii=False, indent=2),
    )


def load_snapshot(path: str | Path) -> WeatherObservation:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("observation"), dict):
            raise ValueError("Estructura de snapshot inválida.")
        return WeatherObservation.from_dict(payload["observation"], cached=True)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise WeatherServiceError(f"Snapshot meteorológico inválido: {source}.") from exc


class OpenMeteoClient:
    def __init__(
        self,
        session: Optional[requests.Session] = None,
        timeout: float = 10.0,
        retries: int = 3,
    ) -> None:
        self._owns_session = session is None
        self.session = session or requests.Session()
        if self._owns_session and hasattr(self.session, "headers"):
            self.session.headers.update({"User-Agent": WEATHER_USER_AGENT})
        self.timeout = timeout
        self.retries = max(1, retries)

    def close(self) -> None:
        if self._owns_session and hasattr(self.session, "close"):
            self.session.close()

    def __enter__(self) -> "OpenMeteoClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch_current(
        self,
        latitude: float = CUSCO_LATITUDE,
        longitude: float = CUSCO_LONGITUDE,
        snapshot_path: str | Path | None = None,
    ) -> WeatherObservation:
        lat = _finite_float(latitude, "latitude")
        lon = _finite_float(longitude, "longitude")
        params = {
            "latitude": lat,
            "longitude": lon,
            "current": (
                "temperature_2m,relative_humidity_2m,precipitation,rain,visibility,"
                "wind_speed_10m,wind_gusts_10m,surface_pressure,cloud_cover,weather_code"
            ),
            "timezone": "America/Lima",
        }
        last_error: Optional[Exception] = None
        for attempt in range(self.retries):
            try:
                response = self.session.get(OPEN_METEO_ENDPOINT, params=params, timeout=self.timeout)
                response.raise_for_status()
                raw = response.json()
                if not isinstance(raw, dict) or not isinstance(raw.get("current"), dict):
                    raise ValueError("Respuesta Open-Meteo sin objeto 'current'.")
                current = raw["current"]
                raw_time = current.get("time")
                if not isinstance(raw_time, str) or not raw_time.strip():
                    raise ValueError("Respuesta Open-Meteo sin hora 'time'.")
                weather_code = _int_value(current.get("weather_code"), "weather_code", 0)
                precipitation = _finite_float(current.get("precipitation"), "precipitation", 0.0)
                wind_speed = _finite_float(current.get("wind_speed_10m"), "wind_speed_10m", 0.0)
                observation = WeatherObservation(
                    observed_at=raw_time,
                    latitude=_finite_float(raw.get("latitude"), "latitude", lat),
                    longitude=_finite_float(raw.get("longitude"), "longitude", lon),
                    temperature_c=_finite_float(current.get("temperature_2m"), "temperature_2m", 0.0),
                    precipitation_mm=precipitation,
                    visibility_m=_safe_float_or_default(current.get("visibility"), 10_000.0),
                    wind_speed_kmh=wind_speed,
                    wind_gusts_kmh=_finite_float(current.get("wind_gusts_10m"), "wind_gusts_10m", wind_speed),
                    weather_code=weather_code,
                    relative_humidity_pct=_finite_float(current.get("relative_humidity_2m"), "relative_humidity_2m", 50.0),
                    rain_mm=_finite_float(current.get("rain"), "rain", precipitation),
                    surface_pressure_hpa=_optional_finite_float(current.get("surface_pressure"), "surface_pressure"),
                    cloud_cover_pct=_finite_float(current.get("cloud_cover"), "cloud_cover", 20.0),
                    weather_description=weather_code_to_description(weather_code),
                    station_name="Consulta meteorológica para Cusco (Open-Meteo)",
                )
                if snapshot_path is not None:
                    save_snapshot(snapshot_path, observation, raw)
                return observation
            except requests.HTTPError as exc:
                last_error = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if not _is_retryable_http_status(status):
                    break
                if attempt + 1 < self.retries:
                    time.sleep(_retry_delay_seconds(exc, attempt))
            except requests.RequestException as exc:
                last_error = exc
                if attempt + 1 < self.retries:
                    time.sleep(_retry_delay_seconds(exc, attempt))
            except (KeyError, TypeError, ValueError) as exc:
                last_error = exc
                break
        raise WeatherServiceError(
            f"No se pudieron obtener las condiciones meteorológicas actuales ({_safe_error_reason(last_error)})."
        ) from None

    def fetch_or_cached(
        self,
        snapshot_path: str | Path,
        latitude: float = CUSCO_LATITUDE,
        longitude: float = CUSCO_LONGITUDE,
    ) -> WeatherObservation:
        try:
            return self.fetch_current(latitude, longitude, snapshot_path)
        except WeatherServiceError:
            if Path(snapshot_path).exists():
                return load_snapshot(snapshot_path)
            raise


OPENWEATHERMAP_ENDPOINT = "https://api.openweathermap.org/data/2.5/weather"
DEFAULT_OWM_API_KEY = ""


def get_default_owm_key() -> str:
    """La CLI solo acepta credenciales proporcionadas mediante el entorno."""
    return os.environ.get("OPENWEATHERMAP_API_KEY", "").strip()


class OpenWeatherMapClient:
    """Cliente para consultar OpenWeatherMap API (Current Weather Data v2.5).

    Permite usar una API key generada en https://home.openweathermap.org/api_keys
    tras registrarse en https://home.openweathermap.org/users/sign_up.
    Soporta guardado de snapshots JSON locales y modo de contingencia desconectado.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        session: Optional[requests.Session] = None,
        timeout: float = 8.0,
        retries: int = 2,
    ) -> None:
        raw_key = api_key if api_key is not None else get_default_owm_key()
        self.api_key = raw_key.strip()
        self._owns_session = session is None
        self.session = session or requests.Session()
        if self._owns_session and hasattr(self.session, "headers"):
            self.session.headers.update({"User-Agent": WEATHER_USER_AGENT})
        self.timeout = timeout
        self.retries = max(1, retries)

    def close(self) -> None:
        if self._owns_session and hasattr(self.session, "close"):
            self.session.close()

    def __enter__(self) -> "OpenWeatherMapClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch_current(
        self,
        latitude: float = CUSCO_LATITUDE,
        longitude: float = CUSCO_LONGITUDE,
        snapshot_path: str | Path | None = None,
    ) -> WeatherObservation:
        if not self.api_key:
            raise WeatherServiceError(
                "No se especificó la API Key de OpenWeatherMap. "
                "Para obtener una clave gratuita regístrese en https://home.openweathermap.org/users/sign_up "
                "y cópiela desde https://home.openweathermap.org/api_keys."
            )
        lat = _finite_float(latitude, "latitude")
        lon = _finite_float(longitude, "longitude")

        params = {
            "lat": lat,
            "lon": lon,
            "appid": self.api_key,
            "units": "metric",
            "lang": "es",
        }
        last_error: Optional[Exception] = None
        for attempt in range(self.retries):
            try:
                resp = self.session.get(OPENWEATHERMAP_ENDPOINT, params=params, timeout=self.timeout)
                if getattr(resp, "status_code", None) == 401:
                    raise WeatherServiceError(
                        "Clave de API inválida o aún no activada en OpenWeatherMap (HTTP 401 Unauthorized).\n"
                        "Nota importante: Las claves recién creadas en OpenWeatherMap tardan habitualmente "
                        "entre 10 y 30 minutos en propagarse y activarse en sus servidores globales. "
                        "Si se registró recientemente en https://home.openweathermap.org/users/sign_up, "
                        "espere unos minutos e intente nuevamente."
                    )
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, dict):
                    raise ValueError("Respuesta OpenWeatherMap inválida.")
                main = data.get("main") if isinstance(data.get("main"), dict) else {}
                wind = data.get("wind") if isinstance(data.get("wind"), dict) else {}
                rain_dict = data.get("rain") if isinstance(data.get("rain"), dict) else {}
                rain_raw = rain_dict.get("1h") if rain_dict.get("1h") is not None else rain_dict.get("3h")
                rain_val = _finite_float(rain_raw, "rain", 0.0)
                weather_list = data.get("weather") if isinstance(data.get("weather"), list) else []
                weather = weather_list[0] if weather_list and isinstance(weather_list[0], dict) else {}
                raw_desc = weather.get("description")
                desc = (str(raw_desc) if raw_desc else "Cielo variable").capitalize()
                weather_id = _int_value(weather.get("id"), "weather.id", 800)
                clouds_dict = data.get("clouds") if isinstance(data.get("clouds"), dict) else {}
                clouds = _finite_float(clouds_dict.get("all"), "clouds.all", 20.0)
                wind_speed_ms = _finite_float(wind.get("speed"), "wind.speed", 0.0)
                wind_gust_ms = _finite_float(wind.get("gust"), "wind.gust", wind_speed_ms)
                raw_dt = data.get("dt")
                if raw_dt is not None:
                    observed_at = datetime.fromtimestamp(_int_value(raw_dt, "dt"), timezone.utc).isoformat()
                else:
                    observed_at = "sin hora indicada por el proveedor"

                observation = WeatherObservation(
                    observed_at=observed_at,
                    latitude=lat,
                    longitude=lon,
                    temperature_c=_finite_float(main.get("temp"), "main.temp", 15.0),
                    precipitation_mm=rain_val,
                    visibility_m=_finite_float(data.get("visibility"), "visibility", 10000.0),
                    wind_speed_kmh=wind_speed_ms * 3.6,
                    wind_gusts_kmh=wind_gust_ms * 3.6,
                    weather_code=weather_id,
                    relative_humidity_pct=_finite_float(main.get("humidity"), "main.humidity", 50.0),
                    rain_mm=rain_val,
                    surface_pressure_hpa=_optional_finite_float(main.get("grnd_level"), "main.grnd_level"),
                    cloud_cover_pct=clouds,
                    weather_description=desc,
                    station_name=f"Consulta meteorológica para {data.get('name') or 'Cusco'} (OpenWeatherMap)",
                    source="OpenWeatherMap REST API",
                    cached=False,
                )
                if snapshot_path is not None:
                    save_snapshot(snapshot_path, observation, data)
                return observation
            except WeatherServiceError:
                raise
            except requests.HTTPError as exc:
                last_error = exc
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if not _is_retryable_http_status(status):
                    break
                if attempt + 1 < self.retries:
                    time.sleep(_retry_delay_seconds(exc, attempt))
            except requests.RequestException as exc:
                last_error = exc
                if attempt + 1 < self.retries:
                    time.sleep(_retry_delay_seconds(exc, attempt))
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                last_error = exc
                break

        # La excepción de requests puede incluir la URL con la clave en appid.
        raise WeatherServiceError(
            f"No se pudieron obtener las condiciones meteorológicas desde OpenWeatherMap ({_safe_error_reason(last_error)})."
        ) from None

    def fetch_or_cached(
        self,
        snapshot_path: str | Path,
        latitude: float = CUSCO_LATITUDE,
        longitude: float = CUSCO_LONGITUDE,
    ) -> WeatherObservation:
        try:
            return self.fetch_current(latitude, longitude, snapshot_path)
        except WeatherServiceError:
            if Path(snapshot_path).exists():
                return load_snapshot(snapshot_path)
            raise
