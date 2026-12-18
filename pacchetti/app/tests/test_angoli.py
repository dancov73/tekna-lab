"""Gli angoli del corpo (`tekna-lab-angoli.md`): le quattro misure nuove, l'occhio che le mette sul video,
«quelli del tipo», il riquadro dei numeri e le voci nuove delle schede dei tipi. Figure inventate su un video
sintetico; nessun dato vero."""

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from tva_app.angoli import ElencoMisure, RigaMisura, colore, gruppo, nome_breve, valore_breve
from tva_app.controllo import POSTO_DI_PARTENZA, TIPI_MISURA_LIBERA, Analisi, convenzione
from tva_app.tipo import scheda_del_tipo
from tva_app.visibilita import Durata
from tva_core import Operazione, Verso
from tva_core.misure import Ricetta


@pytest.fixture(scope="module")
def applicazione():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def analisi(video_di_prova, cache):
    analisi = Analisi.da_video(video_di_prova, **cache)
    analisi.dichiara_verso(Verso.DESTRA)  # la verticale è quella dello schermo
    return analisi


def _metti(analisi, frame, punti):
    analisi.vai(frame)
    for punto, (x, y) in punti.items():
        analisi.punto_corrente = punto
        analisi.tocca(x, y)


def _giu(da, lunghezza, gradi):
    """Un punto che scende da `da`, inclinato di `gradi` dalla verticale, + in avanti (verso destra)."""
    r = math.radians(gradi)
    return da[0] + lunghezza * math.sin(r), da[1] + lunghezza * math.cos(r)


def _gamba(lato, anca, coscia, ginocchio, piede=0.0):
    """Anca, ginocchio, caviglia, tallone e punta di una gamba: la coscia inclinata di `coscia` gradi, il
    ginocchio con quell'angolo interno, il piede inclinato di `piede` gradi sull'orizzontale."""
    g = _giu(anca, 40, coscia)
    c = _giu(g, 40, coscia - (180 - ginocchio))
    r = math.radians(piede)
    tallone = (c[0] - 4, c[1] + 6)
    punta = (tallone[0] + 22 * math.cos(r), tallone[1] - 22 * math.sin(r))
    return {
        f"anca {lato}": anca, f"ginocchio {lato}": g, f"caviglia {lato}": c,
        f"tallone {lato}": tallone, f"punta {lato}": punta,
    }  # fmt: skip


def _valori(analisi, frame=None):
    return {m.nome: m.valore for m in analisi.misure_nel_frame(frame)}


# --------------------------------------------------------------------------- le misure nuove


def test_le_quattro_misure_nuove(analisi):
    _metti(analisi, 3, {
        "anca dx": (90, 60), "ginocchio dx": (100, 100), "caviglia dx": (100, 140),
        "tallone dx": (95, 150), "punta dx": (135, 140),
    })  # fmt: skip
    valori = _valori(analisi)
    # Il piede sale di 10 in 40: punta in alto, + 14°.
    assert valori["inclinazione piede dx"] == pytest.approx(math.degrees(math.atan2(10, 40)))
    # La tibia verticale, la punta alzata di 14°: flessione dorsale, sotto i 90°.
    assert valori["angolo tibia-piede dx"] == pytest.approx(90 - math.degrees(math.atan2(10, 40)))
    # La caviglia 10 avanti e 80 sotto l'anca.
    assert valori["inclinazione gamba dx"] == pytest.approx(math.degrees(math.atan2(10, 80)))
    ricetta = analisi.sessione.misure[analisi.nome_misura("inclinazione piede dx")]
    assert convenzione(ricetta) == "rispetto all'orizzontale, + verso l'alto"
    assert convenzione(Ricetta(Operazione.INCLINAZIONE, ("a", "b"), {"riferimento": "su"})).startswith(
        "rispetto alla verticale"
    )


