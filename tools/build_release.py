"""Create a de-identified publication copy without altering original evidence."""

from hashlib import sha256
import argparse
import io
import json
from pathlib import Path
import re
import tarfile


ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ("src", "tests", "samples", "cases/real-ci", "docs", "evidence", "tools", "submission")
FILES = ("README.md", "LICENSE", "Makefile", "pyproject.toml", ".gitattributes")
SECRET = re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16})")
PERSONAL_HOME = re.compile(r"/(?:Users|home)/(?!runner(?:/|\b))[^/\s\"'<>]+(?:/[^\s\"'<>]*)?")


def checksum(raw):
    return sha256(raw).hexdigest()


def clean(raw: bytes, root: Path):
    """Only local path redaction; never change evidence facts or source identities."""
    text = raw.decode("utf-8")
    text = text.replace(str(root.resolve()), "<PROJECT>")
    return PERSONAL_HOME.sub("<LOCAL_PATH>", text).encode("utf-8")


def scan(raw: bytes, name: str):
    if SECRET.search(raw):
        raise ValueError(f"credential-shaped content requires review: {name}")
    if name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            members = archive.getmembers()
            if (len(members) > 20000 or sum(item.size for item in members) > 64 * 1024 * 1024
                    or any(not (m.isfile() or m.isdir()) or ".." in Path(m.name).parts or m.name.startswith("/") for m in members)):
                raise ValueError(f"unsafe archive in release: {name}")
            for member in members:
                if member.isfile():
                    data = archive.extractfile(member).read()
                    if SECRET.search(data):
                        raise ValueError(f"credential-shaped archive content: {name}/{member.name}")
                    private_home = str(Path.home()).encode()
                    if private_home != b"/home/runner" and private_home in data:
                        raise ValueError(f"local identity inside archive: {name}/{member.name}")
    elif PERSONAL_HOME.search(raw.decode("utf-8", errors="ignore")):
        raise ValueError(f"personal absolute path remains: {name}")


def build(root: Path, destination: Path):
    root, destination = root.resolve(), destination.absolute()
    boundary = root / "artifacts/stage4"
    if boundary.resolve() != boundary or destination.resolve() != destination or not destination.is_relative_to(boundary):
        raise ValueError("release output must be a real directory inside this competition project's artifacts/stage4")
    if destination.exists():
        raise FileExistsError("release output already exists; preserve it and choose a new directory")
    inputs = [root / name for name in FILES if (root / name).is_file()]
    for name in DIRECTORIES:
        inputs.extend(f for f in (root / name).rglob("*") if f.is_file()
                      and not any(part in ("__pycache__", ".pytest_cache", ".git") or part.endswith(".egg-info") for part in f.parts))
    records, content = [], {}
    for file in sorted(inputs):
        name = file.relative_to(root).as_posix()
        if file.is_symlink() or not file.resolve().is_relative_to(root):
            raise ValueError(f"symlink or escaping publication input: {name}")
        original = file.read_bytes()
        if name.startswith("cases/") or name.endswith((".tar.gz", ".tgz", ".mp4", ".png")):
            public = original
        else:
            public = clean(original, root)
        scan(public, name)
        content[name] = public
        records.append({"path": name, "original_sha256": checksum(original), "published_sha256": checksum(public),
                        "transformation": "local_absolute_paths_redacted" if public != original else "unchanged"})
    # These lists describe historical sources, not the current public workspace.
    # Preserve them; reissue bundle checksum lists only when their bytes changed.
    for name, raw in list(content.items()):
        if name.endswith(".sha256"):
            parts = raw.decode().strip().split("  ", 1)
            target = str(Path(name).parent / parts[1]) if len(parts) == 2 else ""
            if target in content:
                content[name] = f"{checksum(content[target])}  {parts[1]}\n".encode()
    for folder in ("evidence/agent", "evidence/sie"):
        manifest = folder + "/SHA256SUMS"
        if manifest in content:
            content[manifest] = "".join(
                f"{checksum(raw)}  {name.removeprefix(folder + '/')}\n"
                for name, raw in sorted(content.items()) if name.startswith(folder + "/") and name != manifest).encode()
    content[".gitignore"] = b"/artifacts/\n/.venv/\n/.uv-cache/\n/.hf-cache/\n/.sie-cache/\n/.sie.sock\n__pycache__/\n.pytest_cache/\n*.py[cod]\n*.egg-info/\nbuild/\ndist/\n"
    for row in records:
        row["published_sha256"] = checksum(content[row["path"]])
        if content[row["path"]] != (root / row["path"]).read_bytes() and row["transformation"] == "unchanged":
            row["transformation"] = "checksum_list_reissued_for_redacted_views"
    ledger = {"schema_version": 1, "purpose": "Publication copy; unredacted local evidence is retained separately.",
              "privacy": "Local absolute paths are removed from derived views. Original public upstream CI/source artifacts remain byte-exact. No private registration links or email exports are included.",
              "source_integrity": "Original artifact identities and model inputs/scores are not invented. Redacted receipts have new hashes, recorded alongside the original hashes below.",
              "files": records}
    content["PUBLICATION_PROVENANCE.json"] = (json.dumps(ledger, indent=2, sort_keys=True) + "\n").encode()
    for name, raw in content.items():
        scan(raw, name)
    destination.mkdir(parents=True)
    for name, raw in content.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (destination / "PUBLICATION_SHA256SUMS").write_text("".join(
        f"{checksum(raw)}  {name}\n" for name, raw in sorted(content.items())))
    return {"files": len(content), "redacted_views": sum(row["transformation"] == "local_absolute_paths_redacted" for row in records),
            "original_evidence_unchanged": all(checksum((root / row["path"]).read_bytes()) == row["original_sha256"] for row in records)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(ROOT, args.output), indent=2))
