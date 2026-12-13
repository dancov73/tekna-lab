"""Lo scheletro che si adatta al video, nella sessione e nella finestra: una corsa inventata di tre falcate
(una ogni 10 fotogrammi), una rete finta che dà il braccio sinistro con il voto basso e spostato quando
passa dietro il busto, sempre nello stesso momento della falcata."""

import math
import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from tva_app.controllo import (
    NOTA_RITMO,
    ORIGINE_RETE,
    ORIGINE_SCHELETRO,
    RITMO,
    VOCABOLARIO_SCHELETRO,
    Analisi,
)
from tva_app.corpo import CHIAVE_MODO_SCHELETRO, CHIAVE_SCHELETRO
from tva_app.finestra import Finestra
from tva_app.tracciamento import EsitoCorpo
from tva_core import Provenienza
from tva_core.persistenza import sessione_da_dict, sessione_in_dict

N, FALCATA, PRIMO_CONTATTO = 30, 10, 2
POSTI = {
    "spalla": (6, 5), "gomito": (8, 7), "polso": (10, 9), "anca": (12, 11), "ginocchio": (14, 13),
    "caviglia": (16, 15), "punta": (21, 20), "metatarso": (23, 22), "tallone": (25, 24),
}  # fmt: skip
"""Per punto, il posto fra i 26 della rete: (destro, sinistro)."""


def fase(f: int) -> float:
    return (f - PRIMO_CONTATTO) / FALCATA


def coperto(f: int) -> bool:
    """Il braccio sinistro dietro il busto: sempre nello stesso momento della sua falcata."""
    return (fase(f) + 0.5) % 1.0 > 0.8 or (fase(f) + 0.5) % 1.0 < 0.15


def vero(f: int) -> dict[str, tuple[float, float]]:
    punti = {}
    for lato, sfasamento in (("dx", 0.0), ("sx", 0.5)):
        p = 2 * math.pi * (fase(f) + sfasamento)
        spalla = np.array([100.0 + 2 * f, 50.0])
        braccio = math.pi / 2 + 0.7 * math.sin(p)
        avambraccio = braccio - 1.0 - 0.3 * math.sin(p + 0.5)
        gomito = spalla + 25 * np.array([math.cos(braccio), math.sin(braccio)])
        polso = gomito + 22 * np.array([math.cos(avambraccio), math.sin(avambraccio)])
        anca = spalla + np.array([0.0, 40.0])
        coscia = math.pi / 2 + 0.6 * math.sin(p + 1.0)
        ginocchio = anca + 30 * np.array([math.cos(coscia), math.sin(coscia)])
        gamba = coscia + 0.5 + 0.5 * math.sin(p + 2.0)
        caviglia = ginocchio + 28 * np.array([math.cos(gamba), math.sin(gamba)])
        for nome, xy in (
            ("spalla", spalla), ("gomito", gomito), ("polso", polso), ("anca", anca),
            ("ginocchio", ginocchio), ("caviglia", caviglia), ("tallone", caviglia + np.array([-6, 3])),
            ("metatarso", caviglia + np.array([8, 4])), ("punta", caviglia + np.array([12, 4])),
        ):  # fmt: skip
            punti[f"{nome} {lato}"] = (float(xy[0]), float(xy[1]))
    return punti


def della_rete(f: int) -> tuple[np.ndarray, np.ndarray]:
    xy, voti = np.zeros((26, 2)), np.zeros(26)
    for nome, xy_vero in vero(f).items():
        base, lato = nome.split()
        posto = POSTI[base][0 if lato == "dx" else 1]
        xy[posto], voti[posto] = xy_vero, 0.9
        if lato == "sx" and base in ("gomito", "polso") and coperto(f):
            xy[posto], voti[posto] = (xy_vero[0] + 12, xy_vero[1] - 10), 0.3  # dove la rete lo mette male
    return xy, voti


class ReteDellaCorsa:
    nome = "rete finta"

    def __init__(self):
        self.indice = 0

    def persone(self, rgb):
        punti = np.array(list(vero(self.indice).values()))
        return np.array([[*(punti.min(axis=0) - 5), *(punti.max(axis=0) + 5), 0.9]])

    def punti(self, rgb, riquadro):
        xy, voti = della_rete(self.indice)
        self.indice += 1
        return xy, voti


