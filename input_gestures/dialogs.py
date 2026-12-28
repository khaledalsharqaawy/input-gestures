"""نوافذ الحوار: التقاط اختصار، تغييره، إضافة اختصار مخصص، رسائل مقروءة."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from . import accel as A

MOD_ORDER = [
    (Gdk.ModifierType.CONTROL_MASK, "Control"),
    (Gdk.ModifierType.MOD1_MASK, "Alt"),
    (Gdk.ModifierType.SHIFT_MASK, "Shift"),
    (Gdk.ModifierType.SUPER_MASK, "Super"),
]

IGNORED_KEYS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Super_L", "Super_R", "Meta_L", "Meta_R", "Caps_Lock", "Num_Lock", "ISO_Level3_Shift",
}


def accel_from_event(event):
    """يبني اختصارًا بصيغة gsettings من ضغطة مفتاح."""
    name = Gdk.keyval_name(event.keyval)
    if not name or name in IGNORED_KEYS:
        return None
    parts = []
    state = event.state & Gtk.accelerator_get_default_mod_mask()
    for mask, label in MOD_ORDER:
        if state & mask:
            parts.append("<%s>" % label)
    if name == "space":
        name = "space"
    return "".join(parts) + name


class CaptureBox(Gtk.Box):
    """خانة تسجيل المفاتيح: حقل نصي يلتقط التركيبة التالية ويعرضها بالعربي."""

    def __init__(self, accel="", on_change=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.accel = accel or ""
        self.on_change = on_change
        self.on_escape = None
        self.on_confirm = None

        self.entry = Gtk.Entry()
        self.entry.set_text(self._text())
        self.entry.set_hexpand(True)
        self.entry.get_accessible().set_name("خانة تسجيل المفاتيح")
        self.entry.get_accessible().set_description(
            "اضغط تركيبة المفاتيح هنا. اضغط Enter للحفظ، أو Esc للإلغاء")
        self.entry.connect("key-press-event", self._on_key)
        self.pack_start(self.entry, False, False, 0)

        hint = Gtk.Label(label="اضغط تركيبة المفاتيح الآن. المسموح: Ctrl أو Alt أو Shift أو Super مع أي مفتاح. اضغط Enter للحفظ، أو Esc للإلغاء.")
        hint.set_line_wrap(True)
        hint.set_xalign(1)
        self.pack_start(hint, False, False, 0)
        self.get_accessible().set_name("منطقة التقاط الاختصار")

    def _text(self):
        if not self.accel:
            return "لا يوجد اختصار بعد"
        return "الاختصار: %s" % A.to_display(self.accel)

    def grab_focus(self):
        return self.entry.grab_focus()

    def set_accel(self, accel):
        self.accel = accel or ""
        self.entry.set_text(self._text())
        self.entry.get_accessible().set_name(self._text())
        if self.on_change:
            self.on_change(self.accel)

    def _on_key(self, widget, event):
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if self.on_confirm:
                self.on_confirm()
            return True
        if event.keyval == Gdk.KEY_Escape:
            if self.on_escape:
                self.on_escape()
            return True
        accel = accel_from_event(event)
        if accel is None:
            return True
        self.set_accel(accel)
        return True


def _rtl(widget):
    widget.set_default_direction(Gtk.TextDirection.RTL)
    return widget


class ChangeDialog(Gtk.Dialog):
    """تغيير اختصار قائم: يلتقط تركيبة جديدة أو يحذف الاختصار."""

    def __init__(self, parent, title, current, extra_text="", allow_delete=True, orca_mode=False,
                 adding=False):
        self.adding = adding
        self.action = "إضافة اختصار" if adding else "تغيير الاختصار"
        super().__init__(title=self.action, transient_for=parent, modal=True)
        _rtl(self)
        self.set_default_size(520, 320)
        self.result_accel = None
        self.deleted = False
        area = self.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)

        head = Gtk.Label(label=title)
        head.set_line_wrap(True)
        head.set_xalign(1)
        area.pack_start(head, False, False, 0)

        self.current_label = Gtk.Label(label="الاختصار الحالي: %s" % (A.to_display(current) or "بلا اختصار"))
        self.current_label.set_xalign(1)
        area.pack_start(self.current_label, False, False, 0)

        if extra_text:
            detail = Gtk.Label(label=extra_text)
            detail.set_line_wrap(True)
            detail.set_xalign(1)
            area.pack_start(detail, False, False, 0)

        self.capture = CaptureBox(current)
        self.capture.get_accessible().set_description("اضغط التركيبة الجديدة ثم «موافق»، أو Esc للإلغاء")
        self.capture.on_escape = lambda: self.response(Gtk.ResponseType.CANCEL)
        self.capture.on_confirm = lambda: self.response(Gtk.ResponseType.OK)
        self.capture.on_change = self._announce
        self.orca_check = None
        if orca_mode:
            self.orca_check = Gtk.CheckButton(label="مع مفتاح أوركا (Insert أو كابس لوك)")
            self.orca_check.get_accessible().set_name("استخدام مفتاح أوركا مع التركيبة")
            self.orca_check.set_active("<Orca>" in (current or ""))
            area.pack_start(self.orca_check, False, False, 0)
        frame = Gtk.Frame(label="خانة تسجيل المفاتيح")
        frame.get_accessible().set_name("خانة تسجيل المفاتيح")
        frame.add(self.capture)
        area.pack_start(frame, False, False, 0)

        self.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        if allow_delete:
            self.add_button("حذف الاختصار", Gtk.ResponseType.REJECT)
        self.add_button("موافق", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()
        self.capture.grab_focus()

    def _announce(self, accel):
        text = "%s — سُجِّل: %s" % (self.action, A.to_display(accel) or "بلا اختصار")
        self.set_title(text)
        self.get_accessible().set_name(text)

    def _on_response(self, dialog, response):
        if response == Gtk.ResponseType.OK:
            self.result_accel = self.capture.accel
            if self.orca_check is not None and self.result_accel:
                if self.orca_check.get_active() and "<Orca>" not in self.result_accel:
                    self.result_accel = "<Orca>" + self.result_accel
                elif not self.orca_check.get_active():
                    self.result_accel = self.result_accel.replace("<Orca>", "")
        elif response == Gtk.ResponseType.REJECT:
            self.result_accel = ""
            self.deleted = True


class CustomDialog(Gtk.Dialog):
    """إضافة أو تعديل اختصار مخصص (اسم + أمر + اختصار)."""

    def __init__(self, parent, name="", command="", accel="", edit=False):
        super().__init__(title="تعديل اختصار مخصص" if edit else "إضافة اختصار مخصص",
                         transient_for=parent, modal=True)
        _rtl(self)
        self.set_default_size(560, 380)
        self.values = None
        area = self.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)

        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        area.pack_start(grid, False, False, 0)

        lbl_name = Gtk.Label(label="اسم الاختصار")
        lbl_name.set_xalign(1)
        self.entry_name = Gtk.Entry()
        self.entry_name.set_text(name)
        self.entry_name.set_hexpand(True)
        self.entry_name.get_accessible().set_name("اسم الاختصار")
        lbl_name.set_mnemonic_widget(self.entry_name)
        grid.attach(lbl_name, 0, 0, 1, 1)
        grid.attach(self.entry_name, 1, 0, 1, 1)

        lbl_cmd = Gtk.Label(label="الأمر أو البرنامج")
        lbl_cmd.set_xalign(1)
        self.entry_cmd = Gtk.Entry()
        self.entry_cmd.set_text(command)
        self.entry_cmd.set_hexpand(True)
        self.entry_cmd.get_accessible().set_name("الأمر أو البرنامج")
        lbl_cmd.set_mnemonic_widget(self.entry_cmd)
        grid.attach(lbl_cmd, 0, 1, 1, 1)
        grid.attach(self.entry_cmd, 1, 1, 1, 1)

        self.capture = CaptureBox(accel)
        self.capture.on_escape = lambda: self.response(Gtk.ResponseType.CANCEL)
        self.capture.on_confirm = lambda: self.response(Gtk.ResponseType.OK)
        self.capture.on_change = lambda a: self.set_title(
            ("تعديل اختصار مخصص" if edit else "إضافة اختصار مخصص")
            + " — سُجِّل: %s" % (A.to_display(a) or "بلا اختصار"))
        frame = Gtk.Frame(label="خانة تسجيل المفاتيح")
        frame.get_accessible().set_name("خانة تسجيل المفاتيح")
        frame.add(self.capture)
        area.pack_start(frame, False, False, 0)

        self.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        self.add_button("حفظ", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect("response", self._on_response)
        self.show_all()
        self.entry_name.grab_focus()

    def _on_response(self, dialog, response):
        if response != Gtk.ResponseType.OK:
            return
        name = self.entry_name.get_text().strip()
        command = self.entry_cmd.get_text().strip()
        if not name or not command:
            Message.error(self, "بيانات ناقصة", "يجب إدخال اسم الاختصار والأمر.")
            return
        self.values = (name, command, self.capture.accel)


class Message:
    """رسائل مقروءة لأوركا: عنوان واضح ونص كامل."""

    @staticmethod
    def info(parent, title, text):
        dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                                   message_type=Gtk.MessageType.INFO, text=title)
        dialog.add_button("حسنًا", Gtk.ResponseType.OK)
        dialog.format_secondary_text(text)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.get_accessible().set_name(title)
        dialog.run()
        dialog.destroy()

    @staticmethod
    def error(parent, title, text):
        dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                                   message_type=Gtk.MessageType.ERROR, text=title)
        dialog.add_button("حسنًا", Gtk.ResponseType.OK)
        dialog.format_secondary_text(text)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.get_accessible().set_name(title)
        dialog.run()
        dialog.destroy()

    @staticmethod
    def choice(parent, title, text, options):
        """نافذة بعدة اختيارات. options: [(نص الزر، القيمة)]. ترجع القيمة أو None."""
        dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                                   message_type=Gtk.MessageType.QUESTION, text=title)
        dialog.format_secondary_text(text)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.get_accessible().set_name(title)
        for label, value in options:
            dialog.add_button(label, value)
        dialog.add_button("إلغاء", Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        if answer == Gtk.ResponseType.CANCEL or answer == Gtk.ResponseType.DELETE_EVENT:
            return None
        return answer

    @staticmethod
    def ask(parent, title, text):
        dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                                   message_type=Gtk.MessageType.QUESTION, text=title)
        dialog.add_button("لا", Gtk.ResponseType.NO)
        dialog.add_button("نعم", Gtk.ResponseType.YES)
        dialog.format_secondary_text(text)
        dialog.set_default_direction(Gtk.TextDirection.RTL)
        dialog.get_accessible().set_name(title)
        answer = dialog.run()
        dialog.destroy()
        return answer == Gtk.ResponseType.YES
