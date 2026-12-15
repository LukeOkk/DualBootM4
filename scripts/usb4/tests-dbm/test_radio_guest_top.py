# DualBootM4: política guest-top de la reserva NWH2 (J773g, valores medidos el 15-dic-2026).
from aura import windows_radio_j773g as r

PB, MS, MSA = 0x10001374000, 0x3df54c000, 0x400000000
# Carveouts reales alrededor del top del invitado y de PhysTop (ADT de la unidad).
RANGES = [(PB, 0x3df554000, "region-id-24"), (0x103e08c8000, 0x2070000, "region-id-4"),
          (0x103fffc0000, 0x40000, "region-id-81")]


def test_phys_top_is_blocked_by_iboot_carveout():
    d = r.derive_reservation(PB, MS, MSA, RANGES, "phys-top")
    assert not d["ok"] and d["blocking"] == ["region-id-81"]


def test_guest_top_carves_from_guest_ram_and_trims():
    d = r.derive_reservation(PB, MS, MSA, RANGES, "guest-top")
    assert d["ok"], d
    assert d["base"] == 0x103e08b0000 and d["size"] == 0x10000
    assert d["guest_top"] == 0x103e08a0000 and d["guest_top_trim"] == 0x20000
    # Contrato DART_HANDOFF.md: guarda de 16 KiB sobre el top reducido, alineado, dentro de DRAM.
    assert d["base"] >= d["guest_top"] + 0x4000 and d["base"] % 0x4000 == 0
    assert d["base"] + d["size"] <= (PB & ~0xFFFFFFFF) + MSA
    assert d["blocking"] == []          # region-id-24 es la RAM del sistema, no un conflicto


def test_guest_top_still_refuses_a_real_carveout():
    bad = RANGES + [(0x103e08b8000, 0x4000, "region-id-99")]
    d = r.derive_reservation(PB, MS, MSA, bad, "guest-top")
    assert not d["ok"] and d["blocking"] == ["region-id-99"]


def test_other_policies_report_no_trim():
    assert r.derive_reservation(PB, MS, MSA, RANGES, "phys-top")["guest_top_trim"] == 0
