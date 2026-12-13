"""Gli appoggi dal sensore allineato di un piede: i passi contati sulla rotazione, il tratto quieto,
l'impatto, la frenata, gli appoggi stimati, il ritardo sugli eventi segnati e la taratura."""

import math

import numpy as np
import pytest

from tva_core import allineamento as al
from tva_core.appoggi_imu import ParametriAppoggiImu, rileva_appoggi
from tva_core.appoggi_quieti import (
    ANTICIPO_IMPATTO_S,
    ParametriQuieti,
    appoggi_segnati,
    passi_doppi,
    rileva_appoggi_quieti,
    ritardo_dagli_appoggi,
)
from tva_core.taratura_appoggi import CAMPIONI_MINIMI, CampioneTaratura, Taratura

HZ = 200
PASSO_S = 0.5
PARTENZA_S = 3.0
PASSI = 8
# Dentro ogni passo doppio, contando dallo stacco (ms): la frustata, il picco di rotazione all'indietro,
# la gamba che frena in aria, l'impatto, e poi il piede a terra fino allo stacco successivo.
FRUSTATA, ALL_INDIETRO, FRENA_IN_ARIA, IMPATTO = 0.065, 0.235, 0.295, 0.385


def _ruota(asse: str, angolo: float) -> np.ndarray:
    c, s = math.cos(angolo), math.sin(angolo)
    if asse == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if asse == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


MONTAGGIO = _ruota("z", math.radians(70)) @ _ruota("x", math.radians(100)) @ _ruota("y", math.radians(12))


def _gobba(t: np.ndarray, centro: float, larga: float) -> np.ndarray:
    return np.exp(-0.5 * ((t - centro) / larga) ** 2)


def _piede(hz: int = HZ):
    """Un piede che sta fermo in piedi e da 3 s corre: tempi, accelerazione, velocità angolare, rollio
    e beccheggio come li leggerebbe un sensore attaccato storto. La velocità in avanti torna a zero a
    ogni appoggio: la frustata la dà, la gamba che frena in aria e l'impatto la tolgono."""
    t = np.arange(int((PARTENZA_S + (PASSI + 1) * PASSO_S) * hz)) / hz
    corre = t >= PARTENZA_S
    fase = np.where(corre, (t - PARTENZA_S) % PASSO_S, 0.0)
    rampa = np.clip((t - PARTENZA_S) / 0.05, 0.0, 1.0)
    gira = -math.radians(1100) * np.cos(2 * np.pi * (fase - ALL_INDIETRO) / PASSO_S) * rampa * corre
    piega = np.cumsum(gira) / hz
    avanti = np.zeros_like(t)
    alto = np.zeros_like(t)
    for passo in range(PASSI + 1):
        zero = PARTENZA_S + passo * PASSO_S
        avanti += al.G * (
            9.41 * _gobba(t, zero + FRUSTATA, 0.030)
            - 10.0 * _gobba(t, zero + FRENA_IN_ARIA, 0.025)
            - 8.0 * _gobba(t, zero + IMPATTO, 0.004)
        )
        alto += al.G * (
            6.0 * _gobba(t, zero + FRUSTATA, 0.030)
            - 4.0 * _gobba(t, zero + 0.190, 0.060)
            + 16.0 * _gobba(t, zero + IMPATTO, 0.004)
        )
    n = len(t)
    accelerazione, rollio, beccheggio = np.empty((n, 3)), np.empty(n), np.empty(n)
    for i in range(n):
        al_mondo = _ruota("y", piega[i]) @ MONTAGGIO
        accelerazione[i] = al_mondo.T @ np.array([avanti[i], 0.0, alto[i] + al.G])
        beccheggio[i] = -math.asin(al_mondo[2, 0])
        rollio[i] = math.atan2(al_mondo[2, 1], al_mondo[2, 2])
    giro = gira[:, None] * MONTAGGIO[1][None, :]
    tempi = (t * 1e9).round().astype(np.int64)
    return tempi, accelerazione, giro, rollio, beccheggio


