"""La configuración privada permite sobrescribir la clave sin publicarla."""
from src.services import provider_keys


def test_local_env_and_process_override(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("OPENWEATHERMAP_API_KEY=clave-clima\nTOMTOM_API_KEY=clave-trafico\n", encoding="utf-8")
    monkeypatch.setattr(provider_keys, "_ENV_FILE", env)
    monkeypatch.delenv("OPENWEATHERMAP_API_KEY", raising=False)
    monkeypatch.delenv("TOMTOM_API_KEY", raising=False)
    assert provider_keys.provider_key("tomtom") == "clave-trafico"
    assert provider_keys.provider_key("openweathermap") == "clave-clima"
    monkeypatch.setenv("TOMTOM_API_KEY", "clave-en-entorno")
    assert provider_keys.provider_key("tomtom") == "clave-en-entorno"
    monkeypatch.setenv("TOMTOM_API_KEY", "")
    assert provider_keys.provider_key("tomtom") == ""


def test_no_hardcoded_fallback_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(provider_keys, "_ENV_FILE", tmp_path / "missing.env")
    monkeypatch.setattr(provider_keys, "_ENV_CACHE", {})
    monkeypatch.delenv("OPENWEATHERMAP_API_KEY", raising=False)
    monkeypatch.delenv("TOMTOM_API_KEY", raising=False)
    assert provider_keys.provider_key("openweathermap") == ""
    assert provider_keys.provider_key("tomtom") == ""


def test_export_prefix_comments_quotes_and_cache_invalidation(monkeypatch, tmp_path):
    import os

    env = tmp_path / ".env"
    env.write_text(
        "# comentario completo\n"
        "export OPENWEATHERMAP_API_KEY=clave-export # comentario en linea\n"
        'TOMTOM_API_KEY="clave#con-hash" # otro comentario\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(provider_keys, "_ENV_FILE", env)
    monkeypatch.setattr(provider_keys, "_ENV_CACHE", {})
    monkeypatch.delenv("OPENWEATHERMAP_API_KEY", raising=False)
    monkeypatch.delenv("TOMTOM_API_KEY", raising=False)

    assert provider_keys.provider_key("openweathermap") == "clave-export"
    assert provider_keys.provider_key("tomtom") == "clave#con-hash"
    assert len(provider_keys._ENV_CACHE) == 1

    # Modificar contenido y mtime invalida la entrada en caché.
    stat = env.stat()
    env.write_text("export TOMTOM_API_KEY='nueva-clave' # actualizado\n", encoding="utf-8")
    os.utime(env, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    assert provider_keys.provider_key("tomtom") == "nueva-clave"
    assert provider_keys.provider_key("openweathermap") == ""
    assert len(provider_keys._ENV_CACHE) == 1
