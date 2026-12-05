from pathlib import Path
import importlib.util
import json

import pytest

spec = importlib.util.spec_from_file_location("release_tools", Path(__file__).resolve().parents[1] / "tools/build_release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def test_publication_copy_redacts_paths_and_preserves_original_evidence(tmp_path):
    root = tmp_path / "project"
    (root / "evidence/agent").mkdir(parents=True)
    original = ('{"audit": "' + str(root) + '/artifacts/report.json"}\n').encode()
    evidence = root / "evidence/agent/report.json"
    evidence.write_bytes(original)
    (evidence.with_suffix(".sha256")).write_text(release.checksum(original) + "  report.json\n")
    (root / "README.md").write_text("Workflow: example\nInput: saved evidence\nAction: verify\nProof: report\n")
    license_text = "MIT License\nCopyright (c) 2026 example\n"
    (root / "LICENSE").write_text(license_text)
    (root / "cases/real").mkdir(parents=True)
    (root / "cases/real/private.txt").write_text("private capture excluded from publication")
    (root / "src/generated.egg-info").mkdir(parents=True)
    (root / "src/generated.egg-info/PKG-INFO").write_text("generated build metadata")
    out = root / "artifacts/stage4/release"
    result = release.build(root, out)
    assert result["redacted_views"] == 1 and result["original_evidence_unchanged"]
    assert not (out / "cases/real").exists()
    assert not (out / "src/generated.egg-info").exists()
    assert (out / "LICENSE").read_text() == license_text
    assert evidence.read_bytes() == original
    public = (out / "evidence/agent/report.json").read_text()
    assert "<PROJECT>" in public and str(root) not in public
    assert (out / "evidence/agent/report.sha256").read_text().startswith(release.checksum(public.encode()))
    ledger = json.loads((out / "PUBLICATION_PROVENANCE.json").read_text())
    row = next(r for r in ledger["files"] if r["path"].endswith("report.json"))
    assert row["original_sha256"] != row["published_sha256"]
    with pytest.raises(FileExistsError):
        release.build(root, out)


def test_publication_refuses_external_or_redirected_destination(tmp_path):
    root, outside = tmp_path / "project", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    with pytest.raises(ValueError):
        release.build(root, outside / "release")
    (root / "artifacts").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        release.build(root, root / "artifacts/stage4/release")


def test_publication_rejects_credentials_instead_of_silently_redacting_them(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "README.md").write_text("ghp_" + "a" * 36)
    with pytest.raises(ValueError, match="credential"):
        release.build(root, root / "artifacts/stage4/release")


def test_publication_rejects_source_symlink_before_copying(tmp_path):
    root = tmp_path / "project"
    (root / "docs").mkdir(parents=True)
    secret = tmp_path / "outside.txt"
    secret.write_text("not publication content")
    (root / "docs/leak.txt").symlink_to(secret)
    with pytest.raises(ValueError, match="symlink"):
        release.build(root, root / "artifacts/stage4/release")
