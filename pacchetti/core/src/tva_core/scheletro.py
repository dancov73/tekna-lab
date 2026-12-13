"""Lo scheletro che si adatta al video (decisione dell'utente del 10/12/2026): al posto delle correzioni una
per una (ritmo, picchi, forma del piede), un solo calcolo per tutta la ripresa.

L'atleta è fatto di pezzi rigidi, con le lunghezze di quella ripresa: braccio e avambraccio; coscia, gamba e
il piede a due pezzi (il retro, rigido, con tallone, caviglia e la cerniera sul metatarso; le dita, rigide,
con la punta dell'alluce e quella del mignolo). In ogni fotogramma lo scheletro si mette il più vicino
possibile ai punti: quelli della rete pesano con il loro voto (un punto sicuro tira, uno con il voto basso
non conta, uno assurdo si lascia da solo: la distanza conta con la perdita di Cauchy), quelli del coach
sono vincoli. Gli angoli cambiano in modo morbido nel tempo (costa l'accelerazione): dove un arto è coperto,
gomito e polso vanno dal «prima» al «dopo» seguendo l'arco, con la velocità giusta ai due bordi, come un
pendolo. Le dita piegano solo sulla cerniera, mai sotto la pianta più di DITA_IN_GIU né in su più di
DITA_IN_SU, e nell'appoggio stanno ferme a terra.

È lo stesso principio di Anipose (vincoli di lunghezza e di morbidezza nel tempo), ma nel piano della corsa,
per una camera sola. Il calcolo è un Levenberg-Marquardt sugli angoli e sulle radici (spalla, anca) di ogni
fotogramma: la matrice è a bande per blocchi (un fotogramma tocca solo i due prima e i due dopo) e si
risolve con una Cholesky a blocchi.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from tva_core.piede import DITA_IN_GIU, DITA_IN_SU

LATI = ("dx", "sx")
PUNTI_DEL_BRACCIO = ("spalla", "gomito", "polso")
PUNTI_DELLA_GAMBA = ("anca", "ginocchio", "caviglia")
PUNTI_DEL_PIEDE = ("tallone", "metatarso", "punta", "mignolo")
"""«metatarso» è la cerniera fra il retro del piede e le dita; «mignolo» la punta del mignolo, che la rete dà
come suo «metatarso»."""

PESO_SICURO = 1.0
PESO_VOTO_BASSO = 0.0
"""Un punto che la rete dà con il voto basso: è spesso coperto e sbagliato, e non conta. Lì l'arto va dal
«prima» al «dopo»: anche un peso piccolo (0,05) lo tirava su un arco sbagliato quando la rete sbaglia sempre
dello stesso tanto (provato su corse inventate: 11 px contro 0,1)."""
PESO_COACH = 400.0
"""Un punto messo dal coach: lo scheletro ci passa (venti volte più stretto di un punto sicuro)."""
SIGMA = 0.04
"""Lo scarto normale di un punto sicuro della rete, in lunghezze della coscia."""
ROBUSTO = 3.0
"""Oltre tante SIGMA un punto della rete conta sempre meno (perdita di Cauchy): un picco non tira."""
ACCELERAZIONE_ANGOLO = 150.0
"""L'accelerazione di un segmento nella corsa veloce, in rad/s² (il braccio a 2,2 Hz e 0,7 rad: 134)."""
ACCELERAZIONE_RADICE = 45.0
"""L'accelerazione della spalla e dell'anca, in cosce/s² (circa 20 m/s² con la coscia di 45 cm)."""
MORBIDO = 0.3
"""Quanto costa un'accelerazione normale, rispetto a un punto sicuro: poco, ma basta a fare l'arco dove manca
tutto."""
FERMO_A_TERRA = 0.2
"""Nell'appoggio la punta e il mignolo stanno fermi: uno spostamento di un quinto di SIGMA da un fotogramma
al successivo conta come un punto."""
LIMITE_DITA = np.radians(2.0)
"""Le dita oltre il limite: due gradi in più contano come un punto."""
CERNIERA = 0.73
"""Dove sta la cerniera se non lo dice nessuno: al 73% della lunghezza del piede dal tallone (la prima
metatarso-falangea, 179,4 su 246,1 mm in 347 piedi, Karger; fra il 70 e il 79% nelle scansioni 3D). Pesa poco:
basta che le dita pieghino nella ripresa, o che il coach metta il metatarso in un appoggio."""
BUCO_MASSIMO = 0.5
"""Un arto che non c'è per più di tanti secondi divide la ripresa in pezzi, ognuno con il suo calcolo."""
ITERAZIONI = 25
RIFINITURE = 3
"""Quante volte, al più, la forma del piede si rifà dalla posa adattata."""


@dataclass(frozen=True)
class Osservato:
    """Quello che si sa di un punto: dove sta (n × 2, NaN dove non c'è) e quanto pesa (0 dove non c'è)."""

    xy: np.ndarray
    peso: np.ndarray


