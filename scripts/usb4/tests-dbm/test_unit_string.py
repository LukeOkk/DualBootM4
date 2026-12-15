# DualBootM4: funciones de los endpoints del puerto 0 leídas de AAPL,unit-string (15-dic-2026).
import os
import pytest
from aura import t8132_pcie as tp

ADT = "/home/deck/dualbootm4-tareas/t06/j773g-adt.bin"


class Node:
    def __init__(self, props, unit=None):
        self.props, self.unit = props, unit


def test_unit_string_parsing():
    assert tp._unit_string(Node({"AAPL,unit-string": b"00000001\x00"})) == 1
    assert tp._unit_string(Node({"AAPL,unit-string": b"00000000"})) == 0
    assert tp._unit_string(Node({})) is None
    assert tp._unit_string(Node({"AAPL,unit-string": b"zz"})) is None


@pytest.mark.skipif(not os.path.exists(ADT), reason="ADT real no disponible")
def test_real_adt_radio_functions():
    from aura.adt import load_adt
    layout = tp.decode_from_adt(load_adt(open(ADT, "rb").read()))
    eps = {e.name: e.function for P in layout.ports if P.bridge for e in P.bridge.endpoints}
    assert eps == {"wlan": 0, "bluetooth-pcie": 1, "lan-1gb": 0}
