import hashlib
import os
import socket

import pytest
from pydantic import ValidationError

from app.analysis.contracts import FileRecord
from app.analysis.identity import source_snapshot_id
from app.analysis.options import AnalysisOptions
from app.analysis.scanner import scan_repository


def populate(root, files):
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def collect(root, **options):
    with scan_repository(root, AnalysisOptions(**options)) as scan:
        files = list(scan.files)
    return [f.record.path for f in files], scan


def opened_names(monkeypatch):
    original = os.open
    names = []

    def observed(name, flags, *args, **kwargs):
        assert flags & os.O_ACCMODE == os.O_RDONLY
        assert not flags & (os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        names.append(name)
        return original(name, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", observed)
    return names


def test_multilingual_inventory_and_coordinates(tmp_path, monkeypatch):
    # These are bytes, not modules. Executing this source would create an unexpected file.
    py = b"\xef\xbb\xbf# \xce\xbb\r\nopen('marker', 'w')"
    files = {"a.py": py, "a/x.tsx": b"<X/>", "a.jsx": b"<Y/>", "z/Worker.java": b"",
             "tool": b"#!/usr/bin/env ruby\n", "SConstruct": b"# build\n"}

    def snapshot(root):
        return [(p.relative_to(root), p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in sorted(root.rglob("*"))]

    expected = [("SConstruct", "Python", "python", "filename", 1),
                ("a.jsx", "JavaScript", "jsx", "extension", 1),
                ("a.py", "Python", "python", "extension", 2),
                ("a/x.tsx", "TypeScript", "tsx", "extension", 1),
                ("tool", "Ruby", "ruby", "shebang", 1),
                ("z/Worker.java", "Java", "java", "extension", 0)]
    inventories = []
    for dirname, inputs in [("one", files), ("two", dict(reversed(files.items())))]:
        root = tmp_path / dirname
        populate(root, inputs)
        monkeypatch.chdir(root)
        before = snapshot(root)
        records = []
        with scan_repository(root) as scan:
            for item in scan.files:
                rec = item.record
                assert isinstance(rec, FileRecord)
                data = files[rec.path]
                assert item.source.data == data
                assert rec.sha256 == hashlib.sha256(data).hexdigest()
                assert rec.sizeBytes == len(data) and rec.parseStatus == "pending"
                if rec.path == "a.py":
                    assert item.source.span(9, len(py)).startLine == 2
                assert item.detection.language == rec.language
                records.append((rec.path, rec.language, item.detection.grammar_variant,
                                item.detection.method, rec.lineCount))
            assert scan.stats.visited_entries == 8
            assert scan.stats.read_bytes == scan.stats.accepted_bytes == sum(map(len, files.values()))
            assert scan.stats.accepted_files == len(files) and not scan.diagnostics
        assert snapshot(root) == before
        inventories.append(records)
    assert inventories == [expected, expected]


def test_ignore_layers_and_pruning(tmp_path, monkeypatch):
    files = {
        ".gitignore": b"/root.py\n*.gen.py\n**/scratch/*.py\ncache/\n"
                      b"!cache/impossible.py\n\\#flag.py\nblocked.py\n",
        "root.py": b"", "sub/root.py": b"", "sub/.gitignore": b"!keep.gen.py\n/local.py\n!blocked.py\n",
        "sub/local.py": b"", "sub/other/local.py": b"", "sub/keep.gen.py": b"", "other/keep.gen.py": b"",
        "sub/blocked.py": b"", "blocked.py": b"", "a/scratch/file.py": b"", "cache/impossible.py": b"",
        "stuff/cache": b"#!/usr/bin/ruby", "#flag.py": b"", "sub/no.go": b"",
    }
    populate(tmp_path, files)
    names = opened_names(monkeypatch)
    paths, _ = collect(tmp_path, exclude_patterns=("*.go", "sub/blocked.py"))
    assert paths == ["stuff/cache", "sub/keep.gen.py", "sub/other/local.py", "sub/root.py"]
    assert not set(names) & {"impossible.py", "#flag.py", "blocked.py", "no.go", "file.py"}
    assert names.count("keep.gen.py") == 1


@pytest.mark.parametrize("policy,expected", [
    ("nested", ["sub/keep.py"]), ("root", []), ("none", ["hide.py", "sub/keep.py"]),
])
def test_ignore_file_policy(tmp_path, monkeypatch, policy, expected):
    populate(tmp_path, {".gitignore": b"*.py", "sub/.gitignore": b"!keep.py",
                        "hide.py": b"", "sub/keep.py": b""})
    names = opened_names(monkeypatch)
    assert collect(tmp_path, ignore_files=policy)[0] == expected
    assert names.count(".gitignore") == {"none": 0, "root": 1, "nested": 2}[policy]


def test_repository_rules_and_caller_exclusions_for_control_files(tmp_path, monkeypatch):
    populate(tmp_path, {".gitignore": b"*\n!*/\n", "src/.gitignore": b"!keep.py\n", "src/keep.py": b""})
    names = opened_names(monkeypatch)
    assert collect(tmp_path)[0] == ["src/keep.py"]
    names.clear()
    assert collect(tmp_path, exclude_patterns=("/src/.gitignore",))[0] == []
    assert names.count(".gitignore") == 1


def test_reincluding_directory_does_not_reinclude_every_child(tmp_path):
    populate(tmp_path, {
        ".gitignore": b"*.py\n**/root/**\n!root/deep/\n!root/deep/keep.py\n",
        "src/.gitignore": b"!*/\n", "src/nested/still-hidden.py": b"",
        "root/.gitignore": b"# control in a traversable directory\n",
        "root/deep/keep.py": b"", "root/deep/hide.rs": b"", "src/nested/ok.rs": b"",
    })
    assert collect(tmp_path)[0] == ["root/deep/keep.py", "src/nested/ok.rs"]


def test_secret_and_mandatory_names_never_opened_even_after_negation(tmp_path, monkeypatch):
    blocked = [".env.dev", ".ENV", "prod.PEM", "credentials.json", ".netrc", "private_key.py",
               "id_ed25519", "id_rsa.backup", "secrets.py", "client_secret_prod.json", "vault.p12",
               ".npmrc", "config.key", "custom-sensitive.py"]
    dirs = [".git", "vendor", ".venv", "node_modules", ".aws", "__pycache__", "dist", "target", "build"]
    paths = {name: b"#!/bin/python\n" for name in blocked}
    paths.update({d + "/never.py": b"" for d in dirs})
    paths.update({".gitignore": b"*\n!*\n!**/*\n", "ok.py": b""})
    populate(tmp_path, paths)
    names = opened_names(monkeypatch)
    found, scan = collect(tmp_path, exclude_patterns=("custom-sensitive.py",))
    assert found == ["ok.py"]
    assert not set(names) & set(blocked + dirs + ["never.py"])
    assert scan.stats.diagnostic_counts == {"EXCLUDED": len(blocked) - 1 + len(dirs), "IGNORED": 1}


def test_symlinks_hardlinks_and_special_files(tmp_path, monkeypatch):
    root = tmp_path / "root"
    outside = tmp_path / "external" / "private.py"
    populate(tmp_path, {"root/ok.py": b"", "external/private.py": b"sentinel"})
    (root / "link.py").symlink_to(outside)
    (root / "linked-dir").symlink_to(outside.parent, target_is_directory=True)
    (root / ".gitignore").symlink_to(outside)
    (root / "dangling.py").symlink_to(root / "missing")
    os.link(outside, root / "alias.py")
    os.mkfifo(root / "pipe.py")
    # Use a short relative address (macOS has a small UNIX socket path limit).
    monkeypatch.chdir(root)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind("socket.py")
        names = opened_names(monkeypatch)
        paths, scan = collect(root)
    assert paths == ["ok.py"]
    assert not set(names) & {".gitignore", "link.py", "linked-dir", "dangling.py", "alias.py",
                             "private.py", "pipe.py", "socket.py"}
    assert scan.stats.diagnostic_counts == {"SYMLINK": 4, "HARD_LINK": 1, "SPECIAL_FILE": 2}


def test_root_must_be_an_approved_directory_without_symlink_components(tmp_path):
    populate(tmp_path, {"real/sub/file.py": b""})
    (tmp_path / "alias").symlink_to(tmp_path / "real", target_is_directory=True)
    for path in ["alias", "alias/sub", "missing", "real/sub/file.py", "real/../real"]:
        with pytest.raises((OSError, ValueError)):
            collect(tmp_path / path)


def test_invalid_wire_paths_do_not_escape_into_diagnostics(tmp_path):
    populate(tmp_path, {"bad\nname.py": b"", r"bad\path.py": b"", "C:bad.py": b"", "ok.py": b""})
    paths, scan = collect(tmp_path)
    assert paths == ["ok.py"]
    assert [(d.code, d.file) for d in scan.diagnostics] == [("INVALID_PATH", None)] * 3


def test_full_byte_validation_and_bounded_detection(tmp_path):
    populate(tmp_path, {"broken.py": b"a" * 100 + b"\xff", "binary.js": b"a" * 100 + b"\0",
                        "utf16.java": b"\xff\xfeX\0", "not-text.rs": b"\x01hello",
                        "long": b"#!/usr/bin/python3.12\n", "task": b"#!/bin/node\n" + b"x" * 60,
                        "ambig.h": b"class X {};", "ambig.m": b"% example",
                        "readme": b"x" * 300, "ok.c": b""})
    paths, scan = collect(tmp_path, inspection_bytes=12)
    assert paths == ["ok.c", "task"]
    assert scan.stats.diagnostic_counts == {
        "AMBIGUOUS_LANGUAGE": 2, "BINARY": 2, "ENCODING": 2, "UNKNOWN_LANGUAGE": 2,
    }
    assert scan.stats.read_bytes == 101 * 2 + 4 + 6 + 12 * 2 + 72


def test_language_filter_includes_variants_and_avoids_known_mismatches(tmp_path, monkeypatch):
    populate(tmp_path, {"x.ts": b"", "x.tsx": b"", "task": b"#!/bin/node\n", "z.java": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, languages=("TypeScript",))
    assert paths == ["x.ts", "x.tsx"] and "z.java" not in names
    assert scan.stats.diagnostic_counts == {"LANGUAGE_FILTER": 2}


def test_file_and_total_limits_do_not_accept_prefixes(tmp_path, monkeypatch):
    populate(tmp_path, {"a.py": b"12345", "b.py": b"123", "c.py": b"123", "d.py": b"12", "e.py": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, max_total_bytes=5, max_file_bytes=3)
    assert paths == ["b.py", "d.py", "e.py"]
    assert "a.py" not in names and "c.py" not in names
    assert scan.stats.accepted_bytes == scan.stats.read_bytes == 5
    assert scan.stats.diagnostic_counts == {"FILE_SIZE_LIMIT": 1, "TOTAL_BYTES_LIMIT": 1}


def test_file_count_and_depth_budget(tmp_path, monkeypatch):
    populate(tmp_path, {"a/in.py": b"", "b.py": b"", "c.py": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, max_depth=0, max_files=1)
    assert paths == ["b.py"] and "in.py" not in names and "c.py" not in names
    assert scan.stats.diagnostic_counts == {"DEPTH_LIMIT": 1, "FILE_COUNT_LIMIT": 1}


def test_entry_limit_is_charged_before_sort_and_pruning(tmp_path, monkeypatch):
    populate(tmp_path, {".env": b"", "a.py": b"", "b/z.py": b"", "b/y.py": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, max_entries=4)
    assert paths == ["a.py"] and not {"z.py", "y.py"} & set(names)
    assert scan.stats.visited_entries == 4
    assert scan.stats.diagnostic_counts == {"ENTRY_LIMIT": 1, "EXCLUDED": 1}
    assert collect(tmp_path, max_entries=5)[0] == ["a.py", "b/y.py", "b/z.py"]
    assert collect(tmp_path, max_entries=2)[0] == []  # Cannot sort an incomplete root listing.


def test_zero_files_avoids_even_control_file_reads(tmp_path, monkeypatch):
    populate(tmp_path, {".gitignore": b"# policy", "a.py": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, max_files=0)
    assert paths == [] and scan.stats.read_bytes == scan.stats.visited_entries == 0
    assert not {"a.py", ".gitignore"} & set(names)


def test_diagnostics_cap_preserves_exact_aggregate(tmp_path):
    populate(tmp_path, {f"{n}.h": b"" for n in range(8)})
    _, scan = collect(tmp_path, max_diagnostics=2)
    assert [d.file for d in scan.diagnostics] == ["0.h", "1.h"]
    assert scan.stats.suppressed_diagnostics == 6
    assert scan.stats.diagnostic_counts == {"AMBIGUOUS_LANGUAGE": 8}


@pytest.mark.parametrize("data,options,code", [
    (b"*.py", {"max_ignore_bytes": 2}, "IGNORE_LIMIT"),
    (b"*.py\n!x.py", {"max_ignore_patterns": 1}, "IGNORE_LIMIT"),
    (b"\xff", {}, "INVALID_IGNORE"), (b"bad\\", {}, "INVALID_IGNORE"),
    (b"*a*b*c*", {}, "INVALID_IGNORE"),
])
def test_unusable_ignore_policy_fails_closed_locally(tmp_path, monkeypatch, data, options, code):
    populate(tmp_path, {"dir/.gitignore": data, "dir/hidden.py": b"", "z.py": b""})
    names = opened_names(monkeypatch)
    paths, scan = collect(tmp_path, **options)
    assert paths == ["z.py"] and "hidden.py" not in names
    assert [(d.code, d.file) for d in scan.diagnostics] == [(code, "dir/.gitignore")]


def test_read_budget_includes_rejected_probes_and_policy(tmp_path):
    populate(tmp_path, {".gitignore": b"#ok", "a": b"unknown" * 20, "b.py": b"a", "c.py": b"abc"})
    paths, scan = collect(tmp_path, max_read_bytes=9, inspection_bytes=4)
    assert paths == ["b.py"] and scan.stats.read_bytes == 8
    assert scan.stats.diagnostic_counts == {"UNKNOWN_LANGUAGE": 1, "READ_LIMIT": 1}


def test_exact_file_read_and_one_byte_verification_headroom(tmp_path, monkeypatch):
    populate(tmp_path, {"a.go": b"abc"})
    names = opened_names(monkeypatch)
    assert collect(tmp_path, max_read_bytes=3)[0] == []
    assert "a.go" not in names
    paths, scan = collect(tmp_path, max_read_bytes=4)
    assert paths == ["a.go"] and scan.stats.read_bytes == 3


def test_directory_swap_to_symlink_is_not_followed(tmp_path, monkeypatch):
    populate(tmp_path, {"root/a/old.py": b"", "root/z.py": b"", "outside/private.py": b""})
    original = os.open
    directory = tmp_path / "root/a"

    def swap(name, flags, *args, **kwargs):
        if name == "a":
            directory.rename(tmp_path / "moved")
            directory.symlink_to(tmp_path / "outside", target_is_directory=True)
        assert name != "private.py"
        return original(name, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap)
    paths, scan = collect(tmp_path / "root")
    assert paths == ["z.py"]
    assert [(d.code, d.file) for d in scan.diagnostics] == [("IO_ERROR", "a")]


@pytest.mark.parametrize("change", ["missing", "permission", "symlink", "grew", "shrank"])
def test_isolated_open_and_read_failures(tmp_path, monkeypatch, change):
    populate(tmp_path, {"a.py": b"abc", "z.py": b"safe"})
    original_open, original_read = os.open, os.read
    victim = tmp_path / "a.py"
    read_fds = set()

    def changed_open(name, flags, *args, **kw):
        if name == "a.py":
            if change == "permission":
                raise PermissionError
            if change in ("missing", "symlink"):
                victim.unlink()
                if change == "symlink":
                    victim.symlink_to(tmp_path / "z.py")
        fd = original_open(name, flags, *args, **kw)
        if name == "a.py":
            read_fds.add(fd)
        return fd

    def changed_read(fd, n):
        if fd in read_fds:
            read_fds.remove(fd)
            if change in ("grew", "shrank"):
                victim.write_bytes(b"abcdef" if change == "grew" else b"a")
        return original_read(fd, n)

    monkeypatch.setattr(os, "open", changed_open)
    monkeypatch.setattr(os, "read", changed_read)
    paths, scan = collect(tmp_path, max_file_bytes=4)
    assert paths == ["z.py"]
    code = "CHANGED" if change in ("grew", "shrank") else "IO_ERROR"
    assert [(d.code, d.file) for d in scan.diagnostics] == [(code, "a.py")]
    if change == "grew":
        assert scan.stats.read_bytes == 4 + len(b"safe")  # Only one growth sentinel read.


def test_incremental_single_open_and_early_close(tmp_path, monkeypatch):
    populate(tmp_path, {"a/one.py": b"one", "z.py": b"two"})
    names = opened_names(monkeypatch)
    with scan_repository(tmp_path) as scan:
        assert "one.py" not in names
        first = next(scan.files)
        assert first.source.data == b"one" and "z.py" not in names
    assert list(scan.files) == [] and names.count("one.py") == 1
    assert scan.stats.accepted_files == 1


@pytest.mark.parametrize("kwargs", [
    {"max_files": True}, {"max_total_bytes": -1}, {"inspection_bytes": 0}, {"max_depth": 129},
    {"languages": ("jsx",)}, {"ignore_files": "git"}, {"typo": 1}, {"exclude_patterns": ("bad\\",)},
])
def test_options_validate_before_scanning(kwargs):
    with pytest.raises(ValidationError):
        AnalysisOptions(**kwargs)


def test_options_canonical_for_m0_fingerprint():
    opts = AnalysisOptions()
    assert (opts.max_file_bytes, opts.max_total_bytes, opts.max_files, opts.max_entries) == (
        2 * 1024**2, 100 * 1024**2, 20_000, 100_000,
    )

    def fingerprint(**kwargs):
        manifest = AnalysisOptions(**kwargs).model_dump(mode="json")
        return source_snapshot_id([], "test", versions={"scanner": "1"}, options=manifest)

    assert fingerprint(languages=("Java", "Go", "Go")) == fingerprint(languages=("Go", "Java"))
    assert fingerprint(exclude_patterns=("*.go", "!x.go")) != fingerprint(exclude_patterns=("!x.go", "*.go"))
    assert fingerprint() != fingerprint(max_entries=1)
