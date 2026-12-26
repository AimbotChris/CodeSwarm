#!/bin/sh
set -eu
media=$(awk '$2=="/cdrom" {print $1; exit}' /proc/mounts)
media=$(readlink -f "$media")
[ -b "$media" ] || { echo 'Cannot identify installation medium; automatic setup stopped.' >&2; exit 1; }
name=${media##*/}
if [ -f "/sys/class/block/$name/partition" ]; then name=$(basename "$(dirname "$(readlink -f "/sys/class/block/$name")")"); fi
printf '/dev/%s\n' "$name" > /run/code-swarm-install-medium
if [ ! -e /usr/bin/list-devices.code-swarm-original ]; then
 mv /usr/bin/list-devices /usr/bin/list-devices.code-swarm-original
 cat > /usr/bin/list-devices <<'WRAPPER'
#!/bin/sh
if [ "$#" = 1 ] && [ "$1" = disk ]; then
 medium=$(cat /run/code-swarm-install-medium)
 /usr/bin/list-devices.code-swarm-original "$@" | while IFS= read -r dev; do
  [ "$(readlink -f "$dev")" = "$medium" ] || printf '%s\n' "$dev"
 done
else
 exec /usr/bin/list-devices.code-swarm-original "$@"
fi
WRAPPER
 chmod 755 /usr/bin/list-devices
fi

# Personalized ISO early-preseed (strictly no-op on plain public ISOs).
BUNDLE=/cdrom/code-swarm-enrollment.tar
if [ -f "$BUNDLE" ] && [ ! -L "$BUNDLE" ]; then
 ident=$(tar -xOf "$BUNDLE" identity.json 2>/dev/null || true)
 if [ -n "$ident" ]; then
  . /usr/share/debconf/confmodule
  json_str() {
   printf '%s\n' "$ident" | awk -v key="\"$1\"" '
    index($0, key) {
     sub(/^[^:]*:[[:space:]]*"/, "");
     sub(/"[[:space:]]*,?[[:space:]]*$/, "");
     print; exit
    }'
  }
  json_bool() {
   printf '%s\n' "$ident" | awk -v key="\"$1\"" '
    index($0, key) {
     sub(/^[^:]*:[[:space:]]*/, "");
     sub(/[[:space:]]*,?[[:space:]]*$/, "");
     print; exit
    }'
  }

  cs_user=$(json_str username)
  cs_pwhash=$(json_str password_hash)
  if [ -n "$cs_user" ] && [ -n "$cs_pwhash" ]; then
   db_set passwd/username "$cs_user"
   db_fset passwd/username seen true
   db_set passwd/user-fullname "Code Swarm owner"
   db_fset passwd/user-fullname seen true
   db_set passwd/user-password-crypted "$cs_pwhash"
   db_fset passwd/user-password-crypted seen true
   db_fset passwd/user-password seen true
   db_fset passwd/user-password-again seen true
  fi

  # Opt-in single-internal-disk unattended install: strictly fail closed unless count == 1.
  if [ "$(json_bool unattended_single_disk)" = "true" ]; then
   disks=$(list-devices disk)
   count=$(printf '%s\n' "$disks" | awk 'NF{n++} END{print n+0}')
   if [ "$count" = 1 ]; then
    target_disk=$(printf '%s\n' "$disks" | awk 'NF{print; exit}')
    db_set partman-auto/disk "$target_disk"
    db_fset partman-auto/disk seen true
    db_set partman-auto/method regular
    db_fset partman-auto/method seen true
    db_set partman-auto/choose_recipe atomic
    db_fset partman-auto/choose_recipe seen true
    db_set partman-partitioning/confirm_write_new_label true
    db_fset partman-partitioning/confirm_write_new_label seen true
    db_set partman/choose_partition finish
    db_fset partman/choose_partition seen true
    db_set partman/confirm true
    db_fset partman/confirm seen true
    db_set partman/confirm_nooverwrite true
    db_fset partman/confirm_nooverwrite seen true
    db_set finish-install/reboot_in_progress note
    db_fset finish-install/reboot_in_progress seen true
   else
    logger -t code-swarm "Unattended single-disk install refused: detected $count non-USB disks; falling back to interactive partitioning."
   fi
  fi
 fi
fi
