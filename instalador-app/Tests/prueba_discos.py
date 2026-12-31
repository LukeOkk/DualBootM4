"""Pruebas sin privilegios. Todas las lecturas de dispositivos se simulan."""
import errno
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motor"))
import motor as m


class Lectura(unittest.TestCase):
    def test_permiso(self):
        for error in (errno.EPERM, errno.EACCES):
            with self.subTest(error=error), patch.object(m.os, "open", side_effect=OSError(error, "denegado")):
                with self.assertRaises(m.Fallo) as resultado:
                    m.comprueba_lectura("disk7", "el disco externo")
                self.assertIn("Acceso total al disco", resultado.exception.detalle)
                self.assertIn("Probar sin instalar", resultado.exception.detalle)

    def test_desconexion(self):
        with patch.object(m.os, "open", side_effect=OSError(errno.ENXIO, "desconectado")):
            with self.assertRaises(m.Fallo) as resultado:
                m.comprueba_lectura("disk8", "el disco externo")
            self.assertNotIn("Acceso total", resultado.exception.detalle)
            self.assertIn("conexión", resultado.exception.detalle)

    def test_no_abre_particiones_ni_rutas_desconocidas(self):
        with patch.object(m.os, "open") as abrir:
            for nombre in (None, "", "disk7s1", "/dev/disk0"):
                with self.assertRaises(m.Fallo):
                    m.comprueba_lectura(nombre, "el disco")
            abrir.assert_not_called()

    def test_solo_lectura(self):
        for gpt in (True, False):
            bloque = bytearray(4096)
            if gpt:
                bloque[512:520] = b"EFI PART"
            with patch.object(m.os, "open", return_value=100) as abrir, patch.object(m.os, "close") as cerrar, \
                    patch.object(m.os, "pread", return_value=bloque) as leer:
                self.assertEqual(m.comprueba_lectura("disk8", "el disco externo"), gpt)
                abrir.assert_called_once_with("/dev/rdisk8", os.O_RDONLY)
                leer.assert_called_once_with(100, 4096, 0)
                cerrar.assert_called_once_with(100)

    def test_lectura_incompleta(self):
        with patch.object(m.os, "open", return_value=101), patch.object(m.os, "close") as cerrar, \
                patch.object(m.os, "pread", return_value=b""):
            with self.assertRaisesRegex(m.Fallo, "incompleta"):
                m.comprueba_lectura("disk0", "el disco interno")
            cerrar.assert_called_once_with(101)


def pareja(disco, contenedor):
    return [
        {"DeviceIdentifier": disco, "Partitions": [
            {"DeviceIdentifier": disco + "s3"}, {"DeviceIdentifier": disco + "s4", "VolumeName": m.ESP}]},
        {"DeviceIdentifier": contenedor, "APFSPhysicalStores": [{"DeviceIdentifier": disco + "s3"}],
         "APFSVolumes": [{"DeviceIdentifier": contenedor + "s2", "VolumeName": m.ETIQUETA}]},
    ]


class Arranque(unittest.TestCase):
    def consulta(self, discos):
        with patch.object(m, "info", return_value={"Internal": True, "APFSPhysicalStores": [{"APFSPhysicalStore": "disk0s2"}]}), \
                patch.object(m, "plist", return_value={"AllDisksAndPartitions": discos}), \
                patch.object(m, "salida", return_value=b"/dev/disk3s2\n"):
            return m.arranque_actual()

    def test_imagen_con_las_mismas_etiquetas(self):
        a = self.consulta(pareja("disk5", "disk9") + pareja("disk0", "disk3"))
        self.assertEqual((a["volumen"], a["esp"]), ("disk3s2", "disk0s4"))
        self.assertTrue(a["predeterminado"])
        self.assertFalse(a["ambiguo"])

    def test_solo_imagen(self):
        a = self.consulta(pareja("disk5", "disk9") + [{"DeviceIdentifier": "disk0", "Partitions": [{"DeviceIdentifier": "disk0s2"}]}])
        self.assertIsNone(a["volumen"])
        self.assertIsNone(a["esp"])
        self.assertFalse(a["predeterminado"])

    def test_no_adivina_entre_dos_esp(self):
        discos = pareja("disk0", "disk3")
        discos[0]["Partitions"].append({"DeviceIdentifier": "disk0s6", "VolumeName": m.ESP})
        self.assertTrue(self.consulta(discos)["ambiguo"])

    def test_volumen_uuid_del_sistema_elegido(self):
        director = object.__new__(m.Director)
        director.prueba = False
        candidatos = [{"Name": m.ETIQUETA, "Roles": ["System"], "DeviceIdentifier": n, "APFSVolumeUUID": uuid}
                      for n, uuid in [("disk3s2", "interno"), ("disk9s2", "imagen")]]
        with patch.object(m, "arranque_actual", return_value={"volumen": "disk3s2"}), \
                patch.object(m, "plist", return_value={"Containers": [{"Volumes": candidatos}]}):
            self.assertEqual(director.volumen_arranque(), "interno")


if __name__ == "__main__":
    unittest.main()
