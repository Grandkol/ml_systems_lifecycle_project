# GitHub Actions

Workflow **RAG CI** запускается при push, pull request и вручную через **Actions → RAG CI → Run workflow**. Он проверяет API с подменой модели и правила выпуска. [Конфигурация workflow](.github/workflows/ci.yml)

Для такого же запуска на своей машине создай отдельное окружение с Python 3.13.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ci.txt
python -m unittest discover -s tests -v
python ci_gate.py
```

Проверка ожидает PASS с 29/36 на синтетических данных и BLOCKED с 27/36 на реальном прогоне v6. Так проверяются оба исхода. Повреждённый CSV приводит к ошибке проверки.

Чтобы проверять новую версию в CI, добавь оценённые результаты в `examples/candidate.csv` по схеме `examples/rag_v6_reviewed.csv`. Если кандидат не проходит порог, workflow завершится с ошибкой. По итогам CI можно увидеть результат проверки кандидата. Публикация выполняется отдельно через pipeline. [Снимок запуска GitHub Actions](docs/screenshots/git_action.png)