def test_l_inclinazione_del_corpo_va_dal_metatarso_al_centro_di_massa(analisi):
    posa = {
        "orecchio dx": (160, 20), "spalla dx": (158, 40), "gomito dx": (170, 60), "gomito sx": (145, 58),
        "polso dx": (185, 52), "polso sx": (138, 75), "anca dx": (152, 90), "ginocchio dx": (178, 105),
        "ginocchio sx": (140, 120), "caviglia dx": (172, 140), "caviglia sx": (125, 140),
        "metatarso dx": (182, 146), "metatarso sx": (122, 150), "punta dx": (190, 148),
        "punta sx": (118, 152),
    }  # fmt: skip
    _metti(analisi, 3, posa)
    centro = analisi.centro_di_massa_nel_frame()
    assert centro is not None
    valori = _valori(analisi)
    attesa = math.degrees(math.atan2(centro.x - 182, 146 - centro.y))  # dalla verticale, + in avanti
    assert valori["inclinazione del corpo dx"] == pytest.approx(attesa, abs=1e-6)
    assert valori["inclinazione del corpo dx"] < 0 < valori["inclinazione del corpo sx"]  # dietro, davanti


# --------------------------------------------------------------------------- sul video


def test_l_occhio_quelli_del_tipo_e_il_riquadro(analisi):
    analisi.imposta_tipo_analisi("corsa")
    _metti(analisi, 3, _gamba("dx", (100, 60), 25, 150) | {"spalla dx": (104, 20)})
    analisi.aggiungi_misura_libera("mia", TIPI_MISURA_LIBERA[0], ["anca dx", "caviglia dx"])
    chiave = "angolo interno ginocchio dx"
    assert analisi.misura_sul_video(chiave)  # punti messi a mano: la regola di partenza
    analisi.metti_sul_video(chiave, False)
    assert analisi.visibilita(f"misura:{chiave}").durata is Durata.MAI and not analisi.misura_sul_video(
        chiave
    )
    analisi.metti_sul_video(chiave, True)
    assert analisi.misura_sul_video(chiave)
    del_tipo = analisi.angoli_del_tipo()
    assert "inclinazione busto dx" in del_tipo and "angolo interno ginocchio dx" in del_tipo
    assert "flessione anca dx" not in del_tipo  # nella corsa non è fra quelli del tipo
    analisi.solo_quelli_del_tipo()
    accese = {c for c in analisi.nomi_misure() if analisi.misura_sul_video(c)}
    assert accese == set(del_tipo) | {"misura: mia"}  # le misure tue restano come sono
    analisi.nessuna_sul_video()
    assert not any(analisi.misura_sul_video(c) for c in analisi.nomi_misure())
    assert analisi.posto_del_riquadro == POSTO_DI_PARTENZA
    analisi.imposta_posto_del_riquadro("basso_sinistra")
    assert analisi.posto_del_riquadro == "basso_sinistra"
    analisi.imposta_posto_del_riquadro("in mezzo")  # non c'è: resta com'era
    assert analisi.posto_del_riquadro == "basso_sinistra"


def test_colori_gruppi_e_numeri_brevi():
    assert colore("angolo interno ginocchio dx") == colore("angolo interno ginocchio sx") == QColor("#FF9900")
    assert colore("qualcosa", libera=True) == QColor("#FF8C3C")
    assert gruppo("inclinazione busto dx") == "Busto e braccia"
    assert gruppo("angolo interno ginocchio sx") == "Gamba sinistra"
    assert gruppo("separazione cosce") == "Fra le due gambe"
    assert gruppo("✎ mia", libera=True) == "Misure tue"
    assert valore_breve(-5.4, "gradi", True) == "−5°" and valore_breve(155.2, "gradi", False) == "155°"
    assert valore_breve(0.404, "m", True) == "+0,40 m"


def test_l_elenco_per_zone_con_l_occhio(applicazione):
    elenco = ElencoMisure()
    accesi = []
    elenco.al_occhio = lambda chiave, acceso: accesi.append((chiave, acceso))
    righe = [
        RigaMisura("inclinazione busto dx", "inclinazione busto dx", "+8.0°", True),
        RigaMisura("angolo interno ginocchio dx", "angolo interno ginocchio dx", "155.0°", False),
        RigaMisura("misura: mia", "✎ mia", "—", True, libera=True),
    ]
    elenco.mostra(righe, "angolo interno ginocchio dx")
    zone = [elenco.topLevelItem(n).text(1) for n in range(elenco.topLevelItemCount())]
    assert zone == ["Busto e braccia", "Gamba destra", "Misure tue"]
    assert elenco.chiave_scelta() == "angolo interno ginocchio dx"
    voce = elenco.voce("angolo interno ginocchio dx")
    elenco._cliccato(voce, 0)
    assert accesi == [("angolo interno ginocchio dx", True)]
    elenco._cliccato(voce, 1)  # sul nome: la sceglie, non la accende
    assert accesi == [("angolo interno ginocchio dx", True)]
    assert [r.testo for r in elenco.righe][2] == "✎ mia: —"


