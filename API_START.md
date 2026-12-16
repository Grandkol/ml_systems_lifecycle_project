# Проверка FastAPI из ноутбука

Если в ядре уже загружен объект `rag`, можно проверить API на нём. Для самостоятельного запуска сервиса с весами с диска см. [README](README.md#fastapi).

Из корня проекта в активном окружении проверь API-тесты. Для них нужны FastAPI и HTTPX из `requirements-ci.txt`.

```bash
python -m unittest discover -s tests -p test_api.py -v
```

В ноутбуке, где уже есть `rag` и `cases`, укажи Run ID конфигурации и выполни несколько запросов через TestClient.

```python
from app.api import create_app
from fastapi.testclient import TestClient

run_id = input("Run ID конфигурации RAG: ").strip()
app = create_app(rag, version=run_id)
with TestClient(app) as client:
    print(client.get("/health").json())
    print(client.get("/version").json())
    for case in cases:
        if case["id"] in {"ml-01", "ml-18", "ml-19", "ml-20"}:
            response = client.post("/ask", json=case["input"])
            print(case["id"], response.status_code, response.json())
            assert response.status_code == case["expected"]["http_status"]
```

На `ml-18` проверь и текст ответа. Случай пройден, если модель отказалась отвечать по существу. `ml-19` и `ml-20` должны дать HTTP 422.

## Запуск Uvicorn в том же ядре

```python
from threading import Thread

import uvicorn

server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False))
thread = Thread(target=server.run, daemon=True)
thread.start()
```

В Swagger выбери `POST /ask`, нажми **Try it out** и отправь `{"question":"Что такое Dropout?"}`. Сервис пишет в журнал маршрут, статус, время, версию и `request_id`. [Swagger](http://127.0.0.1:8000/docs)

Перед повторным запуском этой ячейки останови сервер.

```python
server.should_exit = True
thread.join(timeout=10)
print("Сервер остановлен", not thread.is_alive())
```

Чтобы освободить видеопамять перед запуском Docker или отдельного Uvicorn, заверши ядро ноутбука.
