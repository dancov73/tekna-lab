"""I file del modello arrivano da un archivio: se ne controlla l'impronta e se ne prende solo quello che
serve. Qui l'archivio è finto, e niente si scarica."""

import hashlib
import zipfile
from dataclasses import replace

import pytest

from tva_modello import dove, installa
from tva_modello.installa import ErroreInstallazione, installa_archivio, modello_installato


def _archivio(file, voci: dict[str, bytes]):
    with zipfile.ZipFile(file, "w") as zip_:
        for nome, contenuto in voci.items():
            zip_.writestr(nome, contenuto)
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _voci() -> dict[str, bytes]:
    dentro = installa.DENTRO
    return {
        **{f"{dentro}{nome}": nome.encode() for nome in installa.SERVONO},
        f"{dentro}Geometry/femur_r.stl": b"osso",
        f"{dentro}Geometry/../../fuori.txt": b"non deve uscire dalla cartella",
        f"{dentro}Markers_Coco17.xml": b"non serve",
        "Pose2Sim/kinematics.py": b"codice che non si tocca",
        "../../evasione.txt": b"no",
    }


@pytest.fixture
def cartella(tmp_path, monkeypatch):
    monkeypatch.delenv(dove.PYTHON, raising=False)
    monkeypatch.delenv(dove.CARTELLA_MODELLO, raising=False)
    return tmp_path / "opensim"


def test_dall_archivio_si_prende_solo_la_cartella_del_modello(cartella, tmp_path, monkeypatch):
    impronta = _archivio(tmp_path / "pose2sim.whl", _voci())
    monkeypatch.setattr(installa, "ARCHIVIO", replace(installa.ARCHIVIO, sha256=impronta))
    assert not modello_installato(cartella)
    dove_sta = installa_archivio(tmp_path / "pose2sim.whl", cartella)
    assert dove_sta == cartella / "modello" and modello_installato(cartella)
    scritti = sorted(f.relative_to(dove_sta).as_posix() for f in dove_sta.rglob("*") if f.is_file())
    assert scritti == sorted([*installa.SERVONO, "Geometry/femur_r.stl"])
    assert not (tmp_path / "fuori.txt").exists() and not (tmp_path / "evasione.txt").exists()
    assert not (cartella / "modello.parte").exists()
    # Con i file al loro posto, e un Python che ha OpenSim, il motore si trova.
    monkeypatch.setenv(dove.PYTHON, str(tmp_path / "pose2sim.whl"))  # un file che c'è: qui basta quello
    motore = dove.trova_motore(cartella)
    assert motore is not None and motore.modello == dove_sta


def test_un_archivio_diverso_da_quello_atteso_non_si_apre(cartella, tmp_path):
    _archivio(tmp_path / "altro.whl", _voci())
    with pytest.raises(ErroreInstallazione, match="non è quello atteso"):
        installa_archivio(tmp_path / "altro.whl", cartella)
    assert not (cartella / "modello").exists()


def test_un_archivio_senza_il_modello_lascia_tutto_com_era(cartella, tmp_path, monkeypatch):
    voci = {k: v for k, v in _voci().items() if not k.endswith(installa.MODELLO)}
    impronta = _archivio(tmp_path / "monco.whl", voci)
    monkeypatch.setattr(installa, "ARCHIVIO", replace(installa.ARCHIVIO, sha256=impronta))
    with pytest.raises(ErroreInstallazione, match="non trovo tutti i file"):
        installa_archivio(tmp_path / "monco.whl", cartella)
    assert not (cartella / "modello").exists() and not (cartella / "modello.parte").exists()


def test_senza_i_file_o_senza_il_python_il_motore_non_c_e(cartella, tmp_path, monkeypatch):
    monkeypatch.setattr(dove.importlib.util, "find_spec", lambda nome: None)  # qui OpenSim non c'è
    assert dove.trova_motore(cartella) is None
    monkeypatch.setenv(dove.CARTELLA_MODELLO, str(tmp_path))  # una cartella senza il modello
    monkeypatch.setenv(dove.PYTHON, str(tmp_path / "non-esiste"))
    assert dove.trova_motore(cartella) is None


