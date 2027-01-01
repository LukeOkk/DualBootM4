# Qué debe detectar la prueba antes de tocar una EFI

- Un modelo equivocado, un firmware diferente, dos discos ambiguos, el GUID del volumen en vez del de partición, un cargador anterior desconocido o una ESP ajena. Ninguno permite activar el cambio.
- Una imagen truncada, datos de Mu alterados, cambios en los archivos tras preparar, configuración previa en la EFI que eclipse las variables y una copia interrumpida. La ruta activa se sustituye al final. Una restauración solo afecta a nuestros archivos verificados.
- Un puerto ocupado, cable invertido, PHY caliente, fallo de alimentación, error de entrenamiento, GPT ilegible o colas sin confirmar. No entrar en Mu sin el registro U4NV completo ni reutilizar la memoria DMA.
- Tablas DART excluidas de la memoria de Mu, ADT o firmware solapados, límites insuficientes, reserva de la CPU equivocada o ventana de 16 MiB insuficiente. La simulación comprueba direcciones, secuencia, SID y las 128 entradas MSI.
- Vigilante desactivado antes del huésped, vigilancia duplicada en el proxy, caducidad aun con actividad, alimentación de un segundo canal o de una sesión ya cerrada. Se comprueban ambos canales con registros simulados.
- Arranque accidental desde el SSD interno, sobrescritura de WinPE o de los registros, bucle de reinicios y pérdida del proxy. El modo de prueba requiere macOS por defecto, un SSD en el puerto trasero 1 y un respaldo verificado.
- Vídeo sin salida HDMI o con 30 bits, falta de USB HID, fallo antes o después de Mu y pérdida del SSD tras arrancar solo se descartan con una prueba física.
