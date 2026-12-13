"""Quello che il tipo di analisi propone: la lista degli eventi da segnare nel passo Segna e la scheda
delle misure nel passo Analizza, per la partenza dai blocchi e per la corsa."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.benvenuto import ULTIMO_TIPO
from tva_app.controllo import Analisi, formatta_valore
from tva_app.finestra import Finestra
from tva_app.tipo import lista_del_tipo, prossimo_da_segnare, scheda_del_tipo
from tva_core import ANALISI_LIBERA, Verso

PRONTI = {
    "anca dx": (100, 100), "spalla dx": (160, 110), "ginocchio dx": (130, 140), "caviglia dx": (110, 175),
    "metatarso dx": (125, 178),
    "anca sx": (100, 100), "spalla sx": (160, 110), "ginocchio sx": (105, 150), "caviglia sx": (70, 170),
    "metatarso sx": (85, 176),
}  # fmt: skip
"""L'atleta nei «pronti» che corre verso destra: il piede destro è davanti, le spalle sotto il bacino."""


@pytest.fixture
def analisi(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)  # 30 fotogrammi a 30 al secondo
    analisi.imposta_tipo_analisi("blocchi")
    return analisi


def _evento(analisi, frame, etichetta):
    analisi.vai(frame)
    analisi.aggiungi_evento(etichetta)


def _punti(analisi, frame, punti):
    analisi.vai(frame)
    for punto, xy in punti.items():
        analisi.punto_corrente = punto
        analisi.tocca(*xy)


def _voci(analisi) -> dict[str, dict]:
    return {titolo: {r.nome: r for r in righe} for titolo, righe in scheda_del_tipo(analisi)}


# --------------------------------------------------------------------------- la lista


def test_la_lista_dei_blocchi_dice_che_cosa_e_segnato_e_che_cosa_viene_dopo(analisi):
    righe = lista_del_tipo(analisi)
    assert [r.evento.chiave for r in righe] == [
        "pronti", "via", "primo_movimento", "stacco_dietro", "uscita", "passi",
    ]  # fmt: skip
    assert not any(r.fatto for r in righe) and {r.quando for r in righe} == {"da segnare"}
    assert prossimo_da_segnare(righe).chiave == "pronti"

    _evento(analisi, 2, "pronti")
    righe = lista_del_tipo(analisi)
    assert (righe[0].fatto, righe[0].frame, righe[0].quando) == (True, 2, "frame 3")  # il via non c'è ancora
    assert prossimo_da_segnare(righe).chiave == "via"

    _evento(analisi, 5, "via")  # quello che Dok scrive da solo ha la stessa etichetta
    _evento(analisi, 8, "primo movimento")
    _evento(analisi, 12, "uscita dai blocchi")  # fuori ordine: si può
    righe = lista_del_tipo(analisi)
    assert [r.quando for r in righe[:5]] == ["-0.100 s", "0.000 s", "+0.100 s", "da segnare", "+0.233 s"]
    assert prossimo_da_segnare(righe).chiave == "stacco_dietro"  # il primo che manca

    # I passi: valgono i contatti e gli stacchi di sempre, e serve almeno un appoggio intero.
    _evento(analisi, 15, "contatto dx")
    passi = lista_del_tipo(analisi)[-1]
    assert (passi.quando, passi.fatto) == ("1 segnato", False)
    _evento(analisi, 18, "primo stacco dx")  # un momento chiave che dice stacco e piede vale come stacco
    passi = lista_del_tipo(analisi)[-1]
    assert (passi.quando, passi.fatto) == ("2 segnati", True)

    _evento(analisi, 10, "stacco dal blocco dietro")
    assert prossimo_da_segnare(lista_del_tipo(analisi)) is None
    # Lo stacco dal blocco non dice quale piede: resta un momento, non entra negli appoggi.
    assert [p.lato for p in analisi.passi()] == ["dx"]


