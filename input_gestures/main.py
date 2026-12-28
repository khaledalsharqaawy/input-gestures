"""نقطة الدخول: تشغيل الواجهة أو الاختبارات الذاتية."""

import json
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, Gtk  # noqa: E402

from . import accel as A
from . import sources as S
from .settings import Store

APP_ID = "org.khaled.InputGestures"


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        from .window import Window

        win = self.get_active_window()
        if not win:
            win = Window(self)
        win.present()


def orca_info():
    from . import orca_defaults
    from .sources import OrcaProvider
    info = orca_defaults.describe()
    store = Store()
    provider = OrcaProvider(store)
    section = provider.shortcuts()
    bound = [sc for sc in section if sc.accel]
    lines = []
    lines.append("تشخيص اختصارات أوركا — Input Gestures")
    lines.append("إصدار بايثون: %s" % info["python"])
    lines.append("")
    if not info["dirs"]:
        lines.append("لم أجد حزمة أوركا على هذا الجهاز.")
        lines.append("بحثت في: %s" % ", ".join(orca_defaults.CANDIDATE_ROOTS))
    for item in info["dirs"]:
        lines.append("المجلد: %s" % item["path"])
        lines.append("  ملفات بايثون: %d — مقروءة: %d" % (item["python_files"],
                                                          item["parsed_files"]))
        lines.append("  keybindings.py: %s — cmdnames.py: %s"
                     % ("موجود" if item["has_keybindings"] else "غير موجود",
                        "موجود" if item["has_cmdnames"] else "غير موجود"))
        lines.append("  ملفات تعريف الأوامر: %d" % len(item["definition_files"]))
        if item["definition_files"]:
            lines.append("  مثال: %s" % ", ".join(item["definition_files"][:4]))
        lines.append("  أوامر مقروءة: %d" % item["commands"])
    lines.append("")
    lines.append("أوامر أوركا الافتراضية المقروءة: %d" % info["count"])
    lines.append("أوامر لها اختصار افتراضي: %d" % info.get("bound", 0))
    lines.append("اختصارات dconf: %d" % len(provider.entries()))
    lines.append("schema org.gnome.Orca.Keybindings متاح: %s"
                 % ("نعم" if provider.available() else "لا"))
    lines.append("صفوف القسم السادس: %d — منها %d لها اختصار"
                 % (len(section), len(bound)))
    if info["sample"]:
        lines.append("")
        lines.append("أمثلة:")
        for name, accel, description in info["sample"]:
            lines.append("  %-38s %-22s %s" % (name, accel, description[:44]))
    if info["errors"]:
        lines.append("")
        lines.append("أخطاء تحليل: %d" % len(info["errors"]))
        for error in info["errors"][:5]:
            lines.append("  %s" % error[:160])
    lines.append("")
    lines.append("نسخ المسارات المقروءة: %d" % len(info["paths"]))
    print("\n".join(lines))
    if "--json" in sys.argv:
        print(json.dumps({"paths": info["paths"], "count": info["count"],
                          "dirs": info["dirs"], "errors": info["errors"]},
                         ensure_ascii=False, indent=1))


def dump():
    store = Store()
    providers = S.build_providers(store)
    rows = []
    for sc in S.all_shortcuts(store, providers):
        rows.append({
            "id": sc.id, "title": sc.title, "accel": sc.accel,
            "accel_ar": A.to_display(sc.accel) if sc.accel else "",
            "source": sc.source_label, "editable": sc.editable,
            "modified": sc.modified, "detail": sc.detail,
        })
    conflicts = {k: [s.id for s in v] for k, v in S.conflicts(S.all_shortcuts(store, providers)).items()}
    print(json.dumps({"count": len(rows), "shortcuts": rows, "conflicts": conflicts},
                     ensure_ascii=False, indent=1))


