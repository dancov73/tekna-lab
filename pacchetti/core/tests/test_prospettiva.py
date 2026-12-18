"""La prospettiva fra lato vicino e lato lontano: contro una camera inventata di cui si sa tutto (nessun dato
vero). I punti del corpo stanno alla loro profondità, la camera li vede spostati, e la correzione li rimette
al loro posto."""

from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import tva_core.prospettiva as prospettiva_modulo
from tva_core import (
    VOCABOLARIO_MANUALE,
    Calibrazione,
    ImprontaFile,
    OrigineTimestamp,
    Piano,
    Provenienza,
    RicettaCalibrazione,
    Riferimento,
    RiferimentoTraccia,
    Sessione,
    Sorgente,
    TracciaPunti,
    TracciaVideo,
    Vocabolario,
    stima_omografia,
)
from tva_core.prospettiva import (
    PROFONDITA_DEL_CORPO_M,
    SCRIVI_LA_RIPRESA,
    CameraDaiDuePiani,
    FonteDelCentro,
    Prospettiva,
    camera_dai_due_piani,
    profondita,
    prospettiva_della_camera,
    segno_del_terreno,
    verso_di_corsa,
)

VIDEO = RiferimentoTraccia("cam", "video")
LARGHEZZA, ALTEZZA, FOCALE = 1920, 1080, 1450.0
CENTRO_VERO = np.array([5.0, 1.15, 6.5])
PALINE = [(x, y) for x in (3.0, 7.0) for y in (0.0, 1.0, 2.0)]
"""Due paline sul piano della corsa, con i segni a 0, 1 e 2 m."""
SEGNI = [(3.0, 0.0), (7.0, 0.0), (3.0, 1.2), (7.0, 1.2), (5.0, -1.2)]
"""Segni a terra (x, z): lungo la linea della corsa e di traverso. Nei test la z è quasi sempre misurata al
contrario della regola, lontano dalla camera, che sta alla destra dell'atleta: il programma la gira da sé."""


def _camera(pan_gradi=5.0, tilt_gradi=-3.0):
    """Una camera di fianco, in CENTRO_VERO, che guarda il piano della corsa: rotazione e traslazione."""
    p, t = np.radians(pan_gradi), np.radians(tilt_gradi)
    di_fianco = np.array([[1.0, 0, 0], [0, -1, 0], [0, 0, -1]])
    pan = np.array([[np.cos(p), 0, np.sin(p)], [0, 1, 0], [-np.sin(p), 0, np.cos(p)]])
    tilt = np.array([[1, 0, 0], [0, np.cos(t), -np.sin(t)], [0, np.sin(t), np.cos(t)]])
    rotazione = tilt @ pan @ di_fianco
    return rotazione, -rotazione @ CENTRO_VERO


def _pixel(punti3d, rumore_px=0.0, seme=0):
    rotazione, traslazione = _camera()
    nella = np.asarray(punti3d, dtype=float).reshape(-1, 3) @ rotazione.T + traslazione
    px = nella[:, :2] / nella[:, 2:3] * FOCALE + [LARGHEZZA / 2, ALTEZZA / 2]
    return px + np.random.default_rng(seme).normal(0, rumore_px, px.shape)


def _terreno_3d(segni, segno=-1.0, alto_m=0.0):
    """Un segno (x, z) del terreno nello spazio, con la z scritta dal coach: nello spazio a segno·z; `alto_m`
    sposta il terreno in su (due piani in disaccordo)."""
    return np.array([[x, alto_m, segno * y] for x, y in segni])


def _calibrazione(piano, reali, punti3d, rumore_px=0.0, seme=0):
    ricetta = RicettaCalibrazione(VIDEO, piano, tuple(Riferimento(f"r{n}", r) for n, r in enumerate(reali)))
    omografia = stima_omografia(_pixel(punti3d, rumore_px, seme), np.array(reali))
    return Calibrazione(ricetta, omografia, {}, {}, True, 0.01)


def _due_piani(rumore_px=0.0, seme=0, segno=-1.0, alto_m=0.0):
    moto = _calibrazione(Piano.MOTO, PALINE, [(x, y, 0.0) for x, y in PALINE], rumore_px, seme)
    terreno = _calibrazione(Piano.TERRENO, SEGNI, _terreno_3d(SEGNI, segno, alto_m), rumore_px, seme + 100)
    return moto, terreno


# --------------------------------------------------------------------------- le formule


