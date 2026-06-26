from typing import Any, Awaitable, Callable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
import redis.asyncio as aioredis

from bot.db import AsyncSessionFactory
from bot.models import User, Group, UserGroupState, Sheep, GrassInventory
from bot.services.sheep import tick_sheep


class DbMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict], Awaitable[Any]],
        event: TelegramObject,
        data: dict,
    ) -> Any:
        async with AsyncSessionFactory() as session:
            data["session"] = session

            tg_user = data.get("event_from_user")
            chat = None

            if isinstance(event, Message):
                chat = event.chat
            elif isinstance(event, CallbackQuery) and event.message:
                chat = event.message.chat

            if tg_user and chat and chat.type in ("group", "supergroup"):
                # Upsert user
                user = await session.get(User, tg_user.id)
                if not user:
                    user = User(
                        id=tg_user.id,
                        username=tg_user.username,
                        first_name=tg_user.first_name or "کاربر",
                    )
                    session.add(user)
                else:
                    user.username = tg_user.username
                    user.first_name = tg_user.first_name or user.first_name
                await session.flush()

                # Upsert group
                group = await session.get(Group, chat.id)
                if not group:
                    group = Group(id=chat.id, title=chat.title or "گروه")
                    session.add(group)
                await session.flush()

                # Upsert UGS
                result = await session.execute(
                    select(UserGroupState)
                    .options(
                        selectinload(UserGroupState.sheep),
                    )
                    .where(
                        UserGroupState.user_id == tg_user.id,
                        UserGroupState.group_id == chat.id,
                    )
                )
                ugs = result.scalar_one_or_none()
                if not ugs:
                    ugs = UserGroupState(user_id=tg_user.id, group_id=chat.id)
                    session.add(ugs)
                    await session.flush()

                # Tick sheep offline income
                if ugs.sheep:
                    tick_sheep(ugs.sheep)

                await session.commit()
                data["user"] = user
                data["group"] = group
                data["ugs"] = ugs
            else:
                data["user"] = None
                data["group"] = None
                data["ugs"] = None

            return await handler(event, data)
