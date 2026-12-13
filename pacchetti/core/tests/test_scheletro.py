"""Lo scheletro che si adatta al video, su corse inventate: una corsa che accelera (le falcate cambiano, come
in partenza), con la rete che sbaglia dove sbaglia davvero: il braccio lontano dietro il busto messo sul
braccio vicino con il voto basso, picchi con il voto alto, dita piegate sotto la pianta."""

import math

import numpy as np
import pytest

from tva_core.piede import DITA_IN_GIU, DITA_IN_SU, angolo_delle_dita
from tva_core.scheletro import (
    PESO_COACH,
    PESO_SICURO,
    PESO_VOTO_BASSO,
    FormaDelPiede,
    Osservato,
    _Catena,
    _risolvi,
    adatta,
)

FPS, N = 240.0, 360
COSCIA, GAMBA, BRACCIO, AVAMBRACCIO = 60.0, 57.0, 44.0, 38.0
PIEDE = FormaDelPiede(tallone=9.0, cerniera=(-12.0, -14.0), dita=7.0, mignolo=(4.0, 2.5))


def _fase() -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(N) / FPS
    frequenza = 1.6 + 0.8 * t / t[-1]  # da 1,6 a 2,4 falcate al secondo: le falcate cambiano
    return np.cumsum(frequenza) / FPS, 0.5 + 0.4 * t / t[-1]


def corsa() -> dict[str, np.ndarray]:
    fase, ampiezza = _fase()
    t = np.arange(N) / FPS
    avanti = 100 + np.cumsum(300 + 300 * t / t[-1]) / FPS
    punti = {}
    for lato, sfasamento in (("dx", 0.0), ("sx", 0.5)):
        p = 2 * math.pi * (fase + sfasamento)
        spalla = np.stack([avanti, 100 + 3 * np.sin(4 * math.pi * fase)], axis=1)
        braccio = math.pi / 2 + ampiezza * np.sin(p)
        avambraccio = braccio - 1.0 - 0.3 * np.sin(p + 0.5)
        catena = _Catena(lato, (f"spalla {lato}", f"gomito {lato}", f"polso {lato}"), (BRACCIO, AVAMBRACCIO))
        punti |= catena.posa(np.stack([spalla[:, 0], spalla[:, 1], braccio, avambraccio], axis=1))[0]
        anca = spalla + np.array([0.0, 75.0])
        coscia = math.pi / 2 + 0.6 * np.sin(p + 1.0)
        gamba = coscia + 0.5 + 0.5 * np.sin(p + 2.0)
        retro = 2.68 + 0.3 * np.sin(p + 1.5)
        piega = np.radians(30) * np.maximum(0, np.sin(p + 3.0))
        dita = retro + PIEDE.asse + PIEDE.verso * piega
        catena = _Catena(
            lato, (f"anca {lato}", f"ginocchio {lato}", f"caviglia {lato}"), (COSCIA, GAMBA), PIEDE
        )
        punti |= catena.posa(np.stack([anca[:, 0], anca[:, 1], coscia, gamba, retro, dita], axis=1))[0]
    return punti


def rete(punti: dict[str, np.ndarray], seme: int = 1) -> tuple[dict[str, list], dict[str, np.ndarray]]:
    """Quello che darebbe la rete: tutto un po' mosso e sicuro, tranne gli sbagli, che si ritornano."""
    caso = np.random.default_rng(seme)
    oss = {
        nome: [xy + caso.normal(0, 1.2, xy.shape), np.full(N, PESO_SICURO)]
        for nome, xy in punti.items()
        if not nome.startswith("metatarso")  # la cerniera la rete non la vede
    }
    fase, _ = _fase()
    sbagli = {}
    # Il braccio lontano dietro il busto: la rete lo mette sul braccio vicino, con il voto basso.
    dietro = np.abs(np.sin(2 * math.pi * (fase + 0.5))) < 0.55
    for nome in ("gomito", "polso"):
        oss[f"{nome} sx"][0][dietro] = punti[f"{nome} dx"][dietro] + caso.normal(0, 1.5, (dietro.sum(), 2))
        oss[f"{nome} sx"][1][dietro] = PESO_VOTO_BASSO
        sbagli[f"{nome} sx"] = dietro
    # Picchi: il gomito vicino sbagliato con il voto alto, due fotogrammi alla volta.
    picchi = np.isin(np.arange(N), [60, 61, 200, 201, 300, 301])
    oss["gomito dx"][0][picchi] += np.array([22.0, -18.0])
    sbagli["gomito dx"] = picchi
    # Le dita piegate sotto la pianta, con il voto alto, a gruppi di tre fotogrammi.
    for lato in ("dx", "sx"):
        piegate = np.zeros(N, dtype=bool)
        for f in caso.choice(N - 3, 10, replace=False):
            piegate[f : f + 3] = True
        oss[f"punta {lato}"][0][piegate] = punti[f"metatarso {lato}"][piegate] + np.array([1.5, 7.0])
        sbagli[f"punta {lato}"] = piegate
    return oss, sbagli