def test_la_correzione_rimette_il_punto_al_suo_posto_e_l_inversa_lo_riporta_sul_piano():
    prospettiva = Prospettiva(tuple(CENTRO_VERO), FonteDelCentro.DUE_PIANI)
    moto, _ = _due_piani()
    veri = np.array([[4.2, 0.08, 0.097], [5.5, 0.08, -0.097], [5.1, 1.40, 0.202], [4.8, 0.95, -0.105]])
    letti = moto.in_metri(_pixel(veri))  # dove li mette oggi il piano della corsa
    assert np.abs(letti - veri[:, :2]).max() > 0.01  # sbagliati di centimetri
    corretti = prospettiva.nello_spazio(letti, veri[:, 2])
    assert corretti == pytest.approx(veri[:, :2], abs=1e-9)
    assert prospettiva.sul_piano(corretti, veri[:, 2]) == pytest.approx(letti, abs=1e-12)


def test_la_profondita_dei_punti_dipende_dal_lato_e_dal_verso_di_corsa():
    assert profondita("anca dx") == pytest.approx(PROFONDITA_DEL_CORPO_M["anca"])
    assert profondita("anca sx") == pytest.approx(-PROFONDITA_DEL_CORPO_M["anca"])
    assert profondita("anca dx", verso=-1) == pytest.approx(-PROFONDITA_DEL_CORPO_M["anca"])
    assert profondita("vertice") == 0.0 and profondita("orecchio dx") == 0.0 and profondita("palina") == 0.0
    assert Prospettiva((0.0, 1.0, 6.0), FonteDelCentro.RIPRESA, verso=1).lato_vicino == "destro"
    assert Prospettiva((0.0, 1.0, 6.0), FonteDelCentro.RIPRESA, verso=-1).lato_vicino == "sinistro"
    assert Prospettiva((0.0, 1.0, -6.0), FonteDelCentro.RIPRESA, verso=1).lato_vicino == "sinistro"
    assert verso_di_corsa(np.array([1.0, 2.0, 4.0])) == 1
    assert verso_di_corsa(np.array([4.0, 2.0, 1.0])) == -1
    assert verso_di_corsa(np.array([2.0, 1.9, 2.1])) == 1  # fermo


# --------------------------------------------------------------------------- la camera dai due piani


def test_dai_due_piani_senza_rumore_torna_la_camera_vera():
    moto, terreno = _due_piani()
    esito = camera_dai_due_piani(moto, terreno, LARGHEZZA, ALTEZZA)
    assert esito.camera is not None and esito.focale_stimata and esito.segno_traverso == -1
    assert esito.camera.centro == pytest.approx(CENTRO_VERO, abs=1e-3)
    assert esito.camera.profilo.fx == pytest.approx(FOCALE, rel=1e-3)


@pytest.mark.parametrize("seme", range(5))
def test_con_un_pixel_di_errore_nei_clic_la_correzione_del_corpo_cambia_di_millimetri(seme):
    """Con i clic sbagliati di un pixel la distanza della camera è incerta (su 40 prove: 14 cm in mediana,
    31 cm nel 5% peggiore), ma sui punti del corpo la stima della camera aggiunge al massimo pochi millimetri:
    la correzione dipende soprattutto dal rapporto fra altezza e distanza, che è sicuro."""
    moto, terreno = _due_piani(rumore_px=1.0, seme=seme)
    esito = camera_dai_due_piani(moto, terreno, LARGHEZZA, ALTEZZA)
    assert esito.camera is not None, esito.motivo
    centro = esito.camera.centro
    assert abs(centro[0] - CENTRO_VERO[0]) < 0.08 and abs(centro[1] - CENTRO_VERO[1]) < 0.08
    assert abs(centro[2] - CENTRO_VERO[2]) < 0.4
    assert centro[1] / centro[2] == pytest.approx(CENTRO_VERO[1] / CENTRO_VERO[2], rel=0.04)
    veri = np.array([[4.2, 0.08, 0.097], [5.5, 0.08, -0.097], [5.1, 1.40, 0.202], [4.4, 0.03, -0.12]])
    letti = moto.in_metri(_pixel(veri))
    stimata = Prospettiva(tuple(centro), FonteDelCentro.DUE_PIANI).nello_spazio(letti, veri[:, 2])
    con_la_vera = Prospettiva(tuple(CENTRO_VERO), FonteDelCentro.DUE_PIANI).nello_spazio(letti, veri[:, 2])
    assert np.abs(stimata - con_la_vera).max() < 0.004


def test_il_verso_della_z_del_terreno_si_trova_da_solo():
    """La z del terreno va verso la destra dell'atleta, come gli assi dell'ISB; qui la camera sta alla sua
    destra. Misurata al contrario (gli altri test) la camera torna lo stesso, e il terreno da solo lo dice."""
    moto, terreno = _due_piani(segno=+1.0)  # la z del terreno come la regola, verso la camera
    esito = camera_dai_due_piani(moto, terreno, LARGHEZZA, ALTEZZA)
    assert esito.camera is not None and esito.segno_traverso == 1
    assert esito.camera.centro == pytest.approx(CENTRO_VERO, abs=1e-3)
    assert segno_del_terreno(terreno, LARGHEZZA, ALTEZZA) == 1
    _moto, al_contrario = _due_piani(segno=-1.0)
    assert segno_del_terreno(al_contrario, LARGHEZZA, ALTEZZA) == -1


