import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.celery_client import celery_app
from app.database import get_db
from app.models import Asset, Project, TaskRecord
from app.schemas import AssetMoveProject, AssetMoveProjectResult, AssetRead, AssetUpdate


router = APIRouter(
    prefix="/api/projects/{project_id}/assets",
    tags=["assets"],
)

asset_router = APIRouter(
    prefix="/api/assets",
    tags=["assets"],
)

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
MEDIA_URL_PREFIX = os.getenv("MEDIA_URL_PREFIX", "/media").rstrip("/")

MAX_UPLOAD_FILES = int(os.getenv("MAX_UPLOAD_FILES", "999"))

ALLOWED_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".heic",
    ".heif",
    ".bmp",
    ".tif",
    ".tiff",
}


def make_media_url(relative_path: str | None) -> str | None:
    if not relative_path:
        return None

    return f"{MEDIA_URL_PREFIX}/{relative_path.lstrip('/')}"


def asset_to_read(asset: Asset) -> AssetRead:
    data = AssetRead.model_validate(asset).model_dump()

    data["project_name"] = (
        asset.project.name
        if asset.project is not None and asset.project.deleted_at is None
        else None
    )
    data["original_url"] = make_media_url(asset.storage_path)
    data["preview_url"] = make_media_url(asset.preview_path)
    data["thumb_url"] = make_media_url(asset.thumb_path)
    data["gps_status"] = data.get("gps_status") or "none"

    return AssetRead(**data)


@asset_router.get(
    "/trash",
    response_model=list[AssetRead],
    summary="List recycled photos",
)
def list_deleted_assets(
    db: Session = Depends(get_db),
):
    statement = (
        select(Asset)
        .where(Asset.deleted_at.is_not(None))
        .order_by(Asset.deleted_at.desc())
    )

    assets = db.scalars(statement).all()

    return [asset_to_read(asset) for asset in assets]


@asset_router.patch(
    "/{asset_id}",
    response_model=AssetRead,
    summary="Update a single photo",
)
def update_asset(
    asset_id: int,
    asset_in: AssetUpdate,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if (
        asset is None
        or asset.deleted_at is not None
        or asset.project is None
        or asset.project.deleted_at is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset not found: {asset_id}",
        )

    asset.remark = asset_in.remark
    asset.updated_at = datetime.utcnow()

    db.add(asset)
    db.commit()
    db.refresh(asset)

    return asset_to_read(asset)


@asset_router.patch(
    "/{asset_id}/move-project",
    response_model=AssetMoveProjectResult,
    summary="Move a single photo to another project",
)
def move_asset_project(
    asset_id: int,
    move_in: AssetMoveProject,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset not found: {asset_id}",
        )

    if asset.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Photo is in recycle bin and cannot be moved.",
        )

    if asset.project is None or asset.project.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source project is unavailable.",
        )

    old_project_id = asset.project_id
    old_project_name = asset.project.name

    target_project = db.get(Project, move_in.target_project_id)

    if target_project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target project not found: {move_in.target_project_id}",
        )

    if target_project.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target project is in recycle bin and cannot receive photos.",
        )

    if asset.project_id != target_project.id:
        asset.project = target_project
        asset.project_id = target_project.id
        asset.updated_at = datetime.utcnow()
        db.add(asset)
        db.commit()
        db.refresh(asset)

    return AssetMoveProjectResult(
        ok=True,
        message="Photo moved.",
        asset=asset_to_read(asset),
        old_project_id=old_project_id,
        old_project_name=old_project_name,
        new_project_id=asset.project_id,
        new_project_name=asset.project.name if asset.project is not None else target_project.name,
    )


@asset_router.delete(
    "/{asset_id}",
    summary="Soft delete a single photo",
)
def delete_asset(
    asset_id: int,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None or asset.project is None or asset.project.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset not found: {asset_id}",
        )

    if asset.deleted_at is None:
        now = datetime.utcnow()
        asset.deleted_at = now
        asset.updated_at = now
        db.add(asset)
        db.commit()
    else:
        db.commit()

    return {
        "ok": True,
        "message": "Photo moved to recycle bin. Image files were not physically deleted.",
        "asset_id": asset.id,
        "deleted_at": asset.deleted_at,
    }


@asset_router.post(
    "/{asset_id}/restore",
    response_model=AssetRead,
    summary="Restore a recycled photo",
)
def restore_asset(
    asset_id: int,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset not found: {asset_id}",
        )

    if asset.project is None or asset.project.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Original project is unavailable. Restore is not supported yet.",
        )

    if asset.deleted_at is not None:
        asset.deleted_at = None
        asset.updated_at = datetime.utcnow()
        db.add(asset)
        db.commit()
        db.refresh(asset)

    return asset_to_read(asset)


@asset_router.delete(
    "/{asset_id}/purge",
    summary="Permanently delete a recycled photo database record",
)
def purge_asset(
    asset_id: int,
    db: Session = Depends(get_db),
):
    asset = db.get(Asset, asset_id)

    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Asset not found: {asset_id}",
        )

    db.delete(asset)
    db.commit()

    return {
        "ok": True,
        "message": "Photo database record deleted. Image files were not physically deleted.",
        "asset_id": asset_id,
    }


