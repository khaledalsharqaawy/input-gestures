"""تطبيع النص العربي للبحث بالحروف: تجاهل التشكيل والهمزات وتوحيد الألف والتاء والياء."""

DIACRITICS = set(range(0x064B, 0x0653)) | {0x0670, 0x0653, 0x0654, 0x0655, 0x0640}

LETTER_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ا": "ا",
    "ة": "ه", "ۀ": "ه",
    "ى": "ي", "ئ": "ي", "ی": "ي",
    "ؤ": "و", "ﻭ": "و",
    "ک": "ك",
}

ARABIC_INDIC = {"٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
                "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9"}
PERSIAN = {"۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
           "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9"}


def normalize(text):
    """يرجّع نصًا موحّدًا للمقارنة."""
    if not text:
        return ""
    out = []
    for ch in str(text):
        if ord(ch) in DIACRITICS:
            continue
        ch = ARABIC_INDIC.get(ch) or PERSIAN.get(ch) or LETTER_MAP.get(ch, ch)
        if ch in ("ـ",):
            continue
        out.append(ch)
    return "".join(out).strip().lower()


def find_prefix(values, needle):
    """أول فهرس قيمة تبدأ بالنص المطلوب بعد التطبيع، أو None.

    يتجاهل «ال» التعريف في بداية القيمة، فيطابق «فتاوي» مع «الفتاوى».
    """
    target = normalize(needle)
    if not target:
        return None
    for index, value in enumerate(values):
        candidate = normalize(value)
        if candidate.startswith(target):
            return index
    for index, value in enumerate(values):
        candidate = normalize(value)
        if candidate.startswith("ال") and candidate[2:].startswith(target):
            return index
    return None
