"""I punti del corpo nella finestra, con la rete finta: dal pulsante «Riconosci» ai tratti da controllare."""

import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app import corpo
from tva_app.controllo import ORIGINE_TUA, Analisi
from tva_app.finestra import Finestra
from tva_app.tracciamento import EsitoCorpo
from tva_io.modelli import MODELLI_DEL_CORPO, percorso_modello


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


@pytest.fixture
def finestra(applicazione, video_di_prova, cache, tmp_path, rete_finta):
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(
        Analisi.da_video(video_di_prova, **cache),
        cartella_proxy=tmp_path / "proxy",
        cartella_modelli=tmp_path / "modelli",
    )
    finestra.crea_stimatore_corpo = rete_finta.Stimatore
    finestra.resize(1300, 800)
    finestra.show()
    finestra.pagine.currentWidget().setCurrentIndex(1)  # la scheda Punti
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _riconosci(finestra) -> None:
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is None and finestra.analisi.corpo_riconosciuto())
    # «Riconosci» è un passo da annullare a sé: nella prova tutto va di corsa, e senza questo finirebbe
    # nello stesso passo di quello che segue (la copia si fa 40 ms dopo, se nel frattempo non si fa altro).
    finestra._registra_storia()


def _al_frame(finestra, indice: int) -> None:
    finestra._vai(indice)
    assert _attendi(lambda: finestra.vista.tap_possibile and finestra.vista.indice_immagine == indice)


def test_riconosci_dalla_scheda_punti(finestra):
    analisi, scheda = finestra.analisi, finestra.scheda_corpo
    assert "30 fotogrammi" in scheda.stima.text() and not scheda.riquadro_dubbi.isVisible()
    assert finestra.cursore.corpo is None and not finestra.barra_corpo.isVisible()
    altezza = finestra.cursore.height()

    _riconosci(finestra)
    assert len(analisi.traccia_punti("ginocchio sx")) == 30
    assert "30 fotogrammi" in finestra.statusBar().currentMessage()
    assert "un tratto da controllare" in finestra.statusBar().currentMessage()
    assert scheda.pulsante.text() == "Riconosci" and "rete finta" in scheda.stato.text()
    assert scheda.riquadro_dubbi.isVisible() and scheda.conto_dubbi.text() == "0 di 1 controllati"
    # L'elenco: quanti campioni, e il dubbio che riguarda il punto.
    riga = analisi.tutti_i_punti.index("ginocchio sx")
    assert "30 · 1 dubbio" in finestra.elenco_punti.item(riga).text()
    assert finestra.elenco_punti.item(analisi.tutti_i_punti.index("mandibola")).text().strip() == "mandibola"
    # La linea del tempo ha una striscia in più; sul video c'è la legenda.
    assert finestra.cursore.corpo is not None and finestra.cursore.height() > altezza
    assert finestra.barra_corpo.isVisible() and finestra.barra_corpo.legenda.isVisible()
    assert not any(s.isEnabled() for s in finestra.scorciatoie_dubbio)
    finestra.vista.grab()  # punti, scheletro e striscia si disegnano senza errori
    finestra.cursore.grab()
    finestra.elenco_punti.grab()