def test_la_corsa_chiede_solo_contatti_e_stacchi_e_l_analisi_libera_niente(analisi):
    analisi.imposta_tipo_analisi("corsa")
    righe = lista_del_tipo(analisi)
    assert [r.evento.nome for r in righe] == ["contatti e stacchi"]
    assert prossimo_da_segnare(righe) is None  # si segnano con i pulsanti, non con Invio
    for tipo in (ANALISI_LIBERA, "biathlon"):
        analisi.imposta_tipo_analisi(tipo)
        assert lista_del_tipo(analisi) == [] and scheda_del_tipo(analisi) == []


# --------------------------------------------------------------------------- la scheda


def test_la_scheda_della_partenza_dice_che_cosa_manca(analisi):
    voci = _voci(analisi)
    assert list(voci) == ["Linea e blocchi", "Nei «pronti»", "Uscita dai blocchi", "Primi passi"]
    assert list(voci["Linea e blocchi"]) == ["oggetti della scena"]  # finché non ce n'è nessuno
    assert {r.manca for r in voci["Nei «pronti»"].values()} == {"manca «pronti»"}
    assert voci["Uscita dai blocchi"]["dal via al primo movimento"].manca == "manca via"
    assert voci["Uscita dai blocchi"]["velocità del centro di massa"].manca == "manca uscita"
    assert voci["Primi passi"]["appoggi"].manca == "mancano contatti e stacchi"

    _evento(analisi, 3, "pronti")
    pronti = _voci(analisi)["Nei «pronti»"]
    # Senza il verso di corsa non si sa quale gamba è davanti, né le inclinazioni.
    assert pronti["ginocchio davanti"].manca == "dichiara il verso di corsa"
    assert pronti["inclinazione del busto"].manca == "dichiara il verso di corsa"
    assert pronti["bacino sopra le spalle"].manca == "mancano i punti: anca, spalla"

    analisi.dichiara_verso(Verso.DESTRA)
    pronti = _voci(analisi)["Nei «pronti»"]
    assert pronti["ginocchio davanti"].manca == "mancano i piedi di tutte e due le gambe"
    assert pronti["inclinazione del busto"].manca == "mancano i punti: anca, spalla"


def test_la_scheda_della_partenza_legge_le_misure_nei_momenti(analisi):
    analisi.dichiara_verso(Verso.DESTRA)
    _punti(analisi, 3, PRONTI)
    _evento(analisi, 3, "pronti")
    misure = {m.nome: m for m in analisi.misure_nel_frame(3)}
    pronti = _voci(analisi)["Nei «pronti»"]
    # Il piede destro è più avanti: la gamba davanti è la destra, e lo dice.
    assert pronti["ginocchio davanti (dx)"].valore == formatta_valore(misure["angolo interno ginocchio dx"])
    assert pronti["ginocchio dietro (sx)"].valore == formatta_valore(misure["angolo interno ginocchio sx"])
    assert pronti["anca davanti (dx)"].valore == formatta_valore(misure["flessione anca dx"])
    assert pronti["inclinazione del busto"].valore == formatta_valore(misure["inclinazione busto dx"])
    assert pronti["bacino sopra le spalle"].manca == "serve la calibrazione"

    analisi.dichiara_verso(Verso.SINISTRA)  # corre dall'altra parte: davanti c'è la sinistra
    assert "ginocchio davanti (sx)" in _voci(analisi)["Nei «pronti»"]
    analisi.dichiara_verso(Verso.DESTRA)

    _evento(analisi, 6, "via")
    _evento(analisi, 9, "primo movimento")
    _evento(analisi, 12, "uscita dai blocchi")
    uscita = _voci(analisi)["Uscita dai blocchi"]
    assert uscita["dal via al primo movimento"].valore == "0.100 s"
    assert uscita["dal via all'uscita"].valore == "0.200 s"
    assert uscita["inclinazione del busto"].manca == "mancano i punti: anca, spalla"  # in quel fotogramma
    assert uscita["velocità del centro di massa"].manca.startswith("manca il centro di massa")

    # I primi passi: solo gli appoggi dopo l'uscita, con la tibia della gamba d'appoggio al contatto.
    _evento(analisi, 1, "contatto sx")
    _evento(analisi, 2, "stacco sx")
    _evento(analisi, 15, "contatto dx")
    _punti(analisi, 15, {"ginocchio dx": (140, 120), "caviglia dx": (120, 170)})
    _evento(analisi, 18, "stacco dx")
    _evento(analisi, 21, "contatto sx")
    passi = _voci(analisi)["Primi passi"]
    tibia = formatta_valore({m.nome: m for m in analisi.misure_nel_frame(15)}["inclinazione tibia dx"])
    assert list(passi) == ["1° appoggio (dx)"]
    assert passi["1° appoggio (dx)"].valore == f"appoggio 0.100 s · volo 0.100 s · tibia {tibia}"


