"""Trusted caller inputs. These are options, not a manifest parser or a wire-schema change."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .contracts import relative_path


class Hint(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


def _directory(value):
    return value if value == "." else relative_path(value)


class PythonRoot(Hint):
    path: str = "."
    namespace: Annotated[str, Field(max_length=256, pattern=r"^(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)?$")] = ""

    _directory = field_validator("path")(_directory)


Specifier = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[@#A-Za-z0-9_][\w./@#-]*$")]


class PathMapping(Hint):
    prefix: Specifier
    target: str
    scope: str = "."

    _directories = field_validator("target", "scope")(_directory)

    @field_validator("prefix")
    @classmethod
    def valid_prefix(cls, value):
        return relative_path(value)


class Dependency(Hint):
    language: Literal["Python", "JavaScript", "TypeScript", "Java"]
    namespace: Specifier
    scope: str = "."

    _directory = field_validator("scope")(_directory)

    @model_validator(mode="after")
    def valid_namespace(self):
        if self.language in {"Python", "Java"}:
            if not all(part.isidentifier() for part in self.namespace.split(".")):
                raise ValueError("expected a dotted import namespace")
        elif not re.fullmatch(r"(?:@[\w.-]+/)?[\w-][\w.-]*", self.namespace):
            raise ValueError("expected an npm package namespace")
        return self


class ResolutionHints(Hint):
    python_roots: Annotated[tuple[PythonRoot, ...], Field(max_length=128)] = (PythonRoot(),)
    path_mappings: Annotated[tuple[PathMapping, ...], Field(max_length=256)] = ()
    dependencies: Annotated[tuple[Dependency, ...], Field(max_length=512)] = ()

    @field_validator("python_roots", "path_mappings", "dependencies")
    @classmethod
    def canonical(cls, values):
        return tuple(sorted(set(values), key=lambda item: item.model_dump_json()))
