"""قراءة اختصارات أوركا الافتراضية من ملفات أوركا المثبَّتة على الجهاز.

أوركا يخزّن في dconf الاختصارات التي عدّلها المستخدم فقط، أما الافتراضية فهي
معرَّفة داخل كود أوركا. هنا نستخرجها من الملفات مباشرة دون تشغيل أوركا.

الطريقة: تحليل شجرة بايثون (ast) لملفات حزمة أوركا، لأن صيغة الملفات تختلف
بين نسخ أوركا: النسخ الحديثة (٤٩ وما بعدها) تكتب ``keybindings.KeyBinding``
على عدّة أسطر، وتضع الوصف في ``CommandDoc`` و``cmdnames``. لذلك لا نعتمد على
نمط سطري واحد، بل نجمع:

* ثوابت الأقنعة ``*_MODIFIER_MASK`` من ``keybindings.py`` (أو من أي ملف يعرّفها).
* نصوص الأوامر من ``cmdnames.py`` و``guilabels.py``.
* استدعاءات ``KeyboardCommand(...)`` مع ``desktop_keybinding``/``laptop_keybinding``.
* استدعاءات ``keybindings.KeyBinding(...)`` بالمتغيّر أو المضمّنة.
* ملخّصات ``CommandDoc(...)`` كوصف احتياطي.
"""

import ast
import glob
import os
import sys

ORCA_BIT = 256

# قيم احتياطية إذا لم نجد keybindings.py على الجهاز.
MOD_MASKS = {
    "NO_MODIFIER_MASK": 0,
    "DEFAULT_MODIFIER_MASK": 0,
    "SHIFT_MODIFIER_MASK": 1,
    "CTRL_MODIFIER_MASK": 4,
    "ALT_MODIFIER_MASK": 8,
    "ORCA_MODIFIER_MASK": 256,
    "ORCA_SHIFT_MODIFIER_MASK": 257,
    "ORCA_CTRL_MODIFIER_MASK": 260,
    "ORCA_ALT_MODIFIER_MASK": 264,
    "ORCA_CTRL_ALT_MODIFIER_MASK": 268,
    "ORCA_ALT_SHIFT_MODIFIER_MASK": 265,
    "CTRL_ALT_MODIFIER_MASK": 12,
    "CTRL_SHIFT_MODIFIER_MASK": 5,
    "SHIFT_ALT_MODIFIER_MASK": 9,
}

CANDIDATE_ROOTS = [
    "/usr/lib/python3/dist-packages",
    "/usr/lib/python3.14/dist-packages",
    "/usr/lib/python3.13/dist-packages",
    "/usr/lib/python3.12/dist-packages",
    "/usr/lib/python3.11/dist-packages",
    "/usr/lib/python3.10/dist-packages",
    "/usr/local/lib/python3/dist-packages",
    "/usr/local/lib/python3.13/dist-packages",
    "/usr/share/orca",
    "/usr/lib/orca",
]

SKIP_DIRS = {"__pycache__", "tests", "test", ".git", "docs", "po"}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def orca_dirs():
    """كل المجلدات التي تحتوي حزمة orca على هذا الجهاز."""
    found = []

    def add(path):
        path = os.path.abspath(path)
        if os.path.isdir(path) and path not in found:
            found.append(path)

    try:
        import importlib.util

        spec = importlib.util.find_spec("orca")
        for location in list(getattr(spec, "submodule_search_locations", []) or []):
            add(location)
    except (ImportError, ValueError, AttributeError):
        pass

    for root in CANDIDATE_ROOTS:
        if not os.path.isdir(root):
            continue
        if os.path.basename(root) == "orca":
            add(root)
            continue
        add(os.path.join(root, "orca"))
        for sub in sorted(glob.glob(os.path.join(root, "orca-*"))):
            add(sub)

    for entry in sys.path:
        if not entry:
            continue
        add(os.path.join(entry, "orca"))

    return found


def _py_files(directory):
    """كل ملفات بايثون داخل حزمة أوركا (مع المجلدات الفرعية مثل scripts)."""
    out = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in sorted(files):
            if name.endswith(".py"):
                out.append(os.path.join(root, name))
    return out


def mods_to_text(mods):
    parts = []
    if mods & 4:
        parts.append("<Control>")
    if mods & 8:
        parts.append("<Alt>")
    if mods & 1:
        parts.append("<Shift>")
    if mods & 256:
        parts.append("<Orca>")
    return "".join(parts)


