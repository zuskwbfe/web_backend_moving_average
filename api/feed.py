import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.periods import _is_liked, _likes_count
from core.config import settings
from core.current_user import CurrentUser, get_optional_user
from db.session import get_db
from models.period import Period
from schemas.period import FeedCard
from services.feed_service import FeedService, get_feed_service

router = APIRouter(prefix="/api/feed", tags=["feed"])


def _ident(request: Request, response: Response, user: CurrentUser | None) -> str:
    """Авторизованный пользователь – по id, гость – по случайной куке feed_sid."""
    if user is not None:
        return f"u{user.id}"
    guest = request.cookies.get(settings.FEED_COOKIE_NAME) or "g" + secrets.token_urlsafe(16)
    response.set_cookie(
        settings.FEED_COOKIE_NAME, guest,
        max_age=settings.FEED_TTL_SECONDS, httponly=True, samesite="lax",
    )
    return guest


async def _current_card(db: AsyncSession, feed: FeedService, ident: str, user: CurrentUser | None) -> dict:
    card, size, batch = await feed.state(ident)
    # если период успели снять с публикации, пропускаем его
    for _ in range(size or 1):
        if card is None:
            raise HTTPException(status_code=404, detail="Опубликованных периодов нет")
        row = (
            await db.execute(
                select(_likes_count().label("likes_count"), _is_liked(user.id if user else None).label("is_liked"))
                .select_from(Period)
                .where(Period.id == card["id"], Period.status == "published")
            )
        ).first()
        if row is not None:
            return {**card, "likes_count": row.likes_count, "is_liked": int(row.is_liked), "size": size, "batch": batch}
        await feed.advance(db, ident)
        card, size, batch = await feed.state(ident)
    raise HTTPException(status_code=404, detail="Опубликованных периодов нет")


@router.post(
    "",
    response_model=FeedCard,
    summary="Сформировать ленту",
    description=(
        "Вызывается при загрузке приложения. Если ленты в Redis нет, формирует 100 случайных "
        "неповторяющихся карточек; если есть, оставляет её. Возвращает текущую карточку."
    ),
    responses={404: {"description": "Опубликованных периодов нет"}},
)
async def build_feed(
    request: Request, response: Response,
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    feed: FeedService = Depends(get_feed_service),
):
    ident = _ident(request, response, user)
    if not await feed.exists(ident):
        await feed.build(db, ident)
    return await _current_card(db, feed, ident, user)


@router.get(
    "/current",
    response_model=FeedCard,
    summary="Текущая карточка ленты",
    description="Текущая карточка из ленты в Redis; номер number от 1 до 100.",
    responses={404: {"description": "Опубликованных периодов нет"}},
)
async def current_card(
    request: Request, response: Response,
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    feed: FeedService = Depends(get_feed_service),
):
    ident = _ident(request, response, user)
    if not await feed.exists(ident):
        await feed.build(db, ident)
    return await _current_card(db, feed, ident, user)


@router.post(
    "/next",
    response_model=FeedCard,
    summary="Следующая карточка ленты",
    description="Переходит к следующей карточке. После сотой формируется новая сотня случайных карточек.",
    responses={404: {"description": "Опубликованных периодов нет"}},
)
async def next_card(
    request: Request, response: Response,
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
    feed: FeedService = Depends(get_feed_service),
):
    ident = _ident(request, response, user)
    if not await feed.exists(ident):
        await feed.build(db, ident)
    else:
        await feed.advance(db, ident)
    return await _current_card(db, feed, ident, user)
