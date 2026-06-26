import random
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.models import DiceGame, DiceParticipant, UserGroupState


MIN_PLAYERS = 2
MAX_PLAYERS = 4


async def create_game(session: AsyncSession, ugs: UserGroupState, bet: int) -> dict:
    if ugs.baa_points < bet:
        return {"ok": False, "reason": "no_money", "need": bet}

    game = DiceGame(
        group_id=ugs.group_id,
        creator_ugs_id=ugs.id,
        bet_amount=bet,
        status="waiting",
    )
    session.add(game)
    await session.flush()

    participant = DiceParticipant(game_id=game.id, ugs_id=ugs.id)
    session.add(participant)

    ugs.baa_points -= bet
    await session.commit()
    await session.refresh(game)
    return {"ok": True, "game": game}


async def join_game(session: AsyncSession, ugs: UserGroupState, game_id: str) -> dict:
    result = await session.execute(
        select(DiceGame)
        .options(selectinload(DiceGame.participants))
        .where(DiceGame.id == game_id)
    )
    game = result.scalar_one_or_none()
    if not game:
        return {"ok": False, "reason": "not_found"}
    if game.status != "waiting":
        return {"ok": False, "reason": "already_started"}
    if len(game.participants) >= MAX_PLAYERS:
        return {"ok": False, "reason": "full"}

    # Check already joined
    for p in game.participants:
        if p.ugs_id == ugs.id:
            return {"ok": False, "reason": "already_joined"}

    if ugs.baa_points < game.bet_amount:
        return {"ok": False, "reason": "no_money", "need": game.bet_amount}

    participant = DiceParticipant(game_id=game.id, ugs_id=ugs.id)
    session.add(participant)
    ugs.baa_points -= game.bet_amount
    await session.commit()
    return {"ok": True, "player_count": len(game.participants) + 1}


async def start_game(session: AsyncSession, ugs: UserGroupState, game_id: str) -> dict:
    result = await session.execute(
        select(DiceGame)
        .options(selectinload(DiceGame.participants))
        .where(DiceGame.id == game_id)
    )
    game = result.scalar_one_or_none()
    if not game:
        return {"ok": False, "reason": "not_found"}
    if game.creator_ugs_id != ugs.id:
        return {"ok": False, "reason": "not_creator"}
    if game.status != "waiting":
        return {"ok": False, "reason": "already_started"}
    if len(game.participants) < MIN_PLAYERS:
        return {"ok": False, "reason": "not_enough_players", "need": MIN_PLAYERS}

    # Roll dice for everyone
    rolls = {}
    for p in game.participants:
        roll = random.randint(1, 6)
        p.roll = roll
        rolls[p.ugs_id] = roll

    game.status = "done"

    # Find winner (highest roll; tie = all lose)
    max_roll = max(rolls.values())
    winners = [ugs_id for ugs_id, roll in rolls.items() if roll == max_roll]

    pot = game.bet_amount * len(game.participants)
    prize_each = pot // len(winners)

    # Pay winners
    if len(winners) == 1:
        result2 = await session.execute(
            select(UserGroupState).where(UserGroupState.id == winners[0])
        )
        winner_ugs = result2.scalar_one()
        winner_ugs.baa_points += prize_each
        winner_ugs.dice_wins += 1

    # Update losers stats
    for p in game.participants:
        if p.ugs_id not in winners:
            result3 = await session.execute(
                select(UserGroupState).where(UserGroupState.id == p.ugs_id)
            )
            loser = result3.scalar_one_or_none()
            if loser:
                loser.dice_losses += 1

    await session.commit()

    return {
        "ok": True,
        "rolls": rolls,
        "winners": winners,
        "prize_each": prize_each,
        "pot": pot,
        "is_tie": len(winners) > 1,
        "participants": game.participants,
    }


async def cancel_game(session: AsyncSession, ugs: UserGroupState, game_id: str) -> dict:
    result = await session.execute(
        select(DiceGame)
        .options(selectinload(DiceGame.participants))
        .where(DiceGame.id == game_id)
    )
    game = result.scalar_one_or_none()
    if not game:
        return {"ok": False, "reason": "not_found"}
    if game.creator_ugs_id != ugs.id:
        return {"ok": False, "reason": "not_creator"}
    if game.status != "waiting":
        return {"ok": False, "reason": "already_started"}

    # Refund all
    for p in game.participants:
        result2 = await session.execute(
            select(UserGroupState).where(UserGroupState.id == p.ugs_id)
        )
        player = result2.scalar_one_or_none()
        if player:
            player.baa_points += game.bet_amount

    game.status = "cancelled"
    await session.commit()
    return {"ok": True}
