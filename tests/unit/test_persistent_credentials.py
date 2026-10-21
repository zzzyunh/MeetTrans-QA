import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import httpx
import pytest
import openai
from PyQt6.QtWidgets import QApplication
import config.credentials as credentials
import translator as translator_module
import ui.settings_dialog as settings_module
from config.settings import load_settings, translation_api_key, translation_api_key_env
from llm.openai_compatible import OpenAICompatibleClient
from translator import Translator, translation_error_message


def test_saved_credential_survives_missing_process_environment(monkeypatch):
    monkeypatch.delenv("PERSISTENT_TEST_KEY",raising=False)
    monkeypatch.setattr(credentials,"read_saved_api_key",lambda name:"vault-secret" if name=="PERSISTENT_TEST_KEY" else None)
    defaults = {"api_base":"https://api.deepseek.com/v1","api_key_env":"PERSISTENT_TEST_KEY"}
    model = {"api_base":defaults["api_base"],"api_key":"local"}
    assert translation_api_key(model,defaults)=="vault-secret"
    assert translation_api_key_env(model,defaults)=="PERSISTENT_TEST_KEY"
    requests = []
    def respond(request):
        requests.append(request)
        return httpx.Response(200,json={"choices":[{"message":{"content":"ok"}}]})
    config = {"answer_model":"test","base_url":defaults["api_base"],"api_key_env":"PERSISTENT_TEST_KEY"}
    client = OpenAICompatibleClient(config,transport=httpx.MockTransport(respond))
    assert client.chat([])=="ok"
    assert requests[0].headers["Authorization"]=="Bearer vault-secret"
    monkeypatch.setenv("PERSISTENT_TEST_KEY","environment-secret")
    assert client.chat([])=="ok"
    assert requests[1].headers["Authorization"]=="Bearer environment-secret"
    assert translation_api_key(model,defaults)=="environment-secret"


def test_settings_key_is_saved_to_vault_and_never_emitted_as_configuration(monkeypatch):
    app = QApplication.instance() or QApplication([])
    saved = []
    monkeypatch.setattr(settings_module,"save_api_key",lambda name,key:saved.append((name,key)))
    panel = settings_module.SettingsPanel(load_settings())
    changes = []
    panel.changed.connect(changes.append)
    panel.key_env.setText("PERSISTENT_TEST_KEY")
    panel.api_key.setText("vault-test-secret")
    panel._save()
    assert saved==[("PERSISTENT_TEST_KEY","vault-test-secret")]
    assert panel.api_key.text()==""
    assert "vault-test-secret" not in repr(changes)
    panel._save()
    assert len(saved)==1  # Blank input keeps the existing credential.
    panel.close()
    app.processEvents()


def test_missing_remote_translation_key_fails_before_any_network_request(monkeypatch):
    def unexpected_request(*args,**kwargs):
        pytest.fail("A missing credential must not send an API request")
    client = openai.OpenAI(api_key="local",base_url="https://api.deepseek.com/v1")
    monkeypatch.setattr(client.chat.completions,"create",unexpected_request)
    monkeypatch.setattr(translator_module,"make_openai_client",lambda *a,**k:client)
    translator = Translator("https://api.deepseek.com/v1","local","test")
    with pytest.raises(credentials.APIKeyConfigurationError):
        list(translator.translate_iter("Hello"))
    with pytest.raises(credentials.APIKeyConfigurationError):
        translator.translate("Hello")


@pytest.mark.parametrize("streaming",[True,False])
def test_authentication_error_is_not_retried_without_stream_options(monkeypatch,streaming):
    calls = []
    def respond(request):
        calls.append(request)
        return httpx.Response(401,json={"error":{"message":"sensitive-provider-body"}})
    client = openai.OpenAI(api_key="bad-key",base_url="https://example.com/v1",max_retries=0,
                         http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(translator_module,"make_openai_client",lambda *a,**k:client)
    translator = Translator("https://example.com/v1","bad-key","test")
    with pytest.raises(openai.AuthenticationError) as error:
        if streaming:
            list(translator.translate_iter("Hello"))
        else:
            translator.translate("Hello")
    assert len(calls)==1
    message = translation_error_message(error.value)
    assert "密钥验证失败" in message and "sensitive-provider-body" not in message
    client.close()


def test_unsupported_stream_options_remains_compatible(monkeypatch):
    import json
    calls = []
    def respond(request):
        calls.append(json.loads(request.content))
        if "stream_options" in calls[-1]:
            return httpx.Response(400,json={"error":{"message":"stream_options is unsupported"}})
        return httpx.Response(200,headers={"content-type":"text/event-stream"},
            text='data: {"choices":[{"delta":{"content":"你好"}}]}\n\ndata: [DONE]\n\n')
    client = openai.OpenAI(api_key="test-key",base_url="https://example.com/v1",max_retries=0,
                         http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(translator_module,"make_openai_client",lambda *a,**k:client)
    translator = Translator("https://example.com/v1","test-key","test")
    assert list(translator.translate_iter("Hello"))[-1]=="你好"
    assert len(calls)==2 and "stream_options" not in calls[-1]
    client.close()


def test_translation_can_pick_up_saved_key_without_restart(monkeypatch):
    keys = ["first"]
    def respond(request):
        assert request.headers["Authorization"]=="Bearer "+keys[0]
        return httpx.Response(200,json={"choices":[{"message":{"content":"你好"}}]})
    client = openai.OpenAI(api_key="local",base_url="https://example.com/v1",
                         http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(translator_module,"make_openai_client",lambda *a,**k:client)
    monkeypatch.setattr(translator_module,"resolve_api_key",lambda name:keys[0])
    translator = Translator("https://example.com/v1","local","test",streaming=False,api_key_env="TEST_KEY")
    assert translator.translate("Hello")=="你好"
    keys[0] = "updated"
    assert list(translator.translate_iter("Hello"))[-1]=="你好"
    assert translator.with_target_language("ja")._api_key_env=="TEST_KEY"
    client.close()
