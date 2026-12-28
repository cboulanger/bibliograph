#!/bin/sh
# Manages the deployment in this directory. setup.sh has filled in the commands of Podman or Docker.
set -eu
started_in=$(pwd)
cd "$(dirname "$0")"
umask 077
export PATH="$PATH:@BIN@"
engine="@ENGINE@"
compose="@COMPOSE@"

usage() {
    echo "Usage: $0 COMMAND

  update            save the data, and start the newest image of the version in .env
  backup            save the data in the directory backups
  restore FILE      replace the data with those of a backup
  start             start it, with the newest image if it can be downloaded, also after changes in .env
  stop              stop it
  logs              show the messages of the server
  show-key          show the key for stored secrets, to keep it in a safe place
  add-user NAME …   and other commands of Bibliograph, see: $0 --help-commands" >&2
    exit 2
}

setting() {
    sed -n "s/^$1=//p" .env | tail -n 1
}

# Runs a command of Bibliograph in the running container
bibliograph() {
    if [ -t 0 ] && [ -t 1 ]; then $compose exec app python -m bibliograph "$@"
    else $compose exec -T app python -m bibliograph "$@"
    fi
}

# $1: what the backup is for, the beginning of its name
save() {
    mkdir -p backups
    file=backups/$1-$(date +%Y-%m-%d-%H%M%S).tar
    $compose exec -T app python -m bibliograph backup >"$file.part" || { rm -f "$file.part"; echo "The data could not be saved" >&2; exit 1; }
    mv "$file.part" "$file"
    echo "Saved the data in $file"
}

pull() {
    # Images that were built on this host are in no registry
    case "$(setting IMAGE)" in localhost/*) ;; *) $compose pull ;; esac
}

# Without a connection, the image that is there will do. Without any image, what runs now goes on running
pull_or_keep() {
    image=$(setting IMAGE)
    image=${image:-ghcr.io/cboulanger/bibliograph}:$(setting VERSION)
    pull || echo "The image could not be downloaded" >&2
    $engine image inspect "$image" >/dev/null 2>&1 || { echo "There is no image $image on this computer" >&2; exit 1; }
}

start() {
    # Older versions of podman-compose keep a container that exists, even if the image or .env is new
    $compose down
    $compose up -d
    port=$(setting PORT)
    tries=90
    until curl -fsS "http://127.0.0.1:${port:-8000}/api/v1/health" >/dev/null 2>&1; do
        tries=$((tries - 1))
        [ $tries -gt 0 ] || { $compose logs app; echo "The server does not answer" >&2; exit 1; }
        sleep 1
    done
}

command=${1:-}
[ $# -eq 0 ] || shift
case "$command" in
    '' | -h | --help) usage ;;
    --help-commands) bibliograph --help ;;
    start) pull_or_keep; start ;;
    stop) $compose down ;;
    logs) $compose logs app ;;
    backup) save backup ;;
    show-key) $compose exec -T app cat /keys/secrets.key || { echo "There is no key yet, or Bibliograph does not run" >&2; exit 1; } ;;
    update)
        save update
        # Keep the last seven of them
        ls -1 backups/update-*.tar | sort -r | tail -n +8 | while read -r old; do rm -f "$old"; done
        pull
        start
        # Delete old images of Bibliograph, and no others
        $engine image prune -f --filter label=org.opencontainers.image.source=https://github.com/cboulanger/bibliograph >/dev/null
        ;;
    restore)
        [ $# -eq 1 ] || usage
        case "$1" in /*) ;; *) set -- "$started_in/$1" ;; esac
        [ -f "$1" ] && tar -tf "$1" >/dev/null || { echo "$1 is not a complete backup" >&2; exit 1; }
        if [ -t 0 ]; then
            printf 'This replaces all data of this deployment. Continue? [y/N] '
            read -r answer
            [ "$answer" = y ] || exit 1
        fi
        # If the server does not run, there may be nothing that could be saved
        if bibliograph --help >/dev/null 2>&1; then save before-restore; fi
        $compose down
        $compose run --rm -T app sh -c 'find /data -mindepth 1 -delete && python -m bibliograph restore' <"$1"
        start
        ;;
    *) bibliograph "$command" "$@" ;;
esac
