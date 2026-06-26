from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as Btn


def kb(*rows: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    """Build inline keyboard. Each row is list of (text, callback_data)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[Btn(text=t, callback_data=d) for t, d in row] for row in rows]
    )


# ── Main menu ─────────────────────────────────────────────────────────────────
def main_menu(level: int) -> InlineKeyboardMarkup:
    rows = [[("🐑 پروفایل", "profile"), ("🏆 رتبه‌بندی", "leaderboard")]]
    if level >= 2:
        rows.append([("🐑 ببعی من", "sheep_menu"), ("🌱 مزرعه", "grass_menu")])
    rows.append([("🎲 تاس بازی", "dice_new")])
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d) for t, d in row] for row in rows])


# ── Sheep menu ────────────────────────────────────────────────────────────────
def sheep_menu(has_sheep: bool, can_buy: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_sheep:
        rows.append([("📦 برداشت بع‌ها", "sheep_collect"), ("🍽 غذا بده", "sheep_feed")])
        rows.append([("⬆️ ارتقا ببعی", "sheep_upgrade"), ("✏️ تغییر نام", "sheep_rename")])
    elif can_buy:
        rows.append([("🛒 خرید ببعی (۱۰۰ بع)", "sheep_buy")])
    rows.append([("🔙 بازگشت", "main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d) for t, d in row] for row in rows])


# ── Grass menu ────────────────────────────────────────────────────────────────
def grass_menu(seed_level: int, has_grass: bool) -> InlineKeyboardMarkup:
    rows = []
    if seed_level == 0:
        rows.append([("🌱 خرید بذر (۵۰ بع)", "grass_buy_seed")])
    else:
        rows.append([("🌾 درو علف", "grass_harvest")])
        if has_grass:
            rows.append([("🐑 غذای ببعی", "grass_feed_sheep"), ("💰 فروش علف", "grass_sell")])
        rows.append([("⬆️ ارتقا بذر", "grass_upgrade_seed")])
    rows.append([("🔙 بازگشت", "main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d) for t, d in row] for row in rows])


# ── Dice game ─────────────────────────────────────────────────────────────────
def dice_join(game_id: str) -> InlineKeyboardMarkup:
    return kb(
        [("✅ پیوستن", f"dice_join:{game_id}"), ("🎲 شروع بازی", f"dice_start:{game_id}")],
        [("❌ لغو", f"dice_cancel:{game_id}")]
    )


def dice_bet_options(game_id: str) -> InlineKeyboardMarkup:
    return kb(
        [("۱۰ بع", f"dice_create:10"), ("۵۰ بع", f"dice_create:50"), ("۱۰۰ بع", f"dice_create:100")],
        [("۲۵۰ بع", f"dice_create:250"), ("۵۰۰ بع", f"dice_create:500")],
        [("🔙 بازگشت", "main_menu")]
    )