def test_due_piani_che_non_vanno_d_accordo_sullo_zero_delle_altezze_non_danno_la_camera():
    moto, terreno = _due_piani(alto_m=0.10)
    esito = camera_dai_due_piani(moto, terreno, LARGHEZZA, ALTEZZA)
    assert esito.camera is None and "zero delle altezze" in esito.motivo
    assert esito.terreno_y_m == pytest.approx(0.10, abs=0.01)
    prospettiva, messaggio = prospettiva_della_camera(moto, terreno, LARGHEZZA, ALTEZZA)
    assert prospettiva is None and "zero delle altezze" in messaggio and "distanza e l'altezza" in messaggio


def test_con_il_solo_piano_della_corsa_serve_la_ripresa():
    moto, _ = _due_piani()
    prospettiva, messaggio = prospettiva_della_camera(moto, None, LARGHEZZA, ALTEZZA)
    assert prospettiva is None and "terreno" in messaggio and "distanza e l'altezza" in messaggio
    dalla_ripresa, messaggio = prospettiva_della_camera(
        moto, None, LARGHEZZA, ALTEZZA, ripresa={"distanza_m": 6.5, "altezza_m": 1.15}
    )
    assert dalla_ripresa.fonte is FonteDelCentro.RIPRESA and messaggio == ""
    assert np.array(dalla_ripresa.centro) == pytest.approx(CENTRO_VERO, abs=0.05)
    assert dalla_ripresa.descrizione() == "lato vicino: destro · camera alta 1,15 m, a 6,5 m (dalla ripresa)"


# --------------------------------------------------------------------------- nella sessione


CORPO = {  # dove stanno davvero, avanti e alto; la profondità è quella del loro lato (la camera sta a +z)
    "metatarso dx": (5.30, 0.03),
    "metatarso sx": (4.40, 0.03),
    "ginocchio dx": (5.10, 0.50),
    "caviglia dx": (5.25, 0.12),
}


def _fai_sessione(verso=1):
    """Una camera, le paline del piano della corsa, i segni del terreno, e un atleta che corre verso +x
    (`verso` = 1: il lato destro verso la camera) o verso −x (−1: il sinistro verso la camera)."""
    video = TracciaVideo("video", np.array([0, 3000]), Fraction(1, 90000), np.array([True, False]),
                         LARGHEZZA, ALTEZZA, 0, OrigineTimestamp.DISPOSITIVO)  # fmt: skip
    s = Sessione("s")
    s.aggiungi_sorgente(Sorgente("cam", Path("/c.mp4"), "video", ImprontaFile("x", 1, 1), "pts", (video,)))
    s.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
    nomi = tuple(f"palina {n}" for n in range(len(PALINE))) + tuple(f"segno {n}" for n in range(len(SEGNI)))
    s.vocabolari["punti-liberi"] = Vocabolario("punti-liberi", "", "", nomi, {}, nomi)
    for nome, pixel in zip(
        nomi, _pixel([(x, y, 0.0) for x, y in PALINE] + list(_terreno_3d(SEGNI))), strict=True
    ):
        s.imposta_derivata(
            TracciaPunti.vuota(nome, VIDEO, "punti-liberi", nome, fisso=True).con_campione(
                0, *pixel, Provenienza.MISURATO_MANUALE
            )
        )
    for punto, (x, y) in CORPO.items():
        s.imposta_derivata(
            TracciaPunti.vuota(punto, VIDEO, VOCABOLARIO_MANUALE.id, punto).con_campione(
                3000, *_pixel([(x, y, profondita(punto, verso))])[0], Provenienza.MISURATO_MANUALE
            )
        )
    for punto in ("anca dx", "anca sx"):  # le anche vanno avanti di 2 m nel verso di corsa
        traccia = TracciaPunti.vuota(punto, VIDEO, VOCABOLARIO_MANUALE.id, punto)
        for pts, x in zip((0, 3000), (5.0 - verso, 5.0 + verso), strict=True):
            z = profondita(punto, verso)
            traccia = traccia.con_campione(pts, *_pixel([(x, 0.9, z)])[0], Provenienza.MISURATO_MANUALE)
        s.imposta_derivata(traccia)
    s.imposta_calibrazione(
        RicettaCalibrazione(
            VIDEO, Piano.MOTO, tuple(Riferimento(f"palina {n}", r) for n, r in enumerate(PALINE))
        )
    )
    return s


