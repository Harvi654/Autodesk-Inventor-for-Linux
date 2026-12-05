#!/bin/bash
# Phase 0: install system prerequisites.
#
#   Arch Linux and derivatives (pacman), Debian / Ubuntu and derivatives
#   (apt), Fedora (dnf): official repositories only, and only the libraries
#   this project's own Wine needs plus the tools the scripts use - Wine itself
#   comes from get-wine.sh, not from the distribution.
# DXVK is downloaded later by rebuild-prefix.sh from the official DXVK GitHub
# release and checked against a pinned SHA-256.
#
# Run as your normal user (NOT with sudo) - it calls sudo for pacman itself.
#
# Usage: bash scripts/phase0-setup.sh

set -euo pipefail
source "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/lib/common.sh"

[ "$EUID" -ne 0 ] || die "run this as your normal user, not root/sudo"

gpu_devices() {
    local devices vendor id found=0
    if devices="$(lspci 2>/dev/null | grep -Ei 'vga|3d|display')"; then
        printf '%s\n' "$devices"
        return
    fi
    for vendor in "${INV_DRM_DIR:-/sys/class/drm}"/card*/device/vendor; do
        [ -r "$vendor" ] && IFS= read -r id < "$vendor" || continue
        case "$id" in
            0x10de) echo "DRM: NVIDIA" ;;
            0x1002) echo "DRM: AMD" ;;
            0x8086) echo "DRM: Intel" ;;
            *) continue ;;
        esac
        found=1
    done
    if [ "$found" -eq 0 ]; then
        warn "GPU: unknown (lspci and DRM sysfs did not identify a GPU)"
    fi
}

if [ "$INV_DISTRO" = debian ] || [ "$INV_DISTRO" = fedora ]; then
    _STEPS=2
    # Libraries this project's Wine (WoW64, 64-bit host only) loads, found
    # with ldd/dlopen names on Ubuntu 24.04; tools used by the scripts.
    if [ "$INV_DISTRO" = debian ]; then
        # the t64 name only when apt has a version of it to install: a
        # repository for a newer release (issue #93: a LabVIEW repo for
        # Ubuntu 24.04 on Debian 12) makes the name known without one, and
        # "apt-cache show" then succeeds anyway
        t64() {
            local cand
            cand="$(apt-cache policy "${1}t64" 2>/dev/null | awk '$1 == "Candidate:" {print $2; exit}')"
            if [ -n "$cand" ] && [ "$cand" != "(none)" ]; then echo "${1}t64"; else echo "$1"; fi
        }
        PKGS=(
            libx11-6 libxext6 libxcomposite1 libxcursor1 libxfixes3 libxi6 libxinerama1
            libxrandr2 libxrender1 libxxf86vm1 libxkbcommon0 libxkbregistry0
            libvulkan1 mesa-vulkan-drivers vulkan-tools libegl1 libgl1 libwayland-client0 libwayland-egl1
            libfreetype6 libfontconfig1 "$(t64 libgnutls30)" "$(t64 libasound2)" libpulse0 libdbus-1-3
            libkrb5-3 libgssapi-krb5-2 libgstreamer1.0-0 libgstreamer-plugins-base1.0-0
            libsdl2-2.0-0 libudev1 libusb-1.0-0 "$(t64 libcups2)" libpcsclite1 "$(t64 libv4l-0)" libodbc2
            python3 p7zip-full rsync curl xz-utils zstd cabextract unzip imagemagick
            xdg-utils desktop-file-utils libnotify-bin git
            fonts-liberation fonts-noto-core fonts-dejavu-core
        )
        step "Installing packages (apt)..."
        sudo env DEBIAN_FRONTEND=noninteractive apt-get update
        sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${PKGS[@]}"
    else
        PKGS=(
            libX11 libXext libXcomposite libXcursor libXfixes libXi libXinerama libXrandr libXrender
            libXxf86vm libxkbcommon vulkan-loader mesa-vulkan-drivers vulkan-tools mesa-libEGL mesa-libGL
            libwayland-client libwayland-egl freetype fontconfig gnutls alsa-lib pulseaudio-libs dbus-libs
            krb5-libs gstreamer1 gstreamer1-plugins-base SDL2 systemd-libs libusb1 cups-libs pcsc-lite-libs libv4l unixODBC
            python3 p7zip p7zip-plugins rsync curl xz zstd cabextract unzip ImageMagick
            xdg-utils desktop-file-utils libnotify git
            liberation-fonts google-noto-sans-fonts dejavu-sans-fonts
        )
        step "Installing packages (dnf)..."
        sudo dnf install -y "${PKGS[@]}"
    fi
    # only when no Vulkan device runs on NVIDIA's own driver yet (#47: the
    # warning came with the proprietary driver installed)
    GPU="$(gpu_devices)"
    if grep -qi nvidia <<<"$GPU" &&
       ! vulkaninfo --summary 2>/dev/null | grep -Eq 'driverName *= *NVIDIA *$'; then
        warn "NVIDIA GPU: install the proprietary driver with your distribution's tool"
        warn "(Ubuntu: sudo ubuntu-drivers install) - Mesa's Vulkan does not cover it"
    fi
    step "Summary"
    command -v vulkaninfo >/dev/null && info "$(vulkaninfo --summary 2>/dev/null | grep -m3 -E 'deviceName|driverName' | sed 's/^ *//' | tr '\n' ' ')"
    info "Wine: this project's own (scripts/get-wine.sh)"
    exit 0
