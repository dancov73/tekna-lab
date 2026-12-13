"""Il modello dell'atleta dentro Tekna Lab: che cosa serve per calcolarlo, come si lancia il motore.

Il modello (scheletro e muscoli, `tva_modello`) si calcola in un programma a parte. Qui:

- si prepara la **richiesta** dalla sessione: i punti del corpo della camera su cui si lavora, portati in
  metri sul piano di moto calibrato, con i nomi che il modello conosce. Se manca qualcosa (la
  calibrazione, dei punti) si dice che cosa;
- si dice in che **stato** è il risultato: da calcolare, calcolato, da rifare perché i punti sono cambiati;
- si **lancia il motore** e lo si ascolta mentre lavora, senza fermare il programma. Se il motore cade,
  Tekna Lab resta in piedi e dice che cosa è successo.

Il risultato sta in `Analisi.scheletro` (`Analisi.modello` è un'altra cosa: le masse dei segmenti), e
accanto al file della sessione quando la si salva. Da lì vengono:

- le **curve dei muscoli** per i grafici sotto il video: di quanto ogni muscolo scelto è più lungo che
  con l'atleta in piedi, con un pallino al massimo di ogni ciclo del passo;
- gli **angoli del modello** nel fotogramma;
- per la finestra grande «Muscoli e angoli»: la **velocità di allungamento**, le curve degli angoli, la
  tabella dei massimi e l'esportazione in CSV;
- il **modello sopra il video**: ossa e muscoli scelti riportati sul fotogramma, per vedere a occhio se
  combaciano con l'atleta;
- l'**esportazione della scena 3D** per programmi come Blender (`tva_modello.esporta`): che cosa mettere
  nel file lo dicono le scelte dei muscoli.

Quali muscoli e di quale lato si guardano è una scelta di come si presenta la sessione
(`presentazione["muscoli"]`); di quale camera è il risultato sta in `impostazioni["modello"]`.
"""

from __future__ import annotations

import csv
import tempfile
import threading
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from html import escape
from itertools import pairwise
from pathlib import Path
from typing import Protocol

import numpy as np
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QSettings, Signal

from tva_app.colori import COLORI_MUSCOLI
from tva_app.controllo import CODIFICA_CSV, Analisi, CorsiaVettori, CurvaVettore
from tva_core import Piano, tipo_di_analisi
from tva_core.prospettiva import verso_di_corsa
from tva_modello import (
    ESSENZIALI,
    MUSCOLI,
    PRIMI,
    ErroreScambio,
    Richiesta,
    Risposta,
    Scena,
    allungamento,
    prepara,
)
from tva_modello.completo import cartella_completo
from tva_modello.esporta import Esportato, MuscoloDaEsportare, OggettoDaEsportare, scrivi_glb
from tva_modello.installa import ARCHIVIO, ErroreInstallazione, cartella_modello, scarica_modello
from tva_modello.muscoli import fasci_nel_modello
from tva_modello.punti import liscia

DA_TEKNA_LAB = {
    "vertice": "Head",
    "spalla sx": "LShoulder", "spalla dx": "RShoulder",
    "gomito sx": "LElbow", "gomito dx": "RElbow",
    "polso sx": "LWrist", "polso dx": "RWrist",
    "anca sx": "LHip", "anca dx": "RHip",
    "ginocchio sx": "LKnee", "ginocchio dx": "RKnee",
    "caviglia sx": "LAnkle", "caviglia dx": "RAnkle",
    "punta sx": "LBigToe", "punta dx": "RBigToe",
    "metatarso sx": "LSmallToe", "metatarso dx": "RSmallToe",
    "tallone sx": "LHeel", "tallone dx": "RHeel",
}  # fmt: skip
"""Punto del corpo di Tekna Lab → marker del modello. È la stessa corrispondenza con cui i punti della
rete entrano nel vocabolario (`tva_core.corpo.DA_HALPE26`), letta al contrario."""
MASSA_SUPPOSTA_KG = 70.0
TIPO_MUSCOLO = "m"
"""Come comincia il tipo delle curve dei muscoli nei grafici: poi viene il posto del colore (`m0`, `m1`…)."""
QUANTI_NEI_GRAFICI = len(COLORI_MUSCOLI)
"""Quanti muscoli stanno insieme nei grafici: uno per colore. Di più non si distinguerebbero."""
LATI_DA_MOSTRARE = {"dx": ("dx",), "sx": ("sx",), "entrambi": ("dx", "sx")}
ANGOLI_DEL_MODELLO = (
    ("anca", "hip_flexion"),
    ("ginocchio", "knee_angle"),
    ("caviglia", "ankle_angle"),
    ("spalla", "spalla_avanti"),
    ("gomito", "elbow_flexion"),
)
"""Gli angoli del modello che si leggono nella scheda, con il nome della loro coordinata senza il lato.
Sono flessioni: zero con l'atleta in piedi, in più quando l'articolazione si piega (la caviglia: quando
la punta del piede sale). La spalla la calcola il motore (`tva_modello.motore.SPALLA`): in avanti più,
indietro meno, nel piano della corsa."""
ALTRI_NOMI = {"elbow_flexion": ("elbow_flex",)}
"""Il nome che la coordinata di un angolo ha nel modello di Pose2Sim, quando è diverso da quello del
modello completo: i calcoli fatti prima si leggono lo stesso."""
LISTE_DEI_TIPI = "modello/muscoli dei tipi"
"""Dove si tengono, sul PC del coach (QSettings), le liste dei muscoli dei tipi che ha cambiato: per ogni
tipo, le chiavi dei muscoli separate da uno spazio."""
BRACCIA_NEL_RISULTATO = "DELT1_r"
"""Un muscolo che c'è solo con le braccia di MoBL-ARMS: se manca, il calcolo è stato fatto senza."""
VICINI = 2
"""Due massimi a meno di tanti fotogrammi l'uno dall'altro sono lo stesso, a cavallo di un contatto."""
TIPO_ANGOLO = "g"
"""Come comincia il tipo delle curve degli angoli del modello: poi viene il posto dell'angolo."""
ANGOLI_DI_SOLITO = ("anca", "ginocchio")
"""Gli angoli del modello che la finestra grande mostra finché non si sceglie."""
CATENE_DEL_MODELLO = (
    ("femur_r", "tibia_r", "talus_r", "calcn_r", "toes_r"),
    ("femur_l", "tibia_l", "talus_l", "calcn_l", "toes_l"),
    ("femur_r", "pelvis", "femur_l"),
    ("pelvis", "lumbar5", "lumbar4", "lumbar3", "lumbar2", "lumbar1"),
    ("humerus_r", "ulna_r", "hand_r"),
    ("humerus_l", "ulna_l", "hand_l"),
)
"""Le ossa del modello come linee, da disegnare sopra il video: ogni catena va da un'articolazione alla
successiva, con il nome dei corpi del modello (la loro origine è l'articolazione da cui cominciano)."""
PUNTA_DEL_PIEDE_M, CENTRO_DELLA_TESTA_M, RAGGIO_DELLA_TESTA_M = 0.07, 0.11, 0.10
"""Dalle dita in avanti fino alla punta; dal collo in su fino al centro della testa; quanto è grande."""
RAGGIO_SCELTO_M, RAGGIO_ALTRI_M = 0.005, 0.002
"""Quanto sono grossi i muscoli nel file per i programmi 3D: quelli scelti, e tutti gli altri."""
COLORE_ALTRI = (0.50, 0.50, 0.55)
FINESTRA_VELOCITA_S = 0.02
"""Prima di ricavarne la velocità, la lunghezza di un muscolo si liscia con una media su questo tempo:
toglie il tremolio da un fotogramma all'altro senza spostare i picchi."""


