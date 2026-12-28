#!/bin/sh
# تثبيت Input Gestures للمستخدم الحالي بدون صلاحيات مدير
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
DEST="${DEST:-$HOME/.local}"

mkdir -p "$DEST/lib/input-gestures" "$DEST/bin" "$DEST/share/applications" \
         "$DEST/share/icons/hicolor/scalable/apps" "$DEST/share/doc/input-gestures"

rm -rf "$DEST/lib/input-gestures/input_gestures"
cp -r "$HERE/input_gestures" "$DEST/lib/input-gestures/"
cp "$HERE/README.ar.md" "$DEST/share/doc/input-gestures/"
cp "$HERE/input-gestures.desktop" "$DEST/share/applications/"
cp "$HERE/input-gestures.svg" "$DEST/share/icons/hicolor/scalable/apps/"

cat > "$DEST/bin/input-gestures" <<EOF
#!/bin/sh
PYTHONPATH="$DEST/lib/input-gestures\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONPATH
exec python3 -m input_gestures "\$@"
EOF
chmod 755 "$DEST/bin/input-gestures"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DEST/share/applications" 2>/dev/null || true

echo "تم التثبيت في $DEST"
echo "شغّله بالأمر: $DEST/bin/input-gestures"
echo "أو من قائمة البرامج باسم Input Gestures"
