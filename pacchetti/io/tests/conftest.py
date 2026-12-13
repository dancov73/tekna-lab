from __future__ import annotations

import os
from pathlib import Path

import pytest

from tva_io.sintetici import genera_video


@pytest.fixture(autouse=True)
def dok_senza_rete(monkeypatch):
    """Il cloud di Tekna Dok: nelle prove mai la rete vera né il portachiavi vero del sistema."""
    from tva_io import dok

    def rete_vietata(*_):
        raise AssertionError("nelle prove non si va nel cloud di Dok")

    memoria = dok.PortachiaviInMemoria()
    monkeypatch.setattr(dok, "trasporto_urllib", rete_vietata)
    monkeypatch.setattr(dok.PortachiaviDiSistema, "leggi", lambda self: memoria.leggi())
    monkeypatch.setattr(dok.PortachiaviDiSistema, "scrivi", lambda self, valore: memoria.scrivi(valore))
    monkeypatch.setattr(dok.PortachiaviDiSistema, "cancella", lambda self: memoria.cancella())


@pytest.fixture
def crea_video(tmp_path: Path):
    def crea(nome: str, pts: list[int], **opzioni) -> Path:
        return genera_video(tmp_path / nome, pts, **opzioni)

    return crea


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    return tmp_path / "cache"


@pytest.fixture
def campione_reale() -> Path:
    """Il file a 465 fps della sessione 01, dalla cartella privata dei campioni."""
    cartella = os.environ.get("TEKNA_CAMPIONI")
    percorso = Path(cartella or "") / "Anonimo_Main720-480_20260928_154211.mp4"
    if not cartella or not percorso.is_file():
        pytest.skip("campione reale non disponibile (TEKNA_CAMPIONI)")
    return percorso
