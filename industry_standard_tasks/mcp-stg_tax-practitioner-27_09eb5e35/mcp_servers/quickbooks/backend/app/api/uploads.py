"""/api/uploads — generic file/attachment upload (base64 data-URL, JSON body).

Writes the file under the backend upload dir and returns its served path; the
caller persists only that path (e.g. on an invoice's attachments). Mirrors the
rl_notion upload flow so no multipart / python-multipart dependency is needed.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.upload import UploadFileRequest, UploadFileResponse
from app.services.upload_service import save_upload

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("", response_model=UploadFileResponse, status_code=201)
def upload_file(payload: UploadFileRequest) -> UploadFileResponse:
    url, size = save_upload(payload.data_url, payload.folder, payload.filename)
    return UploadFileResponse(url=url, name=payload.filename, size=size)