def make_safe_filename(original_filename: str) -> str:
    original_name = Path(original_filename or "uploaded_photo").name
    suffix = Path(original_name).suffix.lower()

    stem = Path(original_name).stem
    safe_stem = re.sub(r"[^\w.-]+", "_", stem, flags=re.UNICODE)
    safe_stem = safe_stem.strip("._-")

    if not safe_stem:
        safe_stem = "photo"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    short_id = uuid4().hex[:8]

    return f"{timestamp}_{short_id}_{safe_stem}{suffix}"


def check_project_exists(project_id: int, db: Session) -> Project:
    project = db.get(Project, project_id)

    if project is None or project.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project not found: {project_id}",
        )

    return project


def validate_upload_file(file: UploadFile) -> str:
    original_filename = file.filename or "uploaded_photo"
    suffix = Path(original_filename).suffix.lower()

    if suffix not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported file type: {suffix}. "
                "Only common image files are supported."
            ),
        )

    return original_filename


def save_uploaded_file(project_id: int, file: UploadFile) -> tuple[str, Path]:
    original_filename = validate_upload_file(file)
    saved_filename = make_safe_filename(original_filename)

    project_original_dir = DATA_DIR / "originals" / str(project_id)
    project_original_dir.mkdir(parents=True, exist_ok=True)

    storage_path = project_original_dir / saved_filename

    try:
        with storage_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save uploaded file: {exc}",
        ) from exc
    finally:
        file.file.close()

    relative_storage_path = Path("originals") / str(project_id) / saved_filename

    return original_filename, relative_storage_path


def create_asset_and_task(
    *,
    project_id: int,
    original_filename: str,
    relative_storage_path: Path,
    db: Session,
) -> tuple[Asset, TaskRecord]:
    asset = Asset(
        project_id=project_id,
        filename=original_filename,
        storage_path=relative_storage_path.as_posix(),
        preview_path=None,
        thumb_path=None,
        shot_at=None,
        exif_json=None,
        has_gps=False,
        latitude=None,
        longitude=None,
        gps_source=None,
        gps_status="none",
    )

    db.add(asset)
    db.flush()

    task_record = TaskRecord(
        type="media.process_asset",
        status="pending",
        progress=0,
        celery_task_id=None,
        payload_json={
            "project_id": project_id,
            "asset_id": asset.id,
            "filename": original_filename,
            "storage_path": relative_storage_path.as_posix(),
        },
        result_json=None,
        error_message=None,
    )

    db.add(task_record)
    db.flush()

    return asset, task_record


def queue_media_process_task(asset: Asset, task_record: TaskRecord, db: Session) -> None:
    try:
        celery_task = celery_app.send_task(
            "media.process_asset",
            kwargs={
                "asset_id": asset.id,
                "task_record_id": task_record.id,
            },
        )
    except Exception as exc:
        task_record.status = "failed"
        task_record.progress = 100
        task_record.error_message = f"Failed to create Celery task: {exc}"
        task_record.finished_at = datetime.utcnow()
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create background processing task: {exc}",
        ) from exc

    task_record.celery_task_id = celery_task.id
    db.add(task_record)


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload photos to a project and queue processing tasks",
)
def upload_asset(
    project_id: int,
    file: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    check_project_exists(project_id, db)

    files = file or []

    if len(files) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No upload files received.",
        )

    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"At most {MAX_UPLOAD_FILES} photos can be uploaded at once. Got {len(files)}.",
        )

    created_assets: list[Asset] = []
    created_tasks: list[TaskRecord] = []

    for upload_file in files:
        original_filename, relative_storage_path = save_uploaded_file(
            project_id=project_id,
            file=upload_file,
        )

        asset, task_record = create_asset_and_task(
            project_id=project_id,
            original_filename=original_filename,
            relative_storage_path=relative_storage_path,
            db=db,
        )

        created_assets.append(asset)
        created_tasks.append(task_record)

    db.commit()

    for asset in created_assets:
        db.refresh(asset)

    for task_record in created_tasks:
        db.refresh(task_record)

    for asset, task_record in zip(created_assets, created_tasks):
        queue_media_process_task(asset, task_record, db)

    db.commit()

    for task_record in created_tasks:
        db.refresh(task_record)

    first_asset = created_assets[0]
    first_task = created_tasks[0]

    return {
        "status": "queued",
        "message": f"Uploaded {len(created_assets)} photo(s); processing tasks were created.",
        "total": len(files),
        "success_count": len(created_assets),
        "failed_count": 0,
        "asset": asset_to_read(first_asset),
        "task": first_task,
        "assets": [asset_to_read(asset) for asset in created_assets],
        "tasks": created_tasks,
    }


@router.get(
    "",
    response_model=list[AssetRead],
    summary="List project photos",
)
def list_assets(
    project_id: int,
    db: Session = Depends(get_db),
):
    check_project_exists(project_id, db)

    statement = (
        select(Asset)
        .where(Asset.project_id == project_id)
        .where(Asset.deleted_at.is_(None))
        .order_by(Asset.created_at.desc())
    )

    assets = db.scalars(statement).all()

    return [asset_to_read(asset) for asset in assets]
