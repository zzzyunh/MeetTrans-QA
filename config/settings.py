from pathlib import Path
import copy
import yaml
from urllib.parse import urlsplit
from .credentials import APIKeyConfigurationError as APIKeyConfigurationError
from .credentials import validate_api_key_env, resolve_api_key

ROOT = Path(__file__).resolve().parents[1]


def translation_api_key_env(model, defaults):
    env_name = model.get("api_key_env")
    key = model.get("api_key")
    if not env_name and key in (None,"","local"):
        host = urlsplit(model.get("api_base","")).netloc.lower()
        default_host = urlsplit(defaults.get("api_base","")).netloc.lower()
        if host and host==default_host:
            env_name = defaults.get("api_key_env")
    return env_name


def translation_api_key(model, defaults):
    """Resolve credentials without putting them into UI settings."""
    env_name = translation_api_key_env(model,defaults)
    key = model.get("api_key")
    if env_name:
        return resolve_api_key(env_name) or key or "local"
    return key or "local"


def load_settings(path=None):
    defaults = yaml.safe_load((ROOT / "config/defaults.yaml").read_text(encoding="utf-8"))
    path = Path(path or ROOT / "copilot_settings.yaml")
    if path.exists():
        supplied = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for key, values in supplied.items():
            if key in defaults and isinstance(values, dict):
                defaults[key].update(values)
    return defaults


def save_settings(settings, path=None):
    path = Path(path or ROOT / "copilot_settings.yaml")
    safe = copy.deepcopy(settings)
    if "api_key_env" in safe.get("llm",{}):
        validate_api_key_env(safe["llm"]["api_key_env"])
    for section in safe.values():
        if isinstance(section, dict):
            section.pop("api_key", None)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(yaml.safe_dump(safe, allow_unicode=True, sort_keys=False), encoding="utf-8")
    temporary.replace(path)


def load_legacy_config(path):
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    translation = config["translation"]
    translation["api_key"] = resolve_api_key(translation.get("api_key_env", "TRANSLATION_API_KEY")) or "local"
    return config
