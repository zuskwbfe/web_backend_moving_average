import argparse
import asyncio

from sqlalchemy import text

from db.session import engine

SQL = text(
    """
    INSERT INTO periods (title, description, status, image_url, video_url,
                         order_number, days_count, published_at, creator_id)
    SELECT 'Период №' || g,
           'Автоматически созданный период номер ' || g,
           'published',
           :image,
           :video,
           :start + g,
           1 + floor(random() * 366)::int,
           now(),
           :creator
    FROM generate_series(1, :count) AS g
    """
)


async def main(count: int, image: str, video: str) -> None:
    async with engine.begin() as conn:
        creator = (await conn.execute(text("SELECT id FROM users ORDER BY id LIMIT 1"))).scalar()
        if creator is None:
            raise SystemExit("В таблице users нет пользователей: сначала зарегистрируйтесь.")
        start = (await conn.execute(text("SELECT COALESCE(MAX(order_number), 0) FROM periods"))).scalar()
        await conn.execute(SQL, {"count": count, "image": image, "video": video, "creator": creator, "start": start})
        await conn.execute(text("ANALYZE periods"))
        total = (await conn.execute(text("SELECT count(*) FROM periods"))).scalar()
    await engine.dispose()
    print(f"Добавлено {count}, всего периодов в таблице: {total}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=100_000)
    parser.add_argument("--image", default="seed.jpg")
    parser.add_argument("--video", default="seed.mp4")
    args = parser.parse_args()
    asyncio.run(main(args.count, args.image, args.video))
