"""Forze per appoggio da una corsa simulata di cui si conoscono le forze vere."""

import numpy as np
import pytest

from tva_core.dinamica import G, area_frontale, etichetta_standard, resistenza_aria, stima_forze

FPS = 240
MASSA, STATURA = 70.0, 1.80


def _corsa(fasi, v0=9.0, fz_media=1500.0, fx_netta=120.0, passo_fine=200):
    """Centro di massa campionato a 240 fps; `fasi`: ("volo" o "contatto", frame), che iniziano a
    metà tra due frame. Si parte in volo (stacco segnato al frame 0); un contatto finale senza
    stacco chiude l'ultimo volo.

    Fz = semisinusoide, Fx = spinta a semisinusoide più frenata-spinta a media nulla, aria vera.
    Restituisce tempi, posizioni ai frame, eventi, forze medie vere (Fx, Fz) degli appoggi completi.
    """
    limiti, frame = [], 0
    for tipo, durata in fasi:
        limiti.append((tipo, frame, frame + durata))
        frame += durata
    dt = 1 / FPS / passo_fine
    t = (np.arange(frame * passo_fine) + 0.5) * dt - 0.5 / FPS
    fx, fz = np.zeros_like(t), np.zeros_like(t)
    vere, eventi, lato = [], [(0, "stacco sx")], "dx"
    for n, (tipo, inizio, fine) in enumerate(limiti):
        if tipo != "contatto":
            continue
        dentro = slice(inizio * passo_fine, fine * passo_fine)
        u = (np.arange((fine - inizio) * passo_fine) + 0.5) / ((fine - inizio) * passo_fine)
        fz[dentro] = fz_media * np.pi / 2 * np.sin(np.pi * u)
        fx[dentro] = fx_netta * np.pi / 2 * np.sin(np.pi * u) - 400 * np.sin(2 * np.pi * u)
        eventi.append((inizio, f"contatto {lato}"))
        if n < len(limiti) - 1:
            eventi.append((fine, f"stacco {lato}"))
            vere.append((fx[dentro].mean(), fz[dentro].mean()))
        lato = "sx" if lato == "dx" else "dx"
    vx, vy = np.empty_like(t), np.empty_like(t)
    vx[0], vy[0] = v0, 0.3
    for i in range(1, len(t)):  # l'aria dipende dalla velocità: si integra passo per passo
        ax = (fx[i - 1] - resistenza_aria(vx[i - 1], STATURA, MASSA)) / MASSA
        vx[i] = vx[i - 1] + ax * dt
        vy[i] = vy[i - 1] + (fz[i - 1] / MASSA - G) * dt
    x = np.concatenate([[0.0], np.cumsum(0.5 * (vx[1:] + vx[:-1]) * dt)])
    y = 1.0 + np.concatenate([[0.0], np.cumsum(0.5 * (vy[1:] + vy[:-1]) * dt)])
    tempi = np.arange(frame) / FPS
    xy = np.column_stack([np.interp(tempi, t, x), np.interp(tempi, t, y)])
    return tempi, xy, eventi, vere


FASI = [
    ("volo", 26), ("contatto", 22), ("volo", 28), ("contatto", 23), ("volo", 27), ("contatto", 22),
    ("volo", 28), ("contatto", 23), ("volo", 27), ("contatto", 22), ("volo", 26), ("contatto", 5),
]  # fmt: skip


def test_forze_medie_esatte_senza_rumore():
    tempi, xy, eventi, vere = _corsa(FASI)
    forze = stima_forze(tempi, np.arange(len(tempi)), xy, eventi, MASSA, STATURA)
    assert len(forze.appoggi) == 5 and not forze.avvisi
    for appoggio, (fx, fz) in zip(forze.appoggi, vere, strict=True):
        assert appoggio.forza_avanti_n == pytest.approx(fx, abs=1.0)
        assert appoggio.forza_verticale_n == pytest.approx(fz, abs=1.0)
        assert appoggio.impulso_verticale_ns == pytest.approx(fz * appoggio.durata_s, abs=0.1)
        assert 20 < appoggio.aria_n < 35  # a 9 m/s, 70 kg, 1,80 m
    primo = forze.appoggi[0]
    assert primo.lato == "dx" and forze.appoggi[1].lato == "sx"
    assert primo.durata_s == pytest.approx(22 / FPS)
    assert primo.angolo_gradi == pytest.approx(np.degrees(np.arctan2(vere[0][0], vere[0][1])), abs=0.05)
    assert forze.g_misurata == pytest.approx(G, abs=0.01)