def _osservati(oss: dict[str, list]) -> dict[str, Osservato]:
    return {nome: Osservato(xy, peso) for nome, (xy, peso) in oss.items()}


def _errore(a: np.ndarray, b: np.ndarray, dove: np.ndarray) -> np.ndarray:
    return np.hypot(*(a[dove] - b[dove]).T)


@pytest.fixture(scope="module")
def adattato():
    punti = corsa()
    oss, sbagli = rete(punti)
    osservati = _osservati(oss)
    return punti, osservati, sbagli, adatta(osservati, N, FPS)


def test_il_braccio_coperto_va_dal_prima_al_dopo(adattato):
    punti, osservati, sbagli, scheletro = adattato
    for nome, limite in (("gomito sx", 3.0), ("polso sx", 4.0)):
        dove = sbagli[nome]
        della_rete = _errore(osservati[nome].xy, punti[nome], dove).mean()
        dello_scheletro = _errore(scheletro.xy[nome], punti[nome], dove).mean()
        assert della_rete > 15 and dello_scheletro < limite, (nome, della_rete, dello_scheletro)
    # Dove la rete l'ha visto con il voto basso, lo scheletro non si fida: sostegno basso.
    assert scheletro.sostegno["gomito sx"][sbagli["gomito sx"]].max() <= PESO_VOTO_BASSO


def test_i_picchi_non_tirano_e_le_dita_non_si_piegano_sotto(adattato):
    punti, osservati, sbagli, scheletro = adattato
    dove = sbagli["gomito dx"]
    assert _errore(osservati["gomito dx"].xy, punti["gomito dx"], dove).mean() > 25
    assert _errore(scheletro.xy["gomito dx"], punti["gomito dx"], dove).max() < 2.0
    assert scheletro.sostegno["gomito dx"][dove].max() < 0.1  # il picco non lo sostiene
    for lato in ("dx", "sx"):
        nome = f"punta {lato}"
        errore = _errore(scheletro.xy[nome], punti[nome], sbagli[nome])
        assert errore.mean() < 2.0 and errore.max() < 3.0  # la rete lì sbaglia di 9 px
        piega = [
            angolo_delle_dita(
                *(scheletro.xy[f"{p} {lato}"][f] for p in ("tallone", "caviglia", "metatarso", "punta"))
            )
            for f in range(N)
        ]
        assert min(piega) >= -DITA_IN_GIU - 1.0 and max(piega) <= DITA_IN_SU + 1.0


def test_lunghezze_dalla_ripresa_e_pezzi_rigidi(adattato):
    punti, _, _, scheletro = adattato
    assert scheletro.lunghezze["braccio sx"] == pytest.approx(BRACCIO, abs=0.5)
    assert scheletro.lunghezze["coscia dx"] == pytest.approx(COSCIA, abs=0.5)
    for a, b, lunghezza in (("spalla sx", "gomito sx", BRACCIO), ("ginocchio dx", "caviglia dx", GAMBA)):
        tratti = np.hypot(*(scheletro.xy[b] - scheletro.xy[a]).T)
        assert np.ptp(tratti) < 1e-6 and tratti[0] == pytest.approx(lunghezza, abs=0.5)
    # La cerniera la rete non la vede: viene dal 73% del piede, a pochi pixel da quella vera.
    assert _errore(scheletro.xy["metatarso dx"], punti["metatarso dx"], np.ones(N, bool)).mean() < 4.0
    for nome in ("caviglia dx", "tallone sx", "punta dx", "polso dx"):
        assert _errore(scheletro.xy[nome], punti[nome], np.ones(N, bool)).mean() < 1.5


def test_il_punto_del_coach_vince():
    punti = corsa()
    oss, sbagli = rete(punti, seme=2)
    f = int(np.flatnonzero(sbagli["polso sx"])[5])
    voluto = punti["polso sx"][f] + np.array([3.0, -2.0])  # il coach lo vede lì
    oss["polso sx"][0][f], oss["polso sx"][1][f] = voluto, PESO_COACH
    scheletro = adatta(_osservati(oss), N, FPS)
    assert np.hypot(*(scheletro.xy["polso sx"][f] - voluto)) < 0.5
    assert scheletro.sostegno["polso sx"][f] == pytest.approx(1.0)


