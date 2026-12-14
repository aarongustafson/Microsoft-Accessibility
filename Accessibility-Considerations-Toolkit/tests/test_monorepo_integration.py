"""Accessibility Considerations Toolkit (Act) workflow, instruction, and governance contracts."""

from __future__ import annotations

from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import shutil

import pytest
import yaml

from tests import validate_structure

ROOT = validate_structure.GOVERNANCE_ROOT
RESOURCE = validate_structure.REPO_ROOT
WORKFLOW = ROOT / ".github" / "workflows" / "act-validate.yml"
INSTRUCTIONS = ROOT / ".github" / "instructions" / "act.instructions.md"
SKILL = ROOT / ".github" / "skills" / "consideration-to-schema" / "SKILL.md"
requires_bash = pytest.mark.skipif(
    os.name != "posix" or shutil.which("bash") is None,
    reason="Executes GitHub Actions Bash steps with POSIX executable mocks",
)


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    return yaml.safe_load(text.split("---", 2)[1])


def test_workflow_runs_only_resource_commands_without_model_authentication():
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["defaults"]["run"]["working-directory"] == RESOURCE.name
    assert set(workflow["on"]) == {"pull_request", "push", "workflow_dispatch"}
    assert workflow["on"]["push"]["branches"] == ["main"]
    job = workflow["jobs"]["validate"]
    assert job["strategy"]["matrix"]["python-version"] == ["3.12", "3.14"]
    steps = job["steps"]
    assert steps[0]["uses"] == "actions/checkout@v4"
    assert steps[0]["with"]["persist-credentials"] == "false"
    assert all("working-directory" not in step for step in steps)
    commands = [step["run"] for step in steps if "run" in step]
    assert commands == [
        "python -m pip install -r requirements-dev.txt",
        "python -m pip check",
        "python tests/validate_structure.py\n"
        "python -m pytest tests/validate_structure.py tests -q\n",
        "python -m pytest tests/test_schema_loading.py tests/test_prompt_safeguards.py "
        "tests/evals/sub_agents/test_per_heuristic_loading.py -q",
    ]
    assert steps[-1]["env"] == {"CONSIDERATION_SOURCE": "schema"}
    assert not any("secrets." in str(step) for step in steps)


@pytest.mark.parametrize("event", ["pull_request", "push"])
def test_workflow_path_filters_cover_act_but_not_windows_changes(event):
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    filters = workflow["on"][event]["paths"]
    expected = {
        "Accessibility-Considerations-Toolkit/**",
        ".github/workflows/act-validate.yml",
        ".github/workflows/act-release.yml",
        ".github/instructions/act.instructions.md",
        ".github/skills/consideration-to-schema/**",
        ".github/CODEOWNERS",
        ".github/PULL_REQUEST_TEMPLATE.md",
    }
    assert set(filters) == expected
    for path in (
        "Accessibility-Considerations-Toolkit/considerations/4.2.1-nonvisual-access.md",
        "Accessibility-Considerations-Toolkit/schemas/_shared-considerations.yaml",
        "Accessibility-Considerations-Toolkit/requirements-dev.txt",
        "Accessibility-Considerations-Toolkit/tests/test_monorepo_integration.py",
        ".github/skills/consideration-to-schema/SKILL.md",
        ".github/instructions/act.instructions.md",
        ".github/workflows/act-validate.yml",
        ".github/workflows/act-release.yml",
        ".github/CODEOWNERS",
        ".github/PULL_REQUEST_TEMPLATE.md",
    ):
        assert any(fnmatchcase(path, pattern) for pattern in filters), path
    for path in (
        "Maximize-All-Windows/src/Program.cs",
        ".github/workflows/release.yml",
        "Unrelated-Project/README.md",
    ):
        assert not any(fnmatchcase(path, pattern) for pattern in filters), path


def test_agent_instructions_and_skill_resolve_only_the_toolkit():
    instruction = _frontmatter(INSTRUCTIONS)
    assert instruction["description"]
    patterns = instruction["applyTo"].split(",")
    assert "Accessibility-Considerations-Toolkit/**" in patterns
    assert not any(fnmatchcase("Maximize-All-Windows/src/Program.cs", p) for p in patterns)
    assert (INSTRUCTIONS.parent / "../../Accessibility-Considerations-Toolkit/AGENTS.md").resolve() == (
        RESOURCE / "AGENTS.md"
    )
    skill = _frontmatter(SKILL)
    assert skill["name"] == SKILL.parent.name == "consideration-to-schema"
    assert skill["user-invocable"] is True
    assert skill["disable-model-invocation"] is False
    assert (SKILL.parent / "../../../Accessibility-Considerations-Toolkit").resolve() == RESOURCE
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    assert "All paths and commands below are relative to `Accessibility-Considerations-Toolkit`" in text
    assert "Markdown under `considerations/` is the source of truth" in text
    assert "Never create or update Markdown from schema YAML" in text