def test_la_scheda_della_corsa_riassume_i_passi(corsa):
    analisi = corsa.analisi  # 240 fotogrammi al secondo, piano calibrato, due appoggi interi
    corsa.corpo_nei_voli(analisi)
    analisi.imposta_tipo_analisi("corsa")
    assert [r.fatto for r in lista_del_tipo(analisi)] == [True]
    voci = _voci(analisi)
    assert list(voci) == [
        "Passi", "Al contatto, in media", "Nell'appoggio, in media", "Allo stacco, in media",
        "Destra e sinistra",
    ]  # fmt: skip
    passi = voci["Passi"]
    assert passi["appoggi segnati"].valore == "2"
    assert passi["appoggio medio"].valore == f"{(22 + 23) / 2 / 240:.3f} s"
    assert passi["volo medio"].valore == f"{(28 + 27) / 2 / 240:.3f} s"
    assert passi["frequenza media"].valore == f"{240 / 50:.2f} passi/s"  # da un contatto all'altro
    assert voci["Destra e sinistra"]["appoggio"].valore == f"dx {22 / 240:.3f} s · sx {23 / 240:.3f} s"
    # I punti del corpo ci sono solo nei voli: agli appoggi le posizioni non si possono leggere.
    contatto = voci["Al contatto, in media"]
    assert contatto["ginocchio"].manca == "mancano i punti: anca, ginocchio, caviglia"
    assert contatto["piede davanti al centro di massa"].manca == "mancano i punti: centro di massa, metatarso"

    # Con i punti della gamba d'appoggio al contatto e allo stacco, le medie arrivano.
    for frame, lato in ((26, "dx"), (76, "sx")):
        _punti(analisi, frame, {f"anca {lato}": (100, 60), f"ginocchio {lato}": (100, 100),
                                f"caviglia {lato}": (140, 100)})  # fmt: skip
    # Con il piano calibrato gli angoli sono quelli veri, non quelli dell'immagine: si confronta con loro.
    ginocchia = [
        {m.nome: m for m in analisi.misure_nel_frame(frame)}[f"angolo interno ginocchio {lato}"].valore
        for frame, lato in ((26, "dx"), (76, "sx"))
    ]
    medio = f"{sum(ginocchia) / 2:.1f}°"
    assert _voci(analisi)["Al contatto, in media"]["ginocchio"].valore == f"{medio} · 2 appoggi"
    # «Allo stacco» si legge nell'ultimo fotogramma a terra, quello prima dello stacco segnato (48).
    _punti(analisi, 47, {"spalla dx": (100, 20), "anca dx": (100, 60), "ginocchio dx": (80, 100)})
    anca = {m.nome: m for m in analisi.misure_nel_frame(47)}["flessione anca dx"]
    stacco = _voci(analisi)["Allo stacco, in media"]["flessione dell'anca"]
    assert stacco.valore == f"{formatta_valore(anca)} · 1 appoggio"


# --------------------------------------------------------------------------- nella finestra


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
def finestra(applicazione, tmp_path, video_di_prova):
    QSettings().clear()
    QSettings().setValue(ULTIMO_TIPO, "blocchi")
    QSettings().setValue("vista/passo", "segna")
    finestra = Finestra(cartella_proxy=tmp_path / "proxy")
    finestra.resize(1400, 850)
    finestra.show()
    finestra.apri_video(video_di_prova, chiedi=False)
    assert _attendi(lambda: finestra.vista.tap_possibile)
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _invio(finestra):
    return finestra.scorciatoie_dubbio[1]