class Stato(StrEnum):
    MANCA = "manca qualcosa"
    DA_CALCOLARE = "da calcolare"
    CALCOLATO = "calcolato"
    DA_RIFARE = "da rifare"
    ALTRA_CAMERA = "di un'altra camera"


@dataclass(frozen=True)
class Preparazione:
    richiesta: Richiesta | None
    """Quello da mandare al motore; None se manca qualcosa."""
    mancano: tuple[str, ...] = ()
    note: tuple[str, ...] = ()
    fotogrammi: int = 0
    """Quanti fotogrammi il motore seguirà: il tratto in cui i punti che servono ci sono."""
    massa_kg: float | None = None
    """La massa registrata dell'atleta; None se non c'è e se ne usa una supposta."""
    girato: bool = False
    """Sul piano calibrato l'atleta va all'indietro: per il modello, che guarda in avanti, è stato girato."""


@dataclass(frozen=True)
class Massimo:
    """Il momento in cui un muscolo è più lungo, in un ciclo del passo."""

    fotogramma: int
    istante_s: float
    valore: float
    """Percento in più della lunghezza in piedi."""
    intero: bool = False
    """Viene da un ciclo intero, fra due contatti dello stesso piede: solo lì si può dire quando cade
    rispetto al piede."""


def _prepara_richiesta(analisi: Analisi) -> Preparazione:
    mancano = []
    calibrazione = analisi.calibrazione(Piano.MOTO)
    if calibrazione is None:
        mancano.append("la calibrazione del piano di moto")
    tracce = {}
    for punto, marker in DA_TEKNA_LAB.items():
        traccia = analisi.traccia_per_l_analisi(punto)  # lo scheletro, se c'è
        base, _, lato = punto.rpartition(" ")
        if (
            base == "metatarso"
            and (mignolo := analisi.traccia_dello_scheletro(f"mignolo {lato}")) is not None
        ):
            traccia = mignolo  # il marker SmallToe è la punta del mignolo, non la cerniera dello scheletro
        if traccia is not None and len(traccia) and not traccia.fisso:
            tracce[marker] = traccia
    senza = [punto for punto, marker in DA_TEKNA_LAB.items() if marker in ESSENZIALI and marker not in tracce]
    if senza:
        mancano.append("i punti del corpo: " + ", ".join(senza))
    if mancano:
        return Preparazione(None, tuple(mancano))

    punti = np.full((analisi.n_frame, len(tracce), 2), np.nan)
    for colonna, traccia in enumerate(tracce.values()):
        # Sul piano del suo lato, se si sa dov'è la camera: il modello riceve i punti già corretti.
        sul_piano = analisi.sessione.sul_piano(traccia, calibrazione)
        punti[np.searchsorted(analisi.video.pts, traccia.pts), colonna] = sul_piano.xy
    note = []
    bacino = np.nanmean(punti[:, [list(tracce).index(m) for m in ("LHip", "RHip")], 0], axis=1)
    girato = verso_di_corsa(bacino) < 0
    if girato:
        punti[:, :, 0] *= -1  # il modello guarda in avanti: l'atleta va girato dalla sua parte
        note.append("sul piano calibrato l'atleta va all'indietro: l'ho girato")
    registrata = analisi.massa_in_movimento()
    massa = MASSA_SUPPOSTA_KG if registrata is None else registrata
    if registrata is None:
        note.append(
            f"massa dell'atleta non registrata: uso {MASSA_SUPPOSTA_KG:.0f} kg "
            "(angoli e muscoli non cambiano)"
        )
    try:
        richiesta = Richiesta(analisi.secondi_dei_frame(), tuple(tracce), punti, massa)
        pronti = prepara(richiesta)  # gli stessi controlli che farà il motore: meglio saperlo prima
    except ErroreScambio as errore:
        return Preparazione(None, (str(errore),), tuple(note), massa_kg=registrata)
    return Preparazione(richiesta, (), tuple(note), len(pronti.fotogrammi), registrata, girato)


def preparazione(analisi: Analisi) -> Preparazione:
    """La richiesta per il motore dalla camera su cui si lavora, o che cosa manca per farla. Si rifà solo
    quando la sessione cambia."""
    return analisi._ricorda(("modello",), lambda: _prepara_richiesta(analisi))


def camera_del_modello(analisi: Analisi) -> str:
    """La camera dai cui punti è nato il risultato: quella scritta quando è arrivato, se c'è ancora."""
    camera = analisi.sessione.impostazioni.get("modello", {}).get("video")
    return camera if camera in analisi.video_della_sessione else analisi.id_video


def metti_risultato(
    analisi: Analisi,
    risposta: Risposta | None,
    id_video: str | None = None,
    scena: Scena | None = None,
    girato: bool = False,
) -> None:
    """Il risultato del motore entra nella sessione (o ne esce, con None): si salverà accanto al suo
    file, e con lui la scena per il 3D. `girato`: per il modello l'atleta è stato girato in avanti."""
    analisi.scheletro = risposta
    analisi.scena3d = scena if risposta is not None else None
    if risposta is None:
        analisi.sessione.impostazioni.pop("modello", None)
    else:
        analisi.sessione.impostazioni["modello"] = {"video": id_video or analisi.id_video, "girato": girato}
    analisi._cambiata()


def modello_girato(analisi: Analisi) -> bool:
    """Nel modello l'atleta corre verso le x che crescono; sul piano calibrato andava dall'altra parte."""
    return bool(analisi.sessione.impostazioni.get("modello", {}).get("girato", False))


def scena_del_modello(analisi: Analisi) -> Scena | None:
    """La scena per la vista 3D, se c'è, è di questa camera e va con il risultato che si vede."""
    scena = analisi.scena3d
    if scena is None or _si_vede(analisi) is None or scena.impronta != analisi.scheletro.impronta:
        return None
    return scena