def _name_of(node):
    """اسم دالّة أو ثابت: ``foo`` أو ``keybindings.KeyBinding`` -> ``KeyBinding``."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _qualname_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _qualname_of(node.value)
        return ("%s.%s" % (base, node.attr)) if base else node.attr
    return ""


def _int_of(node, masks):
    """تقييم تعبير عددي بسيط: 1 << 8 أو ORCA_MODIFIER_MASK | SHIFT_MODIFIER_MASK."""
    if node is None:
        return 0
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.Name):
        return masks.get(node.id, 0)
    if isinstance(node, ast.Attribute):
        return masks.get(node.attr, 0)
    if isinstance(node, ast.BinOp):
        left = _int_of(node.left, masks)
        right = _int_of(node.right, masks)
        if isinstance(node.op, ast.LShift):
            return left << right
        if isinstance(node.op, ast.RShift):
            return left >> right
        if isinstance(node.op, ast.BitOr):
            return left | right
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
    return 0


def _const_str(node, symbols):
    """نص وصفي: نص حرفي، أو رمز من cmdnames/guilabels."""
    if node is None:
        return ""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Attribute):
        module = _qualname_of(node.value)
        if module.split(".")[-1] in ("cmdnames", "guilabels"):
            return symbols.get(node.attr, "")
        return symbols.get(node.attr, "")
    if isinstance(node, ast.Name):
        return symbols.get(node.id, "")
    if isinstance(node, ast.Call):
        for arg in node.args:
            text = _const_str(arg, symbols)
            if text:
                return text
    return ""


def _mask_expression(node, masks):
    """هل التعبير قيمة أقنعة معروفة؟"""
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return True
    if isinstance(node, ast.Name):
        return node.id in masks
    if isinstance(node, ast.Attribute):
        return node.attr in masks
    if isinstance(node, ast.BinOp):
        return _mask_expression(node.left, masks) or _mask_expression(node.right, masks)
    return False


def _keybinding_of(node, bindings, masks):
    """(keysym, mods, clicks) من استدعاء KeyBinding أو من متغيّر يشير إليه."""
    if node is None:
        return None
    if isinstance(node, ast.Name):
        return bindings.get(node.id)
    if not isinstance(node, ast.Call):
        return None
    func_name = _name_of(node.func)
    looks_like_helper = (func_name != "KeyBinding"
                         and node.args
                         and isinstance(node.args[0], ast.Constant)
                         and isinstance(node.args[0].value, str)
                         and len(node.args) >= 2
                         and _mask_expression(node.args[1], masks))
    if func_name != "KeyBinding" and not looks_like_helper:
        return None
    keysym = ""
    mods = 0
    clicks = 1
    positional = list(node.args)
    if positional:
        first = positional[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            keysym = first.value
        else:
            keysym = _const_str(first, {})
    if len(positional) > 1:
        mods = _int_of(positional[1], masks)
    if len(positional) > 2 and isinstance(positional[2], ast.Constant) \
            and isinstance(positional[2].value, int):
        clicks = positional[2].value or 1
    for keyword in node.keywords:
        if keyword.arg in ("key", "keysym") and isinstance(keyword.value, ast.Constant):
            keysym = str(keyword.value.value)
        elif keyword.arg in ("mods", "modifiers", "mask"):
            mods = _int_of(keyword.value, masks)
        elif keyword.arg == "click_count":
            clicks = _int_of(keyword.value, masks) or 1
    if not keysym:
        return None
    return (keysym, mods, clicks)


def _accel_text(binding):
    if not binding:
        return ""
    keysym, mods, _clicks = binding
    return mods_to_text(mods) + keysym


def _collect_constants(tree, masks, symbols):
    """يجمع أقنعة التعديل ونصوص الأوامر من الشجرة."""
    for node in ast.walk(tree):
        targets = []
        value = None
        if isinstance(node, ast.Assign):
            targets = [t for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target]
            value = node.value
        if not targets or value is None:
            continue
        for target in targets:
            name = target.id
            if name.endswith("_MODIFIER_MASK"):
                masks.setdefault(name, _int_of(value, masks))
                continue
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                symbols.setdefault(name, value.value)
            elif isinstance(value, ast.Call):
                func = _qualname_of(value.func)
                if func.split(".")[-1] in ("_", "C_", "gettext", "dgettext", "ngettext", "N_"):
                    for arg in value.args:
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                            symbols.setdefault(name, arg.value)
                            break


IDENT_RE = __import__("re").compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _is_label_node(node, symbols):
    """هل العقدة وصفٌ من cmdnames/guilabels أو نص حرفي؟"""
    if isinstance(node, ast.Attribute):
        module = _qualname_of(node.value).split(".")[-1]
        if module in ("cmdnames", "guilabels"):
            return symbols.get(node.attr, "")
        return ""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Call) and _name_of(node.func) in ("_", "C_", "gettext"):
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                return arg.value
    return ""


def _strict_label(node, symbols):
    """وصف الأمر: يجب أن يكون من cmdnames/guilabels أو استدعاء ترجمة صريحًا."""
    if isinstance(node, ast.Attribute):
        module = _qualname_of(node.value).split(".")[-1]
        if module in ("cmdnames", "guilabels"):
            return symbols.get(node.attr, "")
        return ""
    if isinstance(node, ast.Call) and _name_of(node.func) in ("_", "C_", "gettext"):
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                return arg.value
    return ""


def _command_tuple(node, symbols, bindings, masks):
    """جدول أوامر على شكل صف: ("name", دالّة, cmdnames.LABEL, kb, kb)."""
    elements = list(node.elts)
    if len(elements) < 3:
        return None
    first = elements[0]
    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)
            and IDENT_RE.match(first.value)):
        return None
    label = ""
    label_index = -1
    for index, element in enumerate(elements[1:], start=1):
        text = _strict_label(element, symbols)
        if text:
            label = text
            label_index = index
            break
    if label_index < 0:
        return None
    found = []
    for element in elements[label_index + 1:]:
        if isinstance(element, ast.Constant) and element.value is None:
            found.append(None)
            continue
        binding = _keybinding_of(element, bindings, masks)
        if binding:
            found.append(binding)
    desktop = found[0] if len(found) > 0 else None
    laptop = found[1] if len(found) > 1 else None
    if len(found) == 1:
        laptop = None
    return (first.value, label, desktop, laptop)


def _collect_file(tree, masks, symbols, bindings, commands, docs, pending):
    local = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            local.setdefault(node.targets[0].id, node.value.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            local.setdefault(node.target.id, node.value.value)
    for node in ast.walk(tree):
        targets = []
        value = None
        if isinstance(node, ast.Assign):
            targets = [t for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target]
            value = node.value
        if targets and isinstance(value, ast.Call) and _name_of(value.func) == "KeyBinding":
            parsed = _keybinding_of(value, bindings, masks)
            if parsed:
                for target in targets:
                    bindings.setdefault(target.id, parsed)
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if not (isinstance(key, ast.Constant) and isinstance(key.value, str)
                        and IDENT_RE.match(key.value)):
                    continue
                pairs = []
                if isinstance(value, (ast.Tuple, ast.List)):
                    pairs = list(value.elts)
                else:
                    pairs = [value]
                resolved = []
                for element in pairs:
                    if isinstance(element, ast.Constant) and element.value is None:
                        resolved.append(None)
                        continue
                    binding = _keybinding_of(element, bindings, masks)
                    if binding:
                        resolved.append(binding)
                if not resolved:
                    continue
                slot = pending.setdefault(key.value, {"desktop": None, "laptop": None})
                if resolved[0] and not slot["desktop"]:
                    slot["desktop"] = resolved[0]
                if len(resolved) > 1 and resolved[1] and not slot["laptop"]:
                    slot["laptop"] = resolved[1]
            continue
        if isinstance(node, (ast.Tuple, ast.List)):
            entry = _command_tuple(node, symbols, bindings, masks)
            if entry:
                name, label, desktop, laptop = entry
                item = commands.setdefault(name, {"desktop": None, "laptop": None,
                                                  "label": "", "summary": ""})
                if desktop and not item["desktop"]:
                    item["desktop"] = desktop
                if laptop and not item["laptop"]:
                    item["laptop"] = laptop
                if label and not item["label"]:
                    item["label"] = label
            continue
        if not isinstance(node, ast.Call):
            continue
        func = _name_of(node.func)
        if func == "CommandDoc":
            name = ""
            summary = ""
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    name = arg.value
                    break
            for keyword in node.keywords:
                if keyword.arg in ("summary", "description"):
                    summary = _const_str(keyword.value, symbols)
            for arg in node.args[1:]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and not summary:
                    summary = arg.value
            if name and summary:
                docs.setdefault(name, summary)
            continue
        if func not in ("KeyboardCommand", "BrailleCommand"):
            continue
        name = ""
        if node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                name = first.value
            elif isinstance(first, ast.Name):
                name = first.id
            elif isinstance(first, ast.Attribute):
                name = local.get(first.attr) or symbols.get(first.attr, "")
        label = ""
        if len(node.args) > 3:
            label = _const_str(node.args[3], symbols)
        elif len(node.args) > 2:
            label = _const_str(node.args[2], symbols)
        desktop = laptop = None
        for keyword in node.keywords:
            if keyword.arg == "name":
                name = _const_str(keyword.value, symbols) or name
            elif keyword.arg in ("label", "description", "text"):
                label = label or _const_str(keyword.value, symbols)
            elif keyword.arg == "desktop_keybinding":
                desktop = _keybinding_of(keyword.value, bindings, masks)
            elif keyword.arg == "laptop_keybinding":
                laptop = _keybinding_of(keyword.value, bindings, masks)
        if not name:
            continue
        entry = commands.setdefault(name, {"desktop": None, "laptop": None,
                                           "label": "", "summary": ""})
        if desktop and not entry["desktop"]:
            entry["desktop"] = desktop
        if laptop and not entry["laptop"]:
            entry["laptop"] = laptop
        if label and not entry["label"]:
            entry["label"] = label


def scan(directory):
    """يقرأ مجلد حزمة أوركا واحدًا ويرجع (الأوامر، الملفات المقروءة، الأخطاء)."""
    masks = dict(MOD_MASKS)
    symbols = {}
    bindings = {}
    commands = {}
    docs = {}
    used = []
    errors = []

    files = _py_files(directory)
    # أوّلًا الأقنعة والنصوص، لأن بقية الملفات تعتمد عليها.
    base = [p for p in files if os.path.basename(p) in ("keybindings.py", "cmdnames.py",
                                                        "guilabels.py")]
    for path in base:
        text = _read(path)
        try:
            tree = ast.parse(text, filename=path)
        except (SyntaxError, ValueError) as error:
            errors.append("%s: %s" % (path, error))
            continue
        _collect_constants(tree, masks, symbols)
        used.append(path)

    for path in files:
        if path in base:
            continue
        text = _read(path)
        if ("KeyboardCommand" not in text and "KeyBinding" not in text
                and "CommandDoc" not in text):
            continue
        try:
            tree = ast.parse(text, filename=path)
        except (SyntaxError, ValueError) as error:
            errors.append("%s: %s" % (path, error))
            continue
        _collect_constants(tree, masks, symbols)
        used.append(path)
        pending = {}
        _collect_file(tree, masks, symbols, bindings, commands, docs, pending)
        for name, slot in pending.items():
            item = commands.get(name)
            if item is None:
                continue
            if slot["desktop"] and not item["desktop"]:
                item["desktop"] = slot["desktop"]
            if slot["laptop"] and not item["laptop"]:
                item["laptop"] = slot["laptop"]

    out = {}
    for name, entry in commands.items():
        # أسماء أوامر أوركا إمّا snake_case أو camelCase تنتهي بـ Handler؛
        # ما عدا ذلك صفوف بيانات عامة التقطها التحليل بالخطأ.
        if not (("_" in name) or any(ch.isupper() for ch in name)):
            continue
        desktop = _accel_text(entry["desktop"])
        laptop = _accel_text(entry["laptop"])
        accel = desktop or laptop
        label = entry["label"] or ""
        summary = docs.get(name, "")
        out[name] = {
            "accel": accel,
            "accel_desktop": desktop,
            "accel_laptop": laptop,
            "description": label or summary or name,
            "summary": summary,
            "clicks": (entry["desktop"] or entry["laptop"] or (None, 0, 1))[2],
            "desktop_clicks": (entry["desktop"] or (None, 0, 1))[2],
            "laptop_clicks": (entry["laptop"] or (None, 0, 1))[2],
            "file": os.path.relpath(path, directory) if path else "",
        }
    return out, used, errors


def load():
    """يرجع (القاموس، قائمة المسارات التي قُرئت)."""
    merged = {}
    paths = []
    for directory in orca_dirs():
        data, used, _errors = scan(directory)
        paths.extend(used)
        for name, info in data.items():
            existing = merged.get(name)
            if existing is None:
                merged[name] = dict(info)
                continue
            for key in ("accel", "accel_desktop", "accel_laptop", "description",
                        "summary", "file"):
                if not existing.get(key) and info.get(key):
                    existing[key] = info[key]
    return merged, paths


def describe():
    """تقرير تشخيصي للأمر ``--orca-info``."""
    directories = orca_dirs()
    report = {"python": sys.version.split()[0], "dirs": [], "count": 0,
              "paths": [], "errors": [], "sample": [], "files": 0}
    merged = {}
    for directory in directories:
        data, used, errors = scan(directory)
        files = _py_files(directory)
        report["dirs"].append({"path": directory, "python_files": len(files),
                               "parsed_files": len(used),
                               "commands": len(data),
                               "has_keybindings": os.path.isfile(
                                   os.path.join(directory, "keybindings.py")),
                               "has_cmdnames": os.path.isfile(
                                   os.path.join(directory, "cmdnames.py")),
                               "definition_files": [
                                   os.path.basename(p) for p in files
                                   if p.endswith("_command_definitions.py")][:8]})
        report["files"] += len(files)
        report["paths"].extend(used)
        report["errors"].extend(errors)
        for name, info in data.items():
            merged.setdefault(name, info)
    report["count"] = len(merged)
    report["bound"] = sum(1 for info in merged.values() if info.get("accel"))
    report["sample"] = sorted(
        ((name, info.get("accel") or "—", info.get("description") or "")
         for name, info in merged.items()))[:10]
    return report
