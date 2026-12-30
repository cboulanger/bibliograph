# Branch `devel`

Until now, every pull request went to `main`, and each merge published a new image `edge`. Now changes are collected on `devel`, as in PDF-TEI-Editor, and `main` changes only when servers should get an update. The workflow is described in [Branches](../../development/contributing.md#branches) and in the [pipeline document](../../development/ci-cd-pipeline.md#from-a-change-to-a-server).

## Decisions

- **`main` stays the default branch,** as in PDF-TEI-Editor. Visitors and the links in the documentation see the published state. The price: pull requests need an explicit target, and Dependabot's security updates have to be moved to `devel` by hand.
- **Only `devel` into `main` is a check,** because rulesets of GitHub cannot restrict the source of a pull request. It is in `commit-messages.yml`, which also runs when the target of a pull request is changed.
- **`devel` publishes no image.** Servers with `edge` get the state of `main`.
- **The image is always tested before it gets into `main`.** A check that runs only for some paths cannot be required, so `pr-tests.yml` calls `container.yml` for these pull requests, and `test` includes the result.

## Differences from PDF-TEI-Editor

- `main` does not require an up-to-date `devel`. While releases are off, nothing merges `main` back, so each pull request would need such a merge first, without any change of content.
- After a release, the workflow merges the release commit directly into `devel` instead of opening a pull request, because `devel` accepts pushes.
- Releases stay switched off, see [Switching releases on](../../development/ci-cd-pipeline.md#switching-releases-on).
