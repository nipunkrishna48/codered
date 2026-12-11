import hashlib

import pytest
from pydantic import ValidationError

from app.analysis.contracts import SourceReference
from app.analysis.source import SourceBytes


@pytest.mark.parametrize("data,start,end,lines,count", [
    (b"", 0, 0, (1, 1), 0),
    (b"a", 1, 1, (1, 1), 1),
    (b"a\n", 2, 2, (2, 2), 1),
    (b"a\n\n", 2, 3, (2, 2), 2),
    (b"one\r\ntwo", 0, 5, (1, 1), 2),
    (b"one\r\ntwo", 4, 6, (1, 2), 2),
    ("é\r\nλ".encode(), 4, 6, (2, 2), 2),
    ("é\r\nλ".encode(), 4, 4, (2, 2), 2),
])
def test_original_byte_coordinates(data, start, end, lines, count):
    buf = SourceBytes("src/example", data)
    file = buf.record("Example", "parsed")
    assert (file.sha256, file.sizeBytes, file.lineCount) == (hashlib.sha256(data).hexdigest(), len(data), count)
    assert buf.span(start, end) == SourceReference(file="src/example", startLine=lines[0], endLine=lines[1],
                                                   startByte=start, endByte=end)


@pytest.mark.parametrize("path", ["/a", "../a", "a/../b", "./a", "a//b", "a/", "", "C:/a",
                                  "C:a", r"a\b", "//server/a", "test\0.py"])
def test_noncanonical_paths(path):
    with pytest.raises(ValidationError):
        SourceReference(file=path, startLine=1, endLine=1)


@pytest.mark.parametrize("coords", [
    dict(startLine=0, endLine=0), dict(startLine=2, endLine=1),
    dict(startLine=1, endLine=1, startByte=2), dict(startLine=1, endLine=1, endByte=2),
    dict(startLine=1, endLine=1, startByte=2, endByte=1), dict(startLine=1, endLine=2, startByte=2, endByte=2),
    dict(startLine="1", endLine=1),
])
def test_invalid_coordinates(coords):
    with pytest.raises(ValidationError):
        SourceReference(file="f", **coords)


@pytest.mark.parametrize("start,end", [(-1, 0), (0, 4), (1, 2), (0, 1), (2, 1)])
def test_invalid_utf8_spans(start, end):
    with pytest.raises(ValueError):
        SourceBytes("f", "éx".encode()).span(start, end)


def test_unsupported_encoding_not_lossily_decoded():
    with pytest.raises(UnicodeDecodeError):
        SourceBytes("f", b"\xff")
