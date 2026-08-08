"""Главное окно: список конфигов, панель подключения, кнопки. X -> трей."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..models import ConfigInfo, ConnectionState
from .tray import _state_icon, _LABELS


def _fmt_bytes(n: int) -> str:
    n = max(n, 0)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} ТБ"


class MainWindow(QMainWindow):
    connectRequested = Signal(str)
    disconnectRequested = Signal(str)
    restartRequested = Signal(str)
    importRequested = Signal(str, str)
    removeRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("OpenVPN3")
        self.resize(760, 480)

        self._configs: dict[str, ConfigInfo] = {}
        self._states: dict[str, ConnectionState] = {}
        self._active: str | None = None
        self._quit_enabled = False

        self._build_ui()

    def _build_ui(self) -> None:
        splitter = QSplitter(Qt.Horizontal, self)
        splitter.addWidget(self._build_configs_panel())
        splitter.addWidget(self._build_status_panel())
        splitter.setSizes([300, 460])
        self.setCentralWidget(splitter)
        self.statusBar().showMessage("Готово")

    def _build_configs_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("Конфигурации"))

        self._list = QListWidget()
        self._list.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self._list)

        self._btn_import = QPushButton("Импортировать .ovpn...")
        self._btn_import.clicked.connect(self._on_import_clicked)
        layout.addWidget(self._btn_import)
        return panel

    def _build_status_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)

        title = QLabel("Подключение")
        title.setObjectName("status")
        layout.addWidget(title)

        self._lbl_name = QLabel("—")
        self._lbl_name.setObjectName("status")
        layout.addWidget(self._lbl_name)

        grid = QVBoxLayout()
        self._lbl_state = self._metric_label("Статус: —")
        self._lbl_device = self._metric_label("Устройство: —")
        self._lbl_ip = self._metric_label("IP-адрес: —")
        self._lbl_uptime = self._metric_label("Время: —")
        self._lbl_in = self._metric_label("Входящий трафик: —")
        self._lbl_out = self._metric_label("Исходящий трафик: —")
        grid.addWidget(self._lbl_state)
        grid.addWidget(self._lbl_device)
        grid.addWidget(self._lbl_ip)
        grid.addWidget(self._lbl_uptime)
        grid.addWidget(self._lbl_in)
        grid.addWidget(self._lbl_out)
        layout.addLayout(grid)
        layout.addStretch(1)

        btns = QHBoxLayout()
        self._btn_connect = QPushButton("Подключить")
        self._btn_connect.clicked.connect(self._on_connect_clicked)
        self._btn_disconnect = QPushButton("Отключить")
        self._btn_disconnect.clicked.connect(self._on_disconnect_clicked)
        self._btn_disconnect.setObjectName("secondary")
        self._btn_restart = QPushButton("Перезапустить")
        self._btn_restart.clicked.connect(self._on_restart_clicked)
        self._btn_restart.setObjectName("secondary")
        self._btn_remove = QPushButton("Удалить")
        self._btn_remove.clicked.connect(self._on_remove_clicked)
        self._btn_remove.setObjectName("secondary")
        btns.addWidget(self._btn_connect)
        btns.addWidget(self._btn_disconnect)
        btns.addWidget(self._btn_restart)
        btns.addWidget(self._btn_remove)
        layout.addLayout(btns)

        self._refresh_buttons()
        return panel

    def _metric_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("metric")
        return lbl

    # ---- внешние слоты ----
    def on_configs(self, configs: list[ConfigInfo]) -> None:
        self._configs = {c.name: c for c in configs}
        self._list.blockSignals(True)
        self._list.clear()
        for c in configs:
            item = QListWidgetItem(c.name)
            state = self._states.get(c.name, ConnectionState.DISCONNECTED)
            item.setIcon(_state_icon(state))
            self._list.addItem(item)
        self._list.blockSignals(False)
        if self._active not in self._configs:
            self._active = None
        self._refresh_buttons()

    def on_state(self, name: str, state: ConnectionState) -> None:
        self._states[name] = state
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.text() == name:
                item.setIcon(_state_icon(state))
                break
        if name == self._active:
            label = _LABELS.get(state, state.value)
            self._lbl_state.setText(f"Статус: {label}")
            self._lbl_name.setText(name)
        self._refresh_buttons()

    def on_stats(self, name: str, stats: dict) -> None:
        if name != self._active:
            return
        self._lbl_in.setText(f"Входящий трафик: {_fmt_bytes(stats.get('BYTES_IN', 0))}")
        self._lbl_out.setText(f"Исходящий трафик: {_fmt_bytes(stats.get('BYTES_OUT', 0))}")

    def on_error(self, msg: str) -> None:
        self.statusBar().showMessage(msg, 6000)

    def on_device(self, name: str, device: str) -> None:
        if name == self._active:
            self._lbl_device.setText(f"Устройство: {device or '—'}")

    def on_ip(self, name: str, ip: str) -> None:
        if name == self._active:
            self._lbl_ip.setText(f"IP-адрес: {ip or '—'}")

    # ---- внутренние слоты ----
    def _on_selection(self) -> None:
        selected = self._list.selectedItems()
        if not selected:
            return
        name = selected[0].text()
        self._active = name
        state = self._states.get(name, ConnectionState.DISCONNECTED)
        self._lbl_name.setText(name)
        self._lbl_state.setText(f"Статус: {_LABELS.get(state, state.value)}")
        self._lbl_device.setText("Устройство: —")
        self._lbl_ip.setText("IP-адрес: —")
        self._lbl_in.setText("Входящий трафик: —")
        self._lbl_out.setText("Исходящий трафик: —")
        self._refresh_buttons()

    def _on_connect_clicked(self) -> None:
        if self._active:
            self.connectRequested.emit(self._active)

    def _on_disconnect_clicked(self) -> None:
        if self._active:
            self.disconnectRequested.emit(self._active)

    def _on_restart_clicked(self) -> None:
        if self._active:
            self.restartRequested.emit(self._active)

    def _on_remove_clicked(self) -> None:
        if not self._active:
            return
        if QMessageBox.question(
            self, "Удалить конфиг", f"Удалить «{self._active}»?"
        ) == QMessageBox.Yes:
            self.removeRequested.emit(self._active)

    def _on_import_clicked(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импортировать .ovpn", "", "OpenVPN (*.ovpn *.conf)")
        if not path:
            return
        name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        new_name, ok = QInputDialog.getText(self, "Имя конфига", "Название:", text=name)
        if ok and new_name.strip():
            self.importRequested.emit(path, new_name.strip())

    def _refresh_buttons(self) -> None:
        state = self._states.get(self._active or "", ConnectionState.DISCONNECTED)
        has_active = self._active is not None
        self._btn_connect.setEnabled(
            has_active and state in (
                ConnectionState.DISCONNECTED, ConnectionState.ERROR,
            )
        )
        # Отключиться можно и из AUTH_REQUIRED (прервать авторизацию), и из ERROR.
        self._btn_disconnect.setEnabled(
            has_active and state in (
                ConnectionState.CONNECTED, ConnectionState.CONNECTING,
                ConnectionState.AUTH_REQUIRED, ConnectionState.DISCONNECTING,
                ConnectionState.ERROR,
            )
        )
        self._btn_restart.setEnabled(
            has_active and state in (
                ConnectionState.CONNECTED, ConnectionState.CONNECTING,
            )
        )
        self._btn_remove.setEnabled(has_active)

    # ---- сворачивание в трей (D6) ----
    def set_quit_enabled(self, enabled: bool) -> None:
        self._quit_enabled = enabled

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._quit_enabled:
            event.accept()
            return
        event.ignore()
        self.hide()

    def show_window(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
