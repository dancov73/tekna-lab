"""Il foglio per il campo: i dati, il PDF A4 e il pulsante nelle due finestre. Scene, ottiche e corsa
inventate (`conftest.py`); nessun dato vero."""

import json
import os
import re
import time
from dataclasses import replace
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

import tva_app.foglio as modulo_foglio
from tva_app.come_farla import copia, scrivi_copia
from tva_app.finestra import Finestra
from tva_app.foglio import (
    DENSITA,
    LARGHEZZA_DELLA_PIANTA,
    SENZA_OTTICA,
    SENZA_TRATTO,
    TITOLO_DELLA_PROVA,
    documento_del_foglio,
    foglio_della_prova,
    html_del_foglio,
    immagine_della_pianta,
    nome_del_file,
    righe_del_documento,
    salva_pdf,
    stampante_a4,
)
from tva_app.lingua_qt import proposto
from tva_app.prepara import FinestraPrepara, Palina, foglio_della_preparazione, preparazione_vuota
from tva_core.come_farla import Controllo, Ottica
from tva_core.pianta import FormaPista, Pista, Segno

OTTICA = Ottica(1920, 1450.0, 960.0, "Telefono di prova — principale, 1920×1080, 240 fps", "abc1")
QUANDO = date(2026, 12, 2)


def _preparata():
    vuota = preparazione_vuota("blocchi", OTTICA)
    return replace(
        vuota,
        camera=replace(vuota.camera, x_m=3.5, z_m=7.0, alta_m=1.15),
        paline=(Palina(4.0, (0.0, 1.0, 2.0)), Palina(0.0, (0.0, 1.0, 2.0))),  # fuori ordine
        segni=(Segno("cono", 2.0, 0.61, "linea"),),
    )


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def test_il_foglio_della_scena_preparata_misura_dalle_righe_della_pista(applicazione):
    foglio = foglio_della_preparazione(_preparata(), "  Partenza 10 m · pista di casa ", QUANDO)
    assert foglio.titolo == "Partenza 10 m · pista di casa"
    assert foglio.sottotitolo == (
        "Partenza dai blocchi · all'aperto, 8 corsie da 1,22 m · atleta in corsia 4 · metri dalla linea di "
        "partenza"
    )
    righe = {riga.cosa: riga for riga in foglio.righe}
    assert [riga.cosa for riga in foglio.righe] == [
        "Linea di partenza",
        "Palina A",
        "Palina B",
        "cono",
        "Camera",
    ]
    assert righe["Palina A"].lungo == "sulla linea" and righe["Palina B"].lungo == "4,00 m dopo la linea"
    assert righe["Palina A"].traverso == "a metà della corsia 4: 0,59 m dalla riga fra corsia 3 e 4"
    assert righe["Palina B"].note == "segni a 0 · 1 · 2 m"
    assert righe["cono"].traverso == "sulla riga fra corsia 4 e 5"
    assert righe["Camera"].lungo == "3,50 m dopo la linea"
    assert righe["Camera"].traverso == "1,49 m fuori dalla riga esterna della corsia 8"
    assert righe["Camera"].note.startswith("alta 1,15 m") and "dritta verso la pista" in righe["Camera"].note
    assert foglio.camera[0].endswith("alla palina A 7,83 m, alla palina B 7,02 m")
    assert foglio.telefono == OTTICA.nome
    assert any(c.testo == "le paline A e B" for c in foglio.vedrai)  # con le lettere della tabella
    assert not any("com'era" in c.testo for c in foglio.vedrai)  # sul foglio nessun confronto
    assert any("TR14" in riga for riga in foglio.piede)
    # La pianta del foglio: le paline con la loro lettera, senza la camera di prima e senza avvisi.
    disegnata = foglio.pianta
    lettere = sorted((c.x, c.nome) for c in disegnata.cose if c.tipo == "palina")
    assert lettere == [(0.0, "A"), (4.0, "B")]
    assert disegnata.camera_prima is None and disegnata.avvisi == ()
    assert foglio_della_preparazione(_preparata(), "", QUANDO).titolo == "Scena da fare"


