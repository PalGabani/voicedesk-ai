import csv
from io import BytesIO, StringIO
import ipaddress
from pathlib import Path
import socket
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from docx import Document as WordDocument
import httpx
from pypdf import PdfReader


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv"}


def extract_file_text(file_name: str, data: bytes) -> str:
    extension = Path(file_name).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {extension or 'no extension'}")
    if extension == ".pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
    if extension == ".docx":
        document = WordDocument(BytesIO(data))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    text = data.decode("utf-8-sig", errors="replace")
    if extension == ".csv":
        return "\n".join(", ".join(row) for row in csv.reader(StringIO(text)))
    return text


def chunk_text(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + size, len(cleaned))
        if end < len(cleaned):
            boundary = cleaned.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(cleaned):
            break
        start = max(start + 1, end - overlap)
    return chunks


def fetch_website_text(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise ValueError("Only public HTTP and HTTPS website URLs are supported")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".localhost", ".local")):
        raise ValueError("Private and local website addresses are not allowed")
    try:
        addresses = {
            ipaddress.ip_address(result[4][0])
            for result in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        }
    except OSError as exc:
        raise ValueError("The website host could not be resolved") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Private and local website addresses are not allowed")

    response = httpx.get(
        url,
        timeout=15,
        follow_redirects=False,
        headers={"User-Agent": "VoiceDeskKnowledgeBot/1.0"},
    )
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", ""):
        raise ValueError("Website URL must return HTML content")
    soup = BeautifulSoup(response.text, "html.parser")
    for element in soup(["script", "style", "noscript", "svg"]):
        element.decompose()
    return soup.get_text(" ", strip=True)
