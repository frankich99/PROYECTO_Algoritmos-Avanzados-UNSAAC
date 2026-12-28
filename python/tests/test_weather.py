from dataclasses import replace

import pytest
import requests

from src.services.weather import (
    OpenMeteoClient,
    OpenWeatherMapClient,
    WeatherObservation,
    WeatherServiceError,
    load_snapshot,
    weather_multiplier,
)


def observation(**changes):
    base = WeatherObservation(
        observed_at="2026-10-28T12:00",
        latitude=-13.5165,
        longitude=-71.9788,
        temperature_c=18.0,
        precipitation_mm=0.0,
        visibility_m=10_000.0,
        wind_speed_kmh=5.0,
        wind_gusts_kmh=0.0,
        weather_code=0,
    )
    return replace(base, **changes)


def test_clear_weather_has_unit_multiplier():
    assert weather_multiplier(observation()) == 1.0


def test_adverse_weather_increases_time_cost():
    adverse = observation(precipitation_mm=8.0, visibility_m=2_000.0, wind_gusts_kmh=60.0)
    assert 1.0 < weather_multiplier(adverse) <= 1.45


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "latitude": -13.51,
            "longitude": -71.97,
            "current": {
                "time": "2026-10-28T12:00",
                "temperature_2m": 17.5,
                "precipitation": 0.4,
                "visibility": 8_000,
                "wind_speed_10m": 10.0,
                "wind_gusts_10m": 20.0,
                "weather_code": 61,
            },
        }


class FakeSession:
    def get(self, *_args, **_kwargs):
        return FakeResponse()


class FailingSession:
    def get(self, *_args, **_kwargs):
        raise requests.ConnectionError("sin red")


def test_fetch_saves_reproducible_snapshot(tmp_path):
    path = tmp_path / "weather.json"
    result = OpenMeteoClient(FakeSession(), retries=1).fetch_current(snapshot_path=path)
    cached = load_snapshot(path)
    assert result.precipitation_mm == pytest.approx(0.4)
    assert cached.cached is True
    assert cached.observed_at == result.observed_at


def test_fetch_or_cached_falls_back_without_network(tmp_path):
    path = tmp_path / "weather.json"
    OpenMeteoClient(FakeSession(), retries=1).fetch_current(snapshot_path=path)
    result = OpenMeteoClient(FailingSession(), retries=1).fetch_or_cached(path)
    assert result.cached is True


