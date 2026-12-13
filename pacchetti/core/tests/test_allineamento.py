"""Il reset dei sensori: il fermo, l'asse di lato, il verso, l'inclinazione. Tutto su un sensore finto,
montato storto su un tronco o su un piede di cui si conosce il movimento."""

import math

import numpy as np
import pytest

from tva_core import allineamento as al

HZ = 200


def _ruota(asse: str, angolo: float) -> np.ndarray:
    c, s = math.cos(angolo), math.sin(angolo)
    if asse == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if asse == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


MONTAGGIO = _ruota("z", math.radians(70)) @ _ruota("x", math.radians(100)) @ _ruota("y", math.radians(12))
"""Dal sensore al pezzo di corpo (avanti, sinistra, alto): un sensore girato a caso."""


def _morbido(t: np.ndarray, da: float, a: float) -> np.ndarray:
    """Una rampa liscia da 0 a 1 fra due istanti."""
    x = np.clip((t - da) / (a - da), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _sensore(piega: np.ndarray, avanza: np.ndarray, hz: int = HZ, montaggio: np.ndarray = MONTAGGIO):
    """Quello che legge un sensore su un pezzo di corpo che si piega in avanti di `piega` (rad) e
    accelera in avanti di `avanza` (m/s²): tempi, accelerazione, velocità angolare, rollio, beccheggio."""
    n = len(piega)
    tempi = (np.arange(n) * 1e9 / hz).round().astype(np.int64)
    giro = np.gradient(piega, 1 / hz)[:, None] * montaggio[1][None, :]  # attorno all'asse di lato
    accelerazione, rollio, beccheggio = np.empty((n, 3)), np.empty(n), np.empty(n)
    for i in range(n):
        al_mondo = _ruota("y", piega[i]) @ montaggio
        accelerazione[i] = al_mondo.T @ np.array([avanza[i], 0.0, al.G])
        beccheggio[i] = -math.asin(al_mondo[2, 0])
        rollio[i] = math.atan2(al_mondo[2, 1], al_mondo[2, 2])
    return tempi, accelerazione, giro, rollio, beccheggio


def _tronco(hz: int = HZ, corsa: bool = True):
    """Cammina, sta fermo in piedi da 1 a 2,5 s, si piega di 45°, aspetta, poi corre rialzandosi."""
    t = np.arange(int(9 * hz)) / hz
    piega = math.radians(4) * np.sin(2 * np.pi * 1.5 * t) * (t < 0.9)
    piega = piega + math.radians(45) * _morbido(t, 2.6, 3.3)
    avanza = np.zeros_like(t)
    if corsa:
        piega = piega - math.radians(33) * _morbido(t, 5.0, 8.5)
        piega = piega + math.radians(3) * np.sin(2 * np.pi * 4.5 * t) * (t > 5.0)
        avanza = 3.0 * ((t > 5.0) & (t < 7.0))
    return t, piega, avanza


def _piede(hz: int = HZ):
    """Fermo in piedi da 1 a 2,5 s; poi il tallone va giù (all'indietro, come sui blocchi) e si corre:
    il piede gira fra -20° e 130° e va avanti a scatti, da fermo al doppio dell'atleta."""
    t = np.arange(int(9 * hz)) / hz
    piega = -math.radians(20) * _morbido(t, 2.6, 3.2)
    corre = t > 4.5
    fase = 2 * np.pi * 2.0 * (t - 4.5)
    piega = piega + corre * math.radians(75) * (1 - np.cos(fase))
    atleta = np.clip(3.0 * (t - 4.5), 0.0, 7.0)
    velocita = atleta * (1 - np.cos(fase)) * corre
    return t, piega, np.gradient(velocita, 1 / hz)


def _angolo(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(math.acos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def test_la_verticale_dagli_angoli_e_quella_dell_accelerometro_da_fermi():
    _, piega, avanza = _tronco()
    _, accelerazione, _, rollio, beccheggio = _sensore(piega * 0, avanza * 0)
    alto = al.verticale_dagli_angoli(rollio, beccheggio)
    assert np.allclose(alto, accelerazione / al.G, atol=1e-9)
    assert np.allclose(alto[0], MONTAGGIO[2])  # l'alto del corpo, scritto negli assi del sensore


def test_il_fermo_si_trova_e_un_buco_lo_interrompe():
    t, piega, avanza = _tronco()
    tempi, _, giro, _, _ = _sensore(piega, avanza)
    tratti = al.tratti_fermi(tempi, giro)
    assert len(tratti) >= 2  # in piedi, e poi piegato in attesa
    inizio, fine = tratti[0]
    assert tempi[inizio] / 1e9 == pytest.approx(1.0, abs=0.3)
    assert tempi[fine - 1] / 1e9 == pytest.approx(2.6, abs=0.3)
    # senza i campioni fra 1,6 e 2,0 s il fermo in piedi si spezza in due pezzi troppo corti
    resta = (t < 1.6) | (t > 2.0)
    senza = al.tratti_fermi(tempi[resta], giro[resta])
    assert all(tempi[resta][i] / 1e9 > 2.9 for i, _ in senza)
    assert al.tratti_fermi(tempi[:2], giro[:2]) == []
    assert al.campioni_mancanti(tempi) == 0.0
    assert al.campioni_mancanti(tempi[resta]) == pytest.approx(0.4 / 9, abs=0.005)


def test_il_fermo_comune_e_il_primo_in_cui_stanno_fermi_tutti():
    t, piega, avanza = _tronco()
    tempi, _, giro, _, _ = _sensore(piega, avanza)
    piede = giro.copy()
    piede[t < 1.4] = 1.0  # il piede si ferma dopo
    comune = al.fermo_comune([(tempi, giro), (tempi, piede)])
    assert comune is not None
    assert comune[0] / 1e9 == pytest.approx(1.6, abs=0.25)
    assert comune[1] / 1e9 == pytest.approx(2.5, abs=0.25)
    # non il più fermo (in attesa, piegato) ma il primo: è la regola delle registrazioni
    assert comune[1] / 1e9 < 3.0
    inizio, fine = al.campioni_fra(tempi, *comune)
    assert tempi[inizio] == comune[0] and tempi[fine - 1] == comune[1]
    piede[:] = 1.0
    assert al.fermo_comune([(tempi, giro), (tempi, piede)]) is None
    assert al.fermo_comune([]) is None


def test_il_tronco_si_allinea_dal_piegamento_e_dalla_corsa():
    _, piega, avanza = _tronco()
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(piega, avanza)
    giro = giro + np.radians([0.6, -0.4, 0.3])  # lo zero del giroscopio
    fermo = al.tratti_fermi(tempi, giro)[0]
    a = al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo)
    assert a is not None and a.sicuro
    assert a.origine == al.DAL_PIEGAMENTO and a.verso == al.VERSO_DALLA_CORSA
    assert _angolo(a.su, MONTAGGIO[2]) < 0.5
    assert _angolo(a.lato, MONTAGGIO[1]) < 1.0
    assert _angolo(a.avanti, MONTAGGIO[0]) < 1.0
    assert a.quota > 0.99 and a.peso == pytest.approx(1.0, abs=1e-6)
    assert np.degrees(a.zero_giro) == pytest.approx([0.6, -0.4, 0.3], abs=0.05)
    assert a.velocita == pytest.approx(6.0, abs=0.5)  # 3 m/s² per 2 s

    in_avanti, di_lato = al.inclinazione(a, rollio, beccheggio)
    assert np.degrees(in_avanti) == pytest.approx(np.degrees(piega), abs=1.0)
    assert np.abs(np.degrees(di_lato)).max() < 1.0
    avanti, alto = al.nel_piano(a, accelerazione, rollio, beccheggio)
    assert avanti == pytest.approx(avanza, abs=0.1)
    assert np.abs(alto).max() < 0.05
    attorno = al.rotazione(a, giro)
    assert attorno[20:-20] == pytest.approx(np.gradient(piega, 1 / HZ)[20:-20], abs=0.02)

    alto_del_sensore, storto, _ = a.montaggio()
    assert alto_del_sensore == al.asse_vicino(MONTAGGIO[2])[0]
    vicino = al.versore_dell_asse(alto_del_sensore)
    assert math.degrees(storto) == pytest.approx(_angolo(MONTAGGIO[2], vicino))
    al_contrario = a.invertito()
    assert not a.sicuro or al_contrario.sicuro  # l'ha deciso il coach
    assert np.degrees(al.inclinazione(al_contrario, rollio, beccheggio)[0]) == pytest.approx(
        -np.degrees(piega), abs=1.0
    )


def test_il_piede_prende_il_verso_dalla_corsa_anche_se_il_primo_movimento_e_all_indietro():
    _, piega, avanza = _piede()
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(piega, avanza)
    fermo = al.tratti_fermi(tempi, giro)[0]
    a = al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo)
    assert a is not None and a.sicuro and a.verso == al.VERSO_DALLA_CORSA
    assert _angolo(a.lato, MONTAGGIO[1]) < 1.0  # non al contrario
    assert a.velocita > 5.0
    in_avanti, _ = al.inclinazione(a, rollio, beccheggio)
    assert np.degrees(in_avanti).max() == pytest.approx(130, abs=2)  # oltre i 90° senza perdersi
    assert np.degrees(in_avanti) == pytest.approx(np.degrees(piega), abs=1.5)
    avanti, _ = al.nel_piano(a, accelerazione, rollio, beccheggio)
    assert avanti == pytest.approx(avanza, abs=0.2)


def test_a_50_hz_come_il_sacro():
    _, piega, avanza = _tronco(hz=50)
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(piega, avanza, hz=50)
    a = al.allinea(tempi, accelerazione, giro, rollio, beccheggio, al.tratti_fermi(tempi, giro)[0])
    assert a is not None and a.sicuro and _angolo(a.lato, MONTAGGIO[1]) < 1.5


def test_senza_corsa_il_verso_viene_dal_piegamento_e_non_e_sicuro():
    _, piega, avanza = _tronco(corsa=False)
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(piega, avanza)
    a = al.allinea(tempi, accelerazione, giro, rollio, beccheggio, al.tratti_fermi(tempi, giro)[0])
    assert a is not None and a.verso == al.VERSO_DAL_PIEGAMENTO and not a.sicuro
    assert a.velocita is None
    assert _angolo(a.lato, MONTAGGIO[1]) < 1.0


def test_senza_movimento_non_si_allinea_se_non_a_mano():
    t = np.arange(4 * HZ) / HZ
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(t * 0, t * 0)
    fermo = al.tratti_fermi(tempi, giro)[0]
    assert al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo) is None
    assert al.allinea(tempi, accelerazione, giro, rollio, beccheggio, (10, 11)) is None
    # a mano: l'asse del sensore più vicino all'avanti del corpo
    vicino, _ = al.asse_vicino(MONTAGGIO[0])
    a = al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo, avanti=vicino)
    assert a is not None and a.origine == al.A_MANO and a.verso == al.VERSO_A_MANO and not a.sicuro
    assert _angolo(a.avanti, MONTAGGIO[0]) < 45
    assert _angolo(a.su, MONTAGGIO[2]) < 0.5
    # un asse quasi verticale non può essere quello in avanti
    in_alto, _ = al.asse_vicino(MONTAGGIO[2])
    dritto = np.eye(3)
    dati = _sensore(t * 0, t * 0, montaggio=dritto)
    assert al.allinea(*dati, fermo, avanti="+z") is None
    assert in_alto in ("+x", "-x", "+y", "-y", "+z", "-z")


def test_un_perno_attorno_alla_verticale_non_e_l_asse_di_lato():
    # il sensore gira solo attorno all'alto (un piede che fa perno): niente asse di lato
    t = np.arange(6 * HZ) / HZ
    tempi, accelerazione, giro, rollio, beccheggio = _sensore(t * 0, t * 0)
    gira = math.radians(200) * np.sin(2 * np.pi * 1.0 * t) * (t > 2.5)
    giro = gira[:, None] * MONTAGGIO[2][None, :]
    fermo = al.tratti_fermi(tempi, giro)[0]
    assert al.allinea(tempi, accelerazione, giro, rollio, beccheggio, fermo) is None
    assert al.asse_principale(giro[:5]) is None
    assert al.primo_movimento(tempi, giro, fermo[1]) is not None
    assert al.primo_movimento(tempi, giro * 0, 0) is None
