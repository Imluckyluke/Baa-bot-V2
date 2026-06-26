from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey,
    Integer, Numeric, String, Text, func
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID


def utcnow():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str] = mapped_column(String(128))
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    states: Mapped[list[UserGroupState]] = relationship(back_populates="user")


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String(256))
    # Configurable
    baa_cooldown_sec: Mapped[int] = mapped_column(Integer, default=300)
    grass_cooldown_sec: Mapped[int] = mapped_column(Integer, default=3600)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    states: Mapped[list[UserGroupState]] = relationship(back_populates="group")


class UserGroupState(Base):
    """Per-user per-group state — the main gameplay object."""
    __tablename__ = "user_group_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    group_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("groups.id"))

    # Core economy
    baa_points: Mapped[int] = mapped_column(BigInteger, default=0)
    total_baa_count: Mapped[int] = mapped_column(BigInteger, default=0)

    # Leveling — level up every N baas (see LEVEL_THRESHOLDS in config)
    level: Mapped[int] = mapped_column(Integer, default=1)

    # Timestamps
    last_baa_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_grass_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Farming
    seed_level: Mapped[int] = mapped_column(Integer, default=0)   # 0 = no seed bought

    # Dice game
    dice_wins: Mapped[int] = mapped_column(Integer, default=0)
    dice_losses: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped[User] = relationship(back_populates="states")
    group: Mapped[Group] = relationship(back_populates="states")
    sheep: Mapped[Sheep | None] = relationship(back_populates="owner_state", uselist=False)


# ── Level thresholds (cumulative baa count) ──────────────────────────────────
# Level 1: 0 baas (default)
# Level 2: 30 baas
# Level 3: 70 baas  (30+40)
# Level 4: 120 baas (70+50)
# Level 5: 180 baas (120+60)
# … each step adds 10 more
LEVEL_THRESHOLDS = [0, 30, 70, 120, 180, 250, 330, 420, 520, 630, 750]


def get_level(total_baa: int) -> int:
    level = 1
    for i, threshold in enumerate(LEVEL_THRESHOLDS):
        if total_baa >= threshold:
            level = i + 1
    return min(level, len(LEVEL_THRESHOLDS))


# ── Sheep ─────────────────────────────────────────────────────────────────────
SHEEP_UPGRADES = [
    # (level, name, rate_per_sec, capacity, food_capacity, upgrade_cost)
    (1, "ببعی ساده 🐑",        0.5,  100,  6,     0),
    (2, "ببعی خوشحال 🐑✨",    0.8,  180,  9,   150),
    (3, "ببعی چاق 🐑💪",       1.2,  300, 12,   350),
    (4, "ببعی قوی 🐑⚡",       1.8,  480, 16,   700),
    (5, "ببعی افسانه‌ای 🐑👑",  2.5,  700, 20,  1500),
]

SHEEP_BUY_COST = 100   # level-2 unlock price


class Sheep(Base):
    __tablename__ = "sheep"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ugs_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_group_states.id"), unique=True)
    name: Mapped[str] = mapped_column(String(32), default="ببعی")
    upgrade_level: Mapped[int] = mapped_column(Integer, default=1)

    # Accumulated baa points (offline income)
    pending_baa: Mapped[float] = mapped_column(Float, default=0.0)
    last_tick_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # Food
    food_units: Mapped[float] = mapped_column(Float, default=6.0)

    owner_state: Mapped[UserGroupState] = relationship(back_populates="sheep")

    @property
    def stats(self):
        return SHEEP_UPGRADES[self.upgrade_level - 1]

    @property
    def rate_per_sec(self) -> float:
        return self.stats[2]

    @property
    def capacity(self) -> int:
        return self.stats[3]

    @property
    def food_capacity(self) -> int:
        return self.stats[4]

    @property
    def upgrade_cost(self) -> int:
        if self.upgrade_level >= len(SHEEP_UPGRADES):
            return 0
        return SHEEP_UPGRADES[self.upgrade_level][5]

    @property
    def is_hungry(self) -> bool:
        return self.food_units <= 0

    @property
    def display_name(self) -> str:
        return self.stats[1]


# ── Grass / Seeds ─────────────────────────────────────────────────────────────
SEED_UPGRADES = [
    # (level, name, buy_cost, upgrade_cost, base_yield, yield_variance, quality_chance)
    # quality_chance: probability of double-nutrition grass
    (1, "بذر ساده 🌱",        50,   0,    8, 4, 0.10),
    (2, "بذر بهتر 🌿",         0, 120,   14, 5, 0.20),
    (3, "بذر یونجه 🍀",        0, 280,   22, 6, 0.30),
    (4, "بذر طلایی 🌾",        0, 600,   34, 8, 0.45),
    (5, "بذر افسانه‌ای 🌺",    0,1200,   50,10, 0.60),
]

GRASS_SELL_PRICE_PER_UNIT = 3      # BP per unit
GRASS_QUALITY_SELL_BONUS  = 2      # extra BP per unit if quality
GRASS_FOOD_VALUE          = 1.0    # food units per grass unit
GRASS_QUALITY_FOOD_VALUE  = 2.0    # food units per quality grass unit


class GrassInventory(Base):
    """How much grass a user has in a group."""
    __tablename__ = "grass_inventory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ugs_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_group_states.id"), unique=True)
    normal_grass: Mapped[int] = mapped_column(Integer, default=0)
    quality_grass: Mapped[int] = mapped_column(Integer, default=0)


# ── Dice Game ─────────────────────────────────────────────────────────────────
class DiceGame(Base):
    __tablename__ = "dice_games"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4())[:8])
    group_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("groups.id"))
    creator_ugs_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_group_states.id"))
    bet_amount: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="waiting")  # waiting/rolling/done
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    participants: Mapped[list[DiceParticipant]] = relationship(back_populates="game")


class DiceParticipant(Base):
    __tablename__ = "dice_participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(String(36), ForeignKey("dice_games.id"))
    ugs_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_group_states.id"))
    roll: Mapped[int | None] = mapped_column(Integer)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    game: Mapped[DiceGame] = relationship(back_populates="participants")
