import os
import re
import uuid
from pathlib import Path
from fastapi import FastAPI, File, Form, UploadFile, HTTPException

app = FastAPI(title="Recruitment Portal API")

TEMP_DIR = Path("storage/temp")
OFFICIAL_DIR = Path("storage/official")

MAX_CV_SIZE = 10 * 1024 * 1024
MAX_AVATAR_SIZE = 3 * 1024 * 1024
ALLOWED_CV_EXT = {".pdf", ".docx"}
ALLOWED_AVATAR_EXT = {".jpg", ".png"}

submitted_records = set()


def validate_email(email: str):
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    if not re.match(pattern, email):
        raise HTTPException(status_code=400, detail="Invalid email format.")


async def save_upload_file_in_chunks(upload_file: UploadFile, destination_path: Path, max_size: int):
    total_size = 0
    try:
        with open(destination_path, "wb") as buffer:
            while chunk := await upload_file.read(1024 * 1024):
                total_size += len(chunk)
                if total_size > max_size:
                    raise HTTPException(
                        status_code=400, detail="File size exceeds the allowed limit.")
                buffer.write(chunk)
    except Exception as e:
        if destination_path.exists():
            destination_path.unlink()
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail="Error while saving file.")


@app.post("/apply")
async def apply_job(
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    position: str = Form(...),
    cv_file: UploadFile = File(...),
    avatar_file: UploadFile = File(...),
):
    validate_email(email)
    record_key = (email.strip().lower(), position.strip().lower())
    if record_key in submitted_records:
        raise HTTPException(
            status_code=409, detail="You have already applied for this position.")

    cv_ext = Path(cv_file.filename).suffix.lower()
    avatar_ext = Path(avatar_file.filename).suffix.lower()

    if cv_ext not in ALLOWED_CV_EXT:
        raise HTTPException(
            status_code=400, detail="Invalid CV format. Only PDF and DOCX are allowed.")
    if avatar_ext not in ALLOWED_AVATAR_EXT:
        raise HTTPException(
            status_code=400, detail="Invalid avatar format. Only JPG and PNG are allowed.")

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    OFFICIAL_DIR.mkdir(parents=True, exist_ok=True)

    cv_unique_name = f"{uuid.uuid4()}{cv_ext}"
    avatar_unique_name = f"{uuid.uuid4()}{avatar_ext}"

    temp_cv_path = TEMP_DIR / cv_unique_name
    temp_avatar_path = TEMP_DIR / avatar_unique_name

    try:
        await save_upload_file_in_chunks(cv_file, temp_cv_path, MAX_CV_SIZE)
        await save_upload_file_in_chunks(avatar_file, temp_avatar_path, MAX_AVATAR_SIZE)

        official_cv_path = OFFICIAL_DIR / cv_unique_name
        official_avatar_path = OFFICIAL_DIR / avatar_unique_name

        temp_cv_path.rename(official_cv_path)
        temp_avatar_path.rename(official_avatar_path)

        submitted_records.add(record_key)

        return {
            "success": True,
            "message": "Application submitted successfully.",
            "data": {
                "full_name": full_name.strip(),
                "email": email,
                "position": position,
                "cv_file": str(official_cv_path),
                "avatar_file": str(official_avatar_path)
            }
        }

    except HTTPException as he:
        if temp_cv_path.exists():
            temp_cv_path.unlink()
        if temp_avatar_path.exists():
            temp_avatar_path.unlink()
        raise he
    except Exception:
        if temp_cv_path.exists():
            temp_cv_path.unlink()
        if temp_avatar_path.exists():
            temp_avatar_path.unlink()
        raise HTTPException(
            status_code=500, detail="Internal server error during file processing.")
