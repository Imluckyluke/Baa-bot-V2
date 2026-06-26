import re
import unicodedata

# Arabic/Persian diacritics to strip
_DIACRITICS = re.compile(r'[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E4\u06E7\u06E8\u06EA-\u06ED]')
# Zero-width chars
_ZW = re.compile(r'[\u200c\u200d\u200e\u200f\uFEFF]')
# Multiple spaces
_SPACES = re.compile(r'\s+')


def normalize(text: str) -> str:
    """Normalize Persian/Arabic text for command matching."""
    text = text.strip()
    # Remove diacritics
    text = _DIACRITICS.sub('', text)
    # Remove zero-width chars
    text = _ZW.sub('', text)
    # Arabic chars → Persian
    text = text.replace('ي', 'ی').replace('ك', 'ک')
    # Collapse whitespace
    text = _SPACES.sub(' ', text)
    return text.lower()


# ── Command patterns ──────────────────────────────────────────────────────────
BAA_PATTERN = re.compile(
    r'^(ب+ع+(\s*ب+ع+)*|م+ع+(\s*م+ع+)*|b+a+a+)$',
    re.IGNORECASE
)

SHEEP_PATTERNS = {
    'profile':     re.compile(r'^(پروفایل|پروفم|نمایه|حساب\s*من|اکانتم)$'),
    'sheep_menu':  re.compile(r'^(ببعی|ببعی\s*م|ببعی\s*هام|گوسفند|گوسفندم|گوسفندام)$'),
    'grass_menu':  re.compile(r'^(علف|چمن|چمن\s*ببعی|علف\s*ببعی|مزرعه|کشاورزی)$'),
    'leaderboard': re.compile(r'^(لیدربورد|رتبه\s*بندی|لیدر|جدول|برترین\s*ها)$'),
    'dice_new':    re.compile(r'^(تاس|قمار|تاس\s*بازی|بازی\s*تاس|تاس\s*بع)$'),
    'help':        re.compile(r'^(راهنما|کمک|help|منو|منو\s*اصلی)$'),
}


def match_command(text: str) -> str | None:
    """Return command name or None."""
    n = normalize(text)

    if BAA_PATTERN.match(n):
        return 'baa'

    for cmd, pattern in SHEEP_PATTERNS.items():
        if pattern.match(n):
            return cmd

    return None
