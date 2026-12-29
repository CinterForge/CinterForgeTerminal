#!/bin/sh
# Signed installer: authenticate the media's Catalog data, install it as the
# current desktop user into the ordinary native Catalog. Never write a second
# system-wide Catalog or use root privileges to modify the user's filesystem.
set -eu
fail() { echo "[CinterForge Installer] $*" >&2; exit 1; }
[ "${3:-/}" = / ] || fail 'Install CinterForge Terminal on the startup volume.'
script_dir=$(/usr/bin/dirname "$0")
source=''
for package in "${1:-}" "${PACKAGE_PATH:-}"; do
    [ -n "$package" ] || continue
    candidate=$(/usr/bin/dirname "$package")/Catalog
    if [ -d "$candidate" ] && [ ! -L "$candidate" ]; then source=$candidate; break; fi
done
[ -n "$source" ] || fail 'Catalog missing beside installer; open the package on the intact disk image.'
key=$(/bin/cat "$script_dir/catalog-id")
case "$key" in *[!0-9a-f]*|'') fail 'Invalid signed Catalog identity';; esac
[ "${#key}" = 64 ] || fail 'Invalid signed Catalog identity'
# Installer itself runs as root, possibly with a different administrator's
# authorization. Resolve the actual desktop session, not the authorizing admin.
user=$(/usr/bin/stat -f '%Su' /dev/console)
case "$user" in ''|root|loginwindow|_* ) fail 'Sign in to the macOS desktop before installing.';; esac
uid=$(/usr/bin/id -u "$user")
[ "$uid" -gt 0 ] || fail 'No non-root desktop user available.'
checksums=$(/bin/cat "$script_dir/catalog-files")
[ -n "$checksums" ] || fail 'Missing signed Catalog inventory'
# Only the signed script and signed checksum list are passed to the user shell.
# sudo -H obtains the selected account's home from the OS account database.
/usr/bin/sudo -n -H -u "$user" -- /bin/sh -s -- "$source" "$checksums" "$key" <<'USER_INSTALL'
set -eu
umask 022
fail() { echo "[CinterForge Installer] $*" >&2; exit 1; }
source=$1
checksums=$2
key=$3
case "$HOME" in /*) ;; *) fail 'Invalid desktop user home';; esac
root="$HOME/Library/Application Support/CinterForge"
catalog="$root/Catalog"
scratch="$root/Intermediates/CinterForgeTerminal/PluginSync"
# Inspect ancestors before any writes; never follow a redirected catalog.
for path in "$catalog/Packs" "$catalog/Templates" "$scratch"; do
    dir=$path
    while [ "$dir" != / ]; do
        [ ! -L "$dir" ] || fail "Redirected directory: $dir"
        [ ! -e "$dir" ] || [ -d "$dir" ] || fail "Invalid directory: $dir"
        dir=$(/usr/bin/dirname "$dir")
    done
done
/bin/mkdir -p "$scratch"
work=$(/usr/bin/mktemp -d "$scratch/CatalogInstall-XXXXXXXX")
trap '/bin/rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
/bin/mkdir "$work/Catalog" "$work/Catalog/Packs" "$work/Catalog/Templates"
printf '%s\n' "$checksums" > "$work/Checksums"
# Validate and copy every input before modifying any installed Catalog member.
while IFS='|' read -r checksum name; do
    case "$name" in cinterforge_catalog_metadata.json|Packs/*.jpg|Templates/*.jpg) ;; *) fail "Unexpected Catalog path: $name";; esac
    case "$name" in *..*|*\\*|*' '*|*'|'*) fail "Unsafe Catalog path: $name";; esac
    leaf=${name##*/}
    case "$leaf" in *[!A-Za-z0-9._-]*|.*|'') fail "Unsafe Catalog filename: $leaf";; esac
    case "$checksum" in *[!0-9a-f]*|'') fail 'Invalid signed Catalog checksum';; esac
    [ "${#checksum}" = 64 ] || fail 'Invalid signed Catalog checksum'
    parent=$(/usr/bin/dirname "$name")
    [ ! -L "$source/$parent" ] && [ ! -L "$source/$name" ] && [ -f "$source/$name" ] || fail "Missing or redirected Catalog file: $name"
    target="$catalog/$name"
    [ ! -L "$target" ] && { [ ! -e "$target" ] || [ -f "$target" ]; } || fail "Unsafe installed Catalog file: $target"
    /usr/bin/install -m 644 "$source/$name" "$work/Catalog/$name"
    actual=$(/usr/bin/shasum -a 256 "$work/Catalog/$name")
    [ "${actual%% *}" = "$checksum" ] || fail "Catalog checksum mismatch: $name"
done < "$work/Checksums"
[ -f "$work/Catalog/cinterforge_catalog_metadata.json" ] || fail 'Missing signed Catalog metadata'
/bin/mkdir -p "$catalog/Packs" "$catalog/Templates"
promote() {
    name=$1
    target="$catalog/$name"
    if [ -f "$target" ] && /usr/bin/cmp -s "$work/Catalog/$name" "$target"; then return; fi
    /bin/mv -f "$work/Catalog/$name" "$target"
}
while IFS='|' read -r checksum name; do
    [ "$name" = cinterforge_catalog_metadata.json ] || promote "$name"
done < "$work/Checksums"
# Metadata is the commit marker; unrelated user files remain untouched.
promote cinterforge_catalog_metadata.json
echo "[CinterForge Installer] Verified Catalog $key installed: $catalog"
USER_INSTALL
