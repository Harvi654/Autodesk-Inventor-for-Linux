# README note used until v0.4.5 (retired 2026-12-05)

Shown under "The easy way: one command" from 2026-12-05 until v0.4.5 was tagged: v0.4.4, which `get.sh` took, did not know the Create Installer the README described.

> **Until v0.4.5 is released (December 2026):** the newest release,
> v0.4.4, does not know the Create Installer yet - it skips it and stops
> with "no Autodesk download found". Take the development state instead,
> which this README describes:
>
> ```bash
> export INV_CHANNEL=main
> ```
> ```bash
> bash <(curl -fsSL https://raw.githubusercontent.com/Harvi654/Autodesk-Inventor-for-Linux/main/get.sh)
> ```
>
> If you already ran `get.sh` and it stopped there, switch the existing
> copy to the development state and start the installer again:
>
> ```bash
> git -C ~/inventor-on-linux checkout main && git -C ~/inventor-on-linux pull --ff-only
> ```
> ```bash
> bash ~/inventor-on-linux/scripts/install-gui.sh
> ```
>
> The step-by-step way below (`git clone`) already uses the development
> state. After v0.4.5, **Inventor on Linux - Setup** keeps such a copy
> up to date with `git pull`.
