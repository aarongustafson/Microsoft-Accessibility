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
runs default to build-only: ZIPs are checked on the runner but are not uploaded. Select the
`distribute` input to request a downloadable preview, not a release. A tag matching `act-v*`
requests a **draft** GitHub Release. Both distribution paths wait for approval in the
`act-public-distribution` environment before uploading any ZIP. The approved job checks out the
exact tested commit, rebuilds without transferring an unapproved artifact, and verifies the tested
ZIP checksum before upload. Review the draft and publish it manually. No release is marked as the
monorepo-wide latest release, and notes are ACT-specific rather than generated from unrelated
project commits.

Artifacts are named `act-instructions-<run-id>-<run-attempt>` so rerunning all jobs does not collide
with an earlier upload. The distribution job exposes the actual uploaded name to the release job; a
release-only retry continues to download that original artifact.

If a release for the exact tag already exists, the workflow stops rather than recreating it or
replacing assets. This can happen when draft creation succeeds but an asset upload fails. Inspect
the existing release and compare its commit and any uploaded files against the approved workflow
artifact. For a matching draft, upload only missing files; do not overwrite existing files or
automatically publish it. If the release is already published or any content differs, stop and
investigate before making changes.

Before **any public artifact upload or release tag**, record source-version checks, reuse clearance,
and any additional required notices for the EN 301 549 excerpts and Nielsen heuristic definitions.
Follow [the source inventory](../standards/sources.md); tests and attribution do not establish
permission to redistribute. Local and build-only previews do not require distribution approval.

### Administrator setup (before enabling distribution)

In the public repository's **Settings → Environments**, create `act-public-distribution`:

1. Enable **Required reviewers** and select the ACT maintainer (or a maintainer team).
2. Leave **Prevent self-review** unchecked so a sole maintainer can approve their own run.
3. Disable administrator bypass of protection rules; approval, not bypass, is the normal path.
4. Under deployment branches and tags, allow only the `main` branch and `act-v*` tags.
5. Save and verify the required-reviewer rule before requesting any distribution run. Merely
   referencing an environment in workflow YAML does not configure its protection; GitHub can
   automatically create an unprotected environment if it is missing.

The approval links to the exact built commit, also shown in the build job summary. Before clicking
**Approve and deploy**, add an approval comment recording that SHA, source-version checks,
redistribution clearance, and required notices, or link a durable clearance record covering them.
For unchanged material, reference existing clearance and explain why it still applies to the
packaged files. Each distribution run requires approval, but not a new rights review when the
existing clearance remains applicable. This is a deliberate publishing checkpoint, not an
independent second-person review.

In **Settings → Rules → Rulesets**, configure two active tag rulesets targeting `act-v*`:

- Restrict **creation** to trusted release maintainers through a narrowly scoped bypass role/team.
  Those maintainers must independently verify that the selected commit is reachable from public
  `main` before creating or pushing a tag.
- Separately restrict **updates and deletions**, with no routine bypass, from creation through
  publication. Keep the creator bypass out of this ruleset.

A tag push executes the workflow from the tagged commit, so its `origin/main` check cannot
independently establish that the workflow itself is trusted. The release job also verifies that the
exact remote tag still peels to the built commit, but that check cannot prevent later tag changes.
Do not distribute without the environment protection and tag rulesets in place.

### Maintainer release steps

1. Merge the reviewed ACT changes into public `main`, including package tests.
2. Fetch public `main`, independently verify the reviewed commit is reachable from it, and tag it:

   ```sh
   reviewed_commit=REPLACE_WITH_REVIEWED_COMMIT_SHA
   git fetch origin refs/heads/main &&
     git merge-base --is-ancestor "$reviewed_commit" FETCH_HEAD &&
     git tag -a act-v1.0.0 "$reviewed_commit" -m "ACT 1.0.0" &&
     git push origin refs/tags/act-v1.0.0
   ```

3. Wait for validation/build, record clearance for the displayed commit, and approve the pending
   `act-public-distribution` job. Download the resulting artifact and inspect its ZIP and checksums.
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
