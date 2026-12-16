# Локальный Airflow

Распакуй архив в корень проекта после minimal_pipeline.zip. Запусти из WSL

```bash
bash start_airflow.sh
docker logs --tail 40 rag-airflow
```

Дождись готовности интерфейса http://127.0.0.1:8085. Для другого порта задай AIRFLOW_PORT=8086 перед первым запуском. Если контейнер уже создан, адрес показывает docker port rag-airflow 8080/tcp. Логин admin. Посмотреть пароль локально можно командой

```bash
docker exec rag-airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Не передавай пароль и не включай его в снимки экрана. Если DAG не виден спустя минуту, проверь docker exec rag-airflow airflow dags list-import-errors и docker logs rag-airflow. Контейнер запускается в учебном режиме standalone. История сохраняется при остановке и запуске того же контейнера. Удаление контейнера удалит его внутреннюю базу.

## Ручная проверка

Открой DAGs → rag_release → Trigger. Если DAG приостановлен, включи его. Параметр source определяет входной файл. Ожидай завершения каждого запуска.

1. demo читает examples/test_only.csv с вымышленными ответами. Это тест механизма. Ожидается четыре успешных задачи. Проверь поле synthetic в отчёте.
2. v6 читает examples/rag_v6_reviewed.csv. Ожидается ошибка validate, задача publish получит upstream_failed. Открой лог validate.
3. Повтори demo. В истории появится второй запуск, путь к манифесту останется прежним.
4. Для проверки реальной новой версии положи готовый оценённый CSV формата run_v6.py в examples/candidate.csv и выбери candidate. Этот файл не нужен для шагов 1–3.

Артефакты лежат в src/artifacts/airflow/<source>/<хеши>/. Публикация создаёт локальный release.json. Тестовые манифесты остаются в demo и не меняют сервис. Сохрани для отчёта граф зависимостей, историю запусков, причины блокировки и подтверждение повтора. Подпиши синтетический пример явно.

Остановка и повторный запуск

```bash
docker stop rag-airflow
bash start_airflow.sh
```
