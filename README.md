# OpenVPN3 GUI

Tray-клиент для OpenVPN3 Linux с UX классического OpenVPN GUI для Windows:
сворачивание в трей, иконка-статус, нотификации, список конфигов,
Connect/Disconnect/Restart, диалог авторизации.

## Требования
- Linux (проверено на Fedora 44, GNOME Wayland)
- `openvpn3` (v27.x) — установлен и доступен текущему пользователю
- Python ≥ 3.11
- На GNOME Wayland — расширение трея (StatusNotifierItem / AppIndicator),
  например `status-tray@keithvassallo.com` или `ubuntu-appindicators`

## Установка
```bash
pip install -e .
```
Консольный скрипт ставится в `~/.local/bin/ovpn3-gui`.

## Запуск
```bash
ovpn3-gui            # окно + трей
ovpn3-gui --autostart  # сразу в трей (используется автозапуском)
```

## Отладка
```bash
ovpn3-gui --debug                 # подробный вывод в консоль
ovpn3-gui --log-file /tmp/gui.log # свой путь файла лога
```
Подробный лог всегда пишется в `~/.cache/ovpn3-gui.log` (не зависит от `--debug`):
D-Bus-операции (NewTunnel/Connect/Disconnect/status), переходы состояний,
auth-запросы, CLI-команды и ошибки. Пароли в лог не попадают.

## Использование
- **Импорт** — кнопка «Импортировать .ovpn...», профиль сохраняется постоянно
  (как в Windows OpenVPN GUI). При совпадении имени старый конфиг заменяется.
- **Подключение** — выберите конфиг, нажмите «Подключить». При запросе кредов
  появится диалог авторизации (username/password, поддержка dynamic challenge).
- **Трей** — клик ЛКМ показывает/скрывает окно; ПКМ — меню со статусом,
  быстрым Connect/Disconnect, списком конфигов, «Выход».
- **Сворачивание** — закрытие окна (X) прячет его в трей; выход — только через
  меню трея. В меню трея можно включить «Отключать VPN при выходе».
- **Автозапуск** — включается настройкой `~/.config/autostart/openvpn3-gui.desktop`.

## Архитектура
- **Конфиги** — через CLI `openvpn3` (`config-import/remove/list`).
- **Сессии, авторизация, статус** — через D-Bus `net.openvpn.v3.sessions`
  (`dbus-next`): `NewTunnel` → `UserInputQueueFetch/Provide` → `Connect`.
- **Статус** — опрос свойства `status` (машинные коды) раз в секунду;
  статистика — свойство `statistics`.

Причина отказа от CLI для сессий: `openvpn3 session-start` блокируется на
запросе кредов (TTY) и удаляет сессию при выходе процесса. Полный D-Bus-флоу
проверен эмпирически и документирован в
`docs/superpowers/plans/2026-08-08-ovpn3-gui.md`.

## Тесты
```bash
pytest
```
GUI-тесты запускаются в offscreen-режиме (`QT_QPA_PLATFORM=offscreen`).
