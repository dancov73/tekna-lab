"""I nomi e le cartelle dei file che il coach salva, e il video preso dal telefono collegato con il cavo."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from tva_app import salvataggi
from tva_app.salvataggi import (
    nome_libero,
    nome_pulito,
    percorso_proposto,
    porta_sul_computer,
    registrazione_dal_telefono,
    scrivi_o_avvisa,
)


@pytest.fixture(scope="module")
def applicazione():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def messaggi(monkeypatch):
    messaggi = []
    for tipo in ("information", "warning"):
        monkeypatch.setattr(
            QMessageBox,
            tipo,
            lambda _g, titolo, testo, *_a, _tipo=tipo, **_k: messaggi.append((_tipo, testo)),
        )
    return messaggi


def test_il_nome_di_un_file_senza_i_segni_che_windows_non_accetta():
    assert nome_pulito("angolo ginocchio dx: appoggio 3") == "angolo ginocchio dx appoggio 3"
    assert nome_pulito('a/b\\c*d?"e<f>g|h') == "a b c d e f g h"
    assert nome_pulito("  tronco.  ") == "tronco"
    assert nome_pulito(":::", "misura") == "misura"


def test_il_primo_nome_libero(tmp_path):
    assert nome_libero(tmp_path / "video.mp4") == tmp_path / "video.mp4"
    (tmp_path / "video.mp4").write_bytes(b"x")
    assert nome_libero(tmp_path / "video.mp4") == tmp_path / "video (2).mp4"
    (tmp_path / "video (2).mp4").write_bytes(b"x")
    assert nome_libero(tmp_path / "video.mp4") == tmp_path / "video (3).mp4"


def test_si_propone_sempre_un_percorso_intero(tmp_path):
    class Analisi:
        percorso_sessione = tmp_path / "prova.tva.json"
        sorgente = None

    assert percorso_proposto(Analisi(), "forze.csv") == str(tmp_path / "forze.csv")
    assert os.path.isabs(percorso_proposto(None, "forze.csv"))  # senza sessione: in Documenti


def test_un_file_che_non_si_scrive_si_dice(applicazione, messaggi):
    def occupato():
        raise PermissionError(13, "in uso")

    assert scrivi_o_avvisa(None, "Esporta", occupato) is None
    assert len(messaggi) == 1 and "chiudilo e riprova" in messaggi[0][1]
    assert scrivi_o_avvisa(None, "Esporta", lambda: 7) == 7 and len(messaggi) == 1


def test_un_video_che_sta_sul_computer_si_apre_senza_domande(applicazione, messaggi, tmp_path, monkeypatch):
    monkeypatch.setattr(
        QFileDialog, "getExistingDirectory", lambda *_a, **_k: pytest.fail("non deve chiedere")
    )
    video = tmp_path / "corsa.mp4"
    video.write_bytes(b"video")
    assert porta_sul_computer(None, video) == video and messaggi == []
    assert not registrazione_dal_telefono(None, tmp_path / "prova.json")


def test_il_video_preso_dal_telefono_si_sposta_dove_dice_il_coach(
    applicazione, messaggi, tmp_path, monkeypatch
):
    """Su Windows la finestra «Apri» dà una copia tra i file provvisori, che sparisce alla chiusura."""
    provvisori, video = tmp_path / "Temp", tmp_path / "Video"
    provvisori.mkdir()
    video.mkdir()
    copia = provvisori / "VID_20261212_101500_aB3xY9.mp4"
    copia.write_bytes(b"video")
    monkeypatch.setattr(salvataggi, "cartella_provvisoria", lambda cartella: cartella == provvisori)

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a, **_k: "")
    assert porta_sul_computer(None, copia) is None and copia.exists()  # il coach rinuncia: non si apre
    assert "telefono collegato con il cavo" in messaggi[0][1]

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_a, **_k: str(video))
    (video / "VID_20261212_101500.mp4").write_bytes(b"uno di prima")
    portato = porta_sul_computer(None, copia)
    assert portato == video / "VID_20261212_101500 (2).mp4"  # il suo nome, senza coprire quello di prima
    assert portato.read_bytes() == b"video" and not copia.exists()
    assert (video / "VID_20261212_101500.mp4").read_bytes() == b"uno di prima"

    assert registrazione_dal_telefono(None, provvisori / "prova_Qw12Er.json")
    assert messaggi[-1][0] == "warning" and "Copia sul computer tutta la cartella" in messaggi[-1][1]
