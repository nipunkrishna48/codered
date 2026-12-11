"""Wire models for source analysis and downstream enrichment (not HTTP DTOs)."""

from __future__ import annotations

import json
from pathlib import PureWindowsPath
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator, BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator,
)

Name = Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
Text = Annotated[str, Field(max_length=1024)]
Count = Annotated[int, Field(ge=0)]
Line = Annotated[int, Field(ge=1)]
Support = Literal["supported", "partial", "unsupported"]
Resolution = Literal["resolved", "inferred", "unresolved"]
ParseStatus = Literal["pending", "parsed", "partial", "failed", "unsupported"]
CapabilityName = Literal[
    "parsing", "definitions", "imports", "callSites", "callResolution", "controlFlow", "dataFlow"
]
NodeKind = Literal[
    "REPOSITORY", "DIRECTORY", "FILE", "MODULE", "PACKAGE", "CLASS", "INTERFACE", "TYPE",
    "FUNCTION", "METHOD", "PROCEDURE", "FIELD", "PARAMETER", "VARIABLE", "CONSTANT",
    "COMPONENT", "BASIC_BLOCK", "API_ENDPOINT", "DATABASE", "TABLE", "EXTERNAL_SYSTEM",
    "EXTERNAL_SYMBOL", "CONFIGURATION", "SERVICE", "TEST",
]
EdgeKind = Literal[
    "CONTAINS", "IMPORTS", "DEPENDS_ON", "EXTENDS", "IMPLEMENTS", "CALLS", "HANDLES",
    "REQUESTS", "FLOWS_TO", "DATA_FLOWS_TO", "READS", "WRITES", "CONFIGURES", "REFERENCES",
]
InstructionKind = Literal[
    "SEQUENCE", "STATEMENT", "ASSIGN", "CALL", "IF", "LOOP", "SWITCH", "RETURN",
    "THROW", "BREAK", "CONTINUE", "TRY", "UNKNOWN",
]