def selftest():
    """اختبار حقيقي على المخزن: قراءة، تغيير، تحقق، حذف، تراجع، تحقق."""
    store = Store()
    providers = S.build_providers(store)
    gnome = providers[0]
    custom = next(p for p in providers if p.id == "custom")
    orca = next(p for p in providers if p.id == "orca")
    report = {"steps": [], "ok": True}

    def step(name, ok, info=""):
        report["steps"].append({"step": name, "ok": bool(ok), "info": info})
        if not ok:
            report["ok"] = False

    all_sc = S.all_shortcuts(store, providers)
    step("قراءة الاختصارات", len(all_sc) > 0, "عدد: %d" % len(all_sc))
    step("مصادر ظاهرة", len({s.source_label for s in all_sc}) >= 1,
         "، ".join(sorted({s.source_label for s in all_sc if s.source_label}))[:300])

    target = next((s for s in all_sc if s.provider_id == "gnome" and s.kind == "as"), None)
    if target:
        original = target.accel
        backup = store.snapshot(S.snapshot_keys(providers))
        step("نسخة احتياطية", bool(backup), backup or "")
        gnome.set_accel(target, "<Control><Alt>F9")
        now = store.get_value(target.schema, target.key)
        step("تغيير اختصار حقيقي", A.first_of(now) == "<Control><Alt>F9",
             "%s = %r" % (target.key, now))
        store.undo_last()
        after = store.get_value(target.schema, target.key)
        step("تراجع", A.first_of(after) == original, "%s = %r" % (target.key, after))
        gnome.set_accel(target, "")
        empty = store.get_value(target.schema, target.key)
        step("حذف اختصار", A.first_of(empty) == "", "%s = %r" % (target.key, empty))
        store.undo_last()
        restored = store.get_value(target.schema, target.key)
        step("تراجع بعد الحذف", A.first_of(restored) == original, "%r" % (restored,))
    else:
        step("اختصار جنوم متاح", False, "لا يوجد")

    if store.has_schema("org.gnome.settings-daemon.plugins.media-keys"):
        path = custom.add("اختبار مؤقت", "gedit", "<Control><Alt>F10")
        found = [s for s in custom.shortcuts() if s.path == path]
        step("إضافة اختصار مخصص", len(found) == 1 and found[0].accel == "<Control><Alt>F10",
             path)
        if found:
            custom.set_accel(found[0], "<Control><Alt>F11")
            again = [s for s in custom.shortcuts() if s.path == path]
            step("تغيير اختصار مخصص", again and again[0].accel == "<Control><Alt>F11", "")
            custom.edit_meta(found[0], name="اختبار معدّل", command="gedit --new-window")
            third = [s for s in custom.shortcuts() if s.path == path]
            step("تعديل الاسم والأمر", third and third[0].title == "اختبار معدّل", "")
            custom.delete(third[0] if third else found[0])
            gone = [s for s in custom.shortcuts() if s.path == path]
            step("حذف اختصار مخصص", not gone, "")
        store.undo_last()

    if orca.available():
        entries = orca.entries()
        orca._write_entries(dict(entries, __selftest__=[["F9", "0", "0", "1"]]))
        step("كتابة اختصار أوركا", "__selftest__" in orca.entries(), "path=%s" % orca.path)
        orca.set_accel(type("S", (), {"extra": {"command": "__selftest__"}, "title": "x"})(), "<Orca><Shift>F9")
        got = orca.entries().get("__selftest__")
        step("كتابة اختصار أوركا بمفتاح أوركا", bool(got) and got[0][2] == "257", "%r" % (got,))
        clean = dict(orca.entries())
        clean.pop("__selftest__", None)
        orca._write_entries(clean)
        step("تنظيف اختصار أوركا", "__selftest__" not in orca.entries(), "")
    else:
        step("مخطط أوركا غير مثبّت هنا", True, "سيُقرأ من dconf على جهاز فيه أوركا ٥٠+")

    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    if "--dump" in argv:
        dump()
        return 0
    if "--orca-info" in argv:
        orca_info()
        return 0
    if "--selftest" in argv:
        return selftest()
    app = App()
    return app.run([argv[0]])


if __name__ == "__main__":
    sys.exit(main())
