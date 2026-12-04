from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Asset, User
from app.security import COOKIE, read_user_id


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    user_id = read_user_id(token) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="Войдите снова")
    return user


def require(*roles: str) -> Callable:
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Недостаточно прав")
        return user

    return checker


def ensure_sees(user: User, asset: Asset) -> None:
    if user.role == "mol" and asset.mol_id != user.id:
        raise HTTPException(status_code=404, detail="Объект не найден")


def ensure_not_own_asset(user: User, asset: Asset) -> None:
    """П. 20 ФСБУ 28/2023: МОЛ не проверяет объекты, за которые отвечает сам."""
    if asset.mol_id == user.id:
        raise HTTPException(
            status_code=409,
            detail="МОЛ не проверяет собственные объекты (п. 20 ФСБУ 28/2023). Отметку ставит другой член комиссии.",
        )
