"""Secure file upload handling: extension whitelist, size limit, content sniffing,
random stored names (no user-controlled paths) and per-organization folders."""
import os
import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import BACKEND_DIR, settings
from app.core.errors import BusinessRuleError

ALLOWED = {
    ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".txt": "text/plain", ".csv": "text/csv",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
MAGIC = {".pdf": [b"%PDF"], ".png": [b"\x89PNG"], ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"],
         ".gif": [b"GIF87a", b"GIF89a"], ".docx": [b"PK\x03\x04"], ".xlsx": [b"PK\x03\x04"]}


def upload_root() -> Path:
    base = Path(settings.UPLOAD_DIR)
    return base if base.is_absolute() else BACKEND_DIR / base


def safe_name(name: str) -> str:
    base = os.path.basename(name or "file")
    return re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:200] or "file"


async def save_upload(org_id: int, file: UploadFile) -> dict:
    filename = safe_name(file.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise BusinessRuleError(f"File type not allowed. Allowed: {', '.join(sorted(ALLOWED))}")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise BusinessRuleError(f"File exceeds the {settings.MAX_UPLOAD_MB} MB limit.")
    if not data:
        raise BusinessRuleError("File is empty.")
    if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
        raise BusinessRuleError("File content does not match its extension.")
    if ext in (".txt", ".csv"):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise BusinessRuleError("Text files must be UTF-8.")
    stored = f"{uuid.uuid4().hex}{ext}"
    folder = upload_root() / str(org_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / stored).write_bytes(data)
    return {"filename": filename, "stored_name": stored, "content_type": ALLOWED[ext], "size_bytes": len(data)}


def file_path(org_id: int, stored_name: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}\.[a-z]{2,5}", stored_name):
        raise BusinessRuleError("Invalid file reference.")
    return upload_root() / str(org_id) / stored_name
