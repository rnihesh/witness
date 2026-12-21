#!/usr/bin/env bash
# End-to-end check on this machine: real sandbox and model, stand-in Jira and Bitbucket. Costs under one cent.
# Needs Docker, the witness-sandbox image, .env and Postgres on localhost:5432 (it recreates the database witness_test). Optional argument: where to save the run as JSON.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD/tmp/smoke"
save=${1:-}
rm -rf "$root" && mkdir -p "$root/acme"
uv run python services/runner/tests/fixtures/make_regression_repo.py "$root/src" > "$root/culprit.txt"
git clone -q --bare "$root/src" "$root/acme/shop.git"

dropdb -h localhost -p 5432 --if-exists witness_test
createdb -h localhost -p 5432 witness_test
export WITNESS_DEV_SKIP_FIT=1 DATABASE_URL=postgresql+asyncpg://localhost:5432/witness_test WITNESS_WORK_ROOT="$root/jobs"
export BITBUCKET_API_URL=http://127.0.0.1:8092/2.0 BITBUCKET_GIT_URL="file://$root" FAKE_BB_ROOT="$root"
WITNESS_SECRET_KEY=$(uv run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
export WITNESS_SECRET_KEY

pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT
(cd services/api/tests && exec uv run uvicorn fake_jira:app --port 8091 --log-level warning) & pids+=($!)
(cd services/api/tests && exec uv run uvicorn fake_bitbucket:app --port 8092 --log-level warning) & pids+=($!)
uv run uvicorn witness_api.main:app --port 8080 --log-level warning & pids+=($!)
for _ in $(seq 60); do
  curl -fs -o /dev/null localhost:8080/healthz && curl -fs -o /dev/null localhost:8091/_recorded &&
    curl -fs -o /dev/null localhost:8092/_recorded && break
  sleep 0.5
done
uv run python services/api/tests/smoke_local.py "$root" ${save:+"$save"}
