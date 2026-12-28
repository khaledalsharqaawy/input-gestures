"""مصادر الاختصارات: جنوم (gsettings)، الاختصارات المخصصة، أوركا، إضافات أوركا."""

import glob
import json
import os
import re

from . import accel as A
from .labels_ar import KEY_LABELS, ORCA_COMMAND_LABELS, SCHEMA_LABELS

MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"

KNOWN_SCHEMAS = [
    "org.gnome.desktop.wm.keybindings",
    "org.gnome.shell.keybindings",
    MEDIA,
    "org.gnome.mutter.keybindings",
    "org.gnome.mutter.wayland.keybindings",
    "org.gnome.Terminal.Legacy.Keybindings",
]

SKIP_KEYS = {"custom-keybindings", "switch-input-source", "switch-input-source-backward"}


class Shortcut:
    __slots__ = ("id", "provider_id", "source_label", "schema", "path", "key", "kind",
                 "title", "accel", "default_accel", "editable", "detail", "modified", "extra")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))
        self.extra = kw.get("extra") or {}

    def __repr__(self):
        return "<Shortcut %s %s=%r>" % (self.id, self.key, self.accel)


def _title_for(key):
    return KEY_LABELS.get(key, key)


class GnomeProvider:
    """اختصارات النظام المخزّنة في gsettings."""

    id = "gnome"

    def __init__(self, store):
        self.store = store
        self._schemas = self._discover()

    def _discover(self):
        found = []
        for sid in KNOWN_SCHEMAS:
            if self.store.has_schema(sid):
                found.append(sid)
        # أي مخطط آخر يحتوي مفاتيح اختصارات (يشمل إضافات جنوم)
        try:
            from gi.repository import Gio
            source = Gio.SettingsSchemaSource.get_default()
            for sid in sorted(source.list_schemas(False)):
                if sid in found:
                    continue
                schema = source.lookup(sid, True)
                if schema is None or schema.get_path() is None:
                    continue
                interesting = "keybind" in sid.lower() or "shortcut" in sid.lower()
                if not interesting and not sid.startswith("org.gnome.shell.extensions."):
                    continue
                found.append(sid)
        except Exception:
            pass
        return found

    def shortcuts(self):
        out = []
        for sid in self._schemas:
            label = SCHEMA_LABELS.get(sid, sid)
            for key in sorted(self.store.list_keys(sid)):
                if key in SKIP_KEYS:
                    continue
                ktype = self.store.key_type(sid, key)
                if ktype == "as":
                    raw = self.store.get_value(sid, key) or []
                    accel = A.first_of(raw)
                    default = A.first_of(self.store.default_value(sid, key) or [])
                    modified = [v for v in raw if v] != [v for v in (self.store.default_value(sid, key) or []) if v]
                elif ktype == "s" and ("key" in key or "shortcut" in key or "binding" in key):
                    raw = self.store.get_value(sid, key) or ""
                    accel = raw
                    default = self.store.default_value(sid, key) or ""
                    modified = raw != default
                else:
                    continue
                out.append(Shortcut(
                    id="gnome:%s:%s" % (sid, key),
                    provider_id=self.id,
                    source_label=label,
                    schema=sid,
                    path=None,
                    key=key,
                    kind=ktype,
                    title=_title_for(key),
                    accel=accel,
                    default_accel=default,
                    editable=True,
                    detail="%s — %s" % (label, key),
                    modified=modified,
                ))
        return out

    def set_accel(self, sc, accel):
        if sc.kind == "as":
            value = [accel] if accel else []
            from gi.repository import GLib
            self.store.set_variant(sc.schema, sc.key, GLib.Variant("as", value),
                                   meta={"label": sc.title, "source": sc.source_label})
        else:
            from gi.repository import GLib
            self.store.set_variant(sc.schema, sc.key, GLib.Variant("s", accel or ""),
                                   meta={"label": sc.title, "source": sc.source_label})

    def reset(self, sc):
        obj = self.store.settings(sc.schema, sc.path)
        old = obj.get_value(sc.key)
        obj.reset(sc.key)
        from gi.repository import Gio
        Gio.Settings.sync()
        self.store._append_journal({
            "ts": 0, "schema": sc.schema, "path": "", "key": sc.key,
            "old": old.print_(True), "new": "(default)", "label": sc.title,
            "source": sc.source_label, "action": "reset",
        })

    def snapshot_keys(self):
        out = []
        for sid in self._schemas:
            for key in self.store.list_keys(sid):
                out.append((sid, None, key))
        return out


