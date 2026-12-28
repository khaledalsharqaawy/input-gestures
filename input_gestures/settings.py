"""الوصول إلى GSettings مع نسخ احتياطي وسجل تغييرات وتراجع."""

import json
import os
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402


def data_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share"
    )
    return os.path.join(base, "input-gestures")


class Store:
    """قراءة وكتابة المفاتيح في مصدرها الحقيقي، مع نسخة احتياطية قبل كل تغيير."""

    def __init__(self, root=None):
        self.root = root or data_dir()
        self.backups = os.path.join(self.root, "backups")
        self.journal_path = os.path.join(self.root, "journal.jsonl")
        self._settings = {}
        self._batch = None
        self._source = Gio.SettingsSchemaSource.get_default()

    # ---- مخططات ----
    def has_schema(self, schema_id):
        if not schema_id:
            return False
        return self._source.lookup(schema_id, True) is not None

    def settings(self, schema_id, path=None):
        key = (schema_id, path)
        if key in self._settings:
            return self._settings[key]
        if not self.has_schema(schema_id):
            return None
        if path:
            obj = Gio.Settings.new_with_path(schema_id, path)
        else:
            obj = Gio.Settings.new(schema_id)
        self._settings[key] = obj
        return obj

    def list_keys(self, schema_id, path=None):
        obj = self.settings(schema_id, path)
        return obj.list_keys() if obj else []

    def key_type(self, schema_id, key, path=None):
        obj = self.settings(schema_id, path)
        if not obj:
            return None
        try:
            return obj.get_value(key).get_type_string()
        except Exception:
            return None

    # ---- قراءة وكتابة ----
    def get_variant(self, schema_id, key, path=None):
        obj = self.settings(schema_id, path)
        if not obj:
            return None
        try:
            return obj.get_value(key)
        except Exception:
            return None

    def get_value(self, schema_id, key, path=None):
        v = self.get_variant(schema_id, key, path)
        return None if v is None else v.unpack()

    def default_value(self, schema_id, key, path=None):
        obj = self.settings(schema_id, path)
        if not obj:
            return None
        try:
            return obj.get_default_value(key).unpack()
        except Exception:
            return None

    def is_default(self, schema_id, key, path=None):
        obj = self.settings(schema_id, path)
        if not obj:
            return True
        try:
            return obj.get_user_value(key) is None
        except Exception:
            return True

    # ---- نسخ احتياطي ----
    def snapshot(self, entries):
        """يحفظ صورة كاملة لكل المفاتيح المُدارة قبل أي تغيير.

        entries: قائمة (schema, path, key).
        """
        os.makedirs(self.backups, exist_ok=True)
        data = {}
        for schema, path, key in entries:
            v = self.get_variant(schema, key, path)
            if v is None:
                continue
            data["%s|%s|%s" % (schema, path or "", key)] = v.print_(True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        name = os.path.join(self.backups, "%s-%03d.json" % (stamp, int(time.time() * 1000) % 1000))
        with open(name, "w", encoding="utf-8") as fh:
            json.dump({"when": time.time(), "values": data}, fh, ensure_ascii=False, indent=1)
        return name

    def last_backup(self):
        if not os.path.isdir(self.backups):
            return None
        files = sorted(f for f in os.listdir(self.backups) if f.endswith(".json"))
        return os.path.join(self.backups, files[-1]) if files else None

    def restore_backup(self, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)["values"]
        count = 0
        for flat, text in data.items():
            schema, p, key = flat.split("|")
            v = self.get_variant(schema, key, p or None)
            if v is None:
                continue
            try:
                new = GLib.Variant.parse(v.get_type(), text, None, None)
            except Exception:
                continue
            if v.print_(True) != new.print_(True):
                self.set_variant(schema, key, new, p or None, {"action": "restore", "label": "استعادة نسخة"})
                count += 1
        return count

    # ---- تغيير + سجل ----
    def set_variant(self, schema, key, new_variant, path=None, meta=None):
        obj = self.settings(schema, path)
        if obj is None:
            raise RuntimeError("المخطط غير مثبّت: %s" % schema)
        old = obj.get_value(key)
        record = {
            "ts": time.time(),
            "schema": schema,
            "path": path or "",
            "key": key,
            "old": old.print_(True) if old is not None else None,
            "new": new_variant.print_(True),
            "label": (meta or {}).get("label", ""),
            "source": (meta or {}).get("source", ""),
            "action": (meta or {}).get("action", "change"),
        }
        obj.set_value(key, new_variant)
        Gio.Settings.sync()
        if self._batch is not None:
            self._note_batch(record)
        else:
            self._append_journal(record)
        return record

    def _append_journal(self, record):
        os.makedirs(self.root, exist_ok=True)
        with open(self.journal_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def journal(self):
        if not os.path.exists(self.journal_path):
            return []
        out = []
        with open(self.journal_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
        return out

    def set_many(self, items, meta=None):
        """يطبّق عدة كتابات كعملية واحدة، ويتراجع عنها كوحدة واحدة.

        items: قائمة (schema, key, variant, path).
        """
        changes = []
        for schema, key, variant, path in items:
            obj = self.settings(schema, path)
            if obj is None:
                raise RuntimeError("المخطط غير مثبّت: %s" % schema)
            old = obj.get_value(key)
            changes.append({"schema": schema, "path": path or "", "key": key,
                            "old": old.print_(True) if old is not None else None})
        for (schema, key, variant, path) in items:
            self.settings(schema, path).set_value(key, variant)
        Gio.Settings.sync()
        record = {
            "ts": time.time(),
            "action": "group",
            "label": (meta or {}).get("label", ""),
            "source": (meta or {}).get("source", ""),
            "items": changes,
            "schema": changes[0]["schema"] if changes else "",
            "path": changes[0]["path"] if changes else "",
            "key": changes[0]["key"] if changes else "",
            "old": changes[0]["old"] if changes else None,
            "new": "",
        }
        if self._batch is not None:
            for change in changes:
                self._note_batch(change)
        else:
            self._append_journal(record)
        return record

    def begin_batch(self):
        """يبدأ عملية واحدة: كل تغيير داخلها يُسجَّل ويُتراجع عنه كوحدة واحدة."""
        self._batch = {}

    def _note_batch(self, change):
        key = (change.get("schema"), change.get("path", ""), change.get("key"))
        if key not in self._batch:
            self._batch[key] = {
                "schema": change.get("schema", ""),
                "path": change.get("path", ""),
                "key": change.get("key", ""),
                "old": change.get("old"),
            }

    def end_batch(self, label="", source=""):
        batch = self._batch or {}
        self._batch = None
        if not batch:
            return None
        record = {
            "ts": time.time(),
            "action": "group",
            "label": label,
            "source": source,
            "items": list(batch.values()),
            "schema": "", "path": "", "key": "", "old": None, "new": "",
        }
        self._append_journal(record)
        return record

    def _restore_one(self, schema, path, key, target):
        obj = self.settings(schema, path or None)
        if obj is None:
            raise RuntimeError("المخطط غير مثبّت: %s" % schema)
        if target is None:
            obj.reset(key)
        else:
            current = obj.get_value(key)
            obj.set_value(key, GLib.Variant.parse(current.get_type(), target, None, None))

    def undo_last(self):
        """يرجّع آخر تغيير إلى قيمته السابقة. يرجع وصف التغيير أو None."""
        records = [r for r in self.journal() if r.get("action") != "undo"]
        if not records:
            return None
        last = records[-1]
        if last.get("items"):
            for item in reversed(last["items"]):
                self._restore_one(item["schema"], item["path"], item["key"], item["old"])
        else:
            self._restore_one(last["schema"], last["path"], last["key"], last["old"])
        Gio.Settings.sync()
        self._append_journal({
            "ts": time.time(),
            "schema": last.get("schema", ""),
            "path": last.get("path", ""),
            "key": last.get("key", ""),
            "label": last.get("label", ""),
            "source": last.get("source", ""),
            "action": "undo",
            "undone_ts": last["ts"],
        })
        return last
