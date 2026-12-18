# Industrial Intelligence Platform

- Воспроизводимый симулятор 100 станков и версионированные контракты событий.
- Kafka topics для телеметрии, обслуживания и предсказаний; независимые consumer groups.
- Идемпотентная PostgreSQL-схема и отдельные DB Writer / Predictor / Prediction Writer.
- Airflow-управляемый PostgreSQL → ClickHouse batch loader с repeatable-read snapshot и атомарной заменой raw-таблиц.
- CatBoost training pipeline, manifest и явное ручное одобрение модели.
- Derived/rolling features с event-time семантикой; Feast FeatureView для онлайн-хранилища.
- ClickHouse/dbt модели, Streamlit dashboard, MLflow, Prometheus и Grafana.

## Быстрый старт

Требуются Docker Compose v2 и Python 3.11+. AI4I CSV ожидается по пути `data/raw/ai4i2020.csv` (локальный каталог data исключён из Git).

```bash
cp .env.example .env
python -m venv .venv
. .venv/bin/activate
pip install -e '.[training,dev]'
python -m app.train --data data/raw/ai4i2020.csv
```

Обучение создаёт модель-кандидат под `models/candidates/ai4i-catboost`.

```bash
python -m app.train --data data/raw/ai4i2020.csv --approve
docker compose up --build -d
```

Сервисы:

| Компонент | URL/порт |
|---|---|
| Streamlit | http://localhost:8501 |
| MLflow | http://localhost:5000 |
| Airflow | http://localhost:8080 |
| Prometheus | http://localhost:9090 |
| Grafana (admin / значение `GRAFANA_PASSWORD`) | http://localhost:3000 |
| Kafka | localhost:9092 |
| PostgreSQL | localhost:5432 |
| ClickHouse HTTP | http://localhost:8123 |
| Redis | localhost:6379 |

Остановка: `docker compose down`; с удалением локальных данных: `docker compose down -v`.

## Обучение и ручное одобрение

`python -m app.train` исключает диагностические поля AI4I, использует категориальный `Type`, derived features и стратифицированное разбиение. Модель и manifest сначала сохраняются как candidate и логируются в MLflow. Флаг `--approve` — отдельное явное действие, копирующее candidate в `models/approved`, откуда Predictor загружает модель. Сгенерированные предсказания нигде не считаются ground truth.

## Проверки

```bash
pytest
ruff check app tests
docker compose config
```

Airflow запускается локально в Compose; DAG `industrial_intelligence_batch` запускается вручную и последовательно выполняет PostgreSQL -> ClickHouse snapshot, `dbt build` и обучение кандидата. Raw-таблицы в ClickHouse заменяются по одной атомарно только после полной загрузки staging-таблицы. Первая загрузка произойдёт при ручном запуске DAG

## Feature Store

Feature definitions находятся в `feature_repo/`; Redis — Online Store, а dbt/ClickHouse формирует offline исторические таблицы. Для Feast materialization подготовленный срез экспортируется как `data/feast/offline/machine_features.parquet`
