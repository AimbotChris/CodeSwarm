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
 medium=$(cat /run/code-swarm-install-medium) || exit 1
 devices=$(/usr/bin/list-devices.code-swarm-original "$@") || exit 1
 printf '%s\n' "$devices" | while IFS= read -r dev; do
  [ -n "$dev" ] || continue
  [ "$(readlink -f "$dev")" = "$medium" ] || printf '%s\n' "$dev"
 done
else
 exec /usr/bin/list-devices.code-swarm-original "$@"
fi
WRAPPER
 chmod 755 /usr/bin/list-devices
fi

# Personalized ISO early-preseed (strictly no-op on plain public ISOs).
rm -f /run/code-swarm-single-disk
BUNDLE=/cdrom/code-swarm-enrollment.tar
if [ -f "$BUNDLE" ] && [ ! -L "$BUNDLE" ]; then
 ident=$(tar -xOf "$BUNDLE" identity.json 2>/dev/null || true)
 if [ -n "$ident" ]; then
  . /usr/share/debconf/confmodule
  # The remaster normalizes validated identity fields, one key per line.
  cs_user=$(printf '%s\n' "$ident" | sed -n 's/^  "username": "\([a-z_][a-z0-9_-]*\)",\{0,1\}$/\1/p')
  cs_pwhash=$(printf '%s\n' "$ident" | sed -n 's/^  "password_hash": "\([$][65y][$][A-Za-z0-9.\/$+=_-]*\)",\{0,1\}$/\1/p')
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

  # No target selection during hardware discovery. Recheck at partman.
  if printf '%s\n' "$ident" | grep -Eq '^  "unattended_single_disk": true,?$'; then
   (umask 077; : > /run/code-swarm-single-disk)
  fi
 fi
fi