def eventi(analisi: Analisi) -> None:
    for lato, primo in (("dx", PRIMO_CONTATTO), ("sx", PRIMO_CONTATTO + FALCATA // 2)):
        for contatto in range(primo, N, FALCATA):
            analisi.vai(contatto)
            analisi.aggiungi_evento(f"contatto {lato}")
            if contatto + 3 < N:
                analisi.vai(contatto + 3)
                analisi.aggiungi_evento(f"stacco {lato}")
    analisi.vai(0)


def riconosci(analisi: Analisi) -> None:
    esito = EsitoCorpo(modello="rete finta", motivo_fine="finito")
    for f in range(N):
        xy, voti = della_rete(f)
        esito.indici.append(f)
        esito.xy.append(xy)
        esito.fiducia.append(voti)
        esito.taglia.append(80.0)
        esito.agganciati.append(np.zeros(26, dtype=bool))
    esito.visti = list(range(N))
    analisi.applica_corpo(esito)


def _dove(traccia, analisi: Analisi, f: int):
    riga = int(np.searchsorted(traccia.pts, analisi.video.pts[f]))
    if riga < len(traccia) and int(traccia.pts[riga]) == int(analisi.video.pts[f]):
        return tuple(traccia.xy[riga]), traccia.provenienze[riga], traccia.metodi[riga]
    return None


def _errore_coperto(analisi: Analisi, traccia, punto: str) -> float:
    fotogrammi = [f for f in range(N) if coperto(f)]
    return float(
        np.mean([np.hypot(*(np.array(_dove(traccia, analisi, f)[0]) - vero(f)[punto])) for f in fotogrammi])
    )


def test_lo_scheletro_nella_sessione(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    assert not analisi.adatta_lo_scheletro()  # senza un riconoscimento non c'è niente da adattare
    riconosci(analisi)
    assert analisi.scheletro_da_rifare()
    assert analisi.adatta_lo_scheletro() and not analisi.scheletro_da_rifare()
    # Il braccio coperto: la rete lo mette male (15 px), lo scheletro dal prima al dopo.
    for punto in ("gomito sx", "polso sx"):
        assert _errore_coperto(analisi, analisi.traccia_punti(punto), punto) > 14
        assert _errore_coperto(analisi, analisi.traccia_dello_scheletro(punto), punto) < 2.5
    # La rete resta com'è; le misure leggono lo scheletro.
    f = next(f for f in range(N) if coperto(f))
    rete, scheletro = analisi.traccia_punti("gomito sx"), analisi.traccia_dello_scheletro("gomito sx")
    assert _dove(rete, analisi, f)[1] is Provenienza.DEDOTTO and "voto basso" in _dove(rete, analisi, f)[2]
    assert _dove(scheletro, analisi, f)[1] is Provenienza.DEDOTTO  # la rete lì non lo vede
    unita = analisi.sessione.traccia_punti(analisi.nome_traccia("gomito sx"))
    assert unita is analisi.traccia_per_l_analisi("gomito sx")
    assert _dove(unita, analisi, f)[0] == _dove(scheletro, analisi, f)[0]
    # Un tuo punto vince, subito, anche prima di rifare lo scheletro.
    analisi.vai(f)
    analisi.punto_corrente = "gomito sx"
    analisi.tocca(150.0, 80.0)
    assert _dove(analisi.traccia_per_l_analisi("gomito sx"), analisi, f)[:2] == (
        (150.0, 80.0),
        Provenienza.MISURATO_MANUALE,
    )
    assert analisi.scheletro_da_rifare()
    # Nel fotogramma: le articolazioni (non quella del tuo punto) e che cosa dire nel riquadro.
    articolazioni = {p.punto for p in analisi.articolazioni_nel_frame(f)}
    assert "polso sx" in articolazioni and "gomito sx" not in articolazioni
    assert all(p.origine == ORIGINE_SCHELETRO for p in analisi.articolazioni_nel_frame(f))
    dedotti, _ = analisi.scheletro_nel_frame_a_parole(f)
    assert "polso sx" in dedotti
    misure, unita_di_misura = analisi.pezzi_dello_scheletro()
    assert unita_di_misura == "px" and misure["braccio"] == pytest.approx(25.0, abs=0.5)
    corsie = {c.arto: c for c in analisi.corsie_degli_arti()}
    assert any(stato == "dedotto" for *_, stato in corsie["braccio sx"].tratti)
    # Si salva con la sessione e si riapre già fatto.
    analisi.adatta_lo_scheletro()
    dati = sessione_in_dict(analisi.sessione)
    di_nuovo = Analisi(sessione_da_dict(dati, analisi.sessione.sorgenti_intere()), analisi.id_video)
    assert di_nuovo.traccia_dello_scheletro("polso sx") is not None and not di_nuovo.scheletro_da_rifare()
    # Togliendolo, le misure tornano sulla rete.
    assert analisi.togli_lo_scheletro() and analisi.traccia_dello_scheletro("polso sx") is None
    assert analisi.traccia_per_l_analisi("polso sx") is analisi.traccia_punti("polso sx")


def test_una_sessione_con_il_ritmo_torna_alla_rete(video_di_prova, cache):
    """Una sessione di un programma più vecchio, con il braccio ricostruito dal ritmo: aprendola, i punti
    della rete tornano com'erano."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    riconosci(analisi)
    f = next(f for f in range(N) if coperto(f))
    pts = int(analisi.video.pts[f])
    traccia = analisi.traccia_punti("gomito sx")
    prima = _dove(traccia, analisi, f)
    metodo = f"{prima[2]}, {NOTA_RITMO}"
    analisi.sessione.imposta_derivata(traccia.con_campione(pts, 1.0, 2.0, Provenienza.DEDOTTO, metodo))
    analisi.sessione.presentazione[RITMO] = {
        analisi.id_video: {"metodo": prima[2], "originali": {"gomito sx": {str(pts): list(prima[0])}}}
    }
    dati = sessione_in_dict(analisi.sessione)
    riaperta = Analisi(sessione_da_dict(dati, analisi.sessione.sorgenti_intere()), analisi.id_video)
    assert _dove(riaperta.traccia_punti("gomito sx"), riaperta, f) == prima
    assert RITMO not in riaperta.sessione.presentazione and riaperta.modificata


def test_misure_e_centro_di_massa_seguono_lo_scheletro(video_di_prova, cache):
    """Le misure e il centro di massa in memoria si rifanno quando lo scheletro cambia, non solo quando
    cambiano i punti della rete."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    riconosci(analisi)
    analisi._aggiungi_misure_possibili()
    nome = next(n for n, r in analisi.sessione.misure.items() if any("gomito sx" in i for i in r.ingredienti))
    prima = analisi._misura_calcolata(nome)
    assert analisi.adatta_lo_scheletro()
    dopo = analisi._misura_calcolata(nome)
    fresca = analisi.sessione.calcola_misura(nome)
    assert dopo is not prima
    assert np.allclose(np.asarray(dopo.valori, float), np.asarray(fresca.valori, float), equal_nan=True)
    if analisi.sessione.punti_calcolati:
        centro = next(iter(analisi.sessione.punti_calcolati))
        assert np.allclose(
            analisi._punto_calcolato(centro).xy, analisi.sessione.calcola_punto(centro).xy, equal_nan=True
        )
    # Le traiettorie unite non vedono lo strato dello scheletro come punti a parte.
    assert not any("mignolo" in voce for voce in analisi.voci_unite())


def test_annullare_riconosci_toglie_lo_scheletro(video_di_prova, cache):
    from tva_app.storia import Storia

    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    storia = Storia(analisi)
    riconosci(analisi)
    assert storia.registra()
    assert analisi.adatta_lo_scheletro()
    assert not storia.registra()  # lo scheletro non è un passo
    assert storia.annulla()
    assert analisi.corpo_riconosciuto() is None
    assert analisi.traccia_dello_scheletro("gomito sx") is None
    assert analisi.traccia_per_l_analisi("gomito sx") is None and not analisi.articolazioni_nel_frame(5)
    assert storia.ripeti() and analisi.corpo_riconosciuto() is not None and analisi.scheletro_da_rifare()


def test_lo_scheletro_salvato_vecchio_si_rifa(video_di_prova, cache):
    """Salvato dopo una correzione, prima che lo scheletro si rifacesse: riaprendo si sa che è da rifare."""
    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    riconosci(analisi)
    assert analisi.adatta_lo_scheletro()
    salvata = Analisi(
        sessione_da_dict(sessione_in_dict(analisi.sessione), analisi.sessione.sorgenti_intere()),
        analisi.id_video,
    )
    assert not salvata.scheletro_da_rifare() and not salvata.modificata
    analisi.vai(4)
    analisi.punto_corrente = "polso dx"
    analisi.tocca(160.0, 95.0)
    riaperta = Analisi(
        sessione_da_dict(sessione_in_dict(analisi.sessione), analisi.sessione.sorgenti_intere()),
        analisi.id_video,
    )
    assert riaperta.scheletro_da_rifare()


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
def finestra(applicazione, video_di_prova, cache, tmp_path):
    QSettings().setValue("vista/passo", "segna")
    QSettings().remove(CHIAVE_SCHELETRO)
    QSettings().remove(CHIAVE_MODO_SCHELETRO)
    analisi = Analisi.da_video(video_di_prova, **cache)
    eventi(analisi)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy", cartella_modelli=tmp_path / "modelli")
    finestra.crea_stimatore_corpo = ReteDellaCorsa
    finestra.resize(1300, 800)
    finestra.show()
    finestra.pagine.currentWidget().setCurrentIndex(1)  # la scheda Punti
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


ATTESA_SCHELETRO = 30.0
"""Lo scheletro si adatta in un altro thread: con il PC carico (tutte le prove insieme) ci può mettere."""


def _adattato(finestra) -> bool:
    return (
        finestra.lavoro_scheletro is None
        and not finestra.analisi.scheletro_da_rifare()
        and bool(finestra.analisi.lunghezze_dello_scheletro())
    )


def test_dopo_riconosci_da_solo_e_dopo_una_correzione(finestra):
    analisi, scheda, linea = finestra.analisi, finestra.scheda_corpo, finestra.cursore
    altezza = linea.height()
    scheda.pulsante.click()  # «Riconosci» con la rete finta
    assert _attendi(lambda: finestra.lavoro_corpo is None and analisi.corpo_riconosciuto(), ATTESA_SCHELETRO)
    assert _attendi(
        lambda: _adattato(finestra), ATTESA_SCHELETRO
    )  # lo scheletro si adatta da solo, in un altro thread
    assert _errore_coperto(analisi, analisi.traccia_dello_scheletro("polso sx"), "polso sx") < 2.5
    finestra._aggiorna()
    assert "adattato" in scheda.conto_scheletro.text() and "dalla ripresa" in scheda.testo_scheletro.text()
    assert any(c.arto == "braccio sx" for c in linea.arti) and linea.height() > altezza  # la corsia
    # Una tua correzione: lo scheletro si rifà poco dopo, e non è un passo da annullare.
    storia = finestra.storia
    finestra._registra_storia()  # il passo di «Riconosci», se il suo turno non è ancora venuto
    passi = len(storia.indietro)
    f = next(f for f in range(N) if coperto(f))
    finestra._vai(f)
    analisi.punto_corrente = "gomito sx"
    finestra._tap(151.0, 81.0)
    assert analisi.scheletro_da_rifare()
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    finestra._registra_storia()
    assert len(storia.indietro) == passi + 1  # solo il tap
    gomito = _dove(analisi.traccia_dello_scheletro("gomito sx"), analisi, f)[0]
    assert np.hypot(gomito[0] - 151.0, gomito[1] - 81.0) < 1.0  # lo scheletro passa per il tuo punto
    # Ctrl+Z toglie il tap; lo scheletro si rifà sui punti di prima.
    finestra._annulla()
    assert _dove(analisi.traccia_punti("gomito sx"), analisi, f)[1] is Provenienza.DEDOTTO
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    gomito = _dove(analisi.traccia_dello_scheletro("gomito sx"), analisi, f)[0]
    assert np.hypot(*(np.array(gomito) - vero(f)["gomito sx"])) < 2.0
    # «Rifai lo scheletro» lo rifà adesso.
    scheda.rifai_scheletro.click()
    assert finestra.lavoro_scheletro is not None and _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)


def test_sul_video_scheletro_rete_o_tutti_e_due(finestra):
    analisi, scheda, vista = finestra.analisi, finestra.scheda_corpo, finestra.vista
    riconosci(analisi)
    finestra._aggiorna()
    assert _attendi(lambda: _adattato(finestra), ATTESA_SCHELETRO)
    finestra._vai(next(f for f in range(N) if coperto(f)))
    assert _attendi(lambda: vista.tap_possibile)
    assert vista.modo_scheletro == "tutti"
    visibili = vista.punti_visibili()
    nello_scheletro = {p.punto for p in visibili if p.origine == ORIGINE_SCHELETRO}
    assert {"gomito sx", "polso sx", "caviglia dx"} <= nello_scheletro
    assert not any(p.origine == ORIGINE_RETE and p.punto in nello_scheletro for p in visibili)
    immagini = {"tutti": vista.grab().toImage()}
    for modo, pulsante in zip(("scheletro", "rete", "tutti"), scheda.modi_scheletro.buttons(), strict=True):
        pulsante.click()
        assert vista.modo_scheletro == modo and QSettings().value(CHIAVE_MODO_SCHELETRO) == modo
        immagini[modo] = vista.grab().toImage()
        if modo == "rete":  # come prima dello scheletro: i punti della rete, nessuna articolazione
            assert not any(p.origine == ORIGINE_SCHELETRO for p in vista.punti_visibili())
    assert immagini["scheletro"] != immagini["tutti"] != immagini["rete"]
    # Un'articolazione si prende come un punto: trascinata, diventa tua.
    articolazione = next(p for p in vista.punti_visibili() if p.punto == "polso sx")
    assert articolazione.origine == ORIGINE_SCHELETRO
    assert set(VOCABOLARIO_SCHELETRO.punti) >= {"polso sx", "mignolo dx"}