def test_governance_uses_monorepo_root_not_nested_github():
    assert ROOT == RESOURCE.parent
    assert not (RESOURCE / ".github" / "CODEOWNERS").exists()
    assert not (RESOURCE / ".github" / "PULL_REQUEST_TEMPLATE.md").exists()
    codeowners = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    assert not validate_structure.validate_codeowners(codeowners)
    template = (ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    assert "For other projects, mark them not applicable" in template


def test_resource_local_paths_do_not_satisfy_monorepo_ownership():
    nested_policy = "\n".join(
        f"{path.replace('/Accessibility-Considerations-Toolkit', '')} "
        + " ".join(validate_structure.REQUIRED_CODEOWNERS)
        for path in validate_structure.PROMPT_BEARING_CODEOWNER_PATHS
    )
    assert validate_structure.validate_codeowners(nested_policy)


def test_markdown_formatter_is_pinned_and_scoped_to_resource():
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"]["markdown"]["steps"]
    assert steps[1]["with"]["node-version"] == "22"
    assert steps[2]["run"] == "npm ci --ignore-scripts"
    assert steps[3]["run"] == "npm run format:md:check"
    package = json.loads((RESOURCE / "package.json").read_text())
    assert package["devDependencies"]["prettier"] == "3.6.2"
    for command in package["scripts"].values():
        assert '"**/*.md"' in command
        assert "../.github/skills/consideration-to-schema/SKILL.md" in command
        assert "../.github/instructions/act.instructions.md" in command
        assert "Maximize-All-Windows" not in command
        assert "--config .prettierrc.json" in command


def test_release_workflow_separates_preview_builds_from_draft_publication():
    workflow = yaml.load(
        (ROOT / ".github/workflows/act-release.yml").read_text(), Loader=yaml.BaseLoader,
    )
    assert workflow["on"]["push"]["tags"] == ["act-v*"]
    assert set(workflow["on"]) == {"push", "workflow_dispatch"}
    assert workflow["permissions"] == {"contents": "read"}
    build = workflow["jobs"]["build"]
    assert "permissions" not in build
    assert build["defaults"]["run"]["working-directory"] == RESOURCE.name
    assert build["steps"][0]["with"]["persist-credentials"] == "false"
    commands = "\n".join(step.get("run", "") for step in build["steps"])
    assert "git merge-base --is-ancestor HEAD refs/remotes/origin/main" in commands
    assert build["outputs"]["commit"] == "${{ steps.version.outputs.commit }}"
    assert build["outputs"]["checksum"] == "${{ steps.package.outputs.checksum }}"
    assert "cmp " in commands and "sha256sum --check SHA256SUMS" in commands
    assert not any("upload-artifact@" in step.get("uses", "") for step in build["steps"])
    distribution = workflow["jobs"]["distribute"]
    assert workflow["on"]["workflow_dispatch"]["inputs"]["distribute"]["default"] == "false"
    assert distribution["if"] == "github.event_name == 'push' || inputs.distribute == true"
    assert distribution["needs"] == "build"
    assert distribution["environment"]["name"] == "act-public-distribution"
    assert distribution["environment"]["url"].endswith("/commit/${{ needs.build.outputs.commit }}")
    assert distribution["steps"][0]["with"]["ref"] == "${{ needs.build.outputs.commit }}"
    assert "permissions" not in distribution
    rebuild = distribution["steps"][-2]
    assert rebuild["env"]["CHECKSUM"] == "${{ needs.build.outputs.checksum }}"
    assert 'sha256sum --check -' in rebuild["run"]
    assert "upload-artifact@" in distribution["steps"][-1]["uses"]
    assert distribution["outputs"]["artifact_name"] == "${{ steps.package.outputs.artifact_name }}"
    assert distribution["steps"][-1]["with"]["name"] == "${{ steps.package.outputs.artifact_name }}"
    assert rebuild["env"]["ARTIFACT_NAME"] == "act-instructions-${{ github.run_id }}-${{ github.run_attempt }}"
    release = workflow["jobs"]["draft-release"]
    assert "github.event_name == 'push'" in release["if"]
    assert "refs/tags/act-v" in release["if"]
    assert release["needs"] == ["build", "distribute"]
    assert release["permissions"] == {"contents": "write"}
    assert release["steps"][0]["with"]["name"] == "${{ needs.distribute.outputs.artifact_name }}"
    publish = release["steps"][-1]
    verify = release["steps"][-2]
    assert verify["env"]["BUILT_COMMIT"] == "${{ needs.build.outputs.commit }}"
    assert "git ls-remote" in verify["run"] and '"refs/tags/$TAG^{}"' in verify["run"]
    assert 'if [ "$actual" != "$BUILT_COMMIT" ]' in verify["run"]
    assert "--verify-tag --draft --latest=false" in publish["run"]
    assert "--clobber" not in publish["run"]
    assert "--generate-notes" not in publish["run"]
    assert not any("uses" in step and "checkout" in step["uses"] for step in release["steps"])
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                revision = step["uses"].split("@")[1]
                assert len(revision) == 40 and all(c in "0123456789abcdef" for c in revision)


@requires_bash
@pytest.mark.parametrize(("peeled", "success"), [
    ("", True), ("a" * 40, True), ("b" * 40, False), ("missing", False),
    ("suffix-only", False),
])
def test_release_rejects_retargeted_or_missing_remote_tag(tmp_path, peeled, success):
    import os
    import subprocess

    workflow = yaml.load(
        (ROOT / ".github/workflows/act-release.yml").read_text(), Loader=yaml.BaseLoader,
    )
    command = workflow["jobs"]["draft-release"]["steps"][-2]["run"]
    commit = "a" * 40
    if peeled in ("missing", "suffix-only"):
        refs = ""
    elif peeled:
        refs = f"{'c' * 40}\\trefs/tags/act-v1.0.0\\n{peeled}\\trefs/tags/act-v1.0.0^{{}}\\n"
    else:
        refs = f"{commit}\\trefs/tags/act-v1.0.0\\n"
    if peeled != "missing":
        refs += f"{commit}\\trefs/heads/extra/refs/tags/act-v1.0.0\\n"
        refs += f"{'b' * 40}\\trefs/tags/extra/refs/tags/act-v1.0.0^{{}}\\n"
    mock = tmp_path / "git"
    mock.write_text("#!/bin/sh\nprintf '%b' \"$MOCK_REFS\"\n")
    mock.chmod(0o755)
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command], env={
        **os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "MOCK_REFS": refs,
        "BUILT_COMMIT": commit, "GH_REPO": "example/public", "TAG": "act-v1.0.0",
    }, capture_output=True)
    assert (result.returncode == 0) == success


