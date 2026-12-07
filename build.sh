#!/usr/bin/env bash
# Build a patched mtd3 (squashfs "VENDOR" partition) image from YOUR OWN dump of it.
#
#   ./build.sh mtd3_original.bin out_dir [--no-ui] [-- extra args for tools/patch_elf.py]
#
# Needs: Linux or WSL, squashfs-tools (unsquashfs/mksquashfs with xz), python3 with
# pillow + pyelftools (pip install -r requirements.txt). Set PYTHON=... to use another interpreter.
set -euo pipefail
umask 000

PART_SIZE=$((0xa90000))                 # size of the mtd3 partition on the MB140 SPI flash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"

[ $# -ge 2 ] || { sed -n '2,8p' "$0"; exit 1; }
SRC="$(realpath "$1")"; OUT="$(realpath -m "$2")"; shift 2
UI=1
if [ "${1:-}" = "--no-ui" ]; then UI=0; shift; fi
[ "${1:-}" = "--" ] && shift
PATCH_ARGS=("$@")

for t in unsquashfs mksquashfs; do command -v $t >/dev/null || { echo "missing $t (apt install squashfs-tools)"; exit 1; }; done
[ "$(head -c4 "$SRC")" = "hsqs" ] || { echo "$SRC is not a little-endian squashfs image"; exit 1; }

mkdir -p "$OUT"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
echo "== unpacking $SRC"
unsquashfs -q -d "$W/root" "$SRC" >/dev/null
[ -f "$W/root/aurora.elf" ] || { echo "aurora.elf not found - is this the mtd3 (VENDOR) partition?"; exit 1; }

echo "== patching aurora.elf"
"$PY" "$HERE/tools/patch_elf.py" "$W/root/aurora.elf" "$W/aurora.elf" -q "${PATCH_ARGS[@]}"
cp "$W/aurora.elf" "$W/root/aurora.elf.new"
chmod --reference="$W/root/aurora.elf" "$W/root/aurora.elf.new"
touch -r "$W/root/aurora.elf" "$W/root/aurora.elf.new"
mv "$W/root/aurora.elf.new" "$W/root/aurora.elf"

if [ $UI = 1 ]; then
  echo "== theming dynamic_ui (takes a few minutes)"
  "$PY" "$HERE/ui/build_ui.py" "$W/root/dynamic_ui" "$W/ui"
  for f in dali_img.bin dali_img.txt; do
    cp "$W/ui/$f" "$W/root/dynamic_ui/$f.new"
    chmod --reference="$W/root/dynamic_ui/$f" "$W/root/dynamic_ui/$f.new"
    touch -r "$W/root/dynamic_ui/$f" "$W/root/dynamic_ui/$f.new"
    mv "$W/root/dynamic_ui/$f.new" "$W/root/dynamic_ui/$f"
  done
fi

printf 'mb140-panda-tvpatch build %s\n' "$(date -u +%F)" > "$W/root/TVPATCH"
chmod 644 "$W/root/TVPATCH"; touch -r "$W/root/aurora.elf" "$W/root/TVPATCH"

echo "== packing squashfs"
mksquashfs "$W/root" "$W/new.sqfs" -comp xz -b 131072 -noappend -all-root -no-xattrs -quiet -no-progress
SZ=$(stat -c %s "$W/new.sqfs")
[ "$SZ" -le "$PART_SIZE" ] || { echo "image too big: $SZ > $PART_SIZE"; exit 1; }
cp "$W/new.sqfs" "$OUT/mtd3_patched.bin"
head -c $((PART_SIZE - SZ)) /dev/zero | tr '\0' '\377' >> "$OUT/mtd3_patched.bin"

echo "== verifying"
unsquashfs -q -d "$W/check" "$OUT/mtd3_patched.bin" >/dev/null
cmp "$W/check/aurora.elf" "$W/aurora.elf"
diff <(cd "$W/root" && find . | sort) <(cd "$W/check" && find . | sort)
unsquashfs -q -d "$W/orig" "$SRC" >/dev/null
echo "changed files (expected: aurora.elf, dali_img.bin/.txt, new TVPATCH):"
diff -rq --no-dereference "$W/orig" "$W/check" | sed 's/^/  /' || true
echo
echo "OK: $OUT/mtd3_patched.bin  ($(stat -c %s "$OUT/mtd3_patched.bin") bytes, squashfs $SZ, free $((PART_SIZE - SZ)))"
sha256sum "$OUT/mtd3_patched.bin"
