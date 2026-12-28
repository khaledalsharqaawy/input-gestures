"""نافذة البرنامج: أربعة أقسام — البرامج المثبّتة يدويًا، برامج النظام، الاختصارات، وظائف النظام."""

import os
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Atk, Gdk, Gtk  # noqa: E402

from . import accel as A
from . import programs as P
from . import search_ar as SA
from . import transfer as T
from . import sources as S
from .dialogs import ChangeDialog, CustomDialog, Message
from .labels_ar import SYSTEM_FUNCTIONS
from .settings import Store

KIND_AR = {"apt": "apt", "snap": "snap", "flatpak": "flatpak"}


class Section:
    """قسم واحد: عنوان مقروء + قائمة + عدّاد."""

    def __init__(self, key, title, columns):
        self.key = key
        self.title = title
        self.total = 0
        self.frame = Gtk.Frame()
        self.frame.get_accessible().set_name(title)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.header = Gtk.Label(label=title)
        self.header.set_xalign(1)
        self.header.set_margin_start(6)
        self.header.set_margin_end(6)
        self.header.set_margin_top(4)
        box.pack_start(self.header, False, False, 0)
        self.store = Gtk.ListStore(*([str] * (len(columns) + 2)))
        self.view = Gtk.TreeView(model=self.store)
        self.view.get_accessible().set_name(title)
        self.view.get_accessible().set_description("أسهم لأعلى وأسفل للتنقل داخل هذا القسم")
        for index, (name, width) in enumerate(columns, start=1):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(name, renderer, text=index)
            column.set_resizable(True)
            column.set_min_width(width)
            column.set_sort_column_id(index)
            self.view.append_column(column)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(110)
        scroller.add(self.view)
        box.pack_start(scroller, True, True, 0)
        self.frame.add(box)
        self.frame.set_vexpand(True)

    def set_rows(self, rows, shown):
        self.store.clear()
        for row in rows:
            self.store.append(row)
        self.total = shown
        text = "%s — %d من %d" % (self.title, len(self.store), shown)
        self.header.set_text(text)
        self.header.get_accessible().set_name(text)
        self.frame.get_accessible().set_name(text)

    def selected_id(self):
        model, it = self.view.get_selection().get_selected()
        return model[it][0] if it is not None else None

    def select_first(self):
        if len(self.store):
            self.view.get_selection().select_path(Gtk.TreePath.new_first())
            self.view.set_cursor(Gtk.TreePath.new_first(), None, False)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title("Input Gestures")
        self.set_default_size(1120, 880)
        self.set_default_direction(Gtk.TextDirection.RTL)
        self.store = Store()
        self.providers = S.build_providers(self.store)
        self.custom = next(p for p in self.providers if p.id == "custom")
        self.shortcuts = []
        self.program_rows = []
        self.user_apps = []
        self.focused = None
        self._type_buffer = ""
        self._type_time = 0.0
        self._conflicts = {}
        self._used = {}

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.set_border_width(8)
        self.add(outer)

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label()
        title.set_markup("<b>Input Gestures</b> — عرض البرامج والاختصارات وتعديلها في مكان واحد")
        title.set_xalign(1)
        header.pack_start(title, False, False, 0)
        self.status = Gtk.Label(label="جاهز")
        self.status.set_xalign(1)
        self.status.set_line_wrap(True)
        self.status.get_accessible().set_name("حالة البرنامج")
        header.pack_start(self.status, False, False, 0)
        outer.pack_start(header, False, False, 0)

        self.sec_user = Section("user", "١) البرامج المثبّتة يدويًا",
                                [("البرنامج", 300), ("الاختصار الحالي", 170), ("النوع", 80)])
        self.sec_system = Section("system", "٢) برامج النظام",
                                  [("البرنامج", 300), ("الاختصار الحالي", 170), ("النوع", 80)])
        self.sec_mine = Section("mine", "٣) الاختصارات المُعرّفة يدويًا",
                                [("الاسم", 280), ("الاختصار", 170), ("المصدر", 200)])
        self.sec_default = Section("default", "٤) اختصارات الجهاز (كل ما له اختصار)",
                                   [("الاسم", 280), ("الاختصار", 170), ("المصدر", 200)])
        self.sec_funcs = Section("funcs", "٥) وظائف النظام",
                                 [("الوظيفة", 260), ("الاختصار الحالي", 170), ("الفئة", 150)])
        self.sec_orca = Section("orca", "٦) اختصارات أوركا",
                                [("الأمر", 300), ("الاختصار", 170), ("المصدر", 190)])
        self.sec_conflict = Section("conflict", "٧) التعارضات",
                                    [("العنصر الأول", 260), ("الاختصار", 170), ("العنصر الثاني", 260)])
        self.sec_short = self.sec_mine
        self.sections = (self.sec_user, self.sec_system, self.sec_mine,
                         self.sec_default, self.sec_funcs, self.sec_orca,
                         self.sec_conflict)
        sections_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for sec in self.sections:
            sections_box.pack_start(sec.frame, True, True, 0)
            sec.view.connect("focus-in-event", self._on_focus, sec)
            sec.view.connect("key-press-event", self._on_view_key, sec)
            sec.view.connect("row-activated", lambda *a: self.on_change())
            sec.view.get_selection().connect("changed", lambda *a: self._update_buttons())
        sections_scroll = Gtk.ScrolledWindow()
        sections_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sections_scroll.set_propagate_natural_height(False)
        sections_scroll.set_vexpand(True)
        sections_scroll.add(sections_box)
        outer.pack_start(sections_scroll, True, True, 0)

        buttons = Gtk.Box(spacing=6)
        self.btn_add = Gtk.Button(label="إضافة اختصار")
        self.btn_add.get_accessible().set_name("إضافة اختصار للعنصر المحدد")
        self.btn_add.connect("clicked", lambda w: self.on_new_shortcut())
        self.btn_change = Gtk.Button(label="تغيير الاختصار")
        self.btn_change.get_accessible().set_name("تغيير اختصار العنصر المحدد")
        self.btn_change.connect("clicked", lambda w: self.on_change())
        self.btn_delete = Gtk.Button(label="حذف الاختصار")
        self.btn_delete.get_accessible().set_name("حذف اختصار العنصر المحدد")
        self.btn_delete.connect("clicked", lambda w: self.on_delete())
        buttons.pack_start(self.btn_add, False, False, 0)
        buttons.pack_start(self.btn_change, False, False, 0)
        buttons.pack_start(self.btn_delete, False, False, 0)
        for label, handler, name in [
            ("تفاصيل", self.on_details, "عرض تفاصيل العنصر المحدد"),
            ("تراجع", self.on_undo, "تراجع عن آخر تغيير"),
            ("تصدير", self.on_export, "تصدير كل الاختصارات إلى ملف JSON"),
            ("استيراد", self.on_import, "استيراد اختصارات من ملف JSON"),
            ("تحديث", self.on_refresh, "إعادة قراءة البرامج والاختصارات"),
        ]:
            btn = Gtk.Button(label=label)
            btn.get_accessible().set_name(name)
            btn.connect("clicked", lambda w, h=handler: h())
            buttons.pack_start(btn, False, False, 0)
        outer.pack_start(buttons, False, False, 0)

        filters = Gtk.Box(spacing=8)
        lbl = Gtk.Label(label="بحث")
        self.search = Gtk.Entry()
        self.search.set_placeholder_text("اكتب اسم برنامج أو اختصار")
        self.search.get_accessible().set_name("بحث في الأقسام الثلاثة")
        self.search.connect("changed", lambda *a: self.refill())
        lbl.set_mnemonic_widget(self.search)
        filters.pack_start(lbl, False, False, 0)
        filters.pack_start(self.search, True, True, 0)
        self.kind_combo = Gtk.ComboBoxText()
        for key, label in [("all", "كل الأنواع"), ("apt", "apt"), ("snap", "snap"),
                           ("flatpak", "flatpak")]:
            self.kind_combo.append(key, label)
        self.kind_combo.set_active_id("all")
        self.kind_combo.get_accessible().set_name("فلتر نوع الحزمة")
        self.kind_combo.connect("changed", lambda *a: self.refill())
        filters.pack_start(self.kind_combo, False, False, 0)
        outer.pack_start(filters, False, False, 0)

        self._install_accels()
        self.connect("key-press-event", self._on_window_key)
        self.load_all()

    # ---------- حالة ورسائل ----------
    def set_status(self, text, error=False):
        self.status.set_text(text)
        self.status.get_accessible().set_name(text)
        self.set_title("Input Gestures — %s" % text)
        if error:
            Message.error(self, "تعذّر إتمام العملية", text)

    def _install_accels(self):
        group = Gtk.AccelGroup()
        self.add_accel_group(group)
        for name, handler in [("e", self.on_edit_selected), ("n", self.on_new_shortcut),
                              ("z", self.on_undo), ("f", self._focus_search),
                              ("r", self.on_refresh), ("d", self.on_delete),
                              ("Delete", self.on_delete),
                              ("i", self.on_details), ("s", self.on_export),
                              ("o", self.on_import)]:
            keyval = Gdk.keyval_from_name(name)
            if keyval:
                group.connect(keyval, Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE,
                              lambda *a, h=handler: self._run_accel(h))

    def _run_accel(self, handler):
        """ينفّذ اختصار لوحة المفاتيح، ويتركه لخانة البحث إن كان التركيز فيها."""
        if isinstance(self.get_focus(), Gtk.Entry):
            return False
        handler()
        return True

    def _focus_search(self):
        self.search.grab_focus()

    def _section_by_number(self, number):
        return {1: self.sec_user, 2: self.sec_system, 3: self.sec_mine,
                4: self.sec_default, 5: self.sec_funcs, 6: self.sec_orca,
                7: self.sec_conflict}.get(number)

    def _jump_number(self, char):
        """ينقل التركيز إلى القسم المرقّم. يرجع True إذا نُفِّذ."""
        mapped = SA.ARABIC_INDIC.get(char) or SA.PERSIAN.get(char) or char
        if mapped not in "1234567":
            return False
        section = self._section_by_number(int(mapped))
        if section is None:
            return False
        self.focused = section
        self._type_buffer = ""
        section.view.grab_focus()
        section.select_first()
        self.set_status("الانتقال إلى: %s" % section.header.get_text())
        return True

    def _on_window_key(self, widget, event):
        """الأرقام ١-٥ تنقل بين الأقسام، إلا إذا كان التركيز في خانة كتابة."""
        focus = self.get_focus()
        if isinstance(focus, Gtk.Entry):
            return False
        code = Gdk.keyval_to_unicode(event.keyval)
        if not code:
            return False
        return self._jump_number(chr(code))

    def _on_view_key(self, view, event, sec):
        """داخل القوائم: الأرقام للأقسام، والحروف للانتقال بالكتابة (type-ahead)."""
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        blocking = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
                    | Gdk.ModifierType.SUPER_MASK)
        if state & blocking:
            return False
        code = Gdk.keyval_to_unicode(event.keyval)
        if not code:
            return False
        char = chr(code)
        if char in "1234567" or char in SA.ARABIC_INDIC or char in SA.PERSIAN:
            return self._jump_number(char)
        if not char.isprintable() or char.isspace():
            return False
        self._typeahead(sec, char)
        return True

    def _on_focus(self, view, event, sec):
        if self.focused is not sec:
            self._type_buffer = ""
        self.focused = sec
        return False

    def _active_section(self):
        if self.focused is not None:
            return self.focused
        for sec in self.sections:
            if sec.selected_id():
                return sec
        return self.sec_user

    def _typeahead(self, sec, char):
        now = time.monotonic()
        if now - self._type_time > 1.0:
            self._type_buffer = ""
        self._type_buffer += char
        self._type_time = now
        column = 1
        values = [row[column] for row in sec.store]
        index = SA.find_prefix(values, self._type_buffer)
        self.focused = sec
        if index is None:
            if len(self._type_buffer) > 1:
                self.set_status("لا يوجد عنصر يبدأ بـ «%s»" % self._type_buffer)
            return
        path = Gtk.TreePath.new_from_indices([index])
        sec.view.get_selection().select_path(path)
        sec.view.scroll_to_cell(path, None, False, 0, 0)
        self.set_status("الانتقال إلى: %s" % values[index])

    # ---------- تحميل ----------
    def load_all(self):
        self.refresh_shortcuts()
        self.refresh_programs()
        self.show_all()
        self.sec_user.view.grab_focus()
        self.focused = self.sec_user
        self.sec_user.select_first()

    def refresh_shortcuts(self):
        self.shortcuts = S.all_shortcuts(self.store, self.providers)
        self._conflicts = S.conflicts(self.shortcuts)
        self._used = {}
        for sc in self.shortcuts:
            if sc.accel:
                self._used.setdefault(A.norm_for_compare(sc.accel), []).append(sc)
        self.refill()

    def refresh_programs(self, force=False):
        try:
            user, system = P.collect(use_cache=not force)
        except Exception as exc:
            user, system = [], []
            self.set_status("تعذّر قراءة قائمة البرامج: %s" % exc, error=True)
        self.user_apps = user
        self.program_rows = system
        self.refill()

    def _program_shortcut(self, prog):
        pkg = (prog.get("package") or "").lower()
        exe = os.path.basename((prog.get("exec") or "").split(" ")[0]).lower()
        name = (prog.get("name") or "").lower()
        for sc in self.shortcuts:
            if sc.provider_id != "custom":
                continue
            cmd = (sc.extra.get("command") or "").lower()
            if pkg and (pkg in cmd or cmd.startswith(pkg)):
                return sc
            if exe and exe in cmd:
                return sc
            if name and (sc.title or "").lower() == name:
                return sc
        return None

    def refill(self):
        query = self.search.get_text().strip().lower()
        kind = self.kind_combo.get_active_id() or "all"

        def program_rows(source):
            rows, total = [], 0
            for prog in source:
                if kind != "all" and prog.get("kind") != kind:
                    continue
                total += 1
                sc = self._program_shortcut(prog)
                accel = A.to_display(sc.accel) if sc and sc.accel else "بلا اختصار"
                name = prog.get("name") or prog.get("package")
                blob = " ".join([name or "", prog.get("package") or "", accel]).lower()
                if query and query not in blob:
                    continue
                rows.append([prog["id"], name, accel,
                             KIND_AR.get(prog.get("kind"), prog.get("kind")), blob])
            return rows, total

        user_rows, user_total = program_rows(self.user_apps)
        system_rows, system_total = program_rows(self.program_rows)

        def shortcut_row(sc):
            accel = A.to_display(sc.accel)
            state = "معدّل" if sc.modified else "افتراضي"
            if A.norm_for_compare(sc.accel) in self._conflicts:
                state += " — متعارض"
            return [sc.id, "%s (%s)" % (sc.title or sc.key, state), accel,
                    sc.source_label or ""]

        mine_rows, mine_total, default_rows, default_total = [], 0, [], 0
        for sc in self.shortcuts:
            if not sc.accel:
                continue
            handmade = sc.provider_id == "custom" or sc.modified
            if handmade:
                mine_total += 1
            else:
                default_total += 1
            blob = " ".join([sc.title or "", sc.source_label or "", A.to_display(sc.accel),
                             sc.accel or ""]).lower()
            if query and query not in blob:
                continue
            (mine_rows if handmade else default_rows).append(shortcut_row(sc) + [blob])

        by_key = {(sc.schema, sc.key): sc for sc in self.shortcuts}
        func_rows, func_total = [], 0
        for schema, key, title, category in SYSTEM_FUNCTIONS:
            sc = by_key.get((schema, key))
            if sc is None:
                continue
            func_total += 1
            accel = A.to_display(sc.accel) if sc.accel else "بلا اختصار"
            blob = " ".join([title, category, accel, sc.accel or ""]).lower()
            if query and query not in blob:
                continue
            func_rows.append([sc.id, title, accel, category, blob])

        orca_rows, orca_total = [], 0
        for sc in self.shortcuts:
            if sc.provider_id not in ("orca", "orca-ext"):
                continue
            orca_total += 1
            accel = A.to_display(sc.accel) if sc.accel else "بلا اختصار"
            blob = " ".join([sc.title or "", sc.detail or "", accel, sc.accel or ""]).lower()
            if query and query not in blob:
                continue
            orca_rows.append([sc.id, sc.title or sc.key, accel, sc.source_label or "", blob])

        conflict_rows = []
        for norm, items in sorted(self._conflicts.items()):
            first = items[0]
            others = items[1:]
            accel = A.to_display(first.accel)
            second = "، ".join("%s (%s)" % (o.title or o.key, o.source_label) for o in others)
            blob = " ".join([accel, first.title or "", second]).lower()
            if query and query not in blob:
                continue
            conflict_rows.append(["conflict:%s" % norm,
                                  "%s (%s)" % (first.title or first.key, first.source_label),
                                  accel, second, blob])

        self.sec_user.set_rows(user_rows, user_total)
        self.sec_system.set_rows(system_rows, system_total)
        self.sec_mine.set_rows(mine_rows, mine_total)
        self.sec_default.set_rows(default_rows, default_total)
        self.sec_funcs.set_rows(func_rows, func_total)
        self.sec_orca.set_rows(orca_rows, orca_total)
        self.sec_conflict.set_rows(conflict_rows, len(self._conflicts))
        self.set_status("المثبّتة يدويًا: %d من %d — برامج النظام: %d من %d — "
                        "المُعرّفة يدويًا: %d — الافتراضية: %d — وظائف النظام: %d من %d — "
                        "أوركا: %d — التعارضات: %d"
                        % (len(user_rows), user_total, len(system_rows), system_total,
                           len(mine_rows), len(default_rows), len(func_rows), func_total,
                           len(orca_rows), len(conflict_rows)))
        self._update_buttons()

    # ---------- مساعدة ----------
    def _selected(self):
        sec = self._active_section()
        sid = sec.selected_id()
        if not sid:
            return sec, None, None
        if sec.key == "conflict":
            return sec, None, None
        if sec.key in ("mine", "default", "funcs", "orca", "shortcuts"):
            for sc in self.shortcuts:
                if sc.id == sid:
                    return sec, None, sc
            return sec, None, None
        for prog in list(self.user_apps) + list(self.program_rows):
            if prog["id"] == sid:
                return sec, prog, self._program_shortcut(prog)
        return sec, None, None

    def _provider(self, sc):
        return next((p for p in self.providers if p.id == sc.provider_id), None)

    def _backup(self):
        try:
            return self.store.snapshot(S.snapshot_keys(self.providers))
        except Exception as exc:
            self.set_status("تعذّر إنشاء نسخة احتياطية: %s" % exc, error=True)
            return None

    def _conflict_others(self, accel, sc):
        key = A.norm_for_compare(accel)
        return [x for x in self._used.get(key, []) if not sc or x.id != sc.id]

    def _free_accel(self):
        used = {A.norm_for_compare(s.accel) for s in self.shortcuts if s.accel}
        for i in range(1, 13):
            cand = "<Control><Alt>F%d" % i
            if A.norm_for_compare(cand) not in used:
                return cand
        for ch in "abcdefghijklmnopqrstuvwxyz":
            cand = "<Control><Alt>%s" % ch
            if A.norm_for_compare(cand) not in used:
                return cand
        return ""

    def _refuse_conflict(self, accel, sc):
        """True لو الاختصار حر، وFalse لو مستخدم في أي مصدر (بعد رسالة مقروءة)."""
        others = self._conflict_others(accel, sc)
        if not others:
            return True
        names = "، ".join("%s (%s)" % (o.title or o.key, o.source_label) for o in others[:5])
        suggestion = self._free_accel()
        Message.error(self, "الاختصار مستخدم بالفعل",
                      "الاختصار %s مستخدم في: %s — اختار غيره.\nاقتراح حر: %s"
                      % (A.to_display(accel), names, A.to_display(suggestion) or "لا يوجد"))
        self.set_status("رُفض الاختصار %s لأنه مستخدم بالفعل" % A.to_display(accel))
        return False

    def _update_buttons(self):
        sec, prog, sc = self._selected()
        if sec is not None and sec.key == "conflict":
            self.btn_add.set_sensitive(False)
            self.btn_change.set_sensitive(False)
            self.btn_delete.set_sensitive(False)
            return
        has = bool(sc and sc.accel)
        self.btn_add.set_sensitive(not has)
        self.btn_change.set_sensitive(has)
        self.btn_delete.set_sensitive(has)

    # ---------- إجراءات ----------
    def on_details(self):
        sec, prog, sc = self._selected()
        if sec.key == "conflict":
            return sec, None, None
        if sec.key in ("mine", "default", "funcs", "orca", "shortcuts"):
            if not sc:
                self.set_status("اختر اختصارًا من قائمة الاختصارات أولًا")
                return
            text = ("الاسم: %s\nالاختصار: %s\nالافتراضي: %s\nالمصدر: %s\nالحالة: %s\nالتفاصيل: %s"
                    % (sc.title or sc.key, A.to_display(sc.accel) or "بلا اختصار",
                       A.to_display(sc.default_accel) or "—", sc.source_label or "—",
                       "معدّل" if sc.modified else "افتراضي", sc.detail or "—"))
            Message.info(self, "تفاصيل الاختصار: %s" % (sc.title or sc.key), text)
            return
        if not prog:
            self.set_status("اختر برنامجًا من قسم البرامج أولًا")
            return
        accel = A.to_display(sc.accel) if sc and sc.accel else "بلا اختصار"
        text = ("البرنامج: %s\nالحزمة: %s\nالنوع: %s\nالأمر: %s\nالاختصار الحالي: %s"
                % (prog.get("name") or prog.get("package"), prog.get("package"),
                   KIND_AR.get(prog.get("kind"), prog.get("kind")),
                   prog.get("exec") or "—", accel))
        Message.info(self, "تفاصيل البرنامج: %s" % (prog.get("name") or prog.get("package")), text)

    def on_new_shortcut(self):
        sec, prog, sc = self._selected()
        if sec.key == "conflict":
            return sec, None, None
        if sec.key in ("mine", "default", "funcs", "orca", "shortcuts"):
            self.on_add_custom()
            return
        if not prog:
            self.set_status("اختر برنامجًا من قسم البرامج أولًا")
            return
        if sc and sc.accel:
            self.set_status("«%s» لديه اختصار بالفعل: %s — استخدم «تغيير الاختصار»"
                            % (prog.get("name"), A.to_display(sc.accel)))
            return
        if not self.custom.available():
            self.set_status("مخطط الاختصارات المخصصة غير مثبّت على هذا الجهاز (gsettings-desktop-schemas)",
                            error=True)
            return
        command = prog.get("exec") or prog.get("package")
        dialog = CustomDialog(self, name=prog.get("name") or prog.get("package"), command=command)
        response = dialog.run()
        values = dialog.values
        dialog.destroy()
        if response != Gtk.ResponseType.OK or not values:
            return
        name, command, accel = values
        if not accel:
            self.set_status("لم يُسجَّل اختصار: اضغط التركيبة داخل نافذة الإضافة")
            return
        if not self._backup():
            return
        try:
            self.custom.add(name, command, accel)
        except Exception as exc:
            self.set_status("تعذّر إنشاء الاختصار: %s" % exc, error=True)
            return
        self.set_status("تم إنشاء الاختصار «%s» على %s" % (name, A.to_display(accel)))
        self.refresh_shortcuts()

    def on_add_custom(self):
        dialog = CustomDialog(self)
        response = dialog.run()
        values = dialog.values
        dialog.destroy()
        if response != Gtk.ResponseType.OK or not values:
            return
        name, command, accel = values
        if accel and not self._refuse_conflict(accel, None):
            return
        if not self._backup():
            return
        try:
            self.custom.add(name, command, accel)
        except Exception as exc:
            self.set_status("تعذّرت إضافة الاختصار: %s" % exc, error=True)
            return
        self.set_status("تمت إضافة الاختصار «%s»" % name)
        self.refresh_shortcuts()

    def on_edit_selected(self):
        """Ctrl+E: تغيير الاختصار إن وُجد، أو إضافة اختصار لنفس الصف إن لم يوجد."""
        sec, prog, sc = self._selected()
        if sec.key == "conflict":
            self.set_status("قسم التعارضات للعرض فقط — عدّل الاختصار من قسمه الأصلي")
            return
        if sc is not None:
            if sc.accel:
                self.on_change()
                return
            if not sc.editable:
                self.set_status("هذا العنصر للقراءة فقط: %s" % (sc.detail or ""))
                return
            self._add_for(sc)
            return
        if prog:
            self.on_new_shortcut()
            return
        self.set_status("اختر صفًّا أولًا")

    def _add_for(self, sc):
        """إضافة اختصار لصف قائم لا يملك اختصارًا (نفس الأمر، لا أمر جديد)."""
        prefill = ""
        while True:
            dialog = ChangeDialog(self, sc.title or sc.key, prefill, sc.detail or "",
                                  allow_delete=False,
                                  orca_mode=(sc.provider_id == "orca"), adding=True)
            response = dialog.run()
            new_accel = dialog.result_accel
            dialog.destroy()
            if response != Gtk.ResponseType.OK:
                return
            if not new_accel:
                self.set_status("لم يُسجَّل اختصار: اضغط التركيبة داخل النافذة")
                return
            if not self._refuse_conflict(new_accel, sc):
                prefill = self._free_accel()
                continue
            break
        if not self._backup():
            return
        try:
            self._provider(sc).set_accel(sc, new_accel)
        except Exception as exc:
            self.set_status("تعذّرت الإضافة: %s" % exc, error=True)
            return
        self.set_status("تمت إضافة اختصار «%s»: %s"
                        % (sc.title or sc.key, A.to_display(new_accel)))
        self.refresh_shortcuts()

    def on_change(self):
        sec, prog, sc = self._selected()
        shortcut_sections = ("mine", "default", "shortcuts", "funcs", "orca")
        if sec.key in shortcut_sections and not sc:
            self.set_status("اختر اختصارًا من القائمة أولًا")
            return
        if sec.key not in shortcut_sections and not prog:
            self.set_status("اختر برنامجًا أو اختصارًا أولًا")
            return
        if sc is None:
            self.set_status("«%s» لا يملك اختصارًا بعد — استخدم «إضافة اختصار»" % prog.get("name"))
            return
        if not sc.editable:
            self.set_status("هذا الاختصار للقراءة فقط: %s" % (sc.detail or ""))
            return
        prefill = sc.accel
        while True:
            dialog = ChangeDialog(self, sc.title or sc.key, prefill, sc.detail or "",
                                  orca_mode=(sc.provider_id == "orca"))
            response = dialog.run()
            new_accel = dialog.result_accel
            deleted = dialog.deleted
            dialog.destroy()
            if response != Gtk.ResponseType.OK:
                return
            if new_accel and not self._refuse_conflict(new_accel, sc):
                prefill = self._free_accel()
                continue
            break
        if not self._backup():
            return
        try:
            self._provider(sc).set_accel(sc, new_accel)
        except Exception as exc:
            self.set_status("تعذّر التغيير: %s" % exc, error=True)
            return
        if deleted:
            self.set_status("تم حذف اختصار «%s»" % (sc.title or sc.key))
        else:
            self.set_status("تم تغيير «%s» إلى %s" % (sc.title or sc.key, A.to_display(new_accel)))
        self.refresh_shortcuts()

    def on_delete(self):
        sec, prog, sc = self._selected()
        if not sc:
            self.set_status("اختر عنصرًا لديه اختصار أولًا")
            return
        if not sc.editable:
            self.set_status("هذا الاختصار للقراءة فقط: %s" % (sc.detail or ""))
            return
        if not Message.ask(self, "حذف الاختصار", "هل تريد حذف الاختصار «%s»؟" % (sc.title or sc.key)):
            return
        if not self._backup():
            return
        try:
            provider = self._provider(sc)
            if sc.kind == "custom" and hasattr(provider, "delete"):
                provider.delete(sc)
            else:
                provider.set_accel(sc, "")
        except Exception as exc:
            self.set_status("تعذّر الحذف: %s" % exc, error=True)
            return
        self.set_status("تم حذف اختصار «%s»" % (sc.title or sc.key))
        self.refresh_shortcuts()

    def on_undo(self):
        try:
            record = self.store.undo_last()
        except Exception as exc:
            self.set_status("تعذّر التراجع: %s" % exc, error=True)
            return
        if not record:
            self.set_status("لا يوجد تغيير للتراجع عنه")
            return
        self.set_status("تم التراجع عن تغيير «%s»" % (record.get("label") or record.get("key")))
        self.refresh_shortcuts()

    def on_export(self):
        dialog = Gtk.FileChooserDialog(title="تصدير الاختصارات إلى ملف", transient_for=self,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons("إلغاء", Gtk.ResponseType.CANCEL, "حفظ", Gtk.ResponseType.ACCEPT)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name("input-gestures-%s.json" % time.strftime("%Y%m%d"))
        dialog.get_accessible().set_name("تصدير الاختصارات إلى ملف")
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return
        try:
            payload = T.write_file(path, self.shortcuts)
        except Exception as exc:
            self.set_status("تعذّر التصدير: %s" % exc, error=True)
            return
        self.set_status("تم تصدير %d اختصارًا إلى %s" % (payload["count"], path))

    def on_import(self):
        dialog = Gtk.FileChooserDialog(title="استيراد اختصارات من ملف", transient_for=self,
                                       action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons("إلغاء", Gtk.ResponseType.CANCEL, "فتح", Gtk.ResponseType.ACCEPT)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.get_accessible().set_name("استيراد اختصارات من ملف")
        file_filter = Gtk.FileFilter()
        file_filter.set_name("ملفات JSON")
        file_filter.add_pattern("*.json")
        dialog.add_filter(file_filter)
        response = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT or not path:
            return
        try:
            data = T.read_file(path)
        except Exception as exc:
            self.set_status("تعذّرت قراءة الملف: %s" % exc, error=True)
            return
        valid, error = T.validate(data)
        if not valid:
            self.set_status(error, error=True)
            return
        summary = T.summarize(data, self.shortcuts)
        text = ("الملف يحتوي %d اختصارًا، والتعارضات مع اختصاراتك الحالية: %d."
                % (summary["count"], len(summary["conflicts"])))
        if summary["conflicts"]:
            sample = "؛ ".join(
                "%s مع %s" % (A.to_display(c["accel"]), "، ".join(c["with"][:2]))
                for c in summary["conflicts"][:4])
            text += "\nأمثلة: %s" % sample
        text += ("\n\n«دمج»: يطبّق ما في الملف ويترك بقية اختصاراتك كما هي."
                 "\n«استبدال الكل»: يطبّق الملف ويلغي الاختصارات القابلة للتعديل غير الموجودة فيه."
                 "\nتُؤخذ نسخة احتياطية تلقائيًا قبل الاستيراد، ويمكن التراجع بزر «تراجع».")
        choice = Message.choice(self, "تأكيد الاستيراد", text,
                                [("دمج", 1), ("استبدال الكل", 2)])
        if choice not in (1, 2):
            return
        mode = "merge" if choice == 1 else "replace"
        try:
            report = T.apply(self.store, self.providers, data, mode,
                             S.snapshot_keys(self.providers))
        except Exception as exc:
            self.set_status("تعذّر الاستيراد: %s" % exc, error=True)
            return
        self.refresh_shortcuts()
        self.refresh_programs()
        message = ("تم الاستيراد: %d مطبّق، %d مضاف، %d ملغى"
                   % (report["applied"], report["added"], report["cleared"]))
        if report["skipped"]:
            message += "، %d متجاوز" % len(report["skipped"])
        self.set_status(message)

    def on_refresh(self):
        self.refresh_shortcuts()
        self.refresh_programs(force=True)
        self.set_status("تم تحديث الأقسام")
