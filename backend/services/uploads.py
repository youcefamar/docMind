"""Bound multipart input before document parsing or storage."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import HTTPException, Request
from python_multipart.exceptions import MultipartParseError
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect


class TooLarge(MultiPartException):
    pass


class UploadParser(MultiPartParser):
    def __init__(self, request: Request, limit: int):
        super().__init__(
            request.headers, request.stream(), max_files=16, max_fields=1, max_part_size=4096
        )
        self.limit = limit
        self.complete = False
        self.file_bytes = 0

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if self._current_part.file is not None:
            self.file_bytes += end - start
            if self.file_bytes > self.limit:
                raise TooLarge("Batch exceeds the upload limit.")
        super().on_part_data(data, start, end)

    def on_end(self) -> None:
        self.complete = True
        super().on_end()


@asynccontextmanager
async def upload_form(request: Request, limit: int):
    if request.headers.get("content-type", "").split(";")[0].strip() != "multipart/form-data":
        raise HTTPException(415, "Multipart form required.")
    parser = UploadParser(request, limit)

    async def bounded_stream():
        remaining = limit + 65536
        async for block in request.stream():
            remaining -= len(block)
            if remaining < 0:
                raise TooLarge("Batch exceeds the upload limit.")
            yield block

    parser.stream = bounded_stream()
    try:
        try:
            form = await parser.parse()
            if not parser.complete:
                raise MultiPartException("Incomplete form.")
        except TooLarge as exc:
            raise HTTPException(413, exc.message) from exc
        except (MultiPartException, MultipartParseError, ClientDisconnect, ValueError) as exc:
            raise HTTPException(400, "Malformed or interrupted upload.") from exc
        yield form
    finally:
        # Includes incomplete parts, which are absent from the returned FormData.
        for file in parser._files_to_close_on_error:
            file.close()
