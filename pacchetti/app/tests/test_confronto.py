"""Due prove a confronto: allineate su un evento, B accanto o sovrapposta, numeri e grafico."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.confronto import Confronto
from tva_app.controllo import TIPI_MISURA_LIBERA, Analisi
from tva_app.finestra import Finestra
from tva_io.sintetici import genera_video

DISTANZA = next(t for t in TIPI_MISURA_LIBERA if t.etichetta == "distanza tra due punti")


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _prova(percorso, n_frame, contatto, cartella_cache):
    """Una prova inventata: un appoggio dx (contatto e stacco), un altro contatto, una distanza."""
    video = genera_video(
        percorso, [i * 3000 for i in range(n_frame)], codec="mpeg4", larghezza=320, altezza=180, gop=10
    )
    analisi = Analisi.da_video(video, cartella_cache=cartella_cache)
    for indice, etichetta in (
        (contatto, "contatto dx"),
        (contatto + 4, "stacco dx"),
        (contatto + 8, "contatto dx"),
    ):
        analisi.vai(indice)
        analisi.aggiungi_evento(etichetta)
    for indice in range(n_frame):
        analisi.vai(indice)
        for punto, xy in {"anca dx": (100, 40), "caviglia dx": (100 + indice, 140)}.items():
            analisi.punto_corrente = punto
            analisi.tocca(*xy)
    analisi.aggiungi_misura_libera("passo", DISTANZA, ["anca dx", "caviglia dx"], "immagine")
    return analisi


def test_allineamento_e_numeri(tmp_path):
    a = _prova(tmp_path / "a.mp4", 30, 5, tmp_path / "c")
    b = _prova(tmp_path / "b.mp4", 40, 10, tmp_path / "c")
    confronto = Confronto(a, b, tmp_path / "b.tva.json")
    scelte = dict(confronto.scelte_allineamento())
    assert "contatto dx 1" in scelte and "via" not in scelte  # niente via in queste prove
    confronto.allineamento = "contatto dx 1"
    assert confronto.scarto_s == pytest.approx((5 - 10) / 30)
    a.vai(5)
    assert confronto.indice_b() == (10, True)
    a.vai(25)
    assert confronto.indice_b() == (30, True)
    righe = {r.nome: r for r in confronto.righe()}
    assert righe["contatto medio dx"].a == pytest.approx(4 / 30 * 1000) == righe["contatto medio dx"].b
    assert righe["contatto medio dx"].differenza == "0"
    # La distanza nel momento allineato: in A al frame 25 la caviglia sta 25 px più in là, in B 30.
    adesso = righe["passo, adesso"]
    assert adesso.a > 100 and adesso.b > adesso.a and adesso.differenza.startswith("-")
    assert confronto.misure_comuni() == ["inclinazione gamba dx", "misura: passo"]  # anca e caviglia


def test_confronto_nella_finestra(applicazione, tmp_path):
    a = _prova(tmp_path / "a.mp4", 30, 5, tmp_path / "c")
    b = _prova(tmp_path / "b.mp4", 40, 10, tmp_path / "c")
    sessione_b = b.salva(tmp_path / "b.tva.json")
    finestra = Finestra(a, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 700)
    finestra.show()
    try:
        finestra.confronta_con(sessione_b)
        confronto = finestra.confronto
        assert confronto is not None and finestra.vista_b is not None
        assert finestra.viste.indexOf(finestra.vista_b) >= 0 and finestra.vista_b.etichetta_camera == "B · b"
        finestra.scelta_allineamento.setCurrentIndex(finestra.scelta_allineamento.findData("contatto dx 1"))
        finestra._allineamento_cambiato()
        finestra._vai(5)
        assert confronto.b.indice == 10  # B si riapre dal suo file: è un'altra analisi
        fine = time.monotonic() + 10
        while time.monotonic() < fine and finestra.vista_b.indice_immagine != 10:
            QApplication.processEvents()
            time.sleep(0.01)
        assert finestra.vista_b.indice_immagine == 10
        nomi = [
            finestra.tabella_confronto.item(r, 0).text() for r in range(finestra.tabella_confronto.rowCount())
        ]
        assert "contatto medio dx" in nomi and "passo, adesso" in nomi
        finestra.misura_confronto.setCurrentIndex(finestra.misura_confronto.findData("misura: passo"))
        finestra._misura_confronto_scelta()
        assert finestra.grafico_confronto.misura == "misura: passo"
        finestra.grafico_confronto.grab()  # si disegna senza errori
        # Sovrapposte: B in trasparenza sopra A, nessuna vista accanto.
        finestra.scelta_modo_confronto.setCurrentIndex(finestra.scelta_modo_confronto.findData("sovrapposte"))
        finestra._modo_confronto_cambiato()
        assert finestra.vista_b is None
        fine = time.monotonic() + 10
        while time.monotonic() < fine and finestra.vista.sovrapposta is None:
            QApplication.processEvents()
            time.sleep(0.01)
        assert finestra.vista.sovrapposta is not None
        finestra._chiudi_confronto()
        assert finestra.confronto is None and finestra.vista.sovrapposta is None
        assert finestra.tabella_confronto.rowCount() == 0
    finally:
        finestra.analisi.modificata = False
        finestra.close()
