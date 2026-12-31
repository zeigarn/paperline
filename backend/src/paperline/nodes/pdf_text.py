"""Reads the text of a PDF file. Runs in its own process, because the file is untrusted.

The process has no secrets in its environment, cannot write into files, and has limits for memory
and time. If the parser hangs or crashes, only this process is affected.
"""

import json
import sys
from pathlib import Path
from typing import NoReturn


def limit_resources(seconds: int) -> None:
    if sys.platform == "win32":  # only a development platform: the parent still kills it in time
        return
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))


def stop(code: str) -> NoReturn:
    print(json.dumps({"error": code}))
    sys.exit(0)


def main() -> None:
    path, seconds, most_pages, most_characters = Path(sys.argv[1]), *map(int, sys.argv[2:5])
    limit_resources(seconds)
    from pypdf import PdfReader

    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            stop("ENCRYPTED_PDF")
        count = len(reader.pages)
        if count > most_pages:
            stop("TOO_MANY_PAGES")
        pages: list[str] = []
        length = 0
        for page in reader.pages:
            text = page.extract_text()
            length += len(text)
            if length > most_characters:
                stop("TEXT_TOO_LONG")
            pages.append(text)
    except (Exception, RecursionError):  # the parser raises many different errors for bad files
        stop("DAMAGED_PDF")
    text = "\n\n".join(pages).strip()
    if not text:
        stop("NO_TEXT")
    print(json.dumps({"text": text, "pages": count}))


if __name__ == "__main__":
    main()
