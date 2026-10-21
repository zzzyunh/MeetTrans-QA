from config.settings import translation_api_key


def test_saved_placeholder_uses_current_process_key(monkeypatch):
    monkeypatch.setenv("TEST_DEEPSEEK_KEY","process-secret")
    defaults = {"api_base":"https://api.deepseek.com/v1","api_key_env":"TEST_DEEPSEEK_KEY"}
    model = {"api_base":"https://api.deepseek.com/v1","api_key":"local"}
    assert translation_api_key(model,defaults)=="process-secret"
    assert model["api_key"]=="local"
    assert translation_api_key({"api_base":"https://other.example/v1","api_key":"local"},defaults)=="local"


def test_explicit_saved_credentials_are_preserved_and_env_binding_is_supported(monkeypatch):
    monkeypatch.setenv("TEST_PROVIDER_KEY","bound-secret")
    assert translation_api_key({"api_key":"saved-secret"},{})=="saved-secret"
    model = {"api_key":"local","api_key_env":"TEST_PROVIDER_KEY"}
    assert translation_api_key(model,{})=="bound-secret"
