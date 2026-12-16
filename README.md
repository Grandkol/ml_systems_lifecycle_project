# ML Interview Assistant

Помощник для подготовки к собеседованиям по машинному обучению. Он отвечает на русском по конспекту из Obsidian. Если в конспекте не хватает сведений, помощник должен об этом сказать. Это путь А из задания, с локальной Qwen3-8B.

**Итог v6.** Docker smoke-test прошёл. На 18 вопросах Qwen без конспекта набрала 21/36 (58,33%), а версия с поиском по конспекту — 27/36 (75%). Выпуск заблокирован из-за результата ниже 80% и ложного отказа на одном вопросе. [Паспорт проекта](project_passport.md)

## Проверка без GPU

Команды рассчитаны на Linux или Ubuntu в WSL 2. Запускай их из корня проекта. В тестах модель подменяется, а проверка качества читает результаты сохранённых прогонов.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ci.txt
python -m unittest discover -s tests -v
python ci_gate.py
python monitor.py --csv examples/rag_v6_reviewed.csv
python -m pipeline.run examples/rag_v6_reviewed.csv
```

Последняя команда должна завершиться с кодом 1 и статусом BLOCKED. Код 2 означает, что во входных файлах есть ошибка или не хватает оценок. [Отчёт по v6](docs/evidence/gate_v6.json)

Чтобы увидеть успешное прохождение pipeline, запусти его на синтетическом примере. Он создаст тестовый манифест выпуска.

```bash
python -m pipeline.run examples/test_only.csv --output src/artifacts/demo
```

## Как формируется ответ

FastAPI проверяет тип и длину вопроса. Модель `intfloat/multilingual-e5-small` строит эмбеддинг, а FAISS находит четыре ближайших фрагмента конспекта. Qwen сначала решает, хватает ли найденного текста для ответа. При YES она формирует ответ, при NO сервис возвращает стандартный отказ. В baseline вопрос сразу поступает в Qwen без поиска по конспекту. [Вопросы для проверки](src/eval/cases_v2.jsonl) · [Рубрика](src/eval/rubric.md)

## Запуск с GPU

Сервис проверяли в Ubuntu под WSL 2 с Python 3.13, 32 ГБ ОЗУ и RTX 4090 с 24 ГиБ VRAM. Перед запуском освободи GPU, завершив ядро ноутбука с Qwen.

```bash
python3.13 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.docker.txt
python -m pip install mlflow
cp -n .env.example .env
```

В `.env` укажи `RAG_VERSION=rag_qwen_v6` и фактический путь к весам в `MODEL_PATH`, например `src/models/qwen3-8b`. Веса и локальные базы хранятся вне Git. Если моделей ещё нет, загрузи их из Hugging Face.

```bash
python - <<'PY'
from app import config
from huggingface_hub import snapshot_download

snapshot_download("Qwen/Qwen3-8B", local_dir=str(config.MODEL))
snapshot_download(config.EMBEDDING)
PY
```

Команда загружает доступные на момент запуска ревизии. Для точного повтора исходного эксперимента нужны те же снимки моделей. Шаблоны ответа и валидатора лежат в `src/prompts`. Файлы `chunks.jsonl` и `faiss.index` в `src/data/processed` образуют пару. Если их нужно пересоздать, сначала запусти [ноутбук нарезки конспекта](src/notebooks/chunking.ipynb), затем [ноутбук построения индекса](src/notebooks/embeddings.ipynb).

### FastAPI

```bash
python -m app.config
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

В другом терминале проверь доступность сервиса, версию и два запроса.

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/version
curl -sS http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":"Что такое Dropout?"}'
curl -i http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":42}'
```

`POST /ask` принимает поле `question`, по умолчанию до 2000 символов после удаления крайних пробелов. При HTTP 200 в ответе есть `answer`, `version` и `request_id`. Отказ из-за нехватки сведений тоже возвращается с кодом 200. Пустая строка и неверный тип дают 422 до вызова модели. [Swagger](http://127.0.0.1:8000/docs) · [Проверка из ноутбука](API_START.md)

### Docker

Останови локальный Uvicorn, прежде чем запускать контейнер на том же порту.

```bash
python docker_rag.py build
python docker_rag.py gpu
python docker_rag.py run
```

Во втором терминале проекта с активным `venv` запусти проверки.

```bash
python docker_rag.py smoke
python monitor.py
```

По умолчанию образ называется `ml-interview-assistant:local`. Контейнер читает веса, кэш Hugging Face, индекс, чанки и промпты с хоста. Сохрани логи перед остановкой, так как контейнер удаляется автоматически. [Сборка и запуск Docker](DOCKER_START.md)

### MLflow

Запусти локальный сервер в отдельном терминале. Для просмотра старых экспериментов нужны их база и артефакты. На чистом стенде появится новая история.

```bash
mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
```

При работающем Docker API выполни `python run_v6.py`. Если часть ответов осталась без оценки, заполни `score` и `comment` в файле `src/artifacts/rag_qwen_v6/<RUN_ID>/review.csv` по рубрике. Подставь Run ID из вывода команды.

```bash
export RUN_ID='идентификатор_запуска'
python run_v6.py --review "$RUN_ID"
python mlflow_release.py --run-id "$RUN_ID"
python -m pipeline.run "src/artifacts/rag_qwen_v6/$RUN_ID/rag_reviewed_v6.csv"
```

Если все оценки уже перенесены, пропусти команду с `--review`. `mlflow_release.py` регистрирует версии промптов и записывает клиентскую трассу. Решение о выпуске принимает проверка качества. [MLflow](http://127.0.0.1:5000)

## Проверка выпуска

Pipeline проходит четыре шага: `prepare → evaluate → validate → publish`. Он читает оценённые ответы, считает метрики и записывает `gate.json`. При PASS также появляется `release.json`. Повтор с теми же входами использует тот же каталог. [Порядок запуска и коды возврата](PIPELINE.md)

Для демонстрации DAG последовательно запусти `demo`, `v6` и снова `demo`. В истории Airflow будут успешный тестовый запуск, блокировка на `validate` и повтор теста. GitHub Actions выполняет тесты без GPU и отдельно проверяет реального кандидата, если в репозитории есть `examples/candidate.csv`. [Airflow](AIRFLOW.md) · [GitHub Actions](CI_START.md)

## Диагностика

| Проблема | Что проверить |
|---|---|
| Порт 8000 занят | Найди второй экземпляр API через `docker ps` или останови Uvicorn |
| Ошибка `kernels-community/rotary` | Проверь `use_kernels=False` при загрузке модели |
| `/health` возвращает неожиданный ответ | Проверь контейнер и запрос `curl --noproxy '*' http://127.0.0.1:8000/health` |
| В MLflow нет `quality_score` | Проверь `review_status` и заполни отсутствующие оценки |
| Не совпал хеш промпта | Сверь рабочий файл с версией из артефактов нужного запуска |

Пороги задержки, содержимое логов и шаги восстановления описаны отдельно. [Мониторинг и откат](docs/monitoring.md)