def _stato(analisi: Analisi) -> Stato:
    pronta = preparazione(analisi)
    if analisi.scheletro is None:
        return Stato.DA_CALCOLARE if pronta.richiesta is not None else Stato.MANCA
    if camera_del_modello(analisi) != analisi.id_video:
        return Stato.ALTRA_CAMERA
    attuale = pronta.richiesta is not None and pronta.richiesta.impronta() == analisi.scheletro.impronta
    return Stato.CALCOLATO if attuale else Stato.DA_RIFARE


def stato(analisi: Analisi) -> Stato:
    """A che punto è il modello di questa sessione, per la camera su cui si lavora."""
    return analisi._ricorda(("stato del modello", id(analisi.scheletro)), lambda: _stato(analisi))


# --------------------------------------------------------------------------- muscoli e angoli


def coordinata_dell_angolo(risposta: Risposta, coordinata: str, coda: str) -> str | None:
    """Il nome con cui un angolo del modello (`ANGOLI_DEL_MODELLO`) sta nella risposta, per un lato (`_r`,
    `_l`): quello del modello completo o quello di Pose2Sim. None se nella risposta non c'è."""
    for nome in (coordinata, *ALTRI_NOMI.get(coordinata, ())):
        if nome + coda in risposta.coordinate:
            return nome + coda
    return None


def lista_di_partenza(tipo: str) -> tuple[str, ...]:
    """I muscoli che un tipo di analisi guarda per primi, come li propone il programma
    (`tva_core.tipi`): quelli della corsa se il tipo non ne ha."""
    descritto = tipo_di_analisi(tipo)
    lista = descritto.muscoli if descritto is not None and descritto.muscoli else PRIMI
    return tuple(chiave for chiave in lista if chiave in MUSCOLI)


def lista_del_tipo(tipo: str) -> tuple[str, ...]:
    """I muscoli che un tipo di analisi guarda per primi: la lista del coach, se l'ha cambiata, o quella
    di partenza. Stanno sempre nell'elenco della scheda Muscoli; i primi sei vanno nei grafici."""
    impostazioni = QSettings()
    voce = f"{LISTE_DEI_TIPI}/{tipo}"
    if not impostazioni.contains(voce):
        return lista_di_partenza(tipo)
    scritta = str(impostazioni.value(voce, "") or "")
    return tuple(dict.fromkeys(chiave for chiave in scritta.split() if chiave in MUSCOLI))


def cambia_lista_del_tipo(tipo: str, muscoli: Sequence[str] | None) -> None:
    """La lista del coach per un tipo di analisi, sul suo PC; None torna a quella di partenza."""
    impostazioni = QSettings()
    voce = f"{LISTE_DEI_TIPI}/{tipo}"
    if muscoli is None:
        impostazioni.remove(voce)
    else:
        impostazioni.setValue(voce, " ".join(dict.fromkeys(m for m in muscoli if m in MUSCOLI)))


def muscoli_del_tipo(analisi: Analisi) -> tuple[str, ...]:
    return lista_del_tipo(analisi.tipo_analisi)


def nel_risultato(risposta: Risposta | None, chiave: str) -> bool:
    """Il muscolo c'è nel risultato (un calcolo fatto senza le braccia non ha i loro muscoli); senza
    risultato, sì."""
    if risposta is None:
        return True
    return any(fasci_nel_modello(MUSCOLI[chiave], lato, risposta.muscoli) for lato in ("dx", "sx"))


def con_le_braccia(risposta: Risposta | None) -> bool:
    """Il risultato ha i muscoli delle braccia: è stato calcolato con il modello completo."""
    return risposta is not None and BRACCIA_NEL_RISULTATO in risposta.muscoli


def muscoli_scelti(analisi: Analisi) -> dict[str, int]:
    """I muscoli da mostrare nei grafici, ognuno con il posto del suo colore. Finché non si sceglie,
    i primi sei della lista del tipo che ci sono nel risultato."""
    scelti = analisi.sessione.presentazione.get("muscoli", {}).get("scelti")
    if scelti is None:
        lista = [chiave for chiave in muscoli_del_tipo(analisi) if nel_risultato(analisi.scheletro, chiave)]
        return {chiave: posto for posto, chiave in enumerate(lista[:QUANTI_NEI_GRAFICI])}
    return {chiave: int(posto) for chiave, posto in scelti.items() if chiave in MUSCOLI}


def lato_dei_muscoli(analisi: Analisi) -> str:
    """Di quale lato dell'atleta si guardano i muscoli: dx, sx o entrambi."""
    lato = analisi.sessione.presentazione.get("muscoli", {}).get("lato", "dx")
    return lato if lato in LATI_DA_MOSTRARE else "dx"


def scegli_muscolo(analisi: Analisi, chiave: str, scelto: bool) -> bool:
    """Mette un muscolo nei grafici o lo toglie. Il colore è il primo libero, e resta suo finché è
    scelto. Falso se i colori sono finiti: prima se ne toglie uno."""
    scelti = muscoli_scelti(analisi)
    if scelto and chiave not in scelti:
        liberi = [posto for posto in range(QUANTI_NEI_GRAFICI) if posto not in scelti.values()]
        if not liberi:
            return False
        scelti[chiave] = liberi[0]
    elif not scelto:
        scelti.pop(chiave, None)
    analisi.sessione.presentazione.setdefault("muscoli", {})["scelti"] = scelti
    analisi._cambiata()
    return True


def scegli_lato(analisi: Analisi, lato: str) -> None:
    if lato not in LATI_DA_MOSTRARE:
        raise ValueError(f"lato «{lato}»: può essere dx, sx o entrambi")
    analisi.sessione.presentazione.setdefault("muscoli", {})["lato"] = lato
    analisi._cambiata()


def _si_vede(analisi: Analisi) -> Risposta | None:
    """Il risultato, se è della camera su cui si lavora e i suoi fotogrammi ci sono ancora."""
    risposta = analisi.scheletro
    if risposta is None or not len(risposta.fotogrammi) or stato(analisi) is Stato.ALTRA_CAMERA:
        return None
    return risposta if int(risposta.fotogrammi[-1]) < analisi.n_frame else None


def _tempi(analisi: Analisi, risposta: Risposta) -> np.ndarray:
    """Secondi dal primo frame della camera, come le altre curve sotto il video."""
    tempi_ns = analisi.video.tempi_ns
    return (tempi_ns[risposta.fotogrammi] - tempi_ns[0]) / 1e9


def _cicli(analisi: Analisi, lato: str) -> list[tuple[float, float]]:
    """I cicli del passo di un piede: da un suo contatto al successivo. Dagli eventi segnati; se non
    bastano, dagli appoggi che propone il sensore del piede."""
    for fonte in ("eventi", "imu"):
        contatti = sorted(f.inizio_s for f in analisi.fasi_di_appoggio(fonte) if f.lato == lato)
        if len(contatti) > 1:
            return list(pairwise(contatti))
    return []


