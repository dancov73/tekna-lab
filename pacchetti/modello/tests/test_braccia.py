"""Il file delle braccia (MoBL-ARMS) scaricato da SimTK: se ne controlla l'impronta e se ne prendono solo
il modello con le due braccia e le forme delle ossa. Qui i file sono finti."""

import hashlib
import io
import zipfile
from dataclasses import replace

import pytest

from tva_modello import braccia
from tva_modello.braccia import braccia_estratte, estrai_braccia, riconosci
from tva_modello.installa import ErroreInstallazione


def _zip(voci: dict[str, bytes]) -> bytes:
    dati = io.BytesIO()
    with zipfile.ZipFile(dati, "w") as zip_:
        for nome, contenuto in voci.items():
            zip_.writestr(nome, contenuto)
    return dati.getvalue()


def _bimanuale() -> bytes:
    dentro = braccia.DENTRO
    return _zip(
        {
            f"{dentro}{braccia.MODELLO_DELLE_BRACCIA}": b"<OpenSimDocument/>",
            f"{dentro}Geometry/humerus.vtp": b"osso",
            f"{dentro}Geometry/humerus_mirror.vtp": b"osso specchiato",
            f"{dentro}Geometry/Left Collar Test.mix": b"non serve",
            f"{dentro}Geometry/../../fuori.vtp": b"non deve uscire",
            "Papers/Saul et al. 2015.pdf": b"articolo",
        }
    )


def _finto(monkeypatch, quale: str, dati: bytes) -> None:
    atteso = getattr(braccia, quale)
    monkeypatch.setattr(
        braccia, quale, replace(atteso, byte=len(dati), sha256=hashlib.sha256(dati).hexdigest())
    )


def test_dal_modello_con_due_braccia_si_prendono_solo_il_modello_e_le_ossa(tmp_path, monkeypatch):
    dati = _bimanuale()
    (tmp_path / "bimanuale.zip").write_bytes(dati)
    _finto(monkeypatch, "BIMANUALE", dati)
    cartella = tmp_path / "opensim"
    assert not braccia_estratte(cartella)
    dove_sta = estrai_braccia(tmp_path / "bimanuale.zip", cartella)
    assert dove_sta == cartella / "braccia" and braccia_estratte(cartella)
    scritti = sorted(f.relative_to(dove_sta).as_posix() for f in dove_sta.rglob("*") if f.is_file())
    assert scritti == sorted(
        [braccia.MODELLO_DELLE_BRACCIA, "Geometry/humerus.vtp", "Geometry/humerus_mirror.vtp"]
    )
    assert not (tmp_path / "fuori.vtp").exists() and not (cartella / "braccia.parte").exists()


def test_va_bene_anche_il_pacchetto_intero_con_dentro_il_modello(tmp_path, monkeypatch):
    dentro = _bimanuale()
    pacchetto = _zip({braccia.BIMANUALE.nome: dentro, "MobL_ARMS_OpenSim41_unimanual_tutorial.zip": b"altro"})
    (tmp_path / "pacchetto.zip").write_bytes(pacchetto)
    _finto(monkeypatch, "BIMANUALE", dentro)
    _finto(monkeypatch, "PACCHETTO", pacchetto)
    assert riconosci(tmp_path / "pacchetto.zip") == braccia.PACCHETTO
    assert braccia_estratte(estrai_braccia(tmp_path / "pacchetto.zip", tmp_path / "opensim").parent)


def test_un_file_diverso_non_si_apre(tmp_path):
    (tmp_path / "altro.zip").write_bytes(_bimanuale())
    with pytest.raises(ErroreInstallazione, match="non è il file di MoBL-ARMS atteso"):
        estrai_braccia(tmp_path / "altro.zip", tmp_path / "opensim")
    assert not (tmp_path / "opensim" / "braccia").exists()
    with pytest.raises(ErroreInstallazione, match="non c'è"):
        riconosci(tmp_path / "manca.zip")
