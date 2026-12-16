#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
required_files=(
  pipeline/run.py
  pipeline/quality_gate.py
  dags/rag_release.py
  src/eval/cases_v2.jsonl
  examples/rag_v6_reviewed.csv
  examples/test_only.csv
)
for file in "${required_files[@]}"; do
  if [[ ! -f "$file" ]]; then
    printf 'Для запуска Airflow нужен файл %s\n' "$file" >&2
    exit 1
  fi
done
mkdir -p src/artifacts/airflow
if docker container inspect rag-airflow >/dev/null 2>&1; then
  docker start rag-airflow
else
  docker run -d --name rag-airflow --user "$(id -u):0" \
    -p "127.0.0.1:${AIRFLOW_PORT:-8085}:8080" \
    -e AIRFLOW__CORE__LOAD_EXAMPLES=False \
    -e AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=False \
    -e AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS=admin:admin \
    -e AIRFLOW__CORE__PARALLELISM=2 \
    -e PYTHONPATH=/project \
    -v "$PWD/dags:/opt/airflow/dags:ro" \
    -v "$PWD/pipeline:/project/pipeline:ro" \
    -v "$PWD/src/eval:/project/eval:ro" \
    -v "$PWD/examples:/project/examples:ro" \
    -v "$PWD/src/artifacts/airflow:/project/reports" \
    apache/airflow:3.4.1 standalone
fi
echo "Проверь порт командой docker port rag-airflow 8080/tcp"
