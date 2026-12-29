#!/usr/bin/env bash
# The production Actions concurrency group serializes this entire transaction.
set -euo pipefail
release=$1
[[ $release =~ ^reelbot-compose/releases/[a-f0-9]{40}-[0-9]+-[0-9]+$ ]]
[[ $IMAGE =~ ^ghcr\.io/[a-z0-9./_-]+@sha256:[a-f0-9]{64}$ ]]
[[ $GITHUB_ACTOR =~ ^[a-zA-Z0-9_-]+(\[bot\])?$ ]]
node() {
    ssh "reelbot-$1" "bash '$release/node.sh' '$1' '$2'"
}
for role in core compute; do
    printf '%s\n' "$GH_TOKEN" | ssh "reelbot-$role" \
        "bash '$release/node.sh' '$role' prepare '$IMAGE' '$GITHUB_ACTOR'"
done
before=$(node core schema)
test -n "$before"
recover() {
    trap - ERR
    if [[ $(node core schema || echo unknown) == "$before" ]]; then
        echo "Restoring the previous containers on the same data; no database restore." >&2
        for role in compute core; do
            ssh "reelbot-$role" "bash reelbot-compose/current/node.sh '$role' start" || echo "Recovery failed: $role" >&2
        done
    else
        echo "Database schema changed or inaccessible; manual recovery needed." >&2
    fi
    exit 1
}
trap recover ERR
node compute stop
node core stop
node core migrate
node compute start
node core start
trap - ERR
node compute promote
node core promote