def test_sul_video_l_arco_il_numero_e_il_riquadro(applicazione, analisi):
    from tva_app.vista import Vista

    _metti(analisi, 0, _gamba("dx", (160, 60), 25, 140) | {"spalla dx": (164, 15)})
    for chiave in analisi.nomi_misure():
        analisi.metti_sul_video(chiave, chiave == "angolo interno ginocchio dx")
    vista = Vista(analisi, 0, lambda *a: None)
    vista.misura_scelta = "angolo interno ginocchio dx"
    analisi.imposta_posto_del_riquadro("alto_destra")

    def arancioni(immagine, da_x, a_x):
        return sum(
            1 for x in range(da_x, a_x) for y in range(0, immagine.height())
            if (c := immagine.pixelColor(x, y)).red() > 240 and 130 < c.green() < 170 and c.blue() < 40
        )  # fmt: skip

    def disegnata():
        # Un'immagine più larga del fotogramma: la figura sta a sinistra, il riquadro in alto a destra.
        immagine = QImage(900, 360, QImage.Format.Format_RGB32)
        immagine.fill(QColor("#26332D"))
        vista.disegna_su(immagine)
        return immagine

    immagine = disegnata()
    assert arancioni(immagine, 100, 260) > 40  # i segmenti, l'arco e il numero del ginocchio
    assert arancioni(immagine, 600, 900) > 10  # il numero grande nel riquadro, in alto a destra
    analisi.imposta_posto_del_riquadro("spento")
    assert arancioni(disegnata(), 600, 900) == 0


def test_nel_riquadro_i_nomi_corti():
    assert nome_breve("angolo interno ginocchio dx") == "ginocchio dx"
    assert nome_breve("angolo tibia-piede sx") == "tibia-piede sx"
    assert nome_breve("inclinazione busto dx") == "inclinazione busto dx"
    assert nome_breve("separazione cosce") == "separazione cosce"


def test_il_riquadro_va_dove_l_atleta_non_c_e(applicazione, analisi):
    """Su un portatile con le scritte di Windows al 150% il video è piccolo: il riquadro in un angolo fisso
    finiva sopra l'atleta. Di partenza va nell'angolo libero, e resta lì finché l'atleta non ci arriva."""
    from tva_app.vista import Vista

    def atleta(frame, x, y=60):
        _metti(analisi, frame, _gamba("dx", (x, y), 25, 140) | {"spalla dx": (x + 4, y - 45)})

    atleta(0, 60)  # a sinistra, fin quasi in cima
    atleta(1, 270)  # a destra
    atleta(2, 160, 112)  # in mezzo e più in basso: i due angoli in alto sono liberi
    for chiave in analisi.nomi_misure():
        analisi.metti_sul_video(chiave, chiave == "angolo interno ginocchio dx")
    vista = Vista(analisi, 0, lambda *a: None)
    assert analisi.posto_del_riquadro == POSTO_DI_PARTENZA == "libero"

    def angolo_nel(frame):
        analisi.vai(frame)
        immagine = QImage(320, 180, QImage.Format.Format_RGB32)
        immagine.fill(QColor("#26332D"))
        vista.disegna_su(immagine)
        return vista._angolo_del_riquadro

    assert angolo_nel(0) == "alto_destra"
    assert angolo_nel(2) == "alto_destra"  # anche in alto a sinistra sarebbe libero: non salta
    assert angolo_nel(1) == "alto_sinistra"


# --------------------------------------------------------------------------- nelle schede dei tipi