def _allineato(dati):
    tempi, accelerazione, giro, rollio, beccheggio = dati
    fermo = al.tratti_fermi(tempi, giro)[0]
    return al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo)


def _senza(dati, da_s: float, a_s: float):
    """Gli stessi dati senza i campioni fra due istanti: un pacchetto perso."""
    resta = (dati[0] < da_s * 1e9) | (dati[0] > a_s * 1e9)
    return tuple(d[resta] for d in dati)


def test_i_passi_doppi_si_contano_sulla_rotazione_all_indietro():
    dati = _piede()
    a = _allineato(dati)
    assert a is not None and a.sicuro
    t = dati[0] / 1e9
    picchi = passi_doppi(t, al.rotazione(a, dati[2]), a.fermo[1])
    assert len(picchi) == PASSI + 1
    attesi = PARTENZA_S + ALL_INDIETRO + PASSO_S * np.arange(PASSI + 1)
    assert t[picchi] == pytest.approx(attesi, abs=0.012)
    assert passi_doppi(t[:10], np.zeros(10)) == []
    assert passi_doppi(t, np.zeros(len(t))) == []  # fermo: nessun passo


def test_ogni_appoggio_e_il_tratto_quieto_con_l_impatto_davanti():
    dati = _piede()
    a = _allineato(dati)
    appoggi = rileva_appoggi_quieti(*dati, a)
    # L'ultimo appoggio è tagliato dalla fine della registrazione: non si propone.
    assert len(appoggi) == PASSI and not any(x.stimato or x.incerto for x in appoggi)
    contatti = np.array([x.contatto_ns for x in appoggi]) / 1e9
    assert contatti == pytest.approx(PARTENZA_S + IMPATTO + PASSO_S * np.arange(PASSI), abs=0.006)
    for appoggio in appoggi:
        # Il tratto quieto comincia dopo l'impatto e finisce quando parte la frustata dello stacco.
        assert 0.004 <= (appoggio.quieto_ns[0] - appoggio.contatto_ns) / 1e9 <= 0.030
        assert appoggio.durata_sensore_s == pytest.approx(0.135, abs=0.02)
        assert appoggio.stacco_ns == appoggio.quieto_ns[1]  # senza taratura, nessuna correzione
        assert appoggio.picco_g == pytest.approx(18.0, abs=2.5)
        # All'impatto il piede andava ancora in avanti: metà di quello che l'impatto toglie.
        assert appoggio.frenata == pytest.approx(0.39, abs=0.15)
        assert appoggio.decelerazione_g == pytest.approx(-8.0, abs=2.0)
    # La correzione della taratura sposta lo stacco, non il contatto né quello che il sensore ha visto.
    corretti = rileva_appoggi_quieti(*dati, a, ParametriQuieti(correzione_stacco_s=0.02))
    assert [x.contatto_ns for x in corretti] == [x.contatto_ns for x in appoggi]
    assert corretti[2].stacco_ns - appoggi[2].stacco_ns == 20_000_000
    assert corretti[2].durata_sensore_s == appoggi[2].durata_sensore_s