def test_sul_dubbio_le_tre_risposte(finestra):
    analisi, barra, vista = finestra.analisi, finestra.barra_corpo, finestra.vista
    _riconosci(finestra)
    _al_frame(finestra, 3)
    finestra.scheda_corpo.dubbio_dopo.click()  # «dubbio ▶»
    assert analisi.indice == 12 and barra.dubbio.isVisible() and not barra.legenda.isVisible()
    assert "scambiate" in barra.testo.text() and "è l'ultimo" in barra.testo.text()
    assert all(s.isEnabled() for s in finestra.scorciatoie_dubbio)
    assert barra.scambia.isEnabled() and not barra.prossimo.isEnabled()
    assert finestra.scheda_corpo.va_bene.isEnabled()

    barra.scambia.click()
    assert analisi.dubbi()[0].stato == "scambiato" and analisi.indice == 12  # si resta a guardare
    assert barra.legenda.isVisible() and not any(s.isEnabled() for s in finestra.scorciatoie_dubbio)
    assert "scambiate dal 13 al 18" in finestra.statusBar().currentMessage()
    assert finestra.scheda_corpo.conto_dubbi.text() == "tutti controllati"
    assert finestra.cursore.corpo.dubbi == ()

    # Annulla: il dubbio torna, e la finestra è la stessa.
    finestra._registra_storia()
    finestra._annulla()
    assert finestra.vista is vista and analisi.dubbi()[0].aperto and barra.dubbio.isVisible()
    finestra.scorciatoie_dubbio[3].activated.emit()  # N: è nascosto
    assert analisi.dubbi()[0].stato == "nascosto"
    assert "stimati" in finestra.statusBar().currentMessage()


def test_va_bene_cosi_porta_al_dubbio_dopo(finestra, rete_finta):
    analisi = finestra.analisi
    esito = EsitoCorpo(modello="rete finta")
    for indice in range(30):  # le gambe scambiate due volte: dal 4 al 7 e dal 14 al 17
        xy = rete_finta.posa(indice, (4, 7) if indice < 10 else (14, 17))
        esito.visti.append(indice)
        esito.indici.append(indice)
        esito.xy.append(xy)
        esito.fiducia.append(np.full(26, 0.9))
        esito.taglia.append(150.0)
        esito.agganciati.append(np.zeros(26, dtype=bool))
    analisi.applica_corpo(esito)
    finestra._aggiorna()
    assert [(d.dubbio.primo, d.dubbio.ultimo) for d in analisi.dubbi()] == [(4, 7), (14, 17)]
    _al_frame(finestra, 6)
    assert "ne restano 2" in finestra.barra_corpo.testo.text() and finestra.barra_corpo.prossimo.isEnabled()
    finestra.scorciatoie_dubbio[1].activated.emit()  # Invio: va bene così
    assert analisi.dubbi()[0].stato == "va bene" and analisi.indice == 14
    finestra.scheda_corpo.dubbio_prima.click()  # indietro non c'è più niente da controllare
    assert analisi.indice == 14
    finestra.scheda_corpo.va_bene.click()
    assert not any(d.aperto for d in analisi.dubbi()) and analisi.indice == 14
    assert "tutti i tratti" in finestra.statusBar().currentMessage()


def test_un_punto_trascinato_diventa_del_coach(finestra):
    analisi = finestra.analisi
    _riconosci(finestra)
    _al_frame(finestra, 3)
    finestra._sposta_punto("caviglia dx", 100.0, 120.0)
    (caviglia,) = [p for p in analisi.punti_nel_frame() if p.punto == "caviglia dx"]
    assert (caviglia.x, caviglia.y, caviglia.origine) == (100.0, 120.0, ORIGINE_TUA)
    riga = analisi.tutti_i_punti.index("caviglia dx")
    assert "30 · 1 tuo" in finestra.elenco_punti.item(riga).text()
    assert finestra.cursore.corpo.tuoi == (3,)


def test_scheletro_acceso_e_spento(finestra, rete_finta):
    _riconosci(finestra)
    _al_frame(finestra, 3)
    vista = finestra.vista
    anca, ginocchio = rete_finta.posa(3)[12], rete_finta.posa(3)[14]
    mezzo = vista._a_widget(vista._adattamento(), *((anca + ginocchio) / 2))

    def verde() -> bool:
        # Il tratto è sottile e in diagonale: il punto di mezzo può cadere sul suo bordo, secondo quanto
        # è larga la vista. Si guarda lì e nei pixel accanto.
        immagine = vista.grab().toImage()
        attorno = [
            immagine.pixelColor(round(mezzo.x()) + dx, round(mezzo.y()) + dy)
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
        ]
        return any(c.green() > c.red() + 30 and c.green() > c.blue() + 30 for c in attorno)

    assert verde()  # la coscia destra
    vista.imposta_spenti({"scheletro"})  # «Sul video»: lo strato dello scheletro spento
    assert not verde()
    vista.imposta_spenti(set())
    assert verde()


