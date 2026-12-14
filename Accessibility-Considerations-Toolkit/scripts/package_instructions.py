"""Build a deterministic instruction-only ZIP from an immutable Git snapshot."""

from __future__ import annotations

import argparse
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(root), *args], stderr=subprocess.PIPE,
    )


def safe_path(path: str) -> str:
    if (
        not isinstance(path, str) or not path or "\\" in path or ":" in path
        or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in path)
        or any(part in ("", ".", "..") or part.casefold() == ".git" for part in path.split("/"))
    ):
        raise ValueError(f"Unsafe package path: {path!r}")
    return path


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def package_files(root: Path, ref: str, version: str) -> dict[str, bytes]:
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9][a-zA-Z0-9.-]*)?", version):
        raise ValueError("Version must be major.minor.patch with an optional prerelease suffix")
    root = root.resolve()
    commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    prefix_bytes = git(root, "rev-parse", "--show-prefix").rstrip(b"\n")
    prefix = prefix_bytes.decode("utf-8")
    entries = {}
    for entry in git(root, "ls-tree", "-rz", "--full-tree", commit).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        if not raw_path.startswith(prefix_bytes):
            continue
        path = raw_path[len(prefix_bytes):].decode("utf-8", errors="surrogateescape")
        mode, kind, oid = metadata.decode().split()
        entries[path] = (mode, kind, oid)

    def read(path: str) -> bytes:
        safe_path(path)
        if path not in entries:
            raise ValueError(f"Required package source missing: {path}")
        mode, kind, oid = entries[path]
        if mode not in ("100644", "100755") or kind != "blob":
            raise ValueError(f"Package source must be a regular file: {path}")
        return git(root, "cat-file", "blob", oid)

    policy = json.loads(read("instruction-package.json"))
    if not isinstance(policy, dict) or set(policy) != {
        "version", "include", "readme", "required", "overrides",
    }:
        raise ValueError("Invalid instruction package policy")
    if policy["version"] != 1:
        raise ValueError("Unsupported instruction package policy version")
    for key in ("include", "required"):
        if not isinstance(policy[key], list) or not policy[key]:
            raise ValueError(f"Package policy {key} must be a nonempty list")
        for path in policy[key]:
            safe_path(path)
    safe_path(policy["readme"])
    if not isinstance(policy["overrides"], dict):
        raise ValueError("Package overrides must map destinations to source paths")
    files = {}
    for pattern in policy["include"]:
        matches = [
            path for path in entries
            if fnmatchcase(path, pattern)
            and len(PurePosixPath(path).parts) == len(PurePosixPath(pattern).parts)
        ]
        if not matches:
            raise ValueError(f"Package pattern matches no files: {pattern}")
        for path in matches:
            files[path] = read(path)
    for destination, source in policy["overrides"].items():
        safe_path(destination)
        if destination not in files:
            raise ValueError(f"Package override destination not selected: {destination}")
        files[destination] = read(source)
    if {"README.md", "provenance.json", "distribution.json"} & files.keys():
        raise ValueError("Package policy includes a generated destination")
    for path in policy["required"]:
        if path not in files:
            raise ValueError(f"Required package file excluded: {path}")
    files["README.md"] = read(policy["readme"])
    provenance = json.loads(read("provenance.json"))
    if (
        not isinstance(provenance, dict) or provenance.get("schemaVersion") != 1
        or not isinstance(provenance.get("materials"), list)
    ):
        raise ValueError("Unsupported provenance inventory")
    materials = []
    for material in provenance["materials"]:
        content = material["content"]
        if not isinstance(content, list) or not content:
            raise ValueError("Provenance content must be a non-empty list of paths")
        for path in content:
            safe_path(path)
        included = [path for path in content if path in files]
        if not included:
            continue
        if len(included) != len(content):
            raise ValueError(f"Package only partially includes provenance material: {material['id']}")
        for key in ("requiredNotice", "requiredRepositoryNotice"):
            if material[key] not in files:
                raise ValueError(f"Required notice excluded: {material[key]}")
        materials.append(material)
    files["provenance.json"] = json_bytes({**provenance, "materials": materials})
    files["distribution.json"] = json_bytes({
        "schemaVersion": 1,
        "name": "act-instructions",
        "version": version,
        "sourceCommit": commit,
        "sourceDirectory": prefix.rstrip("/") or ".",
        "files": {
            path: hashlib.sha256(data).hexdigest() for path, data in sorted(files.items())
        },
    })
    return files


def build(root: Path, ref: str, version: str, output: Path) -> Path:
    files = package_files(root, ref, version)
    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")
    output.mkdir(parents=False)
    archive = output / f"act-instructions-{version}.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as target:
        for path, data in sorted(files.items()):
            entry = zipfile.ZipInfo(f"act-instructions-{version}/{path}", (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, data)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "SHA256SUMS").write_text(f"{checksum}  {archive.name}\n", encoding="ascii")
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--output", required=True, type=Path, help="New directory for ZIP and checksums")
    args = parser.parse_args()
    try:
        archive = build(ROOT, args.ref, args.version, args.output)
    except subprocess.CalledProcessError as error:
        print(f"Packaging failed: {error.stderr.decode(errors='replace').strip()}", file=sys.stderr)
        return 1
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"Packaging failed: {error}", file=sys.stderr)
        return 1
    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