fi
[ "$INV_DISTRO" = arch ] || die "unsupported distribution (supported: Arch, Debian/Ubuntu, Fedora) - see /etc/os-release"

_STEPS=2

step "Installing packages from the official repos..."
# The same libraries as the Debian/Fedora lists: what winum (WoW64, 64-bit
# host libraries only) loads, and the tools the scripts use. No system Wine,
# no 32-bit (lib32-*) packages, so [multilib] is not needed; the build tools
# of the former own Wine build are gone too (docs/archive/own-wine-build/).
PKGS=(
    libx11 libxext libxcomposite libxcursor libxfixes libxi libxinerama libxrandr libxrender
    libxxf86vm libxkbcommon vulkan-icd-loader vulkan-tools mesa libglvnd wayland
    freetype2 fontconfig gnutls alsa-lib libpulse dbus krb5 gstreamer gst-plugins-base-libs
    sdl2 systemd-libs libusb libcups pcsclite v4l-utils unixodbc
    python 7zip rsync curl xz zstd cabextract unzip imagemagick
    xdg-utils desktop-file-utils libnotify git
    ttf-liberation noto-fonts ttf-dejavu
)
# Vulkan driver for the GPU(s) present. Skipped for NVIDIA if any nvidia utils
# package is already installed (nvidia-open / -beta / -470xx setups differ).
GPU="$(gpu_devices)"
if [ -n "$GPU" ]; then while IFS= read -r g; do info "GPU: ${g#*: }"; done <<<"$GPU"; fi
if grep -qi nvidia <<<"$GPU" && ! pacman -Qq 2>/dev/null | grep -cE '^nvidia.*utils' >/dev/null; then
    PKGS+=(nvidia-utils)
fi
grep -qiE 'amd|radeon' <<<"$GPU" && PKGS+=(vulkan-radeon)
grep -qi intel <<<"$GPU" && PKGS+=(vulkan-intel)
# Only what is missing (pacman -T lists the packages not installed). With
# everything there the system is left alone: no update the user did not ask
# for (external review 2026-11-29, item 2.3).
mapfile -t MISSING < <(pacman -T "${PKGS[@]}" 2>/dev/null || true)
if [ ${#MISSING[@]} -eq 0 ]; then
    ok "all packages are installed - the system is not updated"
else
    info "missing: ${MISSING[*]}"
    # -Syu: Arch does not support installing from an outdated package
    # database (packages replaced on the mirrors give 404), so the missing
    # packages come with a full system update - which needs a yes.
    if pacman -Qq 2>/dev/null | grep -qE '^nvidia-[0-9]+xx-dkms$'; then
        warn "your NVIDIA driver comes from the AUR ($(pacman -Qq | grep -E '^nvidia-[0-9]+xx-dkms$')): if the kernel is updated,"
        warn "update the driver too (e.g. yay -Syu) and reboot - check with: nvidia-smi"
    fi
    if [ -n "${INV_NONINTERACTIVE:-}" ]; then
        # no terminal to ask in (the graphical installer): the user runs it
        die "these packages need a system update (pacman -Syu), which the installer does not start on its own.
    Run this in a terminal, then start the installation again:
    sudo pacman -Syu --needed ${MISSING[*]}"
    fi
    info "installing them needs a full system update (pacman -Syu); pacman asks before it changes anything"
    sudo pacman -Syu --needed "${MISSING[@]}"
fi

step "Summary"
command -v vulkaninfo >/dev/null && info "$(vulkaninfo --summary 2>/dev/null | grep -m3 -E 'deviceName|driverName' | sed 's/^ *//' | tr '\n' ' ')"
info "Wine: this project's own (scripts/get-wine.sh)"
