#!/bin/sh
# Creates a deployment of Bibliograph in a directory of its own, and starts it, see
# https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md
# Run it again to replace the scripts and compose.yaml with new versions. It never changes an existing .env.
set -eu

usage() {
    echo "Usage: $0 production|development|demo DOMAIN [PORT]
       $0 local [PORT]

Uses Podman if it is installed, otherwise Docker. To choose: ENGINE=docker $0 …" >&2
    exit 2
}

here=$(cd "$(dirname "$0")" && pwd)
type=${1:-}
case "$type" in
    production) domain=${2:-} port=${3:-8001} ;;
    development) domain=${2:-} port=${3:-8002} ;;
    demo) domain=${2:-} port=${3:-8003} ;;
    # The name of the directory is also that of the containers and volumes, so it has to be unique
    local) domain=bibliograph-local port=${2:-8000} ;;
    *) usage ;;
esac
# Both go into other files, so allow nothing else
case "$domain" in '' | *[!A-Za-z0-9.-]* | [.-]* | proxy) usage ;; esac
case "$port" in '' | *[!0-9]*) usage ;; esac

engine=${ENGINE:-}
if [ -z "$engine" ]; then
    if command -v podman >/dev/null; then engine=podman; else engine=docker; fi
fi
case "$engine" in
    podman)
        if command -v podman-compose >/dev/null; then compose=podman-compose
        elif podman compose version >/dev/null 2>&1; then compose="podman compose"
        else echo "Install Podman and podman-compose" >&2; exit 1
        fi ;;
    docker)
        compose="docker compose"
        $compose version >/dev/null 2>&1 || { echo "Install Podman with podman-compose, or Docker with Compose" >&2; exit 1; } ;;
    *) usage ;;
esac

# cron does not look in directories such as ~/.local/bin
bin=$(dirname "$(command -v "${compose%% *}")")

fill() {
    sed -e "s/@DOMAIN@/$domain/g" -e "s/@PORT@/$port/g" -e "s/@ENGINE@/$engine/g" -e "s/@COMPOSE@/$compose/g" -e "s|@BIN@|$bin|g" "$1"
}

target=$here/$domain
mkdir -p "$target"
cp "$here/compose.yaml" "$target/"
fill "$here/manage.sh" >"$target/manage.sh"
chmod +x "$target/manage.sh"
if [ -e "$target/.env" ]; then
    port=$(sed -n 's/^PORT=//p' "$target/.env")
    echo "Keeping the settings in $target/.env"
else
    fill "$here/$type.env" >"$target/.env"
fi
"$target/manage.sh" start

echo
echo "Bibliograph runs on http://127.0.0.1:$port. Its files are in $target"
if [ "$type" != local ]; then
    mkdir -p "$here/proxy/sites"
    # Search engines stay away from what is only for tests
    if [ "$type" = development ]; then fill "$here/nginx.conf" >"$target/nginx.conf"
    else fill "$here/nginx.conf" | grep -v X-Robots-Tag >"$target/nginx.conf"
    fi
    fill "$here/proxy/$type.caddy" >"$here/proxy/sites/$domain.caddy"
    echo "
To make it available as https://$domain, use one of these:
  Caddy, if there is no web server yet:
    cd $here/proxy && $compose up -d && $compose exec caddy caddy reload --config /etc/caddy/Caddyfile
  nginx: copy $target/nginx.conf to its sites"
fi
if [ "$type" = development ] || [ "$type" = demo ]; then
    echo "
To update it every night, add this line with crontab -e:
    0 3 * * * $target/manage.sh update"
fi
if [ "$engine" = podman ]; then
    echo "
To start it again after a reboot:"
    if [ "$(uname)" = Darwin ]; then echo "    podman machine start; $target/manage.sh start"
    elif [ "$(id -u)" = 0 ]; then echo "    systemctl enable podman-restart.service"
    elif ! systemctl --user cat podman-restart.service >/dev/null 2>&1; then
        echo "    This version of Podman has no service for it, see https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md#after-a-reboot"
    else echo "    systemctl --user enable podman-restart.service && loginctl enable-linger"
    fi
fi
[ "$type" != demo ] || echo "
Everybody who can reach this server can try it without an account. An administrator is necessary only to change settings."
echo "
To create the first administrator:
    $target/manage.sh add-user NAME --admin"