def _massimi(analisi: Analisi, risposta: Risposta, chiave: str, lato: str) -> tuple[Massimo, ...]:
    valori = _allungamento(analisi, risposta, chiave, lato)
    if valori is None or not np.isfinite(valori).any():
        return ()
    tempi = _tempi(analisi, risposta)
    nella_sessione = analisi.secondi_dei_frame()[risposta.fotogrammi]  # l'orologio dei contatti
    cicli = _cicli(analisi, lato)
    if cicli:  # anche i pezzi di ciclo prima del primo contatto e dopo l'ultimo
        cicli = [(-np.inf, cicli[0][0]), *cicli, (cicli[-1][1], np.inf)]
    trovati: list[tuple[int, bool]] = []
    for da, a in cicli:
        dentro = np.flatnonzero((nella_sessione >= da) & (nella_sessione < a) & np.isfinite(valori))
        if len(dentro) < 3:
            continue
        posto, intero = int(dentro[np.argmax(valori[dentro])]), bool(np.isfinite(da + a))
        if not intero and posto in (dentro[0], dentro[-1]):
            continue  # in un pezzo di ciclo la curva sta ancora salendo, o già scendendo: non è un massimo
        if not trovati or posto - trovati[-1][0] > VICINI:
            trovati.append((posto, intero))
    if not trovati:  # nessun ciclo nel tratto: il massimo di tutto
        trovati = [(int(np.nanargmax(valori)), False)]
    return tuple(
        Massimo(int(risposta.fotogrammi[p]), float(tempi[p]), float(valori[p]), intero)
        for p, intero in trovati
    )


def massimi(analisi: Analisi, chiave: str, lato: str) -> tuple[Massimo, ...]:
    """Quando un muscolo è più lungo, e di quanto: una volta per ciclo del passo del suo piede (da un
    contatto al successivo; prima del primo e dopo l'ultimo, solo se lì la curva ha davvero un massimo).
    Senza contatti, il massimo di tutto il tratto."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return ()
    return analisi._ricorda(
        ("massimi dei muscoli", id(risposta), chiave, lato), lambda: _massimi(analisi, risposta, chiave, lato)
    )


def massimo_del_lato(analisi: Analisi, chiave: str, lato: str) -> Massimo | None:
    """Il massimo di un muscolo da un lato: il più grande fra quelli dei cicli interi, dove si può dire
    quando cade; se di cicli interi non ce ne sono, il più grande che c'è. None se il modello non lo dà."""
    tutti = massimi(analisi, chiave, lato)
    return max([m for m in tutti if m.intero] or tutti, key=lambda m: m.valore, default=None)


def quando_dal_piede(analisi: Analisi, fotogramma: int, lato: str) -> str | None:
    """Un fotogramma detto rispetto al contatto o allo stacco più vicino del piede di quel lato:
    «38 ms prima del contatto», «12 ms dopo lo stacco». None se di quel piede non ci sono appoggi.

    L'istante di un evento segnato sta a metà fra il fotogramma in cui lo si vede e quello prima: per
    quei due fotogrammi si dice «al contatto», e il resto è preciso a mezzo fotogramma."""
    fasi: list = []
    for fonte in ("eventi", "imu"):
        fasi = [f for f in analisi.fasi_di_appoggio(fonte) if f.lato == lato]
        if fasi:
            break
    if not fasi:
        return None
    secondi = analisi.secondi_dei_frame()
    istante = float(secondi[fotogramma])
    momenti = [(f.inizio_s, "contatto") for f in fasi] + [(f.fine_s, "stacco") for f in fasi]
    quando, che_cosa = min(momenti, key=lambda m: abs(istante - m[0]))
    distanza = istante - quando
    mezzo_fotogramma = float(np.median(np.diff(secondi))) / 2 if len(secondi) > 1 else 0.0
    if abs(distanza) <= mezzo_fotogramma * 1.01:
        return "al contatto" if che_cosa == "contatto" else "allo stacco"
    if che_cosa == "contatto":
        articolo = "dopo il" if distanza > 0 else "prima del"
    else:
        articolo = "dopo lo" if distanza > 0 else "prima dello"
    return f"{abs(distanza) * 1000:.0f} ms {articolo} {che_cosa}"


def allungamento_nel_frame(analisi: Analisi, chiave: str, lato: str, fotogramma: int) -> float | None:
    """Di quanto un muscolo è più lungo che in piedi (percento) in un fotogramma; None se lì il modello
    non c'è, o non ha quel muscolo."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return None
    posto = fotogramma - int(risposta.fotogrammi[0])
    if not 0 <= posto < len(risposta.fotogrammi):
        return None
    valori = _allungamento(analisi, risposta, chiave, lato)
    return None if valori is None or not np.isfinite(valori[posto]) else float(valori[posto])


def _allungamento(analisi: Analisi, risposta: Risposta, chiave: str, lato: str) -> np.ndarray | None:
    return analisi._ricorda(
        ("allungamento", id(risposta), chiave, lato), lambda: allungamento(risposta, chiave, lato)
    )


def _velocita(analisi: Analisi, risposta: Risposta, chiave: str, lato: str) -> np.ndarray | None:
    """Quanto in fretta un muscolo si allunga (sopra zero) o si accorcia (sotto), in percento della
    lunghezza in piedi al secondo."""

    def calcola() -> np.ndarray | None:
        valori = _allungamento(analisi, risposta, chiave, lato)
        if valori is None or len(valori) < 3:
            return None
        tempi = _tempi(analisi, risposta)
        periodo = float(np.median(np.diff(tempi)))
        fotogrammi = max(round(FINESTRA_VELOCITA_S / periodo) | 1, 3) if periodo > 0 else 3
        return np.gradient(liscia(valori[:, None], fotogrammi)[:, 0], tempi)

    return analisi._ricorda(("velocità dei muscoli", id(risposta), chiave, lato), calcola)


def tratto_del_modello(analisi: Analisi) -> tuple[float, float] | None:
    """Da quando a quando c'è il modello, in secondi dal primo frame della camera."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return None
    tempi = _tempi(analisi, risposta)
    return float(tempi[0]), float(tempi[-1])


def angoli_scelti(analisi: Analisi) -> tuple[str, ...]:
    """Gli angoli del modello di cui mostrare la curva nella finestra grande, nell'ordine di sempre."""
    scelti = analisi.sessione.presentazione.get("muscoli", {}).get("angoli")
    scelti = ANGOLI_DI_SOLITO if scelti is None else scelti
    return tuple(nome for nome, _ in ANGOLI_DEL_MODELLO if nome in scelti)


