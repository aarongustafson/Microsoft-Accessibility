# ACT instruction ZIP releases

ACT versions independently of other projects in the public monorepo. Use tags such as `act-v1.0.0`
and release assets `act-instructions-1.0.0.zip` and `SHA256SUMS`. GitHub's automatic source archives
still contain the whole monorepo; download the named instruction ZIP instead.

## Package contents

[instruction-package.json](../instruction-package.json) is a separate, reviewed allowlist for the
consumable instruction package. It includes Markdown considerations, schemas, heuristics,
methodology, standards, licenses, and required third-party notices. The package README comes from
[release/README.md](README.md), not the repository overview.

The packager excludes development tooling, tests, fixtures, repository agent instructions,
workflows, and publishing documentation. It filters the provenance inventory to included materials,
rejects partially included materials and missing notices, and records the exact source commit and
per-file SHA-256 hashes in `distribution.json`.

The package-scoped [source inventory](sources.md) replaces `standards/sources.md` inside the ZIP.
Its links are written for that final location and omit the development-fixture entry.

The ZIP uses sorted entries, fixed timestamps/permissions, and uncompressed storage for reproducible
bytes without compression-library differences. It reads committed Git blobs, not dirty or untracked
files; the manifest and package README are read from that same commit.

## Local preview

From the toolkit directory (the repository root in a standalone checkout), run:

```sh
python tests/validate_structure.py
python -m pytest tests/validate_structure.py tests -q
python scripts/package_instructions.py --version 1.0.0-preview --ref HEAD --output /path/to/new-act-package
```

The output directory must not already exist. Check the ZIP inventory, notices, provenance, README
links, `distribution.json`, and `SHA256SUMS`. The packager needs only Git and Python's standard
library; source validation still uses the development dependencies.

Private builds are previews only: they may record private commit identifiers. Official releases must
be built from the reviewed public commit by the public release workflow. Do not copy private preview
ZIPs or their metadata to a public release.

## Public monorepo workflow

The dedicated root workflow `.github/workflows/act-release.yml` builds and tests only ACT. Manual
runs produce preview workflow artifacts, not releases. A tag matching `act-v*` validates the
selected public commit and creates a **draft** GitHub Release with the ZIP and checksums. Review the
draft and publish it manually. No release is marked as the monorepo-wide latest release, and notes
are ACT-specific rather than generated from unrelated project commits.

Before **any public preview run or release tag**, record source-version checks, reuse clearance, and
any additional required notices for the EN 301 549 excerpts and Nielsen heuristic definitions.
Follow [the source inventory](../standards/sources.md); tests and attribution do not establish
permission to redistribute. This prerequisite applies to downloadable workflow artifacts too.

Ask a repository administrator to enforce a tag ruleset for `act-v*` that prevents updates and
deletions, with no routine bypass, from tag creation through publication. The release job verifies
that the remote tag still peels to the built commit, but that check cannot prevent subsequent tag
changes. Do not publish without the protection in place.

1. Merge the reviewed ACT changes into public `main`, including package tests.
2. Select a version and tag the exact reviewed public `main` commit:

   ```sh
   git tag -a act-v1.0.0 <reviewed-public-commit> -m "ACT 1.0.0"
   git push origin refs/tags/act-v1.0.0
   ```

3. Wait for validation/build and download the workflow artifact to inspect its ZIP and checksums.
4. Review the draft release's version, source commit, assets, and ACT-only notes. Publish using an
   explicit latest-release opt-out, rather than the web UI's default publish behavior:

   ```sh
   gh release edit act-v1.0.0 --repo microsoft/Microsoft-Accessibility --draft=false --latest=false
   ```

   For a prerelease tag such as `act-v1.0.0-rc.1`, retain the prerelease classification:

   ```sh
   gh release edit act-v1.0.0-rc.1 --repo microsoft/Microsoft-Accessibility --draft=false --prerelease --latest=false
   ```

Do not move published tags or replace existing release assets. Use a new version for corrections.
The workflow has a read-only build job; only the tag-triggered release job can write releases. No
private repository access or authenticated model evaluation is needed.