@pytest.fixture
def sessione():
    return _fai_sessione()


def _metterci_il_terreno(s):
    s.imposta_calibrazione(
        RicettaCalibrazione(
            VIDEO, Piano.TERRENO, tuple(Riferimento(f"segno {n}", r) for n, r in enumerate(SEGNI))
        )
    )


def _altezze(s):
    calibrazione = s.calibrazione(VIDEO, Piano.MOTO)
    return {p: s.traccia_sul_piano(p, calibrazione).xy[0] for p in CORPO}


def test_senza_la_camera_il_piede_vicino_sembra_piu_basso_del_lontano(sessione):
    prospettiva, messaggio = sessione.stato_della_prospettiva(VIDEO)
    assert prospettiva is None and "terreno" in messaggio
    altezze = _altezze(sessione)
    assert altezze["metatarso sx"][1] - altezze["metatarso dx"][1] > 0.02  # oggi: centimetri di differenza


def test_con_il_terreno_i_punti_del_corpo_tornano_al_loro_posto(sessione):
    _metterci_il_terreno(sessione)
    prospettiva = sessione.prospettiva(VIDEO)
    assert prospettiva is not None and prospettiva.fonte is FonteDelCentro.DUE_PIANI
    assert prospettiva.lato_vicino == "destro" and prospettiva.verso == 1
    altezze = _altezze(sessione)
    for punto, vero in CORPO.items():
        assert altezze[punto] == pytest.approx(vero, abs=2e-3), punto
    # Le paline e i segni sono punti fissi della scena: restano sul piano.
    calibrazione = sessione.calibrazione(VIDEO, Piano.MOTO)
    palina = sessione.traccia_sul_piano("palina 1", calibrazione).xy[0]
    assert palina == pytest.approx(PALINE[1], abs=1e-6)
    # La stessa prospettiva finché non cambia niente: chi la tiene in memoria per identità non rifà niente.
    assert sessione.prospettiva(VIDEO) is prospettiva


def test_dalla_ripresa_quando_manca_il_terreno(sessione):
    sessione.impostazioni["ripresa"] = {"cam": {"distanza_m": 6.5, "altezza_m": 1.15}}
    prospettiva = sessione.prospettiva(VIDEO)
    assert prospettiva is not None and prospettiva.fonte is FonteDelCentro.RIPRESA
    altezze = _altezze(sessione)
    assert abs(altezze["metatarso sx"][1] - altezze["metatarso dx"][1]) < 0.005


def test_nelle_analisi_senza_corsa_di_fianco_non_si_corregge(sessione):
    _metterci_il_terreno(sessione)
    sessione.tipo_analisi = "misure_3d"
    prospettiva, messaggio = sessione.stato_della_prospettiva(VIDEO)
    assert prospettiva is None and "non corre di fianco" in messaggio
    altezze = _altezze(sessione)
    assert altezze["metatarso sx"][1] - altezze["metatarso dx"][1] > 0.02


def test_se_l_atleta_corre_verso_le_x_che_calano_il_lato_vicino_e_il_sinistro():
    sessione = _fai_sessione(verso=-1)
    prima = _altezze(sessione)
    assert prima["metatarso dx"][1] - prima["metatarso sx"][1] > 0.02  # ora il vicino è il sinistro
    _metterci_il_terreno(sessione)
    prospettiva = sessione.prospettiva(VIDEO)
    assert prospettiva.verso == -1 and prospettiva.lato_vicino == "sinistro"
    altezze = _altezze(sessione)
    for punto, vero in CORPO.items():
        assert altezze[punto] == pytest.approx(vero, abs=2e-3), punto


def test_se_una_camera_non_torna_si_prova_la_fonte_dopo(monkeypatch):
    moto, terreno = _due_piani()
    vicina = CameraDaiDuePiani(SimpleNamespace(centro=np.array([5.0, 1.1, 0.4])), "")
    monkeypatch.setattr(prospettiva_modulo, "camera_dai_due_piani", lambda *_a: vicina)
    nessuna, messaggio = prospettiva_della_camera(moto, terreno, LARGHEZZA, ALTEZZA)
    assert nessuna is None and "dai due piani non torna" in messaggio
    assert messaggio.endswith(SCRIVI_LA_RIPRESA)  # e scriverla serve davvero:
    trovata, messaggio = prospettiva_della_camera(
        moto, terreno, LARGHEZZA, ALTEZZA, ripresa={"distanza_m": 6.5, "altezza_m": 1.15}
    )
    assert trovata is not None and trovata.fonte is FonteDelCentro.RIPRESA
    assert "dai due piani non torna" in messaggio and trovata.avviso == messaggio
