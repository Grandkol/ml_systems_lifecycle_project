# Запуск в WSL

Распакуй архив в корень проекта рядом с существующим app/api.py. Код адаптера использует текущие src/llm.py, src/retrieval.py и src/rag.py. Сохрани изменения build_context и generate в src/rag.py, если менял их только в ноутбуке.

## Один раз до закрытия ноутбука

Используй экземпляр rag, с которым получен финальный результат. Не запускай повторно ячейку, сбрасывающую шаблон.

```python
from app.export_release import export_release
export_release(rag, MODEL_PATH, input("Run ID из MLflow: ").strip())
```

Сохраняются два текстовых шаблона и настройки .env. Старый .env не перезаписывается. Если он существует, сверь его с .env.example. Укажи фактическую версию, не оставляй local-dev для выпуска. Добавь .env в .gitignore. Шаблоны в src/prompts можно версионировать в Git. Если ноутбук уже закрыт, создай файлы из точных версий шаблонов, сохранённых в MLflow, и скопируй .env.example в .env с корректировкой путей.

## Небольшое изменение src/rag.py

В конце параметров RAG.__init__ после top_k добавь параметр validator_prompt. Для совместимости с ноутбуком сохрани загрузку из файла при отсутствии аргумента.

```python
def __init__(
    self,
    llm: LocalQwen,
    retriever: Retriever,
    prompt_template: str,
    top_k: int = 4,
    validator_prompt: str | None = None,
):
    self.llm = llm
    self.retriever = retriever
    self.prompt_template = prompt_template
    self.top_k = top_k
    self.validator_prompt = validator_prompt or (
        Path(__file__).resolve().parent / "prompts" / "validator_release.txt"
    ).read_text(encoding="utf-8")
```

Сохрани остальные методы класса. Код предполагает, что Retriever действительно использует model_name и переданный top_k. В раннем варианте retrieval.py они были заданы константами. Для проверки посмотри вызовы SentenceTransformer(model_name, ...) и index.search(..., k=top_k).

## Терминал проекта с активным venv

```bash
python -m pip install python-dotenv
grep -qxF '.env' .gitignore 2>/dev/null || printf '\n.env\n' >> .gitignore
python -m app.config
python -m unittest discover -s tests -p test_api.py -v
```

Проверка app.config проверяет наличие файлов и плейсхолдеров без загрузки весов. Если она прошла, сохрани ноутбук и заверши его ядро, чтобы освободить GPU и порт 8000. Остановка одного Uvicorn не выгружает Qwen из notebook kernel.

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Модель загружается один раз при импорте app.main. Не используй --reload или дополнительные workers. При первом запуске embedding-модели может потребоваться соединение с Hugging Face. Настройки процесса приоритетнее .env. После изменения настроек перезапусти сервер.

## В другом терминале WSL

```bash
curl -sS http://127.0.0.1:8000/health
curl -sS http://127.0.0.1:8000/version
curl -sS http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":"Что такое Dropout?"}'
curl -i http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":"   "}'
```

Проверь, что версия совпадает с выбранным запуском, корректный ответ содержит request_id и version, пустая строка даёт 422. Swagger доступен по http://127.0.0.1:8000/docs. Остановка сервера через Ctrl+C.
