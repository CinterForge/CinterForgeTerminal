#!/bin/sh
# This script and its exact checksums are signed inside the Installer package.
# Copy only data, never execute files from the disk image. Install the shared
# read-only seed before Installer changes the application. No user files touched.
set -eu
umask 022
fail() { echo "[CinterForge Installer] $*" >&2; exit 1; }
[ "${3:-/}" = / ] || fail 'Install CinterForge Terminal on the startup volume.'
script_dir=$(/usr/bin/dirname "$0")
source=''
# Installer supplies the original package path in its arguments/environment.
# Do not scan other mounted volumes or use a network fallback.
for package in "${1:-}" "${PACKAGE_PATH:-}"; do
    [ -n "$package" ] || continue
    candidate=$(/usr/bin/dirname "$package")/Catalog
    if [ -d "$candidate" ] && [ ! -L "$candidate" ]; then source=$candidate; break; fi
done
[ -n "$source" ] || fail 'Catalog missing beside installer; open the package on the intact disk image.'
key=$(/bin/cat "$script_dir/catalog-id")
case "$key" in *[!0-9a-f]*|'') fail 'Invalid signed Catalog identity';; esac
[ "${#key}" = 64 ] || fail 'Invalid signed Catalog identity'
root='/Library/Application Support/CinterForge/OfflineCatalogs'
# Do not follow symlinks into an arbitrary location while running as root.
for dir in '/Library' '/Library/Application Support' '/Library/Application Support/CinterForge' "$root"; do
    [ ! -L "$dir" ] || fail "Redirected directory: $dir"
    if [ ! -e "$dir" ]; then /bin/mkdir -m 755 "$dir"; fi
    [ -d "$dir" ] && [ "$(/usr/bin/stat -f '%u' "$dir")" = 0 ] || fail "Unsafe directory: $dir"
    case "$dir" in */CinterForge|*/OfflineCatalogs)
        mode=$(/usr/bin/stat -f '%Lp' "$dir")
        [ "$((0$mode & 022))" = 0 ] || fail "Writable shared Catalog directory: $dir";;
    esac
done
work=$(/usr/bin/mktemp -d "$root/Install-XXXXXXXX")
destination="$root/$key"
cleanup() {
    if [ -d "$work/Previous" ] && [ ! -e "$destination" ]; then /bin/mv "$work/Previous" "$destination"; fi
    /bin/rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
/bin/mkdir -m 755 "$work/Catalog" "$work/Catalog/Packs" "$work/Catalog/Templates"
while IFS='|' read -r checksum name; do
    # The list is generated from the signed app's inventory. Check again at
    # the privileged boundary, and hash the copied file, not its source.
    case "$name" in cinterforge_catalog_metadata.json|Packs/*.jpg|Templates/*.jpg) ;; *) fail "Unexpected Catalog path: $name";; esac
    case "$name" in *..*|*\\*|*' '*|*'|'*) fail "Unsafe Catalog path: $name";; esac
    leaf=${name##*/}
    case "$leaf" in *[!A-Za-z0-9._-]*|.*|'') fail "Unsafe Catalog filename: $leaf";; esac
    parent=$(/usr/bin/dirname "$name")
    [ ! -L "$source/$parent" ] && [ ! -L "$source/$name" ] && [ -f "$source/$name" ] || fail "Missing or redirected Catalog file: $name"
    /usr/bin/install -m 644 "$source/$name" "$work/Catalog/$name"
    actual=$(/usr/bin/shasum -a 256 "$work/Catalog/$name")
    [ "${actual%% *}" = "$checksum" ] || fail "Catalog checksum mismatch: $name"
done < "$script_dir/catalog-files"
[ ! -L "$destination" ] || fail 'Redirected installed Catalog'
if [ -e "$destination" ]; then
    [ -d "$destination" ] || fail 'Invalid installed Catalog location'
    /bin/mv "$destination" "$work/Previous"
fi
/bin/mv "$work/Catalog" "$destination"
echo "[CinterForge Installer] Verified offline Catalog $key installed."
