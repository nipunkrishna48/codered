"""Source labels and grammar variants, independent of any parser installation."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Literal


@dataclass(frozen=True)
class Detection:
    language: str | None
    grammar_variant: str | None
    method: Literal["extension", "filename", "shebang", "none"]
    status: Literal["detected", "ambiguous", "unknown"]


# Variants are selector keys for the consumer, not grammar availability claims.
_GROUPS = (
    ("Python", "python", ".py .pyi .pyw"),
    ("JavaScript", "javascript", ".js .cjs .mjs"),
    ("JavaScript", "jsx", ".jsx"),
    ("TypeScript", "typescript", ".ts .cts .mts"),
    ("TypeScript", "tsx", ".tsx"),
    ("Java", "java", ".java"),
    ("C", "c", ".c"),
    ("C++", "cpp", ".cpp .cc .cxx .hpp .hh .hxx"),
    ("C#", "c_sharp", ".cs"),
    ("Go", "go", ".go"),
    ("Rust", "rust", ".rs"),
    ("PHP", "php", ".php .phtml"),
    ("Ruby", "ruby", ".rb .rake .gemspec"),
    ("Kotlin", "kotlin", ".kt .kts"),
    ("Swift", "swift", ".swift"),
    ("COBOL", "cobol", ".cbl .cob .cpy"),
    ("FORTRAN", "fortran", ".f .for .ftn .f77 .f90 .f95 .f03 .f08"),
)
LANGUAGES = frozenset(language for language, _, _ in _GROUPS)
_EXTENSIONS = {
    ext: Detection(language, variant, "extension", "detected")
    for language, variant, extensions in _GROUPS for ext in extensions.split()
}
_FILENAMES = {
    "SConstruct": ".py", "SConscript": ".py",
    "Gemfile": ".rb", "Rakefile": ".rb", "Vagrantfile": ".rb", "Podfile": ".rb",
}
_INTERPRETERS = {
    "python": ".py", "node": ".js", "nodejs": ".js", "ruby": ".rb",
    "php": ".php", "kotlin": ".kts", "swift": ".swift",
}
_UNKNOWN = Detection(None, None, "none", "unknown")
_AMBIGUOUS = Detection(None, None, "extension", "ambiguous")


def detect_language(path: str, sample: bytes = b"", *, at_eof: bool = True) -> Detection:
    """Use exact filenames, then extensions, then a complete, literal shebang line.

    ``sample`` is a bounded prefix; pass at_eof=False if more bytes follow.
    No command lookup, shell quoting, assignments or environment expansion.
    """
    name = PurePosixPath(path)
    if extension := _FILENAMES.get(name.name):
        label = _EXTENSIONS[extension]
        return Detection(label.language, label.grammar_variant, "filename", "detected")
    extension = name.suffix
    if extension.lower() in {".h", ".m"}:
        return _AMBIGUOUS
    if extension == ".C":
        return _EXTENSIONS[".cpp"]
    if label := _EXTENSIONS.get(extension.lower()):
        return label
    if not sample.startswith(b"#!"):
        return _UNKNOWN
    line, lf, _ = sample.partition(b"\n")
    if not (lf or at_eof):
        return _UNKNOWN
    words = line[2:].split()
    if not words or not words[0].startswith(b"/"):
        return _UNKNOWN
    command = words[0].rsplit(b"/", 1)[-1]
    if command == b"env":
        args = words[1:]
        if args[:1] == [b"-S"]:
            args = args[1:]
        if not args:
            return _UNKNOWN
        command = args[0]
    if re.fullmatch(rb"python[23](?:\.\d+)*", command):
        command = b"python"
    if command.isascii() and (ext := _INTERPRETERS.get(command.decode("ascii"))):
        label = _EXTENSIONS[ext]
        return Detection(label.language, label.grammar_variant, "shebang", "detected")
    return _UNKNOWN
