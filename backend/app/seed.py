import logging

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.domain import DEFAULT_CATEGORIES
from app.models import Category, Organization, User
from app.security import hash_password
from app.services.storage import ensure_bucket

log = logging.getLogger("items.seed")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    # MinIO/Silo может подняться на несколько секунд позже API.
    last_error: Exception | None = None
    for attempt in range(1, 31):
        try:
            ensure_bucket()
            last_error = None
            break
        except Exception as exc:  # noqa: BLE001 — нужен повтор при старте compose
            last_error = exc
            log.warning("Бакет фото ещё недоступен (попытка %s/30): %s", attempt, exc)
            import time

            time.sleep(2)
    if last_error is not None:
        raise last_error

    db = SessionLocal()
    try:
        if db.get(Organization, 1) is None:
            db.add(
                Organization(
                    id=1,
                    name="Учреждение",
                    director_title="Руководитель",
                    director_name="",
                    city="",
                )
            )
        have = set(db.scalars(select(Category.code)))
        for code, name in DEFAULT_CATEGORIES:
            if code not in have:
                db.add(Category(code=code, name=name, pad=5, next_seq=1, active=True))
        if db.scalar(select(User.id).limit(1)) is None:
            email = settings.initial_admin_email.strip().lower()
            password = settings.initial_admin_password
            if not email or len(password) < 8:
                raise SystemExit("Задайте INITIAL_ADMIN_EMAIL и пароль не короче 8 символов")
            db.add(
                User(
                    full_name=settings.initial_admin_name.strip() or "Администратор",
                    email=email,
                    password_hash=hash_password(password),
                    role="admin",
                    active=True,
                )
            )
            if password in {"change-me-now", "change-me"}:
                log.warning("Смените пароль администратора: сейчас стоит пароль из примера.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