@dataclass(frozen=True)
class FormaDelPiede:
    """Il piede di un lato, in pixel. Il retro ha l'origine nella caviglia e l'asse x verso il tallone; le
    dita hanno l'origine nella cerniera e l'asse x verso la punta."""

    tallone: float
    """Caviglia-tallone."""
    cerniera: tuple[float, float]
    """La cerniera nel riferimento del retro."""
    dita: float
    """Cerniera-punta."""
    mignolo: tuple[float, float]
    """La punta del mignolo nel riferimento delle dita."""

    @property
    def asse(self) -> float:
        """L'angolo, nel retro, della retta dal tallone alla cerniera: le dita dritte stanno su di lei."""
        return float(np.arctan2(self.cerniera[1], self.cerniera[0] - self.tallone))

    @property
    def verso(self) -> int:
        """+1 se il dorso del piede (la caviglia) sta a sinistra dell'asse, guardando verso le dita."""
        e = np.array([self.cerniera[0] - self.tallone, self.cerniera[1]])
        n = np.array([-e[1], e[0]])
        return 1 if float(np.array([-self.tallone, 0.0]) @ n) > 0 else -1


@dataclass
class Scheletro:
    """Il risultato: per punto, dove sta lo scheletro (n × 2, NaN dove non c'è) e quanto lo sostiene la rete
    in ogni fotogramma (da 0, dedotto, a 1, un punto sicuro che torna); le lunghezze e i piedi usati."""

    xy: dict[str, np.ndarray] = field(default_factory=dict)
    sostegno: dict[str, np.ndarray] = field(default_factory=dict)
    lunghezze: dict[str, float] = field(default_factory=dict)
    piedi: dict[str, FormaDelPiede] = field(default_factory=dict)


# ----------------------------------------------------------------------------------------------- geometria


def _u(a: np.ndarray) -> np.ndarray:
    return np.stack([np.cos(a), np.sin(a)], axis=-1)


def _j(v: np.ndarray) -> np.ndarray:
    """La derivata di un vettore che ruota: v girato di 90°."""
    return np.stack([-v[..., 1], v[..., 0]], axis=-1)


def _ruota(a: np.ndarray, v: Sequence[float]) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.stack([c * v[0] - s * v[1], s * v[0] + c * v[1]], axis=-1)


def _avvolgi(a: np.ndarray) -> np.ndarray:
    return (a + np.pi) % (2 * np.pi) - np.pi


@dataclass(frozen=True)
class _Catena:
    """Un arto: la radice (spalla o anca) e gli angoli assoluti dei suoi pezzi, ognuno un parametro."""

    lato: str
    nomi: tuple[str, ...]
    lunghezze: tuple[float, float]
    piede: FormaDelPiede | None = None

    @property
    def d(self) -> int:
        return 6 if self.piede is not None else 4

    def posa(
        self, q: np.ndarray, derivate: bool = True
    ) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """Le posizioni dei punti (n × 2) e, se servono, le derivate rispetto ai parametri (n × 2 × d)."""
        n, d = len(q), self.d
        radice = q[:, :2]
        primo = radice + self.lunghezze[0] * _u(q[:, 2])
        secondo = primo + self.lunghezze[1] * _u(q[:, 3])
        nomi = self.nomi
        pos = {nomi[0]: radice, nomi[1]: primo, nomi[2]: secondo}
        if not derivate:
            piede = self.piede
            if piede is not None:
                lato = self.lato
                cerniera = secondo + _ruota(q[:, 4], piede.cerniera)
                pos[f"tallone {lato}"] = secondo + piede.tallone * _u(q[:, 4])
                pos[f"metatarso {lato}"] = cerniera
                pos[f"punta {lato}"] = cerniera + piede.dita * _u(q[:, 5])
                pos[f"mignolo {lato}"] = cerniera + _ruota(q[:, 5], piede.mignolo)
            return pos, {}
        der = {nome: np.zeros((n, 2, d)) for nome in pos}
        for nome in pos:
            der[nome][:, 0, 0] = der[nome][:, 1, 1] = 1.0
        der[nomi[1]][:, :, 2] = _j(primo - radice)
        der[nomi[2]][:, :, 2] = _j(primo - radice)
        der[nomi[2]][:, :, 3] = _j(secondo - primo)
        piede = self.piede
        if piede is None:
            return pos, der
        caviglia, lato = secondo, self.lato
        tallone = caviglia + piede.tallone * _u(q[:, 4])
        cerniera = caviglia + _ruota(q[:, 4], piede.cerniera)
        punta = cerniera + piede.dita * _u(q[:, 5])
        mignolo = cerniera + _ruota(q[:, 5], piede.mignolo)
        for nome, xy in (
            ("tallone", tallone),
            ("metatarso", cerniera),
            ("punta", punta),
            ("mignolo", mignolo),
        ):
            chiave = f"{nome} {lato}"
            pos[chiave] = xy
            der[chiave] = np.zeros((n, 2, d))
            der[chiave][:, 0, 0] = der[chiave][:, 1, 1] = 1.0
            der[chiave][:, :, 2] = _j(primo - radice)
            der[chiave][:, :, 3] = _j(secondo - primo)
        der[f"tallone {lato}"][:, :, 4] = _j(tallone - caviglia)
        for nome in ("metatarso", "punta", "mignolo"):
            der[f"{nome} {lato}"][:, :, 4] = _j(cerniera - caviglia)
        der[f"punta {lato}"][:, :, 5] = _j(punta - cerniera)
        der[f"mignolo {lato}"][:, :, 5] = _j(mignolo - cerniera)
        return pos, der

    def piega_delle_dita(self, q: np.ndarray) -> np.ndarray:
        """Di quanto le dita sono piegate sulla cerniera, in radianti: + verso il dorso, − sotto la pianta."""
        piede = self.piede
        return piede.verso * _avvolgi(q[:, 5] - q[:, 4] - piede.asse)


