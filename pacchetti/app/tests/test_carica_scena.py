"""Salvare e caricare la scena dentro il passo Scena: la riga in cima, il riquadro di «Carica», la finestra
con le scene salvate e gli altri lavori. Scene e video inventati."""

import json
import os
import time
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from tva_app import libreria
from tva_app.carica_scena import (
    DialogoCaricaScena,
    RiquadroCarica,
    altri_lavori,
    lavori_ricordati,
    ricorda_il_lavoro,
)
from tva_app.controllo import SCENA, Analisi
from tva_app.finestra import Finestra
from tva_app.libreria import (
    DALLA_LIBRERIA,
    PARTE_CAMERA,
    PARTE_OGGETTI,
    PARTE_PISTA,
    detto_il_giorno,
    parti_della_scena,
    scena_della_prova,
    scena_di_un_altro_lavoro,
    scena_di_un_lavoro,
    scena_usata,
    usa_la_scena,
)
from tva_app.oggetti import messi, metti, scrivi_distanza
from tva_app.pianta import pista, scrivi_pista, scrivi_segni, segni
from tva_core import LINEA, Piano
from tva_core.pianta import FormaPista, Pista, Segno
from tva_io.scene import elenca_la_libreria, salva_in_libreria
from tva_io.sintetici import genera_video


def _px(analisi, x_m, y_m=0.0):
    x, y = analisi.calibrazione(Piano.MOTO).in_pixel([(x_m, y_m)])[0]
    return float(x), float(y)


@pytest.fixture
def prova_fatta(corsa):
    """La prova già fatta: la partenza calibrata, la linea, i blocchi, la pista, un segno e la ripresa."""
    analisi = corsa.analisi
    analisi.imposta_tipo_analisi("blocchi")
    metti(analisi, LINEA, *_px(analisi, 1.0))
    scrivi_distanza(analisi, "blocco_davanti", 0.55)
    scrivi_pista(analisi, Pista(FormaPista.INDOOR_RETTILINEO, corsia_atleta=3))
    scrivi_segni(analisi, [Segno("coni", 4.0, 0.0, "linea")])
    analisi.imposta_ripresa("distanza_m", 6.0)
    analisi.imposta_ripresa("nota", "una nota con un nome dentro")
    return analisi


@pytest.fixture
def lavoro(prova_fatta, tmp_path):
    """Lo stesso, salvato: il nome del file è quello di un atleta inventato."""
    percorso = tmp_path / "lavori" / "rossi-inventato.tva.json"
    percorso.parent.mkdir()
    prova_fatta.salva(percorso)
    return percorso


def _altra_prova(tmp_path, tipo="blocchi", nome="altro.mov", larghezza=320, altezza=180):
    cartella = tmp_path / "oggi"
    cartella.mkdir(exist_ok=True)
    video = genera_video(cartella / nome, [i * 3000 for i in range(30)], larghezza=larghezza, altezza=altezza)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache-altro")
    analisi.sessione.tipo_analisi = tipo
    return analisi


# --------------------------------------------------------------------------- la scena di un altro lavoro


def test_la_scena_si_legge_anche_se_il_video_di_quel_lavoro_non_c_e_piu(prova_fatta, lavoro):
    diretta = scena_della_prova(prova_fatta, "x", "x", "x")
    prova_fatta.sorgente.percorso.unlink()
    scena = scena_di_un_lavoro(lavoro)
    assert scena.nome == "rossi-inventato" and scena.tipo == "blocchi" and scena.con_i_clic
    assert scena.camere == diretta.camere and scena.oggetti == diretta.oggetti
    assert scena.pista == diretta.pista and scena.segni == diretta.segni
    assert scena.anteprima == diretta.anteprima  # la pianta è la stessa che si vede con la prova aperta
    assert parti_della_scena(scena) == {PARTE_CAMERA, PARTE_PISTA, PARTE_OGGETTI}