class FakeOWMResponse:
    def __init__(self, status_code: int = 200, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {
            "name": "Cusco",
            "main": {"temp": 16.4, "humidity": 58, "pressure": 1013, "grnd_level": 688},
            "wind": {"speed": 3.5, "gust": 7.2},
            "rain": {"1h": 1.2},
            "visibility": 9000,
            "clouds": {"all": 40},
            "weather": [{"id": 500, "main": "Rain", "description": "lluvia ligera"}],
        }

    def raise_for_status(self):
        if self.status_code >= 400:
            err = requests.HTTPError(f"HTTP {self.status_code}")
            err.response = self
            raise err

    def json(self):
        return self._payload


class FakeOWMSession:
    def __init__(self, response: FakeOWMResponse | None = None):
        self._response = response or FakeOWMResponse()

    def get(self, *_args, **_kwargs):
        return self._response


def test_owm_fetch_current_success():
    client = OpenWeatherMapClient(api_key="valid_token_test", session=FakeOWMSession(), retries=1)
    obs = client.fetch_current()
    assert obs.temperature_c == pytest.approx(16.4)
    assert obs.precipitation_mm == pytest.approx(1.2)
    assert obs.visibility_m == pytest.approx(9000.0)
    assert obs.wind_speed_kmh == pytest.approx(3.5 * 3.6)
    assert obs.wind_gusts_kmh == pytest.approx(7.2 * 3.6)
    assert obs.relative_humidity_pct == pytest.approx(58.0)
    assert obs.surface_pressure_hpa == pytest.approx(688.0)
    assert obs.weather_description == "Lluvia ligera"
    assert "OpenWeatherMap" in obs.source


def test_owm_fetch_saves_snapshot_and_load(tmp_path):
    path = tmp_path / "weather_owm.json"
    client = OpenWeatherMapClient(api_key="valid_token_test", session=FakeOWMSession(), retries=1)
    obs = client.fetch_current(snapshot_path=path)
    assert path.exists()

    cached = load_snapshot(path)
    assert cached.cached is True
    assert cached.temperature_c == obs.temperature_c
    assert cached.weather_description == "Lluvia ligera"


def test_owm_fetch_or_cached_fallback(tmp_path):
    path = tmp_path / "weather_owm.json"
    client_ok = OpenWeatherMapClient(api_key="valid_token_test", session=FakeOWMSession(), retries=1)
    client_ok.fetch_current(snapshot_path=path)

    client_fail = OpenWeatherMapClient(api_key="valid_token_test", session=FailingSession(), retries=1)
    cached = client_fail.fetch_or_cached(path)
    assert cached.cached is True
    assert cached.temperature_c == pytest.approx(16.4)


def test_owm_401_unauthorized_error():
    session_401 = FakeOWMSession(FakeOWMResponse(status_code=401))
    client = OpenWeatherMapClient(api_key="recent_inactive_key", session=session_401, retries=1)
    with pytest.raises(WeatherServiceError) as exc_info:
        client.fetch_current()
    err_msg = str(exc_info.value)
    assert "HTTP 401 Unauthorized" in err_msg
    assert "10 y 30 minutos" in err_msg


def test_owm_missing_api_key():
    client = OpenWeatherMapClient(api_key="", retries=1)
    with pytest.raises(WeatherServiceError) as exc_info:
        client.fetch_current()
    assert "No se especificó la API Key de OpenWeatherMap" in str(exc_info.value)


def test_owm_does_not_confuse_sea_level_with_ground_pressure():
    client = OpenWeatherMapClient(api_key="clave-de-prueba", session=FakeOWMSession(
        FakeOWMResponse(payload={
            "main": {"temp": 16.4, "pressure": 1013, "humidity": 55},
            "weather": [],
        })
    ), retries=1)
    assert client.fetch_current().surface_pressure_hpa is None


def test_owm_missing_observation_time_is_not_replaced_by_fetch_time():
    client = OpenWeatherMapClient(api_key="clave-de-prueba", session=FakeOWMSession(), retries=1)
    assert client.fetch_current().observed_at == "sin hora indicada por el proveedor"


def test_owm_connection_error_does_not_expose_api_key():
    class KeyInExceptionSession:
        def get(self, *_args, **_kwargs):
            raise requests.ConnectionError("https://example.invalid/?appid=clave-de-prueba")

    client = OpenWeatherMapClient(api_key="clave-de-prueba", session=KeyInExceptionSession(), retries=1)
    with pytest.raises(WeatherServiceError) as exc_info:
        client.fetch_current()
    assert "clave-de-prueba" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None


@pytest.mark.parametrize("field,bad", [
    ("precipitation_mm", float("nan")),
    ("visibility_m", float("inf")),
    ("wind_gusts_kmh", True),
    ("relative_humidity_pct", -float("inf")),
])
def test_weather_multiplier_rejects_nonfinite_or_bool(field, bad):
    with pytest.raises(ValueError):
        weather_multiplier(observation(**{field: bad}))


def test_open_meteo_handles_explicit_null_and_rejects_nan():
    class PayloadResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class PayloadSession:
        def __init__(self, payload):
            self._payload = payload

        def get(self, *_args, **_kwargs):
            return PayloadResponse(self._payload)

    null_payload = {
        "latitude": -13.51,
        "longitude": -71.97,
        "current": {
            "time": "2026-10-28T12:00",
            "temperature_2m": None,
            "precipitation": None,
            "rain": None,
            "visibility": None,
            "wind_speed_10m": None,
            "wind_gusts_10m": None,
            "relative_humidity_2m": None,
            "surface_pressure": None,
            "cloud_cover": None,
            "weather_code": None,
        },
    }
    obs = OpenMeteoClient(PayloadSession(null_payload), retries=1).fetch_current()
    assert obs.precipitation_mm == 0.0
    assert obs.visibility_m == 10_000.0
    assert obs.surface_pressure_hpa is None

    nan_payload = {
        "latitude": -13.51,
        "longitude": -71.97,
        "current": {"time": "2026-10-28T12:00", "precipitation": float("nan")},
    }
    with pytest.raises(WeatherServiceError):
        OpenMeteoClient(PayloadSession(nan_payload), retries=1).fetch_current()


def test_owm_handles_explicit_null_sections():
    payload = {
        "name": None,
        "main": None,
        "wind": None,
        "rain": None,
        "clouds": None,
        "visibility": None,
        "weather": [None],
    }
    obs = OpenWeatherMapClient(
        api_key="clave-de-prueba",
        session=FakeOWMSession(FakeOWMResponse(payload=payload)),
        retries=1,
    ).fetch_current()
    assert obs.precipitation_mm == 0.0
    assert obs.surface_pressure_hpa is None
    assert obs.weather_description == "Cielo variable"


def test_http_4xx_does_not_retry_while_429_and_5xx_retry(monkeypatch):
    monkeypatch.setattr("src.services.weather.time.sleep", lambda _s: None)

    class CountingStatusSession:
        def __init__(self, status_code):
            self.status_code = status_code
            self.calls = 0

        def get(self, *_args, **_kwargs):
            self.calls += 1
            return FakeOWMResponse(status_code=self.status_code)

    for code in (400, 403, 404):
        s_om = CountingStatusSession(code)
        with pytest.raises(WeatherServiceError):
            OpenMeteoClient(s_om, retries=3).fetch_current()
        assert s_om.calls == 1

        s_owm = CountingStatusSession(code)
        with pytest.raises(WeatherServiceError):
            OpenWeatherMapClient(api_key="clave", session=s_owm, retries=3).fetch_current()
        assert s_owm.calls == 1

    for code in (429, 503):
        s_om = CountingStatusSession(code)
        with pytest.raises(WeatherServiceError):
            OpenMeteoClient(s_om, retries=3).fetch_current()
        assert s_om.calls == 3

        s_owm = CountingStatusSession(code)
        with pytest.raises(WeatherServiceError):
            OpenWeatherMapClient(api_key="clave", session=s_owm, retries=2).fetch_current()
        assert s_owm.calls == 2


def test_weather_clients_close_owned_session_only():
    closed = []

    class DummyOwnedSession:
        def close(self):
            closed.append("closed")

    client = OpenMeteoClient()
    client.session.close()
    client.session = DummyOwnedSession()
    with client:
        pass
    assert closed == ["closed"]

    # Sesión inyectada sin close() no debe fallar al salir del context manager.
    with OpenWeatherMapClient(api_key="clave", session=FakeOWMSession()):
        pass


def test_open_meteo_diagnostic_messages_and_no_leak(monkeypatch):
    monkeypatch.setattr("src.services.weather.time.sleep", lambda _s: None)

    class ErrorSession:
        def __init__(self, error=None, status_code=None, payload_error=None):
            self._error = error
            self._status_code = status_code
            self._payload_error = payload_error

        def get(self, *_args, **_kwargs):
            if self._error is not None:
                raise self._error
            if self._status_code is not None:
                return FakeOWMResponse(status_code=self._status_code)
            resp = FakeResponse()
            resp.json = lambda: (_ for _ in ()).throw(self._payload_error)
            return resp

    cases = [
        (ErrorSession(status_code=429), "HTTP 429 (límite temporal del proveedor)"),
        (ErrorSession(status_code=503), "HTTP 503"),
        (ErrorSession(error=requests.Timeout("https://api.open-meteo.com/v1/forecast?token=secreto")), "tiempo de espera agotado"),
        (ErrorSession(error=requests.ConnectionError("https://api.open-meteo.com/?secret=abc")), "error de conexión"),
        (ErrorSession(payload_error=ValueError("JSON corrupto")), "respuesta inválida"),
    ]
    for session, expected in cases:
        with pytest.raises(WeatherServiceError) as exc_info:
            OpenMeteoClient(session=session, retries=1).fetch_current()
        msg = str(exc_info.value)
        assert msg.startswith("No se pudieron obtener las condiciones meteorológicas actuales")
        assert expected in msg
        assert "https://" not in msg
        assert "secreto" not in msg
        assert "secret=abc" not in msg
        assert exc_info.value.__cause__ is None

    with pytest.raises(WeatherServiceError) as owm_exc:
        OpenWeatherMapClient(
            api_key="clave-owm-secreta",
            session=ErrorSession(status_code=429),
            retries=1,
        ).fetch_current()
    assert "HTTP 429" in str(owm_exc.value)
    assert "clave-owm-secreta" not in str(owm_exc.value)
    assert owm_exc.value.__cause__ is None


def test_open_meteo_respects_bounded_retry_after_on_429(monkeypatch):
    sleeps = []
    monkeypatch.setattr("src.services.weather.time.sleep", lambda s: sleeps.append(s))

    class Header429Response(FakeOWMResponse):
        def __init__(self, retry_after):
            super().__init__(status_code=429)
            self.headers = {"Retry-After": retry_after}

    class Header429Session:
        def __init__(self, retry_after):
            self._retry_after = retry_after

        def get(self, *_args, **_kwargs):
            return Header429Response(self._retry_after)

    for raw_header, expected in (("1.2", 1.2), ("60", 2.0), ("invalid", 0.25)):
        sleeps.clear()
        with pytest.raises(WeatherServiceError):
            OpenMeteoClient(session=Header429Session(raw_header), retries=2).fetch_current()
        assert len(sleeps) == 1
        assert sleeps[0] == pytest.approx(expected)


def test_open_meteo_handles_non_finite_visibility_and_null_gust_fallback():
    class PayloadResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class PayloadSession:
        def __init__(self, payload):
            self._payload = payload

        def get(self, *_args, **_kwargs):
            return PayloadResponse(self._payload)

    for bad_visibility in (None, float("nan"), float("inf"), -5.0):
        payload = {
            "latitude": -13.51,
            "longitude": -71.97,
            "current": {
                "time": "2026-10-28T12:00",
                "temperature_2m": 15.0,
                "precipitation": 0.0,
                "visibility": bad_visibility,
                "wind_speed_10m": 14.5,
                "wind_gusts_10m": None,
                "weather_code": 0,
            },
        }
        obs = OpenMeteoClient(PayloadSession(payload), retries=1).fetch_current()
        assert obs.visibility_m == 10_000.0
        assert obs.wind_gusts_kmh == pytest.approx(14.5)


def test_owned_session_sets_user_agent_without_breaking_strict_mock():
    with OpenMeteoClient() as om_client:
        assert om_client.session.headers.get("User-Agent") == "RutasCuscoUNSAAC/1.5.0"
    with OpenWeatherMapClient(api_key="clave") as owm_client:
        assert owm_client.session.headers.get("User-Agent") == "RutasCuscoUNSAAC/1.5.0"

    class StrictMockSession:
        def __init__(self, response):
            self._response = response

        def get(self, url, params=None, timeout=None):
            assert url and isinstance(params, dict) and timeout is not None
            return self._response

    assert OpenMeteoClient(session=StrictMockSession(FakeResponse()), retries=1).fetch_current().temperature_c == 17.5
    assert OpenWeatherMapClient(
        api_key="clave",
        session=StrictMockSession(FakeOWMResponse()),
        retries=1,
    ).fetch_current().temperature_c == pytest.approx(16.4)
