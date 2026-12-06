# Autodesk downloads and unpacked install images, for scripts/install.sh.
#
# Sourced after common.sh (info, warn, COMMON_DIR). Needs CACHE (where
# downloads are unpacked) and REQ_MEDIA_GB (requirements.env) set by the
# caller.

kind_of() {   # product | update | ""
    python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import odis; print(odis.image_kind(sys.argv[2]) or "")' \
        "$COMMON_DIR" "$1" 2>/dev/null || true
}

# A folder that is (or contains, a few levels down) an install image or update
find_image() {
    local d="$1" m
    [ -n "$(kind_of "$d")" ] && { echo "$d"; return; }
    while IFS= read -r m; do
        m="$(dirname "$(dirname "$m")")"            # .../IMAGE/manifest/app.inventor.xml
        [ -n "$(kind_of "$m")" ] && { echo "$m"; return; }
    done < <(find "$d" -maxdepth 4 -path '*/manifest/app.inventor.xml' 2>/dev/null)
    while IFS= read -r m; do
        m="$(dirname "$m")"
        [ -n "$(kind_of "$m")" ] && { echo "$m"; return; }
    done < <(find "$d" -maxdepth 3 \( -name setup.xml -o -name bundleManifest.xml \) 2>/dev/null)
    return 0
}

# Updates an install image carries: Autodesk's Create Installer puts the
# updates chosen for a deployment into a folder at the image's top
# (Inventor_2027.2_Update.exe) and its Setup.exe runs them after the product.
# The folder's name changes from build to build: WF5/ in two images of
# 2026-12-03/04, GWB/ in a third from the same download (2026-12-05), 1A2/
# in a Revit image, Q1S/ in an AutoCAD one - so any top-level folder counts;
# the file's pattern is the product's (INV_UPDATE_GLOB, common.sh: Inventor
# 'Inventor_*_Update.exe', AutoCAD 'AutoCAD_*_Update.exe'). Oldest first.
image_updates() {   # IMAGE -> paths (none when the image carries no update)
    find "$1" -mindepth 2 -maxdepth 2 -type f -iname "${INV_UPDATE_GLOB:-Inventor_*_Update.exe}" 2>/dev/null | sort -V
    return 0
}

# The updates of IMAGE still to install, unpacked: one also given on the
# command line (the same download in DLGROUPS, or its unpacked image in
# UPDATES, both set by install.sh) is left out, so it is not installed twice.
# The product's short name for messages (common.sh sets INV_PRODUCT_NAME).
_media_product() { local n="${INV_PRODUCT_NAME:-Autodesk Inventor}"; printf '%s' "${n#Autodesk }"; }

image_updates_to_add() {   # IMAGE -> unpacked update images
    local f img u given
    while IFS= read -r f; do
        if [ -n "${DLGROUPS[$(download_group "$f")]+x}" ]; then continue; fi
        img="$(unpack "$f")"
        if [ -z "$img" ]; then
            warn "skipped (not an update of $(_media_product)): ${f#"$1"/}"
            continue
        fi
        given=0
        for u in "${UPDATES[@]}"; do
            if [ "$u" = "$img" ]; then given=1; fi
        done
        if [ "$given" -eq 1 ]; then continue; fi
        info "update in the image: ${f#"$1"/}" >&2
        echo "$img"
    done < <(image_updates "$1")
    return 0
}

download_group() {   # ..._db_001_002.exe -> ..._db
    local name
    name="$(basename "${1%.*}")"
    echo "${name%_[0-9][0-9][0-9]_[0-9][0-9][0-9]}"
}

media_stamp() {
    python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import odis; print(odis.media_stamp(sys.argv[2:]))' \
        "$COMMON_DIR" "$@"
}

# Unpack Autodesk .exe/.7z downloads (7-Zip self-extractors) into one folder
# in $CACHE and print the install image in it ("" when it is not one).
#
# Browser download = a small ..._001_002.exe (the self-extractor) plus
# ..._002_002.7z (the data): only the .7z is unpacked, the .exe adds
# nothing. Given only the .exe, the .7z next to it is used. An unpacked
# copy is reused only while it still holds an image: one without (an
# interrupted or wrong unpack from an earlier run, issue #47) is unpacked
# again instead of being skipped on every run.
unpack() (
    local group dest f img parts=() f7=() out stamp old_stamp lock
    group="$(download_group "$1")"
    dest="$CACHE/$group"
    for f in "$@"; do case "${f,,}" in *.7z) f7+=("$f") ;; esac; done
    if [ ${#f7[@]} -eq 0 ]; then
        for f in "$@"; do
            while IFS= read -r out; do
                [ "$(download_group "$out")" = "$group" ] && f7+=("$out")
            done < <(find "$(dirname "$f")" -maxdepth 1 -type f -iname '*.7z' 2>/dev/null | sort)
        done
        if [ ${#f7[@]} -gt 0 ]; then
            mapfile -t f7 < <(printf '%s\n' "${f7[@]}" | sort -u)
        fi
    fi
    if [ ${#f7[@]} -gt 0 ]; then parts=("${f7[@]}"); else parts=("$@"); fi
    mkdir -p "$CACHE" || return 1
    exec {lock}>"$dest.lock" || return 1
    flock "$lock" || return 1
    stamp="$(media_stamp "${parts[@]}")" || return 1
    if [ -f "$dest/.unpacked" ]; then
        img="$(find_image "$dest")"
        if [ -z "$img" ]; then
            warn "$dest holds no install image (an earlier unpack was incomplete) - unpacking again"
        else
            IFS= read -r old_stamp < "$dest/.unpacked" || old_stamp=""
            if [ "$old_stamp" = "$stamp" ]; then echo "$img"; return 0; fi
            info "cached media stamp differs - unpacking again" >&2
        fi
    fi
    rm -rf "$dest" || return 1
    mkdir -p "$dest" || return 1
    for f in "${parts[@]}"; do
        info "unpacking $(basename "$f") (several minutes, up to ${REQ_MEDIA_GB} GB)" >&2
        if ! out="$(7z x -y -o"$dest" "$f" 2>&1)"; then
            # a .7z that does not unpack is a real problem (damaged or
            # incomplete download, full disk); an .exe that is not a 7-Zip
            # archive (e.g. Autodesk's web "Install" .exe) is just not ours
            case "${f,,}" in
                *.7z) warn "7-Zip could not unpack $(basename "$f"): $(printf '%s\n' "$out" | grep -E -i 'error|cannot|unsupported|space' | head -3 | tr '\n' ' ')" ;;
            esac
            rm -rf "$dest"
            return 0
        fi
    done
    img="$(find_image "$dest")"
    if [ -z "$img" ]; then
        rm -rf "$dest"
        return 0
    fi
    if [ "$(media_stamp "${parts[@]}")" != "$stamp" ]; then
        warn "download changed while unpacking - try again"
        rm -rf "$dest"
        return 1
    fi
    printf '%s\n' "$stamp" > "$dest/.unpacked.tmp" && mv -f "$dest/.unpacked.tmp" "$dest/.unpacked" || return 1
    echo "$img"
)
