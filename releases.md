# Releases

## Building packages

Use the yesb version pinned in `release.toml` with Python 3.11+ and Docker
with `buildx`:

```sh
uvx yesb@0.3.2 check
uvx yesb@0.3.2 build
uvx yesb@0.3.2 lint
```

`yesb build` compiles the GTK app and both provider plugins for Linux amd64
and arm64, then writes packages and downloads to `dist/`:

```
dist/
  promptr_x.y.z_amd64.deb
  promptr_x.y.z_arm64.deb
  promptr-x.y.z-1.x86_64.rpm
  promptr-x.y.z-1.aarch64.rpm
  promptr_x.y.z_linux_amd64.tar.gz
  promptr_x.y.z_linux_arm64.tar.gz
  promptr-x.y.z-x86_64.AppImage
  promptr-x.y.z-aarch64.AppImage
  SHA256SUMS
```

Each file also has a `.sha256` sidecar. `yesb` reads the AUR recipes
from `PKGBUILD.source` and `PKGBUILD`; it does not copy them into `dist/`.

For signed RPMs locally, export the RPM signing key variables described below
before both `build` and `lint`. Inspect and test each repository separately
with its own signing environment:

```sh
uvx yesb@0.3.2 --env apt.env serve apt
uvx yesb@0.3.2 --env rpm.env serve rpm
```

Both commands print container commands for an install test. Pass `--port` if
port 8080 is already in use.

## GitHub release workflow

The workflow in `.github/workflows/release.yml` runs on pushed `v*` tags. A
manual `workflow_dispatch` runs only the read-only build and validation path.

1. On `release/vX.Y.Z`, update `VERSION`, the AUR recipes, and `CHANGELOG.md`.
2. Run the pinned `yesb check`, `build`, and `lint` commands above and verify
   the packages and checksums.
3. Merge the release PR and push a signed `vX.Y.Z` tag on the merged commit.
4. The guard job rejects tags that are not stable `vX.Y.Z`, do not match
   `VERSION`, or do not point to a commit on `main`.
5. The `build` job compiles unsigned binaries and packages without repository
   secrets and uploads them. The protected `release` job in the `ci-approval`
   environment downloads and verifies them, signs the RPMs with the RPM key,
   lints, and refreshes and verifies checksums before publishing.
6. Publication uploads GitHub release assets, direct downloads and per-file
   checksums, signed APT and RPM repositories, and the AUR recipes in that
   order.

Manual validation checks `VERSION`, runs `yesb check`, builds unsigned
packages, lints them, and verifies `SHA256SUMS`. It uses no secrets and
uploads or publishes nothing.

### Secrets

Protect the `ci-approval` environment with required reviewers and store these
environment secrets there. The workflow uses the automatic `github.token`
for GitHub releases; no PAT secret is
needed.

| Secret | Used by |
| --- | --- |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_ENDPOINT_URL`, `AWS_BUCKET` | bucket downloads, APT repository, RPM repository |
| `APT_GPG_PRIVATE_KEY`, `APT_GPG_KEY_ID`, `APT_GPG_PASSPHRASE` | APT repository signing |
| `RPM_GPG_PRIVATE_KEY`, `RPM_GPG_KEY_ID`, `RPM_GPG_PASSPHRASE` | RPM signing, lint and RPM repository signing |
| `AUR_SSH_PRIVATE_KEY` | AUR SSH authentication |
| `GIT_GPG_PRIVATE_KEY`, `GIT_GPG_KEY_ID`, `GIT_GPG_PASSPHRASE` | signed AUR commits |

The legacy storage is Cloudflare R2 through `AWS_ENDPOINT_URL`, so
`AWS_REGION` stays unset. Each publisher step imports only its own identity
into a temporary `GNUPGHOME`; the recipe SSH and Git commit signing identities
are separate from both repository keys. Set the repository secrets with
`gh secret set NAME --env ci-approval < FILE`.

### Local publishing

`yesb plan` and `yesb publish` need a target or `--all`. Pass an environment
file with the credentials for that target so the APT, RPM, and AUR identities
stay separate:

```sh
uvx yesb@0.3.2 --env apt.env plan apt
uvx yesb@0.3.2 --env apt.env publish apt
```

Publish targets in dependency order (`github`, `bucket`, `apt`, `rpm`, `aur`).
User-facing APT and DNF repository setup is documented in `README.md`.

## APT and RPM history

Keep APT and RPM history in the bucket until the original packages are
verified on GitHub. Check both redirects before switching to GitHub history.

```text
https://packages.toxdes.com/apt/pool/gh/promptr/<tag>/<file>
  -> https://github.com/toxdes/promptr/releases/download/<tag>/<file>

https://packages.toxdes.com/rpm/gh/promptr/<tag>/<file>
  -> https://github.com/toxdes/promptr/releases/download/<tag>/<file>
```

The `<repo>` segment is the GitHub repository name (`promptr`). Keep legacy
`gh/<tag>/<file>` redirects while entries indexed by earlier yesb versions
remain in existing repository metadata. New entries use the repository-scoped
paths above.

Direct downloads use the `releases/` prefix. AppImage and archive filenames
follow yesb's current conventions (`-x86_64.AppImage`, `-aarch64.AppImage`,
and `_linux_amd64.tar.gz`, `_linux_arm64.tar.gz`); files published under older
names remain immutable in the bucket.

### Backfilling legacy releases

Use the standalone migration tools from a yesb 0.3.2 checkout. Run
`scripts/migrations/backfill_github.py` with trusted local tags that still
have legacy `release.toml` manifests and review the dry run before `--apply`.
Older release tags without that manifest cannot be reconstructed
automatically. Uploading GitHub assets alone does not create missing APT or
RPM index entries; use `scripts/migrations/preview_history.py` to inspect
history and `scripts/migrations/recover_packages.py` for verified legacy
packages when originals are unavailable. Keep backfilling separate from a new
version's publish.
