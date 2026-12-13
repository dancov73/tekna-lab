"""La pagella della rete: i fotogrammi di prova, le reti finte che li riconoscono, la finestra e le croci sul
video. Le reti finte danno sempre la stessa posa, spostata sui piedi di quanto dice il loro nome: così si sa
di quanto devono sbagliare."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import ORIGINE_RETE, Analisi
from tva_app.corpo import CHIAVE_RETE, RUOLO_NOTA, RUOLO_SOTTO, RUOLO_STATO, rete_in_uso
from tva_app.finestra import Finestra
from tva_app.pagella import CHIAVE_SCELTE, RUOLO_PUNTO

MEDIA, GRANDE = "rtmpose-m", "rtmpose-l 384×288"
SCARTI = {MEDIA: 6.0, GRANDE: 2.0}
"""Di quanti pixel, in orizzontale, ogni rete finta sposta i punti del piede."""
PIEDE = (20, 21, 22, 23, 24, 25)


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


class RetePerLaPagella:
    """Una rete finta per la pagella: in ogni fotogramma la stessa posa, con il piede spostato."""

    def __init__(self, posa: np.ndarray, scarto: float):
        self.posa, self.scarto = posa, scarto
        self.nome = "finta"
        self.chiesti = 0

    def persone(self, rgb: np.ndarray) -> np.ndarray:
        return np.array([[*(self.posa.min(axis=0) - 5), *(self.posa.max(axis=0) + 5), 0.9]])

    def punti(self, rgb: np.ndarray, riquadro) -> tuple[np.ndarray, np.ndarray]:
        self.chiesti += 1
        xy = self.posa.copy()
        xy[list(PIEDE), 0] += self.scarto
        return xy, np.full(26, 0.9)


@pytest.fixture
def posa(rete_finta):
    return rete_finta.posa(0, None)


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path, rete_finta, posa):
    QSettings().setValue("vista/passo", "segna")
    QSettings().setValue(CHIAVE_SCELTE, [MEDIA, GRANDE])
    QSettings().remove(CHIAVE_RETE)
    finestra = Finestra(
        Analisi.da_video(video_di_prova, **cache),
        cartella_proxy=tmp_path / "proxy",
        cartella_modelli=tmp_path / "modelli",
    )
    finestra.crea_stimatore_corpo = rete_finta.Stimatore
    reti: dict[str, RetePerLaPagella] = {}
    finestra.crea_stimatore_pagella = lambda rete: reti.setdefault(
        rete, RetePerLaPagella(posa, SCARTI.get(rete, 0.0))
    )
    finestra.reti_della_pagella = reti
    finestra.resize(1300, 800)
    finestra.show()
    finestra.pagine.currentWidget().setCurrentIndex(1)  # la scheda Punti
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    if finestra.dialogo_pagella is not None:
        finestra.dialogo_pagella.close()
    finestra.analisi.modificata = False
    finestra.close()
    QSettings().remove(CHIAVE_RETE)


# --------------------------------------------------------------------------- nella sessione


def test_fotogrammi_di_prova_punti_segnati_e_pagella_nella_sessione(video_di_prova, cache, tmp_path):
    analisi = Analisi.da_video(video_di_prova, **cache)
    assert analisi.fotogrammi_di_prova() == [] and analisi.pagella().punti == ()
    prova = analisi.aggiungi_fotogrammi_di_prova(5, np.random.default_rng(1))
    assert len(prova) == 5 and analisi.fotogrammi_di_prova() == prova
    assert analisi.modificata
    # Senza punti del corpo l'atleta può essere ovunque: si sceglie fra tutti i fotogrammi.
    assert analisi.candidati_di_prova() == list(range(analisi.n_frame))

    qui, fuori = prova[1], next(i for i in range(analisi.n_frame) if i not in prova)
    for indice in (qui, fuori):
        analisi.vai(indice)
        analisi.punto_corrente = "punta dx"
        analisi.tocca(100.0, 120.0)
    analisi.punto_corrente = "gomito sx"
    analisi.tocca(80.0, 60.0, nascosto=True)  # stimato perché nascosto: è sempre un punto del coach
    assert analisi.punti_tuoi_di_prova() == {qui: {"punta dx": (100.0, 120.0)}}
    analisi.vai(qui)
    analisi.punto_corrente = "gomito sx"
    analisi.tocca(80.0, 60.0, nascosto=True)
    assert analisi.punti_tuoi_di_prova()[qui] == {"punta dx": (100.0, 120.0), "gomito sx": (80.0, 60.0)}
    # Si calcola solo dove il coach ha segnato: senza i suoi punti non si sa chi è l'atleta.
    assert analisi.da_calcolare(MEDIA) == [qui]
    # Nella sessione stanno i pts dei fotogrammi, non i numeri: ritagliando il video i numeri cambiano.
    salvati = analisi.sessione.presentazione["pagella"][analisi.id_video]["prova"]
    assert salvati == [int(analisi.video.pts[i]) for i in prova]

    analisi.registra_reti_di_prova(
        {MEDIA: {qui: {"punta dx": (103.0, 124.0, 0.9)}, prova[0]: {}}, GRANDE: {}}  # il gomito non c'è
    )
    assert analisi.da_calcolare(MEDIA) == []
    pagella = analisi.pagella()
    assert pagella.unita == "px" and pagella.reti == (MEDIA,)
    assert pagella.voce("punta dx", MEDIA).media == pytest.approx(5.0)
    assert pagella.voce("gomito sx", MEDIA).mancati == 1
    (accanto,) = analisi.rete_accanto(MEDIA, qui)
    assert accanto.punto == "punta dx" and accanto.rete == (103.0, 124.0) and accanto.distanza == 5.0
    assert analisi.rete_accanto(MEDIA, prova[0]) == [] and analisi.rete_accanto(GRANDE, qui) == []

    # Il coach sposta il suo punto: la rete resta dov'era, l'errore cambia.
    analisi.punto_corrente = "punta dx"
    analisi.tocca(103.0, 120.0)
    assert analisi.pagella().voce("punta dx", MEDIA).media == pytest.approx(4.0)

    # Tutto resta nella sessione.
    riaperta = Analisi.da_file_sessione(analisi.salva(tmp_path / "pagella.tva.json"), **cache)
    assert riaperta.fotogrammi_di_prova() == prova
    assert riaperta.reti_di_prova() == analisi.reti_di_prova()
    assert riaperta.pagella().voce("punta dx", MEDIA).media == pytest.approx(4.0)

    # Aggiungendone, quelli di prima restano; quando non ce ne sono più, non se ne aggiungono.
    altri = analisi.aggiungi_fotogrammi_di_prova(generatore=np.random.default_rng(2))
    assert len(altri) == 10 and set(prova) < set(analisi.fotogrammi_di_prova())
    while analisi.aggiungi_fotogrammi_di_prova():
        pass
    assert analisi.fotogrammi_di_prova() == list(range(analisi.n_frame))


def test_in_metri_con_la_camera_calibrata(video_di_prova, cache):
    from tva_core import Piano, applica_omografia

    analisi = Analisi.da_video(video_di_prova, **cache)
    vera = np.array([[100.0, 0.0, 20.0], [0.0, -100.0, 160.0], [0.0, 0.0, 1.0]])  # 100 px al metro
    segni = {"A": (0, 0), "B": (2, 0), "C": (2, 1), "D": (0, 1), "E": (1, 0.5)}
    analisi.vai(0)
    for nome, reale in segni.items():
        analisi.aggiungi_punto_libero(nome, fisso=True)
        analisi.punto_corrente = nome
        analisi.tocca(*applica_omografia(vera, [reale])[0])
    analisi.imposta_calibrazione(Piano.MOTO, [(n, *r, n == "E") for n, r in segni.items()])
    (indice,) = analisi.aggiungi_fotogrammi_di_prova(1, np.random.default_rng(0))
    analisi.vai(indice)
    analisi.punto_corrente = "tallone sx"
    analisi.tocca(100.0, 150.0)
    analisi.registra_reti_di_prova({MEDIA: {indice: {"tallone sx": (103.0, 154.0, 0.8)}}})
    pagella = analisi.pagella()
    assert pagella.unita == "m"
    assert pagella.voce("tallone sx", MEDIA).media == pytest.approx(0.05, abs=1e-6)  # 5 px = 5 cm


# --------------------------------------------------------------------------- nella finestra


def _tocca(finestra, punto: str, xy) -> None:
    finestra.analisi.punto_corrente = punto
    finestra._tap(float(xy[0]), float(xy[1]))


def _al_frame_decodificato(finestra) -> None:
    vista = finestra.vista
    assert _attendi(lambda: vista.tap_possibile and vista.indice_immagine == finestra.analisi.indice)


def test_dai_fotogrammi_di_prova_alla_rete_da_usare(finestra, posa):
    analisi, scheda, barra, vista = (
        finestra.analisi,
        finestra.scheda_corpo,
        finestra.barra_corpo,
        finestra.vista,
    )
    scheda.pulsante.click()  # prima la rete di partenza riconosce tutto
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto())
    assert "Di quanto sbaglia la rete" in scheda.testo_pagella.text()

    # «Fotogrammi di prova»: venti a caso fra i trenta con l'atleta, e si va al primo.
    scheda.pulsante_prova.click()
    prova = analisi.fotogrammi_di_prova()
    assert len(prova) == 20 and finestra.in_prova and analisi.indice == prova[0]
    assert barra.isVisible() and barra.prova.isVisible()
    assert "Fotogramma di prova 1 di 20" in barra.testo_prova.text()
    assert not barra.prova_prima.isEnabled() and barra.prova_dopo.isEnabled()
    assert "0 di 20 segnati" in scheda.conto_prova.text()
    # Lì i punti della rete non si vedono e non si prendono: il coach segna senza farsi guidare.
    _al_frame_decodificato(finestra)
    assert vista.rete_nascosta_di() and not any(p.origine == ORIGINE_RETE for p in vista.punti_visibili())
    della_rete = next(p for p in analisi.punti_da_mostrare() if p.origine == ORIGINE_RETE)
    sopra = QPointF(vista._a_widget(vista._adattamento(), della_rete.x, della_rete.y))
    assert vista.punto_sotto(sopra) is None
    barra.mostra_rete.click()  # se il coach vuole vederli, li accende
    assert not vista.rete_nascosta_di() and vista.punto_sotto(sopra) is not None
    barra.mostra_rete.click()
    # Fuori dal passo Segna la regola non vale: lì la barra non c'è e i punti si vedono.
    finestra._scegli_passo("analizza")
    assert not vista.rete_nascosta_di()
    finestra._scegli_passo("segna")
    assert vista.rete_nascosta_di()

    # Il coach segna la punta destra e il polso sinistro in tre fotogrammi di prova.
    for numero in range(3):
        assert analisi.indice == prova[numero]
        _tocca(finestra, "punta dx", posa[21])
        _tocca(finestra, "polso sx", posa[9])
        barra.prova_dopo.click()
    assert analisi.indice == prova[3] and "segnati 3 di 20" in barra.testo_prova.text()
    barra.prova_prima.click()
    assert analisi.indice == prova[2]
    barra.fine_prova.click()  # finito di segnare: la barra se ne va, i punti della rete tornano
    assert not finestra.in_prova and not barra.prova.isVisible() and not vista.rete_nascosta_di()

    # La pagella: si fanno girare le due reti spuntate, solo dove il coach ha segnato.
    scheda.pulsante_pagella.click()
    dialogo = finestra.dialogo_pagella
    # Nessuna rete ha ancora girato: c'è solo lo scheletro, che dove sono i tuoi punti lavora alla cieca.
    assert dialogo.isVisible() and dialogo.tabella.columnCount() == 3
    assert (
        "<b>20</b> scelti" in dialogo.testo_prova.text() and "<b>3</b> segnati" in dialogo.testo_prova.text()
    )
    assert [r for r, c in dialogo.caselle.items() if c.isChecked()] == [MEDIA, GRANDE]
    assert "non hanno ancora girato su 3 dei fotogrammi che hai segnato" in dialogo.stato.text()
    dialogo.calcola.click()
    assert _attendi(lambda: dialogo.lavoro is None)
    assert dialogo.calcola.text() == "Calcola" and not dialogo.calcola.isEnabled()
    assert "su tutti i fotogrammi che hai segnato" in dialogo.stato.text()
    reti = finestra.reti_della_pagella
    assert reti[MEDIA].chiesti == reti[GRANDE].chiesti == 3  # ogni rete solo dove serve
    pagella = analisi.pagella()
    assert pagella.voce("punta dx", MEDIA).media == pytest.approx(6.0)
    assert pagella.voce("punta dx", GRANDE).media == pytest.approx(2.0)
    assert pagella.voce("polso sx", GRANDE).media == pytest.approx(0.0)
    assert pagella.migliore("punta dx") == GRANDE
    tabella = dialogo.tabella
    intestazioni = [tabella.horizontalHeaderItem(c).text() for c in range(tabella.columnCount())]
    assert intestazioni == [
        "punto",
        "segnato in",
        "RTMPose-m 256×192 · in uso",
        "RTMPose-l 384×288",
        "scheletro",
    ]
    righe = [tabella.item(r, 0).text() for r in range(tabella.rowCount())]
    assert righe == ["in tutto", "PIEDE", "punta dx", "BRACCIO", "polso sx"]
    assert tabella.item(2, 2).text() == "6,0 px" and tabella.item(2, 3).text() == "2,0 px"
    assert tabella.item(2, 1).text() == "3 fotogrammi"

    # Sul video, nel fotogramma di prova, la croce della rete in uso accanto ai punti del coach.
    finestra._vai(prova[2])
    accanto, unita = vista.accanto_di()
    assert unita == "px" and {a.punto: a.distanza for a in accanto} == {"punta dx": 6.0, "polso sx": 0.0}
    _al_frame_decodificato(finestra)
    prima = vista.grab().toImage()
    dialogo.croci.setChecked(False)
    assert vista.accanto_di() is None and vista.grab().toImage() != prima
    dialogo.croci.setChecked(True)

    # Scelta la colonna della rete grande: le sue croci, i suoi fotogrammi peggiori.
    for riga in range(tabella.rowCount()):
        for colonna in range(tabella.columnCount()):
            voce = tabella.item(riga, colonna)
            if voce is not None and voce.data(RUOLO_PUNTO) == ("punta dx", GRANDE):
                tabella.setCurrentCell(riga, colonna)
    assert dialogo.rete_scelta == GRANDE
    assert {a.punto: a.distanza for a in vista.accanto_di()[0]} == {"punta dx": 2.0, "polso sx": 0.0}
    assert "punta dx" in dialogo.titolo_peggiori.text()
    visibili = [p for p in dialogo.peggiori if not p.isHidden()]
    assert len(visibili) == 3 and all("2,0 px" in p.text() for p in visibili)
    finestra._vai(prova[10])
    visibili[1].click()  # si va al fotogramma
    assert analisi.indice in prova[:3]

    # Il coach segna il metatarso in un fotogramma: la tabella si rifà, senza righe coperte.
    _tocca(finestra, "metatarso dx", posa[23])
    finestra._aggiorna()
    righe = [tabella.item(r, 0).text() for r in range(tabella.rowCount())]
    assert righe == ["in tutto", "PIEDE", "punta dx", "metatarso dx", "BRACCIO", "polso sx"]
    assert all(tabella.columnSpan(r, 0) == 1 for r in (0, 2, 3, 5))
    assert tabella.item(3, 3).text() == "2,0 px" and tabella.item(3, 1).text() == "1 fotogramma"

    # «Aggiungine 10»: subito nella finestra e nella scheda.
    dialogo.aggiungi.click()
    assert len(analisi.fotogrammi_di_prova()) == 30
    assert "<b>30</b> scelti" in dialogo.testo_prova.text() and "3 di 30 segnati" in scheda.conto_prova.text()

    # «Usa questa rete»: da adesso «Riconosci» usa la grande.
    assert dialogo.usa.isEnabled() and dialogo.usa.text() == "Usa RTMPose-l 384×288"
    dialogo.usa.click()
    assert rete_in_uso() == GRANDE and not dialogo.usa.isEnabled()
    assert tabella.horizontalHeaderItem(3).text() == "RTMPose-l 384×288 · in uso"

    # La riga «Rete» del riquadro Riconosci (tavola AS1) segue la scelta, e aprendola dice quanto sbagliano.
    finestra._aggiorna()
    tendina = scheda.scelta_rete
    assert tendina.currentData() == GRANDE and tendina.currentText().startswith("RTMPose-l 384×288 · ")
    tendina.showPopup()
    QApplication.processEvents()
    assert not tendina.view().grab().isNull()  # il delegato disegna le due righe e la nota
    tendina.hidePopup()
    voci = {tendina.itemData(i): i for i in range(tendina.count()) if tendina.itemData(i)}
    assert list(voci) == ["rtmpose-m", "rtmpose-m 384×288", GRANDE, "rtmpose-x 384×288"]
    sotto = {rete: tendina.itemData(i, RUOLO_SOTTO) for rete, i in voci.items()}
    assert "piedi 6,0 px" in sotto[MEDIA] and "piedi 2,0 px" in sotto[GRANDE]
    assert "piedi" not in sotto["rtmpose-x 384×288"]  # non ha girato sui fotogrammi di prova
    assert all("ms a fotogramma" in testo and "fotogrammi" in testo for testo in sotto.values())
    assert tendina.itemData(voci[GRANDE], RUOLO_STATO) == "in uso"
    assert tendina.itemData(voci["rtmpose-x 384×288"], RUOLO_STATO).startswith("da scaricare · ")
    assert tendina.model().item(tendina.count() - 1).data(RUOLO_NOTA)  # in fondo, la nota
    # Scelta dalla tendina: è la rete in uso, anche per la pagella.
    tendina.setCurrentIndex(voci[MEDIA])
    assert rete_in_uso() == MEDIA and "Da adesso «Riconosci» usa RTMPose-m 256×192" in (
        finestra.statusBar().currentMessage()
    )
    assert tabella.horizontalHeaderItem(2).text() == "RTMPose-m 256×192 · in uso"
    tendina.setCurrentIndex(scheda.scelta_rete.findData(GRANDE))
    assert rete_in_uso() == GRANDE

    # Chiusa la pagella, le croci se ne vanno.
    dialogo.close()
    finestra._vai(prova[0])
    assert vista.accanto_di() is None


def test_la_pagella_si_chiude_con_la_prova(finestra, video_di_prova, cache):
    finestra._apri_pagella()
    dialogo = finestra.dialogo_pagella
    assert dialogo is not None and "nessuno ancora" in dialogo.testo_prova.text()
    assert not dialogo.calcola.isEnabled()
    dialogo._segna()  # «Segna i fotogrammi di prova» chiude la finestra e porta alla prova
    assert finestra.in_prova and not dialogo.isVisible()
    assert len(finestra.analisi.fotogrammi_di_prova()) == 20
    finestra.analisi.modificata = False
    finestra.carica(Analisi.da_video(video_di_prova, **cache))
    assert finestra.dialogo_pagella is None and not finestra.in_prova and dialogo._abbandonata