@pytest.mark.parametrize(
    ("etichetta", "attesa"),
    [
        ("contatto dx", "contatto dx"), ("contatto sx 2", "contatto sx"),
        ("primo appoggio sx", "contatto sx"),
        ("Primo stacco sx", "stacco sx"), ("Stacco destro", "stacco dx"), ("2° contatto sx", "contatto sx"),
        ("contatto sx n.3", "contatto sx"), ("ultimo appoggio del piede dx", "contatto dx"),
        # restano momenti chiave
        ("massima flessione in appoggio sx", "massima flessione in appoggio sx"), ("sparo", "sparo"),
        ("appoggio", "appoggio"), ("contatto sx dx", "contatto sx dx"), ("10 m", "10 m"),
    ],
)  # fmt: skip
def test_etichette_riconosciute(etichetta, attesa):
    assert etichetta_standard(etichetta) == attesa


def test_momenti_chiave_che_sono_contatti_e_stacchi():
    """Un contatto o uno stacco segnato come momento chiave con un nome proprio vale lo stesso."""
    tempi, xy, eventi, vere = _corsa(FASI)
    nomi = {"contatto": "{n}° appoggio {lato}", "stacco": "stacco {lato} {n}"}
    liberi = []
    for n, (frame, etichetta) in enumerate(eventi):
        tipo, lato = etichetta.split()
        liberi.append((frame, nomi[tipo].format(n=n, lato=lato)))
    forze = stima_forze(tempi, np.arange(len(tempi)), xy, liberi, MASSA, STATURA)
    assert len(forze.appoggi) == 5 and not forze.avvisi
    assert forze.appoggi[0].forza_verticale_n == pytest.approx(vere[0][1], abs=1.0)


def test_con_rumore_l_errore_sta_nell_incertezza():
    rng = np.random.default_rng(7)
    tempi, xy, eventi, vere = _corsa(FASI)
    scarti = []
    for _ in range(40):
        rumore = xy + rng.normal(0, 0.001, xy.shape)
        forze = stima_forze(tempi, np.arange(len(tempi)), rumore, eventi, MASSA, STATURA)
        for appoggio, (fx, fz) in zip(forze.appoggi, vere, strict=True):
            scarti += [
                (appoggio.forza_avanti_n - fx) / appoggio.incertezza_avanti_n,
                (appoggio.forza_verticale_n - fz) / appoggio.incertezza_verticale_n,
            ]
        assert forze.sigma_posizione_m == pytest.approx(0.001, rel=0.3)
        assert abs(forze.g_misurata - G) < 4 * forze.sigma_g
    # L'incertezza dichiarata è realistica: gli scarti normalizzati hanno deviazione vicina a 1.
    assert 0.6 < np.std(scarti) < 1.4


def test_pochi_frame_per_volo_bastano():
    tempi, xy, eventi, vere = _corsa(FASI)
    scelti = [i for i in range(len(tempi)) if i % 7 == 0]  # il coach tocca un frame ogni 7
    forze = stima_forze(tempi, np.array(scelti), xy[scelti], eventi, MASSA, STATURA)
    assert len(forze.appoggi) == 5
    for appoggio, (fx, fz) in zip(forze.appoggi, vere, strict=True):
        assert appoggio.forza_avanti_n == pytest.approx(fx, abs=1.0)
        assert appoggio.forza_verticale_n == pytest.approx(fz, abs=1.0)


def test_scala_sbagliata_scoperta_da_g():
    tempi, xy, eventi, _ = _corsa(FASI)
    forze = stima_forze(tempi, np.arange(len(tempi)), xy * 1.06, eventi, MASSA, STATURA)
    assert forze.g_misurata == pytest.approx(G * 1.06, rel=0.01)
    assert any("controlla la calibrazione" in a for a in forze.avvisi)


def test_dati_incompleti():
    tempi, xy, eventi, _ = _corsa(FASI)
    solo_alcuni = [i for i in range(len(tempi)) if not 49 <= i < 77]  # un frame solo nel secondo volo
    senza_stacco = [e for e in eventi if e != (248, "stacco dx")]
    forze = stima_forze(tempi, np.array(solo_alcuni), xy[solo_alcuni], senza_stacco, MASSA)
    assert [a.contatto for a in forze.appoggi] == [126, 176]
    testo = " ".join(forze.avvisi)
    assert "contatto dx al frame 227 senza stacco" in testo
    assert "almeno 2 frame" in testo and "aria è trascurata" in testo
    # Senza lo stacco iniziale il primo appoggio non ha un volo prima.
    forze = stima_forze(tempi, np.arange(len(tempi)), xy, eventi[1:], MASSA, STATURA)
    assert forze.appoggi[0].contatto == 76 and "lo stacco prima" in " ".join(forze.avvisi)


def test_aria():
    assert area_frontale(1.80, 70) == pytest.approx(0.50, abs=0.01)
    assert resistenza_aria(10, 1.80, 70) == pytest.approx(27, abs=1)
    assert resistenza_aria(10, 1.80, 70, vento=2) < resistenza_aria(10, 1.80, 70)
