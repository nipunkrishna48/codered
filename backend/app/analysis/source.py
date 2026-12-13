"""Evidence coordinates over original UTF-8 bytes; no filesystem access."""

from bisect import bisect_right
from hashlib import sha256

from .contracts import FileRecord, ParseStatus, SourceReference, relative_path


class SourceBytes:
    def __init__(self, path: str, data: bytes):
        self.path = relative_path(path)
        data.decode("utf-8", errors="strict")
        self.data = data
        self.line_starts = [0]
        self.line_starts.extend(i + 1 for i, byte in enumerate(data) if byte == 10)

    def record(self, language: str, status: ParseStatus) -> FileRecord:
        line_count = len(self.line_starts)
        if self.line_starts[-1] == len(self.data):
            line_count -= 1  # Empty or LF-terminated; the EOF anchor is not a physical line.
        return FileRecord(
            path=self.path, language=language, sha256=sha256(self.data).hexdigest(),
            sizeBytes=len(self.data), lineCount=line_count,
            parseStatus=status,
        )

    def span(self, start: int, end: int) -> SourceReference:
        if not 0 <= start <= end <= len(self.data):
            raise ValueError("byte range outside file")
        for offset in (start, end):
            if offset < len(self.data) and self.data[offset] & 0xC0 == 0x80:
                raise ValueError("byte offset splits a UTF-8 character")
        last = end - 1 if end > start else end
        return SourceReference(
            file=self.path, startByte=start, endByte=end,
            startLine=bisect_right(self.line_starts, start),
            endLine=bisect_right(self.line_starts, last),
        )
