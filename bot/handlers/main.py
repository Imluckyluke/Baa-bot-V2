from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from bot.models import (
    User, Group, UserGroupState, Sheep, GrassInventory,
    SHEEP_UPGRADES, SEED_UPGRADES, LEVEL_THRESHOLDS, get_level
)
from bot.utils.normalizer import match_command
from bot.utils.fmt import fmt, food_bar, progress_bar
from bot.keyboards import (
    main_menu, sheep_menu, grass_menu, dice_bet_options, dice_join
)
from bot.services import baa as baa_svc
from bot.services import sheep as sheep_svc
from bot.services import grass as grass_svc
from bot.services import dice as dice_svc

router = Router()

DICE_FACES = {1: "1️⃣", 2: "2️⃣", 3: "3️⃣", 4: "4️⃣", 5: "5️⃣", 6: "6️⃣"}


# ══════════════════════════════════════════════════════
#  TEXT HANDLER — dispatches all Persian commands
# ══════════════════════════════════════════════════════
@router.message(F.text, F.chat.type.in_({"group", "supergroup"}))
async def text_dispatch(message: Message, session: AsyncSession,
                        user: User, group: Group, ugs: UserGroupState):
    if not ugs:
        return

    cmd = match_command(message.text or "")
    if not cmd:
        return

    if cmd == "baa":
        await handle_baa(message, session, user, group, ugs)
    elif cmd == "profile":
        await send_profile(message, session, ugs, user)
    elif cmd == "sheep_menu":
        await send_sheep_menu(message, ugs)
    elif cmd == "grass_menu":
        await send_grass_menu(message, session, ugs)
    elif cmd == "leaderboard":
        await send_leaderboard(message, session, group)
    elif cmd == "dice_new":
        await send_dice_menu(message, ugs)
    elif cmd == "help":
        await send_help(message, ugs)


# ══════════════════════════════════════════════════════
#  BAA BAA
# ══════════════════════════════════════════════════════
async def handle_baa(message: Message, session: AsyncSession,
                     user: User, group: Group, ugs: UserGroupState):
    result = await baa_svc.process_baa(session, ugs, group)

    if not result["ok"]:
        m = result["remaining_min"]
        s = result["remaining_sec"]
        await message.reply(
            f"⏳ صبر کن!\n"
            f"هنوز {m} دقیقه و {s} ثانیه تا بع بع بعدیت مونده 🐑"
        )
        return

    amount = result["amount"]
    total  = result["total"]
    count  = result["baa_count"]

    if result["is_jackpot"]:
        text = (
            f"🎉 **جکپات!**\n"
            f"🐑 {user.first_name} **{fmt(amount)} بع** برنده شد!\n"
            f"💰 موجودی: {fmt(total)} بع"
        )
    else:
        text = (
            f"🐑 بع بع!\n"
            f"✅ {fmt(amount)} بع گرفتی\n"
            f"💰 موجودی: {fmt(total)} بع | تعداد: {count}"
        )

    if result["leveled_up"]:
        text += f"\n\n🎊 **لول آپ!** به سطح {result['new_level']} رسیدی!"
        if result["new_level"] == 2:
            text += "\n🔓 ببعی و مزرعه باز شد! از منو استفاده کن."

    await message.reply(text, parse_mode="Markdown")