@requires_bash
@pytest.mark.parametrize(("version", "prerelease"), [("1.0.0", False), ("1.0.0-rc.1", True)])
@pytest.mark.parametrize("status", ["404", "200", "403", "500", "network"])
def test_release_checks_existing_tag_and_classifies_new_releases(tmp_path, version, prerelease, status):
    import os
    import subprocess

    workflow = yaml.load(
        (ROOT / ".github/workflows/act-release.yml").read_text(), Loader=yaml.BaseLoader,
    )
    command = workflow["jobs"]["draft-release"]["steps"][-1]["run"]
    (tmp_path / "package").mkdir()
    for name, body in (
        ("sha256sum", "exit 0"),
        ("gh", 'if [ "$1" = api ]; then\n'
               '  printf "%s\\n" "$@" > "$API_ARGUMENTS"\n'
               '  if [ "$STATUS" = network ]; then exit 1; fi\n'
               '  printf "HTTP/2.0 %s\\n" "$STATUS"\n'
               '  if [ "$STATUS" = 200 ]; then exit 0; else exit 1; fi\n'
               'fi\nprintf "%s\\n" "$@" > "$ARGUMENTS"'),
    ):
        mock = tmp_path / name
        mock.write_text(f"#!/bin/sh\n{body}\n")
        mock.chmod(0o755)
    arguments = tmp_path / "arguments"
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command], cwd=tmp_path, env={
        **os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "ARGUMENTS": str(arguments),
        "VERSION": version, "TAG": f"act-v{version}", "BUILT_COMMIT": "a" * 40,
        "GH_REPO": "example/public", "RUNNER_TEMP": str(tmp_path), "STATUS": status,
        "API_ARGUMENTS": str(tmp_path / "api-arguments"),
    }, capture_output=True, text=True)
    assert (tmp_path / "api-arguments").read_text().splitlines() == [
        "api", "--include", f"repos/example/public/releases/tags/act-v{version}",
    ]
    assert (result.returncode == 0) == (status == "404")
    if status != "404":
        assert not arguments.exists()
        assert ("upload only missing files" if status == "200" else "Could not establish") in result.stdout
        return
    args = arguments.read_text().splitlines()
    assert ("--prerelease" in args) == prerelease
    assert "--draft" in args and "--latest=false" in args


