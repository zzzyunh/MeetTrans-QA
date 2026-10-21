"""Shared light theme for the copilot and application settings."""

LIGHT_THEME = """
    QWidget { background: #ffffff; color: #253047;
        font-family: 'Microsoft YaHei', 'Segoe UI'; font-size: 13px; }
    QLabel { background: transparent; }
    QLabel[role="muted"] { color: #798398; }
    QLabel[role="heading"] { font-size: 24px; font-weight: 600; color: #172033; }
    QPlainTextEdit, QTextEdit, QLineEdit, QListWidget, QComboBox, QSpinBox, QDoubleSpinBox {
        background: #fafbfc; border: 1px solid #e1e6ed; border-radius: 8px;
        padding: 8px; selection-background-color: #dce8ff; selection-color: #172033; }
    QPlainTextEdit:focus, QTextEdit:focus, QLineEdit:focus, QComboBox:focus {
        border-color: #7b9dd8; background: #ffffff; }
    QPushButton { background: #ffffff; border: 1px solid #dfe5ed;
        border-radius: 7px; padding: 8px 14px; color: #47536a; }
    QPushButton:hover { background: #f0f4fa; border-color: #bacbe3; }
    QPushButton:pressed { background: #e8eef8; }
    QPushButton:disabled { color: #a7afbc; background: #f7f8fa; }
    QPushButton[role="primary"] { background: #356be5; color: #ffffff; border-color: #356be5; }
    QPushButton[role="primary"]:hover { background: #285bd0; }
    QTabWidget::pane { border: 1px solid #e8ecf2; border-radius: 10px; top: -1px; }
    QTabBar::tab { background: #ffffff; color: #7a8496; padding: 12px 17px;
        border-bottom: 2px solid transparent; }
    QTabBar::tab:selected { color: #356be5; border-bottom-color: #356be5; }
    QTabBar::tab:hover { background: #f7f9fc; }
    QListWidget::item { padding: 7px; border-radius: 5px; }
    QListWidget::item:selected { background: #eaf0fc; color: #253047; }
    QGroupBox { border: 1px solid #e5eaf1; border-radius: 8px; margin-top: 14px; padding-top: 12px; }
    QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
    QScrollArea { border: none; }
    QScrollBar:vertical { background: #f8f9fb; width: 8px; margin: 0; }
    QScrollBar::handle:vertical { background: #cfd7e3; border-radius: 4px; min-height: 25px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QToolTip { background: #ffffff; color: #253047; border: 1px solid #dfe5ed; padding: 6px; }
"""
