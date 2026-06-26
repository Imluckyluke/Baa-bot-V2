import random
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from bot.models import (
    UserGroupState, Group, GrassInventory,
    SEED_UPGRADES, GRASS_SELL_PRICE_PER_UNIT, GRASS_QUALITY_SELL_BONUS
)


async def _get_or_create_inv(session: AsyncSession, ugs_id: int) -> GrassInventory:
    result = await session.execute(select(GrassInventory).where(GrassInventory.ugs_id == ugs_id))
    inv = result.scalar_one_or_none()
    if not inv:
        inv = GrassInventory(ugs_id=ugs_id)
        session.add(inv)
        await session.flush()
    return inv


async def buy_seed(session: AsyncSession, ugs: UserGroupState) -> dict:
    if ugs.level < 2:
        return {"ok": False, "reason": "level"}
    if ugs.seed_level > 0:
        return {"ok": False, "reason": "already_owned"}

    cost = SEED_UPGRADES[0][2]
    if ugs.baa_points < cost:
        return {"ok": False, "reason": "no_money", "need": cost}

    ugs.baa_points -= cost
    ugs.seed_level = 1
    await session.commit()
    return {"ok": True}


async def upgrade_seed(session: AsyncSession, ugs: UserGroupState) -> dict:
    if ugs.seed_level == 0:
        return {"ok": False, "reason": "no_seed"}
    if ugs.seed_level >= len(SEED_UPGRADES):
        return {"ok": False, "reason": "max_level"}

    cost = SEED_UPGRADES[ugs.seed_level][3]  # upgrade_cost of next level
    if ugs.baa_points < cost:
        return {"ok": False, "reason": "no_money", "need": cost}

    ugs.baa_points -= cost
    ugs.seed_level += 1
    await session.commit()
    return {"ok": True, "new_level": ugs.seed_level}


async def harvest_grass(session: AsyncSession, ugs: UserGroupState, group: Group) -> dict:
    if ugs.seed_level == 0:
        return {"ok": False, "reason": "no_seed"}

    now = datetime.now(timezone.utc)
    if ugs.last_grass_at:
        elapsed = (now - ugs.last_grass_at).total_seconds()
        remaining = group.grass_cooldown_sec - elapsed
        if remaining > 0:
            mins = int(remaining // 60)
            secs = int(remaining % 60)
            return {"ok": False, "cooldown": True, "remaining_min": mins, "remaining_sec": secs}

    seed = SEED_UPGRADES[ugs.seed_level - 1]
    base_yield = seed[4]
    variance   = seed[5]
    quality_chance = seed[6]

    normal_yield  = base_yield + random.randint(0, variance)
    quality_yield = 0
    for _ in range(normal_yield):
        if random.random() < quality_chance:
            quality_yield += 1

    normal_yield -= quality_yield

    inv = await _get_or_create_inv(session, ugs.id)
    inv.normal_grass  += normal_yield
    inv.quality_grass += quality_yield
    ugs.last_grass_at  = now
    await session.commit()

    return {
        "ok": True,
        "normal": normal_yield,
        "quality": quality_yield,
        "total_normal": inv.normal_grass,
        "total_quality": inv.quality_grass,
    }


async def sell_grass(session: AsyncSession, ugs: UserGroupState) -> dict:
    inv = await _get_or_create_inv(session, ugs.id)
    if inv.normal_grass == 0 and inv.quality_grass == 0:
        return {"ok": False, "reason": "no_grass"}

    earned = (inv.normal_grass * GRASS_SELL_PRICE_PER_UNIT +
              inv.quality_grass * (GRASS_SELL_PRICE_PER_UNIT + GRASS_QUALITY_SELL_BONUS))

    inv.normal_grass  = 0
    inv.quality_grass = 0
    ugs.baa_points   += earned
    await session.commit()
    return {"ok": True, "earned": earned, "total": ugs.baa_points}
