#!/bin/sh
# Tests the image and the scripts in deploy/ with a real container engine:
#   podman build -t localhost/bibliograph:test . && ENGINE=podman tests/deploy/test.sh
set -eu
: "${ENGINE:?podman or docker}"
export ENGINE
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
cp -R "$root/deploy" "$work/deploy"
cd "$work/deploy"
# Not through the environment, because older versions of podman-compose prefer .env
sed -i 's/^VERSION=.*/VERSION=test\nIMAGE=localhost\/bibliograph/' ./*.env
one=one.example.org two=two.example.org demo=demo.example.org
login='{"username":"ann","password":"a long password"}'

clean() {
    for domain in $one $two $demo; do
        [ ! -x "$domain/manage.sh" ] || (cd "$domain" && eval "$(grep '^compose=' manage.sh)" && $compose down -v) >/dev/null 2>&1 || true
    done
    rm -rf "$work"
}
trap clean EXIT
fail() { echo "FAILED: $1" >&2; exit 1; }
step() { echo "== $1"; }
session() {
    curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d "$login" "http://127.0.0.1:$1/api/v1/session"
}

step "Refuses what is not a domain"
! ./setup.sh production 'a;b' 2>/dev/null || fail "a;b was accepted"

step "Two deployments"
./setup.sh production $one 18001
./setup.sh development $two 18002
grep -q "server_name $one;" $one/nginx.conf || fail "nginx.conf"
grep -q X-Robots-Tag $two/nginx.conf || fail "Search engines may read the development site"
! grep -q X-Robots-Tag $one/nginx.conf || fail "Search engines may not read the production site"
grep -q "import bibliograph 18002" proxy/sites/$two.caddy || fail "Caddyfile"
curl -fsS "http://127.0.0.1:18001/" | grep -q '<title>Bibliograph</title>' || fail "There is no client"

step "A demo lets visitors in, the others do not"
./setup.sh demo $demo 18003
guest() { curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$1/api/v1/session/guest"; }
[ "$(guest 18003)" = 200 ] || fail "Nobody can try the demo"
[ "$(guest 18001)" = 403 ] || fail "Everybody can use the production site"
[ -s proxy/sites/$demo.caddy ] || fail "Caddyfile of the demo"
(cd $demo && eval "$(grep '^compose=' manage.sh)" && $compose down -v)

step "The first administrator"
echo "a long password" | $one/manage.sh add-user ann --admin
[ "$(session 18001)" = 200 ] || fail "ann cannot log in"
[ "$(session 18002)" != 200 ] || fail "ann can log in to the other deployment"

step "Programs for text recognition"
name=$($ENGINE ps --filter label=com.docker.compose.project=oneexampleorg --format '{{.Names}}')
$ENGINE exec "$name" tesseract --list-langs | grep -q '^deu$' || fail "tesseract"
$ENGINE exec "$name" gs --version

step "The manual, and the version"
$ENGINE exec "$name" python -c '
from bibliograph.config import Settings
from bibliograph.documentation import Documentation
documentation = Documentation(Settings.from_environment(), lambda: [])
assert documentation.file("docs/user-manual/index.md"), "The manual is missing"
assert documentation.file("docs/administration/deployment.md"), "The pages for administrators are missing"
version = documentation.version
assert version.number and version.commit and version.date, version
' || fail "Manual or version"

step "Backup, and restore in the other deployment"
$one/manage.sh backup
[ "$(stat -c %a $one/backups/backup-*.tar)" = 600 ] || fail "Others can read the backup"
$two/manage.sh restore $one/backups/backup-*.tar </dev/null
[ "$(session 18002)" = 200 ] || fail "ann cannot log in after restoring"
ls $two/backups/before-restore-*.tar >/dev/null

step "A damaged backup changes nothing"
head -c 20000 $one/backups/backup-*.tar >broken.tar
! $two/manage.sh restore broken.tar </dev/null 2>/dev/null || fail "It was accepted"
[ "$(session 18002)" = 200 ] || fail "The data is gone"

step "Update to a new image"
old=$($ENGINE inspect --format '{{.Image}}' "$name")
printf 'FROM localhost/bibliograph:test\nLABEL updated=yes\n' | $ENGINE build -q -t localhost/bibliograph:new -
sed -i 's/^VERSION=.*/VERSION=new/' $one/.env
$one/manage.sh update
name=$($ENGINE ps --filter label=com.docker.compose.project=oneexampleorg --format '{{.Names}}')
[ "$($ENGINE inspect --format '{{.Image}}' "$name")" != "$old" ] || fail "The old image is still running"
[ "$(session 18001)" = 200 ] || fail "The data is gone after the update"

step "Starts without a connection, if the image is there"
$ENGINE tag localhost/bibliograph:new 127.0.0.1:1/bibliograph:new
sed -i 's/^IMAGE=.*/IMAGE=127.0.0.1:1\/bibliograph/' $one/.env
$one/manage.sh start
[ "$(session 18001)" = 200 ] || fail "It did not start"
sed -i 's/^VERSION=.*/VERSION=missing/' $one/.env
! $one/manage.sh start || fail "It started an image that does not exist"
[ "$(session 18001)" = 200 ] || fail "It was stopped, although there is no other image"
sed -i -e 's/^VERSION=.*/VERSION=new/' -e 's/^IMAGE=.*/IMAGE=localhost\/bibliograph/' $one/.env

step "The key for stored secrets"
! $one/manage.sh show-key 2>/dev/null || fail "There is a key before the first secret"
$ENGINE exec "$($ENGINE ps --filter label=com.docker.compose.project=oneexampleorg --format '{{.Names}}')" sh -c 'echo secret >/keys/secrets.key'
[ "$($one/manage.sh show-key)" = secret ] || fail "show-key"

step "Setting up again keeps the settings"
./setup.sh production $one 19999
grep -q '^PORT=18001$' $one/.env || fail "The port has changed"
[ "$(session 18001)" = 200 ] || fail "The data is gone after setting up again"
echo "All tests passed"
