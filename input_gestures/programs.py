"""قراءة البرامج المثبتة: تطبيقات .desktop (برامجي) وكل الحزم (برامج الجهاز)."""

import glob
import json
import os
import re
import shutil
import subprocess
import time

# حزم تعتبر من صميم النظام، فتُستبعد من قسم «البرامج المثبتة بإيدي».
SYSTEM_PREFIXES = (
    "ubuntu-", "gnome-", "xdg-", "libgnome", "desktop-file-utils", "snapd",
    "flatpak", "yelp", "apport", "hplip", "printer-driver-", "software-properties",
    "update-manager", "nautilus", "nautilus-", "gnome-shell", "gdm3", "ubuntu",
    "network-manager", "plymouth", "systemd", "initramfs", "linux-", "grub",
    "orca", "speech-dispatcher", "espeak", "pulseaudio", "pipewire", "alsa",
    "xorg", "mesa", "fonts-", "language-pack", "python3-", "libreoffice-core",
    "xfce", "mate-", "cinnamon", "lxde", "lxqt", "kde", "plasma", "budgie",
    "elementary", "yaru", "lightdm", "gdm", "sddm", "slick-greeter", "im-config",
    "mime", "desktop-file", "menu", "session-", "policykit", "polkit", "dbus",
    "gtk-", "adwaita", "hicolor", "shared-mime-info", "xdg-utils",
)
SYSTEM_EXACT = {
    "gnome-terminal", "gnome-control-center", "gnome-text-editor", "gnome-calculator",
    "gnome-disk-utility", "gnome-logs", "gnome-system-monitor", "gnome-characters",
    "gnome-weather", "gnome-clocks", "gnome-maps", "gnome-contacts", "gnome-calendar",
    "gnome-software", "gnome-snapshot", "gnome-tweaks", "evince", "eog", "totem",
    "baobab", "seahorse", "cheese", "simple-scan", "rhythmbox", "shotwell",
    "firefox", "thunderbird", "yelp", "deja-dup", "remmina", "transmission-gtk",
}


def _run(cmd, timeout=30):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout


def desktop_dirs():
    """كل الأماكن التي قد تحتوي ملفات .desktop على هذا الجهاز."""
    dirs = [
        os.path.join(os.path.expanduser("~"), ".local", "share", "applications"),
        "/usr/local/share/applications",
        "/usr/share/applications",
        "/var/lib/flatpak/exports/share/applications",
        os.path.join(os.path.expanduser("~"), ".local", "share", "flatpak", "exports",
                     "share", "applications"),
        "/var/lib/snapd/desktop/applications",
        os.path.join(os.path.expanduser("~"), "Desktop"),
        os.path.join(os.path.expanduser("~"), "سطح المكتب"),
    ]
    for base in (os.environ.get("XDG_DATA_DIRS") or "/usr/share:/usr/local/share").split(":"):
        if base.strip():
            dirs.append(os.path.join(base.strip(), "applications"))
    dirs.extend(sorted(glob.glob("/opt/*/share/applications")))
    seen, out = set(), []
    for d in dirs:
        d = os.path.abspath(os.path.expanduser(d))
        if d not in seen and os.path.isdir(d):
            seen.add(d)
            out.append(d)
    return out