def _voci(analisi):
    return {titolo: {r.nome: r for r in righe} for titolo, righe in scheda_del_tipo(analisi)}


def _evento(analisi, frame, etichetta):
    analisi.vai(frame)
    analisi.aggiungi_evento(etichetta)


def test_la_scheda_della_corsa_legge_ginocchio_cosce_e_separazione(analisi):
    analisi.imposta_tipo_analisi("corsa")
    # Appoggio destro dal 2 al 5 (stacco segnato nel 6, il primo in aria); la sinistra è libera.
    ginocchi = {2: 160, 3: 150, 4: 145, 5: 152, 6: 158}
    for frame, ginocchio in ginocchi.items():
        _metti(analisi, frame, _gamba("dx", (100, 60), 20 - 8 * (frame - 2), ginocchio, piede=-8)
               | _gamba("sx", (100, 60), 10 + 5 * (frame - 2), 80))  # fmt: skip
    _evento(analisi, 2, "contatto dx")
    _evento(analisi, 6, "stacco dx")
    voci = _voci(analisi)
    al_contatto = voci["Al contatto, in media"]
    assert al_contatto["ginocchio"].valore.startswith("160.0°")
    assert al_contatto["coscia d'appoggio"].valore.startswith("+20.0°")
    assert al_contatto["coscia libera"].valore.startswith("+10.0°")
    assert al_contatto["separazione delle cosce"].valore.startswith("-10.0°")  # la libera è dietro
    assert al_contatto["piede"].valore.startswith("-8.0°")
    nell_appoggio = voci["Nell'appoggio, in media"]
    assert nell_appoggio["ginocchio: il più piegato"].valore.startswith("145.0°")
    assert nell_appoggio["ginocchio: quanto si piega dal contatto"].valore == "15.0°"
    assert nell_appoggio["ginocchio: quanto si distende fino allo stacco"].valore == "7.0°"
    allo_stacco = voci["Allo stacco, in media"]
    # «Allo stacco» si legge nell'ultimo fotogramma a terra, il 5: 25 − (−4), e il ginocchio torna con
    # «il più piegato» più «quanto si distende».
    assert allo_stacco["separazione delle cosce"].valore.startswith("+29.0°")
    assert allo_stacco["ginocchio"].valore.startswith("152.0°")


def test_la_partenza_legge_la_gamba_di_spinta_decisa_nei_pronti(analisi):
    analisi.imposta_tipo_analisi("blocchi")
    # Nei «pronti» la destra sta davanti (piede più avanti); all'uscita la sinistra è già passata avanti.
    _metti(analisi, 1, _gamba("dx", (100, 90), 60, 95) | _gamba("sx", (100, 90), 20, 125)
           | {"spalla dx": (140, 100), "spalla sx": (140, 100)})  # fmt: skip
    _metti(analisi, 8, _gamba("dx", (130, 70), -30, 165) | _gamba("sx", (130, 70), 60, 90)
           | {"spalla dx": (160, 40), "spalla sx": (160, 40)})  # fmt: skip
    _evento(analisi, 1, "pronti")
    _evento(analisi, 9, "uscita dai blocchi")  # il primo fotogramma in aria: gli angoli si leggono nell'8
    voci = _voci(analisi)
    assert voci["Nei «pronti»"]["tibia davanti (dx)"].valore
    assert voci["Nei «pronti»"]["coscia dietro (sx)"].valore.startswith("+20.0°")
    uscita = voci["Uscita dai blocchi"]
    assert uscita["ginocchio della gamba di spinta (dx)"].valore.startswith("165.0°")
    assert uscita["coscia della gamba libera (sx)"].valore.startswith("+60.0°")
    incidenza = uscita["incidenza busto-tibia di spinta (dx)"].valore
    busto = _valori(analisi, 8)["inclinazione busto dx"]
    tibia = _valori(analisi, 8)["inclinazione tibia dx"]
    assert incidenza == f"{busto - tibia:+.1f}°"


