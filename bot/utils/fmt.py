def fmt(n: int | float) -> str:
    """Format number with Persian-style comma."""
    return f"{int(n):,}"


def progress_bar(current: float, maximum: float, length: int = 8) -> str:
    if maximum <= 0:
        return "▱" * length
    filled = int((current / maximum) * length)
    filled = max(0, min(filled, length))
    return "▰" * filled + "▱" * (length - filled)


def food_bar(current: float, maximum: float) -> str:
    pct = current / maximum if maximum > 0 else 0
    if pct > 0.6:
        emoji = "🟢"
    elif pct > 0.3:
        emoji = "🟡"
    elif pct > 0:
        emoji = "🔴"
    else:
        emoji = "⚫"
    bar = progress_bar(current, maximum, 6)
    return f"{emoji} {bar} {current:.1f}/{maximum:.0f}"
