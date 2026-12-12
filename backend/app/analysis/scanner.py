"""Read-only inventory of an approved directory.

POSIX uses directory descriptors with O_NOFOLLOW. Windows has no equivalent,
so the same traversal runs Path-based with lstat/link checks at every step
(symlinks, junctions and other reparse points are skipped, never followed).
"""

from __future__ import annotations

import os
import re
import stat
from collections import Counter
from collections.abc import Generator, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pathspec import GitIgnoreSpec

from .contracts import Diagnostic, FileRecord, relative_path
from .languages import Detection, detect_language
from .options import AnalysisOptions, compile_patterns, ignore_decision
from .source import SourceBytes


_PRUNE = frozenset({
    ".git", ".hg", ".svn", "node_modules", "vendor", ".venv", "venv", "env", "virtualenv",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache", ".tox",
    ".nox", ".gradle", ".next", "build", "dist", "target", ".ssh", ".aws", ".gnupg",
    ".azure", ".kube", ".docker",
})
_SECRET = re.compile(
    r"(?:\.env.*|\.netrc|_netrc|\.npmrc|\.pypirc|\.git-credentials|\.gitconfig|auth\.json|"
    r"client[_-]?secret.*\.json|serviceaccountkey\.json|application_default_credentials\.json|"
    r"terraform\.tfstate.*|private[_-]?key(?:[._-].*)?|"
    r"id_(?:rsa|dsa|ecdsa|ed25519).*|(?:\.?credentials?|\.?secrets?|service[-_]?account)"
    r"(?:[._-].*)?|.*\.(?:pem|key|ppk|p8|p12|pfx|jks|keystore|kdbx))\Z"
)
_BINARY_CONTROL = re.compile(rb"[\x00-\x08\x0e-\x1f\x7f]")
_MESSAGES = {
    "EXCLUDED": "Excluded by mandatory name policy.",
    "IGNORED": "Excluded by path rules.",
    "INVALID_PATH": "Entry has no supported repository-relative path.",
    "SYMLINK": "Symbolic link skipped.",
    "SPECIAL_FILE": "Non-regular input skipped.",
    "HARD_LINK": "Multiply linked regular file skipped.",
    "MOUNT": "Entry is on another filesystem.",
    "IO_ERROR": "Could not inspect repository entry.",
    "CHANGED": "Filesystem entry changed during inspection.",
    "FILE_SIZE_LIMIT": "File exceeds the per-file byte budget.",
    "TOTAL_BYTES_LIMIT": "File does not fit the remaining accepted-byte budget.",
    "FILE_COUNT_LIMIT": "Accepted-file budget reached; traversal stopped.",
    "ENTRY_LIMIT": "Cannot inventory this directory within the entry budget; traversal stopped.",
    "READ_LIMIT": "Insufficient physical read budget.",
    "DEPTH_LIMIT": "Directory exceeds the traversal depth limit.",
    "IGNORE_LIMIT": "Ignore policy exceeds its size or rule budget; directory skipped.",
    "INVALID_IGNORE": "Ignore policy could not be interpreted; directory skipped.",
    "LANGUAGE_FILTER": "Language is outside the configured selection.",
    "AMBIGUOUS_LANGUAGE": "Extension has no unambiguous language mapping.",
    "UNKNOWN_LANGUAGE": "No recognized filename, extension or shebang.",
    "BINARY": "Input contains binary control bytes.",
    "ENCODING": "Input is not supported UTF-8 source.",
}
_INFO = {"EXCLUDED", "IGNORED", "LANGUAGE_FILTER", "AMBIGUOUS_LANGUAGE", "UNKNOWN_LANGUAGE"}
_Rules = tuple[tuple[str, GitIgnoreSpec], ...]


@dataclass(frozen=True)
class ScannedFile:
    record: FileRecord
    detection: Detection
    source: SourceBytes


@dataclass
class ScanStats:
    visited_entries: int = 0
    accepted_files: int = 0
    accepted_bytes: int = 0
    read_bytes: int = 0
    diagnostic_counts: Counter[str] = field(default_factory=Counter)
    suppressed_diagnostics: int = 0


class _Skip(Exception):
    """Isolated rejection; carries only a stable diagnostic code."""


class _Stop(Exception):
    """Budget reached; unwind all open directory descriptors."""


def excluded_name(name: str) -> bool:
    folded = name.casefold()
    return folded in _PRUNE or bool(_SECRET.fullmatch(folded))


# A directory handle is an fd on POSIX and a Path on Windows; a file handle
# is an fd on POSIX and an open binary file object on Windows.
_DirHandle = "int | Path"

_REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT (symlinks and junctions)


def _is_link(st: os.stat_result) -> bool:
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def _same_file(a: os.stat_result, b: os.stat_result) -> bool:
    if a.st_mode != b.st_mode:
        return False
    if not stat.S_ISDIR(a.st_mode) and a.st_size != b.st_size:
        return False
    try:
        return os.path.samestat(a, b)
    except (AttributeError, NotImplementedError, ValueError):
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


@contextmanager
def _approved_root(root: Path) -> Iterator[int | Path]:
    if ".." in root.parts:
        raise ValueError("approved root must not contain '..'")
    if os.name == "nt":
        resolved = root.resolve()
        current = Path(resolved.anchor)
        for part in resolved.parts[1:]:
            current = current / part
            st = os.lstat(current)
            if _is_link(st):
                raise ValueError("approved root contains a symbolic link")
            if not stat.S_ISDIR(st.st_mode):
                raise ValueError("approved root is not a directory")
        yield resolved
        return
    if not hasattr(os, "O_NOFOLLOW") or os.scandir not in os.supports_fd:
        raise NotImplementedError("scanner requires POSIX no-follow and directory descriptors")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root.anchor or ".", flags)
    try:
        for name in root.parts[1:] if root.anchor else root.parts:
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _open_entry(parent, name: str, expected: os.stat_result):
    directory = stat.S_ISDIR(expected.st_mode)
    if _is_link(expected):
        raise _Skip("SYMLINK")
    if not directory:
        if not stat.S_ISREG(expected.st_mode):
            raise _Skip("SPECIAL_FILE")
        if expected.st_nlink != 1:
            raise _Skip("HARD_LINK")
    if isinstance(parent, Path):
        target = parent / name
        current = os.lstat(target)
        if _is_link(current):
            raise _Skip("SYMLINK")
        if not _same_file(expected, current):
            raise _Skip("CHANGED")
        if directory:
            yield target
            return
        handle = target.open("rb")
        try:
            opened = os.fstat(handle.fileno())
            if not _same_file(expected, opened) or opened.st_nlink != 1:
                raise _Skip("CHANGED")
            yield handle
        finally:
            handle.close()
        return
    flags = os.O_DIRECTORY if directory else os.O_NONBLOCK | os.O_NOCTTY
    fd = os.open(name, flags | os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        current = os.fstat(fd)
        if not _same_file(expected, current):
            raise _Skip("CHANGED")
        if not directory and (current.st_nlink != 1 or current.st_size != expected.st_size):
            raise _Skip("CHANGED")
        yield fd
    finally:
        os.close(fd)


def _check_binary(data: bytes) -> None:
    if data.startswith((b"\xff\xfe", b"\xfe\xff", b"\0\0\xfe\xff")):
        raise _Skip("ENCODING")
    if _BINARY_CONTROL.search(data):
        raise _Skip("BINARY")


class RepositoryScan:
    """Consume ``files`` once inside scan_repository's context; stats are cumulative."""

    def __init__(self, root_handle, options: AnalysisOptions, supplemental_types: Mapping[str, str],
                 only_path: str | None):
        self.options = options
        self._supplemental_types = supplemental_types
        self._only_path = only_path
        self.stats = ScanStats()
        self.diagnostics: list[Diagnostic] = []
        self._device = (os.fstat(root_handle) if isinstance(root_handle, int)
                        else os.stat(root_handle)).st_dev
        self._excludes = compile_patterns(options.exclude_patterns)
        self.files = self._inventory(root_handle)

    def _note(self, code: str, path: str | None) -> None:
        self.stats.diagnostic_counts[code] += 1
        if len(self.diagnostics) >= self.options.max_diagnostics:
            self.stats.suppressed_diagnostics += 1
            return
        self.diagnostics.append(Diagnostic(
            code=code, severity="info" if code in _INFO else "warning",
            message=_MESSAGES[code], file=path,
        ))

    @staticmethod
    def _read_once(reader, count: int) -> bytes:
        return os.read(reader, count) if isinstance(reader, int) else reader.read(count)

    @staticmethod
    def _reader_stat(reader) -> os.stat_result:
        return os.fstat(reader if isinstance(reader, int) else reader.fileno())

    def _read(self, reader, count: int) -> bytes:
        """Read exactly count bytes. Short reads are retried; premature EOF is a change."""
        if count > self.options.max_read_bytes - self.stats.read_bytes:
            raise _Skip("READ_LIMIT")
        chunks = []
        while count:
            chunk = self._read_once(reader, min(count, 64 * 1024))
            if not chunk:
                raise _Skip("CHANGED")
            self.stats.read_bytes += len(chunk)
            chunks.append(chunk)
            count -= len(chunk)
        return b"".join(chunks)

    def _verify_eof(self, reader, expected: os.stat_result) -> None:
        if self.stats.read_bytes >= self.options.max_read_bytes:
            raise _Skip("READ_LIMIT")
        extra = self._read_once(reader, 1)
        self.stats.read_bytes += len(extra)
        final = self._reader_stat(reader)
        if (extra or final.st_size != expected.st_size or final.st_nlink != 1
                or final.st_mtime_ns != expected.st_mtime_ns or final.st_ctime_ns != expected.st_ctime_ns):
            raise _Skip("CHANGED")

    def _source(self, parent: int, name: str, path: str, st: os.stat_result) -> ScannedFile:
        label = detect_language(path)
        if label.status == "ambiguous":
            raise _Skip("AMBIGUOUS_LANGUAGE")
        allowed = self.options.languages
        if label.language and allowed and label.language not in allowed:
            raise _Skip("LANGUAGE_FILTER")
        size = st.st_size
        if size > self.options.max_file_bytes:
            raise _Skip("FILE_SIZE_LIMIT")
        if size > self.options.max_total_bytes - self.stats.accepted_bytes:
            raise _Skip("TOTAL_BYTES_LIMIT")
        # A complete read also needs room to check for an unreported extra byte.
        initial_read = size + 1 if label.language else min(size, self.options.inspection_bytes)
        if initial_read > self.options.max_read_bytes - self.stats.read_bytes:
            raise _Skip("READ_LIMIT")
        with _open_entry(parent, name, st) as fd:
            prefix = b""
            if label.status == "unknown":
                prefix = self._read(fd, min(size, self.options.inspection_bytes))
                _check_binary(prefix)
                label = detect_language(path, prefix, at_eof=len(prefix) == size)
                if not label.language:
                    language = self._supplemental_types.get(name) or self._supplemental_types.get(Path(name).suffix.lower())
                    if language:
                        label = Detection(language, "inventory_only", "filename", "detected")
                if not label.language:
                    raise _Skip("UNKNOWN_LANGUAGE")
                if allowed and label.language not in allowed:
                    raise _Skip("LANGUAGE_FILTER")
                if size - len(prefix) + 1 > self.options.max_read_bytes - self.stats.read_bytes:
                    raise _Skip("READ_LIMIT")
            data = prefix + self._read(fd, size - len(prefix))
            self._verify_eof(fd, st)
        _check_binary(data)
        try:
            source = SourceBytes(path, data)
        except UnicodeDecodeError:
            raise _Skip("ENCODING") from None
        assert label.language is not None
        record = source.record(label.language, "pending")
        self.stats.accepted_files += 1
        self.stats.accepted_bytes += size
        return ScannedFile(record, label, source)

    def _ignored(self, path: str, directory: bool, rules: _Rules) -> bool:
        if ignore_decision(self._excludes, path, directory):
            return True
        for base, spec in reversed(rules):
            decision = ignore_decision(spec, path[len(base):], directory)
            if decision is not None:
                return decision
        return False

    def _local_rules(self, fd: int, base: str, st: os.stat_result, rules: _Rules) -> _Rules:
        if st.st_size > self.options.max_ignore_bytes:
            raise _Skip("IGNORE_LIMIT")
        if st.st_size + 1 > self.options.max_read_bytes - self.stats.read_bytes:
            raise _Skip("READ_LIMIT")
        with _open_entry(fd, ".gitignore", st) as control:
            data = self._read(control, st.st_size)
            self._verify_eof(control, st)
        try:
            lines = data.decode("utf-8-sig").replace("\r\n", "\n").split("\n")
            patterns = [line for line in lines if line and not line.startswith("#")]
            if sum(len(spec.patterns) for _, spec in rules) + len(patterns) > self.options.max_ignore_patterns:
                raise _Skip("IGNORE_LIMIT")
            spec = compile_patterns(patterns)
        except ValueError:
            raise _Skip("INVALID_IGNORE") from None
        return (*rules, (base, spec))

    def _entries(self, handle, base: str) -> dict[str, os.stat_result]:
        names = []
        with os.scandir(handle) as entries:
            for entry in entries:
                if self.stats.visited_entries >= self.options.max_entries:
                    # An unordered prefix would vary with filesystem enumeration order.
                    self._note("ENTRY_LIMIT", base.rstrip("/") or None)
                    raise _Stop
                self.stats.visited_entries += 1
                names.append(entry.name)
        result = {}
        for name in sorted(names):
            path = base + name
            try:
                relative_path(path)
                if len(path.encode("utf-8")) > 4096:
                    raise ValueError
            except ValueError:
                self._note("INVALID_PATH", None)
                continue
            if excluded_name(name):
                self._note("EXCLUDED", path)
                continue
            # Repository patterns do not apply to the control files that define
            # them, but caller exclusions and the ignore-file policy do.
            if name == ".gitignore" and (not self._uses_ignore(base) or ignore_decision(self._excludes, path)):
                continue
            try:
                if isinstance(handle, Path):
                    st = os.lstat(handle / name)
                    if _is_link(st):
                        # Windows junctions report as directories; never descend.
                        self._note("SYMLINK", path)
                        if name == ".gitignore":
                            raise _Skip("INVALID_IGNORE")
                        continue
                else:
                    st = os.stat(name, dir_fd=handle, follow_symlinks=False)
                if st.st_dev != self._device:
                    self._note("MOUNT", path)
                    if name == ".gitignore":
                        raise _Skip("INVALID_IGNORE")
                else:
                    result[name] = st
            except _Skip:
                raise
            except OSError:
                self._note("IO_ERROR", path)
                # Never scan a directory with a present but unreadable policy.
                if name == ".gitignore":
                    raise _Skip("INVALID_IGNORE") from None
        return result

    def _uses_ignore(self, base: str) -> bool:
        return self.options.ignore_files == "nested" or (not base and self.options.ignore_files == "root")

    def _walk(self, fd: int, base: str, depth: int, rules: _Rules) -> Iterator[ScannedFile]:
        entries = self._entries(fd, base)
        control = entries.pop(".gitignore", None)
        if control is not None:
            if stat.S_ISREG(control.st_mode):
                try:
                    rules = self._local_rules(fd, base, control, rules)
                except (OSError, _Skip) as exc:
                    code = exc.args[0] if isinstance(exc, _Skip) else "IO_ERROR"
                    self._note(code, base + ".gitignore")
                    return  # Fail closed in this subtree only.
            else:
                self._note("SYMLINK" if stat.S_ISLNK(control.st_mode) else "SPECIAL_FILE", base + ".gitignore")

        # Including the directory slash orders a.py before a/x.py, as on the wire.
        def sort_key(name: str) -> str:
            return name + ("/" if stat.S_ISDIR(entries[name].st_mode) else "")

        for name in sorted(entries, key=sort_key):
            path = base + name
            if self._only_path and self._only_path != path and not self._only_path.startswith(path + "/"):
                continue
            st = entries[name]
            directory = stat.S_ISDIR(st.st_mode)
            try:
                if self.stats.accepted_files >= self.options.max_files:
                    self._note("FILE_COUNT_LIMIT", path)
                    raise _Stop
                if self._ignored(path, directory, rules):
                    raise _Skip("IGNORED")
                if directory:
                    if depth >= self.options.max_depth:
                        raise _Skip("DEPTH_LIMIT")
                    with _open_entry(fd, name, st) as child:
                        yield from self._walk(child, path + "/", depth + 1, rules)
                elif stat.S_ISREG(st.st_mode):
                    yield self._source(fd, name, path, st)
                else:
                    raise _Skip("SYMLINK" if stat.S_ISLNK(st.st_mode) else "SPECIAL_FILE")
            except _Skip as exc:
                self._note(exc.args[0], path)
            except OSError:
                self._note("IO_ERROR", path)

    def _inventory(self, root_fd: int) -> Generator[ScannedFile, None, None]:
        if self.options.max_files == 0:
            self._note("FILE_COUNT_LIMIT", None)
            return
        try:
            yield from self._walk(root_fd, "", 0, ())
        except _Stop:
            return
        except _Skip as exc:
            self._note(exc.args[0], None)
        except OSError:
            self._note("IO_ERROR", None)


@contextmanager
def scan_repository(root: Path, options: AnalysisOptions = AnalysisOptions(), *,
                    supplemental_types: Mapping[str, str] | None = None,
                    only_path: str | None = None) -> Iterator[RepositoryScan]:
    """Open an approved root or raise; close all descriptors even on early exit."""
    with _approved_root(root) as fd:
        scan = RepositoryScan(fd, options, supplemental_types or {}, relative_path(only_path) if only_path else None)
        try:
            yield scan
        finally:
            scan.files.close()
