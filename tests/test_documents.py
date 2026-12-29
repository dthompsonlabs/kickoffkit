from __future__ import annotations

import pytest

from kickoffkit.documents import Unreadable, clean, read


def pdf(*pages: str) -> bytes:
    """The smallest honest PDF: one line of text for each page."""
    objects, kids = ["<< /Type /Catalog /Pages 2 0 R >>", ""], []
    font = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    for text in pages:
        stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objects)} 0 R /Resources << /Font << /F1 {font} >> >> >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    body, offsets = "%PDF-1.4\n", []
    for number, text in enumerate(objects, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{text}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    size = len(objects) + 1
    end = f"xref\n0 {size}\n0000000000 65535 f \n{table}trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{len(body)}\n%%EOF"
    return (body + end).encode()


def test_a_pdf_is_read_with_its_page_breaks() -> None:
    found = read("a.pdf", pdf("Cancel with 30 days of notice.", "Invoices are due in 15 days."))
    assert found.text[: found.breaks[0]].strip() == "Cancel with 30 days of notice."
    assert found.text[found.breaks[0] :].strip() == "Invoices are due in 15 days."


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.exe", b"x"),
        ("a.txt", b"\xff\xfe\x00"),
        ("a.txt", b"  \n "),
        ("a.pdf", b"not one"),
        ("a.pdf", b"%PDF-1.4\nbroken"),
        ("a.pdf", pdf("")),
        ("a.txt", b"x" * 60_001),
    ],
)
def test_unusable_files_are_refused(name: str, content: bytes) -> None:
    with pytest.raises(Unreadable):
        read(name, content)


def test_characters_that_hide_or_reorder_text_are_removed() -> None:
    assert clean("a\u202eb\u200bc\x00d\ufeff\n\te\r\nf") == "abcd\n\te\nf"