# ----------------------------------------------------------------------------------- il sistema a blocchi


def _risolvi(diag: np.ndarray, uno: np.ndarray, due: np.ndarray, b: np.ndarray) -> np.ndarray:
    """A x = b con A simmetrica definita positiva, a bande per blocchi: `diag[f]` = A[f, f], `uno[f]` =
    A[f, f+1], `due[f]` = A[f, f+2]. Due fotogrammi per blocco la rendono tridiagonale a blocchi, che si
    risolve con la riduzione ciclica: tutti i blocchi insieme, in log₂ n passi."""
    n, d = b.shape
    m = (n + 1) // 2
    if n % 2:  # un fotogramma in più, finto, che non tocca gli altri
        diag = np.concatenate([diag, np.eye(d)[None]])
        uno = np.concatenate([uno, np.zeros((1, d, d))])
        due = np.concatenate([due, np.zeros((1, d, d))])
        b = np.concatenate([b, np.zeros((1, d))])
    grande = np.zeros((m, 2 * d, 2 * d))
    grande[:, :d, :d], grande[:, d:, d:] = diag[0::2], diag[1::2]
    grande[:, :d, d:] = uno[0::2]
    grande[:, d:, :d] = np.swapaxes(uno[0::2], 1, 2)
    dopo = np.zeros((max(m - 1, 0), 2 * d, 2 * d))
    if m > 1:
        dopo[:, :d, :d] = due[0::2][: m - 1]
        dopo[:, d:, :d] = uno[1::2][: m - 1]
        dopo[:, d:, d:] = due[1::2][: m - 1]
    x = _tridiagonale(grande, dopo, b.reshape(m, 2 * d))
    return x.reshape(2 * m, d)[:n]


def _tridiagonale(b: np.ndarray, c: np.ndarray, r: np.ndarray) -> np.ndarray:
    """Riduzione ciclica per un sistema simmetrico tridiagonale a blocchi: `b[k]` sulla diagonale, `c[k]` =
    A[k, k+1] (e A[k+1, k] = c[k]ᵀ)."""
    m = len(b)
    if m == 1:
        return np.linalg.solve(b[0], r[0])[None]
    a = np.zeros_like(b)
    a[1:] = np.swapaxes(c, 1, 2)  # A[k, k-1]
    cc = np.zeros_like(b)
    cc[:-1] = c
    pari, dispari = np.arange(0, m, 2), np.arange(1, m, 2)
    inverse = np.linalg.inv(b[dispari])
    nuova_b, nuovo_r = b[pari].copy(), r[pari].copy()
    nuova_c = np.zeros((len(pari), *b.shape[1:]))
    # Il vicino a sinistra (dispari) di ogni pari, se c'è.
    sinistra = pari[1:]
    j = (sinistra - 1) // 2  # posto fra i dispari
    alfa = -a[sinistra] @ inverse[j]
    nuova_b[1:] += alfa @ cc[sinistra - 1]
    nuovo_r[1:] += np.einsum("kij,kj->ki", alfa, r[sinistra - 1])
    # Il vicino a destra (dispari), se c'è.
    con_destra = pari[pari + 1 < m]
    j = (con_destra + 1 - 1) // 2
    gamma = -cc[con_destra] @ inverse[j]
    k = np.arange(len(con_destra))
    nuova_b[k] += gamma @ a[con_destra + 1]
    nuovo_r[k] += np.einsum("kij,kj->ki", gamma, r[con_destra + 1])
    nuova_c[k] = gamma @ cc[con_destra + 1]
    x_pari = _tridiagonale(nuova_b, nuova_c[: len(pari) - 1], nuovo_r)
    x = np.zeros_like(r)
    x[pari] = x_pari
    sinistro = x[dispari - 1]
    destro = np.where((dispari + 1 < m)[:, None], x[np.minimum(dispari + 1, m - 1)], 0.0)
    resto = (
        r[dispari]
        - np.einsum("kij,kj->ki", a[dispari], sinistro)
        - np.einsum("kij,kj->ki", cc[dispari], destro)
    )
    x[dispari] = np.einsum("kij,kj->ki", inverse, resto)
    return x


# ------------------------------------------------------------------------------------- un pezzo di ripresa


