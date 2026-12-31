"""The node that reads the uploaded document."""

import json
import logging
import os
import signal
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

from paperline.engine.results import Completed, NodeContext, NodeFailed
from paperline.nodes.pdf_text import NO_LIMITS, TOO_MUCH_MEMORY
from paperline.security.files import TEXT

logger = logging.getLogger(__name__)

MESSAGES = {
    "ENCRYPTED_PDF": "The PDF is protected with a password.",
    "TOO_MANY_PAGES": "The document has too many pages.",
    "TEXT_TOO_LONG": "The document contains too much text.",
    "NO_TEXT": "This PDF has no text layer. Scanned pages are not supported.",
    # Four different problems. Only the first one says that the file is the reason.
    "DAMAGED_PDF": "The PDF is damaged and cannot be read.",
    "PDF_TOO_DEMANDING": "Reading this PDF needs more memory than one document may use.",
    "TIMEOUT": "Reading the PDF took too long.",
    "PDF_READER_STOPPED": "The PDF reader stopped unexpectedly. The file can be damaged, but it can"
    " also be a defect of the reader. The log of the worker has the kind of the error.",
    # The server and not the file is the reason.
    "PDF_READER_NOT_LIMITED": "This server cannot limit the memory and the time of the PDF reader,"
    " so the PDF was not opened. An administrator has to look at the log of the worker.",
}


@dataclass(frozen=True)
class DocumentReader:
    max_pages: int
    max_characters: int
    max_memory_bytes: int = 1024**3

    def __call__(self, context: NodeContext) -> Completed:
        document = context.document
        if document is None:
            raise NodeFailed("NO_DOCUMENT", "This run has no document.")
        if not document.path.is_file():
            raise NodeFailed("DOCUMENT_LOST", "The stored file no longer exists.")
        if document.media_type == TEXT:
            text, pages = document.path.read_text(encoding="utf-8-sig"), 1
            if len(text) > self.max_characters:
                raise NodeFailed("TEXT_TOO_LONG", MESSAGES["TEXT_TOO_LONG"])
        else:
            text, pages = self._read_pdf(context, str(document.path))
        return Completed({"text": text, "pages": pages, "characters": len(text)})

    def _read_pdf(self, context: NodeContext, path: str) -> tuple[str, int]:
        seconds = context.remaining()
        command = [sys.executable, "-I", "-m", "paperline.nodes.pdf_text", path]
        limits = [int(seconds) + 1, self.max_memory_bytes, self.max_pages, self.max_characters]
        # Only what Python needs to start on Windows. No database address and no other secret.
        environment = {k: v for k, v in os.environ.items() if k.upper() == "SYSTEMROOT"}
        try:
            done = subprocess.run(  # noqa: S603 - fixed program, no shell
                [*command, *map(str, limits)],
                env=environment,
                capture_output=True,
                timeout=seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise _failed(context, "TIMEOUT") from error
        answer = _answer(done.stdout)
        if done.returncode != 0 or answer is None:
            raise _failed(context, _why(done.returncode), exit_code=done.returncode)
        if "error" in answer:
            raise _failed(context, answer["error"], error=answer.get("detail", ""))
        return answer["text"], answer["pages"]


def _answer(output: bytes) -> dict[str, Any] | None:
    try:
        answer = json.loads(output)
    except ValueError:
        return None
    return answer if isinstance(answer, dict) else None


def _why(exit_code: int) -> str:
    """A negative code is the number of the signal that ended the process."""
    if exit_code == TOO_MUCH_MEMORY:
        return "PDF_TOO_DEMANDING"
    if exit_code == NO_LIMITS:
        return "PDF_READER_NOT_LIMITED"
    if exit_code < 0 and -exit_code == getattr(signal, "SIGXCPU", None):
        return "TIMEOUT"
    return "PDF_READER_STOPPED"


def _failed(context: NodeContext, code: str, **details: object) -> NodeFailed:
    """Logs what happened, without the name of the file and without anything from its content."""
    logger.warning(
        "pdf_not_read",
        extra={
            "run_id": context.run_id,
            "node_run_id": context.node_run_id,
            "code": code,
            **details,
        },
    )
    return NodeFailed(code, MESSAGES[code])
