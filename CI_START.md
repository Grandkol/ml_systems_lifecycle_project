# GitHub Actions

Распакуй архив в корень проекта рядом с app/, tests/, pipeline/, examples/ и src/. Проверь наличие скрытой папки .github/workflows. Скрипты используют существующие файлы из предыдущих этапов. Для локальной проверки в активированном окружении WSL выполни

```bash
python -m unittest discover -s tests -v
python ci_gate.py
```

В рабочий venv с Qwen устанавливать requirements-ci.txt не нужно. Этот файл предназначен для чистого окружения CI. Триггеры — push, pull request и запуск вручную через Actions → RAG CI → Run workflow.

CI проверяет тесты FastAPI и pipeline. Для синтетического test_only.csv ожидается PASS с 29/36, а для реального rag_v6_reviewed.csv — BLOCKED с 27/36. Повреждение CSV вызывает ошибку. Отсутствие кандидата означает только проверку механизма. Для проверки реального кандидата добавь отдельно оценённый файл examples/candidate.csv той же схемы в Git. Тогда блокировка кандидата завершит workflow с ошибкой. Публикация из CI не выполняется.

Перед отправкой проверь, что в CSV нет приватных данных. Проверь git status и список файлов в индексе. Список для первого коммита, если перечисленные файлы ещё не отправлены

```bash
git add .github/workflows/ci.yml ci_gate.py requirements-ci.txt CI_START.md
git add app/__init__.py app/api.py pipeline/__init__.py pipeline/quality_gate.py pipeline/run.py
git add tests/test_api.py tests/test_pipeline.py src/eval/cases_v2.jsonl src/eval/rubric.md
git add examples/test_only.csv examples/rag_v6_reviewed.csv
git diff --cached --stat
git remote -v
```

Убедись, что origin указывает на нужный GitHub-репозиторий. Если Git игнорирует нужный файл, проверь правило через git check-ignore -v с путём файла. Не добавляй .env, веса, базу MLflow или venv. После проверки выполни

```bash
git commit -m "Run API tests and quality gate in GitHub Actions"
git push -u origin HEAD
```

В Actions открой RAG CI → checks. Для отчёта сохрани скриншот успешного выполнения и Summary с результатами обоих примеров. GitHub Actions не требует работающего домашнего сервера, GPU и ключей API.
