"""Turn an uploaded file or a link into plain text for Ezra's knowledge. Every problem becomes a 400 a lead can act on."""
import html
import io
import ipaddress
import re
import socket
import zipfile
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

MAX_BYTES = 10 * 1024 * 1024
SHARE_TIP = "In Google Docs or Sheets, open Share, set General access to 'Anyone with the link' (Viewer), then try again."
PRIVATE = "This link is private, so RebootDesk can't read it. " + SHARE_TIP


def _fail(message: str):
    raise HTTPException(status_code=400, detail=message)


def _page(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and sum(len(line.split()) == 1 for line in lines) > 0.8 * len(lines):
        return " ".join(lines)  # some PDFs place every word on its own; put them back into sentences
    return "\n".join(lines)


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    try:
        return "\n\n".join(_page(page.extract_text() or "") for page in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        _fail("This PDF couldn't be opened. Try saving it again, or upload it as a Word file.")


def _docx(data: bytes) -> str:
    try:
        xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")
    except Exception:
        _fail("This Word file couldn't be opened. Save it as .docx and try again.")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"</w:tc>", " | ", xml)  # table cells stay apart
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def _html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)<(br|/p|/div|/li|/tr|/h\d)\b[^>]*>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")


def _tidy(text: str) -> str:
    text = "\n".join(" ".join(line.split()) for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 20:
        _fail("There's no text to read in this. If it's a scanned document, upload the original Word or Google Doc instead.")
    return text


def from_file(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        _fail("This file is over 10 MB. Split it, or share it as a Google Doc link.")
    name = filename.lower()
    if name.endswith(".pdf"):
        return _tidy(_pdf(data))
    if name.endswith(".docx"):
        return _tidy(_docx(data))
    if name.endswith((".txt", ".csv", ".md")):
        return _tidy(data.decode("utf-8", "replace"))
    _fail("Upload a PDF, a Word file (.docx) or a text file.")


def _get(url: str):
    return httpx.get(url, follow_redirects=True, timeout=20, headers={"User-Agent": "RebootDesk"})


def _public(url: str) -> None:
    """Only ordinary web addresses: never this server's own network."""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        _fail("That isn't a web link. Paste the full address, starting with https://")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parts.hostname, None)}
    except OSError:
        _fail("That address can't be found. Check the link and try again.")
    if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        _fail("That address can't be used.")


def _export(url: str) -> str:
    """Google Docs, Sheets and Drive files, as the plain export of the file rather than the editor page."""
    m = re.match(r"https://docs\.google\.com/(document|spreadsheets)/d/([\w-]+)", url)
    if m:
        kind, doc_id = m.groups()
        if kind == "document":
            return f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
        gid = re.search(r"[#&?]gid=(\d+)", url)
        return f"https://docs.google.com/spreadsheets/d/{doc_id}/export?format=csv" + (f"&gid={gid.group(1)}" if gid else "")
    m = re.match(r"https://drive\.google\.com/(?:file/d/|open\?id=)([\w-]+)", url)
    return f"https://drive.google.com/uc?export=download&id={m.group(1)}" if m else url


def from_url(url: str) -> str:
    url = url.strip()
    _public(url)
    try:
        r = _get(_export(url))
    except httpx.HTTPError:
        _fail("That link didn't respond. Check it opens in your browser, then try again.")
    final = urlparse(str(r.url)).hostname or ""
    if final.startswith("accounts.google.") or r.status_code in (401, 403):
        _fail(PRIVATE)
    if r.status_code == 404:
        # Google answers "not found" for some private files too
        _fail("This link is private or doesn't exist. " + SHARE_TIP if "google.com" in url
              else "That link wasn't found. Check it opens in your browser, then try again.")
    if r.status_code >= 400:
        _fail(f"That link couldn't be read (error {r.status_code}). Try again in a moment.")
    if len(r.content) > MAX_BYTES:
        _fail("That document is over 10 MB. Split it into smaller documents.")
    ctype = r.headers.get("content-type", "").lower()
    if "pdf" in ctype:
        return _tidy(_pdf(r.content))
    if "wordprocessingml" in ctype:
        return _tidy(_docx(r.content))
    text = r.content.decode("utf-8", "replace")
    return _tidy(_html(text) if "html" in ctype else text)
