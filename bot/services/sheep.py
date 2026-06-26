from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from bot.models import Sheep, UserGroupState, SHEEP_UPGRADES, SHEEP_BUY_COST


def tick_sheep(sheep: Sheep) -> float:
    """Calculate and apply offline income. Returns baa earned."""
    if sheep.is_hungry:
        sheep.last_tick_at = datetime.now(timezone.utc)
        return 0.0

    now = datetime.now(timezone.utc)
    elapsed = (now - sheep.last_tick_at).total_seconds()
    earned = elapsed * sheep.rate_per_sec

    space = sheep.capacity - sheep.pending_baa
    if space <= 0:
        sheep.last_tick_at = now
        return 0.0

    actual = min(earned, space)
    sheep.pending_baa += actual
    sheep.last_tick_at = now
    return actual


async def buy_sheep(session: AsyncSession, ugs: UserGroupState) -> dict:
    if ugs.level < 2:
        return {"ok": False, "reason": "level"}
    if ugs.sheep:
        return {"ok": False, "reason": "already_owned"}
    if ugs.baa_points < SHEEP_BUY_COST:
        return {"ok": False, "reason": "no_money", "need": SHEEP_BUY_COST}

    ugs.baa_points -= SHEEP_BUY_COST
    sheep = Sheep(ugs_id=ugs.id, name="ببعی", upgrade_level=1,
                  food_units=6.0, pending_baa=0.0,
                  last_tick_at=datetime.now(timezone.utc))
    session.add(sheep)
    await session.commit()
    await session.refresh(sheep)
    return {"ok": True, "sheep": sheep}


async def collect_sheep(session: AsyncSession, ugs: UserGroupState) -> dict:
    sheep = ugs.sheep
    if not sheep:
        return {"ok": False, "reason": "no_sheep"}

    tick_sheep(sheep)
    amount = int(sheep.pending_baa)
    if amount == 0:
        return {"ok": False, "reason": "empty"}

    sheep.pending_baa -= amount
    ugs.baa_points += amount
    await session.commit()
    return {"ok": True, "amount": amount, "total": ugs.baa_points}


async def feed_sheep(session: AsyncSession, ugs: UserGroupState, grass_units: int, quality: bool = False) -> dict:
    from bot.models import GrassInventory
    sheep = ugs.sheep
    if not sheep:
        return {"ok": False, "reason": "no_sheep"}

    # Get grass
    result = await session.execute(
        select(GrassInventory).where(GrassInventory.ugs_id == ugs.id)
    )
    inv = result.scalar_one_or_none()
    if not inv:
        return {"ok": False, "reason": "no_grass"}

    food_value = 2.0 if quality else 1.0
    if quality:
        if inv.quality_grass < grass_units:
            return {"ok": False, "reason": "not_enough"}
        inv.quality_grass -= grass_units
    else:
        if inv.normal_grass < grass_units:
            return {"ok": False, "reason": "not_enough"}
        inv.normal_grass -= grass_units

    added = grass_units * food_value
    space = sheep.food_capacity - sheep.food_units
    actual = min(added, space)
    sheep.food_units += actual
    await session.commit()
    return {"ok": True, "added": actual, "food_now": sheep.food_units}


async def upgrade_sheep(session: AsyncSession, ugs: UserGroupState) -> dict:
    sheep = ugs.sheep
    if not sheep:
        return {"ok": False, "reason": "no_sheep"}
    if sheep.upgrade_level >= len(SHEEP_UPGRADES):
        return {"ok": False, "reason": "max_level"}

    cost = sheep.upgrade_cost
    if ugs.baa_points < cost:
        return {"ok": False, "reason": "no_money", "need": cost}

    ugs.baa_points -= cost
    sheep.upgrade_level += 1
    await session.commit()
    return {"ok": True, "new_level": sheep.upgrade_level, "stats": sheep.stats}


async def rename_sheep(session: AsyncSession, ugs: UserGroupState, name: str) -> dict:
    sheep = ugs.sheep
    if not sheep:
        return {"ok": False, "reason": "no_sheep"}
    name = name.strip()[:32]
    if not name:
        return {"ok": False, "reason": "empty_name"}
    sheep.name = name
    await session.commit()
    return {"ok": True, "name": name}
