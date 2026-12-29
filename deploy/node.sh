#!/usr/bin/env bash
# Invoked over SSH as the rootless Docker owner. Never run a monolith here.
set -euo pipefail
umask 077
root="$HOME/reelbot-compose"
release=$(cd "$(dirname "$0")" && pwd)
role=$1
action=$2
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
cd "$root"
exec 9>deploy.lock
flock -w 60 9
[[ $(<cluster-role) == "$role" && -L current ]]
case $role in
    core) files=(-f "$release/compose.yml" -f "$release/core.yml"); apps=(janitor bot) ;;
    compute) files=(-f "$release/compute.yml"); apps=(worker) ;;
    *) exit 2 ;;
esac
dc() {
    REELBOT_IMAGE="$(cat "$release/image")" docker compose --project-directory "$root" \
        --env-file "$root/compose.env" "${files[@]}" "$@"
}
case $action in
    prepare)
        image=$3
        [[ $image =~ ^ghcr\.io/[a-z0-9./_-]+@sha256:[a-f0-9]{64}$ ]]
        [[ -s current/image && -s compose.env && "$release" != "$(readlink -f current)" ]]
        if [[ $role == compute ]]; then
            test -d /srv/reelbot/shared/models/hub
            [[ $(findmnt -nr -t nfs4 -o SOURCE -M /srv/reelbot/shared) == 10.188.42.1:/ ]]
            test -d /srv/reelbot/shared/storage
        else
            test -s app.env
            test -d /srv/reelbot/shared/storage
        fi
        printf '%s\n' "$image" > "$release/image"
        dc config --quiet
        (
            DOCKER_CONFIG=$(mktemp -d)
            export DOCKER_CONFIG
            trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG" || true' EXIT
            docker login ghcr.io --username "$4" --password-stdin
            docker pull "$image"
        )
        docker image inspect "$image" >/dev/null
        readlink -f current > "$release/base"
        ;;
    schema)
        [[ $role == core ]]
        dc exec -T postgres psql -XAt -v ON_ERROR_STOP=1 -U reelbot -d reelbot \
            -c "SELECT version_num FROM alembic_version ORDER BY version_num"
        ;;
    stop)
        [[ $(readlink -f current) == "$(<"$release/base")" ]]
        dc stop "${apps[@]}"
        ;;
    migrate)
        [[ $role == core ]]
        mkdir -p backups
        backup=$(mktemp "backups/postgres-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX.dump")
        dc exec -T postgres pg_dump -Fc --no-owner --no-acl -U reelbot -d reelbot > "$backup"
        test -s "$backup"
        dc run --rm --no-deps --pull never migrate
        dc exec -T postgres psql -X -v ON_ERROR_STOP=1 -U reelbot -d reelbot < "$release/worker-grants.sql"
        ;;
    start)
        dc up --detach --wait --wait-timeout 250 --no-deps --pull never "${apps[@]}"
        if [[ $role == core && -s admin.env ]]; then
            dc exec -T bot python -c '
import json,sys
from src.core.config import settings
expected = json.loads(sys.stdin.read().strip().removeprefix("ADDITIONAL_ADMIN_IDS="))
assert settings.additional_admin_ids == expected and set(expected) <= set(settings.admin_ids)
' < admin.env
        fi
        ;;
    promote)
        expired=
        if [[ -s previous/image ]]; then expired=$(<previous/image); fi
        ln -sfn "$(<"$release/base")" previous
        ln -sfn "$release" current.next
        mv -Tf current.next current
        dc ps
        # Keep the last good image. Never prune other projects or Docker volumes.
        if [[ $expired =~ ^ghcr\.io/[a-z0-9./_-]+/tgbot-videomaker@sha256:[a-f0-9]{64}$ &&
              $expired != "$(<previous/image)" && $expired != "$(<current/image)" ]]; then
            docker image rm "$expired" || true
        fi
        ;;
    *) exit 2 ;;
esac
