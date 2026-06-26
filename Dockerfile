FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    aiogram==3.13.1 \
    "sqlalchemy[asyncio]==2.0.36" \
    asyncpg==0.30.0 \
    "redis[hiredis]==5.2.1" \
    pydantic-settings==2.6.1 \
    aiohttp

COPY bot/ bot/

CMD ["python", "-m", "bot.main"]
