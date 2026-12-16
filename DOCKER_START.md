# Docker

Команды запускаются из корня проекта в WSL с активным `venv` Python 3.13. Нужен Docker с доступом к NVIDIA GPU. Если используешь Docker Desktop, включи интеграцию со своим дистрибутивом WSL 2.

## Сборка

```bash
docker version
docker run --rm --gpus all ubuntu:24.04 nvidia-smi
python docker_rag.py build
python docker_rag.py gpu
```

Сборка использует версии из `requirements.docker.txt`. Если зависимости изменились, выполни `python docker_rag.py prepare`: скрипт проверит пути из конфигурации, найдёт локальный снимок E5 и обновит список основных зависимостей из активного окружения. При ошибке проверь, что выбрано рабочее `venv` с `faiss-cpu`, а `HF_HUB_CACHE` указывает на кэш Hugging Face Hub.

Тег образа по умолчанию — `ml-interview-assistant:local`. Чтобы сменить его, задай `RAG_IMAGE` перед сборкой, проверкой GPU и запуском. Версия API задаётся отдельно через `RAG_VERSION`.

## Запуск

Останови локальный Uvicorn и закрой ядро ноутбука, если Qwen ещё занимает видеопамять. Запусти контейнер в первом терминале.

```bash
python docker_rag.py run
```

Когда в логе появится `Application startup complete`, во втором терминале запусти проверку.

```bash
docker ps --filter name=rag-api
python docker_rag.py smoke
docker logs --tail 20 rag-api
```

Smoke-test проверяет доступность API, версию, `request_id`, ответ на обычный вопрос и два ожидаемых HTTP 422. Для смены порта задай `RAG_PORT` в обоих терминалах. Сохрани нужный вывод до остановки через Ctrl+C или `docker stop rag-api`: контейнер удалится автоматически. [Swagger](http://127.0.0.1:8000/docs)

## Файлы на хосте

Контекст сборки задаёт `Dockerfile.dockerignore`. Веса, ноутбуки, база MLflow и `.env` хранятся на хосте. Сервис получает папку весов, кэш Hugging Face Hub, индекс, чанки и оба промпта в режиме чтения. При запуске действует `HF_HUB_OFFLINE=1`, поэтому снимок E5 должен быть в кэше. Папка Qwen должна содержать все нужные файлы или ссылки внутри самой папки.
