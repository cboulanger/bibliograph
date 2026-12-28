# Container image and deployment

Christian asked for images for Podman and Docker, hosted at GitHub instead of Docker Hub, with templates for production and development. PDF-TEI-Editor was the model. Podman is the primary engine, and Docker is supported. How to use it: [Installing Bibliograph on a server](../../administration/deployment.md).

## How PDF-TEI-Editor does it

An environment file contains the options of the deployment, the settings of the application and passwords. Node.js scripts of about 1,900 lines turn it into a `docker run` command, and set up nginx and certificates with `sudo`. The server needs Node.js and a checkout.

## Decisions

- **Compose instead of scripts of our own.** The environment file stays, but Compose reads it, and it has only what differs between deployments: version and port. Quadlet works only with Podman, and Kubernetes makes no sense for a single process with SQLite.
- **The domain is not in `.env`.** Only the web server needs it, so it is the name of the directory and in the configuration for the web server.
- **No secrets in files that administrators write.** The first administrator is created with a command that asks for the password. The server creates the key for secrets itself, in a volume of its own (`BIBLIOGRAPH_SECRETS_KEY_FILE`), so that copies of the data do not contain it.
- **One interface for all web servers:** a port that only the host can reach. So several deployments work behind the same nginx or Caddy, and the scripts need no root rights and do not change nginx.
- **`X-Forwarded-For` is trusted,** because only the web server on the host reaches the port. Both templates overwrite it. nginx's usual `$proxy_add_x_forwarded_for` would let clients invent an address and avoid the limit for failed logins.
- **`backup` and `restore` are commands of the server,** which write to the standard output and read from the standard input. They need no access to the volume and no rights on files, and SQLite copies its databases itself. An update always makes a backup, because migrations cannot be undone.
- **`manage.sh` instead of `update.sh`,** which the spec had: restoring has several steps, and forgetting one can cost data or the key.
- **One image for all purposes.** It contains Tesseract and Ghostscript, without which the plugin for text recognition does not start.
- **`edge` is published after every merge** although releases are switched off. Until the first release, all templates use it.

## Found while testing

- `podman-compose` 1.0.6, the version in Ubuntu 24.04, keeps a container that exists, even if the image is new. So `start` removes it first. It also prefers `.env` to the environment, unlike Docker.
- Podman builds images in a format without health checks, so the check is in `compose.yaml`.
- The service that starts Podman's containers after a reboot looked only for the policy `always` in earlier versions, not for `unless-stopped`.
- On a Mac (Apple silicon, Podman 6.2 with Docker Compose), setup, backup, restore and restart of the variant "local" work. The test led to these changes: `start` also works without a connection if the image is there, `show-key` replaces a command that differs between the versions of Compose, and the variant "local" is called `bibliograph-local`, because Compose names volumes after the directory.
- The first server, with Ubuntu 22.04 and Podman 3.4, showed that `nginx.conf` did not keep search engines away from the development site, as `development.caddy` does, and that cron did not find a `podman-compose` in `~/.local/bin`. So `setup.sh` writes its directory into `manage.sh`. Podman 3.4 has no `podman-restart.service` for normal users, so the guide shows one.
- `systemd-analyze --user verify` on a running server very likely replaced the socket through which Podman schedules health checks. Do not use it there.
- The scripts are tested by [test.sh](../../../tests/deploy/test.sh), which the workflow runs with both engines.

## Not included

- An image with demo data, as in PDF-TEI-Editor. It can follow when there is such data.
- Restarting a server that runs but does not answer. Compose only shows this state.