# ══════════════════════════════════════════════════════
#  PROFILE
# ══════════════════════════════════════════════════════
async def send_profile(message: Message, session: AsyncSession,
                       ugs: UserGroupState, user: User):
    next_threshold = LEVEL_THRESHOLDS[ugs.level] if ugs.level < len(LEVEL_THRESHOLDS) else None
    prev_threshold = LEVEL_THRESHOLDS[ugs.level - 1] if ugs.level > 1 else 0

    if next_threshold:
        progress = ugs.total_baa_count - prev_threshold
        needed   = next_threshold - prev_threshold
        bar = progress_bar(progress, needed)
        lvl_line = f"📊 {bar} {progress}/{needed}"
    else:
        lvl_line = "🏆 سطح ماکسیمم!"

    sheep = ugs.sheep
    sheep_line = ""
    if sheep:
        sheep_svc.tick_sheep(sheep)
        sheep_line = (
            f"\n🐑 **{sheep.name}** (سطح {sheep.upgrade_level})\n"
            f"   📦 ذخیره: {fmt(sheep.pending_baa)}/{sheep.capacity} بع\n"
            f"   🍽 غذا: {food_bar(sheep.food_units, sheep.food_capacity)}"
        )

    text = (
        f"👤 **{user.first_name}**\n"
        f"⭐ سطح: {ugs.level}\n"
        f"{lvl_line}\n"
        f"💰 بع پوینت: {fmt(ugs.baa_points)}\n"
        f"🐾 تعداد بع: {fmt(ugs.total_baa_count)}"
        f"{sheep_line}"
    )
    await message.reply(text, parse_mode="Markdown",
                        reply_markup=main_menu(ugs.level))


# ══════════════════════════════════════════════════════
#  SHEEP MENU
# ══════════════════════════════════════════════════════
async def send_sheep_menu(message: Message, ugs: UserGroupState):
    sheep = ugs.sheep
    can_buy = ugs.level >= 2 and not sheep

    if sheep:
        sheep_svc.tick_sheep(sheep)
        stats = sheep.stats
        text = (
            f"🐑 **{sheep.name}**\n"
            f"⭐ سطح: {sheep.upgrade_level} — {stats[1]}\n"
            f"📦 ذخیره: {fmt(sheep.pending_baa)}/{sheep.capacity} بع\n"
            f"⚡ تولید: {sheep.rate_per_sec}/ثانیه\n"
            f"🍽 غذا: {food_bar(sheep.food_units, sheep.food_capacity)}"
        )
        if sheep.upgrade_level < len(SHEEP_UPGRADES):
            text += f"\n💸 ارتقا: {fmt(sheep.upgrade_cost)} بع"
    elif can_buy:
        text = "🐑 هنوز ببعی نداری!\nبرای خرید ۱۰۰ بع لازمه."
    else:
        text = "🔒 ببعی در سطح ۲ باز میشه!\nبع بع کن و لول بگیر 💪"

    await message.reply(text, parse_mode="Markdown",
                        reply_markup=sheep_menu(bool(sheep), can_buy))


# ══════════════════════════════════════════════════════
#  GRASS MENU
# ══════════════════════════════════════════════════════
async def send_grass_menu(message: Message, session: AsyncSession, ugs: UserGroupState):
    if ugs.level < 2:
        await message.reply("🔒 مزرعه در سطح ۲ باز میشه!")
        return

    result = await session.execute(
        select(GrassInventory).where(GrassInventory.ugs_id == ugs.id)
    )
    inv = result.scalar_one_or_none()
    has_grass = inv and (inv.normal_grass > 0 or inv.quality_grass > 0)

    if ugs.seed_level > 0:
        seed = SEED_UPGRADES[ugs.seed_level - 1]
        seed_line = f"🌱 بذر: {seed[1]}"
        if inv:
            seed_line += f"\n📦 انبار: {inv.normal_grass} عادی | {inv.quality_grass} ⭐ کیفیت"
        if ugs.seed_level < len(SEED_UPGRADES):
            next_seed = SEED_UPGRADES[ugs.seed_level]
            seed_line += f"\n⬆️ ارتقا به {next_seed[1]}: {fmt(next_seed[3])} بع"
    else:
        seed_line = "🌱 هنوز بذر نداری!\nبذر ساده: ۵۰ بع"

    await message.reply(
        f"🌾 **مزرعه**\n{seed_line}",
        parse_mode="Markdown",
        reply_markup=grass_menu(ugs.seed_level, has_grass)
    )