@dataclass
class _Problema:
    """Un arto in un pezzo di ripresa: i suoi punti osservati, i pesi, la morbidezza, gli appoggi."""

    catena: _Catena
    xy: dict[str, np.ndarray]
    peso: dict[str, np.ndarray]
    coach: dict[str, np.ndarray]
    sigma: float
    morbido: np.ndarray
    """Per parametro, il peso della seconda differenza."""
    appoggio: np.ndarray
    """Vero fra il fotogramma f e f+1 se sono nello stesso appoggio (le dita ferme)."""

    def costo(self, q: np.ndarray) -> float:
        """Solo il costo, senza le derivate: per provare un passo."""
        catena, sigma = self.catena, self.sigma
        pos, _ = catena.posa(q, derivate=False)
        costo = 0.0
        for nome, osservati in self.xy.items():
            peso = self.peso[nome]
            dove = peso > 0
            if not dove.any():
                continue
            dist2 = np.where(dove, (((pos[nome] - np.nan_to_num(osservati)) / sigma) ** 2).sum(axis=1), 0.0)
            perdita = np.where(self.coach[nome], dist2, ROBUSTO**2 * np.log1p(dist2 / ROBUSTO**2))
            costo += float((peso * perdita).sum())
        if len(q) >= 3:
            costo += float((self.morbido**2 * (q[:-2] - 2 * q[1:-1] + q[2:]) ** 2).sum())
        if catena.piede is not None and len(q) >= 2 and self.appoggio.any():
            dove = np.flatnonzero(self.appoggio)
            s = 1.0 / (FERMO_A_TERRA * sigma)
            for nome in (f"punta {catena.lato}", f"mignolo {catena.lato}"):
                costo += float((((pos[nome][dove + 1] - pos[nome][dove]) * s) ** 2).sum())
        if catena.piede is not None:
            piega = catena.piega_delle_dita(q)
            for oltre in (piega - np.radians(DITA_IN_SU), np.radians(-DITA_IN_GIU) - piega):
                costo += float(((np.maximum(oltre, 0.0) / LIMITE_DITA) ** 2).sum())
        return costo

    def residui(self, q: np.ndarray, robusti: dict[str, np.ndarray] | None = None):
        """Il costo, il gradiente e la matrice a blocchi di Gauss-Newton; con `robusti`, i pesi di Cauchy da
        usare (altrimenti quelli di questa posa)."""
        catena, sigma = self.catena, self.sigma
        n, d = q.shape
        pos, der = catena.posa(q)
        diag = np.zeros((n, d, d))
        uno = np.zeros((max(n - 1, 0), d, d))
        due = np.zeros((max(n - 2, 0), d, d))
        g = np.zeros((n, d))
        costo = 0.0
        nuovi_robusti = {}
        for nome, osservati in self.xy.items():
            peso = self.peso[nome]
            dove = peso > 0
            if not dove.any():
                continue
            r = np.where(dove[:, None], (pos[nome] - np.nan_to_num(osservati)) / sigma, 0.0)
            dist2 = (r**2).sum(axis=1)
            cauchy = np.where(self.coach[nome], 1.0, 1.0 / (1.0 + dist2 / ROBUSTO**2))
            nuovi_robusti[nome] = cauchy
            w = peso * (cauchy if robusti is None else robusti.get(nome, cauchy))
            perdita = np.where(self.coach[nome], dist2, ROBUSTO**2 * np.log1p(dist2 / ROBUSTO**2))
            costo += float((peso * perdita).sum())
            jac = der[nome] / sigma
            diag += np.einsum("n,nki,nkj->nij", w, jac, jac)
            g += np.einsum("n,nki,nk->ni", w, jac, r)
        # La morbidezza: la seconda differenza di ogni parametro.
        if n >= 3:
            s2 = self.morbido**2
            seconda = q[:-2] - 2 * q[1:-1] + q[2:]
            costo += float((s2 * seconda**2).sum())
            for k, c in enumerate((1.0, -2.0, 1.0)):
                g[k : n - 2 + k] += c * s2 * seconda
            for a, ca in enumerate((1.0, -2.0, 1.0)):
                for b, cb in enumerate((1.0, -2.0, 1.0)):
                    blocco = np.einsum("j,ij->ij", ca * cb * s2, np.ones((n - 2, d)))
                    if a == b:
                        diag[a : n - 2 + a] += _diagonali(blocco)
                    elif b == a + 1:
                        uno[a : n - 2 + a] += _diagonali(blocco)
                    elif b == a + 2:
                        due[a : n - 2 + a] += _diagonali(blocco)
        # Nell'appoggio la punta e il mignolo fermi.
        if catena.piede is not None and n >= 2 and self.appoggio.any():
            s = 1.0 / (FERMO_A_TERRA * sigma)
            dove = np.flatnonzero(self.appoggio)
            for nome in (f"punta {catena.lato}", f"mignolo {catena.lato}"):
                r = (pos[nome][dove + 1] - pos[nome][dove]) * s
                costo += float((r**2).sum())
                a, b = der[nome][dove] * s, der[nome][dove + 1] * s
                g[dove] -= np.einsum("nki,nk->ni", a, r)
                g[dove + 1] += np.einsum("nki,nk->ni", b, r)
                diag[dove] += np.einsum("nki,nkj->nij", a, a)
                diag[dove + 1] += np.einsum("nki,nkj->nij", b, b)
                uno[dove] -= np.einsum("nki,nkj->nij", a, b)
        # Le dita dentro i limiti.
        if catena.piede is not None:
            piega = catena.piega_delle_dita(q)
            verso = catena.piede.verso
            for oltre, segno in (
                (piega - np.radians(DITA_IN_SU), 1.0),
                (np.radians(-DITA_IN_GIU) - piega, -1.0),
            ):
                attivi = oltre > 0
                if not attivi.any():
                    continue
                r = np.where(attivi, oltre, 0.0) / LIMITE_DITA
                costo += float((r**2).sum())
                c = np.zeros(d)
                c[5], c[4] = segno * verso / LIMITE_DITA, -segno * verso / LIMITE_DITA
                g += r[:, None] * c[None, :]
                diag += np.where(attivi, 1.0, 0.0)[:, None, None] * np.outer(c, c)[None]
        return costo, g, diag, uno, due, nuovi_robusti