def test_nel_passo_segna_invio_segna_il_prossimo_evento_e_un_clic_porta_al_fotogramma(finestra):
    lista = finestra.lista_del_tipo
    assert lista.isVisible() and lista.conto.text() == "0 DI 6"
    assert [r.evento.chiave for r in lista._righe][:2] == ["pronti", "via"]
    assert lista._righe[0].segna.isVisible() and not lista._righe[1].segna.isVisible()
    assert _invio(finestra).isEnabled() and not finestra.scorciatoie_dubbio[0].isEnabled()

    finestra._vai(3)
    _invio(finestra).activated.emit()
    assert finestra.analisi.eventi() == [(3, "pronti")]
    assert lista.conto.text() == "1 DI 6" and lista.prossimo.chiave == "via"
    assert lista._righe[0].quando.text() == "frame 4" and lista._righe[1].segna.isVisible()

    finestra._vai(6)
    QTest.mouseClick(lista._righe[1].segna, Qt.MouseButton.LeftButton)  # «Segna qui» fa lo stesso
    assert (6, "via") in finestra.analisi.eventi() and lista._righe[0].quando.text() == "-0.100 s"

    finestra._vai(20)
    QTest.mouseClick(lista._righe[0].nome, Qt.MouseButton.LeftButton)  # una riga segnata porta lì
    assert finestra.analisi.indice == 3
    QTest.mouseClick(lista._righe[4].nome, Qt.MouseButton.LeftButton)  # una non segnata non fa niente
    assert finestra.analisi.indice == 3

    # Un disegno a metà viene prima: Invio lo finisce e non segna niente.
    eventi, disegni = finestra.analisi.eventi(), len(finestra.analisi.sessione.disegni)
    finestra._scegli_strumento("polilinea")
    finestra.vista._tracciato = [(10.0, 10.0), (40.0, 30.0)]
    finestra.vista._ancore_tracciato = [None, None]
    _invio(finestra).activated.emit()
    assert finestra.analisi.eventi() == eventi and not finestra.vista._tracciato
    assert len(finestra.analisi.sessione.disegni) == disegni + 1
    finestra._scegli_strumento("seleziona")

    # Invio vale per la lista solo con la scheda Eventi davanti, e solo se il tipo ha una lista.
    finestra.pagine.currentWidget().setCurrentIndex(1)
    assert not _invio(finestra).isEnabled()
    finestra.pagine.currentWidget().setCurrentIndex(0)
    assert _invio(finestra).isEnabled()
    finestra._cambia_tipo("corsa")
    assert lista.isVisible() and lista.conto.text() == "0 DI 1" and not _invio(finestra).isEnabled()
    finestra._cambia_tipo(ANALISI_LIBERA)
    assert lista.isHidden() and not _invio(finestra).isEnabled()


def test_nel_passo_analizza_la_scheda_segue_la_sessione(finestra):
    scheda = finestra.scheda_del_tipo
    assert not scheda.isVisible()  # il passo aperto è Segna
    finestra._scegli_passo("analizza")
    assert scheda.isVisible() and "Scheda della partenza" in scheda.titolo.text()
    assert "manca «pronti»" in scheda.testo.text() and "manca via" in scheda.testo.text()

    for frame, etichetta in ((6, "via"), (9, "primo movimento")):
        finestra._vai(frame)
        finestra._evento(etichetta)
    assert "0.100 s" in scheda.testo.text() and "manca via" not in scheda.testo.text()

    finestra._cambia_tipo("corsa")
    assert (
        "Scheda della corsa" in scheda.titolo.text() and "mancano contatti e stacchi" in scheda.testo.text()
    )
    finestra._cambia_tipo(ANALISI_LIBERA)
    assert scheda.isHidden()
