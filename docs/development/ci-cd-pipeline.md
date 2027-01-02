# CI/CD pipeline

Adapted from [PDF-TEI-Editor](https://github.com/mpilhlt/pdf-tei-editor/blob/main/docs/development/ci-cd-pipeline.md).

## From a change to a server

1. A pull request to `devel` runs all tests. Merging it publishes nothing.
2. A pull request from `devel` to `main` runs all tests again, and those of the container image.
3. The merge into `main` publishes the image `edge`, and once releases are on, a version.

How to do this is described in [Branches](contributing.md#branches). These rulesets of the repository enforce it:

| Ruleset | Rules |
| --- | --- |
| `main` | Changes only through pull requests, with a merge commit. The checks `test`, `Conventional Commits` and `Only devel into main` are required. No deletion, no force push. Deploy keys may bypass it, for the release commit |
| `devel` | No deletion, no force push. No required checks, because the workflow for releases pushes to it |

The ruleset `main` does not require that `devel` is up to date with `main`: `devel` lacks only the merge commits, because nothing else gets into `main`.

No workflow with tests may run on pushes to `devel`. Its last commit is also the one of the pull request to `main`, and GitHub finds required checks by commit and name, so the results of both runs would be mixed up.

## Workflows

| Workflow | Runs on | What it does |
| --- | --- | --- |
| [pr-tests.yml](../../.github/workflows/pr-tests.yml) | Pull requests, pushes to `main` | Jobs `server`, `client`, `e2e` and `isolation`, and for pull requests to `main` also `container.yml`. The job `test` sums them up, so that a branch rule needs to require only this one |
| [commit-messages.yml](../../.github/workflows/commit-messages.yml) | Pull requests | Checks the title and all commits with [commit_msg.py](../../.husky/commit_msg.py), the script of the commit hook. The job `Only devel into main` rejects pull requests to `main` from other branches |
| [release.yml](../../.github/workflows/release.yml) | Pushes to `main` and `beta` | semantic-release, then the image of the version, and the directory `deploy/` as `deploy.tar.gz`, and a merge of the release commit into `devel`. **Switched off**, see below |
| [container.yml](../../.github/workflows/container.yml) | Pull requests to `devel` that change the image or the deployment, all pull requests to `main`, pushes to `main`, releases | Builds the image and tests the scripts in `deploy/` with Podman and Docker. Except in pull requests, it then publishes the image, see [Container image](#container-image) |

[Dependabot](../../.github/dependabot.yml) updates dependencies weekly, except qooxdoo, which is pinned to a commit and updated on purpose, see [qooxdoo](contributing.md#qooxdoo). Its pull requests go to `devel`, except security updates, which GitHub always opens against the default branch. Change their target to `devel` by hand.

**qooxdoo compiler:** the jobs `client`, `e2e` and `isolation` build it from the submodule `client/qooxdoo`. The result is cached for each commit of the submodule, so only the first run after an update takes about two minutes longer.

**Isolation:** the job deletes all plugins that are not `required`, then builds the client and runs all remaining tests. It fails if the core needs a plugin.

**Text recognition:** the jobs `server` and `e2e` install Tesseract with English and German, and Ghostscript, because the tests of the plugin `ocr` read a real scan. `isolation` does without, because it deletes the plugin.

**Duration:** the tests of the job `server` take 9 to 18 minutes, depending on the runner, and installing Tesseract up to 5 more. The job `e2e` takes 7 to 15 minutes, because installing Tesseract and the browser can take 7 minutes by itself. A job that reaches its `timeout-minutes` is shown as cancelled, also if all tests have passed.

**Compiler warnings:** the `client` and `isolation` jobs fail if the qooxdoo compiler warns about a class, for example because of an unknown symbol. The compiler's own option `--warn-as-error` cannot be used together with `--force`, see [Development](contributing.md#development).

**Libraries `qxl.markup` and Bootlace:** they are submodules, tested and published by the workflows of their own repositories. Every job that compiles the client checks the XML files of dialogs and forms.

## Container image

The [Dockerfile](../../Dockerfile) builds the client, installs the server, and puts both into one image without Node.js, Git and uv. The workflow publishes it as `ghcr.io/cboulanger/bibliograph`, for Intel/AMD and ARM, with the token that every workflow has. The tags are explained in [Versions](../administration/deployment.md#versions).

- **Visibility:** the package is public, so servers download it without a login. If it is ever created anew, for example under another name, it can be private at first. Then change this in the settings of the package, which cannot be undone.
- **Test:** [test.sh](../../tests/deploy/test.sh) creates three deployments, one of them a demo, and tests backup, restore and update. To run it on your computer:

  ```bash
  podman build -t localhost/bibliograph:test --build-arg COMMIT=$(git rev-parse HEAD) --build-arg COMMIT_DATE=$(git log -1 --format=%cs) . && ENGINE=podman tests/deploy/test.sh
  ```

- **New programs:** if a plugin needs a program that is not a Python package, install it in the last stage of the `Dockerfile`, and check it in `test.sh`.

## Not here yet

The demo and the release preview on pull requests of PDF-TEI-Editor's pipeline follow with the first release.

## Releases

Releases use [semantic-release](https://github.com/semantic-release/semantic-release) with the configuration in [.releaserc.json](../../.releaserc.json). It reads the commit messages since the last `v*` tag, sets the version in the root `package.json`, updates `CHANGELOG.md`, and creates the tag and the GitHub release. Nothing is published to npm. The other version numbers, in `client/` and `pyproject.toml`, are not used.

`release.yml` does nothing until the repository variable `RELEASES_ENABLED` is `true`.

### Switching releases on

1. Set a baseline tag on the first commit of `main`. Without one, semantic-release starts at 1.0.0.

   ```bash
   git tag v3.99.0 "$(git rev-list --max-parents=0 origin/main)"
   git push origin v3.99.0
   ```

2. Make sure that a commit since then is marked as breaking, for example `feat!: first functional prototype`. The next version is then 4.0.0.
3. For a prerelease, create the branch `beta` from `main`, and merge `devel` into it through a pull request. For the final version, merge `devel` into `main` as usual. Pushes to it publish 4.0.0-beta.1, 4.0.0-beta.2 and so on. While a beta is open, `main` must not publish, or it releases 4.0.0. Restrict the condition in `release.yml` to `beta` until then.
4. Add a deploy key with write access and store the private key in the secret `RELEASE_DEPLOY_KEY`. The release commit is pushed with it, to `main` and to `devel`. The ruleset `main` already lets deploy keys pass. If you add one for `beta`, it has to do so too. PDF-TEI-Editor describes this [step by step](https://github.com/mpilhlt/pdf-tei-editor/blob/main/docs/development/semantic-release-setup.md).
5. Switch on:

   ```bash
   gh variable set RELEASES_ENABLED --body true
   ```

6. After the first release, change `VERSION` in the files `deploy/*.env` from `edge` to `4`, or `latest` for `local.env`, and the address in [Setup](../administration/deployment.md#setup) to `https://github.com/cboulanger/bibliograph/releases/latest/download/deploy.tar.gz`, without `--strip-components` and the directory.

To see the next version without publishing, run `GH_TOKEN=$(gh auth token) npx semantic-release --dry-run --no-ci` on `main` or `beta`.
