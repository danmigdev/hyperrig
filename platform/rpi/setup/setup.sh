#!/bin/sh
# Sets up a Raspberry Pi 4 with a Blokas Pisound for HyperRig, from a fresh Raspberry Pi OS Lite (64-bit). Everything that is
# changed on the Pi is changed here, so that a blank card and this script give the same Pi again. It can be run more than once.
#
#     sh setup.sh report      what the Pi is: model, memory, system, kernel, sound cards. Changes nothing.
#     sudo sh setup.sh base   the packages, the Pisound's overlay, the rights for real-time sound, the processor's governor
#     sudo sh setup.sh rt     Raspberry Pi's real-time kernel, when the system has a package of it; the stock kernel stays installed
#     sudo sh setup.sh stock  back to the stock kernel
#
# After `base` or `rt` the Pi has to be restarted. Nothing here has been run on a Pi yet: each step says what it found and did.
set -eu

CONFIG=/boot/firmware/config.txt
PACKAGES="alsa-utils libasound2-dev build-essential git rt-tests"
RT_KERNEL=linux-image-rpi-v8-rt

say() { printf '%s\n' "$*"; }

report() {
    say "model:   $(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
    say "memory:  $(awk '/MemTotal/ {printf "%.1f GB", $2 / 1048576}' /proc/meminfo)"
    say "system:  $(. /etc/os-release && echo "$PRETTY_NAME"), $(dpkg --print-architecture 2>/dev/null || uname -m)"
    say "kernel:  $(uname -r) $(uname -v | grep -o 'PREEMPT[_A-Z]*' || true)"
    say "config:  $(grep -E '^(dtoverlay=pisound|kernel=|dtparam=audio)' "$CONFIG" 2>/dev/null | tr '\n' ' ')"
    say "cards:"
    if [ -r /proc/asound/cards ]; then sed 's/^/    /' /proc/asound/cards; else say "    none"; fi
    say "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unknown)"
    say "limits:  $(ulimit -r 2>/dev/null || echo '?') rtprio for $(id -un), groups: $(id -Gn)"
}

need_root() { [ "$(id -u)" = 0 ] || { say "this step changes the system: run it with sudo"; exit 1; }; }

line_in() {            # line_in FILE LINE: the line is in the file once, at its end if it was not there
    grep -qxF "$2" "$1" || { printf '%s\n' "$2" >> "$1"; say "added to $1: $2"; }
}

base() {
    need_root
    apt-get update
    # shellcheck disable=SC2086
    apt-get install -y --no-install-recommends $PACKAGES
    cp -n "$CONFIG" "$CONFIG.before-hyperrig"
    # a Pisound says what it is by itself and the system loads its overlay: the line is added only where the card is not there
    if grep -q pisound /proc/asound/cards 2>/dev/null; then say "the Pisound is there already: no overlay line added"; else line_in "$CONFIG" "dtoverlay=pisound"; fi
    # the sound of the Pi's own jack and HDMI is not used: one card, the Pisound
    if grep -q '^dtparam=audio=on' "$CONFIG"; then sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$CONFIG"; say "the Pi's own sound is switched off in $CONFIG"; fi
    # the rights a sound program needs to run before everything else and to keep its memory in place
    printf '@audio - rtprio 95\n@audio - memlock unlimited\n' > /etc/security/limits.d/95-hyperrig-audio.conf
    user=${SUDO_USER:-$(id -un)}
    usermod -a -G audio "$user"
    say "$user is in the group audio; real-time rights for that group are in /etc/security/limits.d/95-hyperrig-audio.conf"
    # the processor at its full clock always: a clock that moves makes the time of a block move
    cat > /etc/systemd/system/hyperrig-governor.service <<'UNIT'
[Unit]
Description=HyperRig: the processor's governor at performance

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do echo performance > "$g"; done'

[Install]
WantedBy=multi-user.target
UNIT
    systemctl daemon-reload
    systemctl enable --now hyperrig-governor.service
    say "done: restart the Pi, then 'sh setup.sh report' should list the card pisound"
}

rt() {
    need_root
    if ! apt-cache show "$RT_KERNEL" >/dev/null 2>&1; then
        say "this system has no package $RT_KERNEL: nothing changed"
        apt-cache search --names-only 'linux-image-rpi' | sed 's/^/    there is: /'
        exit 1
    fi
    apt-get install -y "$RT_KERNEL"
    image=$(ls /boot/firmware/kernel8_rt.img 2>/dev/null || true)
    if [ -z "$image" ]; then say "the package is installed but /boot/firmware/kernel8_rt.img is not there: nothing chosen"; exit 1; fi
    sed -i '/^kernel=/d' "$CONFIG"
    line_in "$CONFIG" "kernel=kernel8_rt.img"
    say "done: restart the Pi; 'uname -v' should then say PREEMPT_RT"
}

stock() {
    need_root
    sed -i '/^kernel=/d' "$CONFIG"
    say "the stock kernel is chosen again: restart the Pi"
}

case "${1:-}" in
    report) report ;;
    base) base ;;
    rt) rt ;;
    stock) stock ;;
    *) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