def test_da_un_altro_lavoro_arrivano_i_clic_e_nessun_nome(lavoro, tmp_path):
    scena, altra = scena_di_un_lavoro(lavoro), _altra_prova(tmp_path)
    assert usa_la_scena(altra, scena, altro_lavoro=True) == []
    assert altra.calibrazione(Piano.MOTO) is not None and LINEA in messi(altra)
    assert pista(altra).corsia_atleta == 3 and [s.nome for s in segni(altra)] == ["coni"]
    assert "nota" not in altra.ripresa() and "blocco_davanti" not in messi(altra)
    assert scena_usata(altra) is not None and scena_di_un_altro_lavoro(altra)
    altra.salva(tmp_path / "oggi" / "altro.tva.json")
    scritto = (tmp_path / "oggi" / "altro.tva.json").read_text(encoding="utf-8")
    assert "rossi" not in scritto  # il nome del file dell'altro lavoro non passa in questa prova


def test_si_prende_solo_una_parte(lavoro, tmp_path):
    scena = scena_di_un_lavoro(lavoro)
    solo_la_pista = _altra_prova(tmp_path, nome="a.mov")
    assert usa_la_scena(solo_la_pista, scena, parti=frozenset({PARTE_PISTA}), altro_lavoro=True) == []
    assert pista(solo_la_pista).corsia_atleta == 3 and segni(solo_la_pista)
    assert solo_la_pista.calibrazione(Piano.MOTO) is None and not messi(solo_la_pista)
    assert scena_usata(solo_la_pista) is None and not solo_la_pista.ripresa()

    solo_la_camera = _altra_prova(tmp_path, nome="b.mov")
    usa_la_scena(solo_la_camera, scena, parti=frozenset({PARTE_CAMERA}), altro_lavoro=True)
    assert solo_la_camera.calibrazione(Piano.MOTO) is not None and solo_la_camera.ripresa()
    assert not messi(solo_la_camera) and not segni(solo_la_camera)
    assert "pista" not in solo_la_camera.sessione.impostazioni[SCENA]


def test_la_pista_di_partenza_prende_il_posto_di_quella_della_prova(prova_fatta, tmp_path):
    """Quella scena non dice niente della pista: vuol dire «all'aperto», come si vede nella sua pianta."""
    scrivi_pista(prova_fatta, Pista())
    scrivi_segni(prova_fatta, [])
    scena, altra = scena_della_prova(prova_fatta, "x", "x", "x"), _altra_prova(tmp_path)
    scrivi_pista(altra, Pista(FormaPista.INDOOR_RETTILINEO))
    assert PARTE_PISTA in parti_della_scena(scena)
    usa_la_scena(altra, scena, parti=parti_della_scena(scena), altro_lavoro=True)
    assert pista(altra) == Pista()


def test_gli_oggetti_senza_la_camera_non_portano_i_loro_clic(prova_fatta, lavoro, tmp_path):
    """I clic sono di quella camera: su un'altra cadrebbero in un posto qualsiasi. E quelli che la prova ha
    già messo restano."""
    scena, altra = scena_di_un_lavoro(lavoro), _altra_prova(tmp_path)
    avvisi = usa_la_scena(altra, scena, parti=frozenset({PARTE_OGGETTI}), altro_lavoro=True)
    assert len(avvisi) == 1 and "da mettere sul video: linea di partenza" in avvisi[0]
    assert LINEA not in messi(altra)
    metti(altra, LINEA, 100.0, 120.0)
    usa_la_scena(altra, scena, parti=frozenset({PARTE_OGGETTI}), altro_lavoro=True)
    assert messi(altra)[LINEA].posti == {altra.id_video: (100.0, 120.0)}


def test_un_file_che_non_e_una_sessione_lo_dice(tmp_path):
    for testo in (
        "{",
        "[]",
        '{"formato": "altro"}',
        '{"formato": "k3iron.tva.sessione", "versione": "0.15"}',
    ):
        file = tmp_path / "strano.tva.json"
        file.write_text(testo, encoding="utf-8")
        with pytest.raises(ValueError):
            scena_di_un_lavoro(file)


# --------------------------------------------------------------------------- l'elenco dei lavori


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