def test_ostacoli_e_salto_leggono_la_gamba_a_terra_e_l_appoggio_di_stacco(analisi, video_di_prova, cache):
    analisi.imposta_tipo_analisi("ostacoli")
    # Allo stacco d'attacco il piede destro è ancora basso (spinta), il sinistro alto (attacco).
    _metti(analisi, 5, _gamba("dx", (120, 60), -35, 160) | _gamba("sx", (120, 60), 80, 70))
    _evento(analisi, 6, "stacco d'attacco")  # segnato nel primo fotogramma in aria
    stacco = _voci(analisi)["Allo stacco e all'atterraggio"]
    assert stacco["ginocchio di spinta, allo stacco (dx)"].valore.startswith("160.0°")
    assert stacco["ginocchio d'attacco, allo stacco (sx)"].valore.startswith("70.0°")
    assert stacco["coscia d'attacco, allo stacco (sx)"].valore.startswith("+80.0°")

    salto = Analisi.da_video(video_di_prova, **cache)
    salto.dichiara_verso(Verso.DESTRA)
    salto.imposta_tipo_analisi("lungo_triplo")
    for frame, ginocchio in {10: 170, 11: 150, 12: 140, 13: 155}.items():
        _metti(salto, frame, _gamba("sx", (150, 60), 15, ginocchio) | _gamba("dx", (150, 60), 50, 90))
    _evento(salto, 10, "contatto sx")
    _evento(salto, 14, "stacco del salto")
    angoli = _voci(salto)["Angoli nell'appoggio di stacco"]
    assert angoli["ginocchio al contatto (sx)"].valore.startswith("170.0°")
    assert angoli["ginocchio (sx): il più piegato"].valore == "140.0°"
    assert angoli["ginocchio (sx): quanto si piega dal contatto"].valore == "30.0°"
    assert angoli["gamba al contatto (anca-caviglia) (sx)"].valore
    salto.modificata = analisi.modificata = False


def test_l_esportazione_non_accende_la_misura_scelta(applicazione, analisi):
    from tva_app.vista import Vista

    _metti(analisi, 0, _gamba("dx", (160, 60), 25, 140))
    vista = Vista(analisi, 0, lambda *a: None)

    def disegnata():
        immagine = QImage(320, 180, QImage.Format.Format_RGB32)
        immagine.fill(QColor("#26332D"))
        vista.disegna_su(immagine)
        return immagine

    senza = disegnata()
    vista.misura_scelta = "angolo interno ginocchio dx"
    assert disegnata() == senza


def test_ogni_angolo_del_tipo_e_una_misura_standard():
    from tva_app.controllo import MISURE_CON_CENTRO_DI_MASSA, MISURE_PER_LATO
    from tva_core import TIPI_DI_ANALISI

    standard = {nome for nome, *_ in MISURE_PER_LATO} | {nome for nome, *_ in MISURE_CON_CENTRO_DI_MASSA}
    for tipo in TIPI_DI_ANALISI:
        assert set(tipo.angoli_sul_video) <= standard, tipo.chiave


def test_una_misura_di_un_altra_camera_resta_accesa(analisi, tmp_path, cache):
    from tva_io.sintetici import genera_video

    _metti(analisi, 3, {"spalla dx": (100, 20), "gomito dx": (110, 50), "polso dx": (130, 60)})
    assert analisi.misura_sul_video("angolo interno gomito dx")  # messi a mano: si vede
    altra = genera_video(tmp_path / "b.mp4", [i * 1000 for i in range(10)], larghezza=320, altezza=180)
    id_b = analisi.aggiungi_video(altra, **cache)
    analisi.scegli_video(id_b)
    analisi.sessione.presentazione.setdefault("corpo", {})[id_b] = {"modello": "rete finta"}
    analisi.dichiara_verso(Verso.DESTRA)
    _metti(analisi, 3, {"spalla dx": (100, 20), "gomito dx": (110, 50), "polso dx": (130, 60)})
    # Sulla camera B l'angolo è nuovo, ma c'era già sulla A: la regola, comune, non cambia.
    assert analisi.misura_sul_video("angolo interno gomito dx")
    analisi.modificata = False