class CustomProvider:
    """الاختصارات المخصصة (اختصارات مخصّصة في إعدادات جنوم) — مصدرها gsettings أيضًا."""

    id = "custom"

    def __init__(self, store):
        self.store = store
        self.label = "اختصارات مخصصة (برامج وأوامر)"

    def available(self):
        return self.store.has_schema(MEDIA) and self.store.has_schema(CUSTOM_SCHEMA)

    def paths(self):
        return list(self.store.get_value(MEDIA, "custom-keybindings") or [])

    def _read(self, path):
        return {
            "name": self.store.get_value(CUSTOM_SCHEMA, "name", path) or "",
            "command": self.store.get_value(CUSTOM_SCHEMA, "command", path) or "",
            "binding": self.store.get_value(CUSTOM_SCHEMA, "binding", path) or "",
        }

    def shortcuts(self):
        out = []
        if not self.store.has_schema(CUSTOM_SCHEMA):
            return out
        for path in self.paths():
            data = self._read(path)
            title = data["name"] or os.path.basename(path.rstrip("/"))
            out.append(Shortcut(
                id="custom:%s" % path,
                provider_id=self.id,
                source_label=self.label,
                schema=CUSTOM_SCHEMA,
                path=path,
                key="binding",
                kind="custom",
                title=title,
                accel=data["binding"],
                default_accel="",
                editable=True,
                detail="الأمر: %s" % (data["command"] or "—"),
                modified=True,
                extra={"name": data["name"], "command": data["command"], "path": path},
            ))
        return out

    def set_accel(self, sc, accel):
        from gi.repository import GLib
        self.store.set_variant(CUSTOM_SCHEMA, "binding", GLib.Variant("s", accel or ""), sc.path,
                               meta={"label": sc.title, "source": self.label})

    def edit_meta(self, sc, name=None, command=None):
        from gi.repository import GLib
        items = []
        if name is not None:
            items.append((CUSTOM_SCHEMA, "name", GLib.Variant("s", name), sc.path))
        if command is not None:
            items.append((CUSTOM_SCHEMA, "command", GLib.Variant("s", command), sc.path))
        if items:
            self.store.set_many(items, meta={"label": "تعديل اختصار: %s" % (name or sc.title),
                                             "source": self.label})

    def add(self, name, command, accel):
        from gi.repository import GLib
        current = self.paths()
        n = 0
        while any(("custom%d/" % n) in p for p in current):
            n += 1
        path = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom%d/" % n
        if path not in current:
            current.append(path)
        self.store.set_many([
            (MEDIA, "custom-keybindings", GLib.Variant("as", current), None),
            (CUSTOM_SCHEMA, "name", GLib.Variant("s", name), path),
            (CUSTOM_SCHEMA, "command", GLib.Variant("s", command), path),
            (CUSTOM_SCHEMA, "binding", GLib.Variant("s", accel or ""), path),
        ], meta={"label": "إضافة اختصار: %s" % name, "source": self.label})
        return path

    def delete(self, sc):
        from gi.repository import GLib
        current = [p for p in self.paths() if p != sc.path]
        self.store.set_many([
            (MEDIA, "custom-keybindings", GLib.Variant("as", current), None),
        ], meta={"label": "حذف اختصار: %s" % sc.title, "source": self.label})

    def reset(self, sc):
        self.set_accel(sc, "")

    def snapshot_keys(self):
        keys = [(MEDIA, None, "custom-keybindings")]
        for path in self.paths():
            for k in ("name", "command", "binding"):
                keys.append((CUSTOM_SCHEMA, path, k))
        return keys


# --- أوركا -------------------------------------------------------------

ATSPI_SHIFT = 1
ATSPI_CTRL = 4
ATSPI_ALT = 8
ATSPI_SUPER = 64
ORCA_BIT = 256  # 1 << 8، مفتاح أوركا (Insert/كابس لوك)


def mods_to_text(mods):
    parts = []
    if mods & ATSPI_CTRL:
        parts.append("<Control>")
    if mods & ATSPI_ALT:
        parts.append("<Alt>")
    if mods & ATSPI_SHIFT:
        parts.append("<Shift>")
    if mods & ATSPI_SUPER:
        parts.append("<Super>")
    if mods & ORCA_BIT:
        parts.append("<Orca>")
    return "".join(parts)


def text_to_mods(text):
    mods = 0
    for m in A.split_accel(text)[0]:
        c = A.CANON_MOD.get(m.lower(), m)
        mods |= {"Control": ATSPI_CTRL, "Alt": ATSPI_ALT, "Shift": ATSPI_SHIFT,
                 "Super": ATSPI_SUPER}.get(c, 0)
    if "<Orca>" in (text or ""):
        mods |= ORCA_BIT
    return mods


def _orca_accel(bindings):
    """يحوّل قيمة entries لأمر واحد إلى صيغة عرض."""
    if not bindings:
        return ""
    first = bindings[0]
    if isinstance(first, (list, tuple)) and len(first) >= 3:
        try:
            return mods_to_text(int(first[2])) + str(first[0])
        except (TypeError, ValueError):
            return ""
    if isinstance(first, str):
        return first
    return ""