def relative_path(value: str) -> str:
    if (
        PureWindowsPath(value).drive or "\\" in value
        or any(part in ("", ".", "..") for part in value.split("/"))
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError("expected a canonical repository-relative POSIX path")
    return value


RepoPath = Annotated[str, Field(min_length=1), AfterValidator(relative_path)]


def bounded_metadata(value: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if len(json.dumps(value, allow_nan=False, ensure_ascii=False).encode()) > 8192:
        raise ValueError("extension metadata exceeds 8 KiB")
    return value


Metadata = Annotated[dict[str, JsonValue], AfterValidator(bounded_metadata)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class SourceReference(Record):
    file: RepoPath
    startLine: Line
    endLine: Line
    startByte: Count | None = None
    endByte: Count | None = None

    @model_validator(mode="after")
    def ordered_range(self) -> Self:
        if self.endLine < self.startLine:
            raise ValueError("reversed line range")
        if (self.startByte is None) != (self.endByte is None):
            raise ValueError("byte offsets must occur in pairs")
        if self.startByte is not None and self.endByte is not None:
            if self.endByte < self.startByte:
                raise ValueError("reversed byte range")
            if self.startByte == self.endByte and self.startLine != self.endLine:
                raise ValueError("an anchor occupies one line")
        return self


class FileRecord(Record):
    path: RepoPath
    language: Name
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    sizeBytes: Count
    lineCount: Count
    parseStatus: ParseStatus

    @model_validator(mode="after")
    def feasible_counts(self) -> Self:
        if self.lineCount > self.sizeBytes or bool(self.lineCount) != bool(self.sizeBytes):
            raise ValueError("impossible byte/line counts")
        return self


class Extensible(Record):
    extensions: Metadata = Field(default_factory=dict)


class NodeAttrs(Extensible):
    constructType: Name | None = None
    signature: Text | None = None
    placeholderKind: Literal["unknown", "knownExternal"] | None = None


class Node(Record):
    id: Name
    type: NodeKind
    name: Name
    qualifiedName: Name
    language: Name | None
    source: SourceReference | None
    attrs: NodeAttrs


class EdgeAttrs(Extensible):
    resolutionReason: Name | None = None
    candidateIds: list[Name] = Field(default_factory=list)
    siteIds: list[Name] = Field(default_factory=list)
    dependencyKind: Literal["internal", "external", "unknown"] | None = None


class Edge(Record):
    id: Name
    sourceId: Name
    targetId: Name
    type: EdgeKind
    status: Resolution
    evidence: list[SourceReference]
    attrs: EdgeAttrs


class Expression(Record):
    source: SourceReference
    text: Text | None = None  # Absent for redacted or deliberately omitted text.
    symbolIds: list[Name] = Field(default_factory=list)


class LiteralAttrs(Extensible):
    literalKind: Name
    redacted: bool
    value: Text | int | float | bool | None

    @field_validator("value", mode="before")
    @classmethod
    def json_scalar(cls, value: object) -> object:
        if value is not None and type(value) not in (str, int, float, bool):
            raise ValueError("literal value must be a JSON scalar")
        return value

    @model_validator(mode="after")
    def redaction(self) -> Self:
        if self.redacted and self.value is not None:
            raise ValueError("redacted literal cannot carry a value")
        return self


class Argument(Record):
    expression: Expression
    name: Name | None = None
    literal: LiteralAttrs | None = None


class ImportAttrs(Extensible):
    module: Text  # May be empty for Python's 'from . import name'.
    syntaxKind: Name
    names: list[Name]
    aliases: dict[Name, Name]
    relativeLevel: Count | None = None


class CallAttrs(Extensible):
    callee: Name
    syntaxKind: Name
    receiver: Text | None = None
    member: Name | None = None
    scope: list[Name]
    arguments: list[Argument]
    arity: Count | None = None


class AnnotationAttrs(Extensible):
    name: Name
    receiver: Text | None = None
    member: Name | None = None
    arguments: list[Argument]


class Group(Record):
    name: Name
    instructions: list[Instruction]


class Instruction(Record):
    id: Name
    kind: InstructionKind
    ownerId: Name
    source: SourceReference
    supportStatus: Support
    condition: Expression | None = None
    groups: list[Group] = Field(default_factory=list)
    callSiteIds: list[Name] = Field(default_factory=list)
    variableIds: list[Name] = Field(default_factory=list)
    attrs: Metadata = Field(default_factory=dict)

    @model_validator(mode="after")
    def unknown_is_not_supported(self) -> Self:
        if self.kind == "UNKNOWN" and self.supportStatus == "supported":
            raise ValueError("UNKNOWN instructions cannot claim full support")
        return self


class ControlAttrs(Extensible):
    root: Instruction


class AssignmentAttrs(Extensible):
    target: Expression
    value: Expression


class ArgumentAttrs(Extensible):
    callSiteId: Name
    index: Count
    name: Name | None = None
    expression: Expression


class ReturnAttrs(Extensible):
    expression: Expression | None


class SourceFact(Record):
    id: Name
    ownerId: Name
    language: Name
    source: SourceReference


class ImportSite(SourceFact):
    kind: Literal["IMPORT_SITE"]
    attrs: ImportAttrs


class CallSite(SourceFact):
    kind: Literal["CALL_SITE"]
    attrs: CallAttrs


class Annotation(SourceFact):
    kind: Literal["ANNOTATION", "DECORATOR"]
    attrs: AnnotationAttrs


class LiteralFact(SourceFact):
    kind: Literal["LITERAL"]
    attrs: LiteralAttrs


class ControlFact(SourceFact):
    kind: Literal["CONTROL_IR"]
    attrs: ControlAttrs


class AssignmentFact(SourceFact):
    kind: Literal["DATA_ASSIGNMENT"]
    attrs: AssignmentAttrs


class ArgumentFact(SourceFact):
    kind: Literal["DATA_ARGUMENT"]
    attrs: ArgumentAttrs


class ReturnFact(SourceFact):
    kind: Literal["DATA_RETURN"]
    attrs: ReturnAttrs


Fact = Annotated[
    ImportSite | CallSite | Annotation | LiteralFact | ControlFact | AssignmentFact
    | ArgumentFact | ReturnFact, Field(discriminator="kind"),
]


class Capability(Record):
    language: Name
    name: CapabilityName
    status: Support
    reason: Name | None = None
    file: RepoPath | None = None
    grammarVersion: Name | None = None
    testedConstructs: list[Name] = Field(default_factory=list)

    @model_validator(mode="after")
    def explain_limit(self) -> Self:
        if self.status != "supported" and not self.reason:
            raise ValueError("limited capabilities require a reason")
        return self


class Diagnostic(Record):
    code: Name
    severity: Literal["info", "warning", "error"]
    message: Annotated[Name, Field(pattern=r"^[^\x00-\x1f\x7f]+$")]
    file: RepoPath | None = None
    source: SourceReference | None = None
    language: Name | None = None
    attrs: Metadata = Field(default_factory=dict)


class Artifact(Record):
    schemaVersion: Literal["2.0"]
    analyzerVersion: Name
    languages: list[Name]
    files: list[FileRecord]
    nodes: list[Node]
    edges: list[Edge]
    facts: list[Fact]
    capabilities: list[Capability]
    diagnostics: list[Diagnostic]


SourceSnapshotId = Annotated[str, Field(pattern=r"^source:[0-9a-f]{64}$")]


class AnalysisBundle(Artifact):
    snapshotId: SourceSnapshotId


class GraphSnapshot(Artifact):
    snapshotId: Annotated[str, Field(pattern=r"^graph:[0-9a-f]{64}$")]
    sourceSnapshotId: SourceSnapshotId
    enrichmentVersion: Name