@pytest.fixture(autouse=True)
def impostazioni_vuote(applicazione):
    QSettings().clear()


def test_i_lavori_ricordati_e_quelli_della_cartella(lavoro, tmp_path):
    altra = _altra_prova(tmp_path)
    assert altri_lavori(altra) == []  # quel lavoro sta in un'altra cartella, e nessuno l'ha ancora aperto
    ricorda_il_lavoro(lavoro)
    ricorda_il_lavoro(lavoro)
    assert lavori_ricordati() == [lavoro] and altri_lavori(altra) == [lavoro]
    vicino = tmp_path / "oggi" / "ieri.tva.json"
    vicino.write_bytes(lavoro.read_bytes())
    os.utime(vicino, (1, 1))
    assert altri_lavori(altra) == [lavoro, vicino]  # la più recente per prima
    altra.salva(tmp_path / "oggi" / "questa.tva.json")
    assert altri_lavori(altra) == [lavoro, vicino]  # questa prova non si propone
    lavoro.unlink()
    assert altri_lavori(altra) == [vicino]
    QSettings().setValue("lavori/recenti", "rovinato")
    assert lavori_ricordati() == []


def test_i_giorni_si_dicono_a_parole():
    oggi = date(2026, 12, 13)
    assert detto_il_giorno("2026-12-13T08:00:00", oggi) == "oggi"
    assert detto_il_giorno("2026-12-12T23:00:00", oggi) == "ieri"
    assert detto_il_giorno("2026-12-03T10:00:00", oggi) == "3/12/2026" and detto_il_giorno("", oggi) == ""


# --------------------------------------------------------------------------- la finestra «Carica una scena»


def test_la_finestra_fa_vedere_i_lavori_e_le_scene(applicazione, prova_fatta, lavoro, tmp_path):
    ricorda_il_lavoro(lavoro)
    salva_in_libreria(scena_della_prova(prova_fatta, "Rettilineo", "a1b2c3", "2026-12-01T10:00:00"))
    altra = _altra_prova(tmp_path)
    (tmp_path / "oggi" / "rovinato.tva.json").write_text("{", encoding="utf-8")
    dialogo = DialogoCaricaScena(altra, None)
    assert dialogo.altri.text() == "Altri lavori · 2" and dialogo.scene_salvate.text() == "Scene salvate · 1"
    righe = [dialogo.elenco.item(n).text() for n in range(dialogo.elenco.count())]
    assert any("rossi-inventato\n1 camera · ✓ calibrata" in riga for riga in righe)
    assert any("rovinato\nnon si legge" in riga for riga in righe)
    dialogo.elenco.setCurrentRow(next(n for n, riga in enumerate(righe) if "rovinato" in riga))
    assert not dialogo.carica.isEnabled() and "non si legge" in dialogo.dettagli.text()
    dialogo.elenco.setCurrentRow(next(n for n, riga in enumerate(righe) if "rossi" in riga))
    assert dialogo.disegno.pianta is not None and "linea di partenza" in dialogo.dettagli.text()
    for casella in dialogo.caselle.values():
        assert casella.isEnabled() and casella.isChecked()
        casella.setChecked(False)
    assert not dialogo.carica.isEnabled()  # niente da prendere
    dialogo.caselle[PARTE_PISTA].setChecked(True)
    dialogo.carica.click()
    assert dialogo.result() and dialogo.parti == {PARTE_PISTA} and dialogo.altro_lavoro
    assert dialogo.scena.nome == "rossi-inventato"

    dialogo = DialogoCaricaScena(altra, None)
    dialogo.scene_salvate.setChecked(True)
    assert dialogo.elenco.item(0).text().startswith("Rettilineo\n")
    dialogo.carica.click()
    assert dialogo.scena.id == "a1b2c3" and not dialogo.altro_lavoro and len(dialogo.parti) == 3


