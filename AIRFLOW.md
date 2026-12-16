# Локальный Airflow

Запусти контейнер из корня проекта в WSL.

```bash
bash start_airflow.sh
docker logs --tail 40 rag-airflow
```

Открой интерфейс и войди как `admin`. Пароль можно посмотреть командой ниже. В материалы для сдачи его не включай. [Airflow](http://127.0.0.1:8085)

```bash
docker exec rag-airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

При первом запуске можно задать другой порт через `AIRFLOW_PORT`. Для уже созданного контейнера фактический порт покажет `docker port rag-airflow 8080/tcp`. Если DAG не появился, проверь `docker exec rag-airflow airflow dags list-import-errors` и логи контейнера.

## Проверка DAG

Открой **DAGs → rag_release → Trigger**. Если DAG приостановлен, сначала включи его. Параметр `source` выбирает входной CSV. Дождись завершения каждого запуска.

1. Выбери `demo`. DAG читает синтетический `examples/test_only.csv`. Все четыре задачи должны пройти, а отчёт должен содержать `synthetic: true`.
2. Выбери `v6`. DAG проверит `examples/rag_v6_reviewed.csv`. Задача `validate` должна завершиться ошибкой, а `publish` получит статус `upstream_failed`. Причины видны в логе задачи `validate`.
3. Повтори `demo`. В истории появится ещё один запуск. При тех же входах путь к манифесту останется прежним.
4. Для новой версии положи готовый оценённый CSV в `examples/candidate.csv` и запусти DAG с `source=candidate`.

Отчёты лежат в `src/artifacts/airflow/<source>/<хеши>/`. `publish` записывает локальный `release.json`. Манифест из `demo` относится к синтетическому примеру. Для сдачи сохрани историю запусков, граф задач и причины блокировки. [Снимки Airflow](docs/screenshots/)

Чтобы остановить Airflow, выполни `docker stop rag-airflow`. Повторный запуск через `bash start_airflow.sh` использует тот же контейнер и историю. При удалении контейнера его внутренняя база исчезнет.
