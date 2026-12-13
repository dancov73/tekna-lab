"""Fotocellule nella sessione: le porte sul video, l'aggancio a un passaggio, la traccia, la finestra."""

import os
import time
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.controllo import METODO_A_MANO, Analisi
from tva_app.finestra import Finestra
from tva_io.sintetici import genera_fotocellule, genera_video

VIA_S = 0.5
"""Il segnale di partenza, nel tempo del video."""
TRATTI = [(1.369, 3), (0.366, 2), (0.736, 5), (1.336, 10)]
FINE_RIPRESA = datetime(2026, 10, 9, 16, 22, 2, tzinfo=UTC)


def _frame_dopo(secondi):
    """Il primo frame (a 240 fps) al passaggio o dopo: quello in cui l'atleta ha già superato il raggio."""
    return int(np.ceil(secondi * 240))


def _sessione(tmp_path):
    video = genera_video(
        tmp_path / "v.mov", [i * 375 for i in range(1200)], larghezza=64, altezza=48,
        metadati={"creation_time": FINE_RIPRESA.strftime("%Y-%m-%dT%H:%M:%S.000000Z")},
    )  # fmt: skip
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    # Le ore delle righe sono locali, al minuto: la prova è finita un minuto prima della ripresa.
    locale = FINE_RIPRESA.astimezone().replace(tzinfo=None)
    file = genera_fotocellule(
        tmp_path / "prove.xlsx",
        [
            (
                f"{locale - timedelta(minutes=2):%Y-%m-%d %H:%M}",
                "Atleta Uno",
                [(1.43, 3), (1.0, 2)],
            ),
            (f"{locale - timedelta(minutes=1):%Y-%m-%d %H:%M}", "Atleta Uno", TRATTI),
        ],
    )
    return analisi, file


def test_porte_agganciate_al_video(tmp_path):
    analisi, file = _sessione(tmp_path)
    assert analisi.ora_della_ripresa() == FINE_RIPRESA.astimezone().replace(tzinfo=None)
    id_sorgente, avvisi = analisi.aggiungi_fotocellule(file, 3)
    assert analisi.fotocellule() == [id_sorgente] and not avvisi and not analisi.sincronizzato(id_sorgente)
    assert analisi.canali_visibili() == []  # niente grafico: si vedono come traccia e sul video
    porte = analisi.porte(id_sorgente)
    assert [p.nome for p in porte] == ["via", "3 m", "5 m", "10 m", "20 m"]
    assert porte[0].secondi == pytest.approx(0.0)  # provvisorio: il via sul primo frame

    # Il passaggio ai 5 m visto nel video.
    analisi.vai(_frame_dopo(VIA_S + 1.735))
    analisi.aggancia_porta(id_sorgente, 2)
    porte = analisi.porte(id_sorgente)
    assert analisi.sincronizzato(id_sorgente) and porte[0].secondi == pytest.approx(VIA_S, abs=1 / 240)
    assert porte[2].frame == _frame_dopo(VIA_S + 1.735) and porte[2].scarto_ms == pytest.approx(0, abs=0.01)
    assert porte[3].scarto_ms is None and porte[4].frame == _frame_dopo(porte[4].secondi)

    # Anche i 10 m, ma tre frame dopo (una gamba che passa dopo l'anca): gli scarti lo mostrano.
    analisi.vai(_frame_dopo(VIA_S + 2.471) + 3)
    analisi.aggancia_porta(id_sorgente, 3)
    porte = analisi.porte(id_sorgente)
    assert porte[2].scarto_ms == pytest.approx(-7.0, abs=0.1) and porte[3].scarto_ms == pytest.approx(
        7.0, abs=0.1
    )
    # Riagganciata al frame giusto prende il posto della precedente.
    analisi.vai(_frame_dopo(VIA_S + 2.471))
    analisi.aggancia_porta(id_sorgente, 3)
    porte = analisi.porte(id_sorgente)
    assert len(analisi.coppie_sincronizzazione(id_sorgente)) == 2
    assert abs(porte[2].scarto_ms) < 2 and abs(porte[3].scarto_ms) < 2

    # Sul video: il tempo dal via e, nel primo frame dopo il passaggio, la porta.
    (lettura,) = analisi.fotocellule_nel_frame(porte[2].frame)
    assert lettura.porta.nome == "5 m" and lettura.tempo_s == pytest.approx(1.735, abs=1 / 240)
    assert analisi.fotocellule_nel_frame(porte[2].frame + 1)[0].porta is None
    assert analisi.fotocellule_nel_frame(10) == []  # prima del via
    (traccia,) = analisi.tracce_fotocellule()
    assert traccia.sincronizzata and [n for _, n in traccia.porte] == ["via", "3 m", "5 m", "10 m", "20 m"]

    # Salvata e riaperta: la prova si rilegge dal file, gli agganci restano.
    analisi.salva(tmp_path / "s.tva.json")
    riaperta = Analisi.da_file_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache")
    assert [p.secondi for p in riaperta.porte(id_sorgente)] == pytest.approx([p.secondi for p in porte])

    # Fatte scorrere a mano: lo spostamento prende il posto delle porte.
    analisi.sposta_segnale(id_sorgente, 10_000_000)
    assert [c.metodo for c in analisi.coppie_sincronizzazione(id_sorgente)] == [METODO_A_MANO]
    assert analisi.porte(id_sorgente)[0].secondi == pytest.approx(porte[0].secondi + 0.010, abs=1e-6)
    analisi.togli_agganci_porte(id_sorgente)
    assert not analisi.sincronizzato(id_sorgente)


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


def test_fotocellule_nella_finestra(applicazione, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from tva_app.timeline import ALTEZZA_TRACCIA_CAMERA

    analisi, file = _sessione(tmp_path)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.resize(1200, 800)
    finestra.show()
    try:
        assert finestra.cursore.fotocellule == []
        proposte = []
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(file), ""))
        monkeypatch.setattr(
            Finestra, "_scegli_prova", lambda _f, prove, proposta: proposte.append(proposta) or proposta
        )
        finestra._aggiungi_fotocellule()
        assert proposte[0].riga == 3  # la prova più vicina all'ora della ripresa
        dialogo = finestra.dialogo_fotocellule
        assert dialogo.isVisible() and dialogo.tabella.rowCount() == 5 and dialogo.tabella.currentRow() == 1
        assert len(finestra.cursore.fotocellule) == 1 and not finestra.cursore.fotocellule[0].sincronizzata

        finestra._vai(_frame_dopo(VIA_S + 1.735))
        dialogo.tabella.selectRow(2)
        dialogo._aggancia()
        assert (
            analisi.sincronizzato(analisi.fotocellule()[0]) and finestra.cursore.fotocellule[0].sincronizzata
        )
        assert dialogo.tabella.item(2, 5).text() == "+0.0"

        # Un clic sulla porta dei 10 m nella traccia: al primo frame dopo il passaggio.
        linea = finestra.cursore
        secondi, nome = linea.fotocellule[0].porte[3]
        assert nome == "10 m"
        y = round(linea._y_fotocellule() + ALTEZZA_TRACCIA_CAMERA / 2)
        QTest.mouseClick(
            linea, Qt.MouseButton.LeftButton, pos=QPoint(round(linea._x_dai_secondi(secondi)), y)
        )
        assert _attendi(lambda: analisi.indice == analisi.porte(analisi.fotocellule()[0])[3].frame)
        # Sul video si legge la porta: l'immagine cambia rispetto al frame dopo.
        assert _attendi(lambda: finestra.vista.tap_possibile)
        dialogo.close()
    finally:
        analisi.modificata = False
        finestra.close()
