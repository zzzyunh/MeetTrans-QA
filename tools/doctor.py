"""Read-only diagnostics: no model downloads, recording, or API calls."""
import importlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    results = {"python": sys.version.split()[0], "dependencies": {}}
    for module in ("torch", "torchaudio", "pyaudiowpatch", "silero_vad", "faster_whisper", "funasr",
                   "sentence_transformers", "PyQt6", "openai", "httpx", "pypdf", "docx", "yasbd"):
        try:
            importlib.import_module(module)
            results["dependencies"][module] = "OK"
        except Exception as exc:
            results["dependencies"][module] = type(exc).__name__
    from config.settings import load_settings, load_legacy_config, ROOT
    settings = load_settings()
    results["answer_key_configured"] = bool(os.environ.get(settings["llm"]["api_key_env"]))
    legacy = load_legacy_config(ROOT / "config.yaml")
    results["translation_key_configured"] = bool(os.environ.get(legacy["translation"]["api_key_env"]))
    from model_manager import get_missing_models
    results["missing_asr_models"] = [model["name"] for model in get_missing_models("funasr", "sensevoice-small", "ms")]
    import torch
    results["cuda_available"] = torch.cuda.is_available()
    try:
        import pyaudiowpatch as pyaudio
        with pyaudio.PyAudio() as audio:
            results["audio_devices"] = audio.get_device_count()
            results["default_loopback"] = audio.get_default_wasapi_loopback()["name"]
    except Exception as exc:
        results["audio_status"] = type(exc).__name__
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
