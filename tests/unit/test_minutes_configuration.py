import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import httpx
import pytest
from PyQt6.QtWidgets import QApplication
from config.settings import APIKeyConfigurationError, load_settings, save_settings
from llm.openai_compatible import OpenAICompatibleClient
from meeting.service import summary_failure_message
from meeting.summary import MinutesFormatError, parse_summary
from ui.settings_dialog import SettingsPanel
from ui.meeting_panel import MeetingPanel


def test_credential_mistaken_for_env_name_is_rejected_without_disclosure(tmp_path):
    settings = load_settings()
    mistaken_key = "sk-"+"test-credential-do-not-expose"
    settings["llm"]["api_key_env"] = mistaken_key
    path = tmp_path/"settings.yaml"
    for operation in (lambda:save_settings(settings,path),
                      lambda:OpenAICompatibleClient(settings["llm"]).chat([])):
        with pytest.raises(APIKeyConfigurationError) as error:
            operation()
        assert mistaken_key not in str(error.value)
        assert "DEEPSEEK_API_KEY" in str(error.value)
    assert not path.exists()


def test_missing_key_explains_environment_and_restart(monkeypatch):
    monkeypatch.delenv("MINUTES_TEST_KEY",raising=False)
    settings = dict(load_settings()["llm"],api_key_env="MINUTES_TEST_KEY")
    with pytest.raises(APIKeyConfigurationError) as error:
        OpenAICompatibleClient(settings).chat([])
    message = summary_failure_message(error.value)
    assert "MINUTES_TEST_KEY" in message and "重启" in message and "转写已保存" in message


def test_settings_ui_prevents_saving_key_as_env_name():
    app = QApplication.instance() or QApplication([])
    panel = SettingsPanel(load_settings())
    saved = []
    panel.changed.connect(saved.append)
    panel.key_env.setText("sk-"+"test-credential-do-not-expose")
    panel._save()
    assert not saved and "变量名" in panel.error.text()
    assert "sk-test" not in panel.error.text()
    panel.key_env.setText("DEEPSEEK_API_KEY")
    panel._save()
    assert saved[0]["llm"]["api_key_env"]=="DEEPSEEK_API_KEY"
    assert not panel.error.text()
    panel.close()
    app.processEvents()


def test_meeting_failure_is_displayed_once_for_current_and_history():
    app = QApplication.instance() or QApplication([])
    panel = MeetingPanel(load_settings())
    message = "纪要生成失败：未读取到 API 密钥。转写已保存。"
    meeting = {"id":"m","title":"测试","state":"completed","summary_error":message,
               "live_summary":"","final_summary":""}
    snapshot = {"current_id":"m","meetings":[meeting],"meeting":meeting,"status":message,
                "count":11,"speaker_warning":"","speakers":{},"rows":[]}
    panel.render(snapshot)
    assert panel.status.text().count(message)==1
    snapshot.update(current_id=None,status="历史会议")
    panel.render(snapshot)
    assert panel.status.text().count(message)==1
    assert "已保存 11 条" in panel.status.text()
    panel.close()
    app.processEvents()


@pytest.mark.parametrize("code,hint",[(401,"密钥验证失败"),(402,"余额不足"),(429,"频繁")])
def test_api_failure_has_actionable_safe_message(code,hint):
    response = httpx.Response(code,request=httpx.Request("POST","https://example.com"))
    error = httpx.HTTPStatusError("private-provider-detail",request=response.request,response=response)
    message = summary_failure_message(error)
    assert hint in message and "private-provider-detail" not in message


def test_invalid_summary_is_distinguished_from_configuration_failure():
    with pytest.raises(MinutesFormatError) as error:
        parse_summary("not JSON")
    assert "JSON" in summary_failure_message(error.value)
    assert "超时" in summary_failure_message(TimeoutError())