def test_da_una_prova_di_un_altro_tipo_gli_oggetti_non_si_prendono(applicazione, lavoro, tmp_path):
    ricorda_il_lavoro(lavoro)
    dialogo = DialogoCaricaScena(_altra_prova(tmp_path, tipo="corsa"), None)
    assert not dialogo.caselle[PARTE_OGGETTI].isEnabled()
    assert "un altro tipo" in dialogo.note[PARTE_OGGETTI].text()
    dialogo.carica.click()
    assert dialogo.parti == {PARTE_CAMERA, PARTE_PISTA}


def test_sfoglia_mette_in_cima_il_lavoro_scelto(applicazione, lavoro, tmp_path, monkeypatch):
    altra = _altra_prova(tmp_path)
    altra.salva(tmp_path / "oggi" / "questa.tva.json")
    detti = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **_k: detti.append(a[-1]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: detti.append(a[-1]))
    dialogo = DialogoCaricaScena(altra, None)
    dialogo.scene_salvate.setChecked(True)
    assert dialogo.elenco.count() == 0 and not dialogo.carica.isEnabled()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: (str(lavoro), ""))
    dialogo.sfoglia.click()
    assert dialogo.altri.isChecked() and dialogo.elenco.currentRow() == 0
    assert dialogo.voce_scelta().nome == "rossi-inventato" and dialogo.carica.isEnabled()
    dialogo.prendi_dal_file(altra.percorso_sessione)
    assert detti == ["È la prova aperta: scegline un'altra."]
    rovinato = tmp_path / "rovinato.tva.json"
    rovinato.write_text("{", encoding="utf-8")
    dialogo.prendi_dal_file(rovinato)
    assert "rovinato.tva.json" in detti[-1] and dialogo.elenco.count() == 1


# --------------------------------------------------------------------------- nel passo Scena


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def nel_passo_scena(applicazione, tmp_path):
    finestra = Finestra(_altra_prova(tmp_path), cartella_proxy=tmp_path / "proxy")
    finestra.resize(1500, 900)
    finestra.show()
    finestra._scegli_passo("scena")
    QApplication.processEvents()
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _riquadro(finestra) -> RiquadroCarica:
    finestra.riga_scena.carica.click()
    QApplication.processEvents()
    aperti = [r for r in finestra.findChildren(RiquadroCarica) if r.isVisible()]
    assert len(aperti) == 1
    return aperti[0]


def test_la_riga_c_e_solo_nel_passo_scena(nel_passo_scena):
    riga = nel_passo_scena.riga_scena
    assert riga.isVisible() and riga.stato.text() == "da calibrare"
    nel_passo_scena._scegli_passo("segna")
    assert not riga.isVisible()
    nel_passo_scena._scegli_passo("scena")
    assert riga.isVisible()


def test_carica_una_scena_salvata_dal_riquadro_e_ctrl_z_la_toglie(nel_passo_scena, prova_fatta):
    finestra = nel_passo_scena
    salva_in_libreria(scena_della_prova(prova_fatta, "Rettilineo & c.", "a1b2c3", "2026-12-01T10:00:00"))
    riquadro = _riquadro(finestra)
    assert list(riquadro.scene) == ["a1b2c3"]
    riquadro.scene["a1b2c3"].click()
    assert finestra.analisi.calibrazione(Piano.MOTO) is not None
    assert finestra.riga_scena.stato.text() == "«Rettilineo & c.»"
    assert finestra.barra_scena.isVisible() and "dalla libreria" in finestra.barra_scena.testo.text()
    assert elenca_la_libreria()[0].usata == 1
    finestra._annulla()
    assert finestra.analisi.calibrazione(Piano.MOTO) is None
    assert finestra.riga_scena.stato.text() == "da calibrare" and not finestra.barra_scena.isVisible()


def test_carica_da_un_altro_lavoro(nel_passo_scena, lavoro, monkeypatch):
    finestra = nel_passo_scena
    ricorda_il_lavoro(lavoro)

    def premi_carica(dialogo):
        dialogo.carica.click()
        return dialogo.result()

    monkeypatch.setattr(DialogoCaricaScena, "exec", premi_carica)
    _riquadro(finestra).altro_lavoro.click()
    assert finestra.analisi.calibrazione(Piano.MOTO) is not None
    assert finestra.riga_scena.stato.text() == "presa da un altro lavoro"
    assert "da un altro lavoro" in finestra.barra_scena.testo.text()
    assert elenca_la_libreria() == []  # la libreria non si riempie da sola


