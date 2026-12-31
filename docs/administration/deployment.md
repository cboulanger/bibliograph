# Installing Bibliograph on a server

Bibliograph runs in a container, with [Podman](https://podman.io) or Docker. The image is hosted at GitHub, as `ghcr.io/cboulanger/bibliograph`, for Intel/AMD and ARM.

Each deployment is a directory with the name of its domain. It contains a file for Compose, a script for all common tasks, and `.env` with the few settings that Bibliograph needs to start. Everything else is set in the application, in the menu "Admin".

## Requirements

- Linux with Podman and `podman-compose`, or with Docker and its Compose plugin. On Debian and Ubuntu: `apt install podman podman-compose curl`
- A domain that points to the server
- For the variant "local", a Mac is enough too, with Podman and its machine (`podman machine init`, `podman machine start`), and with `podman-compose` or Docker Compose

The scripts use Podman if it is installed, otherwise Docker. To use Docker beside Podman, write `ENGINE=docker` in front of `./setup.sh`. The deployment remembers this.

## Setup

Get the files, and create a deployment for each domain:

```bash
mkdir bibliograph && cd bibliograph
curl -fsSL https://github.com/cboulanger/bibliograph/archive/main.tar.gz | tar -xz --strip-components=2 bibliograph-main/deploy
./setup.sh production bibliograph.example.org
./setup.sh development dev.bibliograph.example.org
./setup.sh demo demo.bibliograph.example.org
```

The script downloads the image, starts it, and tells what is left to do: the web server, the start after a reboot, and the first administrator.

| | `production DOMAIN` | `development DOMAIN` | `demo DOMAIN` | `local` |
| --- | --- | --- | --- | --- |
| Purpose | For your users | Shows the newest state for tests, on the web | Visitors try it without an account | To use it on your own computer |
| Port, if you add none | 8001 | 8002 | 8003 | 8000 |
| Update | By hand | Every night, with cron | Every night, with cron | By hand |
| HTTPS | Yes | Yes | Yes | No |
| Search engines | Allowed | Kept away | Allowed | |

To write code for Bibliograph, you need no container, see [Contributing](../development/contributing.md).

### On your own computer

```bash
./setup.sh local
bibliograph-local/manage.sh add-user ann --admin
```

Then open <http://localhost:8000>, log in as `ann`, and create a project and a library in the menu "Admin". The data stay when you stop Bibliograph.

### Demo

In a demo, the plugins [demo](../../plugins/demo/README.md) and [guest_login](../../plugins/guest_login/README.md) are switched on. Everybody who can reach the server gets a temporary account and an example library, and a tour shows the application. It uses the same image as all others.

- Never use it for your own data, and store no keys for the whole installation, because visitors could use them.
- The limits, such as the number of visitors, are settings of the plugin "Guest accounts". To change them, create an administrator.
- For a course with your own users, switch on only `demo` in a normal deployment. Nobody can then come in without an account.

### Web server

The deployments can only be reached from the server itself. A web server in front of them adds HTTPS.

- **nginx is there already:** copy `nginx.conf` from the directory of the deployment to the sites of nginx, for example to `/etc/nginx/sites-enabled/bibliograph.example.org`, then run `certbot --nginx -d bibliograph.example.org`. If your institution gives you certificates, enter them in this file instead.
- **There is no web server yet:** use Caddy, which gets and renews certificates by itself. `setup.sh` prints the command. One Caddy serves all deployments on the server. Without root rights, Podman may not use the ports 80 and 443. Allow it with `sysctl net.ipv4.ip_unprivileged_port_start=80`, and write this setting to a file in `/etc/sysctl.d` too.
- **Another web server** has to overwrite the header `X-Forwarded-For` with the address of the client, as in `nginx.conf`. Otherwise, somebody who guesses passwords can invent addresses to avoid the limit for failed logins.

### First administrator

```bash
bibliograph.example.org/manage.sh add-user ann --admin
```

The command asks for a password, which needs at least 8 characters. Then log in, and create further users, projects and libraries in the menu "Admin".

If you cannot run a command, Bibliograph can create the administrator itself: set the environment variable `BIBLIOGRAPH_ADMIN_PASSWORD` before the first start, and log in as `admin` with this password. With less than 8 characters, the server does not start. The variable has an effect only while there are no users, so changing it later does not change the password. Remove it after the first login, because whoever can see the settings of the container can read it.

### Changing or replacing a password

Users change their own password in the window "Settings", in the tab "Password". If an administrator has forgotten theirs, set a new one on the server. This ends all sessions of the user:

```bash
bibliograph.example.org/manage.sh set-password ann
```

### After a reboot

Docker starts the containers again by itself. Podman needs a service for this:

```bash
systemctl enable podman-restart.service                                          # Podman as root
systemctl --user enable podman-restart.service && loginctl enable-linger         # Podman as a normal user
```

Older versions of Podman, such as 3.4 in Ubuntu 22.04, have no such service for normal users. Then write one yourself, `~/.config/systemd/user/bibliograph.service`, with a line `ExecStart` for each container. `podman ps` shows their names:

```ini
[Unit]
Description=Start the Bibliograph containers after a reboot

[Service]
Type=oneshot
RemainAfterExit=yes
# "-": if one container cannot be started, go on with the next one
ExecStart=-/usr/bin/podman start bibliographexampleorg_app_1
# Stopping this service must not end the containers
KillMode=process
TimeoutStartSec=300

[Install]
WantedBy=default.target
```

Switch it on with `systemctl --user daemon-reload && systemctl --user enable bibliograph.service && loginctl enable-linger`. After `manage.sh stop`, a deployment stays off until `manage.sh start`, also after a reboot, because `stop` removes the container.

On a Mac, start the machine of Podman and then Bibliograph: `podman machine start; bibliograph-local/manage.sh start`

## Everyday tasks

`manage.sh` in the directory of the deployment does them:

| Command | What it does |
| --- | --- |
| `./manage.sh update` | Saves the data, then downloads and starts the newest image of the version in `.env`. Bibliograph is off for some seconds |
| `./manage.sh backup` | Saves the data in `backups/` |
| `./manage.sh restore FILE` | Replaces the data with those of a backup. The present data are saved before |
| `./manage.sh start` | Starts Bibliograph, also after changes in `.env`. Uses the newest image of the version, or without a connection the one that is there |
| `./manage.sh stop` | Stops it. The data stay |
| `./manage.sh logs` | Shows the messages of the server |
| `./manage.sh show-key` | Shows the key for stored secrets, see [Backups](#backups) |
| `./manage.sh add-user NAME` | Creates a user. `./manage.sh --help-commands` lists the other commands of Bibliograph |

### Versions

`VERSION` in `.env` names the image:

| Version | Content |
| --- | --- |
| `edge` | The state of the branch `main`, which gets tested changes from time to time. **Until the first release, there is no other version** |
| `sha-1a2b3c4` | One state of `main` that never changes |
| `4`, `4.1`, `4.1.0` | Releases. `4` gets all updates until version 5 |
| `latest`, `beta` | The newest release, and the newest preview of the next one |

### Backups

- A backup contains everything in the data directory: libraries, users, settings, attachments and the snapshots of the plugin [Backup](../../plugins/backup/README.md). It is made while Bibliograph is running.
- `update` keeps the backups of the last seven updates, and never deletes those that you make with `backup`.
- The backups are on the same server. Copy them to another place regularly.
- **The key for stored secrets is not in the backup.** Without it, API keys and passwords for other systems, such as Zotero, have to be entered again. Print it once, and keep it in a safe place. It exists as soon as the first secret is stored:

  ```bash
  ./manage.sh show-key
  ```

### Going back to an older version

An older version refuses data that a newer one has changed. So write the older version into `.env`, and restore the backup from before the update:

```bash
./manage.sh restore backups/update-2026-12-28-030000.tar
```

### Copying data from production to development

Make a backup of one deployment, and restore it in the other. Do not copy the key too: without it, the copy cannot log in to Zotero, and so cannot change your real libraries there.

## Settings in `.env`

| Setting | Meaning |
| --- | --- |
| `VERSION` | See [Versions](#versions) |
| `PORT` | Port on the server. After changing it, change it in the configuration of the web server too |
| `DATA` | Directory for the data, such as `/srv/bibliograph`, on a local disk. Without it, they are in a volume |
| `ENABLED_PLUGINS` | IDs of plugins that are on although they are off by default, such as `demo,guest_login`. What an administrator chooses in the application comes first |
| `SECURE_COOKIES` | `0` lets browsers log in without HTTPS. Only for `local` |
| `IMAGE` | Another image, see [Your own image](#your-own-image) |

If you set `DATA`, the directory has to belong to the user of the container, otherwise the server does not start:

```bash
chown 1000:1000 /srv/bibliograph                     # Docker, and Podman as root
podman unshare chown 1000:1000 /srv/bibliograph      # Podman as a normal user
chcon -Rt container_file_t /srv/bibliograph          # also, on Fedora, Red Hat and others with SELinux
```

### Additions

Write everything else into a file `compose.override.yaml` beside `compose.yaml`. `setup.sh` never touches it. For example, this starts a [GROBID](../../plugins/grobid/README.md) server for Bibliograph, whose address in the settings of the plugin is then `http://grobid:8070`:

```yaml
services:
  grobid:
    image: docker.io/grobid/grobid:0.9.0-crf
    restart: always
```

Podman 3.4 may report `plugin firewall does not support config version "1.0.0"` for the networks that Compose creates. This addition avoids them. It is a precaution, and works only as long as `app` is the only service:

```yaml
services:
  app:
    network_mode: slirp4netns
```

In the container, `localhost` is the container itself. Other programs on the server have the address `host.containers.internal` with Podman, and `host.docker.internal` with Docker, which needs this:

```yaml
services:
  app:
    extra_hosts: ["host.docker.internal:host-gateway"]
```

[Environment variables](../development/contributing.md#users-and-libraries) of Bibliograph go into `environment` of the service `app`, and further directories, for example for attachments, into its `volumes`.

### Your own image

The image contains the languages English, German, French, Italian, Spanish, Portuguese, Dutch, Latin, Greek, Ancient Greek, Russian, Polish and Czech for the recognition of text in scanned PDFs. For others, build it yourself. The names are those of the Debian packages `tesseract-ocr-…`:

```bash
git clone --recurse-submodules --shallow-submodules https://github.com/cboulanger/bibliograph && cd bibliograph
podman build --build-arg TESSERACT_LANGS="eng deu swe" -t localhost/bibliograph:edge .
```

Then add `IMAGE=localhost/bibliograph` to `.env`, and run `./manage.sh start`. Images whose name begins with `localhost/` are not downloaded.

## Without these files

You can also run the image with another program that manages containers, such as [Container Deploy](https://github.com/cboulanger/container-deploy) for the Mac, Portainer or a systemd unit. It needs these settings, which `compose.yaml` contains otherwise:

| Setting | Value |
| --- | --- |
| Image | `ghcr.io/cboulanger/bibliograph`, with a tag from [Versions](#versions) |
| Port in the container | `8000`. Publish it only on `127.0.0.1`, for the [web server](#web-server) |
| Volume for `/data` | All data. A directory instead of a volume has to belong to the user of the container, see [Settings in `.env`](#settings-in-env) |
| Volume for `/keys` | The key for stored secrets, apart from the data, so that copies of the data do not contain it |
| `BIBLIOGRAPH_SECURE_COOKIES` | `1`, so that browsers send the session cookie only through HTTPS |
| `FORWARDED_ALLOW_IPS` | `*`, so that the limit for failed logins sees the addresses of the clients. Only if nothing but the web server reaches the port |
| `BIBLIOGRAPH_ENABLED_PLUGINS` | Optional. For a [demo](#demo): `demo,guest_login` |
| `BIBLIOGRAPH_ADMIN_PASSWORD` | Optional and secret, see [First administrator](#first-administrator) |
| Health check | `/api/v1/health` answers with the status 200 |
| Backup | `python -m bibliograph backup` in the container writes an archive to the standard output |

**Give both volumes a name or a path.** Otherwise the data and the key are no longer there when the container is replaced, for example by an update.

The commands of `manage.sh` are then commands in the container, with `podman` or `docker`:

```bash
podman exec -it CONTAINER python -m bibliograph add-user ann --admin
podman exec -it CONTAINER python -m bibliograph set-password ann
podman exec CONTAINER python -m bibliograph backup > backup.tar
podman exec CONTAINER cat /keys/secrets.key
```

Save the data before each update, because an older version refuses data that a newer one has changed. To restore a backup, stop the container, empty the volume for `/data`, and run the image once with the same volumes:

```bash
podman run --rm -i -v DATA:/data -v KEYS:/keys ghcr.io/cboulanger/bibliograph:edge python -m bibliograph restore < backup.tar
```

## New versions of these files

Get the files again as described in [Setup](#setup), and run `setup.sh` with the same domain. It replaces `compose.yaml`, `manage.sh` and the configurations for the web servers, but keeps `.env`, `compose.override.yaml` and the data.