def scegli_angolo(analisi: Analisi, nome: str, scelto: bool) -> None:
    if nome not in dict(ANGOLI_DEL_MODELLO):
        raise ValueError(f"nel modello l'angolo «{nome}» non c'è")
    scelti = [n for n in angoli_scelti(analisi) if n != nome] + ([nome] if scelto else [])
    analisi.sessione.presentazione.setdefault("muscoli", {})["angoli"] = scelti
    analisi._cambiata()


def _scelti_in_ordine(analisi: Analisi) -> list[tuple[str, int]]:
    """I muscoli scelti, nell'ordine dei loro colori."""
    return sorted(muscoli_scelti(analisi).items(), key=lambda scelto: scelto[1])


def _corsie_delle_velocita(analisi: Analisi, risposta: Risposta) -> tuple[CorsiaVettori, ...]:
    vecchio = stato(analisi) is Stato.DA_RIFARE
    tempi = _tempi(analisi, risposta)
    corsie = []
    for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
        curve = [
            CurvaVettore(f"{TIPO_MUSCOLO}{posto}", MUSCOLI[chiave].nome, tempi, valori)
            for chiave, posto in _scelti_in_ordine(analisi)
            if (valori := _velocita(analisi, risposta, chiave, lato)) is not None
        ]
        if curve:
            titolo = f"modello · velocità di allungamento {lato}" + (" · da rifare" if vecchio else "")
            corsie.append(CorsiaVettori(titolo, "% al secondo", tuple(curve), con_segno=True, velata=vecchio))
    return tuple(corsie)


def _corsie_degli_angoli(analisi: Analisi, risposta: Risposta) -> tuple[CorsiaVettori, ...]:
    vecchio = stato(analisi) is Stato.DA_RIFARE
    tempi = _tempi(analisi, risposta)
    posti = {nome: posto for posto, (nome, _) in enumerate(ANGOLI_DEL_MODELLO)}
    corsie = []
    for lato, coda in (("dx", "_r"), ("sx", "_l")):
        if lato not in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
            continue
        curve = [
            CurvaVettore(f"{TIPO_ANGOLO}{posti[nome]}", nome, tempi, np.degrees(risposta.coordinata(trovata)))
            for nome, coordinata in ANGOLI_DEL_MODELLO
            if nome in angoli_scelti(analisi)
            and (trovata := coordinata_dell_angolo(risposta, coordinata, coda)) is not None
        ]
        if curve:
            titolo = f"modello · angoli {lato}" + (" · da rifare" if vecchio else "")
            corsie.append(CorsiaVettori(titolo, "gradi", tuple(curve), con_segno=True, velata=vecchio))
    return tuple(corsie)


def corsie_del_modello(analisi: Analisi) -> list[CorsiaVettori]:
    """Tutte le corsie della finestra grande: la lunghezza dei muscoli scelti, quanto in fretta si
    allungano, gli angoli del modello. Una per lato."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return []
    return [
        *corsie_dei_muscoli(analisi),
        *analisi._ricorda(
            ("corsie delle velocità", id(risposta)), lambda: _corsie_delle_velocita(analisi, risposta)
        ),
        *analisi._ricorda(
            ("corsie degli angoli", id(risposta)), lambda: _corsie_degli_angoli(analisi, risposta)
        ),
    ]


@dataclass(frozen=True)
class RigaDeiMassimi:
    """Una riga della tabella della finestra grande: un muscolo da un lato."""

    chiave: str
    lato: str
    posto: int
    """Il posto del suo colore."""
    massimo: Massimo
    quando: str | None
    """Rispetto al piede di quel lato; None fuori da un ciclo intero del passo."""
    velocita: float | None
    """La velocità di allungamento più grande, in percento della lunghezza in piedi al secondo."""


def tabella_dei_massimi(analisi: Analisi) -> list[RigaDeiMassimi]:
    """Per ogni muscolo scelto e ogni lato che si guarda: l'allungamento massimo, quando cade e la
    velocità di allungamento più grande."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return []
    righe = []
    for chiave, posto in _scelti_in_ordine(analisi):
        for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
            massimo = massimo_del_lato(analisi, chiave, lato)
            if massimo is None:
                continue
            quando = quando_dal_piede(analisi, massimo.fotogramma, lato) if massimo.intero else None
            velocita = _velocita(analisi, risposta, chiave, lato)
            piu_veloce = None if velocita is None else float(np.nanmax(velocita))
            righe.append(RigaDeiMassimi(chiave, lato, posto, massimo, quando, piu_veloce))
    return righe


def esporta_modello_csv(analisi: Analisi, percorso: Path) -> int:
    """Le curve della finestra grande, fotogramma per fotogramma: lunghezza e velocità dei muscoli
    scelti, angoli scelti, per i lati che si guardano. Formato italiano: punto e virgola come
    separatore, virgola decimale. Restituisce le righe scritte."""
    risposta = _si_vede(analisi)
    if risposta is None:
        raise ValueError("il modello dell'atleta non è calcolato per questa camera")
    colonne: list[tuple[str, np.ndarray]] = []
    lati = LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]
    for chiave, _posto in _scelti_in_ordine(analisi):
        for lato in lati:
            lunghezza = _allungamento(analisi, risposta, chiave, lato)
            velocita = _velocita(analisi, risposta, chiave, lato)
            if lunghezza is not None:
                colonne.append((f"{MUSCOLI[chiave].nome} {lato} (% in più che in piedi)", lunghezza))
            if velocita is not None:
                colonne.append((f"{MUSCOLI[chiave].nome} {lato} (% al secondo)", velocita))
    for nome, coordinata in ANGOLI_DEL_MODELLO:
        for lato, coda in (("dx", "_r"), ("sx", "_l")):
            trovata = coordinata_dell_angolo(risposta, coordinata, coda)
            if nome in angoli_scelti(analisi) and lato in lati and trovata is not None:
                colonne.append((f"{nome} {lato} (gradi)", np.degrees(risposta.coordinata(trovata))))
    with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
        scrittore = csv.writer(file, delimiter=";")
        scrittore.writerow(["frame", "tempo_ms", *(nome for nome, _ in colonne)])
        for posto, fotogramma in enumerate(risposta.fotogrammi):
            tempo = f"{analisi.tempo_ms(int(fotogramma)):.3f}".replace(".", ",")
            numeri = [f"{valori[posto]:.3f}".replace(".", ",") for _, valori in colonne]
            scrittore.writerow([int(fotogramma) + 1, tempo, *numeri])
    return len(risposta.fotogrammi)


