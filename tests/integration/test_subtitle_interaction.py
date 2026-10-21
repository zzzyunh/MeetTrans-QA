import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import torch  # noqa: F401 -- load native Torch libraries before Qt on Windows
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from config.settings import load_settings
from subtitle_overlay import ChatMessage
from subtitle_window import SubtitleWindow, DEFAULT_SUBTITLE_WIN_SETTINGS
from ui.answer_overlay import AnswerOverlay


def test_subtitle_hover_copy_freezes_visible_text_and_prepares_question():
    app = QApplication.instance() or QApplication([])
    main = AnswerOverlay(load_settings())
    # Older translation-only settings must still display the original.
    subtitle = SubtitleWindow({"lines": [dict(DEFAULT_SUBTITLE_WIN_SETTINGS["lines"][1])]})
    subtitle.ask_requested.connect(main.prepare_question)
    submissions = []
    main.ask_requested.connect(submissions.append)
    subtitle.show()
    subtitle._set_hovered(False)
    subtitle._insert_sentence("What is the threshold?", {"zh": "阈值是多少？"})
    app.processEvents()
    assert subtitle._text_widgets[0]._text == "What is the threshold?"
    assert subtitle._text_widgets[1]._text == "阈值是多少？"
    subtitle._set_hovered(True)
    subtitle._on_auto_hide_timeout()
    assert not subtitle._is_hidden_by_timeout
    assert not subtitle._auto_hide_timer.isActive()
    subtitle._insert_sentence("Next sentence", {"zh": "下一句"})
    assert subtitle._text_widgets[0]._text == "What is the threshold?"
    for button, expected in zip(subtitle._copy_buttons, ["What is the threshold?", "阈值是多少？",
                                                        "What is the threshold?\n阈值是多少？"]):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert app.clipboard().text() == expected
    QTest.mouseClick(subtitle._ask_button, Qt.MouseButton.LeftButton)
    assert main.input.text() == "What is the threshold?"
    assert main.tabs.currentIndex() == 0
    assert submissions == []  # Preparing a question must not submit it automatically.
    main._ask()
    assert submissions == ["What is the threshold?"]
    subtitle._set_hovered(False)
    assert subtitle._display_original == "Next sentence"
    assert subtitle._auto_hide_timer.isActive()
    subtitle.clear()
    assert subtitle._display_original == ""
    assert not subtitle._ask_button.isEnabled()
    subtitle.hide()
    main.hide()
    subtitle.deleteLater()
    main.deleteLater()
    app.processEvents()


def test_history_hover_copies_streaming_translation_and_original():
    app = QApplication.instance() or QApplication([])
    message = ChatMessage(1, "12:00", "How does <retrieval> work?", "en", 100)
    message.show()
    QApplication.sendEvent(message, QEvent(QEvent.Type.Enter))
    assert all(not button.isHidden() for button in message._copy_buttons)
    message.update_streaming("检索如何")
    QTest.mouseClick(message._copy_buttons[1], Qt.MouseButton.LeftButton)
    assert app.clipboard().text() == "检索如何"
    message.set_translation("检索如何工作？", 200)
    QTest.mouseClick(message._copy_buttons[2], Qt.MouseButton.LeftButton)
    assert app.clipboard().text() == "How does <retrieval> work?\n检索如何工作？"
    questions = []
    message.ask_requested.connect(questions.append)
    QTest.mouseClick(message._ask_button, Qt.MouseButton.LeftButton)
    assert questions == ["How does <retrieval> work?"]
    QApplication.sendEvent(message, QEvent(QEvent.Type.Leave))
    assert all(button.isHidden() for button in message._copy_buttons)
    message.hide()
    message.deleteLater()
    app.processEvents()