def _diagonali(valori: np.ndarray) -> np.ndarray:
    """(n, d) → (n, d, d) con i valori sulla diagonale."""
    n, d = valori.shape
    blocchi = np.zeros((n, d, d))
    blocchi[:, np.arange(d), np.arange(d)] = valori
    return blocchi


def _risolvi_problema(problema: _Problema, q: np.ndarray) -> np.ndarray:
    """Levenberg-Marquardt con i pesi di Cauchy rifatti a ogni passo."""
    mu = 1e-3
    costo, g, diag, uno, due, _ = problema.residui(q)
    d = q.shape[1]
    for _ in range(ITERAZIONI):
        a = diag.copy()
        a[:, np.arange(d), np.arange(d)] += mu * np.einsum("nii->ni", diag) + 1e-9
        try:
            passo = _risolvi(a, uno, due, -g)
        except np.linalg.LinAlgError:
            mu *= 10
            continue
        nuovo = q + passo
        nuovo_costo = problema.costo(nuovo)
        if nuovo_costo < costo:
            miglioramento = (costo - nuovo_costo) / max(costo, 1e-12)
            q = nuovo
            mu = max(mu / 3, 1e-7)
            costo, g, diag, uno, due, _ = problema.residui(q)
            if miglioramento < 1e-4:
                break
        else:
            mu *= 4
            if mu > 1e8:
                break
    return q


# --------------------------------------------------------------------------- lunghezze, piedi, partenza


def _sicuri(osservato: Osservato | None) -> np.ndarray:
    if osservato is None:
        return np.zeros(0, dtype=bool)
    return (osservato.peso >= PESO_SICURO) & np.isfinite(osservato.xy).all(axis=1)


def _distanze(a: Osservato | None, b: Osservato | None, tutti: bool = False) -> np.ndarray:
    if a is None or b is None:
        return np.empty(0)
    buoni = (
        (a.peso > 0) & (b.peso > 0) & np.isfinite(a.xy).all(axis=1) & np.isfinite(b.xy).all(axis=1)
        if tutti
        else _sicuri(a) & _sicuri(b)
    )
    return np.hypot(*(b.xy[buoni] - a.xy[buoni]).T)


def lunghezze_dalla_ripresa(osservati: Mapping[str, Osservato]) -> dict[str, float]:
    """Le lunghezze dei pezzi, per lato: la mediana dove la rete vede sicuri i due capi; con pochi fotogrammi
    (meno di 5) quella dell'altro lato; senza nessuno, anche dai punti con il voto basso."""
    pezzi = {"braccio": ("spalla", "gomito"), "avambraccio": ("gomito", "polso"),
             "coscia": ("anca", "ginocchio"), "gamba": ("ginocchio", "caviglia")}  # fmt: skip
    lunghezze: dict[str, float] = {}
    for nome, (a, b) in pezzi.items():
        valori = {
            lato: _distanze(osservati.get(f"{a} {lato}"), osservati.get(f"{b} {lato}")) for lato in LATI
        }
        for lato in LATI:
            altro = "sx" if lato == "dx" else "dx"
            if len(valori[lato]) >= 5:
                lunghezze[f"{nome} {lato}"] = float(np.median(valori[lato]))
            elif len(valori[altro]) >= 5:
                lunghezze[f"{nome} {lato}"] = float(np.median(valori[altro]))
            else:
                tutti = _distanze(osservati.get(f"{a} {lato}"), osservati.get(f"{b} {lato}"), tutti=True)
                if len(tutti):
                    lunghezze[f"{nome} {lato}"] = float(np.median(tutti))
    return lunghezze


