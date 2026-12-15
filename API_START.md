# FastAPI для локального RAG

Из корня проекта в активном окружении WSL выполни

```bash
python -m pip install fastapi uvicorn httpx
python -m unittest discover -s tests -p test_api.py -v
```

В ноутбуке, где уже создан финальный объект rag, выполни ячейку ниже.
Укажи идентификатор именно того запуска MLflow, из которого взята конфигурация rag.
Переменная MAX_QUESTION_LENGTH задаёт лимит символов после удаления крайних пробелов.
Файл .env сам по себе не загружается.

```python
import os
from app.api import create_app
from fastapi.testclient import TestClient

os.environ["RAG_VERSION"] = input("Run ID финального запуска MLflow: ").strip()
app = create_app(rag)
with TestClient(app) as client:
    print(client.get("/health").json())
    print(client.get("/version").json())
    for case in cases:
        if case["id"] in {"ml-01", "ml-18", "ml-19", "ml-20"}:
            response = client.post("/ask", json=case["input"])
            print(case["id"], response.status_code, response.json())
            assert response.status_code == case["expected"]["http_status"]
```

Проверь содержание ответов, включая отказ на ml-18. Код 200 сам по себе не означает правильный отказ.

## Запуск локального сервера в том же ядре

```python
import uvicorn
from threading import Thread

server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000, access_log=False))
thread = Thread(target=server.run, daemon=True)
thread.start()
```

После запуска открой http://127.0.0.1:8000/docs. В POST /ask выбери Try it out и отправь
`{"question":"Что такое Dropout?"}`. Обычные access-логи отключены, middleware пишет
время, маршрут, статус, версию и request_id без текста запроса и ответа.
Не запускай ячейку сервера повторно до его остановки.

## Остановка сервера

```python
server.should_exit = True
thread.join(timeout=10)
print("Сервер остановлен", not thread.is_alive())
```

Сервер работает, пока живо ядро ноутбука. Для запуска в Docker понадобится отдельная
функция инициализации модели и индекса при старте приложения.
