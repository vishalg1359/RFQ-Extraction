from __future__ import annotations

import base64
import csv
import io
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from typing import Optional

from bs4 import BeautifulSoup
from pypdf import PdfReader


@dataclass
class AttachmentText:
    filename: str
    content_type: str
    text: str
    extraction_warning: Optional[str] = None


@dataclass
class ParsedEmail:
    subject: Optional[str]
    from_header: Optional[str]
    to_header: Optional[str]
    date_header: Optional[str]
    text_body: str
    html_body_text: str
    attachments: list[AttachmentText] = field(default_factory=list)

    @property
    def combined_source_text(self) -> str:
        sections: list[str] = []
        sections.append("[EMAIL HEADERS]")
        sections.append(f"Subject: {self.subject or ''}")
        sections.append(f"From: {self.from_header or ''}")
        sections.append(f"To: {self.to_header or ''}")
        sections.append(f"Date: {self.date_header or ''}")
        sections.append("\n[EMAIL TEXT BODY]")
        sections.append(self.text_body or self.html_body_text or "")

        if self.attachments:
            sections.append("\n[ATTACHMENTS]")
            for att in self.attachments:
                sections.append(f"\n--- Attachment: {att.filename} ({att.content_type}) ---")
                sections.append(att.text)
                if att.extraction_warning:
                    sections.append(f"[Attachment extraction warning: {att.extraction_warning}]")

        return "\n".join(sections).strip()


def parse_eml(raw_bytes: bytes) -> ParsedEmail:
    msg = BytesParser(policy=policy.default).parsebytes(raw_bytes)

    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[AttachmentText] = []

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            disposition = (part.get_content_disposition() or "").lower()
            content_type = part.get_content_type()
            filename = part.get_filename()

            if disposition == "attachment" or filename:
                attachments.append(_extract_attachment_text(part))
                continue

            body_text = _part_to_text(part)
            if not body_text:
                continue
            if content_type == "text/plain":
                text_parts.append(body_text)
            elif content_type == "text/html":
                html_parts.append(_html_to_text(body_text))
    else:
        body_text = _part_to_text(msg)
        if msg.get_content_type() == "text/html":
            html_parts.append(_html_to_text(body_text))
        else:
            text_parts.append(body_text)

    return ParsedEmail(
        subject=msg.get("subject"),
        from_header=msg.get("from"),
        to_header=msg.get("to"),
        date_header=msg.get("date"),
        text_body="\n".join(text_parts).strip(),
        html_body_text="\n".join(html_parts).strip(),
        attachments=attachments,
    )


def _part_to_text(part: EmailMessage) -> str:
    try:
        payload = part.get_payload(decode=True)
        if payload is None:
            content = part.get_content()
            return content if isinstance(content, str) else ""
        charset = part.get_content_charset() or "utf-8"
        return payload.decode(charset, errors="replace")
    except Exception:
        return ""


def _html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text("\n", strip=True)


def _extract_attachment_text(part: EmailMessage) -> AttachmentText:
    filename = part.get_filename() or "unnamed-attachment"
    content_type = part.get_content_type()
    payload = part.get_payload(decode=True) or b""

    try:
        if content_type in {"text/csv", "application/csv"} or filename.lower().endswith(".csv"):
            return AttachmentText(filename, content_type, _csv_bytes_to_text(payload))

        if content_type == "application/pdf" or filename.lower().endswith(".pdf"):
            return AttachmentText(filename, content_type, _pdf_bytes_to_text(payload))

        if content_type.startswith("text/"):
            return AttachmentText(filename, content_type, payload.decode("utf-8", errors="replace"))

        if content_type.startswith("image/"):
            # Stretch option only: keep image available as base64, but do not OCR here.
            b64 = base64.b64encode(payload).decode("ascii")
            preview = f"[Image attachment omitted from text parser. base64 length={len(b64)}]"
            return AttachmentText(filename, content_type, preview, "Image OCR/vision extraction not implemented in core MVP")

        return AttachmentText(filename, content_type, f"[Unsupported attachment type: {content_type}]", "Unsupported attachment type")
    except Exception as exc:
        return AttachmentText(filename, content_type, "", f"Failed to extract attachment text: {exc}")


def _csv_bytes_to_text(payload: bytes) -> str:
    decoded = payload.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(decoded))
    lines: list[str] = []
    for row in reader:
        lines.append(" | ".join(cell.strip() for cell in row))
    return "\n".join(lines)


def _pdf_bytes_to_text(payload: bytes) -> str:
    reader = PdfReader(io.BytesIO(payload))
    pages: list[str] = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append(f"[PDF page {page_num}]\n{text}")
    return "\n\n".join(pages).strip()
