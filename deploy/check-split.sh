#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
dir=$(mktemp -d)
trap 'rm -f "$dir/app.env" "$dir/worker.env"; rmdir "$dir"' EXIT
touch "$dir/app.env" "$dir/worker.env"
export REELBOT_IMAGE=$1 POSTGRES_PASSWORD=smoke WORKER_DB_PASSWORD=worker-smoke REDIS_PASSWORD=smoke
for script in cluster.sh node.sh; do bash -n "$script"; done
check() {
    docker compose --project-directory "$dir" "$@" config --format json
}
check -f compose.yml -f core.yml | python3 -c '
import json, sys
c = json.load(sys.stdin)
s = c["services"]
assert set(s) == {"bot","janitor","migrate","postgres","redis"}
for name, port in (("bot","18080"),("postgres","15432"),("redis","16379")):
    assert [(p["host_ip"], p["published"]) for p in s[name]["ports"]] == [("10.188.42.1",port)]
for name in ("bot","janitor","migrate"):
    assert s[name]["environment"]["REDIS_URL"] == "redis://:smoke@redis:6379/0"
for v in ("storage","work","models"):
    assert c["volumes"][v]["driver_opts"]["device"] == "/srv/reelbot/shared/"+v
'
check -f compute.yml | python3 -c '
import json, sys
c = json.load(sys.stdin)
assert set(c["services"]) == {"worker"} and set(c["volumes"]) == {"scratch"}
w = c["services"]["worker"]
assert not w.get("ports")
assert "cliply_worker:worker-smoke@10.188.42.1:15432" in w["environment"]["POSTGRES_DSN"]
assert "10.188.42.1:16379" in w["environment"]["REDIS_URL"]
assert w["environment"]["STORAGE_DIR"] == "/shared/storage"
assert w["environment"]["HF_HOME"] == "/shared/models"
assert any(m["target"] == "/shared" and not m["bind"].get("create_host_path") for m in w["volumes"])
'