def _nel_retro(caviglia: np.ndarray, tallone: np.ndarray, punto: np.ndarray) -> np.ndarray:
    a = np.arctan2(*(tallone - caviglia)[:, ::-1].T)
    return _ruota(-a, (punto - caviglia).T)


def forma_dalla_ripresa(osservati: Mapping[str, Osservato], lato: str) -> FormaDelPiede | None:
    """Il piede di un lato dai fotogrammi in cui la rete vede sicuri tallone, caviglia e punta (mediane, così
    i fotogrammi con la punta piegata sotto la pianta non contano). La cerniera la rete non la vede: è dove il
    coach ha messo il metatarso, se l'ha messo; altrimenti al 73% della lunghezza del piede (CERNIERA). Dai
    dati della rete non si ricava: caviglia e tallone sono troppo vicini per dare il verso del retro con la
    precisione che serve (provato su corse inventate: 11 px di errore). None senza dati."""
    caviglia, tallone = osservati.get(f"caviglia {lato}"), osservati.get(f"tallone {lato}")
    punta, mignolo = osservati.get(f"punta {lato}"), osservati.get(f"mignolo {lato}")
    if caviglia is None or tallone is None or punta is None:
        return None
    retro = _sicuri(caviglia) & _sicuri(tallone)
    if retro.sum() < 3:
        return None
    lunghezza_tallone = float(np.median(np.hypot(*(tallone.xy[retro] - caviglia.xy[retro]).T)))
    con_punta = retro & (_sicuri(punta) | (punta.peso >= PESO_COACH))
    if con_punta.sum() < 3:
        return None
    p = _nel_retro(caviglia.xy[con_punta], tallone.xy[con_punta], punta.xy[con_punta])
    t = np.array([lunghezza_tallone, 0.0])
    partenza = t + CERNIERA * (np.median(p, axis=0) - t)
    cerniera = partenza
    metatarso = osservati.get(f"metatarso {lato}")
    del_coach = None if metatarso is None else retro & (metatarso.peso >= PESO_COACH)
    if del_coach is not None and del_coach.sum() >= 1:
        cerniera = np.median(
            _nel_retro(caviglia.xy[del_coach], tallone.xy[del_coach], metatarso.xy[del_coach]), axis=0
        )
    dita = float(np.median(np.hypot(*(p - cerniera).T)))
    mignolo_dita = (dita * 0.7, 0.0)
    if mignolo is not None:
        con_mignolo = con_punta & _sicuri(mignolo)
        if con_mignolo.sum() >= 3:
            m = _nel_retro(caviglia.xy[con_mignolo], tallone.xy[con_mignolo], mignolo.xy[con_mignolo])
            pp = _nel_retro(caviglia.xy[con_mignolo], tallone.xy[con_mignolo], punta.xy[con_mignolo])
            angoli = np.arctan2(*(pp - cerniera)[:, ::-1].T)
            nelle_dita = _ruota(-angoli, (m - cerniera).T)
            mignolo_dita = tuple(float(v) for v in np.median(nelle_dita, axis=0))
    return FormaDelPiede(lunghezza_tallone, (float(cerniera[0]), float(cerniera[1])), dita, mignolo_dita)


def _rifinisci_il_piede(
    catena: _Catena, q: np.ndarray, xy: Mapping[str, np.ndarray], peso: Mapping[str, np.ndarray]
) -> FormaDelPiede:
    """La forma del piede rifatta dalla posa adattata: il tallone, la punta e il mignolo della rete (sicuri)
    nei riferimenti del retro e delle dita della posa; la cerniera dove il coach ha messo il metatarso,
    altrimenti al 73% del piede."""
    piede, lato = catena.piede, catena.lato
    pos, _ = catena.posa(q, derivate=False)
    caviglia, retro, dita = pos[f"caviglia {lato}"], q[:, 4], q[:, 5]

    def nel_riferimento(angolo: np.ndarray, origine: np.ndarray, nome: str, minimo: float, quanti: int):
        if nome not in xy:
            return None
        buoni = (peso[nome] >= minimo) & np.isfinite(xy[nome]).all(axis=1)
        if buoni.sum() < quanti:
            return None
        return _ruota(-angolo[buoni], (xy[nome][buoni] - origine[buoni]).T)

    talloni = nel_riferimento(retro, caviglia, f"tallone {lato}", PESO_SICURO, 3)
    tallone = float(np.median(talloni[:, 0])) if talloni is not None else piede.tallone
    del_coach = nel_riferimento(retro, caviglia, f"metatarso {lato}", PESO_COACH, 1)
    if del_coach is not None:
        cerniera = np.median(del_coach, axis=0)
    else:
        punte = nel_riferimento(retro, caviglia, f"punta {lato}", PESO_SICURO, 3)
        t = np.array([tallone, 0.0])
        cerniera = (
            t + CERNIERA * (np.median(punte, axis=0) - t) if punte is not None else np.array(piede.cerniera)
        )
    nella_cerniera = caviglia + _ruota(retro, cerniera)
    punte = nel_riferimento(dita, nella_cerniera, f"punta {lato}", PESO_SICURO, 3)
    mignoli = nel_riferimento(dita, nella_cerniera, f"mignolo {lato}", PESO_SICURO, 3)
    return FormaDelPiede(
        tallone,
        (float(cerniera[0]), float(cerniera[1])),
        float(np.median(punte[:, 0])) if punte is not None else piede.dita,
        tuple(float(v) for v in np.median(mignoli, axis=0)) if mignoli is not None else piede.mignolo,
    )


