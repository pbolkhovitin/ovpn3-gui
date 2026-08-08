# OpenVPN3 GUI — Доработка UI под спецификацию OpenVPN Connect v3.9.0 (Dark Theme)

> **Статус: ВЫПОЛНЕНО.** Все 9 задач реализованы subagent-driven (коммиты 927a86e…cb14b3d). `91 passed`, ruff чист, offscreen smoke без ошибок. Ручной GNOME-чек-лист — на пользователе.

> **Исполнение:** subagent-driven, свежий саб-агент на задачу, ревью между задачами. Спека: `openvpn_connect_ui_spec.md`.

**Цель:** перевести текущее приложение (светлое, 760×480, список конфигов) в компактный тёмный UI **380×680** по дизайн-системе спецификации: экранная навигация (drawer), «Ready to connect», Switch Profile, Settings/Appearance, Log viewer, Edit Profile, пустые экраны Proxies/Certificates. URL/Cloud-подключение — заглушка, остальное — рабочее.

**Технологии:** PySide6 6.11 (в проекте). Backend-слои (CLI для конфигов, D-Bus для сессий/статуса/auth) не меняются по архитектуре — меняется только UI-слой и пара методов доступа к данным.

---

## Решения (согласованы)
1. **Экранный стек**: `MainWindow` (380×680) = header-action-bar + `QStackedWidget` + drawer-оверлей. Базовый `Screen(QWidget)` с `title` и `back_to`.
2. **Дизайн-система** — токены из спеки, QSS из палитры: `build_qss(palette)`. Три темы: dark (спека), light, system (`QStyleHints.colorScheme()`, Qt 6.5+).
3. **«Ready to connect»** показывает **активный профиль** = конфиг с `last_used`. Switch Profile = bottom-sheet с радио-списком.
4. **Log screen** читает `~/.cache/ovpn3-gui.log` (tail + follow `QFileSystemWatcher`), Pause, Export File.
5. **Edit Profile**: имя (переименование = remove+import), Server Hostname/Username — read-only из `config-dump`, Private Key Password — поле с 👁 (не персистим в открытом виде), Profile ID = путь конфига. URL/Cloud и Server Override — заглушки.

---

## Decision branches

> Все ветки пройдены в grill-сессии `ovpn3-ui-spec` (см. `~/.grill_sessions/ovpn3-ui-spec.json`).

- [x] **D1 (choice)**: Логи — **локальный `~/.cache/ovpn3-gui.log`** (tail + QFileSystemWatcher). LogForward в v27 не подтверждён — отдельная задача.
- [x] **D2 (trade-off)**: Пароль ключа — **только префилл текущей сессии** (без персиста; QSettings отклонён как открытый текст). Escape hatch: `secretstorage`/keyring отдельной задачей.
- [x] **D3 (choice)**: Активный профиль — **конфиг с `last_used`**, иначе первый; явный выбор через Switch Profile персистится в `QSettings("active_profile")`.
- [x] **D4 (choice)**: Тема «System» — **`QStyleHints.colorScheme()`** (нативный Qt), без парсинга GTK.
- [x] **D5 (choice)**: Switch Profile — **только смена выбранного профиля**, без автодисконнекта (VPN остаётся в фоне).
- [x] **D6 (choice)**: URL и Cloud ID — **заглушки** (тост); URL-скачивание отдельной задачей.
- [x] **D7 (choice)**: Device ID — **генерируемый UUID в `QSettings("device_id")`** (не /etc/machine-id — privacy).
- [x] **D8 (choice)**: Окно — **фиксированный 380×680** (`setFixedSize`).
- [x] **D9 (choice)**: Подтверждение при отключении — **окно и трей**, по умолчанию OFF; «Disconnect on quit» не затрагивается.
- [x] **D10 (open)**: Server Override — **read-only заглушка** в v1; `SetOverride` отдельной задачей.

---

