"""Диалог авторизации: username/password (+ поля для dynamic challenge/OTP)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from ..dbus_client import AuthRequest


class AuthDialog(QDialog):
    """Строит поля по элементам AuthRequest (name, prompt, hidden)."""

    def __init__(self, req: AuthRequest, parent=None, default_password: str | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Авторизация — {req.session_name}")
        self.setMinimumWidth(360)

        self._edits: dict[str, QLineEdit] = {}

        layout = QVBoxLayout(self)
        hint = QLabel("Сессия требует ввода учётных данных:")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        prefilled = False
        for _group, _typ, _idx, name, prompt, hidden in req.elements:
            edit = QLineEdit()
            if hidden:
                edit.setEchoMode(QLineEdit.Password)
            edit.setPlaceholderText(prompt)
            if not prefilled and hidden and default_password:
                edit.setText(default_password)
                prefilled = True
            form.addRow(prompt if prompt else name, edit)
            self._edits[name] = edit
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        first = self._edits.get("username")
        if first is not None:
            first.setFocus()

    def values(self) -> dict[str, str]:
        return {name: edit.text() for name, edit in self._edits.items()}
