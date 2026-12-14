"""Instruction package inventory, provenance, reproducibility, and snapshot tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

import pytest

from scripts import package_instructions as package


def snapshot(repo: Path, files: dict[str, bytes | tuple[str, bytes]]) -> str:
    repo.mkdir()
    subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
    stream = (
        b"commit refs/heads/main\n"
        b"committer Package Test <package@example.test> 1700000000 +0000\n"
        b"data 7\nfixture\n"
    )
    for path, entry in sorted(files.items()):
        mode, data = entry if isinstance(entry, tuple) else ("100644", entry)
        stream += f"M {mode} inline {path}\ndata {len(data)}\n".encode(
            "utf-8", errors="surrogateescape",
        ) + data + b"\n"
    subprocess.run(["git", "-C", str(repo), "fast-import", "--quiet"], input=stream + b"\n", check=True)
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "main"], text=True).strip()


@pytest.fixture
def sources():
    root = Path(__file__).resolve().parents[1]
    policy = json.loads((root / "instruction-package.json").read_text())
    paths = {path for pattern in policy["include"] for path in root.glob(pattern)}
    paths |= {root / name for name in (
        "instruction-package.json", "provenance.json", policy["readme"],
        *policy["overrides"].values(),
    )}
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in paths}


@pytest.mark.parametrize("prefix", ["", "Accessibility-Considerations-Toolkit/"])
def test_archive_is_reproducible_complete_and_instruction_only(tmp_path, sources, prefix):
    repo = tmp_path / "repo"
    source_files = {prefix + path: data for path, data in sources.items()}
    for path in ("README.md", "PUBLISHING.md", "publishing.json", ".env", "tests/private.txt",
                 ".github/copilot-instructions.md", "scripts/publish_act.py"):
        source_files[prefix + path] = b"PRIVATE MATERIAL NEVER PACKAGE\n"
    if prefix:
        source_files["Other-Project/file.txt"] = b"unrelated\n"
    commit = snapshot(repo, source_files)
    root = repo / prefix
    root.mkdir(exist_ok=True)
    (root / "PUBLISHING.md").write_text("dirty untracked publishing guide\n")
    first = package.build(root, commit, "1.0.0", tmp_path / "first")
    second = package.build(root, commit, "1.0.0", tmp_path / "second")
    assert first.read_bytes() == second.read_bytes()
    assert (first.parent / "SHA256SUMS").read_text() == (
        f"{hashlib.sha256(first.read_bytes()).hexdigest()}  {first.name}\n"
    )
    with zipfile.ZipFile(first) as archive:
        assert archive.testzip() is None
        files = {
            name.removeprefix("act-instructions-1.0.0/"): archive.read(name)
            for name in archive.namelist()
        }
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
    manifest = json.loads(files.pop("distribution.json"))
    assert manifest["sourceCommit"] == commit
    assert manifest["sourceDirectory"] == (prefix.rstrip("/") or ".")
    assert manifest["files"] == {
        path: hashlib.sha256(data).hexdigest() for path, data in files.items()
    }
    assert files["README.md"] == sources["release/README.md"]
    assert all(b"PRIVATE MATERIAL" not in data for data in files.values())
    assert not any(path.startswith(("tests/", "scripts/", ".github/", "release/")) for path in files)
    assert not {"PUBLISHING.md", "publishing.json", ".env"} & files.keys()
    provenance = json.loads(files["provenance.json"])
    assert {item["id"] for item in provenance["materials"]} == {
        "w3c-coga-considerations", "w3c-wcag-reference",
    }
    for item in provenance["materials"]:
        assert all(path in files for path in item["content"])
        assert item["requiredNotice"] in files
        assert item["requiredRepositoryNotice"] in files
    for path in json.loads(sources["instruction-package.json"])["required"]:
        assert path in files
    heuristic_references = re.findall(r"`(h[0-9]+-[^`/]+\.md)`", files["heuristics/index.md"].decode())
    assert heuristic_references, "Heuristic index must reference its per-heuristic files"
    for reference in heuristic_references:
        assert f"heuristics/{reference}" in files


@pytest.mark.parametrize("failure", ["notice", "partial", "required", "symlink", "empty-pattern"])
def test_incomplete_or_unsafe_packages_fail_before_output(tmp_path, sources, failure):
    policy = json.loads(sources["instruction-package.json"])
    if failure == "notice":
        sources.pop("standards/wcag-requirements.LICENSE.md")
    elif failure == "partial":
        sources.pop("schemas/4.2.10-language-and-communication.consideration.yaml")
    elif failure == "required":
        sources.pop("methodology/responsible-consideration-use.md")
    elif failure == "symlink":
        sources["considerations/link.md"] = ("120000", b"../../private")
    else:
        policy["include"].append("missing/*.md")
        sources["instruction-package.json"] = json.dumps(policy).encode()
    repo = tmp_path / "repo"
    commit = snapshot(repo, sources)
    output = tmp_path / "output"
    with pytest.raises(ValueError):
        package.build(repo, commit, "1.0.0", output)
    assert not output.exists()


@pytest.mark.parametrize("version", ["../private", "v1.0.0", "latest", "1.0", "\u0661.0.0"])
def test_invalid_versions_cannot_become_archive_paths(tmp_path, version):
    with pytest.raises(ValueError, match="Version must"):
        package.build(tmp_path, "HEAD", version, tmp_path / "output")


def test_replace_refs_do_not_change_packaged_bytes(tmp_path, sources):
    repo = tmp_path / "repo"
    commit = snapshot(repo, sources)
    original = package.package_files(repo, commit, "1.0.0")
    oid = package.git(repo, "rev-parse", f"{commit}:LICENSE.txt").decode().strip()
    replacement = subprocess.check_output(
        ["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input=b"replacement\n",
    ).decode().strip()
    subprocess.run(["git", "-C", str(repo), "replace", oid, replacement], check=True)
    assert package.package_files(repo, commit, "1.0.0") == original


def test_excluded_unsafe_and_non_utf8_paths_do_not_block_package(tmp_path, sources):
    prefix = "Accessibility-Considerations-Toolkit/"
    files = {prefix + path: data for path, data in sources.items()}
    files[prefix + "tests/\udcff.txt"] = b"excluded"
    files["Sibling/\udcff.txt"] = b"unrelated"
    repo = tmp_path / "repo"
    commit = snapshot(repo, files)
    root = repo / prefix
    root.mkdir()
    result = package.package_files(root, commit, "1.0.0")
    assert result["LICENSE.txt"] == sources["LICENSE.txt"]
    assert not any("tests/" in path or "Sibling/" in path for path in result)


def test_selected_non_utf8_path_fails_before_creating_output(tmp_path, sources):
    sources["standards/\udcff.md"] = b"invalid filename"
    repo = tmp_path / "repo"
    commit = snapshot(repo, sources)
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="Unsafe package path"):
        package.build(repo, commit, "1.0.0", output)
    assert not output.exists()


@pytest.mark.parametrize("content", ["standards/wcag-requirements.md", None, [], [42]])
def test_malformed_provenance_content_fails_before_output(tmp_path, sources, content):
    provenance = json.loads(sources["provenance.json"])
    provenance["materials"][0]["content"] = content
    sources["provenance.json"] = json.dumps(provenance).encode()
    repo = tmp_path / "repo"
    commit = snapshot(repo, sources)
    output = tmp_path / "output"
    with pytest.raises(ValueError):
        package.build(repo, commit, "1.0.0", output)
    assert not output.exists()


@pytest.mark.parametrize("inventory", [None, [], "invalid", 42])
def test_non_object_provenance_reports_cli_error_without_output(tmp_path, sources, inventory, capsys, monkeypatch):
    sources["provenance.json"] = json.dumps(inventory).encode()
    repo = tmp_path / "repo"
    snapshot(repo, sources)
    output = tmp_path / "output"
    monkeypatch.setattr(package, "ROOT", repo)
    monkeypatch.setattr("sys.argv", [
        "package_instructions.py", "--ref", "main", "--version", "1.0.0", "--output", str(output),
    ])
    assert package.main() == 1
    assert capsys.readouterr().err == "Packaging failed: Unsupported provenance inventory\n"
    assert not output.exists()


def test_packaged_source_inventory_links_resolve(tmp_path, sources):
    import posixpath
    import re

    repo = tmp_path / "repo"
    commit = snapshot(repo, sources)
    files = package.package_files(repo, commit, "1.0.0")
    inventory = files["standards/sources.md"].decode()
    assert "tests/fixtures" not in inventory
    assert "ETSI/CEN/CENELEC" in inventory and "Nielsen" in inventory
    for link in re.findall(r"\]\(([^)]+)\)", inventory):
        if "://" not in link:
            assert posixpath.normpath(posixpath.join("standards", link)) in files