## Task 1: Дизайн-система (style.py)
- `src/ovpn_gui/ui/style.py` переписать: палитры `dark`/`light`/`system` (токены спеки: `#10121D` bg, `#1D202F` card, `#2D3247` element/border, `#1E5AD0` primary, `#FFFFFF` text, `#C4C9D8` text2, `#6C7289` muted, `#D01E3C` error), `build_qss(palette)` с типом `Theme = dict[str, str]`. Типографика (Inter/Roboto→Cantarell/Noto Sans; моно JetBrains Mono/Consolas), радиусы (карточки 16px, кнопки/инпуты 8px, pill 50%). Селекторы: `Card`, `SectionButton`, `PillButton`, `QPlainTextEdit#log`, toggle, FAB.
- Тест `tests/test_style.py`: палитра содержит все токены; build_qss содержит HEX; `light` имеет свои значения.

## Task 2: Экранный каркас + навигация + drawer
- `src/ovpn_gui/ui/widgets.py` (NEW): `Card`, `SectionButton`, `PillButton`, `CopyField`, `Toggle` (QCheckBox+QSS), `StatusDot` (цветной кружок).
- `src/ovpn_gui/ui/main_window.py` переписать: 380×680, HeaderBar (≡/←, title, 🏠, контекстная), `QStackedWidget`, навигация `push/pop/show_home`, `Drawer` (§3.2: Menu + Home/Proxies/Certificates & Tokens/Settings/Help + версия). closeEvent→трей сохранить (D6).
- Тест `tests/test_app_ui.py` обновить: push/pop, drawer открытие/закрытие, заголовок.

## Task 3: Ready to connect + активный профиль
- `src/ovpn_gui/ui/screens.py` (NEW): `ReadyScreen` (§3.3) — «Ready to connect», карточка профиля (StatusDot, заголовок `server [name]`, подзаголовок), Connect/Disconnect primary, Switch Profile pill.
- `src/ovpn_gui/controller.py`: `active_profile() -> ConfigInfo | None` (конфиг с last_used).
- Тест `tests/test_screens.py`: карточка, StatusDot по stateChanged, пусто→Home.

## Task 4: Home + Switch Profile sheet
- `src/ovpn_gui/ui/switch_profile_sheet.py` (NEW): bottom-sheet (§3.8), радио-список, Select.
- `HomeScreen` (§3.1): URL/Cloud инпут + Continue (заглушка), Upload File (☁️↑) → импорт.
- Тесты: список из конфигов, Select устанавливает активный, Upload открывает импорт.

## Task 5: Пустые экраны + Settings
- `EmptyScreen` (§3.4) для Proxies/Certificates + FAB.
- `SettingsScreen` (§3.5): Device ID (`/etc/machine-id` + copy), подразделы (General, Launch Preferences, Appearance→рабочий, Advanced, Software Update с версией), Disconnect Shortcut (stub).
- Тесты: Appearance ведёт на экран, Device ID копируется.

## Task 6: Appearance + темы + подтверждение отключения
- `AppearanceScreen` (§3.6): карточки System/Light/Dark, `QSettings("theme")`, применение `build_qss` на QApplication; toggle `confirm_disconnect`.
- При toggle on — Disconnect через `QMessageBox`.
- Тесты: смена темы, персист.

## Task 7: Log viewer
- `LogScreen` (§3.7): моноширинный `QPlainTextEdit#log`, tail `~/.cache/ovpn3-gui.log`, follow `QFileSystemWatcher`, Pause, Export File.
- Тест с temp-логом.

## Task 8: Edit Profile
- `EditProfileScreen` (§3.9): Profile Name (rename=remove+import), Server Hostname ro, Server Override ro (stub), Username ro, Private Key Password (👁, префилл auth-диалога без персиста), Profile ID+copy, Save Changes.
- `ConfigDBusClient.fetch(path)` (метод `Fetch` на объекте конфига) + парсинг remote/auth-user-pass. `controller.rename_config()`.
- `auth_dialog.py`: параметр `default_password`.
- Тесты: fetch/parse, rename.

## Task 9: Интеграция app.py + верификация
- Пересборка `AppBundle`: стек, drawer, sheet, wiring (configListChanged/stateChanged/statsUpdated/deviceChanged/ipChanged/error/authRequired). Трей не меняется.
- `pytest -q` все зелёные, offscreen smoke, ручной чек-лист.

---

## Риски
1. Ширина 380px — переносы текста, компактные отступы.
2. Rename — через remove+import (D-Bus Remove отлажен).
3. Пароль ключа — только префилл сессии, не хранить открыто.
4. Log — лог приложения (работает); LogForward позже.
5. Device ID — `/etc/machine-id`.
