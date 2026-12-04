from io import BytesIO

from minio import Minio
from minio.error import S3Error

from app.config import settings


def client() -> Minio:
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def ensure_bucket() -> None:
    store = client()
    if not store.bucket_exists(settings.minio_bucket):
        store.make_bucket(settings.minio_bucket)


def put_jpeg(key: str, data: bytes) -> None:
    client().put_object(
        settings.minio_bucket,
        key,
        BytesIO(data),
        length=len(data),
        content_type="image/jpeg",
    )


def get_bytes(key: str) -> bytes:
    response = client().get_object(settings.minio_bucket, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def remove(key: str) -> None:
    try:
        client().remove_object(settings.minio_bucket, key)
    except S3Error:
        return