def _differenza_dei_piedi(a: FormaDelPiede, b: FormaDelPiede) -> float:
    """Di quanti pixel, al più, cambia un punto del piede fra le due forme."""
    return float(
        max(
            abs(a.tallone - b.tallone),
            np.hypot(*np.subtract(a.cerniera, b.cerniera)),
            abs(a.dita - b.dita),
            np.hypot(*np.subtract(a.mignolo, b.mignolo)),
        )
    )


def _riempi(fotogrammi: np.ndarray, valori: np.ndarray, tutti: np.ndarray) -> np.ndarray:
    """Interpolazione lineare (costante fuori dai bordi), colonna per colonna."""
    if valori.ndim == 1:
        return np.interp(tutti, fotogrammi, valori)
    return np.stack([np.interp(tutti, fotogrammi, valori[:, k]) for k in range(valori.shape[1])], axis=1)


def _angolo_di_partenza(
    a: Osservato | None, b: Osservato | None, tratto: np.ndarray, da: np.ndarray | None = None
) -> np.ndarray | None:
    """L'angolo da a a b nel tratto, dai fotogrammi in cui si vedono sicuri (o almeno ci sono), srotolato e
    interpolato. `da`: le posizioni di partenza di a, se si conoscono meglio."""
    if b is None or (a is None and da is None):
        return None
    for prendi in (_sicuri, lambda o: (o.peso > 0) & np.isfinite(o.xy).all(axis=1)):
        buoni = prendi(b)[tratto]
        if a is not None and da is None:
            buoni &= prendi(a)[tratto]
        if buoni.sum() >= 2:
            origine = da[buoni] if da is not None else a.xy[tratto][buoni]
            v = b.xy[tratto][buoni] - origine
            angoli = np.unwrap(np.arctan2(v[:, 1], v[:, 0]))
            return _riempi(np.flatnonzero(buoni), angoli, np.arange(int(tratto.sum())))
    return None


def _partenza(catena: _Catena, osservati: Mapping[str, Osservato], tratto: np.ndarray) -> np.ndarray | None:
    """La prima posa: la radice e gli angoli da dove la rete è sicura, interpolati dove non lo è."""
    lato, nomi = catena.lato, catena.nomi
    n = int(tratto.sum())
    radice = osservati.get(nomi[0])
    if radice is None:
        return None
    for prendi in (_sicuri, lambda o: (o.peso > 0) & np.isfinite(o.xy).all(axis=1)):
        buoni = prendi(radice)[tratto]
        if buoni.any():
            xy = _riempi(np.flatnonzero(buoni), radice.xy[tratto][buoni], np.arange(n))
            break
    else:
        return None
    q = np.zeros((n, catena.d))
    q[:, :2] = xy
    for k, (a, b) in enumerate(((nomi[0], nomi[1]), (nomi[1], nomi[2]))):
        angolo = _angolo_di_partenza(osservati.get(a), osservati.get(b), tratto)
        if angolo is None:
            angolo = np.full(n, np.pi / 2)  # giù
        q[:, 2 + k] = angolo
    if catena.piede is not None:
        piede = catena.piede
        pos, _ = catena.posa(q)
        caviglia = pos[f"caviglia {lato}"]
        angolo = _angolo_di_partenza(None, osservati.get(f"tallone {lato}"), tratto, da=caviglia)
        q[:, 4] = angolo if angolo is not None else np.pi / 2 + np.pi / 4
        cerniera = caviglia + _ruota(q[:, 4], piede.cerniera)
        angolo = _angolo_di_partenza(None, osservati.get(f"punta {lato}"), tratto, da=cerniera)
        q[:, 5] = angolo if angolo is not None else q[:, 4] + piede.asse
        # Dentro i limiti fin dall'inizio.
        piega = np.clip(catena.piega_delle_dita(q), np.radians(-DITA_IN_GIU), np.radians(DITA_IN_SU))
        q[:, 5] = q[:, 4] + piede.asse + piede.verso * piega
        q[:, 5] = q[:, 4] + np.unwrap(q[:, 5] - q[:, 4])
    return q


def _tratti(presente: np.ndarray, buco: int) -> list[tuple[int, int]]:
    """I tratti in cui l'arto c'è, chiudendo i buchi di al più `buco` fotogrammi."""
    dove = np.flatnonzero(presente)
    if not len(dove):
        return []
    tagli = np.flatnonzero(np.diff(dove) > buco + 1) + 1
    return [(int(g[0]), int(g[-1])) for g in np.split(dove, tagli) if g[-1] - g[0] + 1 >= 3]


# ------------------------------------------------------------------------------------------------- tutto