def _parse_desktop(path):
    """يقرأ ملف .desktop. يقبل Name أو أي Name[xx] عربي، ولا يشترط Name إنجليزي."""
    names = {}
    exec_cmd = ""
    icon = ""
    nodisplay = False
    hidden = False
    terminal = False
    categories = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            in_entry = False
            for line in fh:
                line = line.rstrip("\n")
                if line.startswith("["):
                    in_entry = line.strip() == "[Desktop Entry]"
                    continue
                if not in_entry or "=" not in line or line.lstrip().startswith("#"):
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if k == "Name":
                    names[""] = v
                elif k.startswith("Name[") and k.endswith("]"):
                    names[k[5:-1]] = v
                elif k == "Exec":
                    exec_cmd = v
                elif k == "Icon":
                    icon = v
                elif k == "NoDisplay":
                    nodisplay = v.lower() == "true"
                elif k == "Hidden":
                    hidden = v.lower() == "true"
                elif k == "Terminal":
                    terminal = v.lower() == "true"
                elif k == "Categories":
                    categories = v
    except OSError:
        return None
    if hidden or nodisplay or not names:
        return None
    arabic = ""
    for key in ("ar", "ar_EG", "ar_SA", "ar_AA"):
        if names.get(key):
            arabic = names[key]
            break
    if not arabic:
        for key, value in names.items():
            if key and value and any("\u0600" <= ch <= "\u06ff" for ch in value):
                arabic = value
                break
    name = names.get("") or arabic or os.path.basename(path)[:-8]
    return {
        "desktop_id": os.path.basename(path),
        "path": path,
        "name": name,
        "name_ar": arabic,
        "exec": _clean_exec(exec_cmd),
        "icon": icon,
        "terminal": terminal,
        "categories": categories,
    }


def _clean_exec(exec_line):
    if not exec_line:
        return ""
    return re.sub(r"\s*%[fFuUdDnNickvm]", "", exec_line).strip()


def desktop_entries():
    """كل ملفات .desktop الموجودة، بلا تكرار، وملف المستخدم يغلب ملف النظام."""
    seen = {}
    for d in desktop_dirs():
        try:
            files = sorted(os.listdir(d))
        except OSError:
            continue
        for fn in files:
            if not fn.endswith(".desktop"):
                continue
            info = _parse_desktop(os.path.join(d, fn))
            if info and fn not in seen:
                seen[fn] = info
    return seen


def _owners(paths):
    """يجيب الحزمة المالكة لكل ملف .desktop بأمر واحد."""
    owners = {}
    if not paths:
        return owners
    out = _run(["dpkg-query", "-S"] + list(paths), timeout=60)
    for line in out.splitlines():
        if ": " not in line:
            continue
        pkgs, path = line.split(": ", 1)
        owners[path.strip()] = pkgs.split(",")[0].strip()
    return owners


def is_system_package(pkg):
    if not pkg:
        return False
    if pkg in SYSTEM_EXACT:
        return True
    return any(pkg.startswith(p) for p in SYSTEM_PREFIXES)


def desktop_programs():
    """تطبيقات المستخدم: ملفات .desktop غير التابعة لصميم النظام."""
    entries = desktop_entries()
    owners = _owners([e["path"] for e in entries.values() if e["path"].startswith("/usr/")])
    rows = []
    skip_categories = ("Settings", "DesktopSettings", "X-GNOME-Settings-Panel",
                       "X-XFCE-SettingsDialog", "X-XfceSettingsDialog", "PackageManager")
    for entry in entries.values():
        pkg = owners.get(entry["path"], "")
        cats = entry.get("categories") or ""
        if any(token in cats for token in skip_categories):
            continue
        user_local = entry["path"].startswith(os.path.expanduser("~"))
        if pkg and is_system_package(pkg):
            continue
        if not user_local and not pkg and entry["path"].startswith("/usr/share/applications"):
            # ملف بلا حزمة معروفة (نُسخ يدويًا أو AppImage) — يظهر للمستخدم
            pass
        rows.append({
            "id": "desktop:%s" % entry["desktop_id"],
            "kind": "desktop",
            "package": pkg or entry["desktop_id"][:-8],
            "name": entry["name_ar"] or entry["name"],
            "version": "",
            "summary": entry["path"],
            "user_owned": True,
            "group": "user",
            "exec": entry["exec"],
            "desktop_id": entry["desktop_id"],
            "desktop_path": entry["path"],
        })
    rows.sort(key=lambda p: (p["name"] or "").lower())
    return rows