def test_senza_corsie_si_misura_dall_asse_e_senza_ottica_lo_dice(applicazione):
    preparata = _preparata()
    senza = replace(
        preparata,
        pista=Pista(senza_corsie=True),
        camera=replace(preparata.camera, ottica=None, girata_gradi=-5.0),
    )
    foglio = foglio_della_preparazione(senza, "Corridoio", QUANDO)
    righe = {riga.cosa: riga for riga in foglio.righe}
    assert righe["cono"].traverso == "0,61 m a destra dell'asse di corsa"
    assert righe["Camera"].traverso == "7,00 m a destra dell'asse di corsa"
    assert "indietro, verso da dove arriva l'atleta" in righe["Camera"].note
    assert foglio.telefono.startswith("nessuna ottica") and foglio.vedrai == (Controllo(False, SENZA_OTTICA),)
    assert "senza corsie" in foglio.sottotitolo and foglio.piede[0].startswith("Senza corsie")
    assert "scegli un'ottica" in html_del_foglio(foglio, 703, 300)


def test_la_pianta_si_disegna_con_i_colori_da_carta(applicazione):
    foglio = foglio_della_preparazione(_preparata(), "Partenza", QUANDO)
    immagine = immagine_della_pianta(foglio.pianta)
    assert immagine.width() == LARGHEZZA_DELLA_PIANTA * DENSITA
    assert 230 * DENSITA <= immagine.height() <= 330 * DENSITA
    assert immagine.pixelColor(2, 2) == QColor(255, 255, 255)  # il fondo è la carta
    arancioni = sum(
        1
        for x in range(0, immagine.width(), 8)
        for y in range(0, immagine.height(), 8)
        if (c := immagine.pixelColor(x, y)).red() > 200 and 120 < c.green() < 170 and c.blue() < 60
    )
    assert arancioni > 50  # l'asse di corsa e le paline


def test_il_pdf_e_un_a4_e_il_nome_del_file_non_ha_caratteri_proibiti(applicazione, tmp_path):
    foglio = foglio_della_preparazione(_preparata(), "Partenza 10/12 m: casa", QUANDO)
    percorso = tmp_path / nome_del_file(foglio)
    assert percorso.name == "Foglio per il campo - Partenza 10 12 m casa.pdf"
    salva_pdf(foglio, percorso)
    dati = percorso.read_bytes()
    assert dati.startswith(b"%PDF") and re.search(rb"/MediaBox \[0 0 595(\.0+)? 842(\.0+)?\]", dati)
    assert len(re.findall(rb"/Type\s*/Page\b(?!s)", dati)) == 1  # tutto su un foglio
    with pytest.raises(OSError):
        salva_pdf(foglio, tmp_path / "non c'è" / "foglio.pdf")


def test_l_html_del_foglio_ha_le_caselle_e_la_pianta(applicazione):
    foglio = foglio_della_preparazione(_preparata(), "Partenza <casa>", QUANDO)
    html = html_del_foglio(foglio, 703, 300)
    assert html.count("☐") == len(foglio.righe) == 5
    assert 'src="pianta.png" width="703" height="300"' in html
    assert "Partenza &lt;casa&gt;" in html and "preparato il\n02/12/2026" in html


def test_la_pianta_del_foglio_mostra_tutto_anche_fuori_dal_campo_di_analisi(applicazione):
    preparata = _preparata()
    stretta = replace(preparata, pista=Pista(campo_da_m=10.0, campo_a_m=40.0))
    foglio = foglio_della_preparazione(stretta, "Campo stretto", QUANDO)
    assert foglio.pianta.da_m < 0.0 < 4.0 < foglio.pianta.a_m  # la linea e le paline ci sono
    assert foglio.pianta.pista.campo_da_m is None  # e la parentesi del campo non si disegna


