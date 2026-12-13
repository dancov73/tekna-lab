"""Libreria dei dispositivi su disco."""

from tva_core import ProfiloDispositivo
from tva_io import elenca_dispositivi, elimina_dispositivo, salva_dispositivo


def test_libreria(tmp_path):
    uno = ProfiloDispositivo("abc1", "Telefono B", 1920, 1080, 240.0)
    due = ProfiloDispositivo("abc2", "Telefono A", 1280, 720, 480.0, "grandangolo", 2.0)
    salva_dispositivo(uno, tmp_path)
    salva_dispositivo(due, tmp_path)
    (tmp_path / "rotto.json").write_text("{")
    assert [p.nome for p in elenca_dispositivi(tmp_path)] == [
        "Telefono A — grandangolo, 1280×720, 480 fps, zoom 2×",
        "Telefono B — principale, 1920×1080, 240 fps",
    ]
    elimina_dispositivo("abc1", tmp_path)
    assert [p.id for p in elenca_dispositivi(tmp_path)] == ["abc2"]
    assert elenca_dispositivi(tmp_path / "manca") == []