@dataclass(frozen=True)
class ModelloSulVideo:
    """Il modello di un fotogramma riportato sull'immagine, in pixel del video."""

    ossa: tuple[np.ndarray, ...]
    """Una spezzata per catena di ossa (n × 2)."""
    testa: tuple[float, float, float] | None
    """Centro e raggio della testa."""
    muscoli: tuple[tuple[np.ndarray, int], ...]
    """Per ogni muscolo scelto (per ogni suo fascio): la spezzata e il posto del suo colore."""
    vecchio: bool = False
    """Viene da un calcolo da rifare: i punti o la calibrazione sono cambiati."""


def modello_sul_video(analisi: Analisi, indice: int | None = None) -> ModelloSulVideo | None:
    """Ossa e muscoli scelti del modello sul fotogramma (quello corrente), per vedere se combaciano con
    l'atleta. Il modello vive attorno al piano della corsa: di ogni punto si prendono avanti e alto, e la
    calibrazione li riporta sull'immagine; se si sa dov'è la camera, ogni punto prima va dove la camera
    lo vede sul piano, dalla sua profondità (la prospettiva). None se lì il modello non c'è, o manca la
    calibrazione."""
    scena, calibrazione = scena_del_modello(analisi), analisi.calibrazione(Piano.MOTO)
    indice = analisi.indice if indice is None else indice
    if scena is None or calibrazione is None or not len(scena.fotogrammi):
        return None
    posto = indice - int(scena.fotogrammi[0])
    if not 0 <= posto < len(scena.fotogrammi):
        return None
    verso = -1.0 if modello_girato(analisi) else 1.0
    prospettiva = analisi.sessione.prospettiva_del_piano(calibrazione)

    def sul_video(punti: np.ndarray) -> np.ndarray:
        # Girato, il modello ha avanti e lato tutti e due al contrario del piano calibrato.
        nello_spazio = np.asarray(punti, dtype=float).reshape(-1, 3) * [verso, 1.0, verso]
        nel_piano = nello_spazio[:, :2]
        if prospettiva is not None:
            nel_piano = prospettiva.sul_piano(nel_piano, nello_spazio[:, 2])
        return calibrazione.in_pixel(nel_piano)

    posti = {nome: n for n, nome in enumerate(scena.corpi)}
    dove, come = scena.posizioni[posto], scena.rotazioni[posto]
    ossa = []
    for catena in CATENE_DEL_MODELLO:
        punti = [dove[posti[nome]] for nome in catena if nome in posti]
        if catena[-1] in posti and catena[-1].startswith("toes"):  # dalle dita alla punta del piede
            punti.append(dove[posti[catena[-1]]] + PUNTA_DEL_PIEDE_M * come[posti[catena[-1]]][:, 0])
        if len(punti) > 1:
            ossa.append(sul_video(np.array(punti)))
    spalle = [dove[posti[nome]] for nome in ("humerus_r", "humerus_l") if nome in posti]
    testa = None
    if "head" in posti:
        collo = dove[posti["head"]]
        centro = collo + CENTRO_DELLA_TESTA_M * come[posti["head"]][:, 1]
        dal_basso = [dove[posti["lumbar1"]]] if "lumbar1" in posti else []
        ossa.append(sul_video(np.array([*dal_basso, *([np.mean(spalle, axis=0)] if spalle else []), collo])))
        in_cima = centro + np.array([0.0, RAGGIO_DELLA_TESTA_M, 0.0])
        nel_video = sul_video(np.array([centro, in_cima]))
        testa = (
            float(nel_video[0, 0]),
            float(nel_video[0, 1]),
            float(np.linalg.norm(nel_video[1] - nel_video[0])),
        )
    muscoli = []
    for chiave, colore in _scelti_in_ordine(analisi):
        for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
            for fascio in fasci_nel_modello(MUSCOLI[chiave], lato, scena.muscoli):
                muscoli.append((sul_video(scena.percorso(fascio, posto)), colore))
    return ModelloSulVideo(tuple(ossa), testa, tuple(muscoli), stato(analisi) is Stato.DA_RIFARE)


def esporta_scena_3d(
    analisi: Analisi,
    file: Path,
    cartella_del_modello: Path | None,
    tutti: bool = False,
    ossa: bool = True,
    oggetti: Sequence[OggettoDaEsportare] = (),
) -> Esportato:
    """La scena 3D in un file glTF binario (`.glb`), che Blender e altri programmi 3D aprono: le ossa
    che si muovono e i muscoli scelti, ognuno con il suo colore, per i lati che si guardano; con
    `tutti`, anche gli altri muscoli del modello, più sottili e grigi; e gli `oggetti` della scena
    (`tva_app.oggetti.da_esportare`), fermi. Se non c'è una scena lo dice."""
    scena = scena_del_modello(analisi)
    if scena is None:
        raise ValueError("per questa camera non c'è un modello da esportare: va calcolato, o rifatto")
    muscoli, presi = [], set()
    for chiave, posto in _scelti_in_ordine(analisi):
        colore = COLORI_MUSCOLI[posto % len(COLORI_MUSCOLI)]
        for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
            fasci = tuple(fasci_nel_modello(MUSCOLI[chiave], lato, scena.muscoli))
            if fasci:
                presi.update(fasci)
                tinta = (colore.redF(), colore.greenF(), colore.blueF())
                muscoli.append(
                    MuscoloDaEsportare(f"{MUSCOLI[chiave].nome} {lato}", fasci, tinta, RAGGIO_SCELTO_M)
                )
    if tutti:
        altri = tuple(n for n in range(len(scena.muscoli)) if n not in presi)
        if altri:
            muscoli.append(MuscoloDaEsportare("altri muscoli", altri, COLORE_ALTRI, RAGGIO_ALTRI_M))
    return scrivi_glb(scena, Path(file), cartella_del_modello, muscoli, ossa, nome="atleta", oggetti=oggetti)


def _corsie(analisi: Analisi, risposta: Risposta) -> tuple[CorsiaVettori, ...]:
    vecchio = stato(analisi) is Stato.DA_RIFARE
    tempi = _tempi(analisi, risposta)
    corsie = []
    for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
        curve, segni = [], []
        for chiave, posto in _scelti_in_ordine(analisi):
            valori = _allungamento(analisi, risposta, chiave, lato)
            if valori is None:
                continue
            tipo = f"{TIPO_MUSCOLO}{posto}"
            curve.append(CurvaVettore(tipo, MUSCOLI[chiave].nome, tempi, valori))
            segni += [
                (m.istante_s, m.valore, f"{m.valore:+.1f}%", tipo) for m in massimi(analisi, chiave, lato)
            ]
        if curve:
            titolo = f"modello · muscoli {lato}" + (" · da rifare" if vecchio else "")
            corsie.append(
                CorsiaVettori(
                    titolo,
                    "% in più che in piedi",
                    tuple(curve),
                    con_segno=True,
                    segni=tuple(segni),
                    velata=vecchio,
                )
            )
    return tuple(corsie)


