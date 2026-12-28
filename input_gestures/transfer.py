"""تصدير واستيراد الاختصارات في ملف JSON واضح."""

import json
import os
import time

FILE_KIND = "input-gestures-shortcuts"
FILE_VERSION = 1


def _entry(sc):
    return {
        "source": sc.provider_id,
        "source_label": sc.source_label,
        "schema": sc.schema,
        "path": sc.path or "",
        "key": sc.key,
        "kind": sc.kind,
        "title": sc.title,
        "accel": sc.accel or "",
        "name": sc.extra.get("name", "") if sc.extra else "",
        "command": sc.extra.get("command", "") if sc.extra else "",
    }


def build_payload(shortcuts, app_version="1.0.5"):
    items = [_entry(sc) for sc in shortcuts if sc.accel and sc.editable]
    return {
        "kind": FILE_KIND,
        "file_version": FILE_VERSION,
        "app_version": app_version,
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "count": len(items),
        "shortcuts": items,
    }


def write_file(path, shortcuts, app_version="1.0.5"):
    payload = build_payload(shortcuts, app_version)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    return payload


def read_file(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data


def validate(data):
    """يرجع (صحيح؟، رسالة الخطأ)."""
    if not isinstance(data, dict):
        return False, "الملف ليس ملف اختصارات بصيغة JSON صحيحة."
    if data.get("kind") != FILE_KIND:
        return False, "الملف لا يحمل بصمة «%s»." % FILE_KIND
    if int(data.get("file_version", 0)) > FILE_VERSION:
        return False, "إصدار الملف أحدث من إصدار البرنامج."
    items = data.get("shortcuts")
    if not isinstance(items, list) or not items:
        return False, "لا يوجد أي اختصار في الملف."
    for item in items:
        if not isinstance(item, dict) or "accel" not in item:
            return False, "أحد العناصر ناقص الحقل accel."
    return True, ""


def summarize(data, current):
    """ملخص للعرض قبل الاستيراد: العدد وعدد ما يتعارض مع الاختصارات الحالية."""
    from . import accel as A

    used = {}
    for sc in current:
        if sc.accel:
            used.setdefault(A.norm_for_compare(sc.accel), []).append(sc)
    conflicts = []
    for item in data.get("shortcuts", []):
        key = A.norm_for_compare(item.get("accel", ""))
        if not key:
            continue
        others = used.get(key, [])
        if others:
            conflicts.append({
                "accel": item.get("accel", ""),
                "title": item.get("title") or item.get("key") or "",
                "with": [o.title or o.key for o in others],
            })
    return {"count": len(data.get("shortcuts", [])), "conflicts": conflicts}


def apply(store, providers, data, mode, snapshot_entries):
    """يطبّق ملفًا مستوردًا. mode: merge أو replace. يرجع تقريرًا."""
    from gi.repository import GLib

    from . import accel as A

    gnome = next((p for p in providers if p.id == "gnome"), None)
    custom = next((p for p in providers if p.id == "custom"), None)
    orca = next((p for p in providers if p.id == "orca"), None)
    store.snapshot(snapshot_entries)
    store.begin_batch()

    current = []
    for provider in providers:
        try:
            current.extend(provider.shortcuts())
        except Exception:
            pass
    index = {}
    for sc in current:
        index[(sc.provider_id, sc.schema or "", sc.path or "", sc.key or "", sc.title or "")] = sc

    applied, added, skipped = 0, 0, []
    for item in data.get("shortcuts", []):
        accel = item.get("accel") or ""
        if not accel:
            continue
        source = item.get("source")
        key = (source, item.get("schema") or "", item.get("path") or "",
               item.get("key") or "", item.get("title") or "")
        target = index.get(key)
        try:
            if source == "custom":
                if target is not None:
                    if item.get("name"):
                        custom.edit_meta(target, name=item["name"],
                                         command=item.get("command") or None)
                    custom.set_accel(target, accel)
                else:
                    custom.add(item.get("name") or item.get("title") or "اختصار مستورد",
                               item.get("command") or "", accel)
                    added += 1
                applied += 1
            elif source == "gnome" and target is not None:
                gnome.set_accel(target, accel)
                applied += 1
            elif source == "orca" and orca is not None and orca.available():
                orca.set_accel(target or type("S", (), {
                    "extra": {"command": item.get("key") or item.get("title")},
                    "title": item.get("title") or ""})(), accel)
                applied += 1
            else:
                skipped.append(item.get("title") or item.get("key") or "?")
        except Exception as exc:  # عنصر واحد فاشل لا يوقف الباقي
            skipped.append("%s (%s)" % (item.get("title") or item.get("key"), exc))

    cleared = 0
    if mode == "replace":
        keep = {(i.get("source"), i.get("schema") or "", i.get("path") or "",
                 i.get("key") or "", i.get("title") or "") for i in data.get("shortcuts", [])}
        for sc in current:
            if not sc.accel or not sc.editable:
                continue
            if (sc.provider_id, sc.schema or "", sc.path or "", sc.key or "",
                    sc.title or "") in keep:
                continue
            try:
                if sc.provider_id == "custom" and hasattr(custom, "delete"):
                    custom.delete(sc)
                else:
                    provider = next((p for p in providers if p.id == sc.provider_id), None)
                    if provider is not None:
                        provider.set_accel(sc, "")
                cleared += 1
            except Exception:
                pass
    store.end_batch(label="استيراد اختصارات (%s)" % ("دمج" if mode == "merge" else "استبدال الكل"),
                    source="import")
    return {"applied": applied, "added": added, "cleared": cleared, "skipped": skipped}