# ══════════════════════════════════════════════════════
#  LEADERBOARD
# ══════════════════════════════════════════════════════
async def send_leaderboard(message: Message, session: AsyncSession, group: Group):
    result = await session.execute(
        select(UserGroupState, User)
        .join(User, UserGroupState.user_id == User.id)
        .where(UserGroupState.group_id == group.id)
        .order_by(UserGroupState.baa_points.desc())
        .limit(10)
    )
    rows = result.all()

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, (ugs, u) in enumerate(rows):
        medal = medals[i] if i < 3 else f"{i+1}."
        lines.append(f"{medal} {u.first_name} — {fmt(ugs.baa_points)} بع (Lv{ugs.level})")

    text = "🏆 **رتبه‌بندی گروه**\n\n" + "\n".join(lines) if lines else "هنوز کسی بع بع نکرده!"
    await message.reply(text, parse_mode="Markdown")


# ══════════════════════════════════════════════════════
#  DICE MENU
# ══════════════════════════════════════════════════════
async def send_dice_menu(message: Message, ugs: UserGroupState):
    text = (
        "🎲 **تاس بازی**\n\n"
        "۲ تا ۴ نفره بازی کنید\n"
        "بالاترین تاس برنده میشه!\n\n"
        "شرط رو انتخاب کن:"
    )
    await message.reply(text, parse_mode="Markdown",
                        reply_markup=dice_bet_options(""))


# ══════════════════════════════════════════════════════
#  HELP
# ══════════════════════════════════════════════════════
async def send_help(message: Message, ugs: UserGroupState):
    text = (
        "🐑 **راهنمای بازی**\n\n"
        "**دستورات:**\n"
        "• بع بع / مع مع → جمع‌آوری بع پوینت\n"
        "• پروفایل → نمایه کاربری\n"
        "• ببعی / گوسفندم → منوی ببعی\n"
        "• علف / مزرعه → منوی کشاورزی\n"
        "• رتبه بندی → لیدربورد\n"
        "• تاس / قمار → بازی تاس\n\n"
        "**سطح‌بندی:**\n"
        "• سطح ۱: بع بع کن و پوینت جمع کن\n"
        "• سطح ۲ (۳۰ بع): ببعی و مزرعه\n"
        "• سطح‌های بالاتر: امکانات بیشتر!"
    )
    await message.reply(text, parse_mode="Markdown",
                        reply_markup=main_menu(ugs.level))