class OrcaProvider:
    """اختصارات أوركا: تُقرأ وتُكتب في dconf عبر مخطط org.gnome.Orca.Keybindings."""

    id = "orca"
    SCHEMA = "org.gnome.Orca.Keybindings"

    def __init__(self, store, profile="default"):
        self.store = store
        self.profile = profile
        self.path = "/org/gnome/orca/%s/keybindings/" % profile
        self.label = "اختصارات أوركا"

    def available(self):
        return self.store.has_schema(self.SCHEMA)

    def entries(self):
        if not self.available():
            return {}
        value = self.store.get_value(self.SCHEMA, "entries", self.path)
        return dict(value or {})

    def legacy_entries(self):
        """أوركا ٤٩ وأقدم: ملفات JSON في ~/.local/share/orca."""
        found = {}
        for path in glob.glob(os.path.join(os.path.expanduser("~"), ".local", "share", "orca", "*.json")):
            try:
                with open(path, encoding="utf-8") as fh:
                    blob = json.load(fh)
            except (OSError, ValueError):
                continue
            data = blob.get("keybindings") or blob.get("keyBindingOverrides") or {}
            if isinstance(data, dict):
                for k, v in data.items():
                    found.setdefault(k, (v, path))
        return found

    def defaults(self):
        """الاختصارات الافتراضية من ملفات أوركا المثبَّتة."""
        if getattr(self, "_defaults", None) is None:
            from . import orca_defaults
            data, paths = orca_defaults.load()
            self._defaults = data
            self._defaults_paths = paths
        return self._defaults

    def shortcuts(self):
        out = []
        entries = self.entries()
        defaults = self.defaults()
        seen = set()
        ordered = sorted(defaults.items(),
                         key=lambda item: (0 if (item[1].get("accel")
                                                 or item[1].get("accel_desktop")
                                                 or item[1].get("accel_laptop")) else 1,
                                           (item[1].get("description") or item[0]).lower()))
        for command, info in ordered:
            seen.add(command)
            override = entries.get(command, None)
            if override is None:
                accel = info.get("accel") or info.get("accel_desktop") or ""
                modified = False
                state_note = "افتراضي"
            elif override == []:
                accel = ""
                modified = True
                state_note = "أُلغي"
            else:
                accel = _orca_accel(override)
                modified = True
                state_note = "معدّل"
            title = info.get("description") or ORCA_COMMAND_LABELS.get(command) or command
            if title == command and ORCA_COMMAND_LABELS.get(command):
                title = ORCA_COMMAND_LABELS[command]
            notes = ["أمر أوركا: %s" % command, "الحالة: %s" % state_note]
            summary = (info.get("summary") or "").strip()
            if summary and summary != title:
                notes.append(summary)
            clicks = info.get("clicks") or 1
            if clicks and int(clicks) > 1:
                notes.append("يُضغط %d مرّات" % int(clicks))
            out.append(Shortcut(
                id="orca:%s" % command,
                provider_id=self.id,
                source_label=self.label,
                schema=self.SCHEMA if self.available() else "",
                path=self.path,
                key="entries",
                kind="orca",
                title=title,
                accel=accel,
                default_accel=info.get("accel") or "",
                editable=self.available(),
                detail=" — ".join(notes),
                modified=modified,
                extra={"command": command, "bindings": override,
                       "default_accel": info.get("accel") or "",
                       "clicks": clicks},
            ))
        if not out:
            from . import orca_defaults
            dirs = orca_defaults.orca_dirs()
            out.append(Shortcut(
                id="orca:none",
                provider_id=self.id,
                source_label=self.label,
                schema="", path="", key="", kind="orca",
                title="لم أُعثر على ملفات أوركا على هذا الجهاز",
                accel="",
                default_accel="",
                editable=False,
                detail=("بحثت في: %s. شغّل «input-gestures --orca-info» لطباعة المسارات التي فُحصت."
                        % (", ".join(dirs) if dirs else "المسارات المعتادة لحزم بايثون")),
                modified=False,
                extra={"command": "", "bindings": None, "default_accel": ""},
            ))
        for command, bindings in entries.items():
            if command in seen:
                continue
            accel = _orca_accel(bindings)
            out.append(Shortcut(
                id="orca:%s" % command,
                provider_id=self.id,
                source_label=self.label,
                schema=self.SCHEMA,
                path=self.path,
                key="entries",
                kind="orca",
                title=ORCA_COMMAND_LABELS.get(command, command),
                accel=accel,
                default_accel="",
                editable=self.available(),
                detail="أمر أوركا: %s — الحالة: %s" % (command, "أُلغي" if not accel else "معدّل"),
                modified=True,
                extra={"command": command, "bindings": bindings, "default_accel": ""},
            ))
        if not defaults and not self.available():
            for cmd, (bindings, path) in self.legacy_entries().items():
                accel = _orca_accel(bindings)
                out.append(Shortcut(
                    id="orca-legacy:%s" % cmd,
                    provider_id=self.id,
                    source_label="اختصارات أوركا (ملف قديم)",
                    schema="", path="", key="", kind="orca-legacy",
                    title=ORCA_COMMAND_LABELS.get(cmd, cmd),
                    accel=accel, default_accel="", editable=False,
                    detail="ملف: %s — افتح أوركا مرة واحدة ليُرحَّل تلقائيًا" % path,
                    modified=True, extra={"command": cmd},
                ))
        return out

    def _write_entries(self, entries):
        from gi.repository import GLib
        self.store.set_variant(self.SCHEMA, "entries", GLib.Variant("a{saas}", entries), self.path,
                               meta={"label": "اختصارات أوركا", "source": self.label})

    def set_accel(self, sc, accel):
        if not self.available():
            raise RuntimeError("اختصارات أوركا غير متاحة في gsettings على هذا الجهاز")
        entries = self.entries()
        cmd = sc.extra.get("command", sc.title)
        if not accel:
            entries[cmd] = []
        else:
            mods, key = A.split_accel(accel)
            key = accel.replace("<Orca>", "")
            mods_txt, key = A.split_accel(key)
            mask = text_to_mods(accel)
            entries[cmd] = [[key, str(mask), str(mask), "1"]]
        self._write_entries(entries)

    def reset(self, sc):
        entries = self.entries()
        entries.pop(sc.extra.get("command", sc.title), None)
        self._write_entries(entries)

    def snapshot_keys(self):
        return [(self.SCHEMA, self.path, "entries")] if self.available() else []


