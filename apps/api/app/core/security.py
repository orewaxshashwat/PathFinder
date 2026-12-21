"""Security guards: SSRF-safe URL validation, GitHub URL parsing, and upload validation."""

from dataclasses import dataclass
import hashlib
import ipaddress
from pathlib import Path
import re
import socket
from typing import Sequence
from urllib.parse import urlsplit

from fastapi import HTTPException, UploadFile, status

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".txt", ".pptx"}
READ_CHUNK_BYTES = 64 * 1024
_GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain"}
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".arpa")


@dataclass(slots=True)
class ValidatedUpload:
    """In-memory validated upload artifact with deterministic SHA-256 identity."""

    filename: str
    extension: str
    size_bytes: int
    sha256: str
    content: bytes = b""


def _assert_public_ip(ip_str: str) -> None:
    ip_obj = ipaddress.ip_address(ip_str)
    if not ip_obj.is_global:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target URL resolves to a non-public or restricted IP address.",
        )


def validate_external_url(
    raw_url: str,
    *,
    allow_http: bool = False,
    resolve_dns: bool = False,
) -> str:
    """Validate an external URL against SSRF vectors (scheme, credentials, private IPs)."""
    candidate = raw_url.strip()
    if not candidate or len(candidate) > 2048:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provided URL is empty or exceeds maximum length (2048 characters).",
        )

    parsed = urlsplit(candidate)
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme.lower() not in allowed_schemes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only HTTPS URLs are permitted for external fetches.",
        )

    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Embedded credentials in URLs are not permitted.",
        )

    hostname = (parsed.hostname or "").rstrip(".").lower()
    if not hostname or hostname in _BLOCKED_HOSTNAMES or hostname.endswith(_BLOCKED_SUFFIXES):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local or internal hostnames are not permitted.",
        )

    try:
        _assert_public_ip(hostname)
    except ValueError:
        # Hostname is a DNS name rather than a literal IP address.
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(hostname, parsed.port or 443, proto=socket.IPPROTO_TCP)
            except socket.gaierror as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Target hostname could not be resolved.",
                ) from exc
            for info in infos:
                _assert_public_ip(info[4][0])

    return candidate


def validate_github_repo_url(raw_url: str) -> tuple[str, str, str]:
    """Validate a GitHub repository URL and return ``(normalized_url, owner, repo)``."""
    cleaned = validate_external_url(raw_url, allow_http=False, resolve_dns=False)
    parsed = urlsplit(cleaned)
    hostname = (parsed.hostname or "").lower()
    if hostname not in {"github.com", "www.github.com"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository URL must point to github.com.",
        )

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub URL must follow https://github.com/<owner>/<repo>.",
        )

    owner = parts[0]
    repo = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    if not owner or not repo or not _GITHUB_SEGMENT_RE.match(owner) or not _GITHUB_SEGMENT_RE.match(repo):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub repository owner or repository name.",
        )

    return f"https://github.com/{owner}/{repo}", owner, repo


def _verify_file_signature(extension: str, content: bytes, filename: str) -> None:
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded file '{filename}' is empty.",
        )
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File '{filename}' does not have a valid PDF signature.",
        )
    if extension == ".pptx" and not content.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File '{filename}' does not have a valid PPTX/ZIP signature.",
        )
    if extension == ".txt" and b"\x00" in content[:4096]:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File '{filename}' appears to be binary rather than plain text.",
        )


async def validate_uploads(
    files: Sequence[UploadFile] | None,
    *,
    max_total_bytes: int,
) -> list[ValidatedUpload]:
    """Stream-read, validate, and SHA-256 hash uploaded files within the total byte limit."""
    validated: list[ValidatedUpload] = []
    running_total = 0

    for uploaded in files or []:
        try:
            safe_name = Path(uploaded.filename or "upload").name
            if not safe_name or safe_name in {".", ".."}:
                safe_name = "upload"
            extension = Path(safe_name).suffix.lower()
            if extension not in ALLOWED_UPLOAD_EXTENSIONS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Unsupported file type for '{safe_name}'. Allowed: PDF, TXT, PPTX.",
                )

            chunks: list[bytes] = []
            file_size = 0
            while True:
                chunk = await uploaded.read(READ_CHUNK_BYTES)
                if not chunk:
                    break
                file_size += len(chunk)
                running_total += len(chunk)
                if running_total > max_total_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=f"Uploaded files exceed the {max_total_bytes // (1024 * 1024)} MB total limit.",
                    )
                chunks.append(chunk)

            content = b"".join(chunks)
            _verify_file_signature(extension, content, safe_name)
            digest = hashlib.sha256(content).hexdigest()
            validated.append(
                ValidatedUpload(
                    filename=safe_name,
                    extension=extension,
                    size_bytes=file_size,
                    sha256=digest,
                    content=content,
                )
            )
        finally:
            await uploaded.close()

    return validated
