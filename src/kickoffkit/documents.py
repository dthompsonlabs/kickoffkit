"""Reading a file a person added. Every file is treated as untrusted."""

from __future__ import annotations

import json
import re
import subprocess  # nosec B404 - runs only this app's own PDF reader
import sys
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from kickoffkit.pdfworker import MAX_TEXT

PDF_SECONDS = 30
KINDS = {".txt": "text", ".md": "markdown", ".pdf": "pdf"}


class Unreadable(ValueError):
    """The file can't be used. The message says why."""


@dataclass(frozen=True)
class Content:
    kind: str
    text: str
    breaks: list[int]  # where each page after the first begins


HIDDEN = r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u061c\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]"


def clean(text: str) -> str:
    """Removes characters that can't be seen, including ones that reverse the order of the text around them."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8", "replace").decode()
    return re.sub(HIDDEN, "", text)


class Visible(BaseModel):
    """The base for typed fields and AI answers. Hidden characters go, so the screen shows what is saved."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def _visible(cls, value: Any) -> Any:
        return clean(value).strip() if isinstance(value, str) else value


def _pdf_pages(data: bytes) -> list[str]:
    if not data.startswith(b"%PDF-"):
        raise Unreadable("This file is named .pdf but isn't a PDF.")
    command = [sys.executable, "-I", "-m", "kickoffkit.pdfworker"]
    try:
        done = subprocess.run(command, input=data, capture_output=True, timeout=PDF_SECONDS, check=True)  # noqa: S603  # nosec B603
        result = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        raise Unreadable("This PDF took too long to read.") from None
    except (subprocess.CalledProcessError, ValueError):
        raise Unreadable("This PDF could not be read.") from None
    if "problem" in result:
        raise Unreadable(result["problem"])
    return [str(page) for page in result["pages"]]


def read(name: str, data: bytes) -> Content:
    kind = next((kind for ending, kind in KINDS.items() if name.lower().endswith(ending)), None)
    if kind is None:
        raise Unreadable("Add a .txt, .md or .pdf file.")
    if kind == "pdf":
        text, breaks = "", []
        for index, page in enumerate(_pdf_pages(data)):
            if index:
                text += "\n\n"
                breaks.append(len(text))
            text += clean(page).strip()
    else:
        try:
            text, breaks = clean(data.decode("utf-8-sig")), []
        except UnicodeDecodeError:
            raise Unreadable("This file isn't plain text in UTF-8.") from None
    if len(text) > MAX_TEXT:
        raise Unreadable("This file holds too much text. The limit is 60,000 characters.")
    if not text.strip():
        extra = " It may be a scan, which has no text to read." if kind == "pdf" else ""
        raise Unreadable(f"No text was found in this file.{extra}")
    return Content(kind, text, breaks)
