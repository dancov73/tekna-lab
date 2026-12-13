"""La scrittura «tutto o niente» e la sostituzione che riprova (su Windows un antivirus o OneDrive tengono
aperto il file per un attimo)."""

import os

import pytest

from tva_io import scrittura


def test_scrive_tutto_e_non_lascia_il_provvisorio(tmp_path):
    percorso = tmp_path / "prova.json"
    percorso.write_text("vecchio", encoding="utf-8")
    assert scrittura.scrivi_testo(percorso, "nuovo è\n") == percorso
    assert percorso.read_text(encoding="utf-8") == "nuovo è\n"
    assert [f.name for f in tmp_path.iterdir()] == ["prova.json"]


def test_se_il_file_e_occupato_per_un_attimo_riprova(tmp_path, monkeypatch):
    percorso, chiamate = tmp_path / "prova.json", []
    vero = os.replace

    def occupato_due_volte(origine, destinazione):
        chiamate.append(origine)
        if len(chiamate) < 3:
            raise PermissionError(13, "il file è usato da un altro processo")
        vero(origine, destinazione)

    monkeypatch.setattr(scrittura.os, "replace", occupato_due_volte)
    monkeypatch.setattr(scrittura, "PAUSA_S", 0.0)
    scrittura.scrivi_testo(percorso, "nuovo")
    assert len(chiamate) == 3 and percorso.read_text(encoding="utf-8") == "nuovo"


def test_se_resta_occupato_il_vecchio_resta_e_il_provvisorio_sparisce(tmp_path, monkeypatch):
    percorso = tmp_path / "prova.json"
    percorso.write_text("vecchio", encoding="utf-8")

    def sempre_occupato(origine, destinazione):
        raise PermissionError(13, "il file è usato da un altro processo")

    monkeypatch.setattr(scrittura.os, "replace", sempre_occupato)
    monkeypatch.setattr(scrittura, "PAUSA_S", 0.0)
    with pytest.raises(PermissionError):
        scrittura.scrivi_testo(percorso, "nuovo")
    assert percorso.read_text(encoding="utf-8") == "vecchio"
    assert [f.name for f in tmp_path.iterdir()] == ["prova.json"]
