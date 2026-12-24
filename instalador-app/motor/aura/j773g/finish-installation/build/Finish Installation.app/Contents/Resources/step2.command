#!/bin/bash
# Runs the J773g 1TR kit in this Terminal window.
here=$(cd "${0%/*}" && pwd)
kit="$here/../../../aura-j773g/j773g-1tr.sh"
if /bin/bash "$kit" --check; then
    echo
    /bin/bash "$kit"
fi
echo
echo "Para repetir: bash $kit --check   |   bash $kit"
exec /bin/bash