def test_i_balzi_del_triplo_hanno_il_loro_nome_anche_senza_l_hop(analisi):
    analisi.imposta_tipo_analisi("lungo_triplo")
    _evento(analisi, 5, "stacco del salto")  # senza il contatto sull'asse
    for contatto, stacco, lato in ((10, 14, "dx"), (18, 22, "sx")):
        for frame in range(contatto, stacco):
            _metti(analisi, frame, _gamba(lato, (150, 60), 10, 150) | _gamba("sx" if lato == "dx" else "dx",
                                                                             (150, 60), 40, 90))  # fmt: skip
        _evento(analisi, contatto, f"contatto {lato}")
        _evento(analisi, stacco, f"stacco {lato}")
    balzi = _voci(analisi)["I tre balzi"]
    assert balzi["hop"].manca == "manca il contatto prima (dx o sx)"
    assert balzi["step (dx)"].valore.startswith("ginocchio più piegato 150.0°")
    assert "jump (sx)" in balzi


def test_l_appoggio_di_stacco_non_e_un_appoggio_di_prima(analisi):
    analisi.imposta_tipo_analisi("lungo_triplo")
    _metti(analisi, 2, _gamba("sx", (150, 60), 10, 150))
    _evento(analisi, 2, "contatto sx")
    _evento(analisi, 4, "stacco sx")  # quel piede si è staccato: il contatto dell'asse non è segnato
    _evento(analisi, 8, "stacco del salto")
    angoli = _voci(analisi)["Angoli nell'appoggio di stacco"]
    assert angoli["ginocchio al contatto"].manca == "manca il contatto dell'appoggio di stacco"


def test_una_zona_chiusa_resta_chiusa_quando_l_elenco_si_rifa(applicazione):
    elenco = ElencoMisure()
    righe = [
        RigaMisura("angolo interno ginocchio sx", "angolo interno ginocchio sx", "60.0°", False),
        RigaMisura("inclinazione busto dx", "inclinazione busto dx", "+8.0°", True),
    ]
    elenco.mostra(righe, "angolo interno ginocchio sx")
    sinistra = next(
        elenco.topLevelItem(n) for n in range(elenco.topLevelItemCount())
        if elenco.topLevelItem(n).text(1) == "Gamba sinistra"
    )  # fmt: skip
    sinistra.setExpanded(False)
    elenco.mostra(righe, "angolo interno ginocchio sx")  # la riga scelta è nella zona chiusa
    sinistra = next(
        elenco.topLevelItem(n) for n in range(elenco.topLevelItemCount())
        if elenco.topLevelItem(n).text(1) == "Gamba sinistra"
    )  # fmt: skip
    assert not sinistra.isExpanded()


def test_una_sessione_di_prima_ha_le_misure_nuove_su_ogni_camera(analisi, tmp_path, cache):
    from tva_io.sintetici import genera_video

    punti = {"tallone dx": (95, 150), "punta dx": (135, 140)}
    _metti(analisi, 3, punti)
    id_a = analisi.id_video
    altra = genera_video(tmp_path / "b.mp4", [i * 1000 for i in range(10)], larghezza=320, altezza=180)
    id_b = analisi.aggiungi_video(altra, **cache)
    analisi.scegli_video(id_b)
    _metti(analisi, 3, punti)
    for camera in (id_a, id_b):  # come in una sessione salvata prima delle misure nuove
        analisi.sessione.misure.pop(f"{camera}:inclinazione piede dx")
    percorso = analisi.salva(tmp_path / "prima.tva.json")
    riaperta = Analisi.da_file_sessione(percorso, **cache)
    for camera in (id_a, id_b):
        assert f"{camera}:inclinazione piede dx" in riaperta.sessione.misure
    assert not riaperta.modificata  # aprire non cambia niente da salvare


def test_un_appoggio_troppo_lungo_non_e_quello_di_stacco(analisi):
    analisi.imposta_tipo_analisi("lungo_triplo")
    _metti(analisi, 2, _gamba("sx", (150, 60), 10, 150))
    _evento(analisi, 2, "contatto sx")
    _evento(analisi, 25, "stacco del salto")  # 23 fotogrammi a 30 al secondo: in mezzo c'è un volo
    angoli = _voci(analisi)["Angoli nell'appoggio di stacco"]
    assert angoli["ginocchio al contatto"].manca == "manca il contatto dell'appoggio di stacco"
