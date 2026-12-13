"""Standalone inventory policy; independent of application upload limits."""

import re
from typing import Annotated, Literal

from pathspec import GitIgnoreSpec
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .languages import LANGUAGES
from .hints import ResolutionHints


# This character cannot occur in an M0 RepoPath. Match the entry itself in a
# top-down walk: an ancestor match has already been handled by directory pruning.
_TYPE_TAG = "\x01"


def ignore_decision(spec: GitIgnoreSpec, path: str, directory: bool = False) -> bool | None:
    return spec.check_file(path + _TYPE_TAG + ("d" if directory else "f")).include


def compile_patterns(lines: tuple[str, ...] | list[str]) -> GitIgnoreSpec:
    """Compile bounded Git wildmatches for *individual entries*, including directories."""
    tagged = []
    for line in lines:
        if any(c in line for c in ("\0", "\n", "\r", _TYPE_TAG)) or len(line) > 1024:
            raise ValueError("invalid or oversized ignore pattern")
        if not line.endswith("\\ "):
            line = line.rstrip()
        if not line or line.startswith("#") or line == "/":
            continue
        parts = line.split("/")
        if (parts.count("**") > 2 or any(part.count("*") > 2 for part in parts)
                or sum(part != "**" and part.count("*") == 2 for part in parts) > 1):
            raise ValueError("ignore wildcard complexity limit")
        directory = line.endswith("/")
        pattern = line.removesuffix("/")
        if pattern == "!" or (len(pattern) - len(pattern.rstrip("\\"))) % 2:
            raise ValueError("invalid ignore pattern")
        if pattern.endswith("/**"):
            pattern += "/*"  # Contents at any depth, but not the directory itself.
        # Without a tag, pathspec also matches inherited directory exclusions
        # and can give '*' priority over a later '!*/' when deciding to descend.
        tagged.append(pattern + _TYPE_TAG + ("d" if directory else "?"))
    try:
        return GitIgnoreSpec.from_lines(tagged, backend="simple")
    except (ValueError, re.error) as exc:
        raise ValueError("invalid ignore pattern") from exc


class AnalysisOptions(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    max_file_bytes: int = Field(default=2 * 1024**2, ge=0)
    max_total_bytes: int = Field(default=100 * 1024**2, ge=0)
    max_files: int = Field(default=20_000, ge=0)
    max_entries: int = Field(default=100_000, ge=0)
    max_depth: int = Field(default=64, ge=0, le=128)  # Root is depth zero.
    max_read_bytes: int = Field(default=128 * 1024**2, ge=0)
    inspection_bytes: int = Field(default=4096, ge=1, le=64 * 1024)
    max_diagnostics: int = Field(default=256, ge=0)
    max_ignore_bytes: int = Field(default=64 * 1024, ge=0, le=1024**2)
    max_ignore_patterns: int = Field(default=512, ge=0, le=4096)
    ignore_files: Literal["nested", "root", "none"] = "nested"
    exclude_patterns: Annotated[tuple[str, ...], Field(max_length=512)] = ()
    languages: tuple[str, ...] = ()  # Empty allows all canonical languages.
    resolve_relationships: bool = True
    resolution_hints: ResolutionHints = ResolutionHints()

    @field_validator("exclude_patterns")
    @classmethod
    def valid_patterns(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        compile_patterns(patterns)
        return patterns

    @field_validator("languages")
    @classmethod
    def canonical_languages(cls, languages: tuple[str, ...]) -> tuple[str, ...]:
        if set(languages) - LANGUAGES:
            raise ValueError("unknown canonical language filter")
        return tuple(sorted(set(languages)))