def test_il_modello_completo_si_preferisce_a_quello_di_pose2sim(cartella, tmp_path, monkeypatch):
    from tva_modello.motore import MODELLO, MODELLO_COMPLETO

    (cartella / "modello").mkdir(parents=True)
    (cartella / "modello" / MODELLO).write_text("pose2sim")
    monkeypatch.setenv(dove.PYTHON, str(cartella / "modello" / MODELLO))  # un file che c'è: qui basta
    motore = dove.trova_motore(cartella)
    assert motore.modello == cartella / "modello" and not motore.con_le_braccia
    (cartella / "completo").mkdir()
    (cartella / "completo" / MODELLO_COMPLETO).write_text("completo")
    motore = dove.trova_motore(cartella)
    assert motore.modello == cartella / "completo" and motore.con_le_braccia
    comando = motore.comando_completo(cartella, tmp_path / "mobl.zip")
    assert comando[1:3] == ["-m", "tva_modello.completo"] and comando[-2:] == [
        str(cartella),
        str(tmp_path / "mobl.zip"),
    ]


def test_nel_programma_installato_il_motore_e_l_eseguibile_accanto(cartella, tmp_path, monkeypatch):
    from tva_modello.motore import MODELLO

    (cartella / "modello").mkdir(parents=True)
    (cartella / "modello" / MODELLO).write_text("pose2sim")
    programma = tmp_path / "programma"
    programma.mkdir()
    monkeypatch.setattr(dove.sys, "frozen", True, raising=False)
    monkeypatch.setattr(dove.sys, "executable", str(programma / "tekna-lab"))
    monkeypatch.setenv(dove.PYTHON, str(cartella / "modello" / MODELLO))  # di Python non se ne cercano
    assert dove.trova_motore(cartella) is None  # l'eseguibile del motore non c'è
    (programma / dove.ESEGUIBILE).write_text("")
    motore = dove.trova_motore(cartella)
    eseguibile = str(programma / dove.ESEGUIBILE)
    assert motore.comando(tmp_path / "a", tmp_path / "b")[:2] == [eseguibile, "motore"]
    assert motore.comando_completo(cartella, tmp_path / "c")[:2] == [eseguibile, "completo"]


def _cartella_con(dove, testo):
    dove.mkdir(parents=True)
    (dove / "file.txt").write_text(testo, encoding="utf-8")
    return dove


def test_la_cartella_nuova_prende_il_posto_di_quella_di_prima(tmp_path):
    vecchia = _cartella_con(tmp_path / "modello", "di prima")
    nuova = _cartella_con(tmp_path / "modello.parte", "nuova")
    installa.metti_al_suo_posto(nuova, vecchia)
    assert (tmp_path / "modello" / "file.txt").read_text(encoding="utf-8") == "nuova"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["modello"]  # niente resti


def test_se_la_cartella_e_occupata_si_riprova(tmp_path, monkeypatch):
    """Su Windows l'antivirus tiene aperti per un momento i file appena scritti."""
    destinazione = _cartella_con(tmp_path / "modello", "di prima")
    nuova = _cartella_con(tmp_path / "modello.parte", "nuova")
    vero, rifiuti = installa.os.replace, []

    def occupata(origine, arrivo):
        if origine == nuova and len(rifiuti) < 2:
            rifiuti.append(origine)
            raise PermissionError(13, "in uso")
        vero(origine, arrivo)

    monkeypatch.setattr(installa.os, "replace", occupata)
    monkeypatch.setattr(installa, "PAUSA_S", 0)
    installa.metti_al_suo_posto(nuova, destinazione)
    assert len(rifiuti) == 2
    assert (destinazione / "file.txt").read_text(encoding="utf-8") == "nuova"


def test_se_la_nuova_non_passa_torna_quella_di_prima(tmp_path, monkeypatch):
    destinazione = _cartella_con(tmp_path / "modello", "di prima")
    nuova = _cartella_con(tmp_path / "modello.parte", "nuova")
    vero = installa.os.replace

    def occupata(origine, arrivo):
        if origine == nuova:
            raise PermissionError(13, "in uso")
        vero(origine, arrivo)

    monkeypatch.setattr(installa.os, "replace", occupata)
    monkeypatch.setattr(installa, "PAUSA_S", 0)
    with pytest.raises(PermissionError):
        installa.metti_al_suo_posto(nuova, destinazione)
    assert (destinazione / "file.txt").read_text(encoding="utf-8") == "di prima"


def test_se_quella_di_prima_e_in_uso_si_dice_e_non_si_tocca(tmp_path, monkeypatch):
    destinazione = _cartella_con(tmp_path / "modello", "di prima")
    nuova = _cartella_con(tmp_path / "modello.parte", "nuova")

    def in_uso(origine, arrivo):
        raise PermissionError(13, "in uso")

    monkeypatch.setattr(installa.os, "replace", in_uso)
    with pytest.raises(ErroreInstallazione, match="in uso"):
        installa.metti_al_suo_posto(nuova, destinazione)
    assert (destinazione / "file.txt").read_text(encoding="utf-8") == "di prima"
