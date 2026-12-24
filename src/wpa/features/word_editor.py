"""Edit Microsoft Word documents.

Two routes, in order of reliability:
1. ``.docx`` files are edited directly with python-docx. This works whether
   or not Word is open, and every edit first writes a timestamped backup.
2. A document already open in Word can be edited live through COM
   (``win32com``) on Windows, so the user sees the change happen.

Only ``.docx`` is supported for the file route; legacy ``.doc`` must be
opened in Word and saved as ``.docx`` first.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class WordEditResult:
    path: str
    action: str
    backup_path: str = ""
    detail: str = ""

    def __str__(self) -> str:
        msg = f"{self.action} in {self.path}"
        if self.detail:
            msg += f" ({self.detail})"
        if self.backup_path:
            msg += f". Backup: {self.backup_path}"
        return msg


def _load(path: str | Path, create: bool = False):
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - dependency guidance
        raise RuntimeError("Install python-docx: pip install python-docx") from exc

    p = Path(path).expanduser()
    if p.suffix.lower() != ".docx":
        raise ValueError("Only .docx documents are supported for file editing.")
    if p.exists():
        return p, Document(str(p))
    if not create:
        raise FileNotFoundError(f"Document not found: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p, Document()


def _backup(p: Path) -> str:
    if not p.exists():
        return ""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = p.with_name(f"{p.stem}.backup-{stamp}{p.suffix}")
    shutil.copy2(p, backup)
    return str(backup)


def read_word_document(path: str) -> str:
    _, doc = _load(path)
    lines = [para.text for para in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(lines).strip()


def append_to_word(path: str, text: str, style: str = "") -> WordEditResult:
    """Append a paragraph (optionally a Heading 1/2/3 or other Word style)."""
    p, doc = _load(path, create=True)
    backup = _backup(p)
    doc.add_paragraph(text, style=style or None)
    doc.save(str(p))
    return WordEditResult(str(p), "Appended paragraph", backup)


def replace_in_word(path: str, find: str, replace: str) -> WordEditResult:
    """Replace text in paragraphs and tables, preserving paragraph styles."""
    if not find:
        raise ValueError("find text must not be empty")
    p, doc = _load(path)
    backup = _backup(p)
    count = 0

    def fix_paragraph(para) -> None:
        nonlocal count
        if find in para.text:
            count += para.text.count(find)
            # Replace inside runs when possible to keep formatting; fall back
            # to whole-paragraph text when the match spans runs.
            if any(find in run.text for run in para.runs):
                for run in para.runs:
                    if find in run.text:
                        run.text = run.text.replace(find, replace)
            else:
                para.text = para.text.replace(find, replace)

    for para in doc.paragraphs:
        fix_paragraph(para)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    fix_paragraph(para)

    if count == 0:
        Path(backup).unlink(missing_ok=True)
        return WordEditResult(str(p), "No match found", "", f"'{find}' not present")
    doc.save(str(p))
    return WordEditResult(str(p), f"Replaced {count} occurrence(s)", backup)


def edit_open_word_document(text: str, action: str = "append") -> str:
    """Edit the document currently active in Microsoft Word (Windows COM).

    action: ``append`` adds a paragraph at the end, ``insert`` types at the
    cursor. The document is not saved automatically; the user reviews first.
    """
    try:
        import win32com.client  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Live Word editing needs Windows + pywin32 (pip install pywin32)."
        ) from exc

    word = win32com.client.GetActiveObject("Word.Application")
    doc = word.ActiveDocument
    if action == "insert":
        word.Selection.TypeText(text)
    elif action == "append":
        doc.Content.InsertAfter("\n" + text)
    else:
        raise ValueError("action must be 'append' or 'insert'")
    return (
        f"Edited open Word document '{doc.Name}' ({action}). "
        "Not saved yet — review it in Word, then save."
    )
