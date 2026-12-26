#!/bin/sh
set -eu
. /usr/share/debconf/confmodule
# Require positive evidence of one fixed, writable, internal whole disk.
# Reject ambiguous topologies, including bridges and removable SD cards.
internal_disk() {
 disk=$(list-devices disk) || return 1
 case "$disk" in /dev/*) ;; *) return 1 ;; esac
 name=${disk##*/}
 [ "$disk" = "/dev/$name" ] && [ -b "$disk" ] || return 1
 block=/sys/class/block/$name
 path=$(readlink -f "$block") || return 1
 [ ! -e "$block/partition" ] && [ "$(cat "$block/removable")" = 0 ] &&
   [ "$(cat "$block/ro")" = 0 ] || return 1
 case "$path/" in */usb[0-9]*/*|*/thunderbolt*/*|*/virtual/*) return 1 ;; esac
 case "$name:$path" in
  nvme[0-9]*n[0-9]*:*/nvme/*|sd[a-z]*:*/ata[0-9]*/*) ;;
  mmcblk[0-9]*:*/mmc_host/*) [ "$(cat "$block/device/type")" = MMC ] || return 1 ;;
  *) return 1 ;;
 esac
 number=$(cat "$block/dev") || return 1
 [ -n "$number" ] || return 1
 printf '%s %s %s\n' "$disk" "$path" "$number"
}

if [ -f /cdrom/code-swarm-enrollment.tar ] && [ -f /run/code-swarm-single-disk ]; then
 rm -f /run/code-swarm-single-disk
 if first=$(internal_disk) && second=$(internal_disk) && [ "$first" = "$second" ]; then
  db_set partman-auto/disk "${first%% *}"
  db_fset partman-auto/disk seen true
  db_set partman-auto/method regular
  db_fset partman-auto/method seen true
  db_set partman-auto/choose_recipe atomic
  db_fset partman-auto/choose_recipe seen true
  db_set partman/choose_partition finish
  db_fset partman/choose_partition seen true
  for key in partman-partitioning/confirm_write_new_label partman/confirm partman/confirm_nooverwrite; do
   db_set "$key" true
   db_fset "$key" seen true
  done
  db_set finish-install/reboot_in_progress note
  db_fset finish-install/reboot_in_progress seen true
  exit 0
 fi
 logger -t code-swarm "Unattended install refused. Select a disk interactively."
fi

info=''
for disk in $(list-devices disk); do
 name=${disk##*/}
 model=$(tr -s ' \t\r\n' ' ' < "/sys/class/block/$name/device/model" 2>/dev/null | sed 's/^ //;s/ $//' || true)
 [ -n "$model" ] || model=unknown
 serial=$(tr -s ' \t\r\n' ' ' < "/sys/class/block/$name/device/serial" 2>/dev/null | sed 's/^ //;s/ $//' || true)
 [ -n "$serial" ] || serial=$(tr -s ' \t\r\n' ' ' < "/sys/class/block/$name/serial" 2>/dev/null | sed 's/^ //;s/ $//' || true)
 [ -n "$serial" ] || serial=unavailable
 sectors=$(cat "/sys/class/block/$name/size" 2>/dev/null || echo 0)
 gib=$((sectors / 2097152))
 info="$info $disk | $model | ${gib} GiB | serial: $serial;"
done
cat > /tmp/code-swarm-disks.templates <<'TEMPLATE'
Template: code-swarm/disks
Type: note
Description: Code Swarm OS — choose your installation disk carefully
 Available target disks: ${DISKS}
 .
 The detected installation medium is excluded from automatic disk discovery.
 Choose your target in the next partitioning screens. No disk has been selected
 for you. Writing partitions requires your final explicit confirmation.
 .
 If a disk serial is unavailable, verify its model and capacity independently.
TEMPLATE
debconf-loadtemplate code-swarm /tmp/code-swarm-disks.templates
db_subst code-swarm/disks DISKS "$info"
db_input critical code-swarm/disks || true
db_go