def test_una_larghezza_delle_corsie_non_scritta_si_dice(applicazione):
    preparata = _preparata()
    anello = foglio_della_preparazione(
        replace(preparata, pista=Pista(forma=FormaPista.INDOOR_ANELLO, corsie=6)), "Anello", QUANDO
    )
    assert "la larghezza non è scritta, è una via di mezzo" in anello.piede[0]
    assert any(a.startswith("scrivi quanto sono larghe") for a in anello.da_sapere)
    assert "scrivi quanto sono larghe" in html_del_foglio(anello, 703, 300)
    misura = foglio_della_preparazione(
        replace(preparata, pista=Pista(forma=FormaPista.SU_MISURA)), "", QUANDO
    )
    assert "quella delle piste all'aperto" in misura.piede[0] and misura.da_sapere
    scritta = foglio_della_preparazione(
        replace(preparata, pista=Pista(forma=FormaPista.SU_MISURA, larghezza_m=1.1)), "", QUANDO
    )
    assert scritta.piede[0] == "Corsie da 1,10 m, misurate dal coach." and scritta.da_sapere == ()
    senza_segni = replace(preparata, paline=(Palina(0.0),))
    da_sapere = foglio_della_preparazione(senza_segni, "", QUANDO).da_sapere
    assert any("non ha segni" in a for a in da_sapere) and any(
        "servono almeno 2 paline" in a for a in da_sapere
    )


def test_con_l_ottica_ma_senza_tratto_non_chiede_un_ottica(applicazione):
    preparata = _preparata()
    girata = replace(preparata, camera=replace(preparata.camera, girata_gradi=70.0))
    foglio = foglio_della_preparazione(girata, "Girata", QUANDO)
    assert foglio.telefono == OTTICA.nome and foglio.vedrai == (Controllo(False, SENZA_TRATTO),)


def test_una_cosa_fuori_pianta_va_sul_foglio_con_la_sua_distanza(applicazione):
    preparata = _preparata()
    altra = replace(preparata, segni=(*preparata.segni, Segno("nastro", 3.0, 0.0, "zero")))
    righe = {riga.cosa: riga for riga in foglio_della_preparazione(altra, "", QUANDO).righe}
    assert righe["nastro"].lungo == "3,00 m dopo lo zero"
    assert righe["nastro"].note.endswith("non è sulla pianta: contato dallo zero della calibrazione")


def test_la_pianta_lunga_non_si_taglia(applicazione):
    preparata = _preparata()
    lunga = replace(preparata, paline=(Palina(0.0, (0.0, 1.0)), Palina(60.0, (0.0, 1.0))))
    immagine = immagine_della_pianta(foglio_della_preparazione(lunga, "", QUANDO).pianta)
    assert immagine.height() < 240 * DENSITA  # sotto l'altezza minima dello schermo: il disegno la segue
    in_fondo = {immagine.pixelColor(x, immagine.height() - 1).name() for x in range(0, immagine.width(), 4)}
    assert in_fondo == {"#ffffff"}  # niente tagliato sul bordo di sotto