def corsie_dei_muscoli(analisi: Analisi) -> list[CorsiaVettori]:
    """Le corsie dei muscoli scelti per i grafici sotto il video: una per lato. Lo zero è la lunghezza
    con l'atleta in piedi. Se i punti sono cambiati dopo il calcolo le curve restano, velate."""
    risposta = _si_vede(analisi)
    if risposta is None:
        return []
    return list(analisi._ricorda(("corsie dei muscoli", id(risposta)), lambda: _corsie(analisi, risposta)))


def angoli_nel_frame(analisi: Analisi, indice: int | None = None) -> dict[tuple[str, str], float]:
    """Gli angoli del modello in un fotogramma (quello corrente), in gradi: (articolazione, lato) →
    flessione. Vuoto se lì il modello non c'è."""
    risposta = _si_vede(analisi)
    indice = analisi.indice if indice is None else indice
    if risposta is None:
        return {}
    posto = indice - int(risposta.fotogrammi[0])
    if not 0 <= posto < len(risposta.fotogrammi):
        return {}
    angoli = {}
    for nome, coordinata in ANGOLI_DEL_MODELLO:
        for lato, coda in (("dx", "_r"), ("sx", "_l")):
            trovata = coordinata_dell_angolo(risposta, coordinata, coda)
            if trovata is not None:
                valore = risposta.valori[posto, risposta.coordinate.index(trovata)]
                angoli[nome, lato] = float(np.degrees(valore))
    return angoli


def descrivi_risultato(risposta: Risposta, adesso: datetime | None = None) -> str:
    """ "Calcolato oggi alle 14:20 · 4 min 46 s · in media il modello dista dai punti 2.4 cm"."""
    parti = []
    try:
        quando = datetime.fromisoformat(risposta.quando)
    except ValueError:
        parti.append("Calcolato")
    else:
        oggi = (adesso or datetime.now()).date() == quando.date()
        giorno = "oggi" if oggi else f"il {quando:%d/%m/%Y}"
        parti.append(f"Calcolato {giorno} alle {quando:%H:%M}")
    if risposta.durata_s >= 1:
        minuti, secondi = divmod(round(risposta.durata_s), 60)
        parti.append(f"{minuti} min {secondi} s" if minuti else f"{secondi} s")
    parti.append(f"{len(risposta.fotogrammi)} fotogrammi")
    if len(risposta.errore_m):
        parti.append(f"in media il modello dista dai punti {float(np.mean(risposta.errore_m)) * 100:.1f} cm")
    return " · ".join(parti)


# --------------------------------------------------------------------------- i file del modello


def descrivi_file_del_modello(cartella: Path | None = None) -> str:
    """Che cosa si scarica, da dove, quanto pesa e dove finisce: lo si legge prima di dire sì."""
    return (
        "Per calcolare scheletro e muscoli servono i <b>file del modello</b>: il modello OpenSim con i "
        "muscoli, i suoi marker e le forme delle ossa. Sono di Pose2Sim (licenza BSD-3-Clause) e non fanno "
        "parte di Tekna Lab.<br><br>"
        f"Si scarica <b>{ARCHIVIO.nome}</b> ({ARCHIVIO.byte / 1e6:.0f} MB) da PyPI "
        "(files.pythonhosted.org), si controlla che sia quello atteso e se ne tengono solo quei file "
        f"(27 MB), in<br><code>{cartella_modello(cartella)}</code><br><br>"
        "Si fa una volta sola. Dal PC non esce niente."
    )


