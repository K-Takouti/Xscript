"""Shared workbench styling; colors describe roles, never concrete model classes."""

from PyQt6.QtGui import QColor, QPalette

from .presentation import ModuleRole

ROLE_COLORS = {
    ModuleRole.COMPONENT: "#56677b",
    ModuleRole.INSTRUMENT: "#1764aa",
    ModuleRole.SETUP: "#13786d",
    ModuleRole.EXPERIMENT: "#6949a5",
    ModuleRole.MODEL: "#27604b",
    ModuleRole.ATOM: "#95531c",
    ModuleRole.SEQUENCE: "#8c427b",
    ModuleRole.PULSE: "#8c427b",
    ModuleRole.SETTINGS: "#56677b",
}


def apply_workbench_theme(widget):
    palette = widget.palette()
    for role, color in (
        (QPalette.ColorRole.Window, "#f3f5f7"),
        (QPalette.ColorRole.WindowText, "#243347"),
        (QPalette.ColorRole.Base, "#ffffff"),
        (QPalette.ColorRole.Text, "#243347"),
        (QPalette.ColorRole.Button, "#ffffff"),
        (QPalette.ColorRole.ButtonText, "#243347"),
        (QPalette.ColorRole.Highlight, "#176f68"),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
    ):
        palette.setColor(role, QColor(color))
    widget.setPalette(palette)
    widget.setStyleSheet("""
        QWidget { font-size: 13px; }
        QLabel { background: transparent; }
        QLabel#app_title { font-size: 25px; font-weight: 600; }
        QLabel#module_title { font-size: 23px; font-weight: 600; }
        QLabel#section_title { font-weight: 600; margin-top: 8px; }
        QLabel[muted="true"] { color: #647286; }
        QLabel#role_badge { font-size: 11px; font-weight: 600; padding: 4px 8px; }
        QTabWidget::pane { border: 1px solid #dce2e8; border-radius: 8px; }
        QTabBar::tab { padding: 11px 16px; margin-right: 4px; }
        QTabBar::tab:selected { background: #ffffff; border-bottom: 3px solid #176f68; }
        QTreeWidget { border: none; background: #edf1f4; padding: 8px; }
        QTreeWidget::item { padding: 7px 3px; border-radius: 4px; }
        QTreeWidget::item:selected { background: #dcebe8; color: #163f3a; }
        QScrollArea { border: none; }
        QWidget#module_page { background: #ffffff; }
        QFrame#module_card { background: #ffffff; border: 1px solid #dce2e8;
                             border-radius: 8px; }
        QFrame#parameter_card { background: #f7f9fa; border: 1px solid #e1e6eb;
                               border-radius: 8px; }
        QLineEdit, QComboBox { background: #ffffff; border: 1px solid #cbd4df;
                              border-radius: 5px; padding: 6px; min-height: 19px; }
        QLineEdit:focus, QComboBox:focus { border-color: #176f68; }
        QLineEdit[invalid="true"] { border: 2px solid #b23e3e; }
        QPushButton { padding: 7px 12px; border: 1px solid #cbd4df;
                      border-radius: 5px; background: #ffffff; }
        QPushButton:hover { background: #edf4f3; border-color: #8daea9; }
        QPushButton:disabled { color: #8994a1; background: #edf0f3; }
        QPushButton#module_link { text-align: left; font-weight: 600; border: none;
                                 padding-left: 0; background: transparent; }
        QPushButton#breadcrumb { color: #176f68; border: none; padding: 2px 0;
                                text-align: left; background: transparent; }
        QPushButton#run_button { background: #176f68; color: white; border-color: #176f68; }
        QPushButton#run_button:disabled { background: #9ab6b2; border-color: #9ab6b2; }
        QProgressBar { border: none; border-radius: 3px; background: #e0e6ec;
                       max-height: 6px; }
        QProgressBar::chunk { background: #176f68; border-radius: 3px; }
        QLabel#error { color: #a53131; background: #fff0ef; padding: 8px; }
        QSplitter::handle { background: #e1e6eb; width: 1px; }
    """)