@pytest.mark.parametrize("paline, segni", [(6, 6), (2, 30)])
def test_tante_righe_vanno_su_due_fogli_senza_spezzarsi(applicazione, tmp_path, paline, segni):
    preparata = _preparata()
    tante = tuple(Palina(2.0 * n, (0.0, 1.0)) for n in range(paline))
    tanti = tuple(Segno(f"cono {n}", 0.5 * n, 0.3, "linea") for n in range(segni))
    foglio = foglio_della_preparazione(replace(preparata, paline=tante, segni=tanti), "Tanti coni", QUANDO)
    documento = documento_del_foglio(foglio, stampante_a4(tmp_path / "prova.pdf"))
    assert documento.pageCount() >= 2
    righe = righe_del_documento(documento, len(foglio.righe))
    testi = [tabella.cellAt(0, 1).firstCursorPosition().block().text() for tabella in righe]
    assert testi == [proposto(riga.cosa) for riga in foglio.righe]  # proprio quelle righe
    altezza = documento.pageSize().height()
    for tabella in righe:
        rettangolo = documento.documentLayout().frameBoundingRect(tabella)
        assert int(rettangolo.top() // altezza) == int((rettangolo.bottom() - 1) // altezza)


def test_un_pdf_che_c_era_si_sostituisce_e_non_resta_niente_accanto(applicazione, tmp_path):
    percorso = tmp_path / "foglio.pdf"
    percorso.write_bytes(b"vecchio")
    (tmp_path / ".foglio.provvisorio.pdf").write_bytes(b"rimasto da una volta andata storta")
    salva_pdf(foglio_della_preparazione(_preparata(), "", QUANDO), percorso)
    assert percorso.read_bytes().startswith(b"%PDF") and sorted(tmp_path.iterdir()) == [percorso]


# --------------------------------------------------------------------------- dalla prova aperta


@pytest.fixture
def corsa_ripresa(corsa):
    corsa.analisi.imposta_ripresa("distanza_m", 6.0)
    corsa.analisi.imposta_ripresa("altezza_m", 1.2)
    return corsa.analisi


def test_il_foglio_della_prova_ha_le_paline_con_i_loro_segni_e_nessun_nome(
    applicazione, corsa_ripresa, tmp_path
):
    analisi = corsa_ripresa
    analisi.percorso_sessione = tmp_path / "Atleta Inventata 100 m.tva.json"
    foglio = foglio_della_prova(analisi, QUANDO)
    assert foglio.titolo == TITOLO_DELLA_PROVA
    righe = {riga.cosa: riga for riga in foglio.righe}
    assert [righe[n].lungo for n in ("Palina A", "Palina B", "Palina C")] == [
        "sullo zero", "1,50 m dopo lo zero", "3,00 m dopo lo zero",
    ]  # fmt: skip
    assert righe["Palina A"].note == "segni a 0 · 1 · 2 m" and righe["Palina B"].note == "segni a 1 m"
    assert any("la scena non ha la linea di partenza" in riga for riga in foglio.piede)
    assert (
        foglio.telefono
        == "lo stesso della prova, con lo stesso obiettivo, la stessa risoluzione e lo stesso zoom"
    )
    # Una palina spostata nella copia: il foglio segue la copia, con i segni della palina da cui viene.
    da_fare = copia(analisi)
    paline = tuple((da, 5.0 if da == 3.0 else x) for da, x in da_fare.paline)
    scrivi_copia(analisi, replace(da_fare, paline=paline))
    righe = {riga.cosa: riga for riga in foglio_della_prova(analisi, QUANDO).righe}
    assert (
        righe["Palina C"].lungo == "5,00 m dopo lo zero" and righe["Palina C"].note == "segni a 0 · 1 · 2 m"
    )
    html = html_del_foglio(foglio_della_prova(analisi, QUANDO), 703, 300)
    assert "Atleta Inventata" not in html  # il nome del file della sessione non va sul foglio


# --------------------------------------------------------------------------- il pulsante


def _azioni(pulsante):
    return {azione.text(): azione for azione in pulsante.menu().actions()}


def test_nella_finestra_prepara_il_foglio_si_salva_con_quello_che_e_scritto(
    applicazione, tmp_path, monkeypatch
):
    finestra = FinestraPrepara("blocchi", tmp_path / "libreria", [OTTICA])
    finestra.show()
    assert set(_azioni(finestra.foglio)) == {"Salva PDF…", "Stampa…"}
    assert not finestra.foglio.autoDefault()  # Invio in un campo non apre il menu
    finestra.prep = _preparata()
    finestra._aggiorna()
    scelto = tmp_path / "foglio"  # senza estensione: si aggiunge
    proposte = []

    def salva(_genitore, _titolo, proposto, _filtro):
        proposte.append(proposto)
        return str(scelto), "PDF (*.pdf)"

    monkeypatch.setattr(QFileDialog, "getSaveFileName", salva)
    finestra.activateWindow()
    assert QTest.qWaitForWindowActive(finestra)
    finestra.z_camera.setFocus()
    finestra.z_camera.selectAll()
    QTest.keyClicks(finestra.z_camera, "9")  # scritto e non confermato: vale lo stesso
    fatti = []
    monkeypatch.setattr(modulo_foglio, "salva_pdf", lambda foglio, percorso: fatti.append((foglio, percorso)))
    _azioni(finestra.foglio)["Salva PDF…"].trigger()
    ((foglio, percorso),) = fatti
    assert percorso == tmp_path / "foglio.pdf" and proposte[0].endswith(
        "Foglio per il campo - Scena da fare.pdf"
    )
    assert next(r for r in foglio.righe if r.cosa == "Camera").traverso.startswith("3,49 m fuori")
    finestra.done(0)


def test_stampa_passa_dalla_finestra_della_stampante(applicazione, tmp_path, monkeypatch):
    finestra = FinestraPrepara("blocchi", tmp_path / "libreria", [OTTICA])
    stampati = []

    class Dialogo:
        def __init__(self, stampante, _genitore):
            self.stampante = stampante

        def setWindowTitle(self, _titolo):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(modulo_foglio, "QPrintDialog", Dialogo)
    monkeypatch.setattr(
        modulo_foglio, "stampa_su", lambda foglio, stampante: stampati.append((foglio, stampante))
    )
    _azioni(finestra.foglio)["Stampa…"].trigger()
    ((foglio, stampante),) = stampati
    assert isinstance(stampante, QPrinter) and foglio.titolo == "Scena da fare"
    assert stampante.pageLayout().pageSize().id() == QPageSize.PageSizeId.A4
    finestra.done(0)


def _attendi(condizione, secondi=10.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


def test_in_come_farla_il_foglio_si_salva_come_pdf(applicazione, tmp_path, corsa_ripresa, monkeypatch):
    QSettings().clear()
    QSettings().setValue("vista/passo", "scena")
    finestra = Finestra(
        corsa_ripresa, cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria"
    )
    finestra.resize(1400, 900)
    finestra.show()
    try:
        assert _attendi(lambda: finestra.vista.tap_possibile)
        finestra.pagine.currentWidget().setCurrentIndex(2)
        scheda = finestra.scheda_dall_alto
        assert _attendi(lambda: scheda.disegno.pianta is not None)
        scheda.interruttore.farla.click()
        prima = json.dumps(finestra.analisi.sessione.impostazioni, sort_keys=True, default=str)
        assert scheda.foglio.isEnabled() and set(_azioni(scheda.foglio)) == {"Salva PDF…", "Stampa…"}
        scelto = tmp_path / "Foglio.PDF"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: (str(scelto), "PDF (*.pdf)"))
        _azioni(scheda.foglio)["Salva PDF…"].trigger()
        assert scelto.read_bytes().startswith(b"%PDF")  # l'estensione in maiuscolo va bene
        assert json.dumps(finestra.analisi.sessione.impostazioni, sort_keys=True, default=str) == prima

        # Un numero della camera scritto e non confermato vale anche per il foglio.
        fatti = []
        monkeypatch.setattr(modulo_foglio, "salva_pdf", lambda foglio, percorso: fatti.append(foglio))
        finestra.activateWindow()
        assert QTest.qWaitForWindowActive(finestra)
        scheda.alta_camera.setFocus()
        scheda.alta_camera.selectAll()
        QTest.keyClicks(scheda.alta_camera, "3")
        _azioni(scheda.foglio)["Salva PDF…"].trigger()
        (foglio,) = fatti
        assert next(r for r in foglio.righe if r.cosa == "Camera").note.startswith("alta 3,00 m")
    finally:
        finestra.analisi.modificata = False
        finestra.close()
