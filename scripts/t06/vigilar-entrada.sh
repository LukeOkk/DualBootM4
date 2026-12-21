#!/bin/bash
# Sale (y despierta a Claude) en cuanto aparece un archivo nuevo en windows-compartido/entrada/; imprime los nuevos.
E=/home/deck/dualbootm4-tareas/windows-compartido/entrada
antes=$(ls "$E" | grep -v latido | sort)
while :; do
  sleep 5
  ahora=$(ls "$E" | grep -v latido | sort)
  nuevos=$(comm -13 <(echo "$antes") <(echo "$ahora"))
  if [ -n "$nuevos" ]; then sleep 3; echo "$nuevos"; exit 0; fi
done
