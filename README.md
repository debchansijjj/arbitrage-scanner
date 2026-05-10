# Arbitrage Scanner

Кросс-биржевой сканер арбитражных возможностей для рынков предсказаний
(Polymarket, Kalshi, Manifold). Десктопное приложение на PySide6 с тёмной
"trading-terminal" темой, асинхронным бэкендом на asyncio/FastAPI и
плагин-стилем подключения новых бирж.

## Возможности

- Подключение к Polymarket (REST + WebSocket), Kalshi (REST) и Manifold (REST)
- Сбор живых котировок параллельно через asyncio
- Нормализация рынков в общий формат `Event`/`Outcome`
- Сопоставление событий через `rapidfuzz` + семантические эмбеддинги
  (`sentence-transformers`)
- Поиск арбитража: cross-exchange YES/NO pricing, проверка ликвидности,
  учёт комиссий
- GUI: сортируемая таблица, цветовая маркировка edge'а, окно настроек,
  окно логов, обновление в реальном времени
- Хранение: SQLite по умолчанию, опционально Postgres (через DSN)
- Алерты в Telegram при появлении возможности выше порога
- Headless-режим (без GUI) и отдельный FastAPI backend для интеграций

## Архитектура

```
+--------------------------+        +----------------------+
|        PySide6 GUI       | <----- |  asyncio Event Bus   |
|  (QAbstractTableModel,   |        |  (asyncio.Queue +    |
|   dark QSS, qasync loop) |        |   Qt signals bridge) |
+------------+-------------+        +----------+-----------+
             ^                                  |
             |                                  v
             |               +------------------+------------------+
             |               |        Arbitrage Engine             |
             |               |  (edge calc, liquidity, fees)       |
             |               +------------------+------------------+
             |                                  ^
             |                                  |
             |               +------------------+------------------+
             |               |   Event Matcher (rapidfuzz +        |
             |               |   sentence-transformers)            |
             |               +------------------+------------------+
             |                                  ^
             |                                  |
             |               +------------------+------------------+
             |               |   Collectors (plugin registry)      |
             |               |   Polymarket | Kalshi | Manifold    |
             |               +------------------+------------------+
             |                                  |
             v                                  v
        Telegram                            SQLAlchemy
        alerts                              (SQLite/Postgres)
```

## Установка

Требуется Python **3.11+**. Семантический matcher (sentence-transformers / PyTorch)
вынесен в опциональный экстрас `ml`, чтобы базовая установка не качала ~200 МБ Torch.

### Linux / macOS

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # базовая установка
# pip install -e ".[ml]"            # + семантический matcher
# pip install -e ".[postgres]"      # + asyncpg для Postgres
# pip install -e ".[all]"           # всё сразу
cp .env.example .env
```

### Windows (PowerShell, в один клик)

```powershell
git clone https://github.com/debchansijjj/arbitrage-scanner.git
cd arbitrage-scanner
powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1
# либо с семантическим matcher:
# powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 -WithML
.\.venv\Scripts\Activate.ps1
arb-scanner
```

Скрипт сам создаст `.venv\`, обновит `pip`/`wheel`/`setuptools`, поставит проект,
скопирует `.env.example` → `.env` и прогонит тесты.

### Windows (вручную)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip wheel setuptools
pip install -e ".[dev]"
copy .env.example .env
arb-scanner
```

CI прогоняет `pip install -e ".[dev]"` + `pytest` на матрице
`{windows-latest, ubuntu-latest} × {3.11, 3.12}` — так что установка под
Windows проверяется на каждом коммите.

## Запуск

GUI:
```bash
arb-scanner
```

Headless (без графики, только сбор + алерты):
```bash
arb-headless
```

Только FastAPI backend:
```bash
arb-backend
```

## Сборка под Windows (.exe)

```powershell
.\.venv\Scripts\Activate.ps1
pip install pyinstaller
.\scripts\build_windows.bat
# либо вручную:
pyinstaller --noconfirm --name ArbitrageScanner `
  --windowed `
  --add-data ".env.example;." `
  src\arbitrage_scanner\main.py
```

Артефакт: `dist\ArbitrageScanner\ArbitrageScanner.exe`.

## Лицензия

MIT.