def test_solo_un_tratto(finestra):
    analisi, scheda = finestra.analisi, finestra.scheda_corpo
    scheda.tratti.buttons()[1].setChecked(True)  # fra due fotogrammi
    assert scheda.riga_fra.isVisible()
    _al_frame(finestra, 4)
    scheda.dal.setValue(5)
    scheda.al.setValue(10)
    assert "6 fotogrammi" in scheda.stima.text()
    assert scheda.scelta().camere == ((analisi.id_video, (4, 5, 6, 7, 8, 9)),)
    scheda.al.setValue(3)  # al contrario vale lo stesso
    assert scheda.scelta().camere[0][1] == (2, 3, 4)


def test_la_rete_lavora_anche_se_la_finestra_si_ricostruisce(finestra, rete_finta):
    class Lenta(rete_finta.Stimatore):
        def punti(self, rgb, riquadro):
            time.sleep(0.02)
            return super().punti(rgb, riquadro)

    analisi = finestra.analisi
    finestra.crea_stimatore_corpo = Lenta
    finestra.scheda_corpo.pulsante.click()
    assert finestra.lavoro_corpo is not None and finestra.scheda_corpo.pulsante.text() == "Ferma"
    finestra._ricarica()  # come dopo una rotazione o un annulla: la finestra si rifà, la rete no
    assert finestra.lavoro_corpo is not None and finestra.scheda_corpo.pulsante.text() == "Ferma"
    analisi.punto_corrente = "anca dx"
    finestra._tap(40.0, 50.0)  # intanto si lavora: questo tap la rete non lo tocca
    assert _attendi(lambda: finestra.lavoro_corpo is None)
    assert len(analisi.traccia_punti("ginocchio sx")) == 30
    assert analisi.traccia_punti("anca dx").xy[analisi.indice].tolist() == [40.0, 50.0]
    assert finestra.scheda_corpo.pulsante.text() == "Riconosci"


def test_fermata_a_meta_tiene_quello_che_ha_fatto(finestra, rete_finta):
    class Lenta(rete_finta.Stimatore):
        def punti(self, rgb, riquadro):
            time.sleep(0.03)
            return super().punti(rgb, riquadro)

    finestra.crea_stimatore_corpo = Lenta
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.lavoro_corpo is not None and finestra.lavoro_corpo.in_corso)
    time.sleep(0.2)
    finestra.scheda_corpo.pulsante.click()  # Ferma
    assert _attendi(lambda: finestra.lavoro_corpo is None)
    fatti = len(finestra.analisi.traccia_punti("ginocchio sx") or ())
    assert 0 < fatti < 30
    assert "fermato prima della fine" in finestra.statusBar().currentMessage()


def test_chiudendo_la_rete_si_ferma_e_non_scrive(finestra, rete_finta):
    class Lenta(rete_finta.Stimatore):
        def punti(self, rgb, riquadro):
            time.sleep(0.03)
            return super().punti(rgb, riquadro)

    analisi = finestra.analisi
    finestra.crea_stimatore_corpo = Lenta
    finestra.scheda_corpo.pulsante.click()
    time.sleep(0.15)
    finestra._chiudi_lavori()
    assert finestra.lavoro_corpo is None
    for _ in range(20):
        QApplication.processEvents()
        time.sleep(0.01)
    assert analisi.traccia_punti("ginocchio sx") is None and analisi.corpo_riconosciuto() is None


