#!/bin/sh
set -eu
. /usr/share/debconf/confmodule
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
