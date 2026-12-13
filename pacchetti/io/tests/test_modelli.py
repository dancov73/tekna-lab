from __future__ import annotations

import hashlib
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from tva_io.modelli import (
    MODELLI_DEL_CORPO,
    MODELLO_PERSONE,
    MODELLO_PUNTI,
    RETI_DEI_PUNTI,
    ErroreModello,
    installa_archivio,
    installato,
    modelli_mancanti,
    modello_della_rete,
    percorso_modello,
    rete_del_modello,
    scarica_modello,
)


def _archivio(tmp_path: Path, contenuto: bytes, nome_dentro: str = "20230831/x/end2end.onnx"):
    """Un archivio finto con dentro un «modello» di pochi byte, e la sua scheda con le impronte giuste."""
    archivio = tmp_path / "finto.zip"
    with zipfile.ZipFile(archivio, "w") as zip_:
        zip_.writestr("20230831/x/pipeline.json", "{}")
        zip_.writestr(nome_dentro, contenuto)
    modello = replace(
        MODELLO_PUNTI,
        byte=archivio.stat().st_size,
        sha256=hashlib.sha256(archivio.read_bytes()).hexdigest(),
        byte_modello=len(contenuto),
        sha256_modello=hashlib.sha256(contenuto).hexdigest(),
    )
    return modello, archivio


def test_dall_archivio_esce_solo_il_modello(tmp_path: Path) -> None:
    modello, archivio = _archivio(tmp_path, b"pesi finti")
    cartella = tmp_path / "modelli"
    percorso = installa_archivio(modello, archivio, cartella)
    assert percorso == percorso_modello(modello, cartella)
    assert percorso.read_bytes() == b"pesi finti"
    assert [p.name for p in percorso.parent.iterdir()] == ["end2end.onnx"]


def test_un_archivio_diverso_da_quello_atteso_non_si_apre(tmp_path: Path) -> None:
    modello, archivio = _archivio(tmp_path, b"pesi finti")
    cartella = tmp_path / "modelli"
    with pytest.raises(ErroreModello, match="non è quello atteso"):
        installa_archivio(replace(modello, sha256="0" * 64), archivio, cartella)
    with pytest.raises(ErroreModello, match="non è quello atteso"):
        installa_archivio(replace(modello, sha256_modello="0" * 64), archivio, cartella)
    assert not percorso_modello(modello, cartella).exists()
    assert not list(cartella.rglob("*.parte"))


def test_un_archivio_senza_modello_si_rifiuta(tmp_path: Path) -> None:
    modello, archivio = _archivio(tmp_path, b"pesi finti", nome_dentro="20230831/x/altro.onnx")
    with pytest.raises(ErroreModello, match="non trovo il modello"):
        installa_archivio(modello, archivio, tmp_path / "modelli")


def test_mancano_finche_non_ci_sono_tutti_interi(tmp_path: Path) -> None:
    assert modelli_mancanti(tmp_path) == list(MODELLI_DEL_CORPO)
    primo = percorso_modello(MODELLI_DEL_CORPO[0], tmp_path)
    primo.parent.mkdir(parents=True)
    primo.write_bytes(b"a meta")  # un file del peso sbagliato non conta
    assert modelli_mancanti(tmp_path) == list(MODELLI_DEL_CORPO)


def test_scaricare_da_un_indirizzo_e_installare(tmp_path: Path, monkeypatch) -> None:
    modello, archivio = _archivio(tmp_path, b"pesi finti")
    chiesti = []

    def apri(indirizzo: str, timeout: float):
        chiesti.append(indirizzo)
        return archivio.open("rb")

    monkeypatch.setattr("urllib.request.urlopen", apri)
    passi = []
    cartella = tmp_path / "modelli"
    percorso = scarica_modello(modello, cartella, avanzamento=lambda *passo: passi.append(passo))
    assert chiesti == [modello.indirizzo]
    assert modello.indirizzo.startswith("https://download.openmmlab.com/")
    assert modello.indirizzo.endswith(".zip")
    assert percorso is not None and percorso.read_bytes() == b"pesi finti"
    assert passi[-1] == (modello.byte, modello.byte)
    assert not list(cartella.rglob("*.parte"))


def test_scaricamento_fermato_non_lascia_niente(tmp_path: Path, monkeypatch) -> None:
    modello, archivio = _archivio(tmp_path, b"pesi finti")
    monkeypatch.setattr("urllib.request.urlopen", lambda indirizzo, timeout: archivio.open("rb"))
    cartella = tmp_path / "modelli"
    assert scarica_modello(modello, cartella, annulla=lambda: True) is None
    assert not percorso_modello(modello, cartella).exists()
    assert not list(cartella.rglob("*.parte"))


def test_senza_rete_lo_dice(tmp_path: Path, monkeypatch) -> None:
    def apri(indirizzo: str, timeout: float):
        raise OSError("rete non raggiungibile")

    monkeypatch.setattr("urllib.request.urlopen", apri)
    with pytest.raises(ErroreModello, match="non riesco a scaricare"):
        scarica_modello(MODELLO_PUNTI, tmp_path)


def test_le_reti_dei_punti_si_chiamano_come_firmano_i_loro_punti() -> None:
    nomi = [rete_del_modello(m) for m in RETI_DEI_PUNTI]
    # La rete di partenza firma come sempre («rtmpose-m»): le sessioni di prima restano giuste.
    assert nomi == ["rtmpose-m", "rtmpose-m 384×288", "rtmpose-l 384×288", "rtmpose-x 384×288"]
    assert all(modello_della_rete(nome) is m for nome, m in zip(nomi, RETI_DEI_PUNTI, strict=True))
    assert modello_della_rete("rete finta") is None
    # Ognuna con il suo archivio e le sue impronte, tutte da OpenMMLab.
    assert len({m.sha256 for m in RETI_DEI_PUNTI}) == len({m.sha256_modello for m in RETI_DEI_PUNTI}) == 4
    assert all(m.indirizzo.startswith("https://download.openmmlab.com/") for m in RETI_DEI_PUNTI)


def test_mancano_quelli_chiesti(tmp_path: Path) -> None:
    grande = RETI_DEI_PUNTI[2]
    assert modelli_mancanti(tmp_path, (grande, MODELLO_PERSONE)) == [grande, MODELLO_PERSONE]
    percorso = percorso_modello(MODELLO_PERSONE, tmp_path)
    percorso.parent.mkdir(parents=True)
    with open(percorso, "wb") as file:
        file.truncate(MODELLO_PERSONE.byte_modello)  # il peso giusto: per il programma c'è
    assert installato(MODELLO_PERSONE, tmp_path) and not installato(grande, tmp_path)
    assert modelli_mancanti(tmp_path, (grande, MODELLO_PERSONE)) == [grande]
