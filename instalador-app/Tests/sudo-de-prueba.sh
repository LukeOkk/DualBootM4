#!/bin/sh
# Hace de sudo en las pruebas: lee la contraseña de la entrada, acepta solo «clave de prueba» y ejecuta la orden.
[ "$1|$2|$3|$4|$5" = "-S|-k|-p||--" ] || { echo "argumentos inesperados: $*" >&2; exit 9; }
shift 5
IFS= read -r clave
[ "$clave" = "clave de prueba" ] || { echo "Sorry, try again." >&2; exit 1; }
exec "$@" < /dev/null