class OrcaExtensionsProvider:
    """اختصارات إضافات أوركا: تُقرأ من ملفات الإضافات، للعرض فقط."""

    id = "orca-ext"
    label = "اختصارات إضافات أوركا"

    def __init__(self, store):
        self.store = store
        self.root = os.path.join(os.path.expanduser("~"), ".local", "share", "orca", "extensions")

    def shortcuts(self):
        out = []
        if not os.path.isdir(self.root):
            return out
        pattern = re.compile(r"keybinding\s*=\s*KeyBinding\(\s*[\"']([^\"']+)[\"']\s*,\s*([A-Za-z_0-9\.\| ]+)")
        for path in glob.glob(os.path.join(self.root, "**", "*.py"), recursive=True):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            for match in pattern.finditer(text):
                key, mask_expr = match.group(1), match.group(2)
                out.append(Shortcut(
                    id="orca-ext:%s:%s" % (path, key),
                    provider_id=self.id,
                    source_label=self.label,
                    schema="", path=path, key="", kind="orca-ext",
                    title="%s (إضافة %s)" % (key, os.path.basename(os.path.dirname(path))),
                    accel=key, default_accel="", editable=False,
                    detail="معرّف داخل كود الإضافة: %s — عدّله في ملف الإضافة" % path,
                    modified=True, extra={"mask": mask_expr.strip()},
                ))
        return out

    def set_accel(self, sc, accel):
        raise RuntimeError("اختصار داخل كود إضافة: عدّله في ملف الإضافة نفسه")

    def reset(self, sc):
        raise RuntimeError("اختصار داخل كود إضافة: عدّله في ملف الإضافة نفسه")

    def snapshot_keys(self):
        return []


def build_providers(store):
    return [GnomeProvider(store), CustomProvider(store), OrcaProvider(store),
            OrcaExtensionsProvider(store)]


def all_shortcuts(store, providers=None):
    providers = providers or build_providers(store)
    out = []
    for p in providers:
        try:
            out.extend(p.shortcuts())
        except Exception as exc:  # مصدر معطوب لا يوقف البرنامج
            out.append(Shortcut(id="error:%s" % p.id, provider_id=p.id, source_label="خطأ",
                                schema="", path="", key="", kind="error",
                                title="تعذّر قراءة %s" % p.id, accel="", default_accel="",
                                editable=False, detail=str(exc), modified=False))
    return out


def snapshot_keys(providers):
    keys = []
    for p in providers:
        try:
            keys.extend(p.snapshot_keys())
        except Exception:
            pass
    return keys


def conflicts(shortcuts):
    """يرجع قاموس: اختصار موحّد -> قائمة اختصارات تستخدمه."""
    table = {}
    for sc in shortcuts:
        if not sc.accel:
            continue
        table.setdefault(A.norm_for_compare(sc.accel), []).append(sc)
    return {k: v for k, v in table.items() if len(v) > 1}