class ScaricaFileDelModello(QObject):
    """Scarica e installa i file del modello, in un thread."""

    avanzamento = Signal(int, int)
    """Byte arrivati e byte in tutto."""
    finito = Signal(str)
    """Vuoto se è andata bene; altrimenti che cosa non ha funzionato ("fermato" se l'ha fermato il coach)."""

    def __init__(self, cartella: Path | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._cartella = cartella
        self._fermato = False
        self._thread = threading.Thread(target=self._esegui, name="file del modello", daemon=True)

    def avvia(self) -> None:
        self._thread.start()

    def ferma(self) -> None:
        self._fermato = True

    def attendi(self, secondi: float = 10) -> None:
        self._thread.join(timeout=secondi)

    def _esegui(self) -> None:
        try:
            arrivato = scarica_modello(
                self._cartella,
                avanzamento=lambda fatti, tutti: self.avanzamento.emit(fatti, tutti),
                annulla=lambda: self._fermato,
            )
        except ErroreInstallazione as errore:
            self.finito.emit(str(errore))
            return
        self.finito.emit("" if arrivato is not None else "fermato")


def descrivi_file_delle_braccia(archivio: Path, cartella: Path | None = None) -> str:
    """Che cosa succede con il file delle braccia scelto dal coach: lo si legge prima di dire sì."""
    byte = archivio.stat().st_size if archivio.is_file() else 0
    return (
        "Con il file di <b>MoBL-ARMS</b> il modello dell'atleta ha anche le braccia con i loro muscoli: "
        "deltoide, pettorale, cuffia dei rotatori, bicipite, tricipite e avambraccio, cinquanta per lato."
        f"<br><br>Dal file <b>{escape(archivio.name)}</b> ({byte / 1e6:.0f} MB), dopo aver controllato "
        "che sia quello atteso, si prendono il modello con le due braccia e le forme delle sue ossa. Con "
        "quelli e con i file di Pose2Sim si costruisce sul PC il modello completo, in<br>"
        f"<code>{escape(str(cartella_completo(cartella)))}</code><br><br>"
        "Ci vuole meno di un minuto e si fa una volta sola; dal PC non esce niente. I calcoli fatti prima "
        "restano come sono: con «Rifai» hanno anche i muscoli delle braccia.<br><br>"
        "MoBL-ARMS (Saul e altri, 2015) ha la sua licenza su SimTK: va verificata prima di dare ad altri "
        "Tekna Lab con questi file."
    )


class CostruisciModelloCompleto(QObject):
    """Il modello completo (`tva_modello.completo`) costruito in un programma a parte, con OpenSim: intanto
    si lavora, e se cade Tekna Lab resta in piedi."""

    avanzamento = Signal(float, str)
    """Da 0 a 1, e che cosa sta facendo."""
    finito = Signal(str)
    """Vuoto se è andata bene; altrimenti perché no ("fermato" se l'ha fermato il coach)."""

    def __init__(self, comando: list[str], ambiente: dict[str, str], parent: QObject | None = None):
        super().__init__(parent)
        self._comando = comando
        self._righe, self._errore = "", ""
        self._fermato = self._chiuso = False
        self._processo = QProcess(self)
        variabili = QProcessEnvironment()
        for nome, valore in ambiente.items():
            variabili.insert(nome, valore)
        variabili.insert("PYTHONIOENCODING", "utf-8")  # su Windows scriverebbe con la codifica del sistema
        self._processo.setProcessEnvironment(variabili)
        self._processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._processo.readyReadStandardOutput.connect(self._leggi)
        self._processo.finished.connect(self._processo_finito)
        self._processo.errorOccurred.connect(self._processo_in_errore)

    def avvia(self) -> None:
        self._processo.start(self._comando[0], self._comando[1:])

    @property
    def in_corso(self) -> bool:
        return not self._chiuso

    def ferma(self) -> None:
        if not self._chiuso:
            self._fermato = True
            self._processo.kill()

    def attendi(self, millisecondi: int = 3000) -> None:
        if self._processo.state() != QProcess.ProcessState.NotRunning:
            self._processo.waitForFinished(millisecondi)

    def _leggi(self) -> None:
        self._righe += bytes(self._processo.readAllStandardOutput()).decode("utf-8", "replace")
        *intere, self._righe = self._righe.split("\n")
        for riga in intere:
            riga = riga.rstrip("\r")  # su Windows le righe finiscono con \r\n
            if riga.startswith("AVANZAMENTO "):
                _, quanto, *cosa = riga.split(" ", 2)
                with suppress(ValueError):
                    self.avanzamento.emit(float(quanto), cosa[0] if cosa else "")
            elif riga.startswith("ERRORE "):
                self._errore = riga.removeprefix("ERRORE ").strip()

    def _chiudi(self, errore: str) -> None:
        if not self._chiuso:
            self._chiuso = True
            self.finito.emit(errore)

    def _processo_finito(self, codice: int, come: QProcess.ExitStatus) -> None:
        self._leggi()
        if self._fermato:
            self._chiudi("fermato")
        elif come == QProcess.ExitStatus.NormalExit and codice == 0:
            self._chiudi("")
        else:
            self._chiudi(self._errore or "la costruzione del modello completo si è fermata prima di finire")

    def _processo_in_errore(self, quale: QProcess.ProcessError) -> None:
        if quale == QProcess.ProcessError.FailedToStart:
            self._chiudi(f"OpenSim non parte: {self._comando[0]}")


# --------------------------------------------------------------------------- il motore


class MotoreDaLanciare(Protocol):
    def comando(self, richiesta: Path, risposta: Path, scena: Path | None = None) -> list[str]: ...

    def ambiente(self) -> dict[str, str]: ...


class LavoroModello(QObject):
    """Il motore in un programma a parte: intanto si lavora. Se si ferma o cade, Tekna Lab resta in piedi."""

    avanzamento = Signal(float, str)
    """Da 0 a 1, e che cosa sta facendo."""
    finito = Signal(object, str)
    """La risposta, oppure None e perché non c'è (vuoto se lo si è fermato)."""

    def __init__(self, motore: MotoreDaLanciare, richiesta: Richiesta, parent: QObject | None = None):
        super().__init__(parent)
        self._cartella = tempfile.TemporaryDirectory(prefix="tva-modello-", ignore_cleanup_errors=True)
        self._richiesta = Path(self._cartella.name) / "richiesta.npz"
        self._risposta = Path(self._cartella.name) / "risposta.npz"
        self._scena = Path(self._cartella.name) / "scena.npz"
        self.scena: Scena | None = None
        """La scena per il 3D, quando il motore ha finito bene e l'ha scritta."""
        richiesta.scrivi(self._richiesta)
        self._comando = motore.comando(self._richiesta, self._risposta, self._scena)
        self._righe, self._errore_del_motore = "", ""
        self._fermato = self._chiuso = False
        self._processo = QProcess(self)
        ambiente = QProcessEnvironment()
        for nome, valore in motore.ambiente().items():
            ambiente.insert(nome, valore)
        ambiente.insert("PYTHONIOENCODING", "utf-8")  # su Windows scriverebbe con la codifica del sistema
        self._processo.setProcessEnvironment(ambiente)
        self._processo.setWorkingDirectory(self._cartella.name)
        self._processo.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._processo.readyReadStandardOutput.connect(self._leggi)
        self._processo.finished.connect(self._processo_finito)
        self._processo.errorOccurred.connect(self._processo_in_errore)

    def avvia(self) -> None:
        self._processo.start(self._comando[0], self._comando[1:])

    @property
    def in_corso(self) -> bool:
        return not self._chiuso

    def ferma(self) -> None:
        """Ferma il motore: non resta niente, e non è un errore."""
        if not self._chiuso:
            self._fermato = True
            self._processo.kill()

    def attendi(self, millisecondi: int = 3000) -> None:
        """Dopo `ferma`, prima di chiudere il programma: aspetta che il motore sia uscito davvero."""
        if self._processo.state() != QProcess.ProcessState.NotRunning:
            self._processo.waitForFinished(millisecondi)

    def _leggi(self) -> None:
        self._righe += bytes(self._processo.readAllStandardOutput()).decode("utf-8", "replace")
        *intere, self._righe = self._righe.split("\n")
        for riga in intere:
            riga = riga.rstrip("\r")  # su Windows le righe finiscono con \r\n
            if riga.startswith("AVANZAMENTO "):
                _, quanto, *cosa = riga.split(" ", 2)
                try:
                    self.avanzamento.emit(float(quanto), cosa[0] if cosa else "")
                except ValueError:
                    continue
            elif riga.startswith("ERRORE "):
                self._errore_del_motore = riga.removeprefix("ERRORE ").strip()

    def _chiudi(self, risposta: Risposta | None, errore: str) -> None:
        if self._chiuso:
            return
        self._chiuso = True
        try:
            self._cartella.cleanup()
        finally:
            self.finito.emit(risposta, errore)  # comunque: senza, la scheda resterebbe su «in corso»

    def _processo_finito(self, codice: int, come: QProcess.ExitStatus) -> None:
        self._leggi()
        if self._fermato:
            self._chiudi(None, "")
        elif come == QProcess.ExitStatus.NormalExit and codice == 0:
            try:
                risposta = Risposta.leggi(self._risposta)
                with suppress(ErroreScambio, OSError, KeyError, ValueError):  # senza scena niente 3D, e basta
                    self.scena = Scena.leggi(self._scena)
                self._chiudi(risposta, "")
            except (ErroreScambio, OSError, KeyError, ValueError) as errore:
                self._chiudi(None, f"il motore ha finito, ma la sua risposta non si legge: {errore}")
        elif self._errore_del_motore:
            self._chiudi(None, self._errore_del_motore)
        else:
            self._chiudi(
                None, "il motore si è chiuso da solo prima di finire: il lavoro fatto in Tekna Lab è salvo"
            )

    def _processo_in_errore(self, quale: QProcess.ProcessError) -> None:
        if quale == QProcess.ProcessError.FailedToStart:  # non parte: `finished` non arriva
            self._chiudi(None, f"il motore non parte: {self._comando[0]}")
