"""Pruebas de host de lanzar_extras (sin Mac): python3 -I test_lanzar_extras.py"""
import os, sys, tempfile, unittest, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lanzar_extras as X

class Pm:
    voltage_states1_sram = [900000, 790, 1080000, 790, 1476000, 795, 1860000, 840, 2172000, 885, 2496000, 930, 2808000, 1005, 2892000, 1005]
    voltage_states5_sram = [912000, 790, 1260000, 790, 1512000, 790, 1800000, 820, 2088000, 845, 2352000, 865, 2616000, 890, 2868000, 910,
                            3096000, 945, 3300000, 980, 3468000, 985, 3624000, 1000, 3756000, 1030, 3876000, 1060, 3936000, 1060, 3984000, 1060,
                            4044000, 1060, 4104000, 1060, 4416000, 1125, 4464000, 1125]

class Proxy:
    def __init__(self): self.st = {0: 1, 1: 4}; self.calls = []
    def cpufreq_get_cluster_hz(self, i):
        lad = Pm.voltage_states1_sram if i == 0 else Pm.voltage_states5_sram
        return lad[2 * (self.st[i] - 1)] * 1000
    def cpufreq_set_cluster_pstate(self, i, s): self.calls.append((i, s)); self.st[i] = s; return 0

class U: adt = {"/arm-io/pmgr": Pm()}
class Hv:
    def __init__(self): self.p = Proxy(); self.u = U()

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.f = os.path.join(self.d, "fecha-hal.armar"); self.log = []
    def test_absent(self):
        self.assertIsNone(X.consume_date_marker(self.f, self.log.append))
    def test_consumed_once(self):
        open(self.f, "w").write("1799409600\n")
        self.assertEqual(X.consume_date_marker(self.f, self.log.append, now=0), 1799409600)
        self.assertFalse(os.path.exists(self.f))
        self.assertTrue(os.path.exists(self.f + ".consumido-19700101T000000Z"))
        self.assertIsNone(X.consume_date_marker(self.f, self.log.append))
        self.assertEqual(X.epoch_bytes(1799409600), struct.pack("<Q", 1799409600))
    def test_invalid_is_consumed_without_mark(self):
        open(self.f, "w").write("mañana")
        self.assertIsNone(X.consume_date_marker(self.f, self.log.append, now=0))
        self.assertFalse(os.path.exists(self.f))
    def test_out_of_range(self):
        open(self.f, "w").write("1000")
        self.assertIsNone(X.consume_date_marker(self.f, self.log.append, now=0))
    def test_cpufreq_flag(self):
        flag = os.path.join(self.d, "cpufreq-fijo.on")
        hv = Hv()
        self.assertIsNone(X.maybe_cpufreq(hv, flag, self.log.append))
        self.assertEqual(hv.p.calls, [])
        open(flag, "w").write("")
        r = X.maybe_cpufreq(hv, flag, self.log.append)
        self.assertEqual(r["ECPU0"], (1, 6, 6, True)); self.assertEqual(r["PCPU0"], (4, 12, 12, True))
    def test_cpufreq_logs_raw_register(self):
        flag = os.path.join(self.d, "cpufreq-fijo.on"); open(flag, "w").write("")
        hv = Hv(); reads = []
        def read64(a):
            reads.append(a)
            if a == 0x211E20020: raise RuntimeError("fallo simulado")
            return 0x8000000000000001
        hv.p.read64 = read64
        r = X.maybe_cpufreq(hv, flag, self.log.append)
        self.assertEqual(r["PCPU0"], (4, 12, 12, True))          # un fallo de lectura no para el cambio
        self.assertEqual(set(reads), {0x210E20020, 0x211E20020})
        self.assertTrue(any("ECPU0 registro 0x210e20020 crudo antes=0x8000000000000001" in m for m in self.log))
        self.assertFalse(any("PCPU0 registro" in m for m in self.log))   # sin lecturas válidas no se registra nada
    def test_cpufreq_never_raises(self):
        flag = os.path.join(self.d, "cpufreq-fijo.on"); open(flag, "w").write("")
        class Bad: p = None; u = None; adt = None
        self.assertIsNone(X.maybe_cpufreq(Bad(), flag, self.log.append))

if __name__ == "__main__":
    unittest.main(verbosity=1)