def test_nell_appoggio_le_dita_stanno_ferme():
    """Un appoggio vero: la cerniera ferma a terra, il tallone che si alza, la punta ferma; la rete muove
    tutti i punti del piede di un pixel e mezzo. Con l'appoggio la punta dello scheletro sta ferma."""
    n, cerniera = 40, np.array([300.0, 400.0])
    piede = PIEDE
    catena = _Catena("dx", ("anca dx", "ginocchio dx", "caviglia dx"), (COSCIA, GAMBA), piede)
    piatto = -piede.asse  # le dita lungo il terreno (verso +x) quando il piede è piatto
    for segno in (1.0, -1.0):
        retro = piatto + segno * np.radians(np.linspace(0, 30, n))
        q = np.zeros((n, 6))
        q[:, 4], q[:, 5] = retro, 0.0
        if np.all(catena.piega_delle_dita(q)[1:] > 0):
            break
    caviglia = cerniera - np.stack([_ruota_v(a, piede.cerniera) for a in retro])
    anca = caviglia + np.stack([np.linspace(-20, 40, n), np.full(n, -105.0)], axis=1)
    distanza = np.hypot(*(caviglia - anca).T)
    dentro = np.arccos((COSCIA**2 + distanza**2 - GAMBA**2) / (2 * COSCIA * distanza))
    verso_caviglia = np.arctan2(*(caviglia - anca)[:, ::-1].T)
    q[:, 0:2], q[:, 2] = anca, verso_caviglia - dentro  # il ginocchio avanti
    ginocchio = anca + COSCIA * np.stack([np.cos(q[:, 2]), np.sin(q[:, 2])], axis=1)
    q[:, 3] = np.arctan2(*(caviglia - ginocchio)[:, ::-1].T)
    vero = catena.posa(q)[0]
    assert np.ptp(vero["punta dx"], axis=0).max() < 1e-9  # la verità ha la punta ferma
    caso = np.random.default_rng(3)
    oss = {
        nome: Osservato(xy + caso.normal(0, 1.5, xy.shape), np.full(n, PESO_SICURO))
        for nome, xy in vero.items()
        if nome != "metatarso dx"
    }
    con_il_coach = np.zeros(n)
    con_il_coach[n // 2] = PESO_COACH  # il coach ha messo il metatarso in un fotogramma
    oss["metatarso dx"] = Osservato(
        np.where(con_il_coach[:, None] > 0, vero["metatarso dx"], np.nan), con_il_coach
    )
    mosse = []
    for appoggi in (None, {"dx": [(0, n - 1)]}):
        scheletro = adatta(oss, n, FPS, appoggi)
        mosse.append(np.hypot(*(scheletro.xy["punta dx"] - scheletro.xy["punta dx"].mean(axis=0)).T).max())
    libera, ferma = mosse
    assert ferma < 1.6 and ferma < 0.75 * libera  # la rete la muove di un pixel e mezzo per fotogramma
    assert _errore(scheletro.xy["punta dx"], vero["punta dx"], np.ones(n, bool)).max() < 2.0
    assert _errore(scheletro.xy["metatarso dx"], vero["metatarso dx"], np.ones(n, bool)).mean() < 2.5


def _ruota_v(a: float, v) -> np.ndarray:
    return np.array([math.cos(a) * v[0] - math.sin(a) * v[1], math.sin(a) * v[0] + math.cos(a) * v[1]])


def test_l_atleta_che_esce_e_rientra():
    punti = corsa()
    oss, _ = rete(punti, seme=4)
    breve, lungo = slice(100, 140), slice(200, 360)  # 1/6 di secondo e due terzi di secondo
    for _, peso in oss.values():
        peso[breve] = 0
        peso[lungo] = 0
    scheletro = adatta(_osservati(oss), N, FPS)
    assert np.isfinite(scheletro.xy["gomito dx"][breve]).all()  # un buco breve si chiude
    assert np.isnan(scheletro.xy["gomito dx"][lungo]).all()  # fuori dal video non si inventa


def test_il_sistema_a_bande():
    caso = np.random.default_rng(0)
    for n, d in ((1, 4), (2, 6), (5, 4), (64, 6), (65, 4)):
        banda = np.zeros((n * d, n * d))
        for f in range(n):
            for g in range(max(0, f - 2), min(n, f + 3)):
                banda[f * d : (f + 1) * d, g * d : (g + 1) * d] = 1
        j = caso.normal(size=(n * d, n * d)) * np.triu(banda)
        a = (j.T @ j) * banda + 0.5 * np.eye(n * d)
        b = caso.normal(size=(n, d))
        blocchi = [[a[f * d : (f + 1) * d, g * d : (g + 1) * d] for g in range(n)] for f in range(n)]
        diag = np.stack([blocchi[f][f] for f in range(n)])
        uno = np.stack([blocchi[f][f + 1] for f in range(n - 1)]) if n > 1 else np.zeros((0, d, d))
        due = np.stack([blocchi[f][f + 2] for f in range(n - 2)]) if n > 2 else np.zeros((0, d, d))
        x = _risolvi(diag, uno, due, b)
        assert x == pytest.approx(np.linalg.solve(a, b.ravel()).reshape(n, d), abs=1e-9)


def test_senza_un_punto_dell_arto_l_arto_non_si_fa():
    """La rete non ha mai visto il gomito sinistro: il braccio sinistro non si adatta, il resto sì."""
    oss, _ = rete(corsa())
    del oss["gomito sx"]
    scheletro = adatta(_osservati(oss), N, FPS)
    assert "polso sx" not in scheletro.xy and "polso dx" in scheletro.xy