def test_il_rilevamento_di_prima_prende_le_gobbe_questo_no():
    dati = _piede()
    appoggi = rileva_appoggi_quieti(*dati, _allineato(dati))
    passi = np.diff([x.contatto_ns for x in appoggi]) / 1e9
    assert passi == pytest.approx(PASSO_S, abs=0.01)
    # Con il picco più forte di ogni passo doppio il contatto cade sull'impatto solo se è il più forte:
    # qui lo è (18 g contro 11-12), ma togliendogli forza la regola di prima passa alle gobbe.
    tempi, accelerazione, giro, rollio, beccheggio = dati
    morbida = accelerazione.copy()
    t = tempi / 1e9
    fase = (t - PARTENZA_S) % PASSO_S
    impatto = (t > PARTENZA_S) & (np.abs(fase - IMPATTO) < 0.012)
    morbida[impatto] *= 0.45  # una scarpa più morbida: l'impatto scende a 8 g
    di_prima = rileva_appoggi(tempi, morbida, giro, ParametriAppoggiImu())
    sbagliati = [c for c in di_prima if abs(((c.contatto_ns / 1e9 - PARTENZA_S) % PASSO_S) - IMPATTO) > 0.03]
    assert len(sbagliati) >= PASSI - 1
    ancora = rileva_appoggi_quieti(tempi, morbida, giro, rollio, beccheggio, _allineato(dati))
    assert len(ancora) == PASSI
    assert all(abs(((x.contatto_ns / 1e9 - PARTENZA_S) % PASSO_S) - IMPATTO) < 0.02 for x in ancora)


def test_dove_mancano_campioni_l_appoggio_si_stima_e_si_dice():
    dati = _piede()
    terzo = PARTENZA_S + 3 * PASSO_S
    # Un pacchetto perso in mezzo al tratto quieto del quarto passo: l'appoggio c'è, ma stimato.
    bucato = _senza(dati, terzo + IMPATTO + 0.02, terzo + IMPATTO + 0.13)
    appoggi = rileva_appoggi_quieti(*bucato, _allineato(bucato))
    assert len(appoggi) == PASSI
    stimati = [x for x in appoggi if x.stimato]
    assert len(stimati) == 1 and "mancano campioni" in stimati[0].incerto
    assert stimati[0].contatto_ns / 1e9 == pytest.approx(terzo + IMPATTO, abs=0.02)
    assert stimati[0].frenata is None and stimati[0].picco_g is None
    assert stimati[0].durata_sensore_s == pytest.approx(0.135, abs=0.02)
    # Un pacchetto perso proprio sull'impatto: l'appoggio è misurato, il contatto è messo 25 ms prima.
    bucato = _senza(dati, terzo + IMPATTO - 0.02, terzo + IMPATTO + 0.008)
    appoggi = rileva_appoggi_quieti(*bucato, _allineato(bucato))
    incerti = [x for x in appoggi if x.incerto]
    assert len(incerti) == 1 and not incerti[0].stimato and "impatto" in incerti[0].incerto
    assert incerti[0].contatto_ns == incerti[0].quieto_ns[0] - round(ANTICIPO_IMPATTO_S * 1e9)
    assert incerti[0].frenata is None


def test_senza_corsa_non_si_propone_niente():
    tempi, accelerazione, giro, rollio, beccheggio = _piede()
    a = _allineato((tempi, accelerazione, giro, rollio, beccheggio))
    pochi = tempi < (PARTENZA_S + 2 * PASSO_S) * 1e9  # due passi soli
    assert (
        rileva_appoggi_quieti(*(d[pochi] for d in (tempi, accelerazione, giro, rollio, beccheggio)), a) == []
    )
    assert (
        rileva_appoggi_quieti(tempi[:30], accelerazione[:30], giro[:30], rollio[:30], beccheggio[:30], a)
        == []
    )