def _apt_programs():
    out = _run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${binary:Summary}\n"], timeout=60)
    manual = set()
    for line in _run(["apt-mark", "showmanual"]).splitlines():
        if line.strip():
            manual.add(line.strip())
    if not manual:
        try:
            with open("/var/lib/apt/extended_states", encoding="utf-8", errors="replace") as fh:
                pkg = None
                for line in fh:
                    line = line.strip()
                    if line.startswith("Package:"):
                        pkg = line.split(":", 1)[1].strip()
                    elif line.startswith("Auto-Installed:") and pkg:
                        if line.split(":", 1)[1].strip() == "0":
                            manual.add(pkg)
        except OSError:
            pass
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0]:
            continue
        rows.append({
            "id": "apt:%s" % parts[0],
            "kind": "apt",
            "package": parts[0],
            "name": parts[0],
            "version": parts[1],
            "summary": parts[2],
            "user_owned": parts[0] in manual,
            "group": "system",
            "exec": "",
            "desktop_id": "",
        })
    return rows


def _snap_programs():
    if not shutil.which("snap"):
        return []
    rows = []
    for line in _run(["snap", "list"]).splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        rows.append({
            "id": "snap:%s" % parts[0],
            "kind": "snap",
            "package": parts[0],
            "name": parts[0],
            "version": parts[1],
            "summary": " ".join(parts[4:]) if len(parts) > 4 else "",
            "user_owned": True,
            "group": "system",
            "exec": "",
            "desktop_id": "",
        })
    return rows


def _flatpak_programs():
    if not shutil.which("flatpak"):
        return []
    rows = []
    out = _run(["flatpak", "list", "--app", "--columns=application,name,version"])
    for line in out.splitlines():
        parts = [p for p in line.split("\t") if p != ""] or line.split()
        if len(parts) < 2:
            continue
        rows.append({
            "id": "flatpak:%s" % parts[0],
            "kind": "flatpak",
            "package": parts[0],
            "name": parts[1],
            "version": parts[2] if len(parts) > 2 else "",
            "summary": "",
            "user_owned": True,
            "group": "system",
            "exec": "",
            "desktop_id": "",
        })
    return rows


def _signature():
    """بصمة سريعة: تتغير عند إضافة أو حذف ملف .desktop أو تغيّر قاعدة الحزم."""
    parts = []
    for d in desktop_dirs():
        try:
            parts.append("%s:%d" % (d, int(os.path.getmtime(d))))
        except OSError:
            parts.append(d)
    for f in ("/var/lib/dpkg/status", "/var/lib/apt/extended_states"):
        try:
            parts.append("%s:%d" % (f, int(os.path.getmtime(f))))
        except OSError:
            pass
    return "|".join(parts)


def collect(use_cache=True):
    """يرجع قائمتين: تطبيقات المستخدم (.desktop) وكل حزم النظام."""
    cache = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                         "input-gestures", "programs.json")
    if use_cache and os.path.exists(cache):
        try:
            with open(cache, encoding="utf-8") as fh:
                blob = json.load(fh)
            if (time.time() - blob.get("when", 0) < 6 * 3600
                    and blob.get("signature") == _signature()):
                return blob["user"], blob["system"]
        except (OSError, ValueError, KeyError):
            pass
    user = desktop_programs()
    system = _apt_programs() + _snap_programs() + _flatpak_programs()
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w", encoding="utf-8") as fh:
            json.dump({"when": time.time(), "signature": _signature(),
                       "user": user, "system": system},
                      fh, ensure_ascii=False)
    except OSError:
        pass
    return user, system


def doctor():
    """تقرير تشخيصي: أي مجلدات .desktop قُرئت، وكم تطبيق، ولماذا استُبعد الباقي."""
    dirs = desktop_dirs()
    entries = desktop_entries()
    owners = _owners([e["path"] for e in entries.values() if e["path"].startswith("/usr/")])
    user, system = collect(use_cache=False)
    kept = {r["desktop_id"] for r in user}
    skipped = []
    for entry in entries.values():
        if entry["desktop_id"] in kept:
            continue
        pkg = owners.get(entry["path"], "")
        skipped.append({"desktop_id": entry["desktop_id"], "name": entry["name_ar"] or entry["name"],
                        "path": entry["path"], "package": pkg,
                        "reason": "حزمة من صميم النظام" if is_system_package(pkg) else "مخفي/NoDisplay"})
    return {"dirs": dirs, "desktop_files": len(entries), "user_apps": len(user),
            "system_packages": len(system), "kept": sorted(kept), "skipped": skipped}
