# Industrial Intelligence Platform

Учебный прототип predictive maintenance на базе AI4I 2020: генератор телеметрии 100 виртуальных станков, CatBoost Predictor и Streamlit dashboard. Data Generator и Predictor — отдельные модули одного Python-приложения; Docker Compose запускает приложение в одном контейнере.

## Архитектура

```text
Streamlit UI → Simulation → TelemetryEvent → Predictor → CatBoost
       ↑                                           │
       └────────── состояние и результаты ─────────┘
```

- `src/industrial_intelligence/simulation.py` — независимые состояния станков, виртуальное время и воспроизводимые события.
- `src/industrial_intelligence/schemas.py` — JSON-контракты телеметрии и прогноза.
- `src/industrial_intelligence/predictor.py` — загрузка сохранённой модели, derived-признаки и inference.
- `app/streamlit_app.py` — управление шагами симуляции и визуализация.
- `models/` — CatBoost `.cbm` и manifest с версией модели, признаками, порогом и версиями пакетов.

Предсказание не меняет операционное состояние оборудования. Износ инструмента ограничен диапазоном 0–253 минут; при достижении 253 событие сохраняет граничное значение, затем симулятор выполняет обслуживание и сбрасывает износ на следующий шаг. Один клик генерирует ровно 100 событий с общим виртуальным timestamp, шаг времени — одна минута. Streamlit хранит состояние в пользовательской сессии, историю ограничивает последними 500 записями.

Подробное описание контракта, модели, воспроизводимости и ограничений: [`docs/stages/01-bootstrap.md`](docs/stages/01-bootstrap.md).

## Запуск через Docker Compose

Требуется Docker Engine и Docker Compose plugin.

```bash
cp .env.example .env
docker compose up --build
```

Откройте [http://localhost:8501](http://localhost:8501). Для остановки используйте `Ctrl+C` (или `docker compose down`). `.env` задаёт seed и начало виртуального времени; при одинаковом seed последовательность симуляции воспроизводима.

## Локальный запуск

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src streamlit run app/streamlit_app.py
```

## Экспорт модели

Файл модели уже входит в репозиторий в `models/catboost_baseline.cbm`. Для воспроизводимого экспорта (требуется исходный CSV и установленные зависимости):

```bash
python scripts/export_baseline.py
```

Экспорт использует seed 42, train split baseline и гиперпараметры из `notebooks/02_baseline.ipynb`. Приложение загружает готовый артефакт и **не обучает модель при запуске**. Используемые признаки: `Type`, пять физических измерений, `temperature_delta`, `mechanical_power`, `wear_torque`. Threshold — 0.30. Идентификаторы и диагностические флаги исключены.

## Тесты

```bash
PYTHONPATH=src python -m pytest -q
```

Тесты проверяют контракт событий, воспроизводимость и независимость RNG, минутное виртуальное время, lifecycle износа, преобразование признаков и загрузку модели, а также отсутствие новых событий при обычном rerun Streamlit.

## Ограничения

AI4I 2020 синтетический; симулятор демонстрационный и не является цифровым двойником. Датасет не содержит настоящей последовательной истории. Результат CatBoost — риск-оценка, не подтверждение фактического отказа; её качество на созданной симуляции отдельно не валидировалось. Хранение данных ограничено сессией Streamlit; Kafka, база данных и отдельный API в этот этап не входят.
