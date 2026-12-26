# Sourced via BASH_ENV in non-interactive shells inside a code-swarm-space session.
# Preserves headless execution when CODE_SWARM_HEADLESS=1 or DISPLAY was deliberately unset.
if [ "${CODE_SWARM_HEADLESS:-0}" = 1 ]; then
 unset DISPLAY
elif [ -z "${DISPLAY:-}" ] && [ -n "${CODE_SWARM_SPACE_DISPLAY:-}" ]; then
 export DISPLAY="$CODE_SWARM_SPACE_DISPLAY"
fi
