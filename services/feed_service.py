import json

from redis.asyncio import Redis
from sqlalchemy import Integer, all_, bindparam, func, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from models.period import Period
from services.session_service import get_redis

PREFIX = "feed:"


class FeedService:
    """Лента пользователя в Redis: 100 случайных неповторяющихся карточек.

    Ключи (ident: u<id пользователя> или случайный id гостя):
      feed:<ident>:cards  – список из 100 JSON-карточек, у каждой номер number 1..100;
      feed:<ident>:pos    – индекс текущей карточки (с 0);
      feed:<ident>:batch  – номер сформированной сотни;
      feed:<ident>:seen   – id уже показанных карточек (новые сотни их не повторяют).
    """

    def __init__(self, client: Redis):
        self.client = client

    def _key(self, ident: str, name: str) -> str:
        return f"{PREFIX}{ident}:{name}"

    async def exists(self, ident: str) -> bool:
        return bool(await self.client.exists(self._key(ident, "cards")))

    async def _touch(self, ident: str) -> None:
        for name in ("cards", "pos", "batch", "seen"):
            await self.client.expire(self._key(ident, name), settings.FEED_TTL_SECONDS)

    async def build(self, db: AsyncSession, ident: str) -> None:
        """Формирует новую сотню случайных опубликованных периодов, которых ещё не было в этой ленте."""
        seen = [int(x) for x in await self.client.smembers(self._key(ident, "seen"))]
        rows = await self._random_periods(db, seen)
        if len(rows) < settings.FEED_SIZE and seen:
            # опубликованные периоды закончились – начинаем круг заново
            await self.client.delete(self._key(ident, "seen"))
            rows = await self._random_periods(db, [])

        cards = [
            json.dumps(
                {
                    "id": p.id,
                    "title": p.title,
                    "description": p.description,
                    "order_number": p.order_number,
                    "days_count": p.days_count,
                    "video_url": p.video_url,
                    "number": number,
                },
                ensure_ascii=False,
            )
            for number, p in enumerate(rows, start=1)
        ]
        batch = int(await self.client.get(self._key(ident, "batch")) or 0) + 1

        pipe = self.client.pipeline()
        pipe.delete(self._key(ident, "cards"))
        if cards:
            pipe.rpush(self._key(ident, "cards"), *cards)
            pipe.sadd(self._key(ident, "seen"), *[p.id for p in rows])
        pipe.set(self._key(ident, "pos"), 0)
        pipe.set(self._key(ident, "batch"), batch)
        await pipe.execute()
        await self._touch(ident)

    async def _random_periods(self, db: AsyncSession, seen: list[int]):
        stmt = select(Period).where(Period.status == "published")
        if seen:
            stmt = stmt.where(Period.id != all_(bindparam("seen", seen, type_=ARRAY(Integer))))
        stmt = stmt.order_by(func.random()).limit(settings.FEED_SIZE)
        return (await db.execute(stmt)).scalars().all()

    async def state(self, ident: str) -> tuple[dict | None, int, int]:
        """Текущая карточка, размер ленты и номер сотни."""
        pos = int(await self.client.get(self._key(ident, "pos")) or 0)
        raw = await self.client.lindex(self._key(ident, "cards"), pos)
        batch = int(await self.client.get(self._key(ident, "batch")) or 1)
        size = int(await self.client.llen(self._key(ident, "cards")))
        await self._touch(ident)
        return (json.loads(raw) if raw else None), size, batch

    async def advance(self, db: AsyncSession, ident: str) -> None:
        """Переходит к следующей карточке; после сотой формируется новая сотня."""
        size = int(await self.client.llen(self._key(ident, "cards")))
        pos = int(await self.client.get(self._key(ident, "pos")) or 0) + 1
        if pos >= size:
            await self.build(db, ident)
        else:
            await self.client.set(self._key(ident, "pos"), pos)
            await self._touch(ident)


def get_feed_service() -> FeedService:
    return FeedService(get_redis())