@requires_bash
@pytest.mark.parametrize(("version", "success"), [("1.2.3-rc.1", True), ("\u0661.2.3", False)])
def test_release_version_validation_rejects_non_ascii_digits(tmp_path, version, success):
    import os
    import subprocess
    import sys

    workflow = yaml.load(
        (ROOT / ".github/workflows/act-release.yml").read_text(), Loader=yaml.BaseLoader,
    )
    command = next(
        step["run"] for step in workflow["jobs"]["build"]["steps"] if step.get("id") == "version"
    )
    mock = tmp_path / "git"
    mock.write_text('#!/bin/sh\nprintf "%s\\n" "$BUILT_COMMIT"\n')
    mock.chmod(0o755)
    (tmp_path / "python").symlink_to(sys.executable)
    output = tmp_path / "output"
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command], env={
        **os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "EVENT": "push",
        "REF_NAME": f"act-v{version}", "GITHUB_OUTPUT": str(output), "BUILT_COMMIT": "a" * 40,
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
    }, capture_output=True)
    assert (result.returncode == 0) == success
    if success:
        assert output.read_text().splitlines() == [f"version={version}", f"commit={'a' * 40}"]


@requires_bash
@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="Requires runner checksum utility")
@pytest.mark.parametrize("changed", [False, True])
def test_distribution_rebuild_must_match_tested_archive(tmp_path, changed):
    import hashlib
    import subprocess

    workflow = yaml.load(
        (ROOT / ".github/workflows/act-release.yml").read_text(), Loader=yaml.BaseLoader,
    )
    command = workflow["jobs"]["distribute"]["steps"][-2]["run"]
    mock = tmp_path / "python"
    mock.write_text(
        '#!/bin/sh\nmkdir "$RUNNER_TEMP/act-package"\n'
        'printf "%s" "$CONTENT" > "$RUNNER_TEMP/act-package/act-instructions-$VERSION.zip"\n',
    )
    mock.chmod(0o755)
    result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command], env={
        **os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "RUNNER_TEMP": str(tmp_path), "VERSION": "1.0.0", "BUILT_COMMIT": "a" * 40,
        "CHECKSUM": hashlib.sha256(b"tested").hexdigest(),
        "CONTENT": "changed" if changed else "tested",
        "ARTIFACT_NAME": "act-instructions-100-2", "GITHUB_OUTPUT": str(tmp_path / "output"),
    }, capture_output=True)
    assert (result.returncode == 0) == (not changed)
    if not changed:
        assert (tmp_path / "output").read_text() == "artifact_name=act-instructions-100-2\n"
    else:
        assert not (tmp_path / "output").exists()


@requires_bash
@pytest.mark.parametrize("failure", ["fetch", "merge-base", "tag", "none"])
def test_documented_release_commands_stop_on_failure(tmp_path, failure):
    import re
    import subprocess

    guide = (RESOURCE / "release/RELEASING.md").read_text()
    command = next(block for block in re.findall(r"```sh\n(.*?)```", guide, re.S)
                   if "reviewed_commit=" in block)
    mock = tmp_path / "git"
    mock.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$1" >> "$COMMANDS"\n'
        'if [ "$1" = "$FAILURE" ]; then exit 1; fi\n',
    )
    mock.chmod(0o755)
    log = tmp_path / "commands"
    result = subprocess.run(["bash", "-c", command], env={
        **os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "COMMANDS": str(log), "FAILURE": failure,
    }, capture_output=True)
    expected = ["fetch", "merge-base", "tag", "push"]
    assert log.read_text().splitlines() == (
        expected if failure == "none" else expected[:expected.index(failure) + 1]
    )
    assert (result.returncode == 0) == (failure == "none")
