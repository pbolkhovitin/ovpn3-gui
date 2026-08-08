"""QSS «под Windows 11»: светлая тема, акцент #0F6CBD, скругления.

Полный Windows-вид на GNOME недостижим (декорации окон делает WM), поэтому
стилизуется контентная часть окна и виджеты.
"""

ACCENT = "#0F6CBD"

QSS = f"""
QWidget {{
    background-color: #FAFAFA;
    color: #1B1B1B;
    font-family: "Segoe UI", "Cantarell", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow {{
    background-color: #F3F3F3;
}}
QFrame#panel, QWidget#card {{
    background-color: #FFFFFF;
    border: 1px solid #E1E1E1;
    border-radius: 6px;
}}
QListWidget {{
    background-color: #FFFFFF;
    border: 1px solid #E1E1E1;
    border-radius: 6px;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-radius: 4px;
    margin: 1px;
}}
QListWidget::item:hover {{
    background-color: #F0F6FC;
}}
QListWidget::item:selected {{
    background-color: {ACCENT};
    color: #FFFFFF;
}}
QPushButton {{
    background-color: {ACCENT};
    color: #FFFFFF;
    border: none;
    border-radius: 4px;
    padding: 6px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #1868B0;
}}
QPushButton:pressed {{
    background-color: #0A5A9E;
}}
QPushButton:disabled {{
    background-color: #C6C6C6;
}}
QPushButton#secondary {{
    background-color: #FFFFFF;
    color: #1B1B1B;
    border: 1px solid #C6C6C6;
}}
QPushButton#secondary:hover {{
    background-color: #F0F6FC;
}}
QLabel#status {{
    font-size: 15px;
    font-weight: 600;
}}
QLabel#metric {{
    color: #616161;
    font-size: 12px;
}}
QLineEdit {{
    background-color: #FFFFFF;
    border: 1px solid #C6C6C6;
    border-radius: 4px;
    padding: 6px 8px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus {{
    border-color: {ACCENT};
}}
QStatusBar {{
    background-color: #F3F3F3;
    color: #616161;
}}
QMenu {{
    background-color: #FFFFFF;
    border: 1px solid #E1E1E1;
    border-radius: 6px;
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background-color: #F0F6FC;
}}
QMenu::item:disabled {{
    color: #9A9A9A;
}}
"""