def test_il_ritardo_si_misura_sugli_appoggi_e_basta_un_contatto():
    contatti = np.array([4.0, 4.5, 5.0, 5.5])
    stacchi = contatti + 0.11
    # Il sensore arriva 130 ms dopo il video e vede gli appoggi 15 ms più corti.
    del_sensore, fine = contatti + 0.130, stacchi + 0.130 - 0.015
    ritardo = ritardo_dagli_appoggi(del_sensore, fine, contatti[1:3], stacchi[1:3])
    assert ritardo.dagli_appoggi and ritardo.affidabile and ritardo.segnati == 4
    assert ritardo.ritardo_s == pytest.approx(0.130, abs=0.001)
    assert (ritardo.contatti, ritardo.stacchi) == (2, 2)
    assert ritardo.scarti_ms == pytest.approx((130.0, 130.0), abs=0.5)
    # Con un contatto solo si misura lo stesso: qui la frustata non c'entra.
    solo = ritardo_dagli_appoggi(del_sensore, fine, contatti[2:3], np.array([]))
    assert solo.affidabile and solo.ritardo_s == pytest.approx(0.130, abs=0.001)
    # A pari merito (un passo doppio prima o dopo) vale lo spostamento più piccolo.
    assert ritardo_dagli_appoggi(contatti, stacchi, contatti[2:3], np.array([])).ritardo_s == pytest.approx(
        0.0
    )
    assert ritardo_dagli_appoggi(del_sensore, fine, np.array([]), np.array([])) is None
    assert ritardo_dagli_appoggi(np.array([]), np.array([]), contatti, stacchi) is None
    # Troppo lontano da tutto: niente di accoppiato, e allora non è affidabile.
    lontano = ritardo_dagli_appoggi(del_sensore + 5, fine + 5, contatti, stacchi)
    assert lontano is not None and not lontano.affidabile


def test_gli_appoggi_segnati_per_intero():
    contatti = np.array([1.0, 1.5, 2.0, 2.5])
    stacchi = np.array([1.12, 2.11, 2.45, 3.2])  # il secondo appoggio non ha lo stacco; 3,2 è troppo tardi
    assert appoggi_segnati(contatti, stacchi) == [(1.0, 1.12), (2.0, 2.11)]
    assert appoggi_segnati(contatti, np.array([])) == []
    assert appoggi_segnati(np.array([]), stacchi) == []


def _campione(prova: str, lato: str, numero: int, differenza: float) -> CampioneTaratura:
    return CampioneTaratura(prova, lato, 1000 + 500 * numero, 110.0 + differenza, 110.0, "2026-11-12")


def test_la_taratura_si_fa_con_gli_appoggi_di_prove_diverse():
    vuota = Taratura()
    assert not vuota.pronta and vuota.correzione_ms() is None and vuota.precisione_ms() is None
    # Un appoggio o due per prova, come nei video ripresi da vicino.
    taratura = vuota
    differenze = {"a": [14.0, 20.0], "b": [18.0], "c": [25.0, 16.0], "d": [12.0]}
    for prova, valori in differenze.items():
        taratura = taratura.con_prova(
            prova, "dx", [_campione(prova, "dx", n, d) for n, d in enumerate(valori)]
        )
        assert taratura.pronta == (len(taratura.campioni) >= CAMPIONI_MINIMI)
    assert taratura.prove == 4 and len(taratura.campioni) == 6
    assert taratura.correzione_ms() == pytest.approx(17.0)  # la mediana
    assert taratura.precisione_ms() == pytest.approx(1.4826 * 3.0)
    # Salvare di nuovo la stessa prova non la conta due volte; un altro piede è un'altra cosa.
    di_nuovo = taratura.con_prova("a", "dx", [_campione("a", "dx", 0, 15.0)])
    assert len(di_nuovo.campioni) == 5 and len(di_nuovo.della_prova("a")) == 1
    con_sinistro = taratura.con_prova("a", "sx", [_campione("a", "sx", 0, 19.0)])
    assert len(con_sinistro.campioni) == 7 and con_sinistro.prove == 4
    # Un confronto fuori misura (l'appoggio segnato non è quello del sensore) resta scritto ma non conta.
    strano = taratura.con_prova("e", "dx", [_campione("e", "dx", 0, 140.0)])
    assert len(strano.campioni) == 7 and len(strano.validi) == 6
    assert strano.correzione_ms() == pytest.approx(17.0)
    # Si scrive e si rilegge uguale.
    assert Taratura.da_dict(taratura.in_dict()) == taratura
    assert taratura.in_dict()["formato"] == "tva.taratura.appoggi"
    assert Taratura.da_dict({}) == Taratura()
