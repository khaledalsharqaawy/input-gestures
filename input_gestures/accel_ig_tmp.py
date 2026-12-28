"""تحويل صيغ الاختصارات بين صيغة gsettings وصيغة عربية مقروءة.

صيغة gsettings مثل: ``<Super>e`` أو ``<Control><Alt>t`` أو ``Print``.
"""

MOD_AR = {
    "Super": "سوبر",
    "Mod4": "سوبر",
    "Primary": "كنترول",
    "Control": "كنترول",
    "Ctrl": "كنترول",
    "Alt": "ألت",
    "Mod1": "ألت",
    "Shift": "شيفت",
    "Orca": "أوركا",
}

# مفاتيح شائعة نعرضها بالعربي. غيرها يظهر كما هو (أوركا ينطق اللاتيني أيضًا).
KEY_AR = {
    "space": "مسافة",
    "Return": "إنتر",
    "KP_Enter": "إنتر الأرقام",
    "BackSpace": "مسح للخلف",
    "Delete": "حذف",
    "Escape": "إسكيب",
    "Tab": "تاب",
    "Home": "هوم",
    "End": "إند",
    "Page_Up": "صفحة لأعلى",
    "Page_Down": "صفحة لأسفل",
    "Up": "سهم أعلى",
    "Down": "سهم أسفل",
    "Left": "سهم يسار",
    "Right": "سهم يمين",
    "Print": "Print Screen",
    "Insert": "إنزرت",
}

CANON_MOD = {
    "primary": "Control",
    "ctrl": "Control",
    "control": "Control",
    "mod1": "Alt",
    "alt": "Alt",
    "mod4": "Super",
    "super": "Super",
    "shift": "Shift",
}


def split_accel(text):
    """يقسم اختصارًا إلى (قائمة المعدِّلات، اسم المفتاح)."""
    mods = []
    rest = (text or "").strip()
    while rest.startswith("<"):
        end = rest.find(">")
        if end < 0:
            break
        mods.append(rest[1:end])
        rest = rest[end + 1:]
    return mods, rest


def canon_mods(mods):
    out = []
    for m in mods:
        c = CANON_MOD.get(m.lower(), m)
        if c not in out:
            out.append(c)
    order = ["Control", "Alt", "Shift", "Super"]
    return sorted(out, key=lambda x: order.index(x) if x in order else 99)


MOD_EN = {
    "Control": "Ctrl",
    "Alt": "Alt",
    "Shift": "Shift",
    "Super": "Super",
    "Orca": "Orca",
}


def to_display(text):
    """يعرض الاختصار بالإنجليزي زي جنوم: ``Ctrl+Alt+F4``, ``Super+Space``."""
    mods, key = split_accel(text)
    if not key:
        return ""
    parts = [MOD_EN.get(m, m) for m in canon_mods(mods)]
    if key == "space":
        key = "Space"
    elif len(key) == 1 and key.isalpha():
        key = key.upper()
    parts.append(key)
    return "+".join(parts)


def is_empty(value):
    """هل القيمة تعني «بلا اختصار»؟"""
    if value is None:
        return True
    if isinstance(value, (list, tuple)):
        return len([v for v in value if v]) == 0
    text = str(value).strip()
    return text in ("", "[]", "disabled", "''", '""')


def first_of(value):
    """يرجع أول اختصار من قيمة قد تكون قائمة أو نصًا."""
    if isinstance(value, (list, tuple)):
        for v in value:
            if v:
                return str(v)
        return ""
    return "" if value is None else str(value)


def norm_for_compare(text):
    """صيغة موحّدة للمقارنة وكشف التعارض."""
    mods, key = split_accel(text)
    mods = canon_mods(mods)
    if key and len(key) == 1:
        key = key.lower()
    return "+".join(mods + [key])


def is_valid(text):
    mods, key = split_accel(text)
    return bool(key) and not key.startswith("<")
