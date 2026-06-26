import random
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from bot.models import UserGroupState, User, Group, get_level, LEVEL_THRESHOLDS


# Reward table per level: list of (weight, amount)
LEVEL_REWARDS = {
    1: [(80, 5),  (15, 8),  (4, 10),  (1, 15)],
    2: [(80, 10), (15, 15), (4, 20),  (1, 30)],
    3: [(80, 15), (15, 22), (4, 30),  (1, 50)],
    4: [(80, 20), (15, 30), (4, 45),  (1, 75)],
    5: [(75, 25), (18, 38), (5, 60),  (2, 100)],
}

def _get_rewards(level: int):
    return LEVEL_REWARDS.get(level, LEVEL_REWARDS[max(LEVEL_REWARDS.keys())])

def roll_reward(level: int) -> tuple[int, bool]:
    """Return (amount, is_jackpot)."""
    rewards = _get_rewards(level)
    weights = [r[0] for r in rewards]
    amounts = [r[1] for r in rewards]
    amount = random.choices(amounts, weights=weights, k=1)[0]
    is_jackpot = (amount == amounts[-1])
    return amount, is_jackpot


async def process_baa(
    session: AsyncSession,
    ugs: UserGroupState,
    group: Group,
) -> dict:
    now = datetime.now(timezone.utc)

    # Cooldown check
    if ugs.last_baa_at:
        elapsed = (now - ugs.last_baa_at).total_seconds()
        remaining = group.baa_cooldown_sec - elapsed
        if remaining > 0:
            mins = int(remaining // 60)
            secs = int(remaining % 60)
            return {"ok": False, "cooldown": True, "remaining_min": mins, "remaining_sec": secs}

    # Roll reward
    amount, is_jackpot = roll_reward(ugs.level)

    ugs.baa_points += amount
    ugs.total_baa_count += 1
    ugs.last_baa_at = now

    # Level up check
    new_level = get_level(ugs.total_baa_count)
    leveled_up = new_level > ugs.level
    old_level = ugs.level
    if leveled_up:
        ugs.level = new_level

    await session.commit()

    return {
        "ok": True,
        "amount": amount,
        "is_jackpot": is_jackpot,
        "total": ugs.baa_points,
        "baa_count": ugs.total_baa_count,
        "level": ugs.level,
        "leveled_up": leveled_up,
        "old_level": old_level,
        "new_level": new_level,
    }
