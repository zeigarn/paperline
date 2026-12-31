"""The node that reads the uploaded document."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass

from paperline.engine.results import Completed, NodeContext, NodeFailed
from paperline.security.files import TEXT

MESSAGES = {
    "ENCRYPTED_PDF": "The PDF is protected with a password.",
    "TOO_MANY_PAGES": "The document has too many pages.",
    "TEXT_TOO_LONG": "The document contains too much text.",
    "DAMAGED_PDF": "The PDF is damaged and cannot be read.",
    "NO_TEXT": "This PDF has no text layer. Scanned pages are not supported.",
}


@dataclass(frozen=True)
class DocumentReader:
    max_pages: int
    max_characters: int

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
        limits = [str(int(seconds) + 1), str(self.max_pages), str(self.max_characters)]
        # Only what Python needs to start on Windows. No database address and no other secret.
        environment = {k: v for k, v in os.environ.items() if k.upper() == "SYSTEMROOT"}
        try:
            done = subprocess.run(  # noqa: S603 - fixed program, no shell
                [*command, *limits],
                env=environment,
                capture_output=True,
                timeout=seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise NodeFailed("TIMEOUT", "Reading the PDF took too long.") from error
        try:
            answer = json.loads(done.stdout)
        except ValueError as error:  # killed by a limit
            raise NodeFailed("DAMAGED_PDF", MESSAGES["DAMAGED_PDF"]) from error
        if "error" in answer:
            raise NodeFailed(answer["error"], MESSAGES[answer["error"]])
        return answer["text"], answer["pages"]