def adatta(
    osservati: Mapping[str, Osservato],
    n: int,
    fps: float,
    appoggi: Mapping[str, Sequence[tuple[int, int]]] | None = None,
) -> Scheletro:
    """Lo scheletro di tutta la ripresa. `osservati`: per punto («gomito sx», «mignolo dx», «metatarso dx»
    solo del coach…), dove sta e quanto pesa in ognuno degli `n` fotogrammi. `appoggi`: per lato, i
    fotogrammi (primo, ultimo) in cui il piede è a terra."""
    appoggi = appoggi or {}
    esito = Scheletro()
    esito.lunghezze = lunghezze_dalla_ripresa(osservati)
    cosce = [esito.lunghezze[f"coscia {lato}"] for lato in LATI if f"coscia {lato}" in esito.lunghezze]
    braccia = [esito.lunghezze[f"braccio {lato}"] for lato in LATI if f"braccio {lato}" in esito.lunghezze]
    scala = float(np.median(cosce)) if cosce else 1.4 * float(np.median(braccia)) if braccia else None
    if scala is None:
        return esito
    sigma = SIGMA * scala
    dt = 1.0 / fps
    buco = max(1, round(BUCO_MASSIMO * fps))
    for lato in LATI:
        piede = forma_dalla_ripresa(osservati, lato)
        for nomi, pezzi, con_il_piede in (
            (PUNTI_DEL_BRACCIO, ("braccio", "avambraccio"), False),
            (PUNTI_DELLA_GAMBA, ("coscia", "gamba"), True),
        ):
            chiavi = tuple(f"{nome} {lato}" for nome in nomi)
            if any(f"{pezzo} {lato}" not in esito.lunghezze for pezzo in pezzi):
                continue
            catena = _Catena(
                lato,
                chiavi,
                tuple(esito.lunghezze[f"{pezzo} {lato}"] for pezzo in pezzi),
                piede if con_il_piede else None,
            )
            tutti = chiavi + (tuple(f"{nome} {lato}" for nome in PUNTI_DEL_PIEDE) if catena.piede else ())
            # Un arto di cui manca del tutto un punto (la rete non ha mai visto il gomito lontano) non si fa.
            if any(chiave not in osservati or not (osservati[chiave].peso > 0).any() for chiave in chiavi):
                continue
            presente = np.zeros(n, dtype=bool)
            for chiave in chiavi:
                presente |= osservati[chiave].peso > 0
            morbido = np.full(catena.d, MORBIDO / (ACCELERAZIONE_ANGOLO * dt**2))
            morbido[:2] = MORBIDO / (ACCELERAZIONE_RADICE * scala * dt**2)
            for primo, ultimo in _tratti(presente, buco):
                tratto = np.zeros(n, dtype=bool)
                tratto[primo : ultimo + 1] = True
                q = _partenza(catena, osservati, tratto)
                if q is None:
                    continue
                m = ultimo - primo + 1
                xy, peso, coach = {}, {}, {}
                for chiave in tutti:
                    osservato = osservati.get(chiave)
                    if osservato is None:
                        continue
                    xy[chiave] = osservato.xy[primo : ultimo + 1]
                    peso[chiave] = np.where(
                        np.isfinite(xy[chiave]).all(axis=1), osservato.peso[primo : ultimo + 1], 0.0
                    )
                    coach[chiave] = peso[chiave] >= PESO_COACH
                a_terra = np.zeros(max(m - 1, 0), dtype=bool)
                for inizio, fine in appoggi.get(lato, ()):
                    da, a = max(inizio, primo), min(fine, ultimo)
                    if a > da:
                        a_terra[da - primo : a - primo] = True
                problema = _Problema(catena, xy, peso, coach, sigma, morbido, a_terra)
                q = _risolvi_problema(problema, q)
                # Il piede si rifà dalla posa adattata (il retro lo orientano tutti i punti e la morbidezza,
                # non solo caviglia e tallone della rete), poi si riadatta.
                for _ in range(RIFINITURE if catena.piede is not None else 0):
                    nuovo = _rifinisci_il_piede(catena, q, xy, peso)
                    if _differenza_dei_piedi(nuovo, catena.piede) < 0.05:
                        break
                    catena = replace(catena, piede=nuovo)
                    problema = _Problema(catena, xy, peso, coach, sigma, morbido, a_terra)
                    q = _risolvi_problema(problema, q)
                if catena.piede is not None:
                    esito.piedi[lato] = catena.piede
                pos, _ = catena.posa(q)
                _, _, _, _, _, robusti = problema.residui(q)
                for chiave, posizioni in pos.items():
                    finale = esito.xy.setdefault(chiave, np.full((n, 2), np.nan))
                    finale[primo : ultimo + 1] = posizioni
                    sostegno = esito.sostegno.setdefault(chiave, np.zeros(n))
                    if chiave in peso:
                        sostegno[primo : ultimo + 1] = np.minimum(peso[chiave], 1.0) * robusti.get(
                            chiave, np.zeros(m)
                        )
    return esito