def test_salva_la_scena_e_poi_la_aggiorna(nel_passo_scena, prova_fatta, lavoro, monkeypatch):
    finestra = nel_passo_scena
    detti = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **_k: detti.append(a[-1]))
    finestra.riga_scena.salva.click()
    assert len(detti) == 1 and "Prima calibra" in detti[0]  # senza calibrazione non c'è niente da salvare
    finestra._carica_la_scena(scena_di_un_lavoro(lavoro), altro_lavoro=True)
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Campo di casa", True))
    finestra.riga_scena.salva.click()
    (salvata,) = elenca_la_libreria()
    assert salvata.nome == "Campo di casa" and salvata.con_i_clic
    assert finestra.riga_scena.stato.text() == "«Campo di casa»"
    assert not scena_di_un_altro_lavoro(finestra.analisi)

    # risalvando: aggiornarla (stesso posto, stesso nome), o farne una nuova
    finestra.analisi.imposta_ripresa("distanza_m", 7.5)
    monkeypatch.setattr(libreria, "_aggiorna_o_nuova", lambda _g, nome: "aggiorna" if nome else None)
    finestra.riga_scena.salva.click()
    (aggiornata,) = elenca_la_libreria()
    assert aggiornata.id == salvata.id and aggiornata.camere[0].ripresa["distanza_m"] == 7.5
    monkeypatch.setattr(libreria, "_aggiorna_o_nuova", lambda *_a: None)
    finestra.riga_scena.salva.click()
    assert elenca_la_libreria() == [aggiornata]
    monkeypatch.setattr(libreria, "_aggiorna_o_nuova", lambda *_a: "nuova")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Campo due", True))
    finestra.riga_scena.salva.click()
    assert [s.nome for s in elenca_la_libreria()] == ["Campo di casa", "Campo due"]


def test_una_prova_con_una_camera_non_aggiorna_una_scena_che_ne_ha_due(prova_fatta, monkeypatch):
    from dataclasses import replace

    scena = scena_della_prova(prova_fatta, "Due camere", "a1b2c3", "2026-12-01T10:00:00")
    salva_in_libreria(replace(scena, camere=scena.camere * 2))
    prova_fatta.sessione.impostazioni[SCENA][DALLA_LIBRERIA] = {"id": "a1b2c3", "nome": "Due camere"}
    monkeypatch.setattr(libreria, "_aggiorna_o_nuova", lambda *_a: pytest.fail("non si può aggiornare"))
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Una camera", True))
    libreria.salva_la_scena(None, prova_fatta, None)
    assert {s.nome: len(s.camere) for s in elenca_la_libreria()} == {"Due camere": 2, "Una camera": 1}


def test_salvando_e_aprendo_il_lavoro_si_ricorda(nel_passo_scena, tmp_path):
    percorso = tmp_path / "oggi" / "altro.tva.json"
    nel_passo_scena.analisi.percorso_sessione = percorso
    assert nel_passo_scena._salva() and lavori_ricordati() == [percorso]
    assert json.loads(percorso.read_text(encoding="utf-8"))["tipo_analisi"] == "blocchi"


def test_un_video_di_un_altra_grandezza_prende_i_metri(nel_passo_scena, lavoro, tmp_path, monkeypatch):
    detti = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **_k: detti.append(a[-1]))
    finestra = nel_passo_scena
    finestra.carica(_altra_prova(tmp_path, nome="piccolo.mov", larghezza=64, altezza=48))
    finestra._carica_la_scena(scena_di_un_lavoro(lavoro), altro_lavoro=True)
    assert len(detti) == 1 and "un'altra grandezza" in detti[0]
    assert finestra.riga_scena.stato.text() == "presa da un altro lavoro · da calibrare"
    assert finestra.barra_scena.isHidden()  # senza calibrazione non c'è griglia da guardare