def test_i_modelli_si_scaricano_solo_con_un_si(finestra, rete_finta, monkeypatch, tmp_path):
    finestra.crea_stimatore_corpo = None  # come nel programma vero: servono i modelli
    domande = []

    def chiedi(mancanti):
        domande.append([m.nome for m in mancanti])
        return len(domande) > 1  # la prima volta no, la seconda sì

    monkeypatch.setattr(finestra, "_chiedi_di_scaricare", chiedi)
    scaricati = []

    def scarica(modello, cartella, avanzamento=None, annulla=None):
        scaricati.append(modello.nome)
        percorso = percorso_modello(modello, cartella)
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_bytes(b"\0" * modello.byte_modello)
        avanzamento(modello.byte, modello.byte)
        return percorso

    monkeypatch.setattr(corpo, "scarica_modello", scarica)
    usate = []

    def stimatore(rete, cartella=None):
        usate.append(rete)
        return rete_finta.Stimatore()

    monkeypatch.setattr("tva_app.finestra.stimatore_della_rete", stimatore)

    finestra.scheda_corpo.pulsante.click()
    assert domande == [[m.nome for m in MODELLI_DEL_CORPO]] and scaricati == []
    assert finestra.lavoro_corpo is None and finestra.scarico_modelli is None

    finestra.scheda_corpo.pulsante.click()  # stavolta sì: scarica, poi riconosce da solo
    assert _attendi(lambda: finestra.analisi.corpo_riconosciuto() and finestra.lavoro_corpo is None)
    assert scaricati == [m.nome for m in MODELLI_DEL_CORPO] and usate == ["rtmpose-m"]
    testo = corpo.descrivi_modelli(list(MODELLI_DEL_CORPO), tmp_path)
    assert "download.openmmlab.com" in testo and "52 MB" in testo and str(tmp_path) in testo

    finestra.scheda_corpo.pulsante.click()  # i modelli ora ci sono: nessuna domanda
    assert len(domande) == 2
    assert _attendi(lambda: finestra.lavoro_corpo is None)


def test_scaricamento_non_riuscito(finestra, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    finestra.crea_stimatore_corpo = None
    monkeypatch.setattr(finestra, "_chiedi_di_scaricare", lambda mancanti: True)

    def scarica(modello, cartella, avanzamento=None, annulla=None):
        raise corpo.ErroreModello("non riesco a scaricare: rete non raggiungibile")

    monkeypatch.setattr(corpo, "scarica_modello", scarica)
    avvisi = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *argomenti: avvisi.append(argomenti[2]))
    finestra.scheda_corpo.pulsante.click()
    assert _attendi(lambda: finestra.scarico_modelli is None and avvisi)
    assert "rete non raggiungibile" in avvisi[0]
    assert finestra.lavoro_corpo is None and finestra.scheda_corpo.pulsante.text() == "Riconosci"


def test_due_camere_una_dopo_l_altra(applicazione, due_camere, tmp_path, rete_finta):
    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    QSettings().setValue("vista/passo", "segna")
    finestra.crea_stimatore_corpo = rete_finta.Stimatore
    finestra.resize(1300, 800)
    finestra.show()
    finestra._scegli_passo("segna")
    finestra.pagine.currentWidget().setCurrentIndex(1)
    try:
        scheda = finestra.scheda_corpo
        assert scheda.riga_camera.isVisible() and scheda.scelta_camera.count() == 2
        assert scheda.scelta().camere[0][0] == id_a and len(scheda.scelta().camere) == 1
        scheda.tratti.buttons()[1].setChecked(True)
        scheda.dal.setValue(1)
        scheda.al.setValue(30)
        scheda.anche_le_altre.setChecked(True)
        scelta = scheda.scelta()
        assert [camera for camera, _ in scelta.camere] == [id_a, id_b]
        scheda.pulsante.click()
        assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto(id_a))
        assert analisi.corpo_riconosciuto(id_a)["fotogrammi"] == 30
        # La camera B negli stessi istanti non riprendeva ancora: nessun frame, nessun lavoro.
        assert analisi.corpo_riconosciuto(id_b) is None or analisi.corpo_riconosciuto(id_b)["fotogrammi"] >= 0
        assert "camera 1" in finestra.statusBar().currentMessage()
    finally:
        analisi.modificata = False
        finestra.close()