# ══════════════════════════════════════════════════════
#  CALLBACK HANDLERS
# ══════════════════════════════════════════════════════
@router.callback_query(F.chat.type.in_({"group", "supergroup"}))
async def callback_dispatch(cb: CallbackQuery, session: AsyncSession,
                             user: User, group: Group, ugs: UserGroupState):
    data = cb.data or ""
    await cb.answer()

    # ── Navigation ─────────────────────────────────
    if data == "main_menu":
        await cb.message.edit_text(
            f"🐑 منوی اصلی — {user.first_name}",
            reply_markup=main_menu(ugs.level)
        )

    elif data == "profile":
        await send_profile(cb.message, session, ugs, user)

    elif data == "leaderboard":
        await send_leaderboard(cb.message, session, group)

    elif data == "sheep_menu":
        await send_sheep_menu(cb.message, ugs)

    elif data == "grass_menu":
        await send_grass_menu(cb.message, session, ugs)

    # ── Sheep actions ───────────────────────────────
    elif data == "sheep_buy":
        res = await sheep_svc.buy_sheep(session, ugs)
        if res["ok"]:
            await cb.message.edit_text(
                "🎉 **ببعی خریدی!**\nحالا میتونی اسمش بذاری — اسم ببعیت رو بنویس:",
                parse_mode="Markdown"
            )
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری! نیاز: {fmt(res['need'])} بع")
        elif res["reason"] == "level":
            await cb.message.answer("🔒 سطح ۲ لازمه!")

    elif data == "sheep_collect":
        res = await sheep_svc.collect_sheep(session, ugs)
        if res["ok"]:
            await cb.message.answer(
                f"📦 **{fmt(res['amount'])} بع** از ببعیت برداشتی!\n"
                f"💰 موجودی: {fmt(res['total'])} بع",
                parse_mode="Markdown"
            )
        else:
            await cb.message.answer("📭 ببعیت هنوز بعی جمع نکرده!")

    elif data == "sheep_upgrade":
        res = await sheep_svc.upgrade_sheep(session, ugs)
        if res["ok"]:
            await cb.message.answer(
                f"⬆️ **ببعی ارتقا پیدا کرد!**\n"
                f"🐑 سطح {res['new_level']}: {res['stats'][1]}",
                parse_mode="Markdown"
            )
            await send_sheep_menu(cb.message, ugs)
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری! نیاز: {fmt(res['need'])} بع")
        elif res["reason"] == "max_level":
            await cb.message.answer("🏆 ببعیت به ماکسیمم سطح رسیده!")

    elif data == "sheep_rename":
        await cb.message.answer("✏️ اسم جدید ببعیت رو بنویس:")

    elif data == "sheep_feed":
        # Show feed options
        result = await session.execute(
            select(GrassInventory).where(GrassInventory.ugs_id == ugs.id)
        )
        inv = result.scalar_one_or_none()
        if not inv or (inv.normal_grass == 0 and inv.quality_grass == 0):
            await cb.message.answer("🌾 علف نداری! اول از مزرعه علف برداشت کن.")
        else:
            from bot.keyboards import kb
            await cb.message.answer(
                f"🍽 چی بدی به ببعی؟\n"
                f"🌱 علف عادی: {inv.normal_grass} تا (۱ واحد غذا)\n"
                f"⭐ علف کیفی: {inv.quality_grass} تا (۲ واحد غذا)",
                reply_markup=kb(
                    [("🌱 بده علف عادی", "grass_feed_sheep:normal"),
                     ("⭐ بده علف کیفی", "grass_feed_sheep:quality")],
                    [("🔙 بازگشت", "sheep_menu")]
                )
            )

    # ── Grass actions ───────────────────────────────
    elif data == "grass_buy_seed":
        res = await grass_svc.buy_seed(session, ugs)
        if res["ok"]:
            await cb.message.answer("🌱 بذر خریدی! حالا میتونی علف برداشت کنی.")
            await send_grass_menu(cb.message, session, ugs)
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری! نیاز: ۵۰ بع")

    elif data == "grass_harvest":
        res = await grass_svc.harvest_grass(session, ugs, group)
        if res["ok"]:
            text = f"🌾 **برداشت علف!**\n"
            if res["normal"] > 0:
                text += f"🌱 علف عادی: {res['normal']}\n"
            if res["quality"] > 0:
                text += f"⭐ علف کیفی: {res['quality']}\n"
            text += f"\n📦 انبار: {res['total_normal']} عادی | {res['total_quality']} کیفی"
            await cb.message.answer(text, parse_mode="Markdown")
        elif res.get("cooldown"):
            await cb.message.answer(
                f"⏳ {res['remaining_min']} دقیقه و {res['remaining_sec']} ثانیه تا برداشت بعدی"
            )

    elif data == "grass_sell":
        res = await grass_svc.sell_grass(session, ugs)
        if res["ok"]:
            await cb.message.answer(
                f"💰 **{fmt(res['earned'])} بع** از فروش علف گرفتی!\n"
                f"موجودی: {fmt(res['total'])} بع",
                parse_mode="Markdown"
            )
        else:
            await cb.message.answer("📭 انبار علفت خالیه!")

    elif data == "grass_upgrade_seed":
        res = await grass_svc.upgrade_seed(session, ugs)
        if res["ok"]:
            seed = SEED_UPGRADES[res["new_level"] - 1]
            await cb.message.answer(f"⬆️ بذر ارتقا پیدا کرد!\n🌱 {seed[1]}")
            await send_grass_menu(cb.message, session, ugs)
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری! نیاز: {fmt(res['need'])} بع")
        elif res["reason"] == "max_level":
            await cb.message.answer("🏆 بذرت به ماکسیمم رسیده!")

    elif data.startswith("grass_feed_sheep:"):
        quality = data.endswith(":quality")
        res = await sheep_svc.feed_sheep(session, ugs, 1, quality)
        if res["ok"]:
            sheep = ugs.sheep
            await cb.message.answer(
                f"🍽 ببعی غذا خورد!\n"
                f"🍽 غذا: {food_bar(res['food_now'], sheep.food_capacity if sheep else 6)}",
                parse_mode="Markdown"
            )
        elif res["reason"] == "not_enough":
            await cb.message.answer("❌ علف کافی نداری!")

    # ── Dice ───────────────────────────────────────
    elif data.startswith("dice_create:"):
        bet = int(data.split(":")[1])
        res = await dice_svc.create_game(session, ugs, bet)
        if res["ok"]:
            game = res["game"]
            await cb.message.answer(
                f"🎲 **بازی تاس**\n"
                f"💰 شرط: {fmt(bet)} بع\n"
                f"👥 بازیکنان: ۱/۴\n\n"
                f"بقیه بنویسن **تاس** و از دکمه پیوستن استفاده کنن!",
                parse_mode="Markdown",
                reply_markup=dice_join(game.id)
            )
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری! نیاز: {fmt(bet)} بع")

    elif data.startswith("dice_join:"):
        game_id = data.split(":")[1]
        res = await dice_svc.join_game(session, ugs, game_id)
        if res["ok"]:
            await cb.message.answer(f"✅ {user.first_name} پیوست! ({res['player_count']}/4)")
        elif res["reason"] == "no_money":
            await cb.message.answer(f"❌ بع کافی نداری!")
        elif res["reason"] == "already_joined":
            await cb.message.answer("❌ قبلاً پیوستی!")
        elif res["reason"] == "full":
            await cb.message.answer("❌ بازی پر شده!")

    elif data.startswith("dice_start:"):
        game_id = data.split(":")[1]
        res = await dice_svc.start_game(session, ugs, game_id)
        if res["ok"]:
            lines = []
            for p in res["participants"]:
                p_result = await session.execute(
                    select(UserGroupState, User)
                    .join(User, UserGroupState.user_id == User.id)
                    .where(UserGroupState.id == p.ugs_id)
                )
                row = p_result.first()
                if row:
                    _, u = row
                    face = DICE_FACES.get(p.roll, str(p.roll))
                    lines.append(f"{u.first_name}: {face}")

            if res["is_tie"]:
                result_text = "🤝 **مساوی!** پول همه برگشت."
            else:
                winner_id = res["winners"][0]
                w_result = await session.execute(
                    select(User).join(UserGroupState, UserGroupState.user_id == User.id)
                    .where(UserGroupState.id == winner_id)
                )
                winner_user = w_result.scalar_one_or_none()
                winner_name = winner_user.first_name if winner_user else "؟"
                result_text = f"🏆 **{winner_name}** برنده شد! +{fmt(res['prize_each'])} بع"

            text = "🎲 **نتیجه تاس:**\n" + "\n".join(lines) + f"\n\n{result_text}"
            await cb.message.edit_text(text, parse_mode="Markdown")
        elif res["reason"] == "not_creator":
            await cb.message.answer("❌ فقط سازنده بازی میتونه شروع کنه!")
        elif res["reason"] == "not_enough_players":
            await cb.message.answer("❌ حداقل ۲ نفر لازمه!")

    elif data.startswith("dice_cancel:"):
        game_id = data.split(":")[1]
        res = await dice_svc.cancel_game(session, ugs, game_id)
        if res["ok"]:
            await cb.message.edit_text("❌ بازی لغو شد. پول‌ها برگشت.")
        else:
            await cb.message.answer("❌ نمیتونی لغو کنی!")
