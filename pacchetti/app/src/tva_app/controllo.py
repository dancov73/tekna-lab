"""Logica dell'interfaccia, senza Qt: navigazione, tap, angoli, eventi, salvataggio.

Più camere per sessione: una è la corrente (quella su cui si lavora), la prima è il riferimento dei
tempi. Le altre si possono disegnare accanto con `in_camera`.
"""

from __future__ import annotations

import csv
import hashlib
import itertools
import math
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from tva_app.cronometri import Arrivo, Cronometro, Lettura, Partenza, leggi
from tva_app.geometria import a_schermo, quarti_di_giro
from tva_app.quando import (
    A_TRATTI,
    APPOGGIO,
    INTORNO,
    MODI_QUANDO_SI_VEDE,
    SEMPRE,
    Quando,
    cosa_disegno,
    cosa_freccia,
    disegno_della_cosa,
    freccia_della_cosa,
)
from tva_app.tracciamento import EsitoCorpo, EsitoPassaggio, Passaggio
from tva_app.visibilita import PREDEFINITA, Durata, Visibilita, campione_visibile
from tva_core import (
    DEMPSTER_WINTER,
    MODELLI,
    VOCABOLARIO_MANUALE,
    Appoggio,
    Atleta,
    Calibrazione,
    Canale,
    CoppiaTempi,
    ErroreCalibrazione,
    ErroreTopologia,
    Evento,
    EventoNelTempo,
    Forze,
    MisuraAtleta,
    Operazione,
    Orientamento,
    OrigineTimestamp,
    ParametriAppoggiImu,
    Piano,
    ProfiloOttico,
    Provenienza,
    Ricetta,
    RicettaCalibrazione,
    RicettaCentroDiMassa,
    Riferimento,
    RiferimentoTraccia,
    RitardoImu,
    Sessione,
    Sorgente,
    TracciaDerivata,
    TracciaEventi,
    TracciaMisura,
    TracciaPunti,
    TracciaSegnale,
    TracciaVideo,
    Verso,
    Vocabolario,
    appoggi_da_eventi,
    contatti_dal_bacino,
    correzioni_dei_tratti,
    estende,
    etichetta_standard,
    impatti_del_piede,
    misura_da_dict,
    misura_in_dict,
    passa_basso_a_fase_zero,
    rileva_appoggi,
    stima_aggancio,
    stima_calibrazione,
    stima_forze_nel_tempo,
    stima_ritardo_imu,
    tipo_di_analisi,
)
from tva_core import allineamento as reset_imu
from tva_core.allineamento import Allineamento
from tva_core.appoggi_imu import RICERCA_RITARDO_S
from tva_core.appoggi_quieti import (
    ACCOPPIAMENTO_S,
    AppoggioQuieto,
    ParametriQuieti,
    appoggi_segnati,
    rileva_appoggi_quieti,
    ritardo_dagli_appoggi,
)
from tva_core.cinematica import Moto, moto
from tva_core.composizione import CameraNelTempo, Inquadratura, Ruolo, inquadratura
from tva_core.corpo import (
    DA_HALPE26,
    FIDUCIA_MINIMA,
    FIDUCIA_SICURA,
    SCHELETRO,
    Ancora,
    Dubbio,
    ancora_piu_vicina,
    ancora_predefinita,
    trova_dubbi,
)
from tva_core.disegni import MISURE as DISEGNI_DI_MISURA
from tva_core.disegni import Disegno, Stile, TipoDisegno, ValoreDisegno, valore_del_disegno
from tva_core.filtri import TAGLIO_MASSIMO
from tva_core.montaggio import Montaggio, Pezzo
from tva_core.pagella import QUANTI_DI_PROVA, QUANTI_IN_PIU, Pagella, calcola_pagella, scegli_fotogrammi
from tva_core.persistenza import sessione_da_dict
from tva_core.piede import Esempio, FormaDelPiede, impara_la_forma, proponi
from tva_core.prospettiva import Prospettiva, profondita
from tva_core.ritaglio import MINIMO, Ritaglio, fetta
from tva_core.scheletro import (
    LATI,
    PESO_COACH,
    PESO_SICURO,
    PESO_VOTO_BASSO,
    PUNTI_DEL_BRACCIO,
    PUNTI_DELLA_GAMBA,
    Osservato,
    Scheletro,
    adatta,
)
from tva_core.scheletro import PUNTI_DEL_PIEDE as PIEDE_DELLO_SCHELETRO
from tva_core.sincronizzazione import RitardoStimato, stima_ritardo
from tva_core.taratura_appoggi import CampioneTaratura, Taratura
from tva_core.ultima_scena import ScenaRicordata, SceneRicordate, numeri_della_scena, riprendi_la_scena
from tva_io import (
    IMPORTATORE_FOTOCELLULE,
    apri_sessione,
    carica_atleta,
    importa_flusso_lab,
    importa_fotocellule,
    importa_video,
    leggi_registrazione_lab,
    salva_sessione,
)
from tva_io.scene import leggi_scene, salva_scene
from tva_io.taratura import leggi_taratura, salva_taratura
from tva_io.tekna_cam_lab import (
    IMPORTATORE_LAB,
    RITARDO_RICEZIONE_NS,
    RegistrazioneLab,
    correggi_tratti,
    fattore_orologio_della_registrazione,
    periodo_di_riserva,
    tratti_del_flusso,
)
from tva_io.video import Avviso
from tva_modello import ErroreScambio, accanto_alla_sessione
from tva_modello import Risposta as RispostaModello
from tva_modello import Scena as ScenaModello
from tva_vision import DefinizioneMarker, Rilevamento, TipoMarker

SCENA = "scena"
"""La voce delle impostazioni della sessione in cui stanno gli oggetti della scena (`tva_app.oggetti`)."""
METODO_TAP = "tap"
METODO_NASCOSTO = "tap stimato: punto nascosto"
METODO_TAP_MARKER = "tap sul marker"
"""Tap agganciato al centro di un marker: la posizione è automatica, la scelta del punto del coach."""
METODO_CORPO = "riconoscimento del corpo"
"""I punti trovati dalla rete: il metodo comincia così e continua con il modello ("…: rtmpose-m"). Sono
proposte: un nuovo riconoscimento le riscrive, un tap del coach le sostituisce."""
METODO_A_TERRA = "fermo a terra dalla tua correzione"
"""Metatarso e punta negli altri fotogrammi di un appoggio corretto dal coach (`tva_core.piede`): stanno fermi
a terra dove li ha messi lui. Sono Dedotti e suoi: la rete non li tocca, ma non contano come segnati a mano
(la pagella della rete non li usa)."""
METODO_PROPOSTA = "proposta del programma, confermata da te"
"""Metatarso e punta di un appoggio proposti dalla forma del piede e confermati dal coach (Invio nel giro
degli appoggi): suoi e Dedotti come quelli fermi a terra, ma non insegnano la forma, non danno le lunghezze
del piede e non contano nella pagella: sono del programma."""
NOTA_RITMO, NOTA_FORMA = "ricostruito dal ritmo", "corretto dalla forma del piede"
"""Nel metodo dei punti della rete corretti dal programma prima dello scheletro (fino al 10/12/2026): un
programma più vecchio ricostruiva dal ritmo gli arti coperti e metteva il piede con la sua forma. Aprendo
una sessione di allora la rete torna com'era (`_rimetti_la_rete_di_prima`)."""
RITMO = "ritmo"
"""La voce della presentazione di quelle sessioni con i punti della rete di prima («originali»: per camera,
per punto, per pts, in breve come dice `_originale`)."""
DELLO_SCHELETRO = "scheletro"
"""Il nome dello scheletro nella pagella, accanto alle reti: dove metterebbe i punti alla cieca."""
NOTA_VOTO_BASSO = "voto basso"
NOTA_SUL_MARKER = "sul marker"
NOTA_NASCOSTO = "nascosto secondo il coach"
NOTA_SCAMBIATO = "lato scambiato dal coach"
ORIGINE_TUA, ORIGINE_AUTOMATICA, ORIGINE_RETE = "tuo", "automatico", "rete"
ORIGINE_SCHELETRO = "scheletro"
"""Un'articolazione dello scheletro, sul video: si prende e si trascina come un punto (diventa tuo)."""
VOCABOLARIO_SCHELETRO = Vocabolario(
    id="scheletro",
    descrizione="Lo scheletro che si adatta al video (tva_core.scheletro)",
    significato=(
        "Lo scheletro a pezzi rigidi adattato ai punti della rete e del coach, con le lunghezze della "
        "ripresa: «metatarso» è la cerniera fra il retro del piede e le dita, «mignolo» la punta del mignolo."
    ),
    punti=tuple(
        f"{punto} {lato}"
        for lato in LATI
        for punto in (*PUNTI_DEL_BRACCIO, *PUNTI_DELLA_GAMBA, *PIEDE_DELLO_SCHELETRO)
    ),
)
"""Il vocabolario delle tracce dello scheletro: uno strato a parte, accanto ai punti di rete e coach."""
PUNTI_DELLO_SCHELETRO = tuple(p for p in VOCABOLARIO_SCHELETRO.punti if not p.startswith("mignolo"))
"""I punti del vocabolario manuale che lo scheletro dà (il mignolo serve solo al piede)."""
LONTANO_DALLO_SCHELETRO = 3 / 45
"""Un punto sicuro della rete è lontano dallo scheletro oltre tante lunghezze della coscia: 3 cm con una
coscia di 45 cm. Nelle corsie degli arti è arancione: da guardare."""
CORSIA_MINIMA = 3
"""Un tratto dedotto entra nella corsia del suo arto se dura almeno tanti fotogrammi."""
ARTI_DELLO_SCHELETRO = {
    "braccio": (("gomito", "gomito"), ("polso", "polso")),
    "gamba": (("ginocchio", "ginocchio"), ("caviglia", "caviglia")),
    "piede": (("tallone", "tallone"), ("mignolo", "metatarso"), ("punta", "punta")),
}
"""Per arto, i punti per le corsie: (nello scheletro, della rete). Il «metatarso» della rete è la punta del
mignolo; la cerniera dello scheletro la rete non la vede mai, e non conta."""
METODO_SCHELETRO = "scheletro"
VOCE_SCHELETRO = "scheletro"
"""La voce della presentazione con, per camera, le lunghezze e i piedi dell'ultimo scheletro adattato."""
PESO_AUTOMATICO = 4.0
"""Per lo scheletro, un punto di un algoritmo partito dal coach (inseguimento, marker): più di uno sicuro
della rete, ma non un vincolo."""
"""Chi ha messo un punto: il coach (tap, anche sul marker o stimato), un algoritmo che parte da un
suo gesto (inseguimento, ArUco, passaggio di camera), la rete che riconosce il corpo."""
STATO_APERTO = "aperto"
QUOTA_STIMATI = 0.25
"""Sulla linea del tempo un fotogramma è «incerto» se almeno un quarto dei punti della rete è stimato."""
TRATTI = ("tutto", "fra", "montaggio")
"""Che cosa riconoscere: tutto il video, da un fotogramma a un altro, i pezzi del montaggio."""
TUTTE, VIDEO, SENSORI = "tutte", "video", "sensori"
"""Che cosa ritagliare: tutte le tracce, le camere, i sensori."""
PRIMA_DEL_FERMO_NS = 500_000_000
"""Ritagliando le tracce sul montaggio, quanto dei sensori si tiene prima del fermo in piedi del reset."""
CENTRO_DI_MASSA = "centro di massa"
ID_PUNTI_LIBERI = "punti-liberi"
PREFISSO_IMU = "imu:"
"""Una freccia può stare su un punto, sul centro di massa o su un sensore: «imu:<sorgente>»."""
FRECCE = {
    "v": "velocità",
    "a": "accelerazione",
    "imu": "accelerazione del sensore",
    "F": "forza",
    "inc": "inclinazione",
    "rot": "rotazione",
    "fr": "frenata del piede",
}
"""I tipi di freccia. «a» viene dal movimento del punto nel video, «imu» dal sensore; «F» è la forza
che il terreno fa sull'atleta, dal movimento del centro di massa. «inc» e «rot» sono di un sensore
allineato: di quanto è inclinato rispetto al fermo in piedi e quanto in fretta gira nel piano del video.
Non sono frecce: accese, portano la loro curva sotto il video (e «inc» i gradi accanto alla barretta
che ogni sensore allineato ha sul suo quadratino). «fr» è del sensore di un piede: durante ogni appoggio,
una freccia all'indietro lunga quanto il piede andava ancora in avanti toccando terra."""
DAL_VIDEO = ("v", "a", "F")
"""Le frecce che nascono dal movimento del punto nel video."""
ANGOLI_DEL_SENSORE = ("inc", "rot")
METRI_PER_FRENATA = 0.4
"""Lunghezza della freccia della frenata sul piano calibrato: 40 cm per ogni m/s…"""
PIXEL_PER_FRENATA = 60.0
"""…e senza calibrazione (in pixel del frame codificato)."""
FRENATA_MINIMA = 0.05
"""Sotto questa velocità in avanti all'impatto (m/s) il piede non frena."""
IMPATTO_NEL_GRAFICO_S = 0.015
"""Nel grafico la frenata si colora da così prima dell'impatto fino all'inizio del tratto quieto."""
MEZZO_RESET_NS = 500_000_000
"""«Azzera qui» prende mezzo secondo prima e mezzo dopo il fotogramma."""
MANCANTI_TROPPI = 0.20
"""Oltre questa parte di campioni persi il reset di un sensore è incerto."""
PESO_TOLLERATO = 0.05
"""Da fermo l'accelerometro deve misurare 1 g, entro questo scarto."""
ALL_INDIETRO_GRADI = 15.0
"""Un tronco che in corsa risulta piegato all'indietro più di così: nel fermo l'atleta non era in piedi."""
VIDEO_AL_CONTRARIO = -0.5
"""Sotto questa correlazione fra l'inclinazione del sensore e quella del video, avanti e dietro sembrano
scambiati."""
STATO_ALLINEATO, STATO_INCERTO, STATO_A_MANO, STATO_MANCA = "allineato", "incerto", "a mano", "manca"
SEGMENTI_DEL_VIDEO = {
    ("caviglia", "metatarso"): ("piede", "avanti"),
    ("metatarso", "punta"): ("piede", "avanti"),
    ("caviglia", "tallone"): ("piede", "dietro"),
    ("ginocchio", "caviglia"): ("gamba", "giu"),
    ("anca", "ginocchio"): ("coscia", "giu"),
    ("spalla", "gomito"): ("braccio", "giu"),
    ("gomito", "polso"): ("avambraccio", "giu"),
    ("orecchio", "spalla"): ("collo", "giu"),
    ("vertice", "orecchio"): ("testa", "giu"),
}
"""Il pezzo di corpo fra due punti dello scheletro, e dove punta (dal primo al secondo) quando l'atleta
sta fermo in piedi."""
RIPOSO = {"su": 0.0, "avanti": math.pi / 2, "giu": math.pi, "dietro": -math.pi / 2}
"""L'angolo di un pezzo di corpo a riposo, dall'alto verso l'avanti (rad)."""
SECONDI_DELLA_VELOCITA = 0.05
"""La freccia della velocità è lunga quanto la strada che il punto fa in questo tempo."""
METRI_PER_G = 0.1
"""Lunghezza di una freccia di accelerazione sul piano calibrato: 10 cm per g…"""
PIXEL_PER_G = 30.0
"""…e senza calibrazione, per l'accelerazione di un sensore (in pixel del frame codificato)."""
METRI_PER_PESO_CORPOREO = 0.4
"""Lunghezza di una freccia di forza: 40 cm per una forza pari al peso."""
LUNGHEZZE_FRECCE = (0.25, 4.0)
"""Di quanto si possono accorciare e allungare tutte le frecce insieme."""
CODIFICA_CSV = "utf-8-sig"
"""I CSV esportati: UTF-8 con il segno iniziale (BOM). Senza, Excel su Windows apre il file con la codifica
del sistema e rovina le lettere accentate e i simboli (°, ±, ·). LibreOffice e chi rilegge il file con
`utf-8-sig` non se ne accorgono."""

PREFISSO_LIBERA = "misura: "


@dataclass(frozen=True)
class TipoMisura:
    etichetta: str
    operazione: Operazione
    ruoli: tuple[str, ...]
    """Cosa rappresenta ciascun punto, nell'ordine della ricetta."""
    parametri: tuple[tuple[str, Any], ...] = ()


TIPI_MISURA_LIBERA = (
    TipoMisura("distanza tra due punti", Operazione.DISTANZA, ("primo punto", "secondo punto")),
    TipoMisura(
        "segmento (solo disegno, senza valore)",
        Operazione.DISTANZA,
        ("da", "a"),
        (("solo_disegno", True),),
    ),
    TipoMisura(
        "distanza di un punto da una retta",
        Operazione.DISTANZA_PUNTO_RETTA,
        ("punto", "retta: primo punto", "retta: secondo punto"),
    ),
    TipoMisura("distanza orizzontale (+ in avanti)", Operazione.DISTANZA_IN_AVANTI, ("da", "a")),
    TipoMisura("distanza verticale (+ in alto)", Operazione.DISTANZA_IN_ALTO, ("da", "a")),
    TipoMisura(
        "angolo a tre punti (interno)", Operazione.ANGOLO, ("primo estremo", "vertice", "secondo estremo")
    ),
    TipoMisura(
        "angolo tra due rette (0-180°)",
        Operazione.ANGOLO_TRA_SEGMENTI,
        ("retta 1: da", "retta 1: a", "retta 2: da", "retta 2: a"),
    ),
    TipoMisura(
        "angolo con segno tra due rette (+ verso l'avanti)",
        Operazione.ANGOLO_CON_SEGNO,
        ("retta 1: da", "retta 1: a", "retta 2: da", "retta 2: a"),
    ),
    TipoMisura(
        "inclinazione rispetto alla verticale (+ in avanti)",
        Operazione.INCLINAZIONE,
        ("da (in basso)", "a (in alto)"),
        (("riferimento", "su"),),
    ),
    TipoMisura(
        "angolo con l'orizzontale (+ verso l'alto)",
        Operazione.INCLINAZIONE,
        ("da", "a"),
        (("riferimento", "avanti"),),
    ),
)
"""Misure che il coach può definire su punti qualsiasi: si ricalcolano in ogni frame."""

MISURE_PER_LATO = (
    ("angolo interno ginocchio", Operazione.ANGOLO, ("anca", "ginocchio", "caviglia"), {}),
    ("angolo interno gomito", Operazione.ANGOLO, ("spalla", "gomito", "polso"), {}),
    ("angolo interno caviglia", Operazione.ANGOLO, ("ginocchio", "caviglia", "metatarso"), {}),
    ("flessione anca", Operazione.ANGOLO_CON_SEGNO, ("spalla", "anca", "anca", "ginocchio"), {}),
    ("flessione spalla", Operazione.ANGOLO_CON_SEGNO, ("spalla", "anca", "spalla", "gomito"), {}),
    ("inclinazione busto", Operazione.INCLINAZIONE, ("anca", "spalla"), {"riferimento": "su"}),
    ("inclinazione coscia", Operazione.INCLINAZIONE, ("anca", "ginocchio"), {"riferimento": "giu"}),
    ("inclinazione tibia", Operazione.INCLINAZIONE, ("caviglia", "ginocchio"), {"riferimento": "su"}),
    ("inclinazione braccio", Operazione.INCLINAZIONE, ("spalla", "gomito"), {"riferimento": "giu"}),
    ("inclinazione piede", Operazione.INCLINAZIONE, ("tallone", "punta"), {"riferimento": "avanti"}),
    ("angolo tibia-piede", Operazione.ANGOLO_TRA_SEGMENTI, ("caviglia", "ginocchio", "tallone", "punta"), {}),
    ("inclinazione gamba", Operazione.INCLINAZIONE, ("anca", "caviglia"), {"riferimento": "giu"}),
)
"""Misure concordate nella sessione 02 (§8), per ciascun lato, e le tre aggiunte il 02/12/2026
(`tekna-lab-angoli.md` §6.1): il piede dall'orizzontale, la caviglia come angolo fra tibia e piede (90° =
perpendicolari, come World Athletics e ISB) e la gamba intera dall'anca alla caviglia."""

MISURE_BILATERALI = (
    (
        "separazione cosce",
        Operazione.ANGOLO_TRA_SEGMENTI,
        ("anca dx", "ginocchio dx", "anca sx", "ginocchio sx"),
        {},
    ),
)

MISURE_CON_CENTRO_DI_MASSA = (
    ("piede davanti al centro di massa", Operazione.DISTANZA_IN_AVANTI, (CENTRO_DI_MASSA, "metatarso"), {}),
    (
        "inclinazione del corpo",
        Operazione.INCLINAZIONE,
        ("metatarso", CENTRO_DI_MASSA),
        {"riferimento": "su"},
    ),
)
"""Per ciascun lato, con il centro di massa: quanto il piede è davanti al centro di massa, lungo l'orizzontale
(la distanza di contatto), e l'inclinazione del corpo, la retta dal metatarso al centro di massa dalla
verticale, + con il centro di massa davanti al piede (02/12/2026, `tekna-lab-angoli.md` §6.1). Tutte e due
partono dal metatarso, dove il piede appoggia (scelta dell'utente del 02/12/2026)."""


def convenzione(ricetta: Ricetta) -> str:
    """Come si legge il valore di una misura: l'inclinazione dall'orizzontale ha la sua."""
    if ricetta.operazione is Operazione.INCLINAZIONE and ricetta.parametri.get("riferimento") == "avanti":
        return "rispetto all'orizzontale, + verso l'alto"
    return CONVENZIONI[ricetta.operazione]


CONVENZIONI = {
    Operazione.ANGOLO: "angolo interno, 180° = disteso",
    Operazione.ANGOLO_TRA_SEGMENTI: "angolo tra i segmenti, da 0° a 180°",
    Operazione.ANGOLO_CON_SEGNO: "+ flessione, − estensione, rispetto alla linea del busto",
    Operazione.INCLINAZIONE: "rispetto alla verticale, + in avanti",
    Operazione.DISTANZA_IN_AVANTI: "lungo l'orizzontale, + se il secondo punto è davanti",
    Operazione.DISTANZA_IN_ALTO: "lungo la verticale, + se il secondo punto è più in alto",
    Operazione.DISTANZA: "distanza tra i due punti",
    Operazione.DISTANZA_PUNTO_RETTA: "distanza del punto dalla retta",
}
MISURE_CON_SEGNO = (
    Operazione.ANGOLO_CON_SEGNO,
    Operazione.INCLINAZIONE,
    Operazione.DISTANZA_IN_AVANTI,
    Operazione.DISTANZA_IN_ALTO,
)

ETICHETTE_EVENTI = ("contatto dx", "stacco dx", "contatto sx", "stacco sx")

QUANDO_SI_VEDE = "quando_si_vede"
"""Nella presentazione della sessione: per ogni cosa sul video, quando si vede (`tva_app.quando`). Manca:
sempre."""
FASCIA = "fascia"
"""Nella presentazione della sessione: gli eventi che vanno nella fascia delle immagini chiave del video
esportato, ognuno {"video", "pts", "etichetta"}."""
RIQUADRO_DEGLI_ANGOLI = "riquadro_angoli"
"""La voce della presentazione della sessione con il posto, sul video, del riquadro dei numeri delle misure
accese (`tekna-lab-angoli.md` §6.4)."""
POSTI_DEL_RIQUADRO = {
    "libero": "dove l'atleta non c'è",
    "alto_destra": "in alto a destra",
    "alto_sinistra": "in alto a sinistra",
    "basso_destra": "in basso a destra",
    "basso_sinistra": "in basso a sinistra",
    "spento": "spento",
}
PAGELLA = "pagella"
"""La voce della presentazione della sessione con la pagella della rete, per camera: i fotogrammi di prova
(«prova», i loro pts) e i punti che vi hanno trovato le reti («reti»: per rete, per pts del fotogramma,
punto → x, y, voto). Per pts e non per indice: ritagliando il video gli indici cambiano. Vedi
`tva_core.pagella`."""
POSTO_DI_PARTENZA = "libero"
"""Il programma sceglie l'angolo del video dove il riquadro non copre l'atleta (scelta dell'utente del
15/12/2026, proposta 2): su un portatile con le scritte di Windows al 150% il video è piccolo, e il riquadro
fisso in un angolo finiva sopra l'atleta."""


def _tratti_veri(maschera: np.ndarray) -> list[tuple[int, int]]:
    """I tratti di fotogrammi consecutivi veri: (primo, ultimo)."""
    if not maschera.any():
        return []
    bordi = np.flatnonzero(np.diff(np.concatenate([[0], maschera.astype(np.int8), [0]])))
    return [(int(a), int(b) - 1) for a, b in zip(bordi[::2], bordi[1::2], strict=True)]


def _originale(valori: list, voce: dict) -> tuple[float, float, Provenienza, str | None]:
    """Un punto della rete tenuto da parte nella voce del ritmo: [x, y] il solito con il voto basso (metodo
    in «metodo»), [x, y, 1] il solito che si vede («metodo_visto»), altrimenti [x, y, provenienza, metodo]."""
    if len(valori) == 2:
        return float(valori[0]), float(valori[1]), Provenienza.DEDOTTO, voce.get("metodo")
    if len(valori) == 3:
        return float(valori[0]), float(valori[1]), Provenienza.MISURATO_AUTOMATICO, voce.get("metodo_visto")
    x, y, provenienza, metodo = valori
    return float(x), float(y), Provenienza(provenienza), metodo


def origine_del_campione(provenienza: Provenienza, metodo: str | None) -> str:
    """Chi ha messo il campione: vedi ORIGINE_TUA, ORIGINE_AUTOMATICA, ORIGINE_RETE."""
    metodo = metodo or ""
    if metodo.startswith(METODO_CORPO):
        return ORIGINE_RETE
    if provenienza is Provenienza.MISURATO_AUTOMATICO and not metodo.startswith(METODO_TAP_MARKER):
        return ORIGINE_AUTOMATICA
    return ORIGINE_TUA


@dataclass(frozen=True)
class DatiDelloScheletro:
    """Quello che serve per adattare lo scheletro di una camera, copiato dalla sessione: il motore può
    lavorare in un altro thread. `firma`: da che cosa nasce, per non scrivere uno scheletro vecchio."""

    id_video: str
    osservati: dict[str, Osservato]
    n: int
    fps: float
    appoggi: dict[str, list[tuple[int, int]]]
    firma: str


def dello_scheletro(traccia: object) -> bool:
    """La traccia è dello strato dello scheletro (non un punto della rete o del coach)."""
    return isinstance(traccia, TracciaPunti) and traccia.vocabolario == VOCABOLARIO_SCHELETRO.id


def _unisci_allo_scheletro(
    nome: str, tracciata: TracciaPunti | None, scheletro: TracciaPunti
) -> TracciaPunti:
    """La traccia su cui si misura: i punti del coach e dei suoi algoritmi come sono; lo scheletro negli
    altri fotogrammi; i punti della rete solo dove lo scheletro non c'è (non per il metatarso: quello della
    rete è la punta del mignolo, quello dello scheletro la cerniera)."""
    if tracciata is None:
        return replace(scheletro, nome=nome, vocabolario=VOCABOLARIO_MANUALE.id)
    origini = [
        origine_del_campione(p, m) for p, m in zip(tracciata.provenienze, tracciata.metodi, strict=True)
    ]
    suoi = np.array([o != ORIGINE_RETE for o in origini], dtype=bool)
    rete_fuori = ~suoi & ~np.isin(tracciata.pts, scheletro.pts)
    if tracciata.punto.startswith("metatarso"):
        rete_fuori[:] = False
    tieni = suoi | rete_fuori
    dello_scheletro = ~np.isin(scheletro.pts, tracciata.pts[suoi])
    pts = np.concatenate([tracciata.pts[tieni], scheletro.pts[dello_scheletro]])
    ordine = np.argsort(pts, kind="stable")
    provenienze = [p for p, t in zip(tracciata.provenienze, tieni, strict=True) if t] + [
        p for p, t in zip(scheletro.provenienze, dello_scheletro, strict=True) if t
    ]
    metodi = [m for m, t in zip(tracciata.metodi, tieni, strict=True) if t] + [
        m for m, t in zip(scheletro.metodi, dello_scheletro, strict=True) if t
    ]
    return replace(
        tracciata,
        pts=pts[ordine],
        xy=np.concatenate([tracciata.xy[tieni], scheletro.xy[dello_scheletro]])[ordine],
        provenienze=tuple(provenienze[i] for i in ordine),
        metodi=tuple(metodi[i] for i in ordine),
    )


@dataclass(frozen=True)
class PuntoNelFrame:
    punto: str
    x: float
    y: float
    provenienza: Provenienza
    fisso: bool = False
    tenuto: bool = False
    """Mostrato da un frame precedente per la regola di visibilità: non è un dato di questo frame."""
    origine: str = ORIGINE_TUA
    da_controllare: bool = False
    """Il frame cade in un tratto ancora da controllare che riguarda questo punto."""


@dataclass(frozen=True)
class AppoggioDelPiede:
    """Un appoggio di un piede, in fotogrammi della camera corrente: dal contatto all'ultimo a terra."""

    numero: int
    """Il posto fra tutti gli appoggi dei due piedi, in ordine di tempo, da 0."""
    lato: str
    primo: int
    ultimo: int

    @property
    def fotogrammi(self) -> range:
        return range(self.primo, self.ultimo + 1)

    @property
    def metatarso(self) -> str:
        return f"metatarso {self.lato}"

    @property
    def punta(self) -> str:
        return f"punta {self.lato}"


@dataclass(frozen=True)
class Accanto:
    """In un fotogramma di prova, un punto segnato dal coach e dove l'aveva messo la rete."""

    punto: str
    tuo: tuple[float, float]
    rete: tuple[float, float]
    distanza: float
    """Come nella pagella: in metri sul piano calibrato, oppure in pixel."""


@dataclass(frozen=True)
class DubbioDelCorpo:
    """Un tratto da controllare fra i punti riconosciuti di una camera, e che cosa ne ha detto il coach."""

    numero: int
    """Il posto nell'elenco dei dubbi della camera, da 0."""
    dubbio: Dubbio
    stato: str
    """ "aperto", oppure com'è stato chiuso: "va bene", "scambiato", "nascosto"."""

    @property
    def aperto(self) -> bool:
        return self.stato == STATO_APERTO

    @property
    def coppie(self) -> tuple[str, ...]:
        """I punti senza il lato ("ginocchio"): quelli che si possono scambiare fra destra e sinistra."""
        if self.dubbio.motivo == "scambio":
            return self.dubbio.punti
        return tuple(
            dict.fromkeys(p.rsplit(" ", 1)[0] for p in self.dubbio.punti if p[-3:] in (" dx", " sx"))
        )

    @property
    def nomi(self) -> tuple[str, ...]:
        """I punti con il lato, come nel vocabolario."""
        if self.dubbio.motivo == "scambio":
            return tuple(f"{p} {lato}" for p in self.dubbio.punti for lato in ("sx", "dx"))
        return self.dubbio.punti

    def descrizione(self) -> str:
        d = self.dubbio
        dove = (
            f"nel fotogramma {d.primo + 1}" if d.primo == d.ultimo else f"dal {d.primo + 1} al {d.ultimo + 1}"
        )
        if d.motivo == "scambio":
            verbo = "salta" if len(d.punti) == 1 else "saltano"
            return (
                f"{', '.join(d.punti)}: {dove} {verbo} di {d.ampiezza_px:.0f} pixel e il moto torna regolare "
                "scambiando i lati. Forse destra e sinistra sono scambiate."
            )
        verbo = "salta" if len(d.punti) == 1 else "saltano"
        return f"{', '.join(d.punti)}: {dove} {verbo} di {d.ampiezza_px:.0f} pixel da dove era atteso."


@dataclass(frozen=True)
class RiepilogoCorpo:
    """Com'è andato un riconoscimento del corpo su una camera."""

    guardati: int
    fotogrammi: int
    """Frame guardati, e frame in cui l'atleta è stato trovato."""
    punti: int
    campioni: int
    """Punti del vocabolario scritti in almeno un frame, e campioni scritti in tutto."""
    dubbi: int
    persi: int = 0
    primo_perso: int | None = None
    """In quanti frame l'atleta, già trovato, non si è ritrovato; e il primo di quei frame."""


@dataclass(frozen=True)
class RiepilogoPunto:
    """Un punto in tutto il video, per l'elenco: quanti campioni, di chi, e dove."""

    campioni: int = 0
    tuoi: int = 0
    della_rete: int = 0
    stimati: int = 0
    """Fra quelli della rete: nascosti o con il voto basso."""
    copertura: tuple[tuple[int, int, int], ...] = ()
    """Tratti (primo frame, ultimo frame, tipo): 0 tuo, 1 automatico, 2 della rete, 3 della rete stimato."""


@dataclass(frozen=True)
class CorsiaArto:
    """Un arto nella sua corsia sotto la linea del tempo (tavola AT3): dove lo scheletro è dedotto e dove la
    rete se ne stacca."""

    arto: str
    """ «braccio sx», «gamba dx», «piede sx»."""
    presenti: tuple[int, int]
    """Primo e ultimo fotogramma in cui l'arto c'è."""
    tratti: tuple[tuple[int, int, str], ...]
    """(primo, ultimo, stato): «dedotto», la rete non lo vede e lo scheletro va dal prima al dopo; «lontano»,
    la rete lo vede ma lontano dallo scheletro (LONTANO_DALLO_SCHELETRO)."""


@dataclass(frozen=True, eq=False)
class StrisciaCorpo:
    """I punti del corpo riconosciuti in una camera, per la striscia sulla linea del tempo."""

    tratti: tuple[tuple[int, int, bool], ...]
    """(primo frame, ultimo frame, incerto) dei tratti con punti della rete."""
    dubbi: tuple[tuple[int, int], ...]
    """I tratti ancora da controllare."""
    tuoi: tuple[int, ...]
    """I frame in cui un punto del corpo è segnato dal coach."""
    modello: str
    controllati: int
    """Quanti dubbi sono già chiusi."""


@dataclass(frozen=True)
class MisuraNelFrame:
    nome: str
    valore: float
    unita: str
    provenienza: Provenienza
    punti: tuple[tuple[float, float], ...]
    """Coordinate dei punti usati, nel frame codificato, per disegnare i segmenti."""
    ricetta: Ricetta
    libera: bool = False
    """Definita dal coach: a schermo si disegna con il suo valore."""
    tenuta: bool = False
    """Mostrata da un frame precedente per la regola di visibilità: non è un dato di questo frame."""
    chiave: str = ""
    """Nome visibile completo (le libere con il prefisso "misura: "), per la visibilità."""
    piano: str = "immagine"


@dataclass(frozen=True)
class DisegnoNelFrame:
    disegno: Disegno
    punti: tuple[tuple[float, float], ...]
    """I vertici in questo frame, nel frame codificato: quelli agganciati dove sta il loro punto."""
    valore: ValoreDisegno | None
    """Per i disegni di misura, calcolato da questi vertici."""
    tenuto: bool = False
    """Un vertice segue un punto tenuto da un frame precedente: si disegna sbiadito."""


DISTANZA_IN_FILA_M = 2.0
"""Due camere calibrate che guardano punti della pista più lontani di così sono in fila."""

MISURA_DAL_DISEGNO = {
    TipoDisegno.ANGOLO: "angolo a tre punti (interno)",
    TipoDisegno.DISTANZA: "distanza tra due punti",
}
"""Disegni di misura che, con tutti i vertici sui punti del corpo, diventano una misura libera con la
sua tabella. L'angolo con la verticale resta un disegno: come misura vorrebbe il verso di corsa."""


def formatta_valore(misura: MisuraNelFrame) -> str:
    """Valore con unità: gradi e pixel con un decimale, metri in centimetri."""
    segno = "+" if misura.ricetta.operazione in MISURE_CON_SEGNO else ""
    if misura.unita == "gradi":
        return f"{misura.valore:{segno}.1f}°"
    if misura.unita == "m":
        return f"{misura.valore * 100:{segno}.1f} cm"
    return f"{misura.valore:{segno}.1f} {misura.unita}"


def descrivi_rilevamento(marker: Rilevamento) -> str:
    testo = f"centro del marker «{marker.definizione}» ({marker.tipo})"
    return testo if marker.codice is None else f"{testo}, codice {marker.codice}"


METODO_PROVVISORIO = "allineamento provvisorio: inizio del segnale sul primo frame, da sincronizzare"
INCERTEZZA_PROVVISORIA_NS = 3600 * 10**9
"""Un'ora: l'allineamento provvisorio serve solo a vedere il segnale, non è una sincronizzazione."""
INCERTEZZA_RICEZIONE_NS = 10 * 10**6
"""Ritardo variabile del tempo di ricezione (BLE), dichiarato: da misurare sul dispositivo reale."""
CANALI_VISIBILI_ALL_IMPORT = 3
CANALE_MODULO = Canale("|a|", "accelerazione", "m/s²")
"""Canale calcolato: il modulo dell'accelerazione sui tre assi. Non dipende da come è montato il
sensore (sui piedi delle prove reali l'asse verticale era y, non z): è la curva su cui il rilevamento
degli appoggi cerca il picco d'impatto. Si calcola, non si legge dal file."""
METODO_ZONA_COMUNE = "traiettorie nella zona comune"
METODO_CAMERA_A_MANO = "allineamento a mano: camera fatta scorrere"
METODO_PORTA = "porta"
"""Inizio del metodo delle coppie delle fotocellule: «porta 5 m: camera 1 frame 812»."""
RISOLUZIONE_FOTOCELLULE_NS = 1_000_000
"""I tempi delle fotocellule sono al millesimo."""
DOPO_L_ARRIVO_S = 1.0
"""Il tempo delle fotocellule si mostra sul video dal via fino a un secondo dopo l'ultima porta."""
METODO_A_MANO = "allineamento a mano: traccia fatta scorrere sul video"
METODO_APPOGGIO_IMU = "IMU"
"""Inizio del metodo degli eventi aggiunti dagli IMU: non contano come eventi segnati a mano."""
ACCOPPIAMENTO_EVENTI_S = 0.1
ACCOPPIAMENTO_BACINO_S = 0.015
PASSO_MASSIMO_S = 0.4
CONFLITTO_BACINO_S = 0.15
"""Due contatti del bacino più vicini di così sono passi consecutivi (destro e sinistro)."""
"""Un contatto del bacino e uno segnato sul video sono lo stesso se distano meno di così (dopo lo
spostamento comune): sulla prova del 9 ottobre, a 200 Hz, cadevano entro 4 ms."""
"""Un appoggio dell'IMU e un evento segnato a mano sono lo stesso se distano meno di così."""
ASSI_SENSORE = ("+x", "-x", "+y", "-y", "+z", "-z")
G_STANDARD = 9.80665
METODO_VETTORE_IMU = (
    "accelerazione del sensore senza gravità, ruotata con rollio e beccheggio del suo filtro: avanti lungo "
    "l'asse dichiarato, su lungo la verticale"
)
METODO_STESSO_OROLOGIO = (
    "stesso orologio della camera (Tekna-Cam Lab): tempo di ricezione, ritardo del Bluetooth non corretto"
)
METODO_PASSAGGIO = "passaggio da un'altra camera"
METODO_RITARDO_CALIBRATO = "stesso orologio della camera (Tekna-Cam Lab), meno il ritardo calibrato nell'app"
INCERTEZZA_RITARDO_CALIBRATO_NS = 30_000_000
"""Quanto può sbagliare il ritardo calibrato battendo il sensore, oltre alla dispersione dei colpi: la
calibrazione si fa prima della prova, e la coda del Bluetooth non è sempre la stessa. Nelle calibrazioni
sugli arrivi (prima del 15 ottobre 2026) la parte degli arrivi (arrivo meno orologio ricostruito) si prende
in mediana su tutta la prova; da allora l'app misura i colpi anche sull'orologio ricostruito."""
METODO_VIA_LAB = "via dall'app (Tekna-Cam Lab): istante in cui il suono esce (AudioTrack)"
AVVISO_RITARDO_CALIBRATO = (
    "IMU allineati con il ritardo calibrato nell'app ({ritardi}), sull'orologio ricostruito: "
    "±{incertezza:.0f} ms circa. Verificalo con un appoggio (Eventi → Appoggi dagli IMU… → Allinea)"
)
AVVISO_RITARDO_LAB = (
    "gli IMU arrivano via Bluetooth fino a 0,2 s dopo il video, ognuno con il suo ritardo: allinea ogni "
    "piede segnando contatto e stacco di un appoggio (Eventi → Appoggi dagli IMU… → Allinea)"
)
RAGGIO_PASSAGGIO_M = 0.25
"""Entro quanto cercare il marker attorno al punto riportato da un'altra camera: un arto a 20-30 cm
dal piano calibrato, visto ai bordi di due camere, si sposta di 10-20 cm (parallasse)."""
MARGINE_PASSAGGIO = 0.03
"""Il punto si riprende solo dove è dentro l'immagine per almeno il 3 % dai bordi."""
CANDIDATI_PASSAGGIO = 12
DISACCORDO_S = 0.1
"""Due camere che segnano la stessa etichetta a meno di 0,1 s parlano dello stesso evento: se non
coincidono entro un periodo e mezzo, una delle due sbaglia. Contatti e stacchi dello stesso piede
si ripetono ogni 0,4 s o più."""
VOCI_TRAIETTORIA = ("x di ", "altezza di ", "velocità orizzontale di ")
"""Serie unite ricavate dalla traiettoria di un punto su tutte le camere."""
SEMIFINESTRA_VELOCITA_S = 0.05


@dataclass(frozen=True)
class FaseAppoggio:
    """Un appoggio nel tempo della sessione: dagli eventi segnati o proposto dall'IMU di un piede."""

    lato: str
    inizio_s: float
    fine_s: float
    fonte: str
    """"eventi" o "imu"."""
    incerto: bool = False


@dataclass(frozen=True)
class FaseNelTempo:
    """In che fase è l'atleta in un istante: appoggio (con il lato) o volo, da quanto e per quanto."""

    tipo: str
    lato: str | None
    trascorso_s: float
    durata_s: float
    fonte: str


@dataclass(frozen=True)
class AppoggioProposto:
    """Un appoggio trovato nell'IMU di un piede, sul tempo della sessione e sui frame della camera."""

    lato: str
    contatto_s: float
    stacco_s: float | None
    frame_contatto: int | None
    """Il primo frame con il piede a terra (la convenzione degli eventi), se è nel video."""
    frame_stacco: int | None
    picco_g: float | None
    incerto: str
    scarto_contatto_ms: float | None
    """IMU meno evento segnato a mano (il più vicino entro 0,1 s), se c'è."""
    scarto_stacco_ms: float | None
    quieto: bool = False
    """Trovato dal tratto quieto del sensore allineato (`tva_core.appoggi_quieti`), non dai picchi."""
    stimato: bool = False
    """Non misurato per intero: messo dove cadono gli altri appoggi della corsa."""
    frenata: float | None = None
    """La velocità in avanti che il piede aveva ancora all'impatto (m/s): più è alta, più frena."""
    decelerazione_g: float | None = None
    inizio_quieto_s: float | None = None
    durata_sensore_ms: float | None = None
    """La durata vista dal sensore, senza la correzione della taratura."""
    contatto_locale_ms: int | None = None
    """Il contatto sull'orologio del sensore: distingue gli appoggi nella taratura."""


@dataclass(frozen=True)
class VettoreImu:
    """L'accelerazione di un IMU nel frame, disegnata sul punto del video dove si vede il sensore."""

    id_sorgente: str
    x: float
    y: float
    """Il punto del sensore nel frame codificato (pixel)."""
    avanti: float
    su: float
    """Accelerazione senza gravità nel piano verticale di corsa (m/s²): avanti e in alto."""
    scarto_ms: float
    """Distanza tra il frame e il campione mostrato."""


@dataclass(frozen=True)
class SensoreSulCorpo:
    """Un IMU e dove sta sull'atleta, nel video."""

    id_sorgente: str
    nome: str
    """Come lo chiama la registrazione ("piede dx"), o il nome della sorgente."""
    ancora: Ancora | None
    """Il segmento del corpo a cui è legato…"""
    punto: str | None
    """…oppure il punto che lo rappresenta (un marker sul sensore, da toccare o seguire)."""
    proposto: bool
    """La posizione è quella solita per il suo nome: nessuno l'ha ancora messa con un clic."""
    avanti: str
    """L'asse del sensore che, montato, punta nel verso di corsa."""

    @property
    def messo(self) -> bool:
        return self.ancora is not None or self.punto is not None

    @property
    def chi(self) -> str:
        return f"{PREFISSO_IMU}{self.id_sorgente}"

    def dove(self) -> str:
        if self.punto is not None:
            return f"sul punto «{self.punto}»"
        if self.ancora is None:
            return "non è ancora sul video"
        return self.ancora.descrizione() + (" (proposto)" if self.proposto else "")


@dataclass(frozen=True)
class AllineamentoDelSensore:
    """Come sta il reset di un sensore: se è allineato, da che cosa, e che cosa non torna."""

    id_sorgente: str
    stato: str
    """`STATO_ALLINEATO`, `STATO_INCERTO`, `STATO_A_MANO` (l'asse in avanti l'ha scelto il coach) o
    `STATO_MANCA` (niente reset: vale il modo di prima, con l'asse dichiarato)."""
    allineamento: Allineamento | None
    fermo_s: tuple[float, float] | None
    """Il suo fermo, in secondi dal primo frame della camera corrente; None se lì non sta fermo."""
    scelto: bool
    """Il fermo l'ha dato il coach con «Azzera qui»."""
    motivi: tuple[str, ...]
    """Che cosa non torna, in parole."""
    descrizione: str
    """ "fermo in piedi da 1.6 a 2.6 s · il lato dal primo piegamento (96%) · in alto l'asse +z…"."""

    @property
    def fermo(self) -> bool:
        return self.fermo_s is not None


@dataclass(frozen=True)
class InclinazioneDelSensore:
    """Un sensore allineato in un frame: di quanto è girato rispetto al fermo in piedi."""

    in_avanti: float
    """Gradi: positivi piegandosi in avanti (il tronco che si china, il tallone che sale)."""
    di_lato: float
    """Gradi: positivi verso la destra dell'atleta."""
    rotazione: float
    """Quanto in fretta gira attorno all'asse di lato, cioè nel piano di una camera di fianco (°/s)."""
    dal_video: float | None
    """L'inclinazione in avanti dello stesso pezzo di corpo dai punti del video, se nel frame ci sono."""
    segmento: str | None
    """Il pezzo di corpo a cui si confronta: "tronco", "piede dx"."""


@dataclass(frozen=True)
class Barretta:
    """L'inclinazione di un sensore da disegnare sul video: una barretta sul suo quadratino, girata
    come il sensore. Se il reset è buono resta parallela al pezzo di corpo."""

    chi: str
    x: float
    y: float
    """Dove sta il sensore, nel frame codificato (pixel)."""
    dx: float
    dy: float
    """Da che parte punta (versore, nel frame codificato)."""
    gradi: float
    incerta: bool
    testo: str


@dataclass(frozen=True)
class MotoDelPunto:
    """Il movimento di un punto in una camera: dove sta nei suoi frame e come si muove."""

    frame: np.ndarray
    xy: np.ndarray
    """Per ogni frame, la posizione nel frame codificato (pixel): da lì partono le frecce."""
    moto: Moto
    """Posizione lisciata, velocità e accelerazione: in metri sul piano di moto (x in avanti, y in
    alto) se il piano è calibrato, altrimenti in pixel del frame codificato."""
    in_metri: bool
    metri: np.ndarray | None = None
    """Per ogni frame, la posizione in metri sul piano della corsa, non lisciata (con la prospettiva
    corretta); None se il piano non è calibrato."""


@dataclass(frozen=True)
class Freccia:
    """Una freccia da disegnare sul video: dall'origine alla punta, nel frame codificato."""

    chi: str
    tipo: str
    x: float
    y: float
    punta_x: float
    punta_y: float
    valore: float | None
    """Il modulo, nella sua unità; None senza il piano calibrato (la freccia c'è, il numero no)."""
    unita: str
    testo: str


@dataclass(frozen=True)
class CurvaVettore:
    tipo: str
    nome: str
    tempi_s: np.ndarray
    """Secondi dal primo frame della camera."""
    valori: np.ndarray


@dataclass(frozen=True)
class CorsiaVettori:
    """Una corsia dei grafici: il modulo di una grandezza di un punto nel tempo, dal video e, dove
    c'è, dal sensore."""

    titolo: str
    unita: str
    curve: tuple[CurvaVettore, ...]
    con_segno: bool = False
    """I valori vanno sopra e sotto lo zero (un'inclinazione), non da zero in su (un modulo)."""
    fermo_s: tuple[float, float] | None = None
    """Il fermo in piedi, da segnare sulla corsia: lì l'inclinazione vale zero."""
    aree: tuple[tuple[float, float, str], ...] = ()
    """Tratti da colorare fra la prima curva e lo zero, dove sta sotto, con una scritta: la frenata
    del piede in ogni impatto (da, a, testo)."""
    lato: str | None = None
    """Il piede di cui mostrare gli appoggi sullo sfondo; None: tutti e due."""
    segni: tuple[tuple[float, float, str, str], ...] = ()
    """Pallini sulle curve, con una scritta accanto: istante, valore, testo e tipo della curva (il
    massimo di un muscolo a ogni ciclo del passo)."""
    velata: bool = False
    """Curve sbiadite: vengono da un calcolo che non vale più, da rifare."""


def testo_frenata(frenata: float) -> str:
    """ "frena 0.6 m/s", oppure "non frena" se all'impatto il piede non andava più in avanti."""
    return f"frena {frenata:.1f} m/s" if frenata >= FRENATA_MINIMA else "non frena"


def testo_inclinazione(gradi: float) -> str:
    """ "27° in avanti", "12° indietro", "0°"."""
    if round(abs(gradi)) == 0:
        return "0°"
    return f"{abs(gradi):.0f}° {'in avanti' if gradi >= 0 else 'indietro'}"


@dataclass(frozen=True)
class PortaFotocellula:
    """Il via o una porta delle fotocellule, con dove cade nel video secondo la sincronizzazione."""

    nome: str
    """«via» oppure la distanza, «5 m»."""
    distanza_m: float
    tempo_s: float
    """Dal via, sull'orologio delle fotocellule."""
    parziale_s: float | None
    velocita: float | None
    """Velocità media del tratto che finisce qui (m/s)."""
    secondi: float
    """Tempo della sessione, con la sincronizzazione attuale."""
    frame: int | None
    """Il primo frame della camera corrente al passaggio o dopo, se è nel video."""
    scarto_ms: float | None
    """Se la porta è agganciata a un frame: il frame meno la porta, dopo la sincronizzazione (ms)."""


@dataclass(frozen=True)
class LetturaFotocellule:
    """Sul video: il tempo delle fotocellule dal via e la porta passata in questo frame, se c'è."""

    tempo_s: float
    porta: PortaFotocellula | None
    sincronizzata: bool


@dataclass(frozen=True)
class TracciaFotocellule:
    """Le fotocellule sulla linea del tempo: il via e le porte nel tempo della sessione."""

    id_sorgente: str
    porte: tuple[tuple[float, str], ...]
    sincronizzata: bool


@dataclass(frozen=True)
class TracciaCamera:
    """Una camera sulla linea del tempo: il suo tratto nel tempo della sessione."""

    id_video: str
    nome: str
    inizio_s: float
    fine_s: float
    sincronizzata: bool
    riferimento: bool
    eventi: tuple[tuple[float, str], ...]
    """(secondi della sessione, etichetta) degli eventi segnati in questa camera."""


@dataclass(frozen=True)
class TracciaIntera:
    """Una registrazione per intero sull'orologio della sessione (ns master), con la parte su cui si
    lavora: per il pannello «Ritaglia»."""

    id: str
    tipo: str
    """"camera" o "sensore"."""
    nome: str
    inizio_ns: int
    fine_ns: int
    tenuta_ns: tuple[int, int]

    @property
    def ritagliata(self) -> bool:
        return self.tenuta_ns != (self.inizio_ns, self.fine_ns)


@dataclass(frozen=True)
class EventoUnito:
    """Un evento nel tempo della sessione, da qualunque camera sincronizzata sia stato segnato."""

    t_s: float
    """Tempo del frame dell'evento (s della sessione)."""
    istante_s: float
    """Stima dell'istante vero: metà tra il frame prima e il frame dell'evento."""
    etichetta: str
    video: str
    indice: int
    periodo_s: float
    anche: tuple[str, ...] = ()
    """Altre camere che hanno segnato lo stesso evento nella zona comune."""
    disaccordo: tuple[tuple[str, int, float], ...] = ()
    """Lo stesso evento segnato da altre camere in un frame che non coincide: camera, frame e
    differenza (s). Vale intanto quello della camera più veloce; il coach deve correggere."""
    altrove: tuple[tuple[str, int], ...] = ()
    """Camera e frame di tutti gli altri segni diventati questo evento, d'accordo o no."""


@dataclass(frozen=True)
class PassoCorsa:
    """Un appoggio con i suoi tempi e, se si possono ricavare, lunghezza, frequenza e forze."""

    numero: int
    lato: str
    video: str
    frame: int
    t_contatto_s: float
    contatto_s: float
    volo_s: float | None
    """Dallo stacco al contatto successivo, di un piede qualsiasi."""
    x_contatto_m: float | None
    """Dove appoggia il piede, in metri dalla partenza."""
    lunghezza_m: float | None
    """Dal contatto del passo prima."""
    frequenza_hz: float | None
    velocita_m_s: float | None
    """Lunghezza per frequenza: velocità media del passo."""
    forza: Appoggio | None = None


@dataclass(frozen=True)
class CampioneUnito:
    """Un campione di una traiettoria unita da più camere, nel tempo della sessione e in metri."""

    t_s: float
    """Secondi dal primo frame della camera di riferimento, sull'orologio master."""
    x: float
    y: float
    video: str
    provenienza: Provenienza
    preferito: bool
    """Nella zona comune vale il campione della camera che vede il punto più al centro."""


PUNTI, TEMPI = "punti", "tempi"
VOCI_RIPRESA = ("altezza_m", "distanza_m", "allineata_su", "nota")
"""Com'è stata fatta la ripresa di una camera, detto dal coach: altezza della camera e distanza
dall'atleta in metri, su che cosa è allineata, una nota."""
"""Da che cosa dipende un calcolo tenuto in memoria: dai punti toccati e seguiti (centro di massa,
misure) o dai tempi (eventi, segnali, sincronizzazioni: appoggi, fasi, cronometri). Una modifica che
tocca solo gli uni lascia in memoria i calcoli degli altri: segnare un punto non rifà gli appoggi
dagli IMU, segnare un evento non rifà le misure. Disegni, montaggio e visibilità non rifanno nulla."""

PUNTI_DEL_PIEDE = ("metatarso", "punta", "tallone", "caviglia")
"""Da dove parte la freccia della forza, nell'ordine: il punto d'appoggio vero non si conosce."""


class Analisi:
    def __init__(self, sessione: Sessione, id_video: str, percorso_sessione: Path | None = None):
        self.revisione = 0
        """Cresce a ogni modifica della sessione, qualunque sia."""
        self._revisioni = {PUNTI: 0, TEMPI: 0}
        """Crescono solo con le modifiche che toccano i punti, o i tempi: dicono quali calcoli rifare."""
        self._memoria: dict[tuple, object] = {}
        """Calcoli ripetuti a ogni disegno (fasi, appoggi dagli IMU, misure), validi finché non cambia
        quello da cui dipendono."""
        self._per_oggetti: dict[tuple, tuple[tuple, object]] = {}
        """Centro di massa e misure: validi finché le tracce e le ricette da cui nascono sono le stesse."""
        self._ancore: dict[Ancora, Ancora] = {}
        """Le ancore dei sensori, una sola per ogni posto: i calcoli in memoria le riconoscono."""
        self._modificata = False
        self.al_cambio: Callable[[], None] | None = None
        """Chiamata a ogni modifica: la finestra ne tiene traccia per annullare."""
        self.cartella_atleti: Path | None = None
        """Cartella dell'anagrafica; None: quella dell'utente."""
        self.scheletro: RispostaModello | None = None
        self.scena3d: ScenaModello | None = None
        """Il modello nello spazio, per la vista 3D: va con `scheletro`, in un file suo accanto alla
        sessione."""
        """Scheletro e muscoli dell'atleta nel tempo, calcolati dal motore (`tva_app.modello`), se ci
        sono. Non fanno parte della sessione: stanno in un file accanto al suo."""
        self.cartella_taratura: Path | None = None
        """Cartella della taratura degli appoggi; None: quella dell'utente."""
        self._taratura: Taratura | None = None
        self.cartella_scene: Path | None = None
        """Cartella delle scene ricordate per «Come l'ultima volta»; None: quella dell'utente."""
        self._scene: SceneRicordate | None = None
        self._atleta: tuple[str, Atleta | None] | None = None
        self._forze: tuple[tuple[int, int], Forze | str] | None = None
        self._unioni: dict[str, tuple] = {}
        self.sessione = sessione
        self.id_video = id_video
        self.percorso_sessione = percorso_sessione
        self.madre = RiferimentoTraccia(id_video, "video")
        self.vocabolario = VOCABOLARIO_MANUALE
        self.indice = 0
        self.punto_corrente = self.vocabolario.punti[0]
        self.modificata = False
        self.avvisi_video: dict[str, tuple[Avviso, ...]] = {}
        self.evento_comune: tuple[str, int] | None = None
        """Camera e frame dell'evento comune segnato, per agganciare un'altra camera."""
        self._impronte: dict[int, tuple[TracciaPunti, str]] = {}
        """L'impronta di ogni traccia già guardata (con la traccia, così il suo id non si ricicla)."""
        self._non_riusciti: dict[str, str] = {}
        """Per camera, la firma con cui lo scheletro non si è potuto adattare: non si riprova con quella."""
        self._pagella_cieca: tuple | None = None
        if self._rimetti_la_rete_di_prima():
            self._cambiata(PUNTI)

    @property
    def avvisi(self) -> tuple[Avviso, ...]:
        """Avvisi dell'import del video corrente."""
        return self.avvisi_video.get(self.id_video, ())

    @avvisi.setter
    def avvisi(self, avvisi: tuple[Avviso, ...]) -> None:
        self.avvisi_video[self.id_video] = tuple(avvisi)

    @property
    def modificata(self) -> bool:
        return self._modificata

    @modificata.setter
    def modificata(self, valore: bool) -> None:
        if valore:
            self._cambiata(PUNTI, TEMPI)  # non si sa che cosa: si rifà tutto
        else:
            self._modificata = False

    def _cambiata(self, *domini: str) -> None:
        """La sessione è cambiata. `domini`: che cosa è cambiato (PUNTI, TEMPI); nessuno se cambia solo
        come si presenta (disegni, montaggio, visibilità), e allora i calcoli in memoria restano."""
        self._modificata = True
        self.revisione += 1
        for dominio in domini:
            self._revisioni[dominio] += 1
        if self.al_cambio is not None:
            self.al_cambio()

    @property
    def revisione_dei_tempi(self) -> int:
        """Cresce quando cambiano eventi, segnali o sincronizzazioni: non quando si segna un punto."""
        return self._revisioni[TEMPI]

    @property
    def revisione_dei_dati(self) -> tuple[int, int]:
        """Cambia quando cambiano i punti o i tempi: non con i disegni, il montaggio, la visibilità."""
        return self._revisioni[PUNTI], self._revisioni[TEMPI]

    def ripristina(
        self,
        dati: dict[str, Any],
        sorgenti: dict[str, Sorgente],
        derivate: Iterable[TracciaDerivata] | None = None,
    ) -> None:
        """Torna a uno stato della sessione (annulla e ripeti). Le sorgenti sono quelle di quel momento,
        già lette: non si riapre nessun file. Così le tracce di punti ed eventi, se sono date."""
        self.sessione = sessione_da_dict(dati, sorgenti, derivate)
        video = self.video_della_sessione
        if self.id_video not in video:
            self.id_video = self.sessione.riferimento if self.sessione.riferimento in video else video[0]
            self.madre = RiferimentoTraccia(self.id_video, "video")
        self.indice = min(self.indice, self.n_frame - 1)
        if self.punto_corrente not in self.tutti_i_punti:
            self.punto_corrente = self.tutti_i_punti[0]
        self._atleta = self._forze = None
        self._memoria, self._per_oggetti = {}, {}
        self.modificata = True

    # ----------------------------------------------------------------------- apertura

    @classmethod
    def da_video(cls, percorso: Path, **opzioni) -> Analisi:
        risultato = importa_video(Path(percorso), **opzioni)
        sorgente = risultato.sorgente
        sessione = Sessione(id=Path(percorso).stem)
        sessione.aggiungi_sorgente(sorgente)
        sessione.imposta_riferimento(sorgente.id)
        sessione.vocabolari[VOCABOLARIO_MANUALE.id] = VOCABOLARIO_MANUALE
        analisi = cls(sessione, sorgente.id)
        analisi.scegli_modello(DEMPSTER_WINTER.id)
        analisi.avvisi = risultato.avvisi
        analisi.modificata = True
        return analisi

    @classmethod
    def da_file_sessione(cls, percorso: Path, **opzioni) -> Analisi:
        aperta = apri_sessione(Path(percorso), **opzioni)
        sessione = aperta.sessione
        video = [s.id for s in sessione.sorgenti.values() if s.tipo == "video"]
        if not video:
            raise ValueError("la sessione non contiene video")
        id_video = sessione.riferimento if sessione.riferimento in video else video[0]
        salvato = sessione.vocabolari.get(VOCABOLARIO_MANUALE.id)
        if salvato is None or estende(VOCABOLARIO_MANUALE, salvato):
            sessione.vocabolari[VOCABOLARIO_MANUALE.id] = (
                VOCABOLARIO_MANUALE  # punti aggiunti, stessi significati
            )
        analisi = cls(sessione, id_video, Path(percorso))
        # Le misure standard aggiunte dopo che la sessione è stata salvata: si calcolano anche per lei, per
        # ogni camera, prima che qualcosa le metta in memoria (anteprime, esportazioni, cambi di camera).
        for camera in analisi.video_della_sessione:
            with analisi.in_camera(camera, 0):
                analisi._aggiungi_misure_possibili()
        accanto = accanto_alla_sessione(Path(percorso))
        if accanto.is_file():
            # Un file rovinato o di un'altra versione non ferma l'apertura: il modello si ricalcola.
            with suppress(ErroreScambio, OSError, KeyError, ValueError):
                analisi.scheletro = RispostaModello.leggi(accanto)
        scena = accanto_alla_sessione(Path(percorso), "scena")
        if analisi.scheletro is not None and scena.is_file():
            with suppress(ErroreScambio, OSError, KeyError, ValueError):
                letta = ScenaModello.leggi(scena)
                if letta.impronta == analisi.scheletro.impronta:  # una scena di un altro calcolo non vale
                    analisi.scena3d = letta
        return analisi

    def salva(self, percorso: Path | None = None) -> Path:
        destinazione = Path(percorso or self.percorso_sessione or "")
        if not destinazione.name:
            raise ValueError("serve un percorso per salvare la sessione")
        salva_sessione(self.sessione, destinazione)
        self.percorso_sessione, self.modificata = destinazione, False
        if self.scheletro is not None:
            with suppress(OSError):  # se non si può scrivere, la sessione è salva lo stesso
                self.scheletro.scrivi(accanto_alla_sessione(destinazione))
                if self.scena3d is not None:
                    self.scena3d.scrivi(accanto_alla_sessione(destinazione, "scena"))
        with suppress(OSError):  # se la taratura non si può scrivere, la sessione è salva lo stesso
            self.aggiorna_taratura()
        with suppress(OSError):  # lo stesso per i numeri della scena, per «Come l'ultima volta»
            self.ricorda_la_scena()
        return destinazione

    # ----------------------------------------------------------------------- tipo di analisi

    @property
    def tipo_analisi(self) -> str:
        """La chiave del tipo di analisi della sessione (vedi `tva_core.tipi`)."""
        return self.sessione.tipo_analisi

    def imposta_tipo_analisi(self, chiave: str) -> None:
        """Cambia il tipo. I conti dei punti si rifanno: in alcuni tipi la prospettiva non si corregge."""
        if chiave != self.sessione.tipo_analisi:
            self.sessione.tipo_analisi = chiave
            self._cambiata(PUNTI)

    # ----------------------------------------------------------------------- com'è fatta la ripresa

    def ripresa(self, id_video: str | None = None) -> dict[str, float | str]:
        """Com'è stata fatta la ripresa di una camera (quella corrente): solo le voci che il coach ha
        detto (vedi VOCI_RIPRESA). Servono a confrontare le prove fra loro; distanza e altezza, se non c'è
        un modo migliore, dicono anche dov'è la camera per correggere la prospettiva."""
        return dict(self.sessione.impostazioni.get("ripresa", {}).get(id_video or self.id_video, {}))

    def imposta_ripresa(self, voce: str, valore: float | str | None, id_video: str | None = None) -> None:
        """Dice una voce della ripresa; zero, un testo vuoto o None la tolgono."""
        if voce not in VOCI_RIPRESA:
            raise ValueError(f"«{voce}» non è una voce della ripresa")
        if voce.endswith("_m"):
            pulito = round(max(float(valore or 0.0), 0.0), 2) or None
        else:
            pulito = str(valore or "").strip() or None
        id_video = id_video or self.id_video
        voci = self.ripresa(id_video)
        if voci.get(voce) == pulito:
            return
        if pulito is None:
            del voci[voce]
        else:
            voci[voce] = pulito
        tutte = {**self.sessione.impostazioni.get("ripresa", {}), id_video: voci}
        self.sessione.impostazioni["ripresa"] = {camera: v for camera, v in tutte.items() if v}
        if not self.sessione.impostazioni["ripresa"]:
            del self.sessione.impostazioni["ripresa"]  # niente di detto: nel file non resta la voce vuota
        self._cambiata(*((PUNTI,) if voce in ("distanza_m", "altezza_m") else ()))  # la prospettiva

    # ----------------------------------------------------------------------- la scena dell'ultima volta

    @property
    def scene_ricordate(self) -> SceneRicordate:
        """Le scene ricordate per «Come l'ultima volta», lette dalla cartella dati dell'utente la prima
        volta che servono."""
        if self._scene is None:
            self._scene = leggi_scene(self.cartella_scene)
        return self._scene

    def ricorda_la_scena(self, adesso: datetime | None = None) -> bool:
        """Mette da parte i numeri detti della scena (distanze, dimensioni, gara: mai i clic), per il
        tipo di analisi e per l'atleta della sessione, nella cartella dati dell'utente. Si chiama a ogni
        salvataggio. Se di numeri non ce ne sono, o sono quelli già ricordati, non scrive niente: vero
        se ha scritto."""
        tipo = tipo_di_analisi(self.tipo_analisi)
        if tipo is None:
            return False
        detti = numeri_della_scena(self.sessione.impostazioni.get(SCENA, {}))
        numeri = riprendi_la_scena({}, detti, tipo)  # solo quello che è degli oggetti di questo tipo
        if not numeri:
            return False
        quando = (adesso or datetime.now()).isoformat(timespec="seconds")
        scene = leggi_scene(self.cartella_scene)  # com'è adesso su disco: altre prove aperte
        nuove = scene.con(ScenaRicordata(tipo.chiave, self.sessione.atleta, quando, numeri))
        if nuove is not scene:
            salva_scene(nuove, self.cartella_scene)
        self._scene = nuove
        return nuove is not scene

    # ----------------------------------------------------------------------- video e tempo

    @property
    def sorgente(self):
        return self.sessione.sorgenti[self.id_video]

    @property
    def video(self) -> TracciaVideo:
        return self.sessione.traccia(self.madre)

    @property
    def n_frame(self) -> int:
        return len(self.video)

    def vai(self, indice: int) -> int:
        self.indice = int(np.clip(indice, 0, self.n_frame - 1))
        return self.indice

    def sposta(self, frame: int) -> int:
        return self.vai(self.indice + frame)

    def tempo_ms(self, indice: int | None = None) -> float:
        """Tempo dal primo frame, letto dal PTS."""
        tempi = self.video.tempi_ns
        return float(tempi[self.indice if indice is None else indice] - tempi[0]) / 1e6

    @property
    def pts_corrente(self) -> int:
        return int(self.video.pts[self.indice])

    # ----------------------------------------------------------------------- punti

    def nome_traccia(self, punto: str) -> str:
        # Il vocabolario fa parte del nome: "punta" del v0 non è la "punta" del v1.
        if punto == CENTRO_DI_MASSA:
            return self.nome_centro_di_massa
        return f"{self.id_video}:{self.vocabolario_di(punto).id}:{punto}"

    # ----------------------------------------------------------------------- punti liberi

    @property
    def vocabolario_liberi(self) -> Vocabolario:
        return self.sessione.vocabolari.get(ID_PUNTI_LIBERI) or Vocabolario(
            ID_PUNTI_LIBERI, "Punti liberi", "punti definiti dal coach in questa sessione", ()
        )

    @property
    def tutti_i_punti(self) -> tuple[str, ...]:
        return self.vocabolario.punti + self.vocabolario_liberi.punti

    def vocabolario_di(self, punto: str) -> Vocabolario:
        return self.vocabolario_liberi if punto in self.vocabolario_liberi.punti else self.vocabolario

    def aggiungi_punto_libero(self, nome: str, *, fisso: bool, descrizione: str = "") -> None:
        """Un punto fuori dal vocabolario anatomico: una linea in pista, un blocco, un cono."""
        nome = nome.strip()
        if not nome or nome == CENTRO_DI_MASSA or nome in self.tutti_i_punti:
            raise ValueError(f"nome non valido o già usato: {nome!r}")
        liberi = self.vocabolario_liberi
        self.sessione.vocabolari[ID_PUNTI_LIBERI] = replace(
            liberi,
            punti=(*liberi.punti, nome),
            guida={
                **liberi.guida,
                nome: descrizione or ("punto fisso nella scena" if fisso else "punto mobile"),
            },
            fissi=(*liberi.fissi, nome) if fisso else liberi.fissi,
        )
        self.modificata = True

    def nome_misura(self, misura: str) -> str:
        return f"{self.id_video}:{misura}"

    def traccia_punti(self, punto: str) -> TracciaPunti | None:
        traccia = self.sessione.derivate.get(self.nome_traccia(punto))
        return traccia if isinstance(traccia, TracciaPunti) else None

    def tocca(self, x: float, y: float, *, nascosto: bool = False, marker: Rilevamento | None = None) -> None:
        """Tap del coach: il punto corrente, in questo frame, nelle coordinate del frame codificato.

        Un punto nascosto è stimato senza vederlo: è *Dedotto* (§6 della sessione 01). Un tap
        agganciato a un marker prende il centro rilevato: è *Misurato-automatico*, ma resta un tap
        del coach (fa da confine all'inseguimento e non viene sovrascritto).
        """
        punto = self.punto_corrente
        traccia = self.traccia_punti(punto) or self._traccia_vuota(punto)
        if nascosto:
            provenienza, metodo = Provenienza.DEDOTTO, METODO_NASCOSTO
        elif marker is not None:
            (x, y), provenienza = marker.xy, Provenienza.MISURATO_AUTOMATICO
            metodo = f"{METODO_TAP_MARKER}: {descrivi_rilevamento(marker)}"
        else:
            provenienza, metodo = Provenienza.MISURATO_MANUALE, METODO_TAP
        aggiornata = traccia.con_campione(self.pts_corrente, x, y, provenienza, metodo)
        self.sessione.imposta_derivata(aggiornata)
        self._aggiungi_misure_possibili()
        self._cambiata(PUNTI)

    def _traccia_vuota(self, punto: str) -> TracciaPunti:
        vocabolario = self.vocabolario_di(punto)
        return TracciaPunti.vuota(
            self.nome_traccia(punto), self.madre, vocabolario.id, punto, fisso=punto in vocabolario.fissi
        )

    def cancella(self, punto: str | None = None) -> bool:
        traccia = self.traccia_punti(punto or self.punto_corrente)
        if (
            traccia is None
            or not len(traccia)
            or (not traccia.fisso and self.pts_corrente not in traccia.pts)
        ):
            return False
        if traccia.fisso:  # un punto fisso si toglie da qualunque frame
            self.sessione.imposta_derivata(traccia.senza_campione(int(traccia.pts[0])))
            self._cambiata(PUNTI)
            return True
        self.sessione.imposta_derivata(traccia.senza_campione(self.pts_corrente))
        self._cambiata(PUNTI)
        return True

    # ----------------------------------------------------------------------- inseguimento

    def seme_inseguimento(self) -> tuple[float, float]:
        """La posizione del punto corrente in questo frame, da cui parte l'inseguimento."""
        traccia = self.traccia_punti(self.punto_corrente)
        if traccia is not None and traccia.fisso:
            raise ValueError("un punto fisso non si segue")
        if traccia is None or self.pts_corrente not in traccia.pts:
            raise ValueError(f"tocca «{self.punto_corrente}» in questo frame, poi seguilo")
        x, y = traccia.xy[int(np.flatnonzero(traccia.pts == self.pts_corrente)[0])]
        return float(x), float(y)

    def _frame_del_coach(self, punto: str, solo_a_mano: bool = False) -> np.ndarray:
        """Frame in cui il punto è stato toccato dal coach (anche come nascosto): fanno da confine.
        I punti stimati dalla rete che riconosce il corpo non sono suoi. `solo_a_mano`: senza quelli messi
        fermi a terra da una sua correzione negli altri fotogrammi dell'appoggio, né proposte confermate."""

        def calcola() -> np.ndarray:
            traccia = self.traccia_punti(punto)
            if traccia is None:
                return np.empty(0, dtype=np.int64)
            da_lasciare = (METODO_A_TERRA, METODO_PROPOSTA) if solo_a_mano else ()
            suoi = [
                origine_del_campione(p, m) == ORIGINE_TUA and m not in da_lasciare
                for p, m in zip(traccia.provenienze, traccia.metodi, strict=True)
            ]
            frame = np.searchsorted(self.video.pts, traccia.pts[np.asarray(suoi, dtype=bool)])
            frame.setflags(write=False)
            return frame

        return self._ricorda(("frame del coach", punto, solo_a_mano), calcola, PUNTI)

    def limite_inseguimento(self, avanti: bool) -> int:
        """Fin dove seguire: prima del prossimo tap del coach, altrimenti fino all'inizio o alla fine."""
        del_coach = self._frame_del_coach(self.punto_corrente)
        if avanti:
            dopo = del_coach[del_coach > self.indice]
            return int(dopo.min()) - 1 if len(dopo) else self.n_frame - 1
        prima = del_coach[del_coach < self.indice]
        return int(prima.max()) + 1 if len(prima) else 0

    def applica_inseguimento(
        self, punto: str, indici: list[int], xy: list[tuple[float, float]], metodo: str
    ) -> int:
        """Registra i punti seguiti (Misurato-automatico), senza mai toccare i tap del coach."""
        if not indici:
            return 0
        del_coach = set(self._frame_del_coach(punto).tolist())
        scelti = [(i, p) for i, p in zip(indici, xy, strict=True) if i not in del_coach]
        if not scelti:
            return 0
        traccia = self.traccia_punti(punto) or self._traccia_vuota(punto)
        pts = self.video.pts[[i for i, _ in scelti]]
        aggiornata = traccia.con_campioni(
            pts, np.array([p for _, p in scelti]), Provenienza.MISURATO_AUTOMATICO, metodo
        )
        self.sessione.imposta_derivata(aggiornata)
        self._aggiungi_misure_possibili()
        self._cambiata(PUNTI)
        return len(scelti)

    # ----------------------------------------------------------------------- marker

    @property
    def definizioni_marker(self) -> list[DefinizioneMarker]:
        """I tipi di marker da riconoscere in questa sessione."""
        return [DefinizioneMarker.da_dict(d) for d in self.sessione.impostazioni.get("marker", [])]

    def imposta_marker(self, definizioni: list[DefinizioneMarker]) -> None:
        nomi = [d.nome.strip() for d in definizioni]
        if any(not n for n in nomi) or len(set(nomi)) != len(nomi):
            raise ValueError("ogni tipo di marker vuole un nome, diverso dagli altri")
        for definizione in definizioni:
            for codice, punto in definizione.punti_per_codice.items():
                if punto not in self.tutti_i_punti:
                    raise ValueError(f"il codice {codice} porta a un punto sconosciuto: {punto!r}")
        self.sessione.impostazioni["marker"] = [d.in_dict() for d in definizioni]
        self.modificata = True

    @property
    def ci_sono_aruco_associati(self) -> bool:
        return any(d.tipo is TipoMarker.ARUCO and d.punti_per_codice for d in self.definizioni_marker)

    def applica_riconoscimento(
        self, punti: dict[str, tuple[list[int], list[tuple[float, float]]]], metodi: dict[str, str]
    ) -> dict[str, int]:
        """Registra i punti trovati dai codici ArUco, senza mai toccare i tap del coach."""
        return {
            punto: self.applica_inseguimento(punto, indici, xy, metodi[punto])
            for punto, (indici, xy) in punti.items()
            if punto in self.tutti_i_punti
        }

    # ----------------------------------------------------------------------- lo scheletro

    @property
    def sessione(self) -> Sessione:
        return self._sessione

    @sessione.setter
    def sessione(self, sessione: Sessione) -> None:
        """La sessione, con le misure che leggono lo scheletro dove c'è (`Sessione.per_l_analisi`)."""
        self._sessione = sessione
        sessione.per_l_analisi = self._per_l_analisi
        self._unioni = {}

    def nome_nello_scheletro(self, punto: str) -> str:
        return f"{self.id_video}:{VOCABOLARIO_SCHELETRO.id}:{punto}"

    def traccia_dello_scheletro(self, punto: str) -> TracciaPunti | None:
        traccia = self.sessione.derivate.get(self.nome_nello_scheletro(punto))
        return traccia if isinstance(traccia, TracciaPunti) else None

    def traccia_per_l_analisi(self, punto: str) -> TracciaPunti | None:
        """La traccia su cui si misura: lo scheletro, con sopra i punti del coach e dei suoi algoritmi;
        dove lo scheletro non c'è, i punti della rete. Senza scheletro, la traccia com'è."""
        nome = self.nome_traccia(punto)
        unita = self._per_l_analisi(nome)
        return unita if unita is not None else self.traccia_punti(punto)

    def _per_l_analisi(self, nome: str) -> TracciaPunti | None:
        """Per `Sessione.per_l_analisi`: la traccia unita dello scheletro, o None se quel punto non ce l'ha.
        Si rifà solo quando cambia una delle due tracce (che non si modificano mai, si sostituiscono)."""
        video, vocabolario, punto = [*nome.rsplit(":", 2), "", ""][:3]
        if vocabolario != VOCABOLARIO_MANUALE.id:
            return None
        derivate = self.sessione.derivate
        scheletro = derivate.get(f"{video}:{VOCABOLARIO_SCHELETRO.id}:{punto}")
        if not isinstance(scheletro, TracciaPunti) or not len(scheletro):
            return None
        tracciata = derivate.get(nome)
        tracciata = tracciata if isinstance(tracciata, TracciaPunti) else None
        voce = self._unioni.get(nome)
        if voce is not None and voce[0] is tracciata and voce[1] is scheletro:
            return voce[2]
        unita = _unisci_allo_scheletro(nome, tracciata, scheletro)
        self._unioni[nome] = (tracciata, scheletro, unita)
        return unita

    def _osservati_per_lo_scheletro(self) -> dict[str, Osservato]:
        """I punti della camera per lo scheletro, con il loro peso: quelli della rete con il voto (sicuro o
        basso; zero dove il coach ha detto «è nascosto»), il cui «metatarso» è la punta del mignolo; quelli
        del coach come vincoli; quelli dei suoi algoritmi (inseguimento, marker) più forti della rete."""
        n = self.n_frame
        osservati: dict[str, list[np.ndarray]] = {}
        for lato in LATI:
            for base in (*PUNTI_DEL_BRACCIO, *PUNTI_DELLA_GAMBA, "tallone", "metatarso", "punta"):
                punto = f"{base} {lato}"
                traccia = self.traccia_punti(punto)
                if traccia is None or not len(traccia) or traccia.fisso:
                    continue
                righe = np.searchsorted(self.video.pts, traccia.pts)
                for riga, (x, y), provenienza, metodo in zip(
                    righe.tolist(), traccia.xy, traccia.provenienze, traccia.metodi, strict=True
                ):
                    if riga >= n:
                        continue
                    origine = origine_del_campione(provenienza, metodo)
                    chiave = punto
                    if origine == ORIGINE_RETE:
                        if base == "metatarso":
                            chiave = f"mignolo {lato}"  # la rete non ha la cerniera: è la punta del mignolo
                        peso = (
                            0.0
                            if NOTA_NASCOSTO in (metodo or "")
                            else PESO_SICURO
                            if provenienza is Provenienza.MISURATO_AUTOMATICO
                            else PESO_VOTO_BASSO
                        )
                    elif origine == ORIGINE_AUTOMATICA:
                        peso = PESO_AUTOMATICO
                    else:
                        peso = PESO_COACH
                    if chiave not in osservati:
                        osservati[chiave] = [np.full((n, 2), np.nan), np.zeros(n)]
                    osservati[chiave][0][riga] = (x, y)
                    osservati[chiave][1][riga] = peso
        return {chiave: Osservato(xy, peso) for chiave, (xy, peso) in osservati.items()}

    def dati_per_lo_scheletro(self, id_video: str | None = None) -> DatiDelloScheletro | None:
        """Quello che serve al motore dello scheletro per una camera, copiato: si può adattare in un altro
        thread. None senza un riconoscimento del corpo."""
        with self._camera(id_video):
            if self.corpo_riconosciuto() is None:
                return None
            secondi = self.secondi_dei_frame()
            passo = float(np.median(np.diff(secondi))) if len(secondi) > 1 else 0.0
            appoggi: dict[str, list[tuple[int, int]]] = {}
            for appoggio in self.appoggi_dei_piedi():
                appoggi.setdefault(appoggio.lato, []).append((appoggio.primo, appoggio.ultimo))
            return DatiDelloScheletro(
                self.id_video,
                self._osservati_per_lo_scheletro(),
                self.n_frame,
                1.0 / passo if passo > 0 else 240.0,
                appoggi,
                self._firma_dello_scheletro(),
            )

    def _impronta_della_traccia(self, traccia: object) -> str:
        """L'impronta del contenuto di una traccia di punti: uguale se i punti sono gli stessi, anche dopo
        averla salvata e riaperta. Si calcola una volta per traccia (non cambiano: si sostituiscono)."""
        if not isinstance(traccia, TracciaPunti):
            return "-"
        voce = self._impronte.get(id(traccia))
        if voce is not None and voce[0] is traccia:
            return voce[1]
        impronta = hashlib.sha1(traccia.pts.astype(np.int64).tobytes())
        impronta.update(np.ascontiguousarray(traccia.xy, dtype=np.float64).tobytes())
        impronta.update(
            "|".join(
                f"{p.value}:{m}" for p, m in zip(traccia.provenienze, traccia.metodi, strict=True)
            ).encode()
        )
        if len(self._impronte) > 400:
            self._impronte.clear()
        self._impronte[id(traccia)] = (traccia, impronta.hexdigest())
        return self._impronte[id(traccia)][1]

    def _firma_dello_scheletro(self) -> str:
        """Da che cosa nasce lo scheletro della camera corrente: il contenuto delle tracce dei punti degli
        arti e gli appoggi. Si salva con lo scheletro: riaprendo la sessione si sa se è ancora giusto."""
        parti = [
            self._impronta_della_traccia(self.sessione.derivate.get(self.nome_traccia(f"{base} {lato}")))
            for lato in LATI
            for base in (*PUNTI_DEL_BRACCIO, *PUNTI_DELLA_GAMBA, "tallone", "metatarso", "punta")
        ]
        parti += [f"{a.lato}{a.primo}-{a.ultimo}" for a in self.appoggi_dei_piedi()]
        return hashlib.sha1("/".join(parti).encode()).hexdigest()

    def adatta_lo_scheletro(self, id_video: str | None = None) -> bool:
        """Adatta lo scheletro di una camera adesso, in questo thread. False senza un riconoscimento."""
        dati = self.dati_per_lo_scheletro(id_video)
        if dati is None:
            return False
        return self.scrivi_lo_scheletro(dati, adatta(dati.osservati, dati.n, dati.fps, dati.appoggi))

    def scrivi_lo_scheletro(self, dati: DatiDelloScheletro, esito: Scheletro) -> bool:
        """Lo scheletro adattato entra nella sessione, come strato a parte. Se nel frattempo i punti o gli
        appoggi di quella camera sono cambiati non entra (è vecchio): False."""
        if dati.id_video not in self.video_della_sessione:
            return False
        with self._camera(dati.id_video):
            if self._firma_dello_scheletro() != dati.firma:
                return False
            if VOCABOLARIO_SCHELETRO.id not in self.sessione.vocabolari:
                self.sessione.vocabolari[VOCABOLARIO_SCHELETRO.id] = VOCABOLARIO_SCHELETRO
            registro = self.corpo_riconosciuto() or {}
            metodo = f"{METODO_SCHELETRO}: {registro.get('modello', 'rete')}"
            scritti = set()
            for punto, xy in esito.xy.items():
                if punto not in VOCABOLARIO_SCHELETRO.punti:
                    continue
                dove = np.flatnonzero(np.isfinite(xy).all(axis=1))
                if not len(dove):
                    continue
                sostegno = esito.sostegno.get(punto, np.zeros(dati.n))[dove]
                self.sessione.imposta_derivata(
                    TracciaPunti(
                        self.nome_nello_scheletro(punto),
                        self.madre,
                        VOCABOLARIO_SCHELETRO.id,
                        punto,
                        self.video.pts[dove].astype(np.int64),
                        np.round(xy[dove], 2),
                        tuple(
                            Provenienza.MISURATO_AUTOMATICO if s >= 0.5 else Provenienza.DEDOTTO
                            for s in sostegno.tolist()
                        ),
                        (metodo,) * len(dove),
                    )
                )
                scritti.add(punto)
            for punto in VOCABOLARIO_SCHELETRO.punti:
                if punto not in scritti and self.nome_nello_scheletro(punto) in self.sessione.derivate:
                    self.sessione.rimuovi_derivata(self.nome_nello_scheletro(punto))
            self.sessione.presentazione.setdefault(VOCE_SCHELETRO, {})[dati.id_video] = {
                "firma": dati.firma,
                "lunghezze": {k: round(v, 2) for k, v in esito.lunghezze.items()},
                "piedi": {
                    lato: [round(v, 2) for v in (p.tallone, *p.cerniera, p.dita, *p.mignolo)]
                    for lato, p in esito.piedi.items()
                },
            }
            self._non_riusciti.pop(dati.id_video, None)
            self._cambiata_senza_modifica()
        return True

    def _cambiata_senza_modifica(self) -> None:
        """Lo scheletro è cambiato: i calcoli si rifanno, ma la sessione non diventa «da salvare» (è un
        calcolo che si rifà da solo; si salva con il resto)."""
        prima = self._modificata
        self._cambiata(PUNTI)
        self._modificata = prima

    def scheletro_non_riuscito(self, dati: DatiDelloScheletro) -> None:
        """Lo scheletro non si è potuto adattare con questi dati: non si riprova finché non cambiano."""
        self._non_riusciti[dati.id_video] = dati.firma

    def togli_gli_scheletri_senza_rete(self) -> bool:
        """Le camere che non hanno più un riconoscimento del corpo (un annulla di «Riconosci») non hanno
        nemmeno lo scheletro. True se ne ha tolto qualcuno."""
        tolti = False
        for id_video in self.video_della_sessione:
            with self._camera(id_video):
                if self.corpo_riconosciuto() is None and any(
                    self.traccia_dello_scheletro(p) is not None for p in VOCABOLARIO_SCHELETRO.punti
                ):
                    tolti = self.togli_lo_scheletro(id_video, segna=False) or tolti
        return tolti

    def togli_lo_scheletro(self, id_video: str | None = None, segna: bool = True) -> bool:
        """Toglie lo scheletro di una camera: le misure tornano sui punti della rete e del coach.
        `segna`: la sessione diventa «da salvare»."""
        with self._camera(id_video):
            nomi = [self.nome_nello_scheletro(p) for p in VOCABOLARIO_SCHELETRO.punti]
            presenti = [nome for nome in nomi if nome in self.sessione.derivate]
            for nome in presenti:
                self.sessione.rimuovi_derivata(nome)
            tolta = self.sessione.presentazione.get(VOCE_SCHELETRO, {}).pop(self.id_video, None)
            if presenti or tolta is not None:
                if segna:
                    self._cambiata(PUNTI)
                else:
                    self._cambiata_senza_modifica()
                return True
            return False

    def scheletro_da_rifare(self, id_video: str | None = None) -> bool:
        """La camera ha un riconoscimento del corpo e il suo scheletro manca, o è nato da punti o appoggi
        che nel frattempo sono cambiati (una correzione, un annulla, un evento, anche salvato così). Non se
        con questi stessi punti non si è potuto adattare."""
        with self._camera(id_video):
            if self.corpo_riconosciuto() is None:
                return False
            firma = self._firma_dello_scheletro()
            if self._non_riusciti.get(self.id_video) == firma:
                return False
            voce = self.sessione.presentazione.get(VOCE_SCHELETRO, {}).get(self.id_video, {})
            return voce.get("firma") != firma

    def _ricorda_dati(self, chiave: tuple, calcola):
        """Come `_ricorda`, ma si rifà solo quando cambiano i punti o i tempi (gli eventi): non per un
        disegno, una scelta di presentazione, una misura accesa."""
        return self._ricorda((*chiave, self._revisioni[TEMPI]), calcola, PUNTI)

    def corsie_degli_arti(self) -> list[CorsiaArto]:
        """Gli arti con qualcosa da guardare, per le corsie sotto la linea del tempo (tavola AT3): i tratti in
        cui lo scheletro è dedotto (almeno CORSIA_MINIMA fotogrammi) e quelli in cui un punto sicuro della
        rete è lontano dallo scheletro (LONTANO_DALLO_SCHELETRO)."""

        def calcola() -> tuple[CorsiaArto, ...]:
            lunghezze = self.lunghezze_dello_scheletro()
            cosce = [v for k, v in lunghezze.items() if k.startswith("coscia")]
            if not cosce:
                return ()
            soglia = LONTANO_DALLO_SCHELETRO * float(np.median(cosce))
            n = self.n_frame
            corsie = []
            for lato in LATI:
                for arto, coppie in ARTI_DELLO_SCHELETRO.items():
                    presente = np.zeros(n, dtype=bool)
                    dedotto = np.zeros(n, dtype=bool)
                    lontano = np.zeros(n, dtype=bool)
                    for nello_scheletro, della_rete in coppie:
                        scheletro = self.traccia_dello_scheletro(f"{nello_scheletro} {lato}")
                        if scheletro is None or not len(scheletro):
                            continue
                        righe = np.searchsorted(self.video.pts, scheletro.pts)
                        presente[righe] = True
                        dedotto[righe] |= np.array(
                            [p is Provenienza.DEDOTTO for p in scheletro.provenienze], dtype=bool
                        )
                        rete = self.traccia_punti(f"{della_rete} {lato}")
                        if rete is None or not len(rete) or rete.fisso:
                            continue
                        sicuri = np.array(
                            [
                                origine_del_campione(p, m) == ORIGINE_RETE
                                and p is Provenienza.MISURATO_AUTOMATICO
                                for p, m in zip(rete.provenienze, rete.metodi, strict=True)
                            ],
                            dtype=bool,
                        )
                        comuni = np.isin(rete.pts, scheletro.pts) & sicuri
                        if not comuni.any():
                            continue
                        dove = np.searchsorted(scheletro.pts, rete.pts[comuni])
                        distanze = np.hypot(*(rete.xy[comuni] - scheletro.xy[dove]).T)
                        lontano[np.searchsorted(self.video.pts, rete.pts[comuni])[distanze > soglia]] = True
                    if not presente.any():
                        continue
                    lontano &= presente
                    lunghi = [(p, u) for p, u in _tratti_veri(dedotto) if u - p + 1 >= CORSIA_MINIMA]
                    if not lunghi and not lontano.any():
                        continue
                    tratti = [(p, u, "dedotto") for p, u in lunghi]
                    tratti += [(p, u, "lontano") for p, u in _tratti_veri(lontano)]
                    dove = np.flatnonzero(presente)
                    corsie.append(
                        CorsiaArto(f"{arto} {lato}", (int(dove[0]), int(dove[-1])), tuple(sorted(tratti)))
                    )
            return tuple(corsie)

        return list(self._ricorda_dati(("corsie degli arti",), calcola))

    def _scheletro_nella_pagella(self) -> dict[int, dict[str, tuple[float, float]]]:
        """Per la pagella: dove lo scheletro metterebbe i punti nei fotogrammi di prova se lì non ci fossero i
        tuoi punti (alla cieca: lo scheletro di sempre passa per i tuoi punti, e non sbaglierebbe mai)."""

        tuoi = self.punti_tuoi_di_prova()
        dati = self.dati_per_lo_scheletro() if tuoi else None
        if dati is None:
            return {}
        chiave = (dati.id_video, dati.firma, tuple(sorted(tuoi)))
        if self._pagella_cieca is not None and self._pagella_cieca[0] == chiave:
            return self._pagella_cieca[1]

        def calcola() -> dict[int, dict[str, tuple[float, float]]]:
            prova = np.array(sorted(tuoi), dtype=np.int64)
            osservati = {}
            for chiave, osservato in dati.osservati.items():
                peso = osservato.peso.copy()
                del_coach = peso >= PESO_COACH
                peso[prova[del_coach[prova]]] = 0.0
                osservati[chiave] = Osservato(osservato.xy, peso)
            try:
                esito = adatta(osservati, dati.n, dati.fps, dati.appoggi)
            except (ValueError, np.linalg.LinAlgError, FloatingPointError):
                return {}
            return {
                int(f): {
                    punto: (float(esito.xy[punto][f, 0]), float(esito.xy[punto][f, 1]))
                    for punto in tuoi[int(f)]
                    if punto in PUNTI_DELLO_SCHELETRO
                    and punto in esito.xy
                    and np.isfinite(esito.xy[punto][f]).all()
                }
                for f in prova
            }

        risultato = calcola()
        self._pagella_cieca = (chiave, risultato)
        return risultato

    def _rimetti_la_rete_di_prima(self) -> bool:
        """Una sessione di un programma più vecchio, con i punti della rete corretti dal ritmo o dalla forma
        del piede: i punti della rete tornano com'erano (le correzioni di allora se ne vanno, ora c'è lo
        scheletro). Un punto che il coach ha toccato resta suo. Quelli fuori dalla parte ritagliata restano da
        parte, e tornano a una prossima apertura senza il ritaglio. True se ha cambiato qualcosa."""
        voce = self.sessione.presentazione.pop(RITMO, None)
        if not voce:
            return False
        rimasti: dict[str, dict] = {}
        for id_video, della_camera in voce.items():
            if id_video not in self.video_della_sessione or not isinstance(della_camera, dict):
                continue
            with self._camera(id_video):
                for punto, suoi in della_camera.get("originali", {}).items():
                    traccia = self.traccia_punti(punto)
                    if traccia is None or not suoi:
                        continue
                    nuova = traccia
                    for chiave, valori in suoi.items():
                        pts = int(chiave)
                        riga = int(np.searchsorted(nuova.pts, pts))
                        if riga >= len(nuova) or int(nuova.pts[riga]) != pts:
                            altrove = rimasti.setdefault(
                                id_video, {k: v for k, v in della_camera.items() if k != "originali"}
                            )
                            altrove.setdefault("originali", {}).setdefault(punto, {})[chiave] = valori
                            continue
                        metodo = nuova.metodi[riga] or ""
                        if NOTA_RITMO not in metodo and NOTA_FORMA not in metodo:
                            continue  # il coach l'ha toccato, o la rete l'ha riscritto
                        if valori is None:
                            nuova = nuova.senza_campione(pts)
                        else:
                            x, y, provenienza, metodo = _originale(valori, della_camera)
                            nuova = nuova.con_campione(pts, x, y, provenienza, metodo)
                    if nuova is not traccia:
                        self.sessione.imposta_derivata(nuova)
        if rimasti:
            self.sessione.presentazione[RITMO] = rimasti
        return True

    def scheletro_nel_frame(self, indice: int | None = None) -> dict[str, tuple[float, float, bool]]:
        """Lo scheletro della camera in un fotogramma: per punto (anche il mignolo), x, y e se è dedotto (la
        rete lì non lo vede). Vuoto se nel fotogramma non c'è."""
        pts = int(self.video.pts[self.indice if indice is None else indice])
        scheletro = {}
        for punto in VOCABOLARIO_SCHELETRO.punti:
            traccia = self.traccia_dello_scheletro(punto)
            if traccia is None or not len(traccia):
                continue
            riga = int(np.searchsorted(traccia.pts, pts))
            if riga < len(traccia) and int(traccia.pts[riga]) == pts:
                x, y = traccia.xy[riga]
                scheletro[punto] = (float(x), float(y), traccia.provenienze[riga] is Provenienza.DEDOTTO)
        return scheletro

    def articolazioni_nel_frame(self, indice: int | None = None) -> list[PuntoNelFrame]:
        """Le articolazioni dello scheletro da disegnare e da prendere nel fotogramma: quelle dei punti del
        vocabolario (non il mignolo), dove non c'è già un punto del coach o dei suoi algoritmi."""
        indice = self.indice if indice is None else indice
        suoi = {p.punto for p in self.punti_nel_frame(indice) if p.origine != ORIGINE_RETE}
        return [
            PuntoNelFrame(
                punto,
                x,
                y,
                Provenienza.DEDOTTO if dedotto else Provenienza.MISURATO_AUTOMATICO,
                origine=ORIGINE_SCHELETRO,
            )
            for punto, (x, y, dedotto) in self.scheletro_nel_frame(indice).items()
            if punto in PUNTI_DELLO_SCHELETRO and punto not in suoi
        ]

    def soglia_lontano(self) -> float | None:
        """In pixel, quando un punto della rete è lontano dallo scheletro (LONTANO_DALLO_SCHELETRO)."""
        cosce = [v for k, v in self.lunghezze_dello_scheletro().items() if k.startswith("coscia")]
        return LONTANO_DALLO_SCHELETRO * float(np.median(cosce)) if cosce else None

    def scheletro_nel_frame_a_parole(
        self, indice: int | None = None
    ) -> tuple[list[str], list[tuple[str, float]]]:
        """Per il riquadro «Scheletro»: nel fotogramma, i punti dedotti (la rete non li vede; non la cerniera,
        che la rete non vede mai) e quelli che la rete vede lontano dallo scheletro, con la distanza in
        pixel."""
        indice = self.indice if indice is None else indice
        scheletro = self.scheletro_nel_frame(indice)
        soglia = self.soglia_lontano()
        dedotti = [
            p
            for p, (_, _, d) in scheletro.items()
            if d and p in PUNTI_DELLO_SCHELETRO and not p.startswith("metatarso")
        ]
        lontani = []
        if soglia is not None:
            for punto in self.punti_nel_frame(indice):
                if punto.origine != ORIGINE_RETE or punto.provenienza is not Provenienza.MISURATO_AUTOMATICO:
                    continue
                base, _, lato = punto.punto.rpartition(" ")
                nello = f"mignolo {lato}" if base == "metatarso" else punto.punto
                if nello not in scheletro:
                    continue
                distanza = float(np.hypot(punto.x - scheletro[nello][0], punto.y - scheletro[nello][1]))
                if distanza > soglia:
                    lontani.append((punto.punto, distanza))
        return dedotti, lontani

    def pezzi_dello_scheletro(self) -> tuple[dict[str, float], str] | None:
        """Per il riquadro: quanto sono lunghi i pezzi dello scheletro della camera (la mediana dei due lati e
        dei fotogrammi), in metri sul piano se la camera è calibrata, altrimenti in pixel; con l'unità."""

        def calcola() -> tuple[dict[str, float], str] | None:
            calibrazione = self.calibrazione_di(self.id_video)
            pezzi = {
                "braccio": ("spalla", "gomito"), "avambraccio": ("gomito", "polso"),
                "coscia": ("anca", "ginocchio"), "gamba": ("ginocchio", "caviglia"),
                "tallone-cerniera": ("tallone", "metatarso"), "dita": ("metatarso", "punta"),
            }  # fmt: skip
            lunghezze = {}
            for nome, (a, b) in pezzi.items():
                valori = []
                for lato in LATI:
                    primo = self.traccia_dello_scheletro(f"{a} {lato}")
                    secondo = self.traccia_dello_scheletro(f"{b} {lato}")
                    if primo is None or secondo is None:
                        continue
                    comuni = np.intersect1d(primo.pts, secondo.pts)
                    if not len(comuni):
                        continue
                    xa = primo.xy[np.searchsorted(primo.pts, comuni)]
                    xb = secondo.xy[np.searchsorted(secondo.pts, comuni)]
                    if calibrazione is not None:
                        xa = self.in_metri_sul_piano(xa, calibrazione, f"{a} {lato}")
                        xb = self.in_metri_sul_piano(xb, calibrazione, f"{b} {lato}")
                    valori.append(float(np.median(np.hypot(*(xb - xa).T))))
                if valori:
                    lunghezze[nome] = float(np.median(valori))
            return (lunghezze, "px" if calibrazione is None else "m") if lunghezze else None

        return self._ricorda_dati(("pezzi dello scheletro",), calcola)

    def lunghezze_dello_scheletro(self) -> dict[str, float]:
        """Le lunghezze dei pezzi dell'ultimo scheletro della camera, in pixel."""
        return dict(
            self.sessione.presentazione.get(VOCE_SCHELETRO, {}).get(self.id_video, {}).get("lunghezze", {})
        )

    # ----------------------------------------------------------------------- punti del corpo

    def _camera(self, id_video: str | None):
        """Come `in_camera`, restando sul frame corrente se la camera è già questa."""
        id_video = id_video or self.id_video
        return self.in_camera(id_video, self.indice if id_video == self.id_video else 0)

    def frame_del_tratto(self, id_video: str, tratto: str, dal: int = 0, al: int | None = None) -> list[int]:
        """I frame di una camera da riconoscere. `tratto`: "tutto"; "fra", dal frame `dal` al frame `al`
        della camera corrente (per le altre camere gli stessi istanti); "montaggio", i pezzi del montaggio."""
        secondi = self.secondi_camera(id_video)
        mezzo = float(np.median(np.diff(secondi))) / 2 if len(secondi) > 1 else 0.0
        if tratto == "fra":
            ultimo = self.n_frame - 1
            dal, al = int(np.clip(dal, 0, ultimo)), int(np.clip(ultimo if al is None else al, 0, ultimo))
            dal, al = min(dal, al), max(dal, al)
            if id_video == self.id_video:
                return list(range(dal, al + 1))
            miei = self.secondi_dei_frame()
            dentro = (secondi >= miei[dal] - mezzo) & (secondi <= miei[al] + mezzo)
            return np.flatnonzero(dentro).tolist()
        if tratto == "montaggio":
            dentro = np.zeros(len(secondi), dtype=bool)
            for pezzo in self.montaggio.pezzi:
                dentro |= (secondi >= pezzo.inizio_s - mezzo) & (secondi <= pezzo.fine_s + mezzo)
            return np.flatnonzero(dentro).tolist()
        return list(range(len(secondi)))

    def semi_del_corpo(self, id_video: str | None = None) -> dict[int, np.ndarray]:
        """Per frame, i punti del corpo segnati dal coach (n × 2): dicono chi è l'atleta da seguire."""
        semi: dict[int, list[tuple[float, float]]] = {}
        with self._camera(id_video):
            for punto in DA_HALPE26.values():
                traccia = self.traccia_punti(punto)
                if traccia is None:
                    continue
                for indice in self._frame_del_coach(punto).tolist():
                    riga = int(np.searchsorted(traccia.pts, self.video.pts[indice]))
                    semi.setdefault(indice, []).append(tuple(traccia.xy[riga]))
        return {indice: np.asarray(punti, dtype=np.float64) for indice, punti in semi.items()}

    def atleta_indicato(self, id_video: str | None = None) -> dict[int, np.ndarray]:
        """Per frame, il riquadro (x1, y1, x2, y2, nel frame codificato) in cui il coach ha indicato
        l'atleta: da lì la rete segue chi sta nel riquadro, non un'altra persona."""
        id_video = id_video or self.id_video
        voci = self.sessione.presentazione.get("atleta", {}).get(id_video, [])
        if not voci:
            return {}
        pts = self.sessione.traccia(RiferimentoTraccia(id_video, "video")).pts
        indicato = {}
        for voce in voci:
            indice = int(np.searchsorted(pts, voce["pts"]))
            if indice < len(pts) and int(pts[indice]) == int(voce["pts"]):  # un frame che c'è ancora
                indicato[indice] = np.asarray(voce["riquadro"], dtype=np.float64)
        return indicato

    def indica_atleta(self, riquadro: Iterable[float], indice: int | None = None) -> None:
        """Nel frame (quello corrente) della camera corrente l'atleta è nel riquadro (x1, y1, x2, y2,
        frame codificato). Un'indicazione nuova nello stesso frame prende il posto della precedente."""
        x1, y1, x2, y2 = (round(float(v), 1) for v in riquadro)
        pts = int(self.video.pts[self.indice if indice is None else indice])
        tutte = self.sessione.presentazione.setdefault("atleta", {})
        voci = [v for v in tutte.get(self.id_video, []) if int(v["pts"]) != pts]
        voci.append({"pts": pts, "riquadro": [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]})
        tutte[self.id_video] = sorted(voci, key=lambda v: v["pts"])
        self._cambiata()

    def togli_atleta_indicato(self, id_video: str | None = None) -> None:
        """Toglie le indicazioni dell'atleta di una camera: si torna alla scelta del programma."""
        if self.sessione.presentazione.get("atleta", {}).pop(id_video or self.id_video, None) is not None:
            self._cambiata()

    def _della_rete(self, traccia: TracciaPunti) -> np.ndarray:
        """Quali campioni della traccia vengono dalla rete che riconosce il corpo."""
        return np.fromiter(
            ((m or "").startswith(METODO_CORPO) for m in traccia.metodi), dtype=bool, count=len(traccia)
        )

    def applica_corpo(
        self, esito: EsitoCorpo, id_video: str | None = None, quando: datetime | None = None
    ) -> RiepilogoCorpo:
        """Registra i punti riconosciuti dalla rete in una camera, e i tratti da controllare.

        Mai sopra un tap del coach, un punto seguito o un codice ArUco: la rete scrive solo dove non
        c'è niente, o dove c'era un suo punto di prima. Nei frame guardati i suoi punti di prima si
        tolgono tutti: vale l'ultimo riconoscimento. Con il voto da FIDUCIA_SICURA in su (o sul centro
        di un marker) il punto è Misurato-automatico, sotto è Dedotto, sotto FIDUCIA_MINIMA non si tiene.
        """
        with self._camera(id_video):
            return self._applica_corpo(esito, quando or datetime.now())

    def _applica_corpo(self, esito: EsitoCorpo, quando: datetime) -> RiepilogoCorpo:
        pts_video = self.video.pts
        visti = np.asarray(sorted(esito.visti), dtype=np.int64)
        indici = np.asarray(esito.indici, dtype=np.int64)
        if not len(visti):
            return RiepilogoCorpo(0, 0, 0, 0, 0)
        n = len(indici)
        xy = np.round(np.stack(esito.xy), 2) if n else np.empty((0, 26, 2))
        fiducia = np.stack(esito.fiducia) if n else np.empty((0, 26))
        agganciati = np.stack(esito.agganciati) if n else np.empty((0, 26), dtype=bool)
        base = f"{METODO_CORPO}: {esito.modello}"
        posizioni: dict[str, np.ndarray] = {}
        punti = campioni = 0
        for posto, punto in DA_HALPE26.items():
            traccia = self.traccia_punti(punto) or self._traccia_vuota(punto)
            vecchi = self._della_rete(traccia) & np.isin(traccia.pts, pts_video[visti])
            nuova = traccia.senza_campioni(traccia.pts[vecchi])
            liberi = (fiducia[:, posto] >= FIDUCIA_MINIMA) & ~np.isin(pts_video[indici], nuova.pts)
            if liberi.any():
                sul_marker = agganciati[liberi, posto]
                sicuri = (fiducia[liberi, posto] >= FIDUCIA_SICURA) | sul_marker
                nuova = nuova.con_campioni(
                    pts_video[indici[liberi]],
                    xy[liberi, posto],
                    [Provenienza.MISURATO_AUTOMATICO if s else Provenienza.DEDOTTO for s in sicuri],
                    [
                        f"{base}, {NOTA_SUL_MARKER}" if m else base if s else f"{base}, {NOTA_VOTO_BASSO}"
                        for s, m in zip(sicuri, sul_marker, strict=True)
                    ],
                )
                punti += 1
                campioni += int(liberi.sum())
            if nuova is not traccia:
                self.sessione.imposta_derivata(nuova)
            # Per i dubbi vale quello che resta nella sessione: i punti della rete e quelli del coach.
            dove = np.full((n, 2), np.nan)
            if n and len(nuova):
                righe = np.minimum(np.searchsorted(nuova.pts, pts_video[indici]), len(nuova) - 1)
                presenti = nuova.pts[righe] == pts_video[indici]
                dove[presenti] = nuova.xy[righe[presenti]]
            posizioni[punto] = dove
        periodo_s = float(np.median(np.diff(self.video.tempi_ns))) / 1e9 if self.n_frame > 1 else None
        dubbi = trova_dubbi(indici, posizioni, np.asarray(esito.taglia, dtype=np.float64), periodo_s)
        registro = self.sessione.presentazione.setdefault("corpo", {})
        # I dubbi di prima restano dove questo riconoscimento non ha guardato.
        rimasti = [
            d
            for d in registro.get(self.id_video, {}).get("dubbi", [])
            if not np.any((visti >= d["da"]) & (visti <= d["a"]))
        ]
        nuovi = [{**d.in_dict(), "stato": STATO_APERTO} for d in dubbi]
        registro[self.id_video] = {
            "modello": esito.modello,
            "quando": quando.isoformat(timespec="minutes"),
            "fotogrammi": n,
            "dubbi": sorted(rimasti + nuovi, key=lambda d: (d["da"], d["a"])),
        }
        # Con tutti i punti arrivano tutte le misure concordate: sul video vanno solo quelle del tipo.
        self._aggiungi_misure_possibili()
        self._cambiata(PUNTI)
        persi = sorted(esito.persi)
        return RiepilogoCorpo(
            len(visti), n, punti, campioni, len(dubbi), len(persi), persi[0] if persi else None
        )

    def corpo_riconosciuto(self, id_video: str | None = None) -> dict | None:
        """L'ultimo riconoscimento del corpo su una camera: modello, quando, frame, dubbi."""
        return self.sessione.presentazione.get("corpo", {}).get(id_video or self.id_video)

    def dubbi(self) -> list[DubbioDelCorpo]:
        """I tratti da controllare della camera corrente, in ordine di tempo, aperti e chiusi."""

        def calcola() -> tuple[DubbioDelCorpo, ...]:
            registro = self.corpo_riconosciuto() or {}
            return tuple(
                DubbioDelCorpo(numero, Dubbio.da_dict(dati), dati.get("stato", STATO_APERTO))
                for numero, dati in enumerate(registro.get("dubbi", []))
            )

        return list(self._ricorda(("dubbi del corpo",), calcola, PUNTI))

    def dubbio_nel_frame(self, indice: int | None = None) -> DubbioDelCorpo | None:
        """Il primo tratto ancora da controllare che comprende il frame."""
        indice = self.indice if indice is None else indice
        return next(
            (d for d in self.dubbi() if d.aperto and d.dubbio.primo <= indice <= d.dubbio.ultimo), None
        )

    def dubbio_accanto(self, verso: int) -> DubbioDelCorpo | None:
        """Il prossimo tratto da controllare che comincia dopo il frame corrente (o, con verso negativo,
        l'ultimo che comincia prima)."""
        aperti = [d for d in self.dubbi() if d.aperto]
        if verso > 0:
            return next((d for d in aperti if d.dubbio.primo > self.indice), None)
        return next((d for d in reversed(aperti) if d.dubbio.primo < self.indice), None)

    def punti_in_dubbio(self, indice: int | None = None) -> frozenset[str]:
        """I punti che nel frame stanno in un tratto ancora da controllare."""
        indice = self.indice if indice is None else indice
        return frozenset(
            nome
            for d in self.dubbi()
            if d.aperto and d.dubbio.primo <= indice <= d.dubbio.ultimo
            for nome in d.nomi
        )

    def _chiudi_dubbio(self, numero: int, stato: str) -> None:
        self.sessione.presentazione["corpo"][self.id_video]["dubbi"][numero]["stato"] = stato
        self._cambiata(PUNTI)

    def dubbio_va_bene(self, numero: int) -> None:
        """Il coach ha guardato il tratto: i punti restano come sono."""
        self._chiudi_dubbio(numero, "va bene")

    def _nel_tratto(self, traccia: TracciaPunti, dubbio: Dubbio) -> np.ndarray:
        """I campioni della rete nel tratto del dubbio: gli unici che una correzione in blocco tocca."""
        pts = self.video.pts
        return (
            self._della_rete(traccia)
            & (traccia.pts >= pts[dubbio.primo])
            & (traccia.pts <= pts[dubbio.ultimo])
        )

    def scambia_lati(self, numero: int) -> int:
        """Nel tratto del dubbio i punti della rete di destra passano a sinistra e viceversa. I tap del
        coach restano dove sono: un punto della rete che cadrebbe su un suo tap si lascia cadere.
        Ritorna quanti campioni sono passati di lato."""
        dubbio = self.dubbi()[numero]
        passati = 0
        for coppia in dubbio.coppie:
            nomi = (f"{coppia} sx", f"{coppia} dx")
            tracce = [self.traccia_punti(nome) or self._traccia_vuota(nome) for nome in nomi]
            presi = [self._nel_tratto(traccia, dubbio.dubbio) for traccia in tracce]
            if not (presi[0].any() or presi[1].any()):
                continue
            ripulite = [t.senza_campioni(t.pts[m]) for t, m in zip(tracce, presi, strict=True)]
            for qui, la in ((0, 1), (1, 0)):
                origine, maschera = tracce[la], presi[la]
                liberi = ~np.isin(origine.pts[maschera], ripulite[qui].pts)
                righe = np.flatnonzero(maschera)[liberi]
                metodi = [
                    m.removesuffix(f", {NOTA_SCAMBIATO}")
                    if m.endswith(NOTA_SCAMBIATO)
                    else f"{m}, {NOTA_SCAMBIATO}"
                    for m in (origine.metodi[r] for r in righe)
                ]
                ripulite[qui] = ripulite[qui].con_campioni(
                    origine.pts[righe], origine.xy[righe], [origine.provenienze[r] for r in righe], metodi
                )
                passati += len(righe)
            for traccia in ripulite:
                if len(traccia) or traccia.nome in self.sessione.derivate:
                    self.sessione.imposta_derivata(traccia)
        self._chiudi_dubbio(numero, "scambiato")
        return passati

    def dubbio_nascosto(self, numero: int) -> int:
        """Nel tratto del dubbio i punti della rete diventano stimati (Dedotto): il coach dice che lì
        il punto non si vede. Ritorna quanti campioni sono cambiati."""
        dubbio = self.dubbi()[numero]
        cambiati = 0
        for nome in dubbio.nomi:
            traccia = self.traccia_punti(nome)
            if traccia is None:
                continue
            righe = np.flatnonzero(self._nel_tratto(traccia, dubbio.dubbio))
            if not len(righe):
                continue
            metodi = [
                m if m.endswith(NOTA_NASCOSTO) else f"{m}, {NOTA_NASCOSTO}"
                for m in (traccia.metodi[r] for r in righe)
            ]
            self.sessione.imposta_derivata(
                traccia.con_campioni(traccia.pts[righe], traccia.xy[righe], Provenienza.DEDOTTO, metodi)
            )
            cambiati += len(righe)
        self._chiudi_dubbio(numero, "nascosto")
        return cambiati

    # ----------------------------------------------------------------------- la pagella della rete

    def _voce_della_pagella(self, id_video: str | None = None) -> dict:
        return self.sessione.presentazione.get(PAGELLA, {}).get(id_video or self.id_video, {})

    def _indici_da_pts(self, valori: Iterable, id_video: str | None = None) -> dict[int, int]:
        """pts salvati → indice del frame, solo per i frame che ci sono ancora (il ritaglio ne toglie)."""
        pts = self.sessione.traccia(RiferimentoTraccia(id_video or self.id_video, "video")).pts
        indici = {}
        for valore in valori:
            valore = int(valore)
            indice = int(np.searchsorted(pts, valore))
            if indice < len(pts) and int(pts[indice]) == valore:
                indici[valore] = indice
        return indici

    def fotogrammi_di_prova(self, id_video: str | None = None) -> list[int]:
        """I fotogrammi di prova della camera, in ordine: lì il coach segna a mano i punti da confrontare
        con quelli della rete (`tva_core.pagella`)."""
        prova = self._voce_della_pagella(id_video).get("prova", [])
        return sorted(set(self._indici_da_pts(prova, id_video).values()))

    def candidati_di_prova(self) -> list[int]:
        """Fra quali fotogrammi si scelgono quelli di prova: se la rete ha già riconosciuto il corpo, dal
        primo all'ultimo in cui c'è l'atleta (anche quelli in mezzo in cui la rete l'ha perso: sono i più
        difficili, lasciarli fuori farebbe la pagella più bella del vero); altrimenti tutti. Nei pezzi del
        montaggio, se ce ne sono."""
        con_atleta: list[int] = []
        if self.corpo_riconosciuto() is not None:
            for punto in DA_HALPE26.values():
                traccia = self.traccia_punti(punto)
                if traccia is not None and len(traccia) and not traccia.fisso:
                    indici = np.searchsorted(self.video.pts, traccia.pts)
                    con_atleta += [int(indici[0]), int(indici[-1])]
        candidati = (
            set(range(min(con_atleta), max(con_atleta) + 1)) if con_atleta else set(range(self.n_frame))
        )
        if self.montaggio.pezzi:
            nel_montaggio = set(self.frame_del_tratto(self.id_video, "montaggio"))
            candidati = (candidati & nel_montaggio) or nel_montaggio
        return sorted(candidati)

    def aggiungi_fotogrammi_di_prova(
        self, quanti: int | None = None, generatore: np.random.Generator | None = None
    ) -> list[int]:
        """Sceglie a caso altri fotogrammi di prova, sparsi su tutta la prova: la prima volta
        QUANTI_DI_PROVA, poi QUANTI_IN_PIU. Quelli già scelti restano (sceglierli di nuovo, finché
        non escono quelli che piacciono, toglierebbe il senso alla pagella). Ritorna i nuovi."""
        gia = self.fotogrammi_di_prova()
        quanti = quanti or (QUANTI_IN_PIU if gia else QUANTI_DI_PROVA)
        nuovi = scegli_fotogrammi(self.candidati_di_prova(), quanti, gia, generatore)
        if nuovi:
            voce = self.sessione.presentazione.setdefault(PAGELLA, {}).setdefault(self.id_video, {})
            voce["prova"] = sorted(
                {*(int(p) for p in voce.get("prova", [])), *(int(self.video.pts[i]) for i in nuovi)}
            )
            self._cambiata()
        return nuovi

    def punti_tuoi_di_prova(self) -> dict[int, dict[str, tuple[float, float]]]:
        """Per fotogramma di prova, i punti del corpo segnati lì dal coach (anche stimati perché nascosti)."""
        prova = set(self.fotogrammi_di_prova())
        tuoi: dict[int, dict[str, tuple[float, float]]] = {}
        if not prova:
            return tuoi
        for punto in DA_HALPE26.values():
            traccia = self.traccia_punti(punto)
            if traccia is None:
                continue
            for indice in self._frame_del_coach(punto, solo_a_mano=True).tolist():
                if indice in prova:
                    riga = int(np.searchsorted(traccia.pts, self.video.pts[indice]))
                    tuoi.setdefault(indice, {})[punto] = (
                        float(traccia.xy[riga, 0]),
                        float(traccia.xy[riga, 1]),
                    )
        return tuoi

    def riquadri_di_scorta(self) -> dict[int, np.ndarray]:
        """Per fotogramma di prova, il riquadro di tutti i punti del corpo che ci sono (x1, y1, x2, y2), un
        po' allargato: dove cercare l'atleta se la rete che trova le persone non lo vede."""
        riquadri: dict[int, np.ndarray] = {}
        for indice in self.fotogrammi_di_prova():
            punti = [
                (p.x, p.y)
                for p in self.punti_nel_frame(indice)
                if not p.fisso and p.punto in DA_HALPE26.values()
            ]
            if len(punti) >= 2:
                xy = np.asarray(punti, dtype=np.float64)
                minimo, massimo = xy.min(axis=0), xy.max(axis=0)
                margine = (massimo - minimo) * 0.15
                riquadri[indice] = np.concatenate([minimo - margine, massimo + margine])
        return riquadri

    def reti_di_prova(self, id_video: str | None = None) -> dict[str, dict[int, dict[str, tuple]]]:
        """Per rete, per fotogramma di prova, i punti che ha trovato: x, y, voto."""
        voce = self._voce_della_pagella(id_video)
        prova = set(self.fotogrammi_di_prova(id_video))
        reti = {}
        for rete, dati in voce.get("reti", {}).items():
            punti = dati.get("punti", {})
            indici = self._indici_da_pts(punti, id_video)
            reti[rete] = {
                indici[int(pts)]: {
                    punto: tuple(float(v) for v in valori) for punto, valori in trovati.items()
                }
                for pts, trovati in punti.items()
                if int(pts) in indici and indici[int(pts)] in prova
            }
        return reti

    def da_calcolare(self, rete: str) -> list[int]:
        """I fotogrammi di prova già segnati dal coach in cui la rete non ha ancora girato. Quelli non segnati
        aspettano: senza i suoi punti non si sa chi è l'atleta, e la rete potrebbe guardare un altro."""
        fatti = self.reti_di_prova().get(rete, {})
        return [i for i in sorted(self.punti_tuoi_di_prova()) if i not in fatti]

    def registra_reti_di_prova(
        self, punti: dict[str, dict[int, dict[str, tuple]]], id_video: str | None = None
    ) -> None:
        """Quello che le reti hanno trovato nei fotogrammi di prova: prende il posto di quello di prima negli
        stessi fotogrammi. Non dipende da dove il coach mette i suoi punti: resta valido se li sposta."""
        punti = {rete: per_frame for rete, per_frame in punti.items() if per_frame}
        if not punti:
            return
        id_video = id_video or self.id_video
        pts = self.sessione.traccia(RiferimentoTraccia(id_video, "video")).pts
        voce = self.sessione.presentazione.setdefault(PAGELLA, {}).setdefault(id_video, {})
        reti = voce.setdefault("reti", {})
        for rete, per_frame in punti.items():
            dati = reti.setdefault(rete, {}).setdefault("punti", {})
            for indice, trovati in per_frame.items():
                dati[str(int(pts[int(indice)]))] = {
                    punto: [round(float(x), 2), round(float(y), 2), round(float(voto), 3)]
                    for punto, (x, y, voto) in trovati.items()
                }
        self._cambiata()

    def pagella(self) -> Pagella:
        """La pagella della camera: per ogni punto segnato nei fotogrammi di prova e ogni rete che vi ha
        girato, l'errore. In metri sul piano di moto calibrato (ogni punto sul piano del suo lato), se c'è
        la calibrazione; altrimenti in pixel."""

        def calcola() -> Pagella:
            tuoi = self.punti_tuoi_di_prova()
            reti = self.reti_di_prova()
            scheletro = self._scheletro_nella_pagella()
            if any(scheletro.values()):
                reti[DELLO_SCHELETRO] = scheletro
            return calcola_pagella(
                tuoi, reti, self._distanze_della_pagella(), {DELLO_SCHELETRO: set(PUNTI_DELLO_SCHELETRO)}
            )

        return self._ricorda(("pagella della rete",), calcola)

    def _distanze_della_pagella(self) -> Callable[[str, np.ndarray, np.ndarray], np.ndarray] | None:
        """Le distanze in metri sul piano di moto calibrato (ogni punto sul piano del suo lato); None senza
        calibrazione: allora in pixel."""
        calibrazione = self.calibrazione_di(self.id_video)
        if calibrazione is None:
            return None

        def distanze(punto: str, a: np.ndarray, b: np.ndarray) -> np.ndarray:
            in_a = self.in_metri_sul_piano(a, calibrazione, punto)
            in_b = self.in_metri_sul_piano(b, calibrazione, punto)
            return np.hypot(*(in_a - in_b).T)

        return distanze

    def errori_sui_piedi(self) -> tuple[dict[str, float], str] | None:
        """Per ogni rete che ha girato sui fotogrammi di prova, l'errore medio sui piedi (tallone, metatarso,
        punta), come nella pagella ma senza lo scheletro, che costa: per scegliere la rete. E l'unità («m» o
        «px»). None se nei fotogrammi di prova non c'è niente da confrontare."""

        def calcola() -> tuple[dict[str, float], str] | None:
            tuoi, reti = self.punti_tuoi_di_prova(), self.reti_di_prova()
            if not tuoi or not reti:
                return None
            pagella = calcola_pagella(tuoi, reti, self._distanze_della_pagella())
            piedi = {f"{base} {lato}" for base in ("tallone", "metatarso", "punta") for lato in ("dx", "sx")}
            errori = {}
            for rete in reti:
                suoi = [s.distanza for s in pagella.scarti if s.rete == rete and s.punto in piedi]
                if suoi:
                    errori[rete] = float(np.mean(suoi))
            return (errori, pagella.unita) if errori else None

        return self._ricorda(("errori sui piedi",), calcola)

    def rete_accanto(self, rete: str, indice: int | None = None) -> list[Accanto]:
        """In un fotogramma di prova, per ogni punto segnato dal coach, dove l'ha trovato la rete e di quanto
        sbaglia: per disegnarlo sul video accanto al punto del coach. Vuoto negli altri fotogrammi."""
        indice = self.indice if indice is None else indice
        reti = self.reti_di_prova()
        if rete == DELLO_SCHELETRO:
            reti[DELLO_SCHELETRO] = self._scheletro_nella_pagella()
        della_rete = reti.get(rete, {}).get(indice)
        if not della_rete:
            return []
        tuoi = self.punti_tuoi_di_prova().get(indice, {})
        distanze = {
            s.punto: s.distanza for s in self.pagella().scarti if s.rete == rete and s.frame == indice
        }
        return [
            Accanto(
                punto,
                tuoi[punto],
                (float(della_rete[punto][0]), float(della_rete[punto][1])),
                distanze[punto],
            )
            for punto in sorted(tuoi)
            if punto in della_rete and punto in distanze
        ]

    # ----------------------------------------------------------------------- il piede a due pezzi

    def appoggi_dei_piedi(self) -> list[AppoggioDelPiede]:
        """Gli appoggi dei due piedi nella camera corrente, in ordine di tempo: dagli eventi segnati,
        altrimenti dagli IMU dei piedi (come `appoggi_del_lato`)."""

        def calcola() -> tuple[AppoggioDelPiede, ...]:
            tempi = self.secondi_dei_frame()
            trovati = []
            for lato in ("dx", "sx"):
                for da, a in self.appoggi_del_lato(lato):
                    dentro = np.flatnonzero((tempi >= da - 1e-9) & (tempi <= a + 1e-9))
                    if len(dentro):
                        trovati.append((int(dentro[0]), int(dentro[-1]), lato))
            return tuple(AppoggioDelPiede(n, lato, p, u) for n, (p, u, lato) in enumerate(sorted(trovati)))

        return list(self._ricorda(("appoggi dei piedi",), calcola, TEMPI))

    def appoggio_nel_frame(
        self, indice: int | None = None, lato: str | None = None
    ) -> AppoggioDelPiede | None:
        """L'appoggio in cui cade il frame (di quel lato, se detto)."""
        indice = self.indice if indice is None else indice
        return next(
            (
                a
                for a in self.appoggi_dei_piedi()
                if a.primo <= indice <= a.ultimo and (lato is None or a.lato == lato)
            ),
            None,
        )

    def _del_coach_nell_appoggio(
        self, punto: str, appoggio: AppoggioDelPiede, solo_a_mano: bool = False
    ) -> np.ndarray:
        """Per ogni fotogramma dell'appoggio: il punto c'è ed è del coach (a mano, fermo a terra, proposta
        confermata; con `solo_a_mano` solo a mano)."""
        return np.isin(
            np.arange(appoggio.primo, appoggio.ultimo + 1), self._frame_del_coach(punto, solo_a_mano)
        )

    def _metodi_nell_appoggio(self, punto: str, appoggio: AppoggioDelPiede) -> list[str | None]:
        """Il metodo del punto in ogni fotogramma dell'appoggio in cui c'è."""
        traccia = self.traccia_punti(punto)
        if traccia is None or not len(traccia):
            return []
        pts = self.video.pts[appoggio.primo : appoggio.ultimo + 1]
        return [traccia.metodi[r] for r in np.flatnonzero(np.isin(traccia.pts, pts))]

    def appoggio_corretto(self, appoggio: AppoggioDelPiede) -> bool:
        """Metatarso e punta sono del coach in tutti i fotogrammi dell'appoggio."""
        return all(
            self._del_coach_nell_appoggio(p, appoggio).all() for p in (appoggio.metatarso, appoggio.punta)
        )

    def _dal_coach_non_proposto(self, appoggio: AppoggioDelPiede) -> bool:
        """L'appoggio è corretto e metatarso e punta li ha messi il coach: nessuno viene da una proposta."""
        return self.appoggio_corretto(appoggio) and all(
            METODO_PROPOSTA not in self._metodi_nell_appoggio(p, appoggio)
            for p in (appoggio.metatarso, appoggio.punta)
        )

    def metti_a_terra(
        self,
        punto: str,
        appoggio: AppoggioDelPiede,
        xy: tuple[float, float],
        da: int | None,
        metodo: str = METODO_A_TERRA,
    ) -> int:
        """Il punto (metatarso o punta del piede dell'appoggio) fermo a terra in tutto l'appoggio, dove il
        coach l'ha messo nel fotogramma `da`: negli altri fotogrammi diventa Dedotto, con METODO_A_TERRA, al
        posto di quello che c'era (anche di un suo tap di prima: ha chiesto che valga per tutto l'appoggio).
        Nel fotogramma `da` resta il suo tap. Una proposta confermata (`metodo` METODO_PROPOSTA, `da` None)
        lascia invece al loro posto i punti messi a mano. Ritorna quanti fotogrammi ha riempito."""
        if punto not in (appoggio.metatarso, appoggio.punta):
            raise ValueError(f"«{punto}» non è un punto a terra del piede {appoggio.lato}")
        a_mano = set(self._frame_del_coach(punto, solo_a_mano=True).tolist()) if da is None else set()
        altri = [i for i in appoggio.fotogrammi if i != da and i not in a_mano]
        if not altri:
            return 0
        traccia = self.traccia_punti(punto) or self._traccia_vuota(punto)
        pts = self.video.pts[np.array(altri)]
        xy_tutti = np.tile(np.asarray(xy, dtype=np.float64), (len(altri), 1))
        self.sessione.imposta_derivata(traccia.con_campioni(pts, xy_tutti, Provenienza.DEDOTTO, metodo))
        self._aggiungi_misure_possibili()
        self._cambiata(PUNTI)
        return len(altri)

    def togli_gli_orfani_a_terra(self) -> int:
        """Toglie metatarso e punta messi fermi a terra (o da una proposta confermata) che non stanno più in
        un appoggio del loro piede: gli eventi sono cambiati e l'appoggio si è accorciato o non c'è più. Sono
        stime, non tap del coach: fuori dall'appoggio non valgono. Ritorna quanti ne ha tolti."""

        def calcola() -> dict[str, np.ndarray]:
            orfani = {}
            for lato in ("dx", "sx"):
                dentro = np.zeros(self.n_frame, dtype=bool)
                for appoggio in self.appoggi_dei_piedi():
                    if appoggio.lato == lato:
                        dentro[appoggio.primo : appoggio.ultimo + 1] = True
                for punto in (f"metatarso {lato}", f"punta {lato}"):
                    traccia = self.traccia_punti(punto)
                    if traccia is None or not len(traccia) or traccia.fisso:
                        continue
                    stimati = np.array([m in (METODO_A_TERRA, METODO_PROPOSTA) for m in traccia.metodi])
                    if not stimati.any():
                        continue
                    frame = np.minimum(np.searchsorted(self.video.pts, traccia.pts), self.n_frame - 1)
                    via = stimati & ~dentro[frame]
                    if via.any():
                        orfani[punto] = traccia.pts[via]
            return orfani

        orfani = self._ricorda(("orfani a terra",), calcola)
        if not orfani:
            return 0
        for punto, pts in orfani.items():
            self.sessione.imposta_derivata(self.traccia_punti(punto).senza_campioni(pts))
        self._cambiata(PUNTI)
        return sum(len(pts) for pts in orfani.values())

    def _nei_fotogrammi(self, punto: str, fotogrammi: Iterable[int]) -> dict[int, tuple[float, float]]:
        """Dove sta il punto in quei fotogrammi (di chiunque sia), solo dove c'è."""
        traccia = self.traccia_punti(punto)
        if traccia is None or not len(traccia) or traccia.fisso:
            return {}
        fotogrammi = np.asarray(list(fotogrammi), dtype=np.int64)
        if not len(fotogrammi):
            return {}
        pts = self.video.pts[fotogrammi]
        righe = np.minimum(np.searchsorted(traccia.pts, pts), len(traccia) - 1)
        ci_sono = traccia.pts[righe] == pts
        return {
            int(i): (float(traccia.xy[r, 0]), float(traccia.xy[r, 1]))
            for i, r in zip(fotogrammi[ci_sono], righe[ci_sono], strict=True)
        }

    def _talloni_e_caviglie(self, appoggio: AppoggioDelPiede) -> tuple[list, list]:
        """Talloni e caviglie dell'appoggio, nei fotogrammi in cui ci sono tutti e due."""
        talloni = self._nei_fotogrammi(f"tallone {appoggio.lato}", appoggio.fotogrammi)
        caviglie = self._nei_fotogrammi(f"caviglia {appoggio.lato}", appoggio.fotogrammi)
        comuni = sorted(set(talloni) & set(caviglie))
        return [talloni[i] for i in comuni], [caviglie[i] for i in comuni]

    def forma_del_piede(self) -> FormaDelPiede | None:
        """La forma del piede a due pezzi imparata dagli appoggi corretti dal coach (non da quelli con una
        proposta confermata), dei due piedi insieme; None finché non ce ne sono abbastanza
        (`tva_core.piede.ESEMPI_MINIMI`)."""

        def calcola() -> FormaDelPiede | None:
            esempi = []
            for appoggio in self.appoggi_dei_piedi():
                if not self._dal_coach_non_proposto(appoggio):
                    continue
                metatarsi = self._nei_fotogrammi(appoggio.metatarso, appoggio.fotogrammi)
                punte = self._nei_fotogrammi(appoggio.punta, appoggio.fotogrammi)
                talloni, caviglie = self._talloni_e_caviglie(appoggio)
                if not talloni:
                    continue
                metatarso = tuple(np.median(np.array(list(metatarsi.values())), axis=0))
                punta = tuple(np.median(np.array(list(punte.values())), axis=0))
                esempi.append(Esempio(metatarso, punta, talloni, caviglie))
            return impara_la_forma(esempi)

        return self._ricorda(("forma del piede",), calcola)  # dipende dai punti e dagli appoggi (eventi)

    def proposta_per_l_appoggio(self, appoggio: AppoggioDelPiede) -> dict[str, tuple[float, float]] | None:
        """Metatarso e punta proposti per un appoggio. Dove il coach ha già messo il punto in qualche
        fotogramma dell'appoggio vale il suo (la mediana): la proposta lo allunga, non lo sostituisce, e la
        punta parte dal suo metatarso. Altrimenti dalla forma del piede e dal tallone e dalla caviglia che
        ci sono nei fotogrammi dell'appoggio. None senza forma o senza tallone e caviglia."""
        return self._ricorda(
            ("proposta del piede", appoggio.lato, appoggio.primo, appoggio.ultimo),
            lambda: self._calcola_la_proposta(appoggio),
        )

    def _calcola_la_proposta(self, appoggio: AppoggioDelPiede) -> dict[str, tuple[float, float]] | None:
        forma = self.forma_del_piede()
        if forma is None:
            return None
        suoi = {}
        for punto in (appoggio.metatarso, appoggio.punta):
            presi = self._del_coach_nell_appoggio(punto, appoggio)
            if presi.any():
                dove = self._nei_fotogrammi(punto, np.flatnonzero(presi) + appoggio.primo)
                mediana = np.median(np.array(list(dove.values())), axis=0)
                suoi[punto] = (float(mediana[0]), float(mediana[1]))
        talloni, caviglie = self._talloni_e_caviglie(appoggio)
        proposta = proponi(forma, talloni, caviglie, suoi.get(appoggio.metatarso))
        if proposta is None:
            return None
        return {
            appoggio.metatarso: suoi.get(appoggio.metatarso, proposta[0]),
            appoggio.punta: suoi.get(appoggio.punta, proposta[1]),
        }

    def accetta_la_proposta(self, appoggio: AppoggioDelPiede) -> bool:
        """La proposta per l'appoggio diventa del coach in tutto l'appoggio, con METODO_PROPOSTA: i punti
        che lui ha messo a mano restano al loro posto. False se non c'è una proposta."""
        proposta = self.proposta_per_l_appoggio(appoggio)
        if proposta is None:
            return False
        for punto, xy in proposta.items():
            self.metti_a_terra(punto, appoggio, xy, None, METODO_PROPOSTA)
        return True

    def stato_degli_appoggi(self) -> list[tuple[AppoggioDelPiede, bool]]:
        """Gli appoggi e, per ognuno, se è corretto (metatarso e punta del coach in tutti i fotogrammi)."""

        def calcola() -> tuple[tuple[AppoggioDelPiede, bool], ...]:
            return tuple((a, self.appoggio_corretto(a)) for a in self.appoggi_dei_piedi())

        return list(self._ricorda(("stato degli appoggi",), calcola))

    def lunghezze_del_piede(self, lato: str) -> tuple[float, float, str] | None:
        """Tallone-metatarso e metatarso-punta del piede di un lato, dagli appoggi corretti dal coach (non
        da proposte confermate; mediane sui loro fotogrammi), in metri sul piano se la camera è calibrata,
        altrimenti in pixel; con l'unità."""
        return self._ricorda(("lunghezze del piede", lato), lambda: self._calcola_le_lunghezze(lato))

    def _calcola_le_lunghezze(self, lato: str) -> tuple[float, float, str] | None:
        calibrazione = self.calibrazione_di(self.id_video)
        punti = {nome: [] for nome in ("tallone", "metatarso", "punta")}
        for appoggio in self.appoggi_dei_piedi():
            if appoggio.lato != lato or not self._dal_coach_non_proposto(appoggio):
                continue
            posti = {nome: self._nei_fotogrammi(f"{nome} {lato}", appoggio.fotogrammi) for nome in punti}
            for indice in sorted(set(posti["tallone"]) & set(posti["metatarso"]) & set(posti["punta"])):
                for nome in punti:
                    punti[nome].append(posti[nome][indice])
        if not punti["tallone"]:
            return None
        xy = {nome: np.array(valori, dtype=np.float64) for nome, valori in punti.items()}
        if calibrazione is not None:
            xy = {nome: self.in_metri_sul_piano(v, calibrazione, f"{nome} {lato}") for nome, v in xy.items()}
        piede = np.hypot(*(xy["tallone"] - xy["metatarso"]).T)
        dita = np.hypot(*(xy["metatarso"] - xy["punta"]).T)
        return float(np.median(piede)), float(np.median(dita)), "px" if calibrazione is None else "m"

    def _stato_del_punto(self, punto: str) -> tuple[np.ndarray, np.ndarray] | None:
        """I frame in cui il punto c'è e, per ognuno, di chi è: 0 tuo, 1 automatico, 2 della rete,
        3 della rete e stimato. None per i punti fissi e per quelli mai segnati."""
        traccia = self.traccia_punti(punto)
        if traccia is None or not len(traccia) or traccia.fisso:
            return None

        def tipo(provenienza: Provenienza, metodo: str | None) -> int:
            origine = origine_del_campione(provenienza, metodo)
            if origine == ORIGINE_RETE:
                return 3 if provenienza is Provenienza.DEDOTTO else 2
            return 0 if origine == ORIGINE_TUA else 1

        def calcola() -> tuple[np.ndarray, np.ndarray]:
            tipi = np.fromiter(
                (tipo(p, m) for p, m in zip(traccia.provenienze, traccia.metodi, strict=True)),
                dtype=np.uint8,
                count=len(traccia),
            )
            return np.searchsorted(self.video.pts, traccia.pts), tipi

        return self._ricorda_per(("stato del punto", traccia.nome), (traccia, self.video), calcola)

    def riepilogo_del_punto(self, punto: str) -> RiepilogoPunto:
        """Quanti campioni ha il punto in tutto il video, di chi sono e dove stanno."""
        stato = self._stato_del_punto(punto)
        if stato is None:
            return RiepilogoPunto(campioni=len(self.frame_con_punto(punto)))
        traccia = self.traccia_punti(punto)

        def calcola() -> RiepilogoPunto:
            frame, tipi = stato
            tagli = np.flatnonzero((np.diff(frame) != 1) | (np.diff(tipi) != 0)) + 1
            inizi, fini = np.concatenate([[0], tagli]), np.concatenate([tagli, [len(frame)]])
            copertura = tuple(
                (int(frame[i]), int(frame[j - 1]), int(tipi[i])) for i, j in zip(inizi, fini, strict=True)
            )
            return RiepilogoPunto(
                len(frame),
                int(np.sum(tipi == 0)),
                int(np.sum(tipi >= 2)),
                int(np.sum(tipi == 3)),
                copertura,
            )

        return self._ricorda_per(("riepilogo del punto", traccia.nome), (traccia, self.video), calcola)

    def striscia_del_corpo(self) -> StrisciaCorpo | None:
        """I punti del corpo riconosciuti nella camera corrente, per la linea del tempo. None se la
        rete qui non ha mai lavorato."""

        def calcola() -> StrisciaCorpo | None:
            registro = self.corpo_riconosciuto()
            n = self.n_frame
            rete, stimati, tuoi = np.zeros(n, np.int64), np.zeros(n, np.int64), np.zeros(n, dtype=bool)
            for punto in DA_HALPE26.values():
                stato = self._stato_del_punto(punto)
                if stato is None:
                    continue
                frame, tipi = stato
                rete += np.bincount(frame[tipi >= 2], minlength=n)
                stimati += np.bincount(frame[tipi == 3], minlength=n)
                tuoi[frame[tipi == 0]] = True
            if registro is None and not rete.any():
                return None
            classe = np.where(rete > 0, 1 + (stimati >= QUOTA_STIMATI * rete), 0)
            tagli = np.flatnonzero(np.diff(classe) != 0) + 1
            inizi, fini = np.concatenate([[0], tagli]), np.concatenate([tagli, [n]])
            tratti = tuple(
                (int(i), int(j - 1), bool(classe[i] == 2))
                for i, j in zip(inizi, fini, strict=True)
                if classe[i]
            )
            dubbi = self.dubbi()
            return StrisciaCorpo(
                tratti,
                tuple((d.dubbio.primo, d.dubbio.ultimo) for d in dubbi if d.aperto),
                tuple(np.flatnonzero(tuoi).tolist()),
                (registro or {}).get("modello", ""),
                sum(not d.aperto for d in dubbi),
            )

        return self._ricorda(("striscia del corpo",), calcola, PUNTI)

    @staticmethod
    def segmenti_dello_scheletro(
        punti: list[PuntoNelFrame],
    ) -> list[tuple[PuntoNelFrame, PuntoNelFrame, str]]:
        """I segmenti da disegnare fra i punti del frame, con il loro lato: solo dove almeno un estremo
        viene dalla rete, così chi segna a mano pochi punti non si ritrova linee che non ha chiesto."""
        presenti = {p.punto: p for p in punti if not p.tenuto}
        segmenti = []
        for lato in ("sx", "dx"):
            for a, b in SCHELETRO:
                primo = presenti.get(a if a == "vertice" else f"{a} {lato}")
                secondo = presenti.get(f"{b} {lato}")
                if primo is None or secondo is None:
                    continue
                if ORIGINE_RETE in (primo.origine, secondo.origine):
                    segmenti.append((primo, secondo, lato))
        return segmenti

    def punti_nel_frame(self, indice: int | None = None) -> list[PuntoNelFrame]:
        pts = int(self.video.pts[self.indice if indice is None else indice])
        visibili = []
        for punto in self.tutti_i_punti:
            traccia = self.traccia_punti(punto)
            if traccia is None:
                continue
            dove = np.flatnonzero(traccia.pts == pts) if not traccia.fisso else np.arange(len(traccia))
            if len(dove):
                i = int(dove[0])
                x, y = traccia.xy[i]
                origine = origine_del_campione(traccia.provenienze[i], traccia.metodi[i])
                visibili.append(
                    PuntoNelFrame(
                        punto, float(x), float(y), traccia.provenienze[i], traccia.fisso, origine=origine
                    )
                )
        return visibili

    def frame_con_punto(self, punto: str) -> np.ndarray:
        traccia = self.traccia_punti(punto)
        if traccia is None:
            return np.empty(0, dtype=np.int64)
        if traccia.fisso and len(traccia):
            return np.arange(self.n_frame)  # vale in tutti i frame
        return np.searchsorted(self.video.pts, traccia.pts)

    # ----------------------------------------------------------------------- misure

    def _misure_di_tutte_le_camere(self) -> set[str]:
        """I nomi visibili delle misure della sessione, di qualunque camera siano."""
        nomi: set[str] = set()
        for id_video in self.video_della_sessione:
            prefisso = f"{id_video}:"
            nomi |= {n.removeprefix(prefisso) for n in self.sessione.misure if n.startswith(prefisso)}
        return nomi

    def _aggiungi_misure_possibili(self) -> None:
        prima = self._misure_di_tutte_le_camere()
        lati = ("dx", "sx")
        candidate = [
            (f"{nome} {lato}", operazione, tuple(self.nome_traccia(f"{p} {lato}") for p in parti), parametri)
            for nome, operazione, parti, parametri in MISURE_PER_LATO
            for lato in lati
        ]
        candidate += [
            (nome, operazione, tuple(self.nome_traccia(p) for p in punti), parametri)
            for nome, operazione, punti, parametri in MISURE_BILATERALI
        ]
        candidate += [
            (
                f"{nome} {lato}",
                operazione,
                tuple(
                    self.nome_centro_di_massa if p == CENTRO_DI_MASSA else self.nome_traccia(f"{p} {lato}")
                    for p in parti
                ),
                parametri,
            )
            for nome, operazione, parti, parametri in MISURE_CON_CENTRO_DI_MASSA
            for lato in lati
        ]
        esistenti = set(self.sessione.derivate) | set(self.sessione.punti_calcolati)
        nuove = []
        for nome, operazione, ingredienti, parametri in candidate:
            nome_completo = self.nome_misura(nome)
            if nome_completo not in self.sessione.misure and all(i in esistenti for i in ingredienti):
                self.sessione.imposta_misura(nome_completo, Ricetta(operazione, ingredienti, dict(parametri)))
                nuove.append(nome_completo)
        if nuove and self.id_video in self.sessione.presentazione.get("corpo", {}):
            # Con i punti della rete il video si riempirebbe di archi e numeri: delle misure nuove nascono
            # accese solo quelle del tipo di analisi («quelli del tipo»), le altre si accendono con l'occhio
            # nella scheda Misure. Con i punti messi a mano resta la regola di partenza (sessione 02, §11).
            del_tipo = set(self.angoli_del_tipo())
            regole = self.sessione.presentazione.setdefault("visibilita", {})
            for chiave in self.nomi_misure():
                # La regola vale per tutte le camere: una misura che c'era già su un'altra resta com'era.
                if self.nome_misura(chiave) in nuove and chiave not in del_tipo and chiave not in prima:
                    regole.setdefault(f"misura:{chiave}", Visibilita(Durata.MAI).in_dict())

    # ----------------------------------------------------------------------- misure libere

    # ----------------------------------------------------------------------- calibrazione

    def ricetta_calibrazione(self, piano: Piano) -> RicettaCalibrazione | None:
        return self.sessione.calibrazioni.get((self.madre, piano))

    def _ricetta_da_righe(
        self, piano: Piano, riferimenti: list[tuple[str, float, float, bool]]
    ) -> RicettaCalibrazione:
        for punto, *_ in riferimenti:
            if punto not in self.vocabolario_liberi.fissi:
                raise ValueError(f"{punto!r}: i riferimenti devono essere punti liberi fissi")
        if len({p for p, *_ in riferimenti}) != len(riferimenti):
            raise ValueError("ogni punto fisso può comparire una volta sola")
        riferimenti_ = tuple(
            Riferimento(self.nome_traccia(p), (float(x), float(y)), bool(c)) for p, x, y, c in riferimenti
        )
        return RicettaCalibrazione(self.madre, piano, riferimenti_)

    def imposta_calibrazione(self, piano: Piano, riferimenti: list[tuple[str, float, float, bool]]) -> None:
        """Riferimenti: (punto fisso, x in metri, y in metri, di controllo)."""
        self.sessione.imposta_calibrazione(self._ricetta_da_righe(piano, riferimenti))
        self.modificata = True

    def prova_calibrazione(
        self, piano: Piano, riferimenti: list[tuple[str, float, float, bool]]
    ) -> Calibrazione:
        """Stima senza salvare, per verificare i riferimenti prima di confermarli."""
        punti = {n: t for n, t in self.sessione.derivate.items() if isinstance(t, TracciaPunti)}
        return stima_calibrazione(self._ricetta_da_righe(piano, riferimenti), punti)

    def righe_calibrazione(self, piano: Piano) -> list[tuple[str, float, float, bool]]:
        ricetta = self.ricetta_calibrazione(piano)
        if ricetta is None:
            return []
        prefisso = f"{self.id_video}:{ID_PUNTI_LIBERI}:"
        return [(r.traccia.removeprefix(prefisso), *r.reale, r.controllo) for r in ricetta.riferimenti]

    def rimuovi_calibrazione(self, piano: Piano) -> None:
        self.sessione.calibrazioni.pop((self.madre, piano), None)
        self.modificata = True

    def calibrazione(self, piano: Piano) -> Calibrazione | None:
        """La calibrazione valida del piano, oppure None (assente o da completare)."""
        try:
            return self.sessione.calibrazione(self.madre, piano)
        except ErroreCalibrazione:
            return None

    # ----------------------------------------------------------------------- la prospettiva

    def prospettiva(self, id_video: str | None = None) -> Prospettiva | None:
        """Dove sta la camera, per riportare i punti del lato vicino e del lato lontano sul loro piano
        (`tva_core.prospettiva`); None se non si sa o se nel tipo di analisi non vale."""
        return self.sessione.prospettiva(RiferimentoTraccia(id_video or self.id_video, "video"))

    def stato_della_prospettiva(self, id_video: str | None = None) -> tuple[Prospettiva | None, str]:
        """La prospettiva e il messaggio per il coach: che cosa manca, o perché una fonte è stata scartata."""
        return self.sessione.stato_della_prospettiva(RiferimentoTraccia(id_video or self.id_video, "video"))

    def profondita_del_punto(
        self, punto: str, prospettiva: Prospettiva, id_video: str | None = None
    ) -> float:
        """A che profondità sta un punto: i punti del corpo che si muovono hanno quella del loro lato,
        quelli della scena (riferimenti, punti fissi, punti liberi) stanno sul piano."""
        id_video = id_video or self.id_video
        traccia = self.sessione.derivate.get(f"{id_video}:{self.vocabolario_di(punto).id}:{punto}")
        if (
            not isinstance(traccia, TracciaPunti)
            or traccia.fisso
            or traccia.vocabolario != VOCABOLARIO_MANUALE.id
        ):
            return 0.0
        return profondita(traccia.punto, prospettiva.verso)

    def in_metri_sul_piano(
        self,
        xy: np.ndarray,
        calibrazione: Calibrazione,
        punti: str | Sequence[str | Sequence[str]],
        id_video: str | None = None,
    ) -> np.ndarray:
        """Pixel di punti in metri sul piano calibrato, come `Sessione.sul_piano`: sul piano della corsa i
        punti del corpo tornano sul piano del loro lato. `punti`: di che punto è ogni riga di `xy` (una riga
        può essere la media di più punti, come le due anche; nessuno per un punto della scena), oppure un
        nome solo per tutte le righe."""
        metri = calibrazione.in_metri(np.asarray(xy, dtype=np.float64).reshape(-1, 2))
        prospettiva = self.sessione.prospettiva_del_piano(calibrazione)
        if prospettiva is None or not len(metri):
            return metri
        righe = [punti] * len(metri) if isinstance(punti, str) else list(punti)
        if len(righe) != len(metri):
            raise ValueError("serve un punto per ogni riga")
        z, gia = np.zeros(len(righe)), {}  # gia: la profondità di ogni gruppo di nomi, fatta una volta
        for i, riga in enumerate(righe):
            nomi = (riga,) if isinstance(riga, str) else tuple(riga)
            if nomi and nomi not in gia:
                gia[nomi] = float(
                    np.mean([self.profondita_del_punto(nome, prospettiva, id_video) for nome in nomi])
                )
            z[i] = gia.get(nomi, 0.0)
        return prospettiva.nello_spazio(metri, z)

    # ----------------------------------------------------------------------- profilo ottico

    @property
    def profilo_ottico(self) -> ProfiloOttico | None:
        return self.sessione.profili_ottici.get(self.id_video)

    def imposta_profilo_ottico(self, profilo: ProfiloOttico | None) -> None:
        """Copia nella sessione il profilo della libreria; None lo toglie. Tutto si ricalcola."""
        self.sessione.imposta_profilo_ottico(self.id_video, profilo)
        self.modificata = True

    def compatibile(self, profilo: ProfiloOttico | None) -> bool:
        return profilo is not None and profilo.vale_per(self.video.larghezza, self.video.altezza)

    @property
    def stato_profilo_ottico(self) -> str:
        profilo = self.profilo_ottico
        if profilo is None:
            return "nessuno: la distorsione dell'obiettivo non è corretta"
        errore = profilo.errore_riproiezione_px.valore
        return f"{profilo.descrizione or 'profilo'} (riproiezione {errore:.2f} px)"

    def stato_calibrazione(self, piano: Piano) -> str:
        if self.ricetta_calibrazione(piano) is None:
            return "non impostata"
        try:
            calibrazione = self.sessione.calibrazione(self.madre, piano)
        except ErroreCalibrazione as errore:
            return f"da completare: {errore}"
        usati = len(calibrazione.residui_m)
        controlli = len(calibrazione.errori_controllo_m)
        punti = f"{usati} punti" + (f" + {controlli} di controllo" if controlli else "")
        if not calibrazione.quantificata:
            return f"{punti}, margine non quantificato"
        return f"{punti}, errore {calibrazione.errore_m * 100:.1f} cm"

    def aggiungi_misura_libera(
        self, nome: str, tipo: TipoMisura, punti: list[str], piano: str | None = None
    ) -> str:
        """Una misura definita dal coach: si ricalcola in ogni frame in cui ci sono i suoi punti.

        `piano`: None (piano di moto se calibrato, altrimenti pixel), "terreno" o "immagine".
        """
        nome = nome.strip()
        nome_completo = self.nome_misura(PREFISSO_LIBERA + nome)
        if not nome or nome_completo in self.sessione.misure:
            raise ValueError(f"nome non valido o già usato: {nome!r}")
        if len(punti) != len(tipo.ruoli):
            raise ValueError(f"servono {len(tipo.ruoli)} punti")
        for punto in punti:
            if punto != CENTRO_DI_MASSA and self.traccia_punti(punto) is None:
                self.sessione.imposta_derivata(self._traccia_vuota(punto))  # si toccherà dopo
        ingredienti = tuple(self.nome_traccia(p) for p in punti)
        parametri = dict(tipo.parametri) | ({"piano": piano} if piano else {})
        self.sessione.imposta_misura(nome_completo, Ricetta(tipo.operazione, ingredienti, parametri))
        self.modificata = True
        return nome

    def nomi_misure(self) -> list[str]:
        """Tutte le misure del video, con il nome visibile (le libere con il prefisso "misura: ")."""
        prefisso = f"{self.id_video}:"
        return sorted(n.removeprefix(prefisso) for n in self.sessione.misure if n.startswith(prefisso))

    def misure_libere(self) -> list[str]:
        prefisso = self.nome_misura(PREFISSO_LIBERA)
        return sorted(n.removeprefix(prefisso) for n in self.sessione.misure if n.startswith(prefisso))

    def rimuovi_misura_libera(self, nome: str) -> None:
        del self.sessione.misure[self.nome_misura(PREFISSO_LIBERA + nome)]
        self.sessione.presentazione.get("visibilita", {}).pop(f"misura:{PREFISSO_LIBERA}{nome}", None)
        self._dimentica_quando(PREFISSO_LIBERA + nome)
        self.modificata = True

    def serie(self, nome_visibile: str) -> list[tuple[int, float, float, str, Provenienza]]:
        """La misura frame per frame: indice, tempo dal primo frame (ms), valore, unità, provenienza."""
        nome = self.nome_misura(nome_visibile)
        if self._in_attesa(nome):
            return []
        misura = self._misura_calcolata(nome)
        if isinstance(misura, ErroreCalibrazione):
            return []
        indici = np.searchsorted(self.video.pts, misura.pts)
        return [
            (int(i), self.tempo_ms(int(i)), float(v), misura.unita, p)
            for i, v, p in zip(indici, misura.valori, misura.provenienze, strict=True)
        ]

    def esporta_csv(self, nome_visibile: str, percorso: Path) -> int:
        """Formato italiano: punto e virgola come separatore, virgola decimale. Restituisce le righe."""
        righe = self.serie(nome_visibile)
        with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
            scrittore = csv.writer(file, delimiter=";")
            scrittore.writerow(["frame", "tempo_ms", nome_visibile, "unita", "provenienza"])
            for indice, tempo, valore, unita, provenienza in righe:
                numero = f"{valore:.3f}".replace(".", ",")
                scrittore.writerow([indice + 1, f"{tempo:.3f}".replace(".", ","), numero, unita, provenienza])
        return len(righe)

    # ----------------------------------------------------------------------- centro di massa

    @property
    def nome_centro_di_massa(self) -> str:
        return f"{self.id_video}:{CENTRO_DI_MASSA}"

    @property
    def modello(self) -> str | None:
        ricetta = self.sessione.punti_calcolati.get(self.nome_centro_di_massa)
        return None if ricetta is None else ricetta.modello

    def scegli_modello(self, id_modello: str) -> None:
        """Modello antropometrico del centro di massa, a scelta del coach (sessione 02, §9).

        Il modello è dell'atleta, non della camera: vale per tutte le camere della sessione.
        """
        modello = MODELLI[id_modello]
        for id_video in self.video_della_sessione:
            tracce = {p: f"{id_video}:{self.vocabolario_di(p).id}:{p}" for p in sorted(modello.punti)}
            nome = f"{id_video}:{CENTRO_DI_MASSA}"
            self.sessione.punti_calcolati.pop(nome, None)
            madre = RiferimentoTraccia(id_video, "video")
            self.sessione.imposta_punto_calcolato(nome, RicettaCentroDiMassa(id_modello, madre, tracce))
        self._aggiungi_misure_possibili()
        self.modificata = True

    def _ricorda_per(self, chiave: tuple, oggetti: tuple, calcola):
        """Il risultato di `calcola()` finché gli oggetti da cui dipende sono gli stessi. Proprio gli
        stessi, non solo uguali: tracce, ricette e calibrazioni non si modificano mai, si sostituiscono;
        così segnare un punto rifà solo i calcoli che lo usano."""
        voce = self._per_oggetti.get(chiave)
        if (
            voce is None
            or len(voce[0]) != len(oggetti)
            or any(a is not b for a, b in zip(voce[0], oggetti, strict=True))
        ):
            voce = (oggetti, calcola())
            self._per_oggetti[chiave] = voce
        return voce[1]

    def _tracce_del_punto_calcolato(self, nome: str) -> tuple:
        """Da che cosa nasce un punto calcolato: la sua ricetta e le tracce dei punti del modello."""
        ricetta = self.sessione.punti_calcolati[nome]
        return (
            ricetta,
            *(self.sessione.per_le_misure(traccia) for traccia in sorted(ricetta.tracce.values())),
        )

    def _punto_calcolato(self, nome: str) -> TracciaPunti:
        """Un punto calcolato (il centro di massa) in tutta la prova: lo chiedono ogni disegno e ogni
        spostamento, si ricalcola solo quando cambia un punto del suo modello."""
        return self._ricorda_per(
            ("punto calcolato", nome),
            self._tracce_del_punto_calcolato(nome),
            lambda: self.sessione.calcola_punto(nome),
        )

    def _traccia_della_sessione(self, nome: str) -> TracciaPunti:
        """Come `Sessione.traccia_punti`, senza ricalcolare il centro di massa."""
        if nome in self.sessione.punti_calcolati:
            return self._punto_calcolato(nome)
        return self.sessione.traccia_punti(nome)

    def centro_di_massa_nel_frame(self, indice: int | None = None) -> PuntoNelFrame | None:
        if self.modello is None:
            return None
        traccia = self._punto_calcolato(self.nome_centro_di_massa)
        pts = int(self.video.pts[self.indice if indice is None else indice])
        dove = np.flatnonzero(traccia.pts == pts)
        if not len(dove):
            return None
        x, y = traccia.xy[int(dove[0])]
        return PuntoNelFrame(CENTRO_DI_MASSA, float(x), float(y), traccia.provenienze[int(dove[0])])

    def c_e_il_centro_di_massa(self) -> bool:
        """In almeno un fotogramma di questa camera."""
        return self.modello is not None and len(self._punto_calcolato(self.nome_centro_di_massa)) > 0

    def punti_mancanti_al_modello(self, indice: int | None = None) -> list[str]:
        """Punti che il modello richiede e che mancano nel frame (anche e spalle si sostituiscono)."""
        if self.modello is None:
            return []
        presenti = {p.punto for p in self.punti_nel_frame(indice)}
        mancanti = set()
        for segmento in MODELLI[self.modello].segmenti:
            for riferimento in (segmento.origine, segmento.fine):
                if riferimento is not None and not presenti & set(riferimento.nomi):
                    mancanti.add(riferimento.nomi[0])
        return sorted(mancanti, key=self.vocabolario.punti.index)

    @property
    def orientamento(self) -> Orientamento | None:
        return self.sessione.orientamenti.get(self.madre)

    def dichiara_verso(self, verso: Verso) -> None:
        """Verso di corsa dichiarato dal coach, con la camera in bolla (verticale dello schermo)."""
        self.sessione.imposta_orientamento(self.madre, Orientamento.dichiarato(verso))
        self.modificata = True

    def misure_senza_orientamento(self) -> int:
        """Quante misure attendono il verso di corsa per essere calcolate."""
        if self.orientamento is not None:
            return 0
        prefisso = f"{self.id_video}:"
        return sum(1 for n in self.sessione.misure if n.startswith(prefisso) and self._in_attesa(n))

    def _in_attesa(self, nome_completo: str) -> bool:
        """Misure con segno sul piano dell'immagine: servono il verso di corsa e la verticale."""
        ricetta = self.sessione.misure[nome_completo]
        return (
            ricetta.orientata
            and self.orientamento is None
            and self.sessione.piano_della_misura(nome_completo) is None
        )

    def _ingredienti_della_misura(self, nome: str) -> tuple:
        """Tutto quello da cui dipende il valore di una misura: la ricetta, le tracce dei suoi punti (per
        il centro di massa, quelle del modello), il video, il verso di corsa, il profilo ottico, la
        prospettiva, le calibrazioni dei piani con i loro punti di riferimento."""
        sessione = self.sessione
        ricetta = sessione.misure[nome]
        oggetti: list[object] = [ricetta]
        madre = None
        for ingrediente in ricetta.ingredienti:
            if ingrediente in sessione.punti_calcolati:
                oggetti.extend(self._tracce_del_punto_calcolato(ingrediente))
                madre = madre or sessione.punti_calcolati[ingrediente].madre
            else:
                traccia = sessione.per_le_misure(ingrediente)  # lo scheletro, se c'è
                oggetti.append(traccia)
                madre = madre or getattr(traccia, "madre", None)
        if madre is not None:
            oggetti += [
                sessione.traccia(madre),
                sessione.orientamenti.get(madre),
                sessione.profili_ottici.get(madre.sorgente),
                sessione.prospettiva(madre),
            ]
            for piano in Piano:
                calibrazione = sessione.calibrazioni.get((madre, piano))
                oggetti.append(calibrazione)
                if calibrazione is not None:
                    oggetti.extend(sessione.derivate.get(r.traccia) for r in calibrazione.riferimenti)
        return tuple(oggetti)

    def _misura_calcolata(self, nome: str) -> TracciaMisura | ErroreCalibrazione:
        """La misura in tutta la prova, o l'errore di calibrazione che la impedisce: si ricalcola solo
        quando cambia uno dei suoi punti (o la calibrazione, il verso, il profilo ottico)."""

        def calcola() -> TracciaMisura | ErroreCalibrazione:
            try:
                return self.sessione.calcola_misura(nome)
            except ErroreCalibrazione as errore:
                return errore

        return self._ricorda_per(("misura", nome), self._ingredienti_della_misura(nome), calcola)

    def _misure_calcolabili(self) -> list[tuple[str, Ricetta, TracciaMisura]]:
        """(chiave, ricetta, misura in tutta la prova) delle misure della camera corrente."""

        def calcola() -> list[tuple[str, Ricetta, TracciaMisura]]:
            prefisso = f"{self.id_video}:"
            trovate = []
            for nome in sorted(self.sessione.misure):
                if not nome.startswith(prefisso) or self._in_attesa(nome):
                    continue
                misura = self._misura_calcolata(nome)
                if isinstance(misura, ErroreCalibrazione):
                    continue  # misura sul terreno senza calibrazione del terreno completa
                trovate.append((nome.removeprefix(prefisso), self.sessione.misure[nome], misura))
            return trovate

        return self._ricorda(("misure calcolabili",), calcola, PUNTI)

    def _misura_al_campione(self, chiave, ricetta, misura, riga: int, tenuta: bool = False) -> MisuraNelFrame:
        pts = int(misura.pts[riga])
        punti = []
        for ingrediente in ricetta.ingredienti:
            traccia = self._traccia_della_sessione(ingrediente)
            x, y = traccia.xy[0 if traccia.fisso else int(np.searchsorted(traccia.pts, pts))]
            punti.append((float(x), float(y)))
        return MisuraNelFrame(
            chiave.removeprefix(PREFISSO_LIBERA),
            float(misura.valori[riga]),
            misura.unita,
            misura.provenienze[riga],
            tuple(punti),
            ricetta,
            libera=chiave.startswith(PREFISSO_LIBERA),
            tenuta=tenuta,
            chiave=chiave,
            piano=misura.piano,
        )

    def misure_nel_frame(self, indice: int | None = None) -> list[MisuraNelFrame]:
        """Le misure che esistono in questo frame: sono dati."""
        pts = int(self.video.pts[self.indice if indice is None else indice])
        risultati = []
        for chiave, ricetta, misura in self._misure_calcolabili():
            dove = np.flatnonzero(misura.pts == pts)
            if len(dove):
                risultati.append(self._misura_al_campione(chiave, ricetta, misura, int(dove[0])))
        return risultati

    def misure_da_mostrare(self, indice: int | None = None) -> list[MisuraNelFrame]:
        """Le misure da disegnare nel frame, comprese quelle tenute dalla regola di visibilità."""
        indice = self.indice if indice is None else indice
        risultati = []
        for chiave, ricetta, misura in self._misure_calcolabili():
            if not self.si_vede_adesso(chiave, indice):  # nell'appoggio, a tratti
                continue
            campioni = np.searchsorted(self.video.pts, misura.pts)
            scelta = self._scegli(f"misura:{chiave}", campioni, indice)
            if scelta is not None:
                riga = int(np.flatnonzero(campioni == scelta[0])[0])
                risultati.append(self._misura_al_campione(chiave, ricetta, misura, riga, tenuta=scelta[1]))
        return risultati

    # ----------------------------------------------------------------------- disegni

    def disegni(self) -> list[Disegno]:
        """I disegni del video corrente, nell'ordine in cui sono stati fatti."""
        return [d for d in self.sessione.disegni.values() if d.video == self.id_video]

    def aggiungi_disegno(
        self,
        tipo: TipoDisegno,
        punti: list[tuple[float, float]],
        ancore: list[str | None] | None = None,
        stile: Stile | None = None,
        testo: str = "",
    ) -> Disegno:
        """Un disegno nel frame corrente. Si vede solo in questo frame; se segue i punti del corpo,
        sempre (si cambia dopo)."""
        ancore = tuple(ancore or ())
        agganciato = any(ancore)
        n = 1
        while f"d{n}" in self.sessione.disegni:
            n += 1
        disegno = Disegno(
            id=f"d{n}",
            tipo=tipo,
            video=self.id_video,
            punti=tuple((float(x), float(y)) for x, y in punti),
            ancore=ancore if agganciato else (),
            frame=self.indice,
            da=None if agganciato else self.indice,
            a=None if agganciato else self.indice,
            stile=stile or Stile(spessore=self.spessore_predefinito()),
            testo=testo,
        )
        self.sessione.disegni[disegno.id] = disegno
        self._cambiata()
        return disegno

    def spessore_predefinito(self) -> float:
        """4 pixel su un video a 1080 righe, in proporzione sugli altri: a schermo si vede uguale."""
        return round(max(2.0, 4.0 * min(self.video.larghezza, self.video.altezza) / 1080), 1)

    def modifica_disegno(self, id_disegno: str, **modifiche: Any) -> Disegno:
        disegno = self.sessione.disegni[id_disegno].con(**modifiche)
        self.sessione.disegni[id_disegno] = disegno
        if "da" in modifiche or "a" in modifiche:  # da che fotogramma a che fotogramma: al posto della regola
            self._dimentica_quando(cosa_disegno(id_disegno))
        self._cambiata()
        return disegno

    def togli_disegno(self, id_disegno: str) -> None:
        del self.sessione.disegni[id_disegno]
        self._dimentica_quando(cosa_disegno(id_disegno))  # il numero si riusa: la regola no
        self._cambiata()

    def prossimo_numero(self) -> int:
        numeri = [int(d.testo) for d in self.disegni() if d.tipo is TipoDisegno.NUMERO and d.testo.isdigit()]
        return max(numeri, default=0) + 1

    def valore_disegno(
        self, tipo: TipoDisegno, punti, ancore: Sequence[str | None] | None = None
    ) -> ValoreDisegno | None:
        """Con il piano di moto calibrato in gradi e metri veri, altrimenti nel piano dell'immagine.
        `ancore`: il punto del corpo a cui è agganciato ogni vertice, che torna sul piano del suo lato.

        Senza calibrazione la verticale è quella dello schermo: i vertici passano dal frame codificato
        all'immagine ruotata come si vede."""
        calibrazione = self.calibrazione(Piano.MOTO)
        if calibrazione is not None:
            nomi = [() if a is None else a for a in (ancore or [None] * len(punti))]
            return valore_del_disegno(tipo, punti, lambda xy: self.in_metri_sul_piano(xy, calibrazione, nomi))
        if tipo is TipoDisegno.INCLINAZIONE:
            quarti = self.quarti_vista()
            larghezza, altezza = self.video.larghezza, self.video.altezza
            punti = [a_schermo(x, y, larghezza, altezza, quarti) for x, y in punti]
        return valore_del_disegno(tipo, punti)

    def disegno_nel_frame(
        self, disegno: Disegno, indice: int | None = None, posizioni: dict[str, PuntoNelFrame] | None = None
    ) -> DisegnoNelFrame | None:
        """Il disegno con i vertici agganciati dove stanno i loro punti; None se un punto non c'è."""
        if posizioni is None:
            posizioni = {p.punto: p for p in self.punti_da_mostrare(indice)}
        punti, tenuto = [], False
        for vertice, xy in enumerate(disegno.punti):
            ancora = disegno.ancora(vertice)
            if ancora is None:
                punti.append(xy)
            elif (punto := posizioni.get(ancora)) is not None:
                punti.append((punto.x, punto.y))
                tenuto = tenuto or punto.tenuto
            else:
                return None
        valore = None
        if disegno.tipo in DISEGNI_DI_MISURA:
            valore = self.valore_disegno(disegno.tipo, punti, [disegno.ancora(v) for v in range(len(punti))])
        return DisegnoNelFrame(disegno, tuple(punti), valore, tenuto)

    def disegni_da_mostrare(self, indice: int | None = None) -> list[DisegnoNelFrame]:
        """I disegni visibili nel frame; quelli agganciati solo se ci sono i loro punti."""
        indice = self.indice if indice is None else indice
        posizioni = {p.punto: p for p in self.punti_da_mostrare(indice)}
        visibili = (d for d in self.disegni() if self.disegno_visibile(d, indice))
        return [n for d in visibili if (n := self.disegno_nel_frame(d, indice, posizioni)) is not None]

    def disegno_visibile(self, disegno: Disegno, indice: int) -> bool:
        """Dentro i suoi fotogrammi, e secondo la sua regola se ne ha una (intorno a un evento, a tratti…)."""
        chiave = cosa_disegno(disegno.id)
        if self.ha_una_regola(chiave):
            return self.si_vede_adesso(chiave, indice)
        return disegno.visibile_in(indice)

    def dove_si_vede(self, disegno: Disegno) -> int:
        """Un fotogramma in cui il disegno c'è: quello in cui è stato fatto, o il più vicino."""
        suo = min(max(disegno.frame, 0), self.n_frame - 1)  # il suo può essere fuori: il video è ritagliato
        if self.disegno_visibile(disegno, suo):
            return suo
        visibili = [i for i in range(self.n_frame) if self.disegno_visibile(disegno, i)]
        return min(visibili, key=lambda i: abs(i - suo), default=suo)

    def appoggio_attorno(self, indice: int | None = None) -> tuple[int, int] | None:
        """Dal contatto allo stacco dell'appoggio in corso nel frame, dagli eventi segnati."""
        indice = self.indice if indice is None else indice
        eventi = [(i, etichetta_standard(e)) for i, e in self.eventi()]
        contatti = [(i, e.split()[-1]) for i, e in eventi if e.startswith("contatto ") and i <= indice]
        if not contatti:
            return None
        inizio, lato = max(contatti)
        stacchi = [i for i, e in eventi if e == f"stacco {lato}" and i > inizio]
        if not stacchi or min(stacchi) < indice:
            return None
        return inizio, min(stacchi)

    def misura_dal_disegno(self, tipo: TipoDisegno, punti: list[str]) -> tuple[str, bool]:
        """Un angolo o una distanza tracciati sui punti del corpo diventano una misura libera.

        Restituisce il nome visibile e se è nuova: se una misura dello stesso tipo sugli stessi punti
        c'è già (anche fra quelle standard, come l'angolo interno del ginocchio), si usa quella."""
        tipo_misura = next(t for t in TIPI_MISURA_LIBERA if t.etichetta == MISURA_DAL_DISEGNO[tipo])
        ingredienti = tuple(self.nome_traccia(p) for p in punti)
        stessi = {ingredienti, ingredienti[::-1]}  # un angolo o una distanza letti al contrario
        prefisso = f"{self.id_video}:"
        for nome, ricetta in self.sessione.misure.items():
            if (
                nome.startswith(prefisso)
                and ricetta.operazione is tipo_misura.operazione
                and tuple(ricetta.ingredienti) in stessi
                and not ricetta.parametri.get("solo_disegno")
            ):
                return nome.removeprefix(prefisso), False
        base = f"angolo {punti[1]}" if tipo is TipoDisegno.ANGOLO else f"distanza {punti[0]} - {punti[1]}"
        nome, n = base, 2
        while self.nome_misura(PREFISSO_LIBERA + nome) in self.sessione.misure:
            nome, n = f"{base} ({n})", n + 1
        self.aggiungi_misura_libera(nome, tipo_misura, punti)
        return PREFISSO_LIBERA + nome, True

    # ----------------------------------------------------------------------- come si vede il video

    def _vista_video(self, id_video: str | None) -> dict:
        return self.sessione.presentazione.get("vista_video", {}).get(id_video or self.id_video, {})

    def quarti_vista(self, id_video: str | None = None) -> int:
        """Quarti di giro a schermo: quelli dei metadati del video più quelli scelti con «Ruota 90°»."""
        traccia = self.sessione.traccia(RiferimentoTraccia(id_video or self.id_video, "video"))
        return (
            quarti_di_giro(traccia.rotazione_gradi) + int(self._vista_video(id_video).get("quarti", 0))
        ) % 4

    def specchio(self, id_video: str | None = None) -> bool:
        """Il video si vede specchiato (destra e sinistra scambiate): solo a schermo e nelle esportazioni."""
        return bool(self._vista_video(id_video).get("specchio", False))

    def _cambia_vista_video(self, id_video: str | None, **valori) -> None:
        tutte = self.sessione.presentazione.setdefault("vista_video", {})
        dati = {**tutte.get(id_video or self.id_video, {}), **valori}
        tutte[id_video or self.id_video] = dati
        self.modificata = True

    def ruota_vista(self, id_video: str | None = None) -> None:
        """Un quarto di giro in senso orario in più. I punti restano nel frame codificato."""
        quarti = int(self._vista_video(id_video).get("quarti", 0))
        self._cambia_vista_video(id_video, quarti=(quarti - 1) % 4)

    def specchia_vista(self, id_video: str | None = None) -> None:
        self._cambia_vista_video(id_video, specchio=not self.specchio(id_video))

    # ----------------------------------------------------------------------- montaggio

    def secondi_camera(self, id_video: str) -> np.ndarray:
        """Il tempo della sessione (s) di ogni fotogramma di una camera."""
        with self.in_camera(id_video, 0):
            return self.secondi_dei_frame()

    def secondi_adesso(self) -> float:
        """Il tempo della sessione del fotogramma corrente."""
        return float(self.secondi_sessione(self.tempo_master_ns()))

    def _centro_in_pista(self, id_video: str) -> float | None:
        """Dove guarda la camera lungo la pista (x in metri del centro), se il piano di moto è calibrato."""
        with self.in_camera(id_video, 0):
            calibrazione = self.calibrazione(Piano.MOTO)
            if calibrazione is None:
                return None
            video = self.video
            return float(calibrazione.in_metri([[(video.larghezza - 1) / 2, (video.altezza - 1) / 2]])[0][0])

    def ruolo_proposto(self, id_video: str) -> Ruolo:
        """In fila se è calibrata su un altro tratto della pista rispetto alle altre camere calibrate;
        senza calibrazione, in fila se riprende per lo più un tempo diverso dalle altre."""
        altre = [v for v in self.video_della_sessione if v != id_video]
        if not altre:
            return Ruolo.IN_FILA
        centro = self._centro_in_pista(id_video)
        centri = [c for c in map(self._centro_in_pista, altre) if c is not None]
        if centro is not None and centri:
            return (
                Ruolo.IN_FILA if min(abs(centro - c) for c in centri) > DISTANZA_IN_FILA_M else Ruolo.ANGOLO
            )
        tempi = self.secondi_camera(id_video)
        for altra in altre:
            suoi = self.secondi_camera(altra)
            comune = min(tempi[-1], suoi[-1]) - max(tempi[0], suoi[0])
            if comune > 0.5 * min(tempi[-1] - tempi[0], suoi[-1] - suoi[0]):
                return Ruolo.ANGOLO
        return Ruolo.IN_FILA

    def ruolo_camera(self, id_video: str) -> Ruolo:
        """Il ruolo dichiarato nella finestra «Camere…», altrimenti quello proposto."""
        dichiarato = self.sessione.presentazione.get("ruoli_camere", {}).get(id_video)
        return Ruolo(dichiarato) if dichiarato else self.ruolo_proposto(id_video)

    def imposta_ruolo(self, id_video: str, ruolo: Ruolo | None) -> None:
        """None torna alla proposta automatica."""
        ruoli = self.sessione.presentazione.setdefault("ruoli_camere", {})
        if ruolo is None:
            ruoli.pop(id_video, None)
        else:
            ruoli[id_video] = str(ruolo)
        self.modificata = True

    def camere_nel_tempo(self) -> list[CameraNelTempo]:
        """Le camere sul tempo della sessione, con ruolo e posto lungo la pista."""

        def calcola() -> list[CameraNelTempo]:
            camere = []
            for numero, id_video in enumerate(self.video_della_sessione):
                centro = self._centro_in_pista(id_video)
                ordine = centro if centro is not None else float(numero)
                camere.append(
                    CameraNelTempo(
                        id_video, self.secondi_camera(id_video), self.ruolo_camera(id_video), ordine
                    )
                )
            return camere

        return self._ricorda(("camere nel tempo",), calcola)

    def _fuori_centro_nel_tempo(self, id_video: str) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """Per ogni punto seguito nella camera: tempi della sessione e distanza dal centro (0 al centro)."""
        risultato = {}
        with self.in_camera(id_video, 0):
            secondi = self.secondi_dei_frame()
            for punto in self.tutti_i_punti:
                traccia = self.traccia_punti(punto)
                if traccia is None or traccia.fisso or len(traccia) < 2:
                    continue
                indici = np.clip(np.searchsorted(self.video.pts, traccia.pts), 0, len(secondi) - 1)
                risultato[punto] = (secondi[indici], self._fuori_centro(id_video, traccia.xy))
        return risultato

    def _cambio_dal_centro(self, prima: str, dopo: str, inizio: float, fine: float) -> float | None:
        """Il primo istante, nella zona comune, in cui un punto seguito in tutte e due le camere sta
        più al centro nella camera dopo. Con più punti, la mediana."""
        da_prima, da_dopo = self._fuori_centro_nel_tempo(prima), self._fuori_centro_nel_tempo(dopo)
        istanti = []
        for punto in set(da_prima) & set(da_dopo):
            (t_a, fuori_a), (t_b, fuori_b) = da_prima[punto], da_dopo[punto]
            dentro = (t_b >= max(inizio, t_a[0])) & (t_b <= min(fine, t_a[-1]))
            if not np.any(dentro):
                continue
            meglio = fuori_b[dentro] < np.interp(t_b[dentro], t_a, fuori_a)
            if np.any(meglio):
                istanti.append(float(t_b[dentro][int(np.argmax(meglio))]))
        return float(np.median(istanti)) if istanti else None

    def cambi_automatici(self) -> dict[str, float]:
        """Da quando si vede ogni camera in fila (non la prima): dove l'atleta è più al centro della
        camera dopo; senza punti seguiti in tutte e due, a metà della zona comune."""

        def calcola() -> dict[str, float]:
            fila = sorted(
                (c for c in self.camere_nel_tempo() if c.ruolo is Ruolo.IN_FILA), key=lambda c: c.ordine
            )
            cambi = {}
            for prima, dopo in itertools.pairwise(fila):
                inizio, fine = max(prima.inizio_s, dopo.inizio_s), min(prima.fine_s, dopo.fine_s)
                if fine <= inizio:
                    cambi[dopo.id] = dopo.inizio_s
                    continue
                dal_centro = self._cambio_dal_centro(prima.id, dopo.id, inizio, fine)
                cambi[dopo.id] = dal_centro if dal_centro is not None else (inizio + fine) / 2
            return cambi

        return self._ricorda(("cambi automatici",), calcola)

    def cambi_di_camera(self, montaggio: Montaggio | None = None) -> dict[str, float]:
        """I cambi automatici, con quelli scelti a mano al loro posto."""
        montaggio = montaggio or self.montaggio
        return {**self.cambi_automatici(), **montaggio.cambi_a_mano}

    def estremi_sessione(self) -> tuple[float, float]:
        """Dal primo all'ultimo istante ripreso da una camera, nel tempo della sessione."""
        camere = self.camere_nel_tempo()
        return min(c.inizio_s for c in camere), max(c.fine_s for c in camere)

    def inquadratura_al(self, t: float, montaggio: Montaggio | None = None) -> Inquadratura:
        """Le camere che si vedono nell'istante del montaggio, con la vista del suo pezzo."""
        montaggio = montaggio or self.montaggio
        indice = montaggio.pezzo_con(t)
        vista = montaggio.pezzi[indice].vista if indice is not None else None
        return inquadratura(t, self.camere_nel_tempo(), self.cambi_di_camera(montaggio), vista)

    def _converti_montaggio(self, dati: dict) -> Montaggio | None:
        """Un montaggio del formato 0.12 (fotogrammi di una camera) sul tempo della sessione."""
        pezzi: list[Pezzo] = []
        for voce in dati.get("pezzi", []):
            if voce.get("video") not in self.video_della_sessione:
                continue
            secondi = self.secondi_camera(voce["video"])
            periodo = float(np.median(np.diff(secondi))) if len(secondi) > 1 else 1 / 30
            inizio = float(secondi[min(int(voce["inizio"]), len(secondi) - 1)])
            if voce.get("fermo_s"):
                pezzo = Pezzo(inizio, inizio, 1.0, float(voce["fermo_s"]))
            else:
                fine = float(secondi[min(int(voce["fine"]), len(secondi) - 1)]) + periodo
                pezzo = Pezzo(inizio, fine, float(voce.get("velocita", 1.0)))
            if not pezzi or pezzo.inizio_s >= pezzi[-1].fine_s - 1e-9:  # i pezzi spostati indietro si perdono
                pezzi.append(pezzo)
        return Montaggio(tuple(pezzi)) if pezzi else None

    @property
    def montaggio(self) -> Montaggio:
        """Il montaggio da esportare; senza, tutta la sessione al tempo vero."""
        da_convertire = self.sessione.presentazione.pop("montaggio_da_convertire", None)
        if da_convertire is not None and self.sessione.montaggio is None:
            self.sessione.montaggio = self._converti_montaggio(da_convertire)
        if self.sessione.montaggio is not None:
            return self.sessione.montaggio
        return Montaggio.intero(*self.estremi_sessione())

    def imposta_montaggio(self, montaggio: Montaggio | None) -> None:
        """None torna a tutta la sessione."""
        self.sessione.montaggio = montaggio
        self._cambiata()

    def finestra_segnale_sessione(
        self, id_sorgente: str, da_s: float, a_s: float
    ) -> tuple[np.ndarray, np.ndarray]:
        """Come `finestra_segnale`, ma con i tempi della sessione: vale per tutte le camere."""
        riferimento = self.sessione.traccia(RiferimentoTraccia(self.sessione.riferimento, "video"))
        origine = int(riferimento.tempi_ns[0])
        segnale = self.segnale(id_sorgente)
        estremi = self.sessione.da_master(
            id_sorgente, [origine + round(da_s * 1e9), origine + round(a_s * 1e9)]
        )
        primo = max(int(np.searchsorted(segnale.tempi_ns, estremi[0])) - 1, 0)
        ultimo = min(int(np.searchsorted(segnale.tempi_ns, estremi[1], side="right")) + 1, len(segnale))
        master, _ = self.sessione.in_master(id_sorgente, segnale.tempi_ns[primo:ultimo])
        return self.secondi_sessione(master), self._valori_da_mostrare(id_sorgente)[primo:ultimo]

    # ----------------------------------------------------------------------- ritaglio delle tracce

    def origine_ns(self) -> int:
        """L'istante zero della sessione (ns master): il primo fotogramma tenuto del riferimento."""
        riferimento = self.sessione.traccia(RiferimentoTraccia(self.sessione.riferimento, "video"))
        return int(riferimento.tempi_ns[0])

    def tracce_da_ritagliare(self, cosa: str = TUTTE) -> list[str]:
        """Le sorgenti di «tutte le tracce», «video» o «sensori»: le camere e i sensori. Le fotocellule
        no: una loro prova è già una corsa sola, e le porte si contano dal via."""
        camere = self.video_della_sessione if cosa in (TUTTE, VIDEO) else []
        sensori = [s.id for s in self.sorgenti_segnale if not self.e_fotocellula(s.id)]
        return [*camere, *(sensori if cosa in (TUTTE, SENSORI) else [])]

    def nome_registrazione(self, id_sorgente: str) -> str:
        """Come si chiama una camera o un sensore nel pannello «Ritaglia» e nei suoi messaggi."""
        if id_sorgente in self.video_della_sessione:
            return self.nome_camera(id_sorgente).split(" · ")[0]
        return id_sorgente

    def _tempi_interi(self, id_sorgente: str) -> np.ndarray:
        """I tempi locali (ns) di tutta la registrazione di una sorgente, anche della parte tagliata."""
        tracce = self.sessione.intera(id_sorgente).tracce
        return next(t for t in tracce if isinstance(t, TracciaVideo | TracciaSegnale)).tempi_ns

    def frame_del_file(self, id_video: str | None = None) -> int:
        """Quanti fotogrammi ha il file di una camera, compresi quelli tagliati."""
        return len(self._tempi_interi(id_video or self.id_video))

    def tracce_intere(self) -> list[TracciaIntera]:
        """Ogni registrazione per intero sull'orologio della sessione, con la parte su cui si lavora:
        prima le camere, poi i sensori."""

        def calcola() -> tuple[TracciaIntera, ...]:
            intere = []
            for id_sorgente in self.tracce_da_ritagliare():
                if not self.sessione.agganciata(id_sorgente):
                    continue
                tutti = self._tempi_interi(id_sorgente)
                tracce = self.sessione.sorgenti[id_sorgente].tracce
                tenuti = next(t for t in tracce if isinstance(t, TracciaVideo | TracciaSegnale)).tempi_ns
                locali = [tutti[0], tutti[-1], tenuti[0], tenuti[-1]]
                inizio, fine, da, a = (int(t) for t in self.sessione.in_master(id_sorgente, locali)[0])
                tipo = "camera" if id_sorgente in self.video_della_sessione else "sensore"
                intere.append(
                    TracciaIntera(
                        id_sorgente, tipo, self.nome_registrazione(id_sorgente), inizio, fine, (da, a)
                    )
                )
            return tuple(intere)

        return list(self._ricorda(("tracce intere",), calcola, TEMPI))

    def profilo_intero(
        self, id_sorgente: str, colonne: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """Tutta la registrazione di un sensore in poche colonne, da disegnare: per ogni colonna
        l'istante (ns master), il minimo e il massimo del modulo dell'accelerazione; senza i tre assi,
        del primo canale. None se non c'è niente da disegnare."""
        tracce = self.sessione.intera(id_sorgente).tracce
        intera = next((t for t in tracce if isinstance(t, TracciaSegnale)), None)
        if intera is None or not len(intera) or not self.sessione.agganciata(id_sorgente):
            return None

        def calcola() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            assi = self._canali_per_grandezza(id_sorgente, "accelerazione")
            valori = intera.valori[:, 0] if assi is None else np.linalg.norm(intera.valori[:, assi], axis=1)
            quante = max(min(colonne, len(valori)), 1)
            inizi = np.linspace(0, len(valori), quante + 1).astype(int)[:-1]
            istanti = self.sessione.in_master(id_sorgente, intera.tempi_ns[inizi])[0]
            # fmin e fmax saltano i valori mancanti: un buco nel file non buca il disegno.
            return istanti, np.fmin.reduceat(valori, inizi), np.fmax.reduceat(valori, inizi)

        aggancio = self.sessione.agganci.get(id_sorgente)
        return self._ricorda_per(("profilo intero", id_sorgente, colonne), (intera, aggancio), calcola)

    @contextmanager
    def _ritagliando(self) -> Iterator[None]:
        """Attorno a un cambio dei ritagli: il frame corrente resta lo stesso (o il più vicino che c'è
        ancora), il montaggio segue il nuovo istante zero della sessione, i calcoli si rifanno."""
        pts, origine, prima = (
            int(self.video.pts[self.indice]),
            self.origine_ns(),
            dict(self.sessione.ritagli),
        )
        primi = {camera: self._primo_tenuto(camera) for camera in self.video_della_sessione}
        yield
        if self.sessione.ritagli == prima:
            return
        self.indice = int(np.argmin(np.abs(self.video.pts - pts)))
        self._memoria, self._per_oggetti = {}, {}
        self._forze = None
        self.evento_comune = None  # era un frame di prima
        spostamento = (origine - self.origine_ns()) / 1e9
        if self.sessione.montaggio is not None:
            self.sessione.montaggio = self.sessione.montaggio.sul_tratto(
                *self.estremi_sessione(), spostamento
            )
        self._sposta_quando_e_disegni(spostamento, primi)
        self._cambiata(PUNTI, TEMPI)

    def _primo_tenuto(self, id_video: str) -> int:
        """Il primo fotogramma tenuto dal ritaglio, contato nel video intero."""
        ritaglio = self.sessione.ritagli.get(id_video)
        return 0 if ritaglio is None else fetta(self._tempi_interi(id_video), ritaglio).start

    def _sposta_quando_e_disegni(self, spostamento_s: float, primi: dict[str, int]) -> None:
        """Dopo un ritaglio lo zero della sessione e il primo fotogramma delle camere sono altri: i tratti di
        «a tratti» e i fotogrammi dei disegni restano sugli stessi istanti del video. Anche fuori dalla parte
        tenuta: rimettendo tutto tornano dov'erano."""
        regole = self.sessione.presentazione.get(QUANDO_SI_VEDE, {})
        for chiave, dati in list(regole.items()):
            quando = Quando.da_dict(dati)
            if quando.modo == A_TRATTI and spostamento_s:
                tratti = tuple((da + spostamento_s, a + spostamento_s) for da, a in quando.tratti)
                regole[chiave] = replace(quando, tratti=tratti).in_dict()
        scatti = {camera: primo - self._primo_tenuto(camera) for camera, primo in primi.items()}
        for id_disegno, disegno in list(self.sessione.disegni.items()):
            if scatto := scatti.get(disegno.video, 0):
                da, a = (None if i is None else i + scatto for i in (disegno.da, disegno.a))
                self.sessione.disegni[id_disegno] = disegno.con(frame=disegno.frame + scatto, da=da, a=a)

    def _ritaglia_una(self, id_sorgente: str, inizio_ns: int | None, fine_ns: int | None) -> bool:
        """La parte tenuta di una sorgente fra due istanti locali (None: dal principio, fino alla fine),
        portati sui suoi fotogrammi o campioni. False, senza cambiare nulla, se non resterebbe nulla."""
        if inizio_ns is not None and fine_ns is not None and fine_ns < inizio_ns:
            return False
        tempi = self._tempi_interi(id_sorgente)
        dentro = fetta(tempi, Ritaglio(inizio_ns, fine_ns))
        if dentro.stop - dentro.start < MINIMO:
            return False
        nuovo = Ritaglio(
            None if dentro.start == 0 else int(tempi[dentro.start]),
            None if dentro.stop == len(tempi) else int(tempi[dentro.stop - 1]),
        )
        if nuovo != self.sessione.ritagli.get(id_sorgente, Ritaglio()):
            self.sessione.imposta_ritaglio(id_sorgente, nuovo)
        return True

    def _sposta_bordi(self, lato: str, t_master_ns: int, sorgenti: list[str]) -> list[str]:
        saltate = []
        with self._ritagliando():
            for id_sorgente in sorgenti:
                if not self.sessione.agganciata(id_sorgente):
                    continue
                locale = int(self.sessione.da_master(id_sorgente, int(t_master_ns)))
                attuale = self.sessione.ritagli.get(id_sorgente, Ritaglio())
                estremi = (locale, attuale.fine_ns) if lato == "inizio" else (attuale.inizio_ns, locale)
                if not self._ritaglia_una(id_sorgente, *estremi):
                    saltate.append(self.nome_registrazione(id_sorgente))
        return saltate

    def comincia_da(self, t_master_ns: int, cosa: str = TUTTE) -> list[str]:
        """«Comincia qui»: le tracce scelte (tutte, video, sensori) valgono da questo istante della
        sessione. Quello che c'è prima esce dal lavoro: non si vede, non entra nei calcoli, non va nel
        video; i file restano interi. Ritorna i nomi delle tracce non toccate, perché di loro non
        resterebbe nulla (una camera che a quell'istante ha già finito)."""
        return self._sposta_bordi("inizio", t_master_ns, self.tracce_da_ritagliare(cosa))

    def finisci_a(self, t_master_ns: int, cosa: str = TUTTE) -> list[str]:
        """«Finisci qui»: come `comincia_da`, per la fine."""
        return self._sposta_bordi("fine", t_master_ns, self.tracce_da_ritagliare(cosa))

    def sposta_bordo(self, id_sorgente: str, lato: str, t_master_ns: int) -> bool:
        """L'inizio ("inizio") o la fine ("fine") della parte tenuta di una sola traccia, portati a un
        istante della sessione: anche più in fuori, per riprendere una parte tagliata. False se non
        resterebbe nulla."""
        return not self._sposta_bordi(lato, t_master_ns, [id_sorgente])

    def lavora_sul_montaggio(self) -> list[str]:
        """«Lavora solo su questo», dal montaggio: le tracce si ritagliano dal primo all'ultimo pezzo del
        montaggio, così linea del tempo, grafici e riproduzione si accorciano. I pezzi tolti in mezzo
        restano solo del video. Se il fermo in piedi del reset cade nella parte tolta in testa, i sensori
        cominciano un po' prima di lui: senza, il reset non si potrebbe più fare.

        Ritorna i nomi delle tracce non toccate, perché di loro non resterebbe nulla."""
        montaggio = self.sessione.montaggio
        if montaggio is None:
            return []
        origine = self.origine_ns()
        inizio = origine + round(min(p.inizio_s for p in montaggio.pezzi) * 1e9)
        fine = origine + round(max(p.fine_s for p in montaggio.pezzi) * 1e9)
        fermo = self.fermo_dei_sensori()
        dei_sensori = inizio if fermo is None else min(inizio, fermo[0] - PRIMA_DEL_FERMO_NS)
        tenute = {traccia.id: traccia for traccia in self.tracce_intere()}
        saltate = []
        with self._ritagliando():
            for id_sorgente, traccia in tenute.items():
                # Mai più in fuori di quello che c'è già: il comando accorcia, non riprende.
                da = max(inizio if traccia.tipo == "camera" else dei_sensori, traccia.tenuta_ns[0])
                a = min(fine, traccia.tenuta_ns[1])
                locali = self.sessione.da_master(id_sorgente, [da, a])
                if a <= da or not self._ritaglia_una(id_sorgente, int(locali[0]), int(locali[1])):
                    saltate.append(traccia.nome)
        return saltate

    def rimetti_tracce(self, cosa: str = TUTTE) -> None:
        """Toglie i ritagli: le registrazioni tornano intere, con i punti e gli eventi che avevano."""
        with self._ritagliando():
            for id_sorgente in self.tracce_da_ritagliare(cosa):
                if id_sorgente in self.sessione.ritagli:
                    self.sessione.imposta_ritaglio(id_sorgente, None)

    def riassunto_del_ritaglio(self) -> str:
        """Su quanto si lavora, in parole: per il pannello «Ritaglia» e per il passo Sincronizza."""
        intere = self.tracce_intere()
        if not any(t.ritagliata for t in intere):
            return "Nessun ritaglio: lavori su tutta la registrazione"
        parti = []
        for tipo, nome in (("camera", "video"), ("sensore", "sensori")):
            tenute = [t.tenuta_ns for t in intere if t.tipo == tipo]
            if tenute:
                durata = (max(b for _, b in tenute) - min(a for a, _ in tenute)) / 1e9
                parti.append(f"{durata:.1f} s di {nome}")
        return "Lavori su " + " e ".join(parti)

    @contextmanager
    def _sensori_interi(self) -> Iterator[None]:
        """Dentro, i sensori valgono per intero anche se sono ritagliati: per i calcoli che contano i
        campioni del file (i tratti dell'orologio di Tekna-Cam Lab). Le camere restano come sono."""
        camere = self.video_della_sessione
        sospesi = {i: r for i, r in self.sessione.ritagli.items() if i not in camere}
        for id_sorgente in sospesi:
            self.sessione.imposta_ritaglio(id_sorgente, None)
        if sospesi:
            self._memoria, self._per_oggetti = {}, {}
        try:
            yield
        finally:
            for id_sorgente, ritaglio in sospesi.items():
                with suppress(ValueError):  # l'orologio corretto può aver spostato i campioni
                    self.sessione.imposta_ritaglio(id_sorgente, ritaglio)
            if sospesi:
                self._memoria, self._per_oggetti = {}, {}

    # ----------------------------------------------------------------------- visibilità

    def visibilita(self, chiave: str) -> Visibilita:
        regole = self.sessione.presentazione.get("visibilita", {})
        return Visibilita.da_dict(regole[chiave]) if chiave in regole else PREDEFINITA

    def imposta_visibilita(self, chiave: str, regola: Visibilita) -> None:
        """Chiavi: "punto:<nome>", "misura:<nome visibile>", "centro di massa", "eventi"."""
        regole = self.sessione.presentazione.setdefault("visibilita", {})
        if regola == PREDEFINITA:
            regole.pop(chiave, None)
        else:
            regole[chiave] = regola.in_dict()
        self._cambiata()

    # ----------------------------------------------------------------------- gli angoli sul video

    def misura_sul_video(self, chiave: str) -> bool:
        """L'occhio della misura nell'elenco: acceso se la sua regola di visibilità non è «mai»."""
        return self.visibilita(f"misura:{chiave}").durata is not Durata.MAI

    def metti_sul_video(self, chiave: str, acceso: bool) -> None:
        """Accende o spegne la misura sul video. Accesa torna alla regola di partenza, salvo che ne abbia già
        una sua (per N fotogrammi, fino a un evento…)."""
        if acceso == self.misura_sul_video(chiave):
            return
        self.imposta_visibilita(f"misura:{chiave}", PREDEFINITA if acceso else Visibilita(Durata.MAI))

    # ----------------------------------------------------------------------- quando si vede

    @staticmethod
    def lato_della_misura(chiave: str) -> str | None:
        """«dx» o «sx» per le misure di un lato (nell'appoggio: quello del loro piede), None per le altre."""
        ultimo = chiave.rsplit(" ", 1)[-1]
        return ultimo if ultimo in ("dx", "sx") else None

    def lato_della_cosa(self, chiave: str) -> str | None:
        """Il lato di una misura o di una freccia; None per quello che non ne ha uno (il centro di massa, un
        disegno)."""
        freccia = freccia_della_cosa(chiave)
        if freccia is not None:
            return self.lato_della_misura(self.nome_di(freccia[0]))
        return None if disegno_della_cosa(chiave) is not None else self.lato_della_misura(chiave)

    def ha_una_regola(self, chiave: str) -> bool:
        """Una regola sua: senza, una cosa si vede sempre e un disegno nei suoi fotogrammi."""
        return chiave in self.sessione.presentazione.get(QUANDO_SI_VEDE, {})

    def quando(self, chiave: str) -> Quando:
        """La regola di una cosa sul video. Un disegno senza regola va da un fotogramma a un altro."""
        dati = self.sessione.presentazione.get(QUANDO_SI_VEDE, {}).get(chiave)
        disegno = None
        if dati is None and (id_disegno := disegno_della_cosa(chiave)) is not None:
            disegno = self.sessione.disegni.get(id_disegno)
        if disegno is None or (disegno.da is None and disegno.a is None):
            return Quando.da_dict(dati)
        bordi = self._bordi_dei_frame(disegno.video)
        ultimo = len(bordi) - 2
        if (disegno.a is not None and disegno.a < 0) or (disegno.da is not None and disegno.da > ultimo):
            return Quando(A_TRATTI)  # i suoi fotogrammi sono fuori dal ritaglio: qui non si vede
        da = 0 if disegno.da is None else max(disegno.da, 0)
        a = ultimo if disegno.a is None else min(disegno.a, ultimo)
        return Quando(A_TRATTI, ((float(bordi[da]), float(bordi[a + 1])),))

    def quando_si_vede(self, chiave: str) -> tuple[str, list[tuple[float, float]]]:
        """Il modo e, a tratti, i tratti in secondi della sessione."""
        quando = self.quando(chiave)
        return quando.modo, list(quando.tratti)

    def imposta_quando_si_vede(
        self, chiave: str, modo: str, tratti: Iterable[tuple[float, float]] = ()
    ) -> None:
        """Cambia quando si vede una cosa: sempre, nell'appoggio, a tratti."""
        if modo not in MODI_QUANDO_SI_VEDE:
            raise ValueError(f"modo «{modo}»: può essere {', '.join(MODI_QUANDO_SI_VEDE)}")
        self.imposta_quando(chiave, Quando(modo, tuple(tratti) if modo == A_TRATTI else ()))

    def imposta_quando(self, chiave: str, quando: Quando) -> None:
        """La regola di una cosa; i tratti che si toccano diventano uno. Senza novità la sessione resta
        com'è."""
        quando = replace(quando, tratti=tuple(unisci_tratti(quando.tratti)))
        if self.quando(chiave) != quando:
            self._scrivi_quando(chiave, quando)
            self._cambiata()

    def lo_stesso_per_le_misure(self, chiave: str) -> int:
        """A tutte le misure accese la regola di questa cosa; ritorna quante sono cambiate. Nell'appoggio vuol
        dire nel proprio: la destra in quello destro, la sinistra nel sinistro."""
        quando = self.quando(chiave)
        altre = [m for m in self.nomi_misure() if self.misura_sul_video(m) and self.quando(m) != quando]
        for misura in altre:
            self._scrivi_quando(misura, quando)
        if altre:
            self._cambiata()
        return len(altre)

    def _scrivi_quando(self, chiave: str, quando: Quando) -> None:
        id_disegno = disegno_della_cosa(chiave)
        disegno = None if id_disegno is None else self.sessione.disegni.get(id_disegno)
        if disegno is not None:
            da = a = None
            if quando.modo == A_TRATTI and len(quando.tratti) == 1:
                # Un tratto solo: sono i fotogrammi del disegno, quelli del riquadro accanto. Lungo tutto il
                # video resta la regola: senza, sarebbe di nuovo «sempre».
                da, a = self._frame_del_tratto(quando.tratti[0], disegno.video)
                if (da, a) != (None, None):
                    quando = Quando()
            self.sessione.disegni[id_disegno] = disegno.con(da=da, a=a)
        regole = self.sessione.presentazione.setdefault(QUANDO_SI_VEDE, {})
        if quando.modo == SEMPRE:
            regole.pop(chiave, None)
        else:
            regole[chiave] = quando.in_dict()

    def _dimentica_quando(self, chiave: str) -> None:
        self.sessione.presentazione.get(QUANDO_SI_VEDE, {}).pop(chiave, None)

    def _bordi_dei_frame(self, id_video: str) -> np.ndarray:
        """Dove finisce un fotogramma e comincia il successivo (s della sessione): uno in più dei
        fotogrammi. Il fotogramma i va dal bordo i al bordo i + 1."""
        tempi = self.secondi_camera(id_video)
        mezzo = self.periodo_camera_ns(id_video) / 2e9
        return np.concatenate([[tempi[0] - mezzo], (tempi[1:] + tempi[:-1]) / 2, [tempi[-1] + mezzo]])

    def _frame_del_tratto(self, tratto: tuple[float, float], id_video: str) -> tuple[int | None, int | None]:
        """I fotogrammi di una camera dentro un tratto (almeno uno); None: dall'inizio, fino alla fine."""
        tempi = self.secondi_camera(id_video)
        dentro = np.flatnonzero((tempi >= tratto[0] - 1e-9) & (tempi <= tratto[1] + 1e-9))
        if not len(dentro):
            dentro = [int(np.argmin(np.abs(tempi - sum(tratto) / 2)))]
        da, a = int(dentro[0]), int(dentro[-1])
        return (da or None), (None if a == len(tempi) - 1 else a)

    def eventi_per_intorno(self) -> list[tuple[str, str, int]]:
        """Gli eventi intorno a cui si può far vedere una cosa: etichetta della regola, nome a schermo, quante
        volte c'è. Prima contatti e stacchi, poi i momenti chiave in ordine di tempo."""
        quanti: dict[str, int] = {}
        for evento in self.eventi_uniti():
            etichetta = etichetta_standard(evento.etichetta)
            quanti[etichetta] = quanti.get(etichetta, 0) + 1
        voci = []
        for tipo in ("contatto", "stacco"):
            dei_lati = [f"{tipo} {lato}" for lato in LATI if f"{tipo} {lato}" in quanti]
            voci += [(e, e, quanti[e]) for e in dei_lati]
            senza_lato = quanti.pop(tipo, 0)  # un momento chiave che il coach ha chiamato «stacco»
            if len(dei_lati) + bool(senza_lato) > 1:
                voci.append((tipo, f"ogni {tipo}", sum(quanti[e] for e in dei_lati) + senza_lato))
            elif senza_lato:
                voci.append((tipo, tipo, senza_lato))
        return voci + [(e, e, n) for e, n in quanti.items() if e not in ETICHETTE_EVENTI]

    def intorno_di_partenza(self, chiave: str, prima: int, dura: int) -> Quando:
        """Scelto «intorno a»: al contatto del suo lato se c'è, altrimenti al primo evento, o al fotogramma
        in cui si è."""
        voci = [etichetta for etichetta, _, _ in self.eventi_per_intorno()]
        suo = f"contatto {self.lato_della_cosa(chiave)}"
        evento = suo if suo in voci else voci[0] if voci else ""
        pts = None if evento else int(self.video.pts[self.indice])
        return Quando(INTORNO, evento=evento, pts=pts, video=self.id_video, prima=prima, dura=dura)

    def a_tratti_da(self, chiave: str) -> Quando:
        """Scelto «a tratti»: si parte da quello che si vede adesso, poi si sposta e si accorcia."""
        adesso = self.intervalli_della_cosa(chiave)
        if adesso is None:
            tempi = self.secondi_dei_frame()
            adesso = [(float(tempi[0]), float(tempi[-1]))]
        return Quando(A_TRATTI, tuple(unisci_tratti(adesso)))

    def testo_del_quando(self, chiave: str) -> str:
        """La regola in poche parole, per la sua corsia e per gli elenchi."""
        quando = self.quando(chiave)
        if quando.modo == APPOGGIO:
            lato = self.lato_della_cosa(chiave)
            return {"dx": "nell'appoggio destro", "sx": "nell'appoggio sinistro"}.get(lato, "negli appoggi")
        if quando.modo == INTORNO:
            if quando.evento in ("contatto", "stacco"):
                return f"intorno a ogni {quando.evento}"
            if quando.evento:
                return f"intorno a {quando.evento}"
            numero = self._frame_della_regola(quando)
            return "intorno a un fotogramma" if numero is None else f"intorno al fotogramma {numero + 1}"
        return MODI_QUANDO_SI_VEDE[quando.modo]

    def _camera_della_regola(self, quando: Quando) -> str:
        return quando.video if quando.video in self.video_della_sessione else self.id_video

    def passo_della_regola(self, quando: Quando) -> float:
        """Quanto dura un fotogramma della camera di una regola, in secondi."""
        return self.periodo_camera_ns(self._camera_della_regola(quando)) / 1e9

    def _frame_della_regola(self, quando: Quando) -> int | None:
        """Il fotogramma di una regola «intorno a un fotogramma», nella sua camera; None se è ritagliato."""
        pts = self.sessione.traccia(RiferimentoTraccia(self._camera_della_regola(quando), "video")).pts
        posto = int(np.searchsorted(pts, quando.pts))
        return posto if posto < len(pts) and pts[posto] == quando.pts else None

    def intervalli_intorno(self, quando: Quando) -> list[tuple[float, float]]:
        """I secondi della sessione di «intorno a», uno per ogni volta che l'evento torna nel video su cui si
        lavora. I fotogrammi sono quelli della camera della regola; nelle altre vale lo stesso tempo (e almeno
        un fotogramma)."""

        def calcola() -> tuple[tuple[float, float], ...]:
            camera = self._camera_della_regola(quando)
            bordi, tempi = self._bordi_dei_frame(camera), self.secondi_camera(camera)
            periodo = self.periodo_camera_ns(camera) / 1e9
            in_piu = max(0.0, (self.periodo_camera_ns(self.id_video) / 1e9 - periodo) / 2)
            if quando.evento:
                centri = [
                    self._frame_nella_camera(evento, camera, tempi, periodo)
                    for evento in self.eventi_uniti()
                    if self._e_questo_evento(quando.evento, evento.etichetta)
                ]
            else:
                # Il fotogramma di un'altra camera vale solo se le due camere hanno lo stesso tempo.
                confrontabili = {self.id_video, *self._camere_per_analisi()}
                frame = self._frame_della_regola(quando) if camera in confrontabili else None
                centri = [] if frame is None else [frame]

            def bordo(n: int) -> float:
                """Dove comincia il fotogramma n, contato anche prima e dopo il video di quella camera: le
                altre camere possono riprendere ancora."""
                dentro = min(max(n, 0), len(tempi))
                return float(bordi[dentro]) + (n - dentro) * periodo

            qui = self._bordi_dei_frame(self.id_video)
            intervalli = []
            for centro in centri:
                da = centro - quando.prima
                tratto = (bordo(da) - in_piu, bordo(da + quando.dura) + in_piu)
                if tratto[1] > qui[0] and tratto[0] < qui[-1]:  # cade almeno in parte in questo video
                    intervalli.append(tratto)
            return tuple(sorted(intervalli))

        return list(self._ricorda(("intorno", quando), calcola, TEMPI))

    @staticmethod
    def _e_questo_evento(della_regola: str, etichetta: str) -> bool:
        standard = etichetta_standard(etichetta)
        if della_regola in ("contatto", "stacco"):  # di tutti e due i piedi, e quelli senza il lato
            lati = standard in ETICHETTE_EVENTI and standard.startswith(f"{della_regola} ")
            return lati or standard == della_regola
        return standard == etichetta_standard(della_regola)

    def volte_dell_evento(self, della_regola: str) -> int:
        """Quante volte c'è un evento di «intorno a», in tutta la prova."""
        return sum(self._e_questo_evento(della_regola, e.etichetta) for e in self.eventi_uniti())

    @staticmethod
    def _frame_nella_camera(evento: EventoUnito, camera: str, tempi: np.ndarray, periodo: float) -> int:
        """Il fotogramma di una camera per un evento: il suo se l'ha segnato lei, altrimenti il più vicino nel
        tempo (contato anche fuori dal suo video)."""
        dove = {evento.video: evento.indice, **dict(evento.altrove)}
        if camera in dove:
            return dove[camera]
        if tempi[0] <= evento.t_s <= tempi[-1] or periodo <= 0:
            return int(np.argmin(np.abs(tempi - evento.t_s)))
        bordo = 0 if evento.t_s < tempi[0] else len(tempi) - 1
        return bordo + round((evento.t_s - float(tempi[bordo])) / periodo)

    def appoggi_del_lato(self, lato: str) -> list[tuple[float, float]]:
        """Quando il piede di un lato è a terra, in secondi della sessione: dagli eventi segnati se ci sono,
        altrimenti dagli IMU dei piedi (quelli non incerti)."""
        fasi = self.fasi_di_appoggio("eventi") or [f for f in self.fasi_di_appoggio("imu") if not f.incerto]
        appoggi = [(f.inizio_s, f.fine_s) for f in fasi if f.lato == lato]
        # Un contatto senza lo stacco dopo (il video finisce nell'appoggio): l'appoggio arriva alla fine,
        # quella dell'ultima camera che ha ripreso quel contatto. Le altre riprendono lo stesso appoggio.
        ultimo_appoggio = max((a for _, a in appoggi), default=-np.inf)
        contatti = [
            e
            for e in self.eventi_uniti()
            if etichetta_standard(e.etichetta) == f"contatto {lato}" and e.t_s > ultimo_appoggio + 1e-9
        ]
        if contatti:
            primo = contatti[0]
            fini = [float(self.secondi_camera(primo.video)[-1])]
            if self.id_video != primo.video:
                tempi = self.secondi_dei_frame()
                if tempi[0] <= primo.t_s <= tempi[-1]:
                    fini.append(float(tempi[-1]))
            appoggi.append((primo.istante_s, max(fini)))
        return appoggi

    def eventi_fuori_dalle_fasce(self) -> dict[tuple[int, str], bool]:
        """I contatti e gli stacchi segnati in questa camera che non sono l'inizio o la fine di un appoggio:
        a uno manca il compagno. Il valore dice se va bene così (False: l'ultimo contatto, con l'appoggio che
        arriva alla fine del video, o il primo stacco, di un appoggio cominciato prima) o no (True: non
        conta, il coach deve completarlo)."""

        def calcola() -> dict[tuple[int, str], bool]:
            fasi = appoggi_da_eventi(self._eventi_nel_tempo(self._camere_per_analisi()))
            usati = {
                (*evento.chiave, etichetta_standard(evento.etichetta))
                for _, contatto, stacco in fasi
                for evento in (contatto, stacco)
            }
            # Lo stesso evento segnato anche da un'altra camera è uno solo: se la fascia viene dall'altra, è a
            # posto anche quello di questa.
            for e in self.eventi_uniti():
                standard = etichetta_standard(e.etichetta)
                if (e.video, e.indice, standard) in usati:
                    usati |= {(video, indice, standard) for video, indice in e.altrove}
            segnati = [(i, e, etichetta_standard(e)) for i, e in self.eventi()]
            segnati = [s for s in segnati if s[2] in ETICHETTE_EVENTI]
            primo = min((i for i, _, _ in segnati), default=None)
            fuori: dict[tuple[int, str], bool] = {}
            for indice, etichetta, standard in segnati:
                if (self.id_video, indice, standard) in usati:
                    continue
                tipo, lato = standard.split(" ")
                if tipo == "stacco":
                    # Il primo di tutti: l'appoggio è cominciato prima del video, il contatto non c'è.
                    a_posto = indice == primo
                else:
                    dentro = self.appoggio_nel_frame(indice, lato)
                    a_posto = dentro is not None and dentro.primo == indice
                fuori[indice, etichetta] = not a_posto
            return fuori

        return dict(self._ricorda(("eventi fuori dalle fasce",), calcola, TEMPI))

    def intervalli_della_cosa(self, chiave: str) -> list[tuple[float, float]] | None:
        """Quando si vede, in secondi della sessione; None: sempre. Nell'appoggio vale dal fotogramma del
        contatto all'ultimo a terra: lo stacco è segnato nel primo fotogramma in aria."""
        quando = self.quando(chiave)
        if quando.modo == SEMPRE:
            return None
        if quando.modo == APPOGGIO:
            lato = self.lato_della_cosa(chiave)
            if lato is not None:
                return self.appoggi_del_lato(lato)
            return unisci_tratti(a for uno in LATI for a in self.appoggi_del_lato(uno))
        return self.intervalli_intorno(quando) if quando.modo == INTORNO else list(quando.tratti)

    def si_vede_adesso(self, chiave: str, indice: int | None = None) -> bool:
        """La cosa si vede nel fotogramma secondo la sua regola."""
        intervalli = self.intervalli_della_cosa(chiave)
        if intervalli is None:
            return True
        adesso = float(self.secondi_dei_frame()[self.indice if indice is None else indice])
        return any(da - 1e-9 <= adesso <= a + 1e-9 for da, a in intervalli)

    # ----------------------------------------------------------------------- la fascia delle immagini chiave

    def immagini_chiave(self) -> list[tuple[str, int, str]]:
        """Gli eventi scelti per la fascia del video esportato: (camera, pts, etichetta)."""
        voci = []
        for voce in self.sessione.presentazione.get(FASCIA, []):
            with suppress(KeyError, TypeError, ValueError):
                voci.append((str(voce["video"]), int(voce["pts"]), str(voce["etichetta"])))
        return voci

    def _imposta_fascia(self, voci: Iterable[tuple[str, int, str]]) -> None:
        ordinate = sorted(set(voci), key=lambda v: (v[0], v[1], v[2]))
        if ordinate == sorted(set(self.immagini_chiave())):
            return  # niente di nuovo: la sessione non cambia
        self.sessione.presentazione[FASCIA] = [
            {"video": video, "pts": pts, "etichetta": etichetta} for video, pts, etichetta in ordinate
        ]
        self._cambiata()

    def nella_fascia(self, indice: int) -> bool:
        """Un evento di questo fotogramma (della camera corrente) è nella fascia: lo stesso evento, con la sua
        etichetta (cambiato l'evento, la scelta di prima non vale più)."""
        pts = int(self.video.pts[indice])
        qui = {e for i, e in self.eventi() if i == indice}
        return any(v[0] == self.id_video and v[1] == pts and v[2] in qui for v in self.immagini_chiave())

    def scambia_nella_fascia(self, indice: int) -> None:
        """Mette nella fascia gli eventi di questo fotogramma, o li toglie se c'erano."""
        pts = int(self.video.pts[indice])
        qui = [(self.id_video, pts, e) for i, e in self.eventi() if i == indice]
        if not qui:
            return
        altre = [v for v in self.immagini_chiave() if not (v[0] == self.id_video and v[1] == pts)]
        self._imposta_fascia(altre if self.nella_fascia(indice) else altre + qui)

    def metti_nella_fascia(self, quali: str) -> None:
        """Di questa camera, nella fascia: «contatti», «appoggi» (contatti e stacchi), «momenti» (quelli
        segnati con M) o «nessuno»."""

        def va(etichetta: str) -> bool:
            tipo = etichetta_standard(etichetta).split(" ")[0]
            return {
                "contatti": tipo == "contatto",
                "appoggi": tipo in ("contatto", "stacco"),
                "momenti": tipo not in ("contatto", "stacco"),
            }.get(quali, False)

        altre = [v for v in self.immagini_chiave() if v[0] != self.id_video]
        qui = [(self.id_video, int(self.video.pts[i]), e) for i, e in self.eventi() if va(e)]
        self._imposta_fascia(altre + qui)

    def angoli_del_tipo(self) -> list[str]:
        """Le misure che il tipo di analisi mette sul video con «quelli del tipo»: per le gambe quelle del
        lato vicino alla camera, se si sa qual è, altrimenti di tutti e due; il busto una volta sola."""
        tipo = tipo_di_analisi(self.tipo_analisi)
        if tipo is None:
            return []
        esistenti = set(self.nomi_misure())
        prospettiva = self.prospettiva()
        vicino = None if prospettiva is None else ("dx" if prospettiva.lato_vicino == "destro" else "sx")
        chiavi = []
        for nome in tipo.angoli_sul_video:
            if nome == "inclinazione busto":  # uno solo: quello del lato vicino, se c'è
                candidati = [f"{nome} {lato}" for lato in ([vicino] if vicino else []) + ["dx", "sx"]]
                chiavi += [c for c in candidati if c in esistenti][:1]
                continue
            lati = [vicino] if vicino is not None else ["dx", "sx"]
            chiavi += [f"{nome} {lato}" for lato in lati if f"{nome} {lato}" in esistenti]
        return chiavi

    def solo_quelli_del_tipo(self) -> None:
        """«Quelli del tipo»: sul video le misure standard del tipo, le altre spente; le misure del coach
        restano come sono."""
        del_tipo = set(self.angoli_del_tipo())
        for chiave in self.nomi_misure():
            if not chiave.startswith(PREFISSO_LIBERA):
                self.metti_sul_video(chiave, chiave in del_tipo)

    def nessuna_sul_video(self) -> None:
        for chiave in self.nomi_misure():
            self.metti_sul_video(chiave, False)

    @property
    def posto_del_riquadro(self) -> str:
        """Dove sta, sul video, il riquadro con i numeri delle misure accese (o «spento»)."""
        posto = self.sessione.presentazione.get(RIQUADRO_DEGLI_ANGOLI)
        return posto if posto in POSTI_DEL_RIQUADRO else POSTO_DI_PARTENZA

    def imposta_posto_del_riquadro(self, posto: str) -> None:
        if posto not in POSTI_DEL_RIQUADRO or posto == self.posto_del_riquadro:
            return
        self.sessione.presentazione[RIQUADRO_DEGLI_ANGOLI] = posto
        self._cambiata()

    def _scegli(self, chiave: str, campioni: np.ndarray, indice: int) -> tuple[int, bool] | None:
        return campione_visibile(self.visibilita(chiave), campioni, indice, self.tempo_ms, self.eventi())

    def punti_da_mostrare(self, indice: int | None = None) -> list[PuntoNelFrame]:
        """I punti da disegnare nel frame, compresi quelli tenuti dalla regola di visibilità."""
        indice = self.indice if indice is None else indice
        visibili = []
        in_dubbio = self.punti_in_dubbio(indice)
        for punto in self.tutti_i_punti:
            traccia = self.traccia_punti(punto)
            if traccia is None or not len(traccia):
                continue
            if traccia.fisso:  # un punto fisso è un dato in tutti i frame
                scelta = None if self.visibilita(f"punto:{punto}").durata is Durata.MAI else (indice, False)
                riga = 0
            else:
                campioni = np.searchsorted(self.video.pts, traccia.pts)
                scelta = self._scegli(f"punto:{punto}", campioni, indice)
                riga = int(np.flatnonzero(campioni == scelta[0])[0]) if scelta else 0
            if scelta is not None:
                x, y = traccia.xy[riga]
                provenienza = traccia.provenienze[riga]
                origine = origine_del_campione(provenienza, traccia.metodi[riga])
                dubbio = punto in in_dubbio and not scelta[1]
                visibili.append(
                    PuntoNelFrame(
                        punto, float(x), float(y), provenienza, traccia.fisso, scelta[1], origine, dubbio
                    )
                )
        return visibili

    def centro_di_massa_da_mostrare(self, indice: int | None = None) -> PuntoNelFrame | None:
        if self.modello is None:
            return None
        indice = self.indice if indice is None else indice
        traccia = self._punto_calcolato(self.nome_centro_di_massa)
        campioni = np.searchsorted(self.video.pts, traccia.pts)
        scelta = self._scegli(CENTRO_DI_MASSA, campioni, indice)
        if scelta is None:
            return None
        riga = int(np.flatnonzero(campioni == scelta[0])[0])
        x, y = traccia.xy[riga]
        return PuntoNelFrame(CENTRO_DI_MASSA, float(x), float(y), traccia.provenienze[riga], tenuto=scelta[1])

    def eventi_da_mostrare(self, indice: int | None = None) -> list[tuple[str, bool]]:
        """Etichette degli eventi da scrivere sul frame, e se sono tenuti da un frame precedente."""
        indice = self.indice if indice is None else indice
        regola, eventi = self.visibilita("eventi"), self.eventi()
        risultati = []
        for frame, etichetta in eventi:
            scelta = campione_visibile(regola, np.array([frame]), indice, self.tempo_ms, eventi)
            if scelta is not None:
                risultati.append((etichetta, scelta[1]))
        return risultati

    # ----------------------------------------------------------------------- eventi

    @property
    def nome_eventi(self) -> str:
        return f"{self.id_video}:eventi"

    def aggiungi_evento(self, etichetta: str) -> None:
        traccia = self.sessione.derivate.get(self.nome_eventi) or TracciaEventi(
            self.nome_eventi, self.madre, ()
        )
        evento = Evento(self.pts_corrente, etichetta, Provenienza.MISURATO_MANUALE, METODO_TAP)
        if evento not in traccia.eventi:
            self.sessione.imposta_derivata(traccia.con_evento(evento))
            self._cambiata(TEMPI)

    def eventi(self) -> list[tuple[int, str]]:
        """Indice del frame ed etichetta di ogni evento, per la timeline."""

        def calcola() -> tuple[tuple[int, str], ...]:
            traccia = self.sessione.derivate.get(self.nome_eventi)
            if traccia is None:
                return ()
            indici = np.searchsorted(self.video.pts, traccia.pts)
            return tuple((int(i), e.etichetta) for i, e in zip(indici, traccia.eventi, strict=True))

        return list(self._ricorda(("eventi",), calcola, TEMPI))

    def cancella_eventi_nel_frame(self) -> int:
        traccia = self.sessione.derivate.get(self.nome_eventi)
        if traccia is None:
            return 0
        da_togliere = [e for e in traccia.eventi if e.pts == self.pts_corrente]
        for evento in da_togliere:
            traccia = traccia.senza_evento(evento)
        if da_togliere:
            self.sessione.imposta_derivata(traccia)
            self._cambiata(TEMPI)
        return len(da_togliere)

    # ----------------------------------------------------------------------- cronometri

    @property
    def cronometri(self) -> list[Cronometro]:
        return [Cronometro.da_dict(d) for d in self.sessione.presentazione.get("cronometri", [])]

    def imposta_cronometro(self, cronometro: Cronometro, sostituisce: str | None = None) -> None:
        """Aggiunge un cronometro, o sostituisce al suo posto quello di nome `sostituisce`."""
        cronometro = replace(cronometro, nome=cronometro.nome.strip())
        esistenti = self.cronometri
        if not cronometro.nome or any(c.nome == cronometro.nome and c.nome != sostituisce for c in esistenti):
            raise ValueError(f"nome non valido o già usato: {cronometro.nome!r}")
        if cronometro.partenza is Partenza.FRAME and cronometro.pts_partenza is None:
            raise ValueError("manca il fotogramma di partenza")
        if cronometro.partenza is not Partenza.FRAME and not cronometro.evento_partenza:
            raise ValueError("manca l'evento di partenza")
        if cronometro.arrivo is Arrivo.FRAME and cronometro.pts_arrivo is None:
            raise ValueError("manca il fotogramma di arrivo")
        if cronometro.arrivo is Arrivo.EVENTO and not cronometro.evento_arrivo:
            raise ValueError("manca l'evento di arrivo")
        if sostituisce is None:
            esistenti.append(cronometro)
        else:
            esistenti = [cronometro if c.nome == sostituisce else c for c in esistenti]
        self.sessione.presentazione["cronometri"] = [c.in_dict() for c in esistenti]
        self.modificata = True

    def rimuovi_cronometro(self, nome: str) -> None:
        self.sessione.presentazione["cronometri"] = [c.in_dict() for c in self.cronometri if c.nome != nome]
        self.modificata = True

    def cronometro_da_qui(self) -> Cronometro:
        """Un cronometro che parte dal frame corrente e non si ferma: il caso più rapido."""
        nomi = {c.nome for c in self.cronometri}
        nome = next(f"cronometro {n}" for n in range(1, len(nomi) + 2) if f"cronometro {n}" not in nomi)
        cronometro = Cronometro(nome, pts_partenza=self.pts_corrente, video_partenza=self.id_video)
        self.imposta_cronometro(cronometro)
        return cronometro

    def frame_del_pts(self, pts: int | None, id_video: str | None = None) -> int | None:
        """Indice del frame con quel PTS esatto nella camera (per default quella corrente), se c'è."""
        if pts is None:
            return None
        id_video = id_video or self.id_video
        if id_video not in self.sessione.sorgenti:
            return None
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        indice = int(np.searchsorted(video.pts, pts))
        return indice if indice < len(video) and int(video.pts[indice]) == pts else None

    def _secondi_del_frame(self, pts: int | None, id_video: str | None) -> float | None:
        """Tempo della sessione (s) del frame con quel PTS nella camera; None se non c'è."""
        id_video = id_video or self.sessione.riferimento
        indice = self.frame_del_pts(pts, id_video)
        if indice is None:
            return None
        return float(self.secondi_sessione(self.tempo_master_ns(indice, id_video)))

    def descrivi_cronometro(self, cronometro: Cronometro) -> str:
        piu_camere = len(self.video_della_sessione) > 1

        def frame(pts: int | None, id_video: str | None) -> str:
            id_video = id_video or self.sessione.riferimento
            indice = self.frame_del_pts(pts, id_video)
            if indice is None:
                return "frame mancante"
            camera = f" ({self.nome_camera(id_video).split(' · ')[0]})" if piu_camere else ""
            return f"frame {indice + 1}{camera}"

        if cronometro.partenza is Partenza.FRAME:
            da = f"dal {frame(cronometro.pts_partenza, cronometro.video_partenza)}"
        elif cronometro.partenza is Partenza.EVENTO:
            da = f"dal primo «{cronometro.evento_partenza}»"
        else:
            da = f"da ogni «{cronometro.evento_partenza}»"
        if cronometro.arrivo is Arrivo.FRAME:
            return f"{da} fino al {frame(cronometro.pts_arrivo, cronometro.video_arrivo)}"
        if cronometro.arrivo is Arrivo.EVENTO:
            return f"{da} fino al successivo «{cronometro.evento_arrivo}»"
        return f"{da}, senza arrivo"

    def _eventi_per_i_cronometri(self) -> list[tuple[float, str]]:
        return [
            (e.t_s, n) for e in self.eventi_uniti() for n in {e.etichetta, etichetta_standard(e.etichetta)}
        ]

    def cronometri_da_mostrare(self, indice: int | None = None) -> list[tuple[Cronometro, Lettura]]:
        """Le letture nel frame, sul tempo della sessione: gli eventi vengono da tutte le camere."""
        indice = self.indice if indice is None else indice
        adesso = float(self.secondi_sessione(self.tempo_master_ns(indice)))
        # Un cronometro su "contatto sx" conta anche i momenti chiave che lo dicono nel nome.
        eventi = self._ricorda(("eventi dei cronometri",), self._eventi_per_i_cronometri, TEMPI)
        periodo = self.periodo_frame_ms / 1000
        letture = []
        for cronometro in self.cronometri:
            lettura = leggi(
                cronometro, adesso, eventi, periodo_s=periodo,
                t_partenza_frame=self._secondi_del_frame(cronometro.pts_partenza, cronometro.video_partenza),
                t_arrivo_frame=self._secondi_del_frame(cronometro.pts_arrivo, cronometro.video_arrivo),
            )  # fmt: skip
            if lettura is not None:
                letture.append((cronometro, lettura))
        return letture

    @property
    def periodo_frame_ms(self) -> float:
        """Periodo tipico tra due frame: la risoluzione di ogni tempo letto dal video."""
        return self.periodo_camera_ns(self.id_video) / 1e6

    # ----------------------------------------------------------------------- atleta

    @property
    def atleta(self) -> Atleta | None:
        """L'atleta della sessione, letto dall'anagrafica (None se non scelto o non trovato)."""
        id_atleta = self.sessione.atleta
        if id_atleta is None:
            return None
        if self._atleta is None or self._atleta[0] != id_atleta:
            try:
                trovato = carica_atleta(id_atleta, self.cartella_atleti)
            except (OSError, ValueError, KeyError):
                trovato = None
            self._atleta = (id_atleta, trovato)
        return self._atleta[1]

    def atleta_cambiato(self) -> None:
        """L'anagrafica è stata modificata: si rilegge l'atleta."""
        self._atleta = None
        self._forze = None

    @property
    def data_ripresa(self) -> date | None:
        """Il giorno della ripresa, dai metadati del video, se ci sono."""
        creazione = self.sorgente.metadati.get("creazione")
        try:
            return date.fromisoformat(str(creazione.valore)[:10]) if creazione is not None else None
        except ValueError:
            return None

    def scegli_atleta(self, atleta: Atleta) -> None:
        """L'atleta della sessione; massa e statura valide alla data della ripresa vengono copiate."""
        self.sessione.atleta = atleta.id
        self._atleta = (atleta.id, atleta)
        self.copia_dati_atleta()

    @property
    def _impostazioni_forze(self) -> dict:
        return self.sessione.impostazioni.setdefault("forze", {})

    def copia_dati_atleta(self) -> None:
        """Copia nella sessione massa e statura dell'anagrafica, per rifare l'analisi uguale domani."""
        atleta = self.atleta
        if atleta is None:
            return
        for grandezza in ("massa", "statura"):
            misura = atleta.valida(grandezza, self.data_ripresa)
            if misura is None:
                self._impostazioni_forze.pop(grandezza, None)
            else:
                self._impostazioni_forze[grandezza] = misura_in_dict(misura)
        self.modificata = True

    def dato_atleta(self, grandezza: str) -> MisuraAtleta | None:
        """Massa o statura usate per le forze: la copia nella sessione."""
        dati = self.sessione.impostazioni.get("forze", {}).get(grandezza)
        return None if dati is None else misura_da_dict(dati)

    def dati_atleta_superati(self) -> list[str]:
        """Grandezze per cui l'anagrafica ha un valore diverso da quello copiato nella sessione."""
        atleta = self.atleta
        if atleta is None:
            return []
        diverse = []
        for grandezza in ("massa", "statura"):
            valida = atleta.valida(grandezza, self.data_ripresa)
            if valida is not None and valida != self.dato_atleta(grandezza):
                diverse.append(grandezza)
        return diverse

    @property
    def equipaggiamento_kg(self) -> float:
        return float(self.sessione.impostazioni.get("forze", {}).get("equipaggiamento_kg", 0.0))

    def imposta_equipaggiamento(self, kg: float) -> None:
        """Scarpe e abbigliamento: si aggiungono alla massa corporea (dichiarato)."""
        self._impostazioni_forze["equipaggiamento_kg"] = round(float(kg), 3)
        self.modificata = True

    # ----------------------------------------------------------------------- forze

    def _camere_per_analisi(self) -> list[str]:
        """Le camere su cui unire eventi e traiettorie: le sincronizzate, se lo è la corrente;
        altrimenti solo la corrente (i suoi tempi provvisori non si mescolano con gli altri)."""
        if self.camera_sincronizzata(self.id_video):
            return [v for v in self.video_della_sessione if self.camera_sincronizzata(v)]
        return [self.id_video]

    def _eventi_nel_tempo(self, camere: list[str]) -> list[EventoNelTempo]:
        piu_camere = len(camere) > 1
        risultato = []
        for e in self.eventi_uniti(camere):
            dove = f"al frame {e.indice + 1}"
            if piu_camere:
                dove = f"({self.nome_camera(e.video).split(' · ')[0]}, frame {e.indice + 1})"
            risultato.append(EventoNelTempo(e.istante_s, e.etichetta, e.periodo_s, (e.video, e.indice), dove))
        return risultato

    def _calcola_forze(self) -> Forze:
        massa = self.dato_atleta("massa")
        if massa is None:
            raise ValueError("scegli l'atleta e registra la sua massa in anagrafica")
        if self.modello is None:
            raise ValueError("scegli un modello per il centro di massa")
        camere = self._camere_per_analisi()
        if not any(self.calibrazione_di(v) is not None for v in camere):
            raise ValueError("serve la calibrazione del piano di moto: le forze si calcolano in metri")
        # Il centro di massa si calcola dai punti già sul piano reale (la media pesata va fatta in
        # metri) in tutte le camere sincronizzate; nella zona comune vale la camera più centrata.
        campioni = [c for c in self.traiettoria_unita(CENTRO_DI_MASSA, camere) if c.preferito]
        tempi = np.array([c.t_s for c in campioni])
        xy_m = np.array([(c.x, c.y) for c in campioni]).reshape(-1, 2)
        statura = self.dato_atleta("statura")
        forze = stima_forze_nel_tempo(
            tempi, xy_m, self._eventi_nel_tempo(camere),
            massa.valore + self.equipaggiamento_kg, None if statura is None else statura.valore,
        )  # fmt: skip
        escluse = [v for v in self.video_della_sessione if v not in camere]
        if escluse:
            nomi = ", ".join(self.nome_camera(v) for v in escluse)
            forze.avvisi.append(f"escluse perché da sincronizzare: {nomi}")
        forze.avvisi.extend(f"camere in disaccordo, {r}" for r in self.eventi_in_disaccordo(camere))
        return forze

    def forze(self) -> Forze:
        """Le forze medie di ogni appoggio; ValueError con il motivo se non si possono calcolare."""
        segno = (self._revisioni[PUNTI], self._revisioni[TEMPI])
        if self._forze is None or self._forze[0] != segno:
            try:
                risultato: Forze | str = self._calcola_forze()
            except ValueError as errore:
                risultato = str(errore)
            self._forze = (segno, risultato)
        if isinstance(self._forze[1], str):
            raise ValueError(self._forze[1])
        return self._forze[1]

    def ci_sono_forze(self) -> bool:
        """C'è almeno un appoggio con la sua forza (servono la massa, la calibrazione e gli eventi)."""
        try:
            return bool(self.forze().appoggi)
        except ValueError:
            return False

    def forza_nel_frame(self, indice: int | None = None) -> tuple[Appoggio, tuple[float, float]] | None:
        """L'appoggio in corso nel frame e il punto del piede da cui disegnare la sua forza."""
        indice = self.indice if indice is None else indice
        try:
            appoggi = self.forze().appoggi
        except ValueError:
            return None
        adesso = float(self.secondi_sessione(self.tempo_master_ns(indice)))
        appoggio = next((a for a in appoggi if a.t_contatto_s <= adesso < a.t_stacco_s), None)
        if appoggio is None:
            return None
        for nome in PUNTI_DEL_PIEDE:
            traccia = self.traccia_per_l_analisi(f"{nome} {appoggio.lato}")
            if traccia is None or not len(traccia):
                continue
            tempi = self.secondi_sessione(
                self.sessione.in_master(
                    self.id_video, self.video.tempi_ns[np.searchsorted(self.video.pts, traccia.pts)]
                )[0]
            )
            # Il piede a terra è fermo: vale il suo punto in qualunque frame dell'appoggio.
            dentro = np.flatnonzero((tempi >= appoggio.t_contatto_s) & (tempi < appoggio.t_stacco_s))
            if len(dentro):
                vicino = dentro[np.argmin(np.abs(tempi[dentro] - adesso))]
                return appoggio, (float(traccia.xy[vicino][0]), float(traccia.xy[vicino][1]))
        return None

    def esporta_forze_csv(self, percorso: Path) -> int:
        """Formato italiano, come gli altri CSV: punto e virgola e virgola decimale."""
        forze = self.forze()

        def numero(valore: float, cifre: int) -> str:
            return f"{valore:.{cifre}f}".replace(".", ",")

        colonne = (
            "appoggio", "lato", "camera", "frame contatto", "frame stacco", "contatto (ms)", "durata (ms)",
            "forza in avanti (N)", "± (N)", "forza verticale (N)", "± (N)", "risultante (N)",
            "pesi corporei", "angolo dalla verticale (°)", "RF (%)", "impulso in avanti (N·s)",
            "impulso verticale (N·s)", "aria (N)", "massa (kg)", "provenienza",
        )  # fmt: skip
        with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
            scrittore = csv.writer(file, delimiter=";")
            scrittore.writerow(colonne)
            for n, a in enumerate(forze.appoggi, start=1):
                incertezze = [
                    numero(i, 0) if i is not None else ""
                    for i in (a.incertezza_avanti_n, a.incertezza_verticale_n)
                ]
                (camera, contatto), (_, stacco) = a.contatto, a.stacco
                scrittore.writerow([
                    n, a.lato, self.nome_camera(camera), contatto + 1, stacco + 1,
                    numero(a.t_contatto_s * 1000, 1), numero(a.durata_s * 1000, 1),
                    numero(a.forza_avanti_n, 0), incertezze[0], numero(a.forza_verticale_n, 0),
                    incertezze[1], numero(a.risultante_n, 0), numero(a.in_pesi_corporei, 2),
                    numero(a.angolo_gradi, 1), numero(100 * a.rapporto_forze, 1),
                    numero(a.impulso_avanti_ns, 2), numero(a.impulso_verticale_ns, 2),
                    numero(a.aria_n, 0), numero(a.massa_kg, 1), str(forze.provenienza),
                ])  # fmt: skip
        return len(forze.appoggi)

    # ----------------------------------------------------------------------- segnali

    @property
    def sorgenti_segnale(self) -> list[Sorgente]:
        return [s for s in self.sessione.sorgenti.values() if s.tipo == "segnale"]

    def segnale(self, id_sorgente: str) -> TracciaSegnale:
        return next(t for t in self.sessione.sorgenti[id_sorgente].tracce if isinstance(t, TracciaSegnale))

    def nuovo_id_segnale(self, percorso: Path) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", Path(percorso).stem.lower()).strip("-") or "segnale"
        candidato, n = base, 2
        while candidato in self.sessione.sorgenti:
            candidato, n = f"{base}-{n}", n + 1
        return candidato

    def aggiungi_segnale(self, sorgente: Sorgente) -> None:
        """Nuova sorgente di segnale, allineata in modo provvisorio finché non si sincronizza.

        Si mostra il modulo dell'accelerazione se c'è (un IMU), altrimenti i primi canali."""
        self.sessione.aggiungi_sorgente(sorgente)
        self.sessione.aggancia(sorgente.id, self._aggancio_provvisorio(sorgente.id))
        visibili = self._impostazioni_segnali.setdefault("visibili", [])
        if CANALE_MODULO in self.canali_del_segnale(sorgente.id):
            visibili.append(f"{sorgente.id}:{CANALE_MODULO.nome}")
        else:
            visibili += [
                f"{sorgente.id}:{c.nome}"
                for c in self.segnale(sorgente.id).canali[:CANALI_VISIBILI_ALL_IMPORT]
            ]
        self.modificata = True

    def canali_del_segnale(self, id_sorgente: str) -> tuple[Canale, ...]:
        """I canali del file più quelli calcolati (il modulo dell'accelerazione, se ci sono i tre assi)."""
        canali = self.segnale(id_sorgente).canali
        if self._canali_per_grandezza(id_sorgente, "accelerazione") is not None:
            return (*canali, CANALE_MODULO)
        return canali

    def con_i_calcolati(self, id_sorgente: str, valori: np.ndarray) -> np.ndarray:
        """I valori (campioni × canali del file) con in più le colonne dei canali calcolati."""
        accelerazione = self._canali_per_grandezza(id_sorgente, "accelerazione")
        if accelerazione is None:
            return valori
        return np.column_stack([valori, np.linalg.norm(valori[:, accelerazione], axis=1)])

    @classmethod
    def da_registrazione_lab(cls, percorso: Path, **opzioni) -> tuple[Analisi, list[str]]:
        """Video e IMU di una prova di Tekna-Cam Lab, agganciati: il .json dichiara che i tempi dei
        campioni e quelli dei frame vengono dallo stesso orologio. Resta il ritardo del Bluetooth (fino a
        0,2 s), da togliere allineando ogni sensore. Ritorna anche gli avvisi."""
        registrazione = leggi_registrazione_lab(percorso)
        analisi = cls.da_video(registrazione.video, **opzioni)
        avvisi = [f"video: {a}" for a in registrazione.avvisi]
        sigma = float(np.hypot(RITARDO_RICEZIONE_NS, registrazione.sigma_video_ns))
        fattore = fattore_orologio_della_registrazione(registrazione)
        calibrati, incertezze, senza_calibrazione = [], [], 0
        for flusso in registrazione.flussi:
            try:
                # L'id dalla posizione del sensore: il nome del file contiene quello dell'atleta.
                id_sorgente = analisi.nuovo_id_segnale(Path(f"imu {flusso.posizione}"))
                riserva = periodo_di_riserva(flusso, fattore)
                risultato = importa_flusso_lab(registrazione, flusso, id_sorgente, riserva)
            except (ValueError, OSError) as errore:
                avvisi.append(f"{flusso.nome}: {errore}")
                continue
            analisi.aggiungi_segnale(risultato.sorgente)
            calibrato = flusso.ritardo_calibrato
            if calibrato is None:
                analisi.aggancia_stesso_orologio(risultato.sorgente.id, registrazione.t0_video_ns, sigma)
                senza_calibrazione += 1
            else:
                if calibrato.ricostruito_ms is not None:
                    # App dal 15 ottobre 2026: i colpi misurati sull'orologio ricostruito come i tempi del
                    # segnale; il ritardo si usa così com'è.
                    ritardo_ms = calibrato.ricostruito_ms
                    dispersione_ms = calibrato.dispersione_ricostruito_ms
                    metodo = (
                        f"{METODO_RITARDO_CALIBRATO}: {ritardo_ms:.0f} ms dai colpi ({calibrato.colpi}) "
                        "sull'orologio ricostruito"
                    )
                else:
                    # La calibrazione è sugli arrivi; i tempi del segnale sono quelli dell'orologio
                    # ricostruito, che dagli arrivi differiscono di una quantità propria di ogni sensore e
                    # prova.
                    arrivo_ms = float(risultato.sorgente.metadati["arrivo_meno_ricostruito_ms"].valore)
                    ritardo_ms = calibrato.mediana_ms - arrivo_ms
                    dispersione_ms = calibrato.dispersione_ms
                    metodo = (
                        f"{METODO_RITARDO_CALIBRATO}: {calibrato.mediana_ms:.0f} ms dai colpi "
                        f"({calibrato.colpi}), {arrivo_ms:+.0f} ms tra arrivi e orologio ricostruito"
                    )
                incertezza = float(
                    np.hypot(
                        np.hypot(INCERTEZZA_RITARDO_CALIBRATO_NS, (dispersione_ms or 0.0) / 2 * 1e6),
                        registrazione.sigma_video_ns,
                    )
                )
                analisi.aggancia_stesso_orologio(
                    risultato.sorgente.id,
                    registrazione.t0_video_ns + round(ritardo_ms * 1e6),
                    incertezza,
                    metodo,
                )
                calibrati.append(f"{flusso.nome.split(' · ')[0]} {ritardo_ms:.0f} ms")
                incertezze.append(incertezza)
            avvisi += [f"{flusso.nome}: {a}" for a in risultato.avvisi]
        if calibrati:
            avvisi.append(
                AVVISO_RITARDO_CALIBRATO.format(
                    ritardi=", ".join(calibrati), incertezza=max(incertezze) / 1e6
                )
            )
        if senza_calibrazione:
            avvisi.append(AVVISO_RITARDO_LAB)
        avvisi += analisi._prova_lab(registrazione)
        return analisi, avvisi

    def _prova_lab(self, registrazione: RegistrazioneLab) -> list[str]:
        """Il via come evento sul video, configurazione e layout delle fotocellule nella sessione."""
        avvisi = []
        prova: dict[str, Any] = {
            "configurazione": registrazione.configurazione,
            "annullata": registrazione.annullata,
        }
        if registrazione.annullata:
            avvisi.append("la prova è stata annullata nell'app")
        if (via := registrazione.via) is not None:
            prova["via"] = {
                "t0_ns": via.t0_ns, "fonte": via.fonte, "incertezza": via.incertezza,
                "fasi": [[fase, istante] for fase, istante in via.fasi], "pausa_ms": via.pausa_ms,
            }  # fmt: skip
            locale = int(self.video.tempi_ns[0]) + via.t0_ns - registrazione.t0_video_ns
            indice = int(np.searchsorted(self.video.tempi_ns, locale))
            if indice >= self.n_frame or locale < int(self.video.tempi_ns[0]):
                avvisi.append("il via è fuori dal video: non c'è come evento")
            else:  # come gli eventi: il primo frame dopo l'istante
                traccia = self.sessione.derivate.get(self.nome_eventi) or TracciaEventi(
                    self.nome_eventi, self.madre, ()
                )
                metodo = f"{METODO_VIA_LAB}{', ' + via.incertezza if via.incertezza else ''}"
                evento = Evento(int(self.video.pts[indice]), "via", Provenienza.MISURATO_AUTOMATICO, metodo)
                self.sessione.imposta_derivata(traccia.con_evento(evento))
                avvisi.append(
                    f"via dall'app al frame {indice + 1}, come evento «via» (manca ancora la latenza "
                    "dell'altoparlante USB)"
                )
        if (porte := registrazione.porte) is not None:
            prova["porte"] = {
                "nome": porte.nome, "distanze_m": list(porte.distanze_m), "modo": porte.modo,
                "collegate": porte.collegate,
            }  # fmt: skip
            distanze = ", ".join(f"{d:g}" for d in porte.distanze_m)
            if not porte.collegate:
                avvisi.append(
                    f"fotocellule: layout «{porte.nome}» ({distanze} m), non collegate all'app: i passaggi "
                    "non ci sono. Si aggiungono dall'esportazione Excel (File → Aggiungi fotocellule…)"
                )
        self.sessione.impostazioni["prova_lab"] = prova
        self.modificata = True
        return avvisi

    def aggancia_stesso_orologio(
        self, id_sorgente: str, t_primo_frame_ns: int, sigma_ns: float, metodo: str = METODO_STESSO_OROLOGIO
    ) -> None:
        """Il sensore ha i tempi sull'orologio dei frame: il primo frame sta a t_primo_frame_ns.

        È una coppia *Dichiarata* con la sua incertezza: le coppie da eventi comuni, più precise, la
        affinano (o la si toglie)."""
        coppia = CoppiaTempi(
            int(t_primo_frame_ns), int(self.video.tempi_ns[0]), sigma_ns, Provenienza.DICHIARATO, metodo
        )
        self.sessione.aggancia(id_sorgente, stima_aggancio([coppia], self.id_video))
        self.modificata = True

    def _aggancio_provvisorio(self, id_sorgente: str):
        coppia = CoppiaTempi(
            int(self.segnale(id_sorgente).tempi_ns[0]), int(self.video.tempi_ns[0]),
            INCERTEZZA_PROVVISORIA_NS, Provenienza.DICHIARATO, METODO_PROVVISORIO,
        )  # fmt: skip
        return stima_aggancio([coppia], self.id_video)

    def rimuovi_segnale(self, id_sorgente: str) -> None:
        self.sessione.rimuovi_sorgente(id_sorgente)
        impostazioni = self._impostazioni_segnali
        impostazioni.get("sul_video", {}).pop(id_sorgente, None)
        vettori = self.sessione.presentazione.get("vettori", {})
        if id_sorgente in vettori.get("invertiti", ()):
            vettori["invertiti"] = [i for i in vettori["invertiti"] if i != id_sorgente]
        impostazioni["visibili"] = [
            v for v in impostazioni.get("visibili", []) if not v.startswith(f"{id_sorgente}:")
        ]
        self.modificata = True

    @property
    def _impostazioni_segnali(self) -> dict:
        return self.sessione.presentazione.setdefault("segnali", {})

    def canali_visibili(self) -> list[tuple[str, int]]:
        """(sorgente, indice del canale) dei canali da disegnare, nell'ordine scelto."""
        risultato = []
        for voce in self.sessione.presentazione.get("segnali", {}).get("visibili", []):
            id_sorgente, _, nome = voce.partition(":")
            if id_sorgente in self.sessione.sorgenti:
                canali = [c.nome for c in self.canali_del_segnale(id_sorgente)]
                if nome in canali:
                    risultato.append((id_sorgente, canali.index(nome)))
        return risultato

    @property
    def filtro_grafici_hz(self) -> float | None:
        """Il taglio del passa-basso a fase zero con cui si disegnano i segnali; None: dati grezzi. Solo
        per guardare: rilevamento, picchi e allineamenti usano sempre i dati grezzi."""
        return self._impostazioni_segnali.get("filtro_hz")

    def imposta_filtro_grafici(self, taglio_hz: float | None) -> None:
        if self.filtro_grafici_hz == taglio_hz:
            return
        if taglio_hz is None:
            self._impostazioni_segnali.pop("filtro_hz", None)
        else:
            self._impostazioni_segnali["filtro_hz"] = float(taglio_hz)
        self.modificata = True

    def filtro_applicato(self, id_sorgente: str) -> bool:
        """Il filtro dei grafici vale per questo segnale: il taglio è sotto il 40% della sua frequenza."""
        taglio = self.filtro_grafici_hz
        periodo = self._periodo_campione_ns(id_sorgente)
        return taglio is not None and periodo > 0 and taglio <= TAGLIO_MASSIMO * 1e9 / periodo

    def _valori_da_mostrare(self, id_sorgente: str) -> np.ndarray:
        """Tutti i valori del segnale, con i canali calcolati, filtrati se il filtro dei grafici è acceso."""
        taglio = self.filtro_grafici_hz

        def calcola() -> np.ndarray:
            segnale = self.segnale(id_sorgente)
            valori = self.con_i_calcolati(id_sorgente, segnale.valori)
            return valori if taglio is None else passa_basso_a_fase_zero(segnale.tempi_ns, valori, taglio)

        return self._ricorda(("da_mostrare", id_sorgente, taglio), calcola, TEMPI)

    def mostra_canale(self, id_sorgente: str, nome: str, visibile: bool) -> None:
        visibili = self._impostazioni_segnali.setdefault("visibili", [])
        voce = f"{id_sorgente}:{nome}"
        if visibile and voce not in visibili:
            visibili.append(voce)
        elif not visibile and voce in visibili:
            visibili.remove(voce)
        self.modificata = True

    # ----------------------------------------------------------------------- sincronizzazione

    def coppie_sincronizzazione(self, id_sorgente: str) -> list[CoppiaTempi]:
        aggancio = self.sessione.agganci.get(id_sorgente)
        return [] if aggancio is None else [c for c in aggancio.coppie if c.metodo != METODO_PROVVISORIO]

    def sincronizzato(self, id_sorgente: str) -> bool:
        return bool(self.coppie_sincronizzazione(id_sorgente))

    def incertezza_coppia_ns(self, id_sorgente: str) -> float:
        """Deviazione standard di una coppia frame ↔ campione: ognuno dei due cade dentro il suo periodo."""
        segnale = self.segnale(id_sorgente)
        periodo_campione = self._periodo_campione_ns(id_sorgente)
        varianza = (self.periodo_frame_ms * 1e6) ** 2 / 12 + periodo_campione**2 / 12
        if segnale.origine_timestamp is OrigineTimestamp.RICEZIONE:
            varianza += INCERTEZZA_RICEZIONE_NS**2
        return float(np.sqrt(varianza))

    def aggiungi_coppia(
        self, id_sorgente: str, t_locale_ns: int, indice_frame: int, descrizione: str
    ) -> None:
        """Un evento comune (lampo, impatto) visto nel frame e nel segnale: una coppia di tempi.

        Le coppie di un sensore vengono tutte dalla stessa camera, a cui il sensore resta agganciato.
        """
        aggancio = self.sessione.agganci.get(id_sorgente)
        altra_camera = aggancio is not None and aggancio.riferimento != self.id_video
        if altra_camera and self.coppie_sincronizzazione(id_sorgente):
            raise ValueError(
                f"questo sensore è sincronizzato con {self.nome_camera(aggancio.riferimento)}: "
                "aggiungi le coppie da quella camera, o togli prima le sue coppie"
            )
        coppia = CoppiaTempi(
            int(t_locale_ns), int(self.video.tempi_ns[indice_frame]), self.incertezza_coppia_ns(id_sorgente),
            Provenienza.MISURATO_MANUALE, f"evento comune: {descrizione.strip() or 'senza nome'}",
        )  # fmt: skip
        coppie = [*self.coppie_sincronizzazione(id_sorgente), coppia]
        self.sessione.aggancia(id_sorgente, stima_aggancio(coppie, self.id_video))
        self.modificata = True

    def rimuovi_coppia(self, id_sorgente: str, indice: int) -> None:
        coppie = self.coppie_sincronizzazione(id_sorgente)
        del coppie[indice]
        riferimento = self.sessione.agganci[id_sorgente].riferimento
        aggancio = stima_aggancio(coppie, riferimento) if coppie else self._aggancio_provvisorio(id_sorgente)
        self.sessione.aggancia(id_sorgente, aggancio)
        self.modificata = True

    def sposta_segnale(self, id_sorgente: str, delta_ns: int) -> None:
        """Fa scorrere la traccia rispetto al video: positivo, più tardi. Diventa (o aggiorna) una
        coppia *Misurata-manuale* "a mano", con l'incertezza di un evento comune; le altre coppie
        restano e pesano secondo la loro incertezza. Per avere la sola traccia spostata a mano, le
        altre si tolgono."""
        aggancio = self.sessione.agganci[id_sorgente]
        coppie = self.coppie_sincronizzazione(id_sorgente)
        precedente = next((c for c in coppie if c.metodo == METODO_A_MANO), None)
        altre = [c for c in coppie if c.metodo != METODO_A_MANO]
        if precedente is not None:
            t_locale = precedente.t_locale_ns
        else:  # il campione sotto il cursore del frame corrente
            t_locale = int(self.sessione.da_master(id_sorgente, self.tempo_master_ns()))
        t_riferimento = int(aggancio.applica(t_locale)) + int(delta_ns)
        # Allineando a vista si corregge anche il ritardo di ricezione: resta la risoluzione di frame e
        # campione, non il ritardo variabile che si aggiunge alle coppie da un evento.
        periodo = self._periodo_campione_ns(id_sorgente)
        incertezza = float(np.sqrt((self.periodo_frame_ms * 1e6) ** 2 / 12 + periodo**2 / 12))
        coppia = CoppiaTempi(t_locale, t_riferimento, incertezza, Provenienza.MISURATO_MANUALE, METODO_A_MANO)
        if self.e_fotocellula(id_sorgente):
            altre = []  # le fotocellule si spostano tutte insieme: lo spostamento prende il posto delle porte
        self.sessione.aggancia(id_sorgente, stima_aggancio([*altre, coppia], aggancio.riferimento))
        self.modificata = True

    def _periodo_campione_ns(self, id_sorgente: str) -> float:
        """La risoluzione nel tempo di un campione: il periodo, o il millesimo delle fotocellule."""
        if self.e_fotocellula(id_sorgente):
            return float(RISOLUZIONE_FOTOCELLULE_NS)

        def calcola() -> float:
            intervalli = np.diff(self.segnale(id_sorgente).tempi_ns)
            return float(np.median(intervalli[intervalli > 0])) if np.any(intervalli > 0) else 0.0

        return self._ricorda(("periodo campione", id_sorgente), calcola, TEMPI)

    # ----------------------------------------------------------------------- fotocellule

    def e_fotocellula(self, id_sorgente: str) -> bool:
        sorgente = self.sessione.sorgenti.get(id_sorgente)
        return sorgente is not None and sorgente.importazione.get("importatore") == IMPORTATORE_FOTOCELLULE

    def fotocellule(self) -> list[str]:
        return [s.id for s in self.sorgenti_segnale if self.e_fotocellula(s.id)]

    def ora_della_ripresa(self) -> datetime | None:
        """Ora locale della ripresa, dai metadati del video: per riconoscere la prova accanto."""
        creazione = self.sorgente.metadati.get("creazione")
        try:  # a volte il contenitore ripete il valore: «2026-10-09T16:22:02Z;2026-10-09T16:22:02Z»
            quando = datetime.fromisoformat(str(creazione.valore).split(";")[0]) if creazione else None
        except ValueError:
            return None
        if quando is not None and quando.tzinfo is not None:
            quando = quando.astimezone().replace(tzinfo=None)
        return quando

    def aggiungi_fotocellule(self, percorso: Path, riga: int) -> tuple[str, tuple[str, ...]]:
        """La prova di una riga dell'esportazione delle fotocellule, allineata in modo provvisorio (il via
        sul primo frame) finché non si aggancia una porta. Niente grafico: si vede come traccia e sul
        video. Ritorna l'id e gli avvisi."""
        risultato = importa_fotocellule(percorso, riga, self.nuovo_id_segnale(Path("fotocellule")))
        self.sessione.aggiungi_sorgente(risultato.sorgente)
        self.sessione.aggancia(risultato.sorgente.id, self._aggancio_provvisorio(risultato.sorgente.id))
        self.modificata = True
        avvisi = list(risultato.avvisi)
        # Con una prova di Tekna-Cam Lab: le porte devono essere quelle del layout scelto nell'app.
        layout = self.sessione.impostazioni.get("prova_lab", {}).get("porte")
        if layout and layout.get("distanze_m"):
            qui = [round(p, 3) for p in risultato.sorgente.tracce[0].valori[1:, 0]]
            if qui != [round(d, 3) for d in layout["distanze_m"]]:
                di_qui = ", ".join(f"{d:g}" for d in qui)
                dell_app = ", ".join(f"{d:g}" for d in layout["distanze_m"])
                avvisi.append(
                    f"le porte di questa prova ({di_qui} m) non sono quelle del layout scelto nell'app "
                    f"({dell_app} m): è la prova giusta?"
                )
        return risultato.sorgente.id, tuple(avvisi)

    def porte(self, id_sorgente: str) -> list[PortaFotocellula]:
        """Il via e le porte, con il frame della camera corrente in cui cadono e lo scarto di quelle
        agganciate."""
        segnale = self.segnale(id_sorgente)
        secondi = self.secondi_sessione(self.sessione.in_master(id_sorgente, segnale.tempi_ns)[0])
        aggancio = self.sessione.agganci[id_sorgente]
        coppie = {
            c.metodo.split(":")[0]: c
            for c in self.coppie_sincronizzazione(id_sorgente)
            if c.metodo.startswith(f"{METODO_PORTA} ")
        }
        porte = []
        for i, (t_ns, (distanza, velocita)) in enumerate(zip(segnale.tempi_ns, segnale.valori, strict=True)):
            nome = "via" if i == 0 else f"{distanza:g} m"
            coppia = coppie.get(f"{METODO_PORTA} {nome}")
            scarto = None
            if coppia is not None:
                scarto = (coppia.t_riferimento_ns - float(aggancio.applica(coppia.t_locale_ns))) / 1e6
            porte.append(
                PortaFotocellula(
                    nome, float(distanza), float(t_ns) / 1e9,
                    None if i == 0 else float(t_ns - segnale.tempi_ns[i - 1]) / 1e9,
                    None if np.isnan(velocita) else float(velocita), float(secondi[i]),
                    self._frame_dopo(float(secondi[i])), scarto,
                )
            )  # fmt: skip
        return porte

    def aggancia_porta(self, id_sorgente: str, indice_porta: int) -> None:
        """Il frame corrente è il primo con l'atleta oltre il raggio della porta (anca o busto): il
        passaggio cade tra questo frame e il precedente. Le porte agganciate si combinano; la stessa
        porta agganciata di nuovo prende il posto della precedente. Gli agganci stanno sull'orologio
        della camera di riferimento: si possono prendere da camere diverse, già sincronizzate."""
        nome = self.porte(id_sorgente)[indice_porta].nome
        tempi = self.video.tempi_ns
        istante = (tempi[self.indice - 1] + tempi[self.indice]) // 2 if self.indice > 0 else tempi[0]
        t_master = int(self.sessione.in_master(self.id_video, int(istante))[0])
        incertezza = float(
            np.sqrt((self.periodo_frame_ms * 1e6) ** 2 / 12 + RISOLUZIONE_FOTOCELLULE_NS**2 / 12)
        )
        camera = self.nome_camera(self.id_video).split(" · ")[0]
        coppia = CoppiaTempi(
            int(self.segnale(id_sorgente).tempi_ns[indice_porta]), t_master, incertezza,
            Provenienza.MISURATO_MANUALE, f"{METODO_PORTA} {nome}: {camera} frame {self.indice + 1}",
        )  # fmt: skip
        altre = [
            c
            for c in self.coppie_sincronizzazione(id_sorgente)
            if c.metodo.startswith(f"{METODO_PORTA} ") and not c.metodo.startswith(f"{METODO_PORTA} {nome}:")
        ]
        self.sessione.aggancia(id_sorgente, stima_aggancio([*altre, coppia], self.sessione.riferimento))
        self.modificata = True

    def togli_agganci_porte(self, id_sorgente: str) -> None:
        self.sessione.aggancia(id_sorgente, self._aggancio_provvisorio(id_sorgente))
        self.modificata = True

    def fotocellule_nel_frame(self, indice: int | None = None) -> list[LetturaFotocellule]:
        """Per ogni prova delle fotocellule, dal via a un secondo dopo l'ultima porta: il tempo dal via
        e la porta passata in questo frame (il primo frame dopo il passaggio)."""
        indice = self.indice if indice is None else indice
        adesso = float(self.secondi_dei_frame()[indice])
        letture = []
        for id_sorgente in self.fotocellule():
            porte = self.porte(id_sorgente)
            tempo = adesso - porte[0].secondi
            if not 0 <= tempo <= porte[-1].tempo_s + DOPO_L_ARRIVO_S:
                continue
            porta = next((p for p in porte[1:] if p.frame == indice), None)
            letture.append(LetturaFotocellule(tempo, porta, self.sincronizzato(id_sorgente)))
        return letture

    def tracce_fotocellule(self) -> list[TracciaFotocellule]:
        def calcola() -> tuple[TracciaFotocellule, ...]:
            return tuple(
                TracciaFotocellule(
                    id_sorgente,
                    tuple((p.secondi, p.nome) for p in self.porte(id_sorgente)),
                    self.sincronizzato(id_sorgente),
                )
                for id_sorgente in self.fotocellule()
            )

        return list(self._ricorda(("tracce fotocellule",), calcola, TEMPI))

    def descrivi_sincronizzazione(self, id_sorgente: str) -> str:
        if not self.sincronizzato(id_sorgente):
            return "da sincronizzare: tempi provvisori (inizio del segnale sul primo frame)"
        aggancio = self.sessione.agganci[id_sorgente]
        coppie = self.coppie_sincronizzazione(id_sorgente)
        quante = "1 coppia" if len(coppie) == 1 else f"{len(coppie)} coppie"
        testo = f"{quante}, incertezza ±{aggancio.incertezza_offset_ns / 1e6:.1f} ms"
        if len(coppie) > 1:
            scarti = [c.t_riferimento_ns - int(aggancio.applica(c.t_locale_ns)) for c in coppie]
            testo += f", scarto massimo {max(abs(x) for x in scarti) / 1e6:.1f} ms"
        if aggancio.deriva_stimata:
            testo += f", deriva {aggancio.deriva_ppm:+.0f} ± {aggancio.incertezza_deriva_ppm:.0f} ppm"
        return testo

    # ----------------------------------------------------------------------- appoggi dagli IMU

    def _canali_per_grandezza(self, id_sorgente: str, grandezza: str) -> list[int] | None:
        canali = self.segnale(id_sorgente).canali
        indici = [
            next((i for i, c in enumerate(canali) if c.grandezza == grandezza and c.asse == asse), None)
            for asse in "xyz"
        ]
        return None if None in indici else indici  # type: ignore[return-value]

    def sensori_dei_piedi(self) -> list[tuple[str, str | None]]:
        """IMU con accelerazione e velocità angolare sui tre assi, e il lato se si capisce dal nome."""
        risultato = []
        for sorgente in self.sorgenti_segnale:
            if self._canali_per_grandezza(sorgente.id, "accelerazione") is None:
                continue
            if self._canali_per_grandezza(sorgente.id, "velocità angolare") is None:
                continue
            nome = f"{sorgente.importazione.get('posizione', '')} {sorgente.id}".lower()
            lato = "sx" if "sx" in nome else "dx" if "dx" in nome else None
            risultato.append((sorgente.id, lato))
        return risultato

    def _istanti_eventi(self, etichetta: str) -> np.ndarray:
        """Istanti (s della sessione) degli eventi segnati a mano con questa etichetta, nella camera
        corrente: a metà tra il frame dell'evento e il precedente, dove cade l'istante vero."""
        traccia = self.sessione.derivate.get(self.nome_eventi)
        if not isinstance(traccia, TracciaEventi):
            return np.empty(0)
        istanti = []
        for evento in traccia.eventi:
            if etichetta_standard(evento.etichetta) != etichetta or (evento.metodo or "").startswith(
                METODO_APPOGGIO_IMU
            ):
                continue
            indice = int(np.searchsorted(self.video.pts, evento.pts))
            prima, adesso = (
                float(self.secondi_sessione(self.tempo_master_ns(k))) for k in (max(indice - 1, 0), indice)
            )
            istanti.append((prima + adesso) / 2 if indice > 0 else adesso)
        return np.array(sorted(istanti))

    def _frame_dopo(self, secondi: float) -> int | None:
        """Il primo frame della camera corrente al o dopo un istante (s della sessione)."""
        tempi = self.secondi_sessione(self.sessione.in_master(self.id_video, self.video.tempi_ns)[0])
        indice = int(np.searchsorted(tempi, secondi - 1e-9))
        return indice if indice < self.n_frame and secondi >= tempi[0] - 1e-9 else None

    def appoggi_dagli_imu(
        self, id_sorgente: str, lato: str, parametri: ParametriAppoggiImu | None = None
    ) -> list[AppoggioProposto]:
        """Contatti (picco d'impatto) e stacchi (picco di rotazione di spinta) dall'IMU di un piede,
        confrontati con gli eventi segnati a mano nella camera corrente."""
        accelerazione = self._canali_per_grandezza(id_sorgente, "accelerazione")
        giroscopio = self._canali_per_grandezza(id_sorgente, "velocità angolare")
        if accelerazione is None or giroscopio is None:
            raise ValueError("servono accelerazione e velocità angolare sui tre assi")
        segnale = self.segnale(id_sorgente)
        quieti = self.appoggi_quieti(id_sorgente)
        appoggi = quieti or rileva_appoggi(
            segnale.tempi_ns, segnale.valori[:, accelerazione], segnale.valori[:, giroscopio], parametri
        )
        segnati = {tipo: self._istanti_eventi(f"{tipo} {lato}") for tipo in ("contatto", "stacco")}
        # Il sensore può seguire il video di qualche decimo di secondo: si accoppia dopo aver tolto il
        # ritardo misurato sugli eventi segnati, e Δ lo comprende (è lo spostamento da fare).
        ritardo = self.ritardo_imu(id_sorgente, lato, parametri)
        ritardo_s = ritardo.ritardo_s if ritardo is not None and ritardo.affidabile else 0.0

        def secondi(t_locale: int) -> float:
            return float(self.secondi_sessione(self.sessione.in_master(id_sorgente, t_locale)[0]))

        def scarto(istante: float | None, tipo: str) -> float | None:
            vicini = segnati[tipo]
            if istante is None or not len(vicini):
                return None
            k = int(np.argmin(np.abs(vicini + ritardo_s - istante)))
            vicino = abs(vicini[k] + ritardo_s - istante) <= ACCOPPIAMENTO_EVENTI_S
            return (istante - vicini[k]) * 1000 if vicino else None

        proposti = []
        for appoggio in appoggi:
            contatto = secondi(appoggio.contatto_ns)
            stacco = None if appoggio.stacco_ns is None else secondi(appoggio.stacco_ns)
            proposto = AppoggioProposto(
                lato, contatto, stacco, self._frame_dopo(contatto),
                None if stacco is None else self._frame_dopo(stacco), appoggio.picco_g, appoggio.incerto,
                scarto(contatto, "contatto"), scarto(stacco, "stacco"),
            )  # fmt: skip
            if isinstance(appoggio, AppoggioQuieto):
                proposto = replace(
                    proposto, quieto=True, stimato=bool(appoggio.stimato), frenata=appoggio.frenata,
                    decelerazione_g=appoggio.decelerazione_g, inizio_quieto_s=secondi(appoggio.quieto_ns[0]),
                    durata_sensore_ms=appoggio.durata_sensore_s * 1000,
                    contatto_locale_ms=round((appoggio.contatto_ns - int(segnale.tempi_ns[0])) / 1e6),
                )  # fmt: skip
            proposti.append(proposto)
        return proposti

    # ----------------------------------------------------------------------- appoggi dal tratto quieto

    @property
    def taratura(self) -> Taratura:
        """La taratura degli appoggi, letta dalla cartella dati dell'utente la prima volta che serve."""
        if self._taratura is None:
            self._taratura = leggi_taratura(self.cartella_taratura)
        return self._taratura

    def appoggi_quieti(self, id_sorgente: str) -> list[AppoggioQuieto]:
        """Gli appoggi di un piede dal tratto quieto del suo sensore (`tva_core.appoggi_quieti`), con
        lo stacco corretto dalla taratura. Vuoto se il sensore non è allineato o se non si corre:
        allora valgono i picchi, come prima."""
        if id_sorgente not in self.sessione.sorgenti or not self.si_puo_allineare(id_sorgente):
            return []
        allineamento = self._allineamento_di(id_sorgente)
        if allineamento is None:
            return []
        segnale = self.segnale(id_sorgente)
        correzione = (self.taratura.correzione_ms() or 0.0) / 1000

        def calcola() -> list[AppoggioQuieto]:
            canali = self._canali_imu(id_sorgente)
            giro = self._canali_per_grandezza(id_sorgente, "velocità angolare")
            valori = segnale.valori
            return rileva_appoggi_quieti(
                segnale.tempi_ns, valori[:, canali[0]], valori[:, giro], valori[:, canali[1][0]],
                valori[:, canali[1][1]], allineamento, ParametriQuieti(correzione_stacco_s=correzione),
            )  # fmt: skip

        return self._ricorda_per(
            ("appoggi quieti", id_sorgente, correzione), (segnale, allineamento), calcola
        )

    def _firma_dei_quieti(self, id_sorgente: str) -> tuple:
        """Cambia quando cambiano gli appoggi dal tratto quieto di un sensore (il reset, la taratura):
        per i calcoli ricordati che ne dipendono."""
        quieti = self.appoggi_quieti(id_sorgente)
        return (id(quieti) if quieti else None, len(quieti))

    def confronti_per_la_taratura(self) -> list[CampioneTaratura]:
        """Gli appoggi di questa prova segnati a mano per intero (contatto e stacco dello stesso piede,
        nella camera corrente) che il sensore del piede ha misurato: per ognuno la durata segnata e
        quella vista dal sensore, senza correzione."""
        oggi = date.today().isoformat()
        confronti = []
        for id_sorgente, lato in self.sensori_dei_piedi():
            if lato is None or not self.appoggi_quieti(id_sorgente):
                continue
            ritardo = self.ritardo_imu(id_sorgente, lato, self.parametri_appoggi_imu(id_sorgente))
            ritardo_s = ritardo.ritardo_s if ritardo is not None and ritardo.affidabile else 0.0
            misurati = [p for p in self.appoggi_imu(id_sorgente, lato) if not p.stimato and not p.incerto]
            segnati = appoggi_segnati(
                self._istanti_eventi(f"contatto {lato}"), self._istanti_eventi(f"stacco {lato}")
            )
            prova = self.sessione.sorgenti[id_sorgente].impronta.sha256
            for contatto, stacco in segnati:
                vicini = [p for p in misurati if abs(p.contatto_s - contatto - ritardo_s) <= ACCOPPIAMENTO_S]
                if vicini:
                    scelto = min(vicini, key=lambda p: abs(p.contatto_s - contatto - ritardo_s))
                    confronti.append(
                        CampioneTaratura(
                            prova,
                            lato,
                            scelto.contatto_locale_ms,
                            (stacco - contatto) * 1000,
                            scelto.durata_sensore_ms,
                            oggi,
                        )
                    )
        return confronti

    def aggiorna_taratura(self) -> int:
        """Mette nella taratura i confronti di questa prova, al posto di quelli che aveva, e la salva
        nella cartella dati dell'utente. Si chiama a ogni salvataggio. Ritorna quanti sono; se la prova
        non ne ha e non ne aveva, non scrive niente."""
        confronti = self.confronti_per_la_taratura()
        taratura = leggi_taratura(self.cartella_taratura)  # com'è adesso su disco: altre prove aperte
        nuova = taratura
        for id_sorgente, lato in self.sensori_dei_piedi():
            if lato is None:
                continue
            prova = self.sessione.sorgenti[id_sorgente].impronta.sha256
            suoi = [c for c in confronti if (c.prova, c.lato) == (prova, lato)]
            if suoi or any(c.lato == lato for c in taratura.della_prova(prova)):
                nuova = nuova.con_prova(prova, lato, suoi)
        if nuova != taratura:
            salva_taratura(nuova, self.cartella_taratura)
        if nuova != self._taratura:
            self._taratura = nuova
            self.revisione += 1  # gli stacchi cambiano con la correzione: i calcoli ricordati si rifanno
        return len(confronti)

    def ricomincia_taratura(self) -> None:
        """Butta via tutti i confronti: la correzione torna a zero finché non se ne segnano altri."""
        self._taratura = Taratura()
        salva_taratura(self._taratura, self.cartella_taratura)
        self.revisione += 1

    def volo_dopo(self, lato: str, stacco_s: float | None) -> float | None:
        """Il volo che segue l'appoggio di un piede (s): dallo stacco al contatto dell'altro piede
        visto dal suo sensore, se arriva entro 0,4 s."""
        if stacco_s is None:
            return None
        altri = [f.inizio_s for f in self.fasi_di_appoggio("imu") if f.lato != lato and f.inizio_s > stacco_s]
        return min(altri) - stacco_s if altri and min(altri) - stacco_s < 0.4 else None

    # ----------------------------------------------------------------------- fasi di appoggio e volo

    def _ricorda(self, chiave: tuple, calcola, dipende: str | None = None):
        """Il risultato di `calcola()` finché non cambia quello da cui dipende: `dipende` è PUNTI o
        TEMPI; senza, qualunque modifica della sessione lo fa ricalcolare."""
        segno = self.revisione if dipende is None else (dipende, self._revisioni[dipende])
        chiave = (segno, self.id_video, *chiave)
        if chiave not in self._memoria:
            validi = {self.revisione, *self._revisioni.items()}
            if any(k[0] not in validi for k in self._memoria):
                self._memoria = {k: v for k, v in self._memoria.items() if k[0] in validi}
            self._memoria[chiave] = calcola()
        return self._memoria[chiave]

    def parametri_appoggi_imu(self, id_sorgente: str) -> ParametriAppoggiImu:
        """Le scelte fatte nella finestra degli appoggi dagli IMU (soglia, verso della spinta)."""
        dati = self.sessione.presentazione.get("appoggi_imu", {}).get(id_sorgente, {})
        return ParametriAppoggiImu(soglia_impatto_g=dati.get("soglia", 8.0), verso_spinta=dati.get("verso"))

    def imposta_parametri_appoggi_imu(self, id_sorgente: str, soglia_g: float, verso: int | None) -> None:
        attuali = self.parametri_appoggi_imu(id_sorgente)
        if (attuali.soglia_impatto_g, attuali.verso_spinta) == (soglia_g, verso):
            return
        self.sessione.presentazione.setdefault("appoggi_imu", {})[id_sorgente] = {
            "soglia": soglia_g,
            "verso": verso,
        }
        self.modificata = True

    def appoggi_imu(self, id_sorgente: str, lato: str) -> list[AppoggioProposto]:
        """Gli appoggi proposti dall'IMU di un piede, con soglia e verso scelti, ricordati finché la
        sessione non cambia: servono a ogni disegno (fasce, segni sui grafici)."""
        return self._ricorda(
            ("appoggi_imu", id_sorgente, lato, self._firma_dei_quieti(id_sorgente)),
            lambda: self.appoggi_dagli_imu(id_sorgente, lato, self.parametri_appoggi_imu(id_sorgente)),
            TEMPI,
        )

    def secondi_dei_frame(self) -> np.ndarray:
        """Il tempo della sessione (s) di ogni frame della camera corrente."""
        return self._ricorda(
            ("frame",),
            lambda: self.secondi_sessione(self.sessione.in_master(self.id_video, self.video.tempi_ns)[0]),
            TEMPI,
        )

    def fasi_di_appoggio(self, fonte: str) -> list[FaseAppoggio]:
        """Gli appoggi dagli eventi segnati ("eventi"), dagli IMU dei piedi ("imu") o da tutti e due."""

        def calcola() -> list[FaseAppoggio]:
            fasi = []
            if fonte in ("eventi", "entrambi"):
                for lato, contatto, stacco in appoggi_da_eventi(
                    self._eventi_nel_tempo(self._camere_per_analisi())
                ):
                    fasi.append(FaseAppoggio(lato, contatto.istante_s, stacco.istante_s, "eventi"))
            if fonte in ("imu", "entrambi"):
                for id_sorgente, lato in self.sensori_dei_piedi():
                    if lato is None:
                        continue
                    for proposto in self.appoggi_imu(id_sorgente, lato):
                        if proposto.stacco_s is not None:
                            fasi.append(
                                FaseAppoggio(
                                    lato,
                                    proposto.contatto_s,
                                    proposto.stacco_s,
                                    "imu",
                                    bool(proposto.incerto) or proposto.stimato,
                                )
                            )
            return sorted(fasi, key=lambda f: (f.inizio_s, f.fonte))

        firme = (
            tuple(self._firma_dei_quieti(s) for s, _ in self.sensori_dei_piedi()) if fonte != "eventi" else ()
        )
        return self._ricorda(("fasi", fonte, firme), calcola, TEMPI)

    @staticmethod
    def voli(fasi: list[FaseAppoggio]) -> list[tuple[float, float]]:
        """I voli tra uno stacco e il contatto dell'altro piede, nella stessa fonte."""
        voli = []
        for fonte in {f.fonte for f in fasi}:
            proprie = sorted((f for f in fasi if f.fonte == fonte), key=lambda f: f.inizio_s)
            for prima, dopo in pairwise(proprie):
                if dopo.lato != prima.lato and dopo.inizio_s > prima.fine_s:
                    voli.append((prima.fine_s, dopo.inizio_s))
        return sorted(voli)

    def fase_nel_frame(self, fonte: str, indice: int | None = None) -> FaseNelTempo | None:
        """La fase nel frame: dagli eventi se ce ne sono (con "entrambi"), altrimenti dagli IMU."""
        if fonte == "nessuna":
            return None
        adesso = float(self.secondi_dei_frame()[self.indice if indice is None else indice])
        fasi = self.fasi_di_appoggio("eventi") if fonte in ("eventi", "entrambi") else []
        if not fasi and fonte in ("imu", "entrambi"):
            fasi = [f for f in self.fasi_di_appoggio("imu") if not f.incerto]
        for fase in fasi:
            if fase.inizio_s <= adesso < fase.fine_s:
                return FaseNelTempo(
                    "appoggio", fase.lato, adesso - fase.inizio_s, fase.fine_s - fase.inizio_s, fase.fonte
                )
        for inizio, fine in self.voli(fasi):
            if inizio <= adesso < fine:
                return FaseNelTempo("volo", None, adesso - inizio, fine - inizio, fasi[0].fonte)
        return None

    def ritardo_imu(
        self, id_sorgente: str, lato: str, parametri: ParametriAppoggiImu | None = None
    ) -> RitardoImu | None:
        """Di quanto l'IMU di un piede segue il video, misurato sui contatti e stacchi segnati a mano
        dello stesso piede (None se non ce ne sono)."""
        accelerazione = self._canali_per_grandezza(id_sorgente, "accelerazione")
        if accelerazione is None:
            return None

        def calcola() -> RitardoImu | None:
            segnale = self.segnale(id_sorgente)
            contatti, stacchi = (self._istanti_eventi(f"{tipo} {lato}") for tipo in ("contatto", "stacco"))
            quieti = [a for a in self.appoggi_quieti(id_sorgente) if not a.stimato and not a.incerto]
            if quieti:
                # Con il sensore allineato il ritardo si misura sugli appoggi, non sui picchi di |a|.
                def secondi(locali: list[int]) -> np.ndarray:
                    master = self.sessione.in_master(id_sorgente, np.array(locali, dtype=np.int64))[0]
                    return self.secondi_sessione(master)

                return ritardo_dagli_appoggi(
                    secondi([a.contatto_ns for a in quieti]), secondi([a.stacco_ns for a in quieti]),
                    contatti, stacchi,
                )  # fmt: skip
            tempi = self.secondi_sessione(self.sessione.in_master(id_sorgente, segnale.tempi_ns)[0])
            modulo = np.linalg.norm(np.nan_to_num(segnale.valori[:, accelerazione]), axis=1) / G_STANDARD
            return stima_ritardo_imu(tempi, modulo, contatti, stacchi, parametri)

        chiave = ("ritardo", id_sorgente, lato, parametri, self._firma_dei_quieti(id_sorgente))
        return self._ricorda(chiave, calcola, TEMPI)

    # ----------------------------------------------------------------------- allineamento sul bacino

    def sensore_del_bacino(self) -> str | None:
        """L'IMU sul bacino (sacro), dalla posizione di Tekna-Cam Lab o dal nome."""
        for sorgente in self.sorgenti_segnale:
            nome = f"{sorgente.importazione.get('posizione', '')} {sorgente.id}".lower()
            if (
                any(p in nome for p in ("sacro", "bacino", "pelvi"))
                and self._canali_per_grandezza(sorgente.id, "accelerazione") is not None
            ):
                return sorgente.id
        return None

    def _modulo_nel_tempo(self, id_sorgente: str) -> tuple[np.ndarray, np.ndarray]:
        """Tempi (s della sessione) e |a| (g) di un IMU, con la sincronizzazione attuale."""
        segnale = self.segnale(id_sorgente)
        tempi = self.secondi_sessione(self.sessione.in_master(id_sorgente, segnale.tempi_ns)[0])
        accelerazione = self._canali_per_grandezza(id_sorgente, "accelerazione")
        return tempi, np.linalg.norm(np.nan_to_num(segnale.valori[:, accelerazione]), axis=1) / G_STANDARD

    def _contatti_grezzi_del_bacino(self) -> np.ndarray:
        id_bacino = self.sensore_del_bacino()
        if id_bacino is None:
            return np.empty(0)
        tempi, modulo = self._modulo_nel_tempo(id_bacino)
        return contatti_dal_bacino(tempi, modulo, self._periodo_campione_ns(id_bacino) / 1e9)

    def contatti_del_bacino(self) -> np.ndarray:
        """Gli istanti (s della sessione) in cui il bacino torna a terra: la fine di ogni volo. A bacino
        allineato valgono di più i contatti segnati sul video: uno del bacino vicino a un contatto segnato
        (entro 150 ms) ma non abbastanza da coincidere è falso (per esempio alla partenza, dove non c'è volo
        prima) e si toglie."""
        contatti = self._contatti_grezzi_del_bacino()
        segnati = np.concatenate([self._istanti_eventi(f"contatto {lato}") for lato in ("dx", "sx")])
        if not len(segnati) or not len(contatti):
            return contatti
        distanze = np.abs(contatti[:, None] - segnati[None, :]).min(axis=1)
        return contatti[(distanze <= ACCOPPIAMENTO_BACINO_S) | (distanze > CONFLITTO_BACINO_S)]

    def allinea_bacino_sui_contatti(self) -> tuple[float, int]:
        """Fa scorrere il bacino perché i suoi contatti cadano su quelli segnati sul video, di tutti e due
        i piedi: lo spostamento che ne accoppia di più (entro 15 ms), rifinito con la mediana. Servono
        almeno due contatti con un volo prima (il primo dalla partenza non ce l'ha). Ritorna lo spostamento
        in ms e i contatti accoppiati."""
        id_bacino = self.sensore_del_bacino()
        if id_bacino is None:
            raise ValueError("nessun IMU sul bacino (sacro)")
        bacino = self._contatti_grezzi_del_bacino()
        segnati = np.sort(np.concatenate([self._istanti_eventi(f"contatto {lato}") for lato in ("dx", "sx")]))
        candidati = [
            b - s for b in bacino for s in segnati if RICERCA_RITARDO_S[0] <= b - s <= RICERCA_RITARDO_S[1]
        ]

        def accoppiati(spostamento: float) -> list[float]:
            vicini = [bacino[np.argmin(np.abs(bacino - s - spostamento))] - s for s in segnati]
            return [v for v in vicini if abs(v - spostamento) <= ACCOPPIAMENTO_BACINO_S]

        if not candidati:
            raise ValueError("nessun contatto del bacino vicino ai contatti segnati")
        migliore = max(candidati, key=lambda d: (len(accoppiati(d)), -abs(d)))
        scarti = accoppiati(migliore)
        if len(scarti) < 2:
            raise ValueError(
                "servono almeno due contatti segnati che il bacino riconosce (con un volo prima): segnane "
                "altri lungo la corsa"
            )
        ritardo = float(np.median(scarti))
        self.sposta_segnale(id_bacino, -round(ritardo * 1e9))
        return -ritardo * 1000, len(scarti)

    def contatti_del_bacino_per_lato(self) -> dict[str, np.ndarray]:
        """I contatti del bacino divisi per piede. Dentro un gruppo di contatti vicini (al massimo due passi
        l'uno dall'altro: uno perso si conta) i lati alternano, destro e sinistro; il gruppo prende il lato
        da un suo contatto che coincide con uno segnato sul video. Un gruppo senza contatti segnati non si
        usa: oltre un buco lungo contare i passi sbaglia (in accelerazione il passo va da 0,21 a 0,35 s)."""
        bacino = self.contatti_del_bacino()
        segnati = [(t, lato) for lato in ("dx", "sx") for t in self._istanti_eventi(f"contatto {lato}")]
        intervalli = np.diff(bacino)
        brevi = intervalli[intervalli < PASSO_MASSIMO_S]
        if not len(brevi) or not segnati:
            return {}
        passo = float(np.median(brevi))
        gruppo = np.concatenate([[0], np.cumsum(intervalli > 2.5 * passo)])
        passi = np.concatenate([[0], np.cumsum(np.maximum(1, np.rint(intervalli / passo)))])
        lati = np.full(len(bacino), "", dtype=object)
        altro = {"dx": "sx", "sx": "dx"}
        for t, lato in segnati:
            k = int(np.argmin(np.abs(bacino - t)))
            if abs(bacino[k] - t) > ACCOPPIAMENTO_BACINO_S or lati[k]:
                continue
            for n in np.flatnonzero(gruppo == gruppo[k]):
                lati[n] = lato if (passi[n] - passi[k]) % 2 == 0 else altro[lato]
        return {lato: bacino[lati == lato] for lato in ("dx", "sx")} if any(lati) else {}

    def allinea_piedi_sul_bacino(self) -> list[tuple[str, int, int]]:
        """Ogni tratto continuo dell'orologio dei piedi (IMU di Tekna-Cam Lab) spostato perché i suoi
        impatti cadano sui contatti del bacino; i tratti senza impatti come il più vicino. Dentro un tratto i
        campioni restano a passo esatto. Ritorna per ogni piede: id, impatti usati, tratti.

        I tratti si contano sui campioni del file: il conto si fa sui sensori interi, anche se sono
        ritagliati, e il ritaglio torna alla fine."""
        with self._sensori_interi():
            return self._allinea_piedi_sul_bacino()

    def _allinea_piedi_sul_bacino(self) -> list[tuple[str, int, int]]:
        per_lato = self.contatti_del_bacino_per_lato()
        if not per_lato:
            raise ValueError(
                "nessun contatto del bacino riconosciuto: serve l'IMU del sacro, con i voli registrati, e "
                "un contatto segnato sul video su cui il bacino sia già allineato"
            )
        risultati = []
        for id_sorgente, lato in self.sensori_dei_piedi():
            sorgente = self.sessione.sorgenti[id_sorgente]
            if lato is None or sorgente.importazione.get("importatore") != IMPORTATORE_LAB:
                continue
            tempi, modulo = self._modulo_nel_tempo(id_sorgente)
            soglia = self.parametri_appoggi_imu(id_sorgente).soglia_impatto_g
            inizi = tratti_del_flusso(sorgente)
            impatti = impatti_del_piede(tempi, modulo, soglia)
            correzioni, usati = correzioni_dei_tratti(tempi, inizi, impatti, per_lato[lato])
            if not correzioni:
                continue
            precedenti = {int(i): int(d) for i, d in sorgente.importazione.get("correzioni_tratti", [])}
            totali = [(inizio, precedenti.get(inizio, 0) + round(d * 1e9)) for inizio, d in correzioni]
            self.sessione.sostituisci_sorgente(correggi_tratti(sorgente, totali))
            risultati.append((id_sorgente, usati, len(inizi)))
        if risultati:
            self.modificata = True
        return risultati

    def allinea_sui_contatti(self, id_sorgente: str, lato: str) -> float:
        """Fa scorrere la traccia del ritardo misurato sugli eventi segnati a mano dello stesso piede:
        serve almeno un appoggio intero (contatto e stacco). Ritorna lo spostamento in ms."""
        ritardo = self.ritardo_imu(id_sorgente, lato, self.parametri_appoggi_imu(id_sorgente))
        if ritardo is None or not ritardo.affidabile:
            if self.appoggi_quieti(id_sorgente):
                raise ValueError(
                    f"segna il contatto di almeno un appoggio del piede {lato} con i pulsanti della scheda "
                    "Eventi (i momenti chiave non contano): deve cadere su un appoggio visto dal sensore, "
                    "entro mezzo secondo"
                )
            raise ValueError(
                f"segna contatto e stacco di almeno un appoggio del piede {lato} con i pulsanti della "
                "scheda Eventi (i momenti chiave non contano): devono cadere sull'impatto e sulla "
                "frustata dello stacco nell'IMU, entro mezzo secondo"
            )
        self.sposta_segnale(id_sorgente, -round(ritardo.ritardo_s * 1e9))
        return -ritardo.ritardo_s * 1000

    def aggiungi_appoggi_imu(self, id_sorgente: str, proposti: list[AppoggioProposto]) -> int:
        """Gli appoggi dell'IMU come eventi (*Misurati-automatici*), dove non ce n'è già uno segnato a
        mano; gli incerti no. Ritorna quanti eventi si sono aggiunti."""
        traccia = self.sessione.derivate.get(self.nome_eventi) or TracciaEventi(
            self.nome_eventi, self.madre, ()
        )
        aggiunti = 0
        for proposto in proposti:
            if proposto.incerto or proposto.stimato:
                continue
            del_contatto = "impatto prima del tratto quieto" if proposto.quieto else "picco d'impatto"
            dello_stacco = "fine del tratto quieto" if proposto.quieto else "picco di rotazione di spinta"
            for tipo, frame, scarto_ms, metodo in (
                ("contatto", proposto.frame_contatto, proposto.scarto_contatto_ms, del_contatto),
                ("stacco", proposto.frame_stacco, proposto.scarto_stacco_ms, dello_stacco),
            ):
                if frame is None or scarto_ms is not None:
                    continue
                evento = Evento(
                    int(self.video.pts[frame]), f"{tipo} {proposto.lato}", Provenienza.MISURATO_AUTOMATICO,
                    f"{METODO_APPOGGIO_IMU} {id_sorgente}: {metodo}",
                )  # fmt: skip
                if evento not in traccia.eventi:
                    traccia = traccia.con_evento(evento)
                    aggiunti += 1
        if aggiunti:
            self.sessione.imposta_derivata(traccia)
            self.modificata = True
        return aggiunti

    # ----------------------------------------------------------------------- IMU sul video

    def imu_sul_video(self, id_sorgente: str) -> dict | None:
        """Dove si vede il sensore nel video (un punto) e quale suo asse punta in avanti."""
        return self._impostazioni_segnali.get("sul_video", {}).get(id_sorgente)

    def imposta_imu_sul_video(self, id_sorgente: str, punto: str | None, avanti: str = "+x") -> None:
        """Associa il sensore al punto del video che lo rappresenta (None: toglie l'associazione)."""
        associazioni = self._impostazioni_segnali.setdefault("sul_video", {})
        if punto is None:
            associazioni.pop(id_sorgente, None)
        else:
            if punto not in self.tutti_i_punti:
                raise ValueError(f"punto sconosciuto: {punto!r}")
            if avanti not in ASSI_SENSORE:
                raise ValueError(f"asse non valido: {avanti!r}")
            if self._canali_imu(id_sorgente) is None:
                raise ValueError(
                    "servono accelerazione su x, y, z e angoli su x e y (rollio e beccheggio): "
                    "non è un IMU completo"
                )
            associazioni[id_sorgente] = {"punto": punto, "avanti": avanti}
        self.modificata = True

    def _canali_imu(self, id_sorgente: str) -> tuple[list[int], list[int]] | None:
        """Indici dei canali di accelerazione (x, y, z) e degli angoli (x, y), per grandezza e asse."""
        canali = self.segnale(id_sorgente).canali

        def trova(grandezza: str, asse: str) -> int | None:
            return next(
                (i for i, c in enumerate(canali) if c.grandezza == grandezza and c.asse == asse), None
            )

        accelerazioni = [trova("accelerazione", a) for a in "xyz"]
        angoli = [trova("angolo", a) for a in "xy"]
        if None in accelerazioni or None in angoli:
            return None
        return accelerazioni, angoli  # type: ignore[return-value]

    # ----------------------------------------------------------------------- sensori sul corpo

    def sensori_sul_corpo(self) -> list[SensoreSulCorpo]:
        """Gli IMU completi della sessione (accelerazione su tre assi, rollio e beccheggio), con il
        posto che hanno sull'atleta."""
        sensori = (self.sensore_sul_corpo(sorgente.id) for sorgente in self.sorgenti_segnale)
        return [sensore for sensore in sensori if sensore is not None]

    def sensore_sul_corpo(self, id_sorgente: str) -> SensoreSulCorpo | None:
        """Dove sta un IMU: sul punto che lo rappresenta, sul segmento a cui è stato legato con un clic,
        oppure dove sta di solito un sensore con quel nome (piede, sacro, dorso). None se non è un IMU
        completo."""
        if id_sorgente not in self.sessione.sorgenti or self._canali_imu(id_sorgente) is None:
            return None
        nome = str(self.sessione.sorgenti[id_sorgente].importazione.get("posizione") or id_sorgente)
        dati = self.imu_sul_video(id_sorgente) or {}
        avanti = dati.get("avanti", "+x")
        if dati.get("punto") in self.tutti_i_punti:
            return SensoreSulCorpo(id_sorgente, nome, None, dati["punto"], False, avanti)
        proposto = "ancora" not in dati
        ancora = ancora_predefinita(f"{nome} {id_sorgente}") if proposto else Ancora.da_dict(dati["ancora"])
        if ancora is not None:  # sempre lo stesso oggetto per la stessa ancora: i calcoli in memoria restano
            ancora = self._ancore.setdefault(ancora, ancora)
        return SensoreSulCorpo(id_sorgente, nome, ancora, None, proposto and ancora is not None, avanti)

    def ancora_sotto(self, x: float, y: float) -> Ancora | None:
        """Il segmento del corpo più vicino a un punto del frame corrente, e dove il punto gli sta."""
        return ancora_piu_vicina((x, y), {p.punto: (p.x, p.y) for p in self.punti_nel_frame()})

    def metti_sensore(self, id_sorgente: str, x: float, y: float) -> Ancora | None:
        """Un clic sul video dove si vede il sensore: lo lega al segmento del corpo più vicino, e da lì
        lo segue in tutti i frame e in tutte le camere. La sua accelerazione si accende sul video.
        Ritorna l'ancora; None se nel frame non c'è un segmento e il sensore è finito sul punto più vicino."""
        if self.sensore_sul_corpo(id_sorgente) is None:
            raise ValueError(
                "servono accelerazione su x, y, z e angoli su x e y (rollio e beccheggio): "
                "non è un IMU completo"
            )
        ancora = self.ancora_sotto(x, y)
        mobili = [p for p in self.punti_nel_frame() if not p.fisso]
        if ancora is None and not mobili:
            raise ValueError(
                "in questo fotogramma non ci sono punti del corpo a cui legarlo: "
                "riconosci i punti, o segnane almeno uno"
            )
        associazioni = self._impostazioni_segnali.setdefault("sul_video", {})
        avanti = (associazioni.get(id_sorgente) or {}).get("avanti", "+x")
        if ancora is None:  # nessun segmento (un punto solo, o tutti sovrapposti): vale il punto più vicino
            vicino = min(mobili, key=lambda p: math.hypot(p.x - x, p.y - y))
            associazioni[id_sorgente] = {"punto": vicino.punto, "avanti": avanti}
        else:
            associazioni[id_sorgente] = {"ancora": ancora.in_dict(), "avanti": avanti}
        chi = f"{PREFISSO_IMU}{id_sorgente}"
        if chi not in self.sessione.presentazione.get("vettori", {}).get("accesi", {}):
            self.accendi_freccia(chi, "imu")
        self.modificata = True
        return ancora

    def imposta_asse_del_sensore(self, id_sorgente: str, avanti: str | None) -> None:
        """Quale asse del sensore, montato, punta nel verso di corsa: scelto dal coach, vale al posto
        di quello che trova il reset. None: torna a trovarlo il reset."""
        sensore = self.sensore_sul_corpo(id_sorgente)
        if sensore is None or (avanti is not None and avanti not in ASSI_SENSORE):
            raise ValueError(f"asse non valido: {avanti!r}")
        associazioni = self._impostazioni_segnali.setdefault("sul_video", {})
        dati = dict(associazioni.get(id_sorgente) or {})
        if avanti is None:
            if not dati:
                return  # non aveva scelto niente: resta com'è
            dati["a_mano"] = False
        else:
            if not dati and sensore.ancora is not None:
                dati["ancora"] = sensore.ancora.in_dict()  # la posizione proposta diventa la sua
            dati.update(avanti=avanti, a_mano=True)
        associazioni[id_sorgente] = dati
        self.modificata = True

    def asse_scelto_a_mano(self, id_sorgente: str) -> bool:
        """L'asse in avanti di questo sensore l'ha scelto il coach, e vale al posto del reset. Nelle
        sessioni di prima del reset conta come scelto un asse diverso da quello di partenza (+x)."""
        dati = self.imu_sul_video(id_sorgente) or {}
        return bool(dati["a_mano"]) if "a_mano" in dati else dati.get("avanti", "+x") != "+x"

    def _traccia_del_sensore(self, sensore: SensoreSulCorpo) -> tuple[np.ndarray, np.ndarray] | None:
        """I frame della camera corrente in cui il sensore ha un posto, e il posto (pixel)."""
        if sensore.punto is not None:
            traccia = self.traccia_per_l_analisi(sensore.punto)
            if traccia is None or not len(traccia):
                return None
            if traccia.fisso:
                return np.arange(self.n_frame), np.repeat(traccia.xy[:1], self.n_frame, axis=0)
            return np.searchsorted(self.video.pts, traccia.pts), traccia.xy
        ancora = sensore.ancora
        if ancora is None:
            return None
        a, b = self.traccia_per_l_analisi(ancora.a), self.traccia_per_l_analisi(ancora.b)
        if a is None or b is None or a.fisso or b.fisso or not len(a) or not len(b):
            return None

        def calcola() -> tuple[np.ndarray, np.ndarray]:
            comuni, righe_a, righe_b = np.intersect1d(a.pts, b.pts, return_indices=True)
            return np.searchsorted(self.video.pts, comuni), ancora.posizione(a.xy[righe_a], b.xy[righe_b])

        chiave = ("posto del sensore", self.id_video, sensore.id_sorgente)
        return self._ricorda_per(chiave, (a, b, ancora, self.video), calcola)

    def posizione_del_sensore(
        self, id_sorgente: str, indice: int | None = None
    ) -> tuple[float, float] | None:
        """Dove sta il sensore nel frame (pixel del frame codificato); None se lì non si sa."""
        sensore = self.sensore_sul_corpo(id_sorgente)
        traccia = None if sensore is None else self._traccia_del_sensore(sensore)
        if traccia is None:
            return None
        frame, xy = traccia
        indice = self.indice if indice is None else indice
        riga = int(np.searchsorted(frame, indice))
        if riga >= len(frame) or frame[riga] != indice:
            return None
        return float(xy[riga][0]), float(xy[riga][1])

    def sensori_nel_frame(self, indice: int | None = None) -> list[tuple[SensoreSulCorpo, float, float]]:
        """I sensori che nel frame hanno un posto, per disegnarli sul video."""
        trovati = []
        for sensore in self.sensori_sul_corpo():
            dove = self.posizione_del_sensore(sensore.id_sorgente, indice)
            if dove is not None:
                trovati.append((sensore, *dove))
        return trovati

    # ----------------------------------------------------------------------- il reset dei sensori

    @property
    def reset_scelto(self) -> int | None:
        """Il tempo master (ns) del reset dato dal coach con «Azzera qui»; None: lo trova il programma."""
        scelto = self._vettori.get("reset")
        return None if scelto is None else int(scelto)

    def fermo_dei_sensori(self) -> tuple[int, int] | None:
        """Il momento in cui l'atleta sta fermo in piedi, in tempo master (ns): mezzo secondo prima e
        dopo il reset scelto dal coach, oppure il primo in cui tutti i sensori stanno fermi."""
        scelto = self.reset_scelto
        if scelto is not None:
            return scelto - MEZZO_RESET_NS, scelto + MEZZO_RESET_NS

        def calcola() -> tuple[int, int] | None:
            sensori = []
            for sensore in self.sensori_sul_corpo():
                giro = self._canali_per_grandezza(sensore.id_sorgente, "velocità angolare")
                if giro is None or not self.sessione.agganciata(sensore.id_sorgente):
                    continue
                segnale = self.segnale(sensore.id_sorgente)
                master, _ = self.sessione.in_master(sensore.id_sorgente, segnale.tempi_ns)
                sensori.append((master, segnale.valori[:, giro]))
            return reset_imu.fermo_comune(sensori)

        return self._ricorda(("fermo dei sensori",), calcola, TEMPI)

    def indice_del_fermo(self) -> int | None:
        """Il frame della camera corrente a metà del fermo, per andarci a guardare."""
        fermo = self.fermo_dei_sensori()
        return None if fermo is None else self.indice_del_master((fermo[0] + fermo[1]) // 2)

    def si_puo_allineare(self, id_sorgente: str) -> bool:
        """Un IMU completo che ha anche il giroscopio: senza, il reset non si fa."""
        return (
            self.sensore_sul_corpo(id_sorgente) is not None
            and self._canali_per_grandezza(id_sorgente, "velocità angolare") is not None
        )

    def azzera_qui(self, indice: int | None = None) -> dict[str, bool]:
        """Il reset dato dal coach: in questo fotogramma l'atleta è fermo in piedi. Ritorna, per ogni
        sensore con il giroscopio, se lì sta fermo davvero: chi si muove non prende il reset."""
        self._imposta_vettori("reset", self.tempo_master_ns(indice))
        esito = {}
        for sensore in self.sensori_sul_corpo():
            if self.si_puo_allineare(sensore.id_sorgente):
                esito[sensore.id_sorgente] = self.allineamento_del_sensore(sensore.id_sorgente).fermo
        return esito

    def fermo_da_solo(self) -> None:
        """Toglie il reset dato dal coach: il fermo torna quello che trova il programma."""
        self.sessione.presentazione.get("vettori", {}).pop("reset", None)
        self._cambiata()

    def sensore_invertito(self, id_sorgente: str) -> bool:
        return id_sorgente in self._vettori.get("invertiti", ())

    def inverti_sensore(self, id_sorgente: str) -> None:
        """Scambia avanti e dietro di un sensore: per quando il reset li ha presi al contrario."""
        invertiti = [i for i in self._vettori.get("invertiti", ()) if i != id_sorgente]
        if not self.sensore_invertito(id_sorgente):
            invertiti.append(id_sorgente)
        self._imposta_vettori("invertiti", invertiti)

    def _fermo_del_sensore(self, id_sorgente: str) -> tuple[tuple[int, int] | None, str, bool]:
        """I campioni [inizio, fine) del fermo di un sensore; se non c'è, perché; e se è solo suo (non
        c'è un momento in cui stanno fermi tutti)."""

        def calcola() -> tuple[tuple[int, int] | None, str, bool]:
            segnale = self.segnale(id_sorgente)
            giro = segnale.valori[:, self._canali_per_grandezza(id_sorgente, "velocità angolare")]
            comune = self.fermo_dei_sensori()
            if comune is None or not self.sessione.agganciata(id_sorgente):
                suoi = reset_imu.tratti_fermi(segnale.tempi_ns, giro)
                return (suoi[0], "", True) if suoi else (None, "non c'è un momento in cui sta fermo", False)
            locale = self.sessione.da_master(id_sorgente, np.array(comune))
            tratto = reset_imu.campioni_fra(segnale.tempi_ns, int(locale[0]), int(locale[1]))
            if tratto[1] - tratto[0] < 10:
                return None, "nel momento del fermo i suoi campioni mancano", False
            if self.reset_scelto is not None:
                norma = np.linalg.norm(giro[tratto[0] : tratto[1]], axis=1)
                if not np.all(np.isfinite(norma)) or float(norma.mean()) >= reset_imu.FERMO:
                    return None, "nel momento scelto si muove", False
            return tratto, "", False

        return self._ricorda(("fermo del sensore", id_sorgente), calcola)

    def _allineamento(self, id_sorgente: str, tratto: tuple[int, int]) -> Allineamento | None:
        """Il montaggio di un sensore dato il suo fermo (vedi `tva_core.allineamento`). Si calcola una
        volta per ogni fermo e per ogni scelta del coach (asse a mano, avanti e dietro invertiti)."""
        dati = self.imu_sul_video(id_sorgente) or {}
        avanti = dati.get("avanti", "+x") if self.asse_scelto_a_mano(id_sorgente) else None
        invertito = self.sensore_invertito(id_sorgente)
        segnale = self.segnale(id_sorgente)

        def calcola() -> Allineamento | None:
            canali = self._canali_imu(id_sorgente)
            giro = self._canali_per_grandezza(id_sorgente, "velocità angolare")
            valori = segnale.valori
            trovato = reset_imu.allinea(
                segnale.tempi_ns, valori[:, canali[0]], valori[:, giro],
                valori[:, canali[1][0]], valori[:, canali[1][1]], tratto, avanti,
            )  # fmt: skip
            return trovato.invertito() if trovato is not None and invertito else trovato

        return self._ricorda_per(
            ("allineamento", id_sorgente, tratto, avanti, invertito), (segnale,), calcola
        )

    def _allineamento_di(self, id_sorgente: str) -> Allineamento | None:
        """Il montaggio di un sensore, se il reset c'è: serve il giroscopio e un fermo."""
        if self._canali_per_grandezza(id_sorgente, "velocità angolare") is None:
            return None
        tratto, _, _ = self._fermo_del_sensore(id_sorgente)
        return None if tratto is None else self._allineamento(id_sorgente, tratto)

    def allineamento_del_sensore(self, id_sorgente: str) -> AllineamentoDelSensore | None:
        """Lo stato del reset di un IMU, da mostrare: allineato, incerto (e perché), a mano, o mancante.
        None se non è un IMU completo."""
        sensore = self.sensore_sul_corpo(id_sorgente)
        if sensore is None:
            return None
        return self._ricorda(
            ("allineamento del sensore", id_sorgente), lambda: self._calcola_allineamento(sensore)
        )

    def _calcola_allineamento(self, sensore: SensoreSulCorpo) -> AllineamentoDelSensore:
        id_sorgente = sensore.id_sorgente
        scelto = self.reset_scelto is not None

        def esito(stato, allineamento, fermo_s, motivi, descrizione) -> AllineamentoDelSensore:
            return AllineamentoDelSensore(
                id_sorgente, stato, allineamento, fermo_s, scelto, tuple(motivi), descrizione
            )

        if self._canali_per_grandezza(id_sorgente, "velocità angolare") is None:
            motivo = "non ha il giroscopio: vale l'asse in avanti scelto a mano"
            return esito(STATO_MANCA, None, None, [motivo], motivo)
        tratto, problema, solo_suo = self._fermo_del_sensore(id_sorgente)
        if tratto is None:
            return esito(STATO_MANCA, None, None, [problema], problema)
        segnale = self.segnale(id_sorgente)
        estremi = segnale.tempi_ns[[tratto[0], tratto[1] - 1]]
        if self.sessione.agganciata(id_sorgente):
            estremi = self.sessione.in_master(id_sorgente, estremi)[0]
        secondi = self.secondi_dal_primo_frame(estremi)
        fermo_s = (float(secondi[0]), float(secondi[1]))
        quando = f"fermo in piedi da {fermo_s[0]:.1f} a {fermo_s[1]:.1f} s"
        allineamento = self._allineamento(id_sorgente, tratto)
        if allineamento is None:
            motivo = "dopo il fermo non si muove abbastanza: il lato non si trova"
            return esito(STATO_MANCA, None, fermo_s, [motivo], f"{quando} · {motivo}")
        alto, storto, _ = allineamento.montaggio()
        montato = f"in alto l'asse {alto} del sensore, storto di {math.degrees(storto):.0f}°"
        motivi = []
        if solo_suo:
            motivi.append("non c'è un momento in cui tutti i sensori stanno fermi insieme")
        mancanti = reset_imu.campioni_mancanti(segnale.tempi_ns)
        if mancanti > MANCANTI_TROPPI:
            motivi.append(f"mancano {round(mancanti * 100)} campioni su 100")
        if abs(allineamento.peso - 1) > PESO_TOLLERATO:
            motivi.append(f"da fermo misura {allineamento.peso:.2f} g invece di 1")
        if allineamento.origine == reset_imu.A_MANO:
            scelta = (self.imu_sul_video(id_sorgente) or {}).get("avanti")
            descrizione = f"{quando} · in avanti l'asse {scelta}, scelto a mano · {montato}"
            return esito(STATO_A_MANO, allineamento, fermo_s, motivi, descrizione)
        piegamento = allineamento.origine == reset_imu.DAL_PIEGAMENTO
        origine = "dal primo piegamento" if piegamento else "dalla corsa"
        descrizione = f"{quando} · il lato {origine} ({allineamento.quota:.0%}) · {montato}"
        if allineamento.quota < reset_imu.QUOTA_SICURA:
            motivi.append(f"l'asse di lato non è netto ({allineamento.quota:.0%} della rotazione)")
        if allineamento.verso not in (reset_imu.VERSO_DALLA_CORSA, reset_imu.VERSO_INVERTITO):
            motivi.append("senza una corsa non si sa da che parte è avanti")
        motivi += self._dubbi_sul_reset(sensore, tratto)
        stato = STATO_INCERTO if motivi else STATO_ALLINEATO
        return esito(stato, allineamento, fermo_s, motivi, descrizione)

    def _dubbi_sul_reset(self, sensore: SensoreSulCorpo, tratto: tuple[int, int]) -> list[str]:
        """Due controlli che i dati del sensore da soli non fanno: un tronco che in corsa risulta
        piegato all'indietro (nel fermo l'atleta non era in piedi), e il video che dice il contrario."""
        id_sorgente = sensore.id_sorgente
        dubbi = []
        serie = self._inclinazione_imu(id_sorgente)
        segmento = self._segmento_del_sensore(sensore)
        if serie is not None and segmento is not None and segmento[2] == "tronco":
            giro = self.segnale(id_sorgente).valori[
                :, self._canali_per_grandezza(id_sorgente, "velocità angolare")
            ]
            with np.errstate(invalid="ignore"):
                in_corsa = np.linalg.norm(giro, axis=1) > reset_imu.CORSA
            in_corsa[: tratto[1]] = False
            if int(in_corsa.sum()) >= 50:
                mediana = float(np.nanmedian(serie[1][in_corsa]))
                if mediana < -ALL_INDIETRO_GRADI:
                    dubbi.append(
                        f"in corsa risulta piegato all'indietro di {-mediana:.0f}°: "
                        "nel fermo l'atleta era in piedi?"
                    )
        accordo = self._accordo_con_il_video(id_sorgente)
        if accordo is not None and accordo < VIDEO_AL_CONTRARIO:
            dubbi.append("dal video avanti e dietro sembrano scambiati: prova «Inverti»")
        return dubbi

    def _inclinazione_imu(
        self, id_sorgente: str
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
        """Per ogni campione di un sensore allineato: il tempo (orologio del sensore), l'inclinazione
        in avanti e di lato rispetto al fermo (gradi) e la rotazione attorno all'asse di lato (°/s)."""
        allineamento = self._allineamento_di(id_sorgente)
        if allineamento is None:
            return None
        segnale = self.segnale(id_sorgente)

        def calcola() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
            angoli = self._canali_imu(id_sorgente)[1]
            giro = self._canali_per_grandezza(id_sorgente, "velocità angolare")
            valori = segnale.valori
            in_avanti, di_lato = reset_imu.inclinazione(
                allineamento, valori[:, angoli[0]], valori[:, angoli[1]]
            )
            attorno = reset_imu.rotazione(allineamento, valori[:, giro])
            return segnale.tempi_ns, np.degrees(in_avanti), np.degrees(di_lato), np.degrees(attorno)

        return self._ricorda_per(("inclinazione imu", id_sorgente), (segnale, allineamento), calcola)

    def _segmento_del_sensore(
        self, sensore: SensoreSulCorpo
    ) -> tuple[tuple[str, ...], tuple[str, ...], str, str] | None:
        """Il pezzo di corpo del video a cui confrontare un sensore: da quali punti a quali, come si
        chiama e dove punta a riposo. Un sensore fra le due anche o fra le due spalle si confronta con
        il tronco (dalle anche alle spalle): il bacino da solo, di fianco, non si vede."""
        ancora = sensore.ancora
        if ancora is None:
            return None
        base_a, base_b = ancora.a.rsplit(" ", 1)[0], ancora.b.rsplit(" ", 1)[0]
        if (base_a == base_b and ancora.a != ancora.b) or {base_a, base_b} == {"spalla", "anca"}:
            return ("anca dx", "anca sx"), ("spalla dx", "spalla sx"), "tronco", "su"
        lato = ancora.b[-3:] if ancora.b[-3:] in (" dx", " sx") else ""
        if (base_a, base_b) in SEGMENTI_DEL_VIDEO:
            nome, riposo = SEGMENTI_DEL_VIDEO[(base_a, base_b)]
        elif (base_b, base_a) in SEGMENTI_DEL_VIDEO:
            nome, riposo = SEGMENTI_DEL_VIDEO[(base_b, base_a)]
            riposo = {"su": "giu", "giu": "su", "avanti": "dietro", "dietro": "avanti"}[riposo]
        else:
            return None
        return (ancora.a,), (ancora.b,), nome + lato, riposo

    def _inclinazione_dal_video(self, id_sorgente: str) -> tuple[np.ndarray, np.ndarray, float, bool] | None:
        """Per i frame della camera corrente in cui il pezzo di corpo del sensore si vede: il frame e la
        sua inclinazione in avanti (gradi) rispetto a com'era nel fermo. Se nel fermo i punti non ci
        sono, rispetto alla sua posa di riposo (il tronco dritto, il piede piatto). Poi l'angolo di
        riferimento (rad, dall'alto verso l'avanti) e se viene dal fermo. None se quel pezzo di corpo non
        si vede mai, o se manca il verso di corsa."""
        sensore = self.sensore_sul_corpo(id_sorgente)
        segmento = None if sensore is None else self._segmento_del_sensore(sensore)
        if segmento is None:
            return None
        return self._ricorda(
            ("inclinazione dal video", id_sorgente), lambda: self._calcola_inclinazione_dal_video(segmento)
        )

    def _calcola_inclinazione_dal_video(
        self, segmento: tuple[tuple[str, ...], tuple[str, ...], str, str]
    ) -> tuple[np.ndarray, np.ndarray, float, bool] | None:
        calibrazione = self.calibrazione(Piano.MOTO)
        capi = []
        for nomi in segmento[:2]:  # un capo può essere la media di due punti (le due anche)
            somma, quanti = np.zeros((self.n_frame, 2)), np.zeros(self.n_frame)
            for nome in nomi:
                traccia = self.traccia_per_l_analisi(nome)
                if traccia is None or traccia.fisso or not len(traccia):
                    continue
                frame = np.searchsorted(self.video.pts, traccia.pts)
                # Calibrato, la media si fa in metri: ogni punto prima torna sul piano del suo lato.
                somma[frame] += (
                    traccia.xy if calibrazione is None else self.sessione.sul_piano(traccia, calibrazione).xy
                )
                quanti[frame] += 1
            capi.append((somma, quanti))
        frame = np.flatnonzero((capi[0][1] > 0) & (capi[1][1] > 0))
        if not len(frame):
            return None
        primo = capi[0][0][frame] / capi[0][1][frame, None]
        secondo = capi[1][0][frame] / capi[1][1][frame, None]
        if calibrazione is not None:
            lungo = secondo - primo
            in_avanti, in_alto = lungo[:, 0], lungo[:, 1]
        elif self.orientamento is not None:
            avanti, su = self.orientamento.assi(self.video.rotazione_gradi)
            lungo = secondo - primo
            in_avanti, in_alto = lungo @ avanti, lungo @ su
        else:
            return None
        visibili = np.hypot(in_avanti, in_alto) > 1e-9
        frame, angoli = frame[visibili], np.arctan2(in_avanti[visibili], in_alto[visibili])
        if not len(frame):
            return None
        riferimento, dal_fermo = RIPOSO[segmento[3]], False
        fermo = self.fermo_dei_sensori()
        if fermo is not None:
            master = self.sessione.in_master(self.id_video, self.video.tempi_ns[frame])[0]
            fermi = (master >= fermo[0]) & (master <= fermo[1])
            if int(fermi.sum()) >= 3:
                riferimento = float(np.arctan2(np.sin(angoli[fermi]).mean(), np.cos(angoli[fermi]).mean()))
                dal_fermo = True
        gradi = np.degrees((angoli - riferimento + np.pi) % (2 * np.pi) - np.pi)
        return frame, gradi, riferimento, dal_fermo

    def _rotazione_dal_video(self, id_sorgente: str) -> np.ndarray | None:
        """Quanto in fretta gira il pezzo di corpo del sensore nel video (°/s), nei frame di
        `_inclinazione_dal_video`: la sua inclinazione lisciata e derivata, come per le frecce."""
        video = self._inclinazione_dal_video(id_sorgente)
        if video is None:
            return None
        continui = np.degrees(np.unwrap(np.radians(video[1])))
        posizioni = np.column_stack([continui, np.zeros(len(continui))])
        return moto(self.video.tempi_ns[video[0]], posizioni, self.taglio_dei_vettori).velocita[:, 0]

    def _accordo_con_il_video(self, id_sorgente: str) -> float | None:
        """La correlazione fra l'inclinazione del sensore e quella del suo pezzo di corpo nel video,
        sui frame in cui ci sono tutte e due: vicino a 1 se vanno insieme, negativa se avanti e dietro
        sono scambiati. None se non c'è abbastanza da confrontare."""
        serie, video = self._inclinazione_imu(id_sorgente), self._inclinazione_dal_video(id_sorgente)
        if serie is None or video is None or not self.sessione.agganciata(id_sorgente):
            return None
        master = self.sessione.in_master(self.id_video, self.video.tempi_ns[video[0]])[0]
        locale = self.sessione.da_master(id_sorgente, master)
        tempi = serie[0]
        dentro = (locale >= tempi[0]) & (locale <= tempi[-1])
        if int(dentro.sum()) < 30:
            return None
        del_sensore, del_video = np.interp(locale[dentro], tempi, serie[1]), video[1][dentro]
        validi = np.isfinite(del_sensore) & np.isfinite(del_video)
        if int(validi.sum()) < 30 or np.std(del_sensore[validi]) < 3 or np.std(del_video[validi]) < 3:
            return None
        return float(np.corrcoef(del_sensore[validi], del_video[validi])[0, 1])

    def inclinazione_del_sensore(
        self, id_sorgente: str, indice: int | None = None
    ) -> InclinazioneDelSensore | None:
        """L'inclinazione di un sensore allineato nel frame (il campione più vicino; in un buco del
        segnale, niente) e, se nel frame ci sono i punti, quella del suo pezzo di corpo dal video."""
        serie = self._inclinazione_imu(id_sorgente)
        if serie is None or len(serie[0]) < 2 or not self.sessione.agganciata(id_sorgente):
            return None
        tempi = serie[0]
        indice = self.indice if indice is None else indice
        locale = int(self.sessione.da_master(id_sorgente, self.tempo_master_ns(indice)))
        i = int(np.clip(np.searchsorted(tempi, locale), 1, len(tempi) - 1))
        i = i - 1 if locale - tempi[i - 1] <= tempi[i] - locale else i
        if abs(int(tempi[i]) - locale) > 1.5 * self._periodo_campione_ns(id_sorgente):
            return None
        if not np.isfinite(serie[1][i]):
            return None
        dal_video, segmento = None, None
        video = self._inclinazione_dal_video(id_sorgente)
        if video is not None:
            segmento = self._segmento_del_sensore(self.sensore_sul_corpo(id_sorgente))[2]
            k = int(np.searchsorted(video[0], indice))
            if k < len(video[0]) and video[0][k] == indice:
                dal_video = float(video[1][k])
        return InclinazioneDelSensore(
            float(serie[1][i]), float(serie[2][i]), float(serie[3][i]), dal_video, segmento
        )

    def barrette_nel_frame(self, indice: int | None = None) -> list[Barretta]:
        """Per ogni sensore allineato che ha un posto sul corpo: dove sta nel frame e come è girato, da
        disegnare come una barretta sul suo quadratino. Parte da com'era il suo pezzo di corpo nel fermo
        (dal video, se lì i punti ci sono) e gira di quanto dice il sensore: se il reset è buono resta
        parallela al pezzo di corpo. La barretta c'è sempre; i gradi accanto solo con l'inclinazione
        accesa (che porta anche la curva sotto il video)."""
        indice = self.indice if indice is None else indice
        calibrazione = self.calibrazione(Piano.MOTO)
        accese = self.frecce_accese()
        barrette = []
        for sensore in self.sensori_sul_corpo():
            chi, id_sorgente = sensore.chi, sensore.id_sorgente
            numeri = self.numeri_sulle_frecce and "inc" in accese.get(chi, ())
            dove = self.posizione_del_sensore(id_sorgente, indice)
            inclinazione = None if dove is None else self.inclinazione_del_sensore(id_sorgente, indice)
            if inclinazione is None:
                continue
            video = self._inclinazione_dal_video(id_sorgente)
            angolo = (0.0 if video is None else video[2]) + math.radians(inclinazione.in_avanti)
            if video is None:
                segmento = self._segmento_del_sensore(self.sensore_sul_corpo(id_sorgente))
                angolo += 0.0 if segmento is None else RIPOSO[segmento[3]]
            nel_piano = np.array([math.sin(angolo), math.cos(angolo)])  # in avanti, in alto
            if calibrazione is not None:
                base = calibrazione.in_metri([dove])[0]
                direzione = calibrazione.in_pixel([base + nel_piano * 0.1])[0] - np.asarray(dove)
            elif self.orientamento is not None:
                avanti, su = self.orientamento.assi(self.video.rotazione_gradi)
                direzione = avanti * nel_piano[0] + su * nel_piano[1]
            else:
                continue  # senza verso di corsa né calibrazione non si sa dove sia "avanti"
            lunga = float(np.hypot(*direzione))
            if lunga < 1e-9:
                continue
            stato = self.allineamento_del_sensore(id_sorgente)
            barrette.append(
                Barretta(
                    chi,
                    dove[0],
                    dove[1],
                    float(direzione[0] / lunga),
                    float(direzione[1] / lunga),
                    inclinazione.in_avanti,
                    stato is not None and stato.stato == STATO_INCERTO,
                    f"{inclinazione.in_avanti:.0f}°" if numeri else "",
                )
            )
        return barrette

    def _imu_nel_piano(self, id_sorgente: str) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """Per ogni campione dell'IMU: il tempo (orologio del sensore) e l'accelerazione senza gravità
        nel piano verticale di corsa (m/s²: in avanti e in alto).

        Con il reset (`tva_core.allineamento`) «in avanti» è l'orizzontale perpendicolare all'asse di
        lato del sensore, e resta definito anche con il piede girato di 90°.
        Senza reset vale il modo di prima: si ruota l'accelerazione con rollio e beccheggio del filtro
        del sensore (prima il rollio, verificato sulle registrazioni reali: a riposo resta 0,01 g di
        orizzontale), si toglie g, e "avanti" è l'asse dichiarato del sensore riportato in orizzontale;
        dove quell'asse è quasi verticale l'avanti non si sa, e il valore manca. L'imbardata non serve.
        Durante gli impatti l'orientamento del filtro sbaglia: sui piedi è indicativo.
        """
        sensore = self.sensore_sul_corpo(id_sorgente)
        if sensore is None:
            return None
        canali = self._canali_imu(id_sorgente)
        segnale = self.segnale(id_sorgente)
        avanti = sensore.avanti
        allineamento = self._allineamento_di(id_sorgente)

        def calcola() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            if allineamento is not None:
                valori = segnale.valori
                in_avanti, in_alto = reset_imu.nel_piano(
                    allineamento, valori[:, canali[0]], valori[:, canali[1][0]], valori[:, canali[1][1]]
                )
                return segnale.tempi_ns, in_avanti, in_alto
            ax, ay, az = (segnale.valori[:, c] for c in canali[0])
            rollio, beccheggio = (segnale.valori[:, c] for c in canali[1])
            cr, sr, cb, sb = np.cos(rollio), np.sin(rollio), np.cos(beccheggio), np.sin(beccheggio)
            # Ry(beccheggio) · Rx(rollio), scritta per colonne: vale per tutti i campioni insieme.
            colonne = (
                (cb, np.zeros_like(cb), -sb),
                (sb * sr, cr, cb * sr),
                (sb * cr, -sr, cb * cr),
            )
            mondo = [
                colonne[0][riga] * ax + colonne[1][riga] * ay + colonne[2][riga] * az for riga in range(3)
            ]
            segno = 1.0 if avanti[0] == "+" else -1.0
            asse = colonne["xyz".index(avanti[1])]
            ox, oy = segno * asse[0], segno * asse[1]
            lungo = np.hypot(ox, oy)
            with np.errstate(invalid="ignore", divide="ignore"):
                in_avanti = np.where(lungo >= 0.3, (mondo[0] * ox + mondo[1] * oy) / lungo, np.nan)
            return segnale.tempi_ns, in_avanti, mondo[2] - G_STANDARD

        return self._ricorda_per(("imu nel piano", id_sorgente, avanti), (segnale, allineamento), calcola)

    def vettore_imu(self, id_sorgente: str, indice: int | None = None) -> VettoreImu | None:
        """L'accelerazione del sensore nel frame, nel piano verticale di corsa, sul suo posto nel video
        (vedi `_imu_nel_piano`). Vale il campione più vicino al frame; in un buco del segnale, niente."""
        dove = self.posizione_del_sensore(id_sorgente, indice)
        nel_piano = None if dove is None else self._imu_nel_piano(id_sorgente)
        if nel_piano is None:
            return None
        tempi, in_avanti, in_alto = nel_piano
        if len(tempi) < 2:
            return None
        indice = self.indice if indice is None else indice
        locale = int(self.sessione.da_master(id_sorgente, self.tempo_master_ns(indice)))
        i = int(np.clip(np.searchsorted(tempi, locale), 1, len(tempi) - 1))
        i = i - 1 if locale - tempi[i - 1] <= tempi[i] - locale else i
        scarto = abs(int(tempi[i]) - locale)
        periodo = self._periodo_campione_ns(id_sorgente)
        if scarto > 1.5 * periodo or not np.isfinite(in_avanti[i]) or not np.isfinite(in_alto[i]):
            return None  # un buco nel segnale: niente vettore inventato
        return VettoreImu(id_sorgente, dove[0], dove[1], float(in_avanti[i]), float(in_alto[i]), scarto / 1e6)

    def vettori_imu_da_mostrare(self, indice: int | None = None) -> list[VettoreImu]:
        vettori = [self.vettore_imu(s.id, indice) for s in self.sorgenti_segnale]
        return [v for v in vettori if v is not None]

    # ----------------------------------------------------------------------- frecce sui punti

    @property
    def _vettori(self) -> dict:
        return self.sessione.presentazione.get("vettori", {})

    def _imposta_vettori(self, chiave: str, valore: Any) -> None:
        self.sessione.presentazione.setdefault("vettori", {})[chiave] = valore
        self._cambiata()

    @property
    def lunghezza_frecce(self) -> float:
        """Di quanto si allungano tutte le frecce insieme (1: la lunghezza di base)."""
        return float(np.clip(self._vettori.get("lunghezza", 1.0), *LUNGHEZZE_FRECCE))

    def imposta_lunghezza_frecce(self, fattore: float) -> None:
        self._imposta_vettori("lunghezza", round(float(np.clip(fattore, *LUNGHEZZE_FRECCE)), 2))

    @property
    def numeri_sulle_frecce(self) -> bool:
        return bool(self._vettori.get("numeri", True))

    def imposta_numeri_sulle_frecce(self, attivi: bool) -> None:
        self._imposta_vettori("numeri", bool(attivi))

    @property
    def taglio_dei_vettori(self) -> float | None:
        """Il taglio (Hz) con cui si liscia il movimento dei punti; None: scelto sui dati di ogni punto."""
        taglio = self._vettori.get("taglio_hz")
        return None if taglio is None else float(taglio)

    def imposta_taglio_dei_vettori(self, taglio_hz: float | None) -> None:
        self._imposta_vettori("taglio_hz", None if taglio_hz is None else float(taglio_hz))

    def frecce_possibili(self, chi: str) -> tuple[str, ...]:
        """Le frecce che si possono accendere: sul centro di massa velocità e forza, su un punto
        velocità e accelerazione, su un sensore anche la sua accelerazione e, se è allineato,
        l'inclinazione e la rotazione; sul sensore di un piede che corre, la frenata."""
        if chi == CENTRO_DI_MASSA:
            return ("v", "F")
        if not chi.startswith(PREFISSO_IMU):
            return ("v", "a")
        id_sorgente = chi.removeprefix(PREFISSO_IMU)
        if id_sorgente not in self.sessione.sorgenti or self._canali_imu(id_sorgente) is None:
            return ("v", "a", "imu")
        if self._allineamento_di(id_sorgente) is None:
            return ("v", "a", "imu")
        frenata = ("fr",) if self._lato_del_piede(id_sorgente) and self.appoggi_quieti(id_sorgente) else ()
        return ("v", "a", "imu", *ANGOLI_DEL_SENSORE, *frenata)

    def frecce_accese(self) -> dict[str, tuple[str, ...]]:
        """Per ogni punto, centro di massa o sensore con almeno una freccia accesa: quali."""
        accese = {chi: tuple(tipi) for chi, tipi in self._vettori.get("accesi", {}).items()}
        # Le sessioni di prima: il sensore associato a un punto mostrava sempre la sua accelerazione.
        for sensore in self.sensori_sul_corpo():
            if sensore.chi not in accese and self.imu_sul_video(sensore.id_sorgente):
                accese[sensore.chi] = ("imu",)
        return {
            chi: tuple(t for t in FRECCE if t in tipi and t in self.frecce_possibili(chi))
            for chi, tipi in accese.items()
            if any(t in self.frecce_possibili(chi) for t in tipi)
        }

    def accendi_freccia(self, chi: str, tipo: str, accesa: bool = True) -> None:
        if tipo not in self.frecce_possibili(chi):
            raise ValueError(f"su «{chi}» la freccia «{tipo}» non c'è")
        tipi = [t for t in self.frecce_accese().get(chi, ()) if t != tipo]
        if accesa:
            tipi.append(tipo)
        accesi = self.sessione.presentazione.setdefault("vettori", {}).setdefault("accesi", {})
        accesi[chi] = [t for t in FRECCE if t in tipi]
        self._cambiata()

    def nome_di(self, chi: str) -> str:
        """Come si chiama a schermo quello che porta una freccia: il punto, o «IMU piede dx»."""
        if chi.startswith(PREFISSO_IMU):
            sensore = self.sensore_sul_corpo(chi.removeprefix(PREFISSO_IMU))
            return f"IMU {sensore.nome}" if sensore is not None else chi
        return chi

    def _piano_di_moto(self) -> tuple:
        """Tutto quello da cui dipende portare un punto sul piano di moto della camera corrente."""
        sessione, madre = self.sessione, self.madre
        ricetta = sessione.calibrazioni.get((madre, Piano.MOTO))
        riferimenti = (
            () if ricetta is None else tuple(sessione.derivate.get(r.traccia) for r in ricetta.riferimenti)
        )
        return (
            self.video,
            sessione.profili_ottici.get(madre.sorgente),
            ricetta,
            *riferimenti,
            self.prospettiva(),
        )

    def moto_di(self, chi: str) -> MotoDelPunto | None:
        """Velocità e accelerazione di un punto, del centro di massa o del posto di un sensore, dal suo
        movimento nel video della camera corrente (vedi `tva_core.cinematica`). Si calcola una volta,
        e di nuovo solo quando cambia quel punto, la calibrazione o la lisciatura."""
        taglio = self.taglio_dei_vettori
        if chi == CENTRO_DI_MASSA:
            if self.modello is None:
                return None
            dipende = self._tracce_del_punto_calcolato(self.nome_centro_di_massa)
        elif chi.startswith(PREFISSO_IMU):
            sensore = self.sensore_sul_corpo(chi.removeprefix(PREFISSO_IMU))
            if sensore is None or not sensore.messo:
                return None
            nomi = (sensore.punto,) if sensore.punto is not None else (sensore.ancora.a, sensore.ancora.b)
            dipende = (*(self.traccia_per_l_analisi(nome) for nome in nomi), sensore.ancora)
        elif chi in self.tutti_i_punti:
            dipende = (self.traccia_per_l_analisi(chi),)
        else:
            return None
        chiave = ("moto", self.id_video, chi, taglio)
        return self._ricorda_per(
            chiave, (*dipende, *self._piano_di_moto()), lambda: self._calcola_moto(chi, taglio)
        )

    def _calcola_moto(self, chi: str, taglio: float | None) -> MotoDelPunto | None:
        calibrazione = self.calibrazione(Piano.MOTO)
        metri, punti = None, (chi,)
        if chi == CENTRO_DI_MASSA:
            in_pixel = self._punto_calcolato(self.nome_centro_di_massa)
            if not len(in_pixel):
                return None
            frame, xy = np.searchsorted(self.video.pts, in_pixel.pts), in_pixel.xy
            if calibrazione is not None:
                # Il centro di massa si calcola dai punti già sul piano reale: la media pesata va
                # fatta in metri.
                sul_piano = self.sessione.traccia_sul_piano(self.nome_centro_di_massa, calibrazione)
                comuni, righe_p, righe_m = np.intersect1d(in_pixel.pts, sul_piano.pts, return_indices=True)
                frame, xy = np.searchsorted(self.video.pts, comuni), in_pixel.xy[righe_p]
                metri = sul_piano.xy[righe_m]
        elif chi.startswith(PREFISSO_IMU):
            sensore = self.sensore_sul_corpo(chi.removeprefix(PREFISSO_IMU))
            traccia = self._traccia_del_sensore(sensore)
            if traccia is None:
                return None
            frame, xy = traccia
            punti = (sensore.punto,) if sensore.punto is not None else (sensore.ancora.a, sensore.ancora.b)
        else:
            traccia = self.traccia_per_l_analisi(chi)
            if traccia is None or traccia.fisso or not len(traccia):
                return None
            frame, xy = np.searchsorted(self.video.pts, traccia.pts), traccia.xy
        if not len(frame):
            return None
        if metri is None and calibrazione is not None:
            metri = self.in_metri_sul_piano(xy, calibrazione, [punti] * len(xy))
        posizioni = xy if metri is None else metri
        return MotoDelPunto(
            frame, xy, moto(self.video.tempi_ns[frame], posizioni, taglio), metri is not None, metri
        )

    def massa_in_movimento(self) -> float | None:
        """La massa dell'atleta con scarpe e abbigliamento (kg), se è registrata."""
        massa = self.dato_atleta("massa")
        return None if massa is None else float(massa.valore) + self.equipaggiamento_kg

    def _grandezza(self, tipo: str, movimento: MotoDelPunto) -> tuple[np.ndarray, float, str] | None:
        """Per un tipo di freccia dal video: i vettori in tutti i frame del punto, quanti metri (o
        pixel) è lunga la freccia per unità, e l'unità in cui si legge il modulo."""
        if tipo == "v":
            return movimento.moto.velocita, SECONDI_DELLA_VELOCITA, "m/s"
        if tipo == "a":
            return movimento.moto.accelerazione / G_STANDARD, METRI_PER_G, "g"
        massa = self.massa_in_movimento()
        if tipo != "F" or massa is None or not movimento.in_metri:
            return None
        # Seconda legge: quello che spinge l'atleta è la forza del terreno più il peso. In volo fa zero.
        forza = massa * (movimento.moto.accelerazione + np.array([0.0, G_STANDARD]))
        return forza, METRI_PER_PESO_CORPOREO / (massa * G_STANDARD), "N"

    def frecce_nel_frame(self, indice: int | None = None) -> list[Freccia]:
        """Le frecce accese che nel frame si possono disegnare. Con il piano di moto calibrato sono
        nel piano e portano il numero; senza, seguono il movimento nell'immagine e il numero non c'è."""
        indice = self.indice if indice is None else indice
        calibrazione = self.calibrazione(Piano.MOTO)
        lunghezza, numeri = self.lunghezza_frecce, self.numeri_sulle_frecce
        frecce = []
        for chi, tipi in self.frecce_accese().items():
            movimento = self.moto_di(chi) if any(t in DAL_VIDEO for t in tipi) else None
            riga = None
            if movimento is not None:
                k = int(np.searchsorted(movimento.frame, indice))
                riga = k if k < len(movimento.frame) and movimento.frame[k] == indice else None
            for tipo in tipi:
                if tipo in ANGOLI_DEL_SENSORE:
                    continue  # non sono frecce: la barretta e la curva
                if not self.si_vede_adesso(cosa_freccia(chi, tipo), indice):
                    continue
                if tipo == "fr":
                    freccia = self._freccia_della_frenata(chi, indice, calibrazione, lunghezza, numeri)
                elif tipo == "imu":
                    freccia = self._freccia_del_sensore(chi, indice, calibrazione, lunghezza, numeri)
                elif riga is None:
                    continue
                else:
                    freccia = self._freccia_dal_video(
                        chi, tipo, movimento, riga, calibrazione, lunghezza, numeri
                    )
                if freccia is not None:
                    frecce.append(freccia)
        return frecce

    def valori_delle_frecce(self, chi: str, indice: int | None = None) -> dict[str, str]:
        """Per ogni freccia che un punto può avere, quanto vale nel frame («11.6 m/s»), accesa o no.
        Vuoto dove non si può dire: nel frame il punto non c'è, o manca la calibrazione."""
        indice = self.indice if indice is None else indice
        calibrazione = self.calibrazione(Piano.MOTO)
        movimento = self.moto_di(chi)
        riga = None
        if movimento is not None:
            k = int(np.searchsorted(movimento.frame, indice))
            riga = k if k < len(movimento.frame) and movimento.frame[k] == indice else None
        testi = {}
        inclinazione = None
        if chi.startswith(PREFISSO_IMU):
            inclinazione = self.inclinazione_del_sensore(chi.removeprefix(PREFISSO_IMU), indice)
        for tipo in self.frecce_possibili(chi):
            if tipo in ANGOLI_DEL_SENSORE:
                testi[tipo] = (
                    ""
                    if inclinazione is None
                    else testo_inclinazione(inclinazione.in_avanti)
                    if tipo == "inc"
                    else f"{inclinazione.rotazione:.0f} °/s"
                )
                continue
            if tipo == "fr":
                appoggio = self._appoggio_del_piede(chi.removeprefix(PREFISSO_IMU), indice, 0.3)
                testi[tipo] = "" if appoggio is None else testo_frenata(appoggio.frenata)
                continue
            freccia = None
            if tipo == "imu":
                freccia = self._freccia_del_sensore(chi, indice, calibrazione, 1.0, True)
            elif riga is not None:
                freccia = self._freccia_dal_video(chi, tipo, movimento, riga, calibrazione, 1.0, True)
            testi[tipo] = "" if freccia is None else freccia.testo
        return testi

    def _freccia_dal_video(
        self,
        chi: str,
        tipo: str,
        movimento: MotoDelPunto,
        riga: int,
        calibrazione,
        lunghezza: float,
        numeri: bool,
    ) -> Freccia | None:
        grandezza = self._grandezza(tipo, movimento)
        if grandezza is None:
            return None
        vettori, scala, unita = grandezza
        vettore = vettori[riga]
        if not np.all(np.isfinite(vettore)):
            return None
        origine = movimento.xy[riga]
        modulo = float(np.hypot(*vettore))
        if movimento.in_metri and calibrazione is not None:
            base = calibrazione.in_metri([origine])[0]
            punta = calibrazione.in_pixel([base + vettore * scala * lunghezza])[0]
            testo = f"{modulo:.0f} N" if tipo == "F" else f"{modulo:.1f} {unita}"
            if tipo == "F":
                testo += f" · {modulo / (self.massa_in_movimento() * G_STANDARD):.1f} × peso"
            valore = modulo
        else:
            punta, valore, testo = origine + vettore * scala * lunghezza, None, ""
        return Freccia(
            chi, tipo, float(origine[0]), float(origine[1]), float(punta[0]), float(punta[1]),
            valore, unita, testo if numeri else "",
        )  # fmt: skip

    def _freccia_del_sensore(
        self, chi: str, indice: int, calibrazione, lunghezza: float, numeri: bool
    ) -> Freccia | None:
        vettore = self.vettore_imu(chi.removeprefix(PREFISSO_IMU), indice)
        if vettore is None:
            return None
        origine = np.array([vettore.x, vettore.y])
        in_g = np.array([vettore.avanti, vettore.su]) / G_STANDARD
        if calibrazione is not None:
            base = calibrazione.in_metri([origine])[0]
            punta = calibrazione.in_pixel([base + in_g * METRI_PER_G * lunghezza])[0]
        elif self.orientamento is not None:
            avanti, su = self.orientamento.assi(self.video.rotazione_gradi)
            punta = origine + (avanti * in_g[0] + su * in_g[1]) * PIXEL_PER_G * lunghezza
        else:
            return None  # senza verso di corsa né calibrazione non si sa dove sia "avanti"
        modulo = float(np.hypot(*in_g))
        return Freccia(
            chi, "imu", vettore.x, vettore.y, float(punta[0]), float(punta[1]),
            modulo, "g", f"{modulo:.1f} g" if numeri else "",
        )  # fmt: skip

    def corsie_dei_vettori(self) -> list[CorsiaVettori]:
        """Per i grafici sotto il video: il modulo di ogni freccia accesa nel tempo, una corsia per
        punto e grandezza. Sul posto di un sensore l'accelerazione dal video e quella del sensore
        stanno nella stessa corsia. Servono i numeri: senza il piano calibrato, solo i sensori."""
        return list(self._ricorda(("corsie dei vettori",), lambda: tuple(self._calcola_corsie_dei_vettori())))

    def _calcola_corsie_dei_vettori(self) -> list[CorsiaVettori]:
        corsie = []
        tempi_camera = (self.video.tempi_ns - self.video.tempi_ns[0]) / 1e9
        for chi, tipi in self.frecce_accese().items():
            movimento = self.moto_di(chi) if any(t in DAL_VIDEO for t in tipi) else None
            dal_video = movimento is not None and movimento.in_metri
            per_unita: dict[str, list[CurvaVettore]] = {}
            for tipo in tipi:
                if tipo in ANGOLI_DEL_SENSORE:
                    corsia = self._corsia_dell_inclinazione(chi, tipo, tempi_camera)
                    if corsia is not None:
                        corsie.append(corsia)
                    continue
                if tipo == "fr":
                    corsia = self._corsia_della_frenata(chi)
                    if corsia is not None:
                        corsie.append(corsia)
                    continue
                if tipo == "imu":
                    nel_piano = self._imu_nel_piano(chi.removeprefix(PREFISSO_IMU))
                    if nel_piano is None:
                        continue
                    id_sorgente = chi.removeprefix(PREFISSO_IMU)
                    master, _ = self.sessione.in_master(id_sorgente, nel_piano[0])
                    modulo = np.hypot(nel_piano[1], nel_piano[2]) / G_STANDARD
                    curva = CurvaVettore("imu", "dal sensore", self.secondi_dal_primo_frame(master), modulo)
                    per_unita.setdefault("g", []).append(curva)
                    continue
                grandezza = self._grandezza(tipo, movimento) if dal_video else None
                if grandezza is None:
                    continue
                vettori, _, unita = grandezza
                nome = "dal video" if tipo == "a" else FRECCE[tipo]
                curva = CurvaVettore(
                    tipo, nome, tempi_camera[movimento.frame], np.hypot(vettori[:, 0], vettori[:, 1])
                )
                per_unita.setdefault(unita, []).append(curva)
            for unita, curve in per_unita.items():
                grandezza = {"m/s": "velocità", "g": "accelerazione", "N": "forza"}[unita]
                corsie.append(CorsiaVettori(f"{self.nome_di(chi)} · {grandezza}", unita, tuple(curve)))
        return corsie

    def _lato_del_piede(self, id_sorgente: str) -> str | None:
        """ "dx" o "sx" se il sensore è quello di un piede (dal nome), altrimenti None."""
        return next((lato for s, lato in self.sensori_dei_piedi() if s == id_sorgente), None)

    def _appoggio_del_piede(
        self, id_sorgente: str, indice: int | None = None, dopo_s: float = 0.0
    ) -> AppoggioProposto | None:
        """L'appoggio misurato (con la sua frenata) in cui cade il frame, o finito da meno di `dopo_s`."""
        lato = self._lato_del_piede(id_sorgente)
        if lato is None or not self.appoggi_quieti(id_sorgente):
            return None
        adesso = float(self.secondi_dei_frame()[self.indice if indice is None else indice])
        for appoggio in reversed(self.appoggi_imu(id_sorgente, lato)):
            if appoggio.frenata is None or appoggio.stimato or appoggio.stacco_s is None:
                continue
            if appoggio.contatto_s <= adesso <= appoggio.stacco_s + dopo_s:
                return appoggio
        return None

    def _freccia_della_frenata(
        self, chi: str, indice: int, calibrazione, lunghezza: float, numeri: bool
    ) -> Freccia | None:
        """Durante un appoggio del piede: una freccia all'indietro dal suo sensore, lunga quanto il
        piede andava ancora in avanti toccando terra. Se non frenava, solo la scritta."""
        id_sorgente = chi.removeprefix(PREFISSO_IMU)
        appoggio = self._appoggio_del_piede(id_sorgente, indice)
        dove = None if appoggio is None else self.posizione_del_sensore(id_sorgente, indice)
        if dove is None:
            return None
        origine = np.array(dove)
        indietro = max(appoggio.frenata, 0.0) if appoggio.frenata >= FRENATA_MINIMA else 0.0
        if calibrazione is not None:
            base = calibrazione.in_metri([origine])[0]
            punta = calibrazione.in_pixel([base - np.array([indietro * METRI_PER_FRENATA * lunghezza, 0.0])])[
                0
            ]
        elif self.orientamento is not None:
            avanti, _ = self.orientamento.assi(self.video.rotazione_gradi)
            punta = origine - avanti * indietro * PIXEL_PER_FRENATA * lunghezza
        else:
            return None  # senza verso di corsa né calibrazione non si sa dove sia "indietro"
        return Freccia(
            chi, "fr", float(origine[0]), float(origine[1]), float(punta[0]), float(punta[1]),
            appoggio.frenata, "m/s", testo_frenata(appoggio.frenata) if numeri else "",
        )  # fmt: skip

    def _corsia_della_frenata(self, chi: str) -> CorsiaVettori | None:
        """La corsia del sensore di un piede: la sua accelerazione in avanti (g) in tutta la corsa, con
        gli appoggi di quel piede sullo sfondo e, colorata, la punta all'indietro di ogni impatto con
        quanto frena. La gobba all'indietro che viene prima è la gamba che frena in aria."""
        id_sorgente = chi.removeprefix(PREFISSO_IMU)
        lato = self._lato_del_piede(id_sorgente)
        nel_piano = self._imu_nel_piano(id_sorgente)
        if lato is None or nel_piano is None or not self.sessione.agganciata(id_sorgente):
            return None
        master, _ = self.sessione.in_master(id_sorgente, nel_piano[0])
        curva = CurvaVettore(
            "fr_imu", "dal sensore", self.secondi_dal_primo_frame(master), nel_piano[1] / G_STANDARD
        )
        aree = tuple(
            (
                a.contatto_s - IMPATTO_NEL_GRAFICO_S,
                a.inizio_quieto_s,
                testo_frenata(a.frenata).removeprefix("frena "),
            )
            for a in self.appoggi_imu(id_sorgente, lato)
            if a.frenata is not None and not a.stimato and a.inizio_quieto_s is not None
        )
        titolo = f"{self.nome_di(chi)} · accelerazione in avanti"
        return CorsiaVettori(titolo, "g", (curva,), True, None, aree, lato)

    def _corsia_dell_inclinazione(
        self, chi: str, tipo: str, tempi_camera: np.ndarray
    ) -> CorsiaVettori | None:
        """La corsia di un sensore allineato: la sua inclinazione (o la sua rotazione) nel tempo e,
        dove ci sono i punti, quella del suo pezzo di corpo dal video. Con il fermo segnato."""
        id_sorgente = chi.removeprefix(PREFISSO_IMU)
        serie = self._inclinazione_imu(id_sorgente)
        if serie is None or not self.sessione.agganciata(id_sorgente):
            return None
        master, _ = self.sessione.in_master(id_sorgente, serie[0])
        secondi = self.secondi_dal_primo_frame(master)
        curve = [CurvaVettore(tipo, "dal sensore", secondi, serie[1] if tipo == "inc" else serie[3])]
        video = self._inclinazione_dal_video(id_sorgente)
        if video is not None:
            nome = self._segmento_del_sensore(self.sensore_sul_corpo(id_sorgente))[2]
            valori = video[1] if tipo == "inc" else self._rotazione_dal_video(id_sorgente)
            curve.append(CurvaVettore(f"{tipo}_video", f"dal video ({nome})", tempi_camera[video[0]], valori))
        fermo = self.fermo_dei_sensori()
        fermo_s = None
        if fermo is not None:
            estremi = self.secondi_dal_primo_frame(np.array(fermo))
            fermo_s = (float(estremi[0]), float(estremi[1]))
        return CorsiaVettori(
            f"{self.nome_di(chi)} · {FRECCE[tipo]}",
            "°" if tipo == "inc" else "°/s",
            tuple(curve),
            True,
            fermo_s,
        )

    # ----------------------------------------------------------------------- dati da disegnare

    def secondi_dal_primo_frame(self, t_master_ns: np.ndarray | int) -> np.ndarray:
        return (np.asarray(t_master_ns, dtype=np.int64) - int(self.video.tempi_ns[0])) / 1e9

    def tempo_frame_s(self, indice: int | None = None) -> float:
        return self.tempo_ms(indice) / 1000

    def finestra_segnale(self, id_sorgente: str, da_s: float, a_s: float) -> tuple[np.ndarray, np.ndarray]:
        """Tempi (s dal primo frame) e valori dei campioni tra due istanti, uno in più per lato."""
        segnale = self.segnale(id_sorgente)
        inizio_ns = int(self.video.tempi_ns[0])
        estremi = self.sessione.da_master(
            id_sorgente, [inizio_ns + round(da_s * 1e9), inizio_ns + round(a_s * 1e9)]
        )
        primo = max(int(np.searchsorted(segnale.tempi_ns, estremi[0])) - 1, 0)
        ultimo = min(int(np.searchsorted(segnale.tempi_ns, estremi[1], side="right")) + 1, len(segnale))
        master, _ = self.sessione.in_master(id_sorgente, segnale.tempi_ns[primo:ultimo])
        return self.secondi_dal_primo_frame(master), self._valori_da_mostrare(id_sorgente)[primo:ultimo]

    def campione_vicino(self, id_sorgente: str, secondi: float) -> int:
        """Tempo locale (ns) del campione più vicino a un istante (s dal primo frame)."""
        segnale = self.segnale(id_sorgente)
        locale = int(self.sessione.da_master(id_sorgente, int(self.video.tempi_ns[0]) + round(secondi * 1e9)))
        i = int(np.clip(np.searchsorted(segnale.tempi_ns, locale), 1, len(segnale) - 1))
        return int(
            segnale.tempi_ns[i - 1]
            if locale - segnale.tempi_ns[i - 1] <= segnale.tempi_ns[i] - locale
            else segnale.tempi_ns[i]
        )

    def picco_vicino(
        self, id_sorgente: str, t_locale_ns: int, canali: list[int], raggio_ms: float = 50.0
    ) -> int:
        """Il campione di massima variazione vicino a un tempo: per agganciare un impatto o un lampo."""
        segnale = self.segnale(id_sorgente)
        dentro = np.flatnonzero(np.abs(segnale.tempi_ns - t_locale_ns) <= raggio_ms * 1e6)
        if not len(dentro) or not canali:
            return int(t_locale_ns)
        valori = self.con_i_calcolati(id_sorgente, segnale.valori[dentro])[:, canali]
        ampiezza = np.linalg.norm(valori - np.nanmedian(valori, axis=0), axis=1)
        if np.all(np.isnan(ampiezza)):
            return int(t_locale_ns)
        return int(segnale.tempi_ns[dentro[int(np.nanargmax(ampiezza))]])

    def indice_del_tempo(self, secondi: float) -> int:
        """Il frame più vicino a un istante (s dal primo frame)."""
        tempi = (self.video.tempi_ns - self.video.tempi_ns[0]) / 1e9
        return int(np.argmin(np.abs(tempi - secondi)))

    # ----------------------------------------------------------------------- più camere

    @property
    def video_della_sessione(self) -> list[str]:
        return [s.id for s in self.sessione.sorgenti.values() if s.tipo == "video"]

    def nome_camera(self, id_video: str) -> str:
        numero = self.video_della_sessione.index(id_video) + 1
        return f"camera {numero} · {self.sessione.sorgenti[id_video].percorso.stem}"

    def tempo_master_ns(self, indice: int | None = None, id_video: str | None = None) -> int:
        id_video = id_video or self.id_video
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        indice = self.indice if indice is None and id_video == self.id_video else (indice or 0)
        return int(self.sessione.in_master(id_video, int(video.tempi_ns[indice]))[0])

    def secondi_sessione(self, t_master_ns: np.ndarray | int) -> np.ndarray:
        """Secondi dal primo frame della camera di riferimento, sull'orologio master."""
        riferimento = self.sessione.traccia(RiferimentoTraccia(self.sessione.riferimento, "video"))
        return (np.asarray(t_master_ns, dtype=np.int64) - int(riferimento.tempi_ns[0])) / 1e9

    def indice_del_master(self, t_master_ns: int, id_video: str | None = None) -> int:
        """Il frame della camera più vicino a un istante master (ai bordi, il primo o l'ultimo)."""
        id_video = id_video or self.id_video
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        locale = int(self.sessione.da_master(id_video, t_master_ns))
        return int(np.argmin(np.abs(video.tempi_ns - locale)))

    def indice_dai_secondi_sessione(self, secondi: float) -> int:
        """Il frame della camera corrente a quei secondi del tempo della sessione."""
        riferimento = self.sessione.traccia(RiferimentoTraccia(self.sessione.riferimento, "video"))
        return self.indice_del_master(int(riferimento.tempi_ns[0]) + round(secondi * 1e9))

    def scegli_video(self, id_video: str) -> None:
        """Passa a un'altra camera, allo stesso istante del tempo master."""
        if id_video == self.id_video:
            return
        if id_video not in self.video_della_sessione:
            raise KeyError(f"video sconosciuto: {id_video}")
        t_master, modello = self.tempo_master_ns(), self.modello
        self.id_video = id_video
        self.madre = RiferimentoTraccia(id_video, "video")
        self.indice = self.indice_del_master(t_master)
        if self.modello is None and modello is not None:
            self.scegli_modello(modello)
        self._forze = None

    def aggiungi_video(self, percorso: Path, **opzioni) -> str:
        """Una camera in più: allineata in modo provvisorio al riferimento finché non si sincronizza."""
        risultato = importa_video(Path(percorso), **opzioni)
        sorgente = risultato.sorgente
        if sorgente.id in self.sessione.sorgenti:
            raise ValueError("questo video è già nella sessione")
        self.sessione.aggiungi_sorgente(sorgente)
        self.sessione.aggancia(sorgente.id, self._aggancio_provvisorio_camera(sorgente.id))
        self.avvisi_video[sorgente.id] = risultato.avvisi
        if self.modello is not None:
            self.scegli_modello(self.modello)  # il modello è dell'atleta: anche per la camera nuova
        self.modificata = True
        return sorgente.id

    def _aggancio_provvisorio_camera(self, id_video: str):
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        riferimento = self.sessione.traccia(RiferimentoTraccia(self.sessione.riferimento, "video"))
        coppia = CoppiaTempi(
            int(video.tempi_ns[0]), int(riferimento.tempi_ns[0]), INCERTEZZA_PROVVISORIA_NS,
            Provenienza.DICHIARATO, METODO_PROVVISORIO,
        )  # fmt: skip
        return stima_aggancio([coppia], self.sessione.riferimento)

    def rimuovi_video(self, id_video: str) -> None:
        """Toglie una camera con i suoi punti, eventi, misure, calibrazioni e profilo."""
        if id_video == self.sessione.riferimento:
            raise ValueError("la camera di riferimento non si toglie")
        appese = [s for s, a in self.sessione.agganci.items() if a.riferimento == id_video]
        if appese:
            nomi = ", ".join(self.nome_camera(s) if s in self.video_della_sessione else s for s in appese)
            raise ValueError(f"sono agganciate a questa camera: {nomi}. Toglile o riagganciale prima")
        if id_video == self.id_video:
            self.scegli_video(self.sessione.riferimento)
        self._porta_le_regole_al_riferimento(id_video)
        prefisso = f"{id_video}:"
        for nome in [n for n, d in self.sessione.derivate.items() if d.madre.sorgente == id_video]:
            del self.sessione.derivate[nome]
        for nome in [n for n in self.sessione.misure if n.startswith(prefisso)]:
            del self.sessione.misure[nome]
        for nome in [n for n, r in self.sessione.punti_calcolati.items() if r.madre.sorgente == id_video]:
            del self.sessione.punti_calcolati[nome]
        for chiave in [k for k in self.sessione.calibrazioni if k[0].sorgente == id_video]:
            del self.sessione.calibrazioni[chiave]
        for madre in [m for m in self.sessione.orientamenti if m.sorgente == id_video]:
            del self.sessione.orientamenti[madre]
        self.sessione.profili_ottici.pop(id_video, None)
        self.sessione.presentazione.get("atleta", {}).pop(id_video, None)
        self.sessione.presentazione.get(VOCE_SCHELETRO, {}).pop(id_video, None)
        self.sessione.impostazioni.get("ripresa", {}).pop(id_video, None)
        self.sessione.rimuovi_sorgente(id_video)
        self.avvisi_video.pop(id_video, None)
        self.modificata = True

    def _porta_le_regole_al_riferimento(self, id_video: str) -> None:
        """Le regole «intorno a» scritte con i fotogrammi di una camera che si toglie: gli stessi istanti con
        quelli della camera di riferimento. Un fotogramma che il riferimento non riprende non vuol dire più
        niente: la cosa torna a vedersi sempre."""
        regole = self.sessione.presentazione.get(QUANDO_SI_VEDE, {})
        sue = {c: q for c, d in regole.items() if (q := Quando.da_dict(d)).video == id_video}
        if not sue:
            return
        altra = self.sessione.riferimento
        tempi, passo = self.secondi_camera(altra), self.periodo_camera_ns(altra) / 1e9
        rapporto = self.periodo_camera_ns(id_video) / max(self.periodo_camera_ns(altra), 1)
        for chiave, quando in sue.items():
            nuova = replace(
                quando,
                video=altra,
                prima=round(quando.prima * rapporto),
                dura=max(1, round(quando.dura * rapporto)),
            )
            if not quando.evento:
                frame = self._frame_della_regola(quando) if self.camera_sincronizzata(id_video) else None
                t = None if frame is None else float(self.secondi_camera(id_video)[frame])
                if t is None or not tempi[0] - passo <= t <= tempi[-1] + passo:
                    del regole[chiave]
                    continue
                vicino = int(np.argmin(np.abs(tempi - t)))
                traccia = self.sessione.traccia(RiferimentoTraccia(altra, "video"))
                nuova = replace(nuova, pts=int(traccia.pts[vicino]))
            regole[chiave] = nuova.in_dict()

    def coppie_camera(self, id_video: str) -> list[CoppiaTempi]:
        aggancio = self.sessione.agganci.get(id_video)
        return [] if aggancio is None else [c for c in aggancio.coppie if c.metodo != METODO_PROVVISORIO]

    def camera_sincronizzata(self, id_video: str) -> bool:
        """La camera ha tempi veri: è il riferimento, o è agganciata con coppie vere a una sincronizzata."""
        if id_video == self.sessione.riferimento:
            return True
        aggancio = self.sessione.agganci.get(id_video)
        return bool(self.coppie_camera(id_video)) and self.camera_sincronizzata(aggancio.riferimento)

    def descrivi_camera(self, id_video: str) -> str:
        if id_video == self.sessione.riferimento:
            return "riferimento dei tempi della sessione"
        aggancio = self.sessione.agganci[id_video]
        coppie = self.coppie_camera(id_video)
        if not coppie:
            return "da sincronizzare: tempi provvisori (primo frame sul primo frame del riferimento)"
        incertezza = aggancio.incertezza_offset_ns / 1e6
        testo = f"agganciata a {self.nome_camera(aggancio.riferimento)}, ±{incertezza:.2f} ms"
        metodi = sorted({c.metodo.split(":")[0] for c in coppie})
        testo += f" ({', '.join(metodi)})"
        if not self.camera_sincronizzata(aggancio.riferimento):
            testo += " — ma quella camera è ancora da sincronizzare"
        return testo

    def _aggancia_camera(
        self, id_b: str, id_a: str, coppia: CoppiaTempi, togli_metodo: str | None = None
    ) -> None:
        if id_b == self.sessione.riferimento:
            raise ValueError("la camera di riferimento non si aggancia: aggancia l'altra camera a lei")
        esistente = self.sessione.agganci.get(id_b)
        coppie = []
        if esistente is not None and esistente.riferimento == id_a:
            coppie = [
                c
                for c in self.coppie_camera(id_b)
                if togli_metodo is None or not c.metodo.startswith(togli_metodo)
            ]
        try:
            self.sessione.aggancia(id_b, stima_aggancio([*coppie, coppia], id_a))
        except ErroreTopologia as errore:
            raise ValueError(f"aggancio non possibile: {errore}") from errore
        self._forze = None
        self.modificata = True

    def segna_evento_comune(self) -> None:
        """Il frame corrente mostra un evento visibile anche in un'altra camera (impatto, lampo)."""
        self.evento_comune = (self.id_video, self.indice)

    def aggancia_a_evento_comune(self, descrizione: str = "") -> None:
        """Aggancia la camera corrente a quella dell'evento segnato: stesso istante nei due frame."""
        if self.evento_comune is None:
            raise ValueError("segna prima l'evento nell'altra camera")
        id_a, indice_a = self.evento_comune
        if id_a == self.id_video:
            raise ValueError("l'evento è stato segnato in questa camera: vai nell'altra")
        video_a = self.sessione.traccia(RiferimentoTraccia(id_a, "video"))
        periodi = [float(np.median(np.diff(v.tempi_ns))) for v in (video_a, self.video) if len(v) > 1]
        coppia = CoppiaTempi(
            int(self.video.tempi_ns[self.indice]), int(video_a.tempi_ns[indice_a]),
            float(np.sqrt(sum(p**2 for p in periodi) / 12)), Provenienza.MISURATO_MANUALE,
            f"evento comune: {descrizione.strip() or 'senza nome'}",
        )  # fmt: skip
        self._aggancia_camera(self.id_video, id_a, coppia)

    def sposta_camera(self, id_video: str, delta_ns: int) -> None:
        """Fa scorrere una camera rispetto a quella a cui è agganciata: positivo, i suoi frame cadono più
        tardi. Si allinea a vista (con le viste affiancate, o trascinando la sua traccia).

        Diventa la coppia «a mano» (*Misurata-manuale*, con l'incertezza dei frame delle due camere) e
        prende il posto delle altre coppie della camera: l'allineamento è quello visto, spostato."""
        if id_video == self.sessione.riferimento:
            raise ValueError("la camera di riferimento non si sposta: si spostano le altre rispetto a lei")
        aggancio = self.sessione.agganci[id_video]
        precedente = next((c for c in self.coppie_camera(id_video) if c.metodo == METODO_CAMERA_A_MANO), None)
        if precedente is not None:
            t_locale = precedente.t_locale_ns
        else:  # il frame della camera nell'istante corrente
            t_locale = int(self.sessione.da_master(id_video, self.tempo_master_ns()))
        t_riferimento = int(aggancio.applica(t_locale)) + int(delta_ns)
        videi = [
            self.sessione.traccia(RiferimentoTraccia(v, "video")) for v in (id_video, aggancio.riferimento)
        ]
        periodi = [float(np.median(np.diff(v.tempi_ns))) for v in videi if len(v) > 1]
        coppia = CoppiaTempi(
            t_locale, t_riferimento, float(np.sqrt(sum(p**2 for p in periodi) / 12)),
            Provenienza.MISURATO_MANUALE, METODO_CAMERA_A_MANO,
        )  # fmt: skip
        try:
            self.sessione.aggancia(id_video, stima_aggancio([coppia], aggancio.riferimento))
        except ErroreTopologia as errore:
            raise ValueError(f"aggancio non possibile: {errore}") from errore
        self._forze = None
        self.modificata = True

    def scorri_camera(self, id_video: str, frame: int) -> None:
        """Con le viste affiancate: nello stesso istante la camera `id_video` mostra `frame` dei suoi
        frame più avanti (o indietro). Si sposta lei; se la camera corrente dipende da lei (è il
        riferimento, o quella a cui la corrente è agganciata) si sposta la corrente, al contrario."""
        periodo = self.periodo_camera_ns(id_video)
        if id_video in self._catena_di_aggancio(self.id_video):
            self.sposta_camera(self.id_video, round(frame * periodo))
        else:
            self.sposta_camera(id_video, -round(frame * periodo))

    def _catena_di_aggancio(self, id_video: str) -> list[str]:
        """Le camere a cui `id_video` è agganciata, una dopo l'altra fino al riferimento."""
        catena = []
        while id_video != self.sessione.riferimento and id_video in self.sessione.agganci:
            id_video = self.sessione.agganci[id_video].riferimento
            if id_video in catena:
                break
            catena.append(id_video)
        return catena

    def periodo_camera_ns(self, id_video: str) -> float:
        def calcola() -> float:
            video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
            return float(np.median(np.diff(video.tempi_ns))) if len(video) > 1 else 0.0

        return self._ricorda(("periodo", id_video), calcola, TEMPI)

    def fps_della_ripresa(self) -> float | None:
        """Quanti fotogrammi al secondo ha ripreso la camera più veloce della sessione."""
        periodi = [p for v in self.video_della_sessione if (p := self.periodo_camera_ns(v)) > 0]
        return 1e9 / min(periodi) if periodi else None

    def frame_nell_istante(self, id_video: str) -> tuple[int, bool]:
        """Il frame di una camera nell'istante del frame corrente, e se l'istante cade nel suo video
        (altrimenti è il primo o l'ultimo)."""
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        locale = int(self.sessione.da_master(id_video, self.tempo_master_ns()))
        indice = (
            int(np.clip(np.searchsorted(video.tempi_ns, locale), 1, len(video) - 1)) if len(video) > 1 else 0
        )
        if indice and abs(video.tempi_ns[indice - 1] - locale) <= abs(video.tempi_ns[indice] - locale):
            indice -= 1
        mezzo = self.periodo_camera_ns(id_video) / 2
        return indice, bool(video.tempi_ns[0] - mezzo <= locale <= video.tempi_ns[-1] + mezzo)

    @contextmanager
    def in_camera(self, id_video: str, indice: int) -> Iterator[None]:
        """Per disegnare un'altra camera (le viste affiancate): dentro, la camera corrente è questa, a
        quel frame. Solo letture: punti, eventi, misure e calibrazione sono i suoi."""
        salvati = (self.id_video, self.madre, self.indice, self._forze)
        self.id_video, self.madre = id_video, RiferimentoTraccia(id_video, "video")
        self.indice = int(np.clip(indice, 0, self.n_frame - 1))
        try:
            yield
        finally:
            self.id_video, self.madre, self.indice, self._forze = salvati

    def tracce_camere(self) -> list[TracciaCamera]:
        """Ogni camera sul tempo della sessione: inizio e fine, se è sincronizzata, i suoi eventi."""
        return list(self._ricorda(("tracce camere",), lambda: tuple(self._calcola_tracce_camere()), TEMPI))

    def _calcola_tracce_camere(self) -> list[TracciaCamera]:
        tracce = []
        for id_video in self.video_della_sessione:
            with self.in_camera(id_video, 0):
                secondi = self.secondi_dei_frame()
                eventi = tuple((float(secondi[i]), etichetta) for i, etichetta in self.eventi())
            tracce.append(
                TracciaCamera(
                    id_video, self.nome_camera(id_video), float(secondi[0]), float(secondi[-1]),
                    self.camera_sincronizzata(id_video), id_video == self.sessione.riferimento, eventi,
                )
            )  # fmt: skip
        return tracce

    def togli_sincronizzazione(self, id_video: str) -> None:
        if id_video != self.sessione.riferimento:
            self.sessione.aggancia(id_video, self._aggancio_provvisorio_camera(id_video))
            self.modificata = True

    def calibrazione_di(self, id_video: str) -> Calibrazione | None:
        """La calibrazione del piano di moto di una camera, se c'è ed è completa."""
        try:
            return self.sessione.calibrazione(RiferimentoTraccia(id_video, "video"), Piano.MOTO)
        except ErroreCalibrazione:
            return None

    def _traiettorie_in_metri(self, id_video: str) -> dict[str, tuple[np.ndarray, np.ndarray]]:
        """I punti mobili della camera, in metri sul suo piano di moto e nel suo tempo locale."""
        madre = RiferimentoTraccia(id_video, "video")
        calibrazione = self.calibrazione_di(id_video)
        if calibrazione is None:
            raise ValueError(f"{self.nome_camera(id_video)}: serve la calibrazione del piano di moto")
        video = self.sessione.traccia(madre)
        traiettorie = {}
        for traccia in self.sessione.derivate.values():
            if (
                not isinstance(traccia, TracciaPunti)
                or dello_scheletro(traccia)
                or traccia.madre != madre
                or traccia.fisso
                or len(traccia) < 4
            ):
                continue
            tempi = video.tempi_ns[np.searchsorted(video.pts, traccia.pts)]
            traiettorie[traccia.punto] = (tempi, self.sessione.sul_piano(traccia, calibrazione).xy)
        return traiettorie

    def sincronizza_da_zona_comune(self, id_b: str, id_a: str) -> RitardoStimato:
        """Aggancia B ad A facendo coincidere, nella zona comune, i punti seguiti in tutte e due."""
        a, b = self._traiettorie_in_metri(id_a), self._traiettorie_in_metri(id_b)
        iniziale = None
        aggancio = self.sessione.agganci.get(id_b)
        if aggancio is not None and self.coppie_camera(id_b) and aggancio.riferimento == id_a:
            t = int(np.median(np.concatenate([t for t, _ in b.values()]))) if b else 0
            iniziale = float(int(aggancio.applica(t)) - t)  # si parte dalla sincronizzazione attuale
        stima = stima_ritardo(a, b, iniziale)
        coppia = CoppiaTempi(
            stima.t_centro_b_ns, stima.t_centro_b_ns + round(stima.ritardo_ns), stima.sigma_ns,
            Provenienza.MISURATO_AUTOMATICO, f"{METODO_ZONA_COMUNE}: {', '.join(stima.punti)}",
        )  # fmt: skip
        if np.isfinite(stima.sigma_ns):
            self._aggancia_camera(id_b, id_a, coppia, togli_metodo=METODO_ZONA_COMUNE)
        return stima

    # ----------------------------------------------------------------------- dati uniti

    def _fuori_centro(self, id_video: str, xy: np.ndarray) -> np.ndarray:
        video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
        centro = np.array([(video.larghezza - 1) / 2, (video.altezza - 1) / 2])
        return np.hypot(*(np.asarray(xy, np.float64).reshape(-1, 2) - centro).T) / np.hypot(*centro)

    @staticmethod
    def _segna_preferiti(campioni: list[tuple[float, float, str, int]], tolleranza_s: float) -> list[bool]:
        """(tempo, fuori centro, camera, …): vale il campione più al centro tra quelli quasi contemporanei."""
        ordine = sorted(range(len(campioni)), key=lambda i: campioni[i][0])
        preferiti = [True] * len(campioni)
        for posizione, i in enumerate(ordine):
            t, fuori, video, _ = campioni[i]
            for j in ordine[max(0, posizione - 8) : posizione + 9]:
                tj, fuori_j, video_j, _ = campioni[j]
                if video_j != video and abs(tj - t) <= tolleranza_s and fuori_j < fuori:
                    preferiti[i] = False
                    break
        return preferiti

    def _traccia_in_metri(self, id_video: str, punto: str, calibrazione: Calibrazione):
        """(pixel, metri) del punto nella camera; il centro di massa si calcola dai punti in metri."""
        if punto == CENTRO_DI_MASSA:
            nome = f"{id_video}:{CENTRO_DI_MASSA}"
            if nome not in self.sessione.punti_calcolati:
                return None
            in_pixel = self._punto_calcolato(nome)
            in_metri = self.sessione.traccia_sul_piano(nome, calibrazione)
            comuni = np.intersect1d(in_pixel.pts, in_metri.pts)
            if not len(comuni):
                return None
            scelti_p = np.searchsorted(in_pixel.pts, comuni)
            scelti_m = np.searchsorted(in_metri.pts, comuni)
            return (
                replace(in_pixel, pts=comuni, xy=in_pixel.xy[scelti_p],
                        provenienze=tuple(in_pixel.provenienze[i] for i in scelti_p)),
                in_metri.xy[scelti_m],
            )  # fmt: skip
        traccia = self.sessione.per_le_misure(f"{id_video}:{self.vocabolario_di(punto).id}:{punto}")
        if not isinstance(traccia, TracciaPunti) or not len(traccia):
            return None
        return traccia, self.sessione.sul_piano(traccia, calibrazione).xy

    def traiettoria_unita(self, punto: str, camere: list[str] | None = None) -> list[CampioneUnito]:
        """Il punto (anche il centro di massa) nelle camere calibrate: metri sulla pista e tempo
        della sessione. Per default tutte le camere; `camere` limita a quelle indicate."""
        grezzi = []
        for id_video in camere or self.video_della_sessione:
            madre = RiferimentoTraccia(id_video, "video")
            calibrazione = self.calibrazione_di(id_video)
            trovata = None if calibrazione is None else self._traccia_in_metri(id_video, punto, calibrazione)
            if trovata is None:
                continue
            traccia, metri = trovata
            video = self.sessione.traccia(madre)
            tempi = self.secondi_sessione(
                self.sessione.in_master(id_video, video.tempi_ns[np.searchsorted(video.pts, traccia.pts)])[0]
            )
            fuori = self._fuori_centro(id_video, traccia.xy)
            periodo = float(np.median(np.diff(video.tempi_ns))) / 1e9 if len(video) > 1 else 0.0
            for k in range(len(traccia)):
                grezzi.append(
                    (float(tempi[k]), float(fuori[k]), id_video, k, metri[k], traccia.provenienze[k], periodo)
                )
        if not grezzi:
            return []
        tolleranza = max(g[6] for g in grezzi) / 2
        preferiti = self._segna_preferiti([(g[0], g[1], g[2], g[3]) for g in grezzi], tolleranza)
        campioni = [
            CampioneUnito(g[0], float(g[4][0]), float(g[4][1]), g[2], g[5], preferito)
            for g, preferito in zip(grezzi, preferiti, strict=True)
        ]
        return sorted(campioni, key=lambda c: c.t_s)

    def eventi_uniti(self, camere: list[str] | None = None) -> list[EventoUnito]:
        """Gli eventi delle camere sul tempo della sessione, in ordine.

        Un evento segnato da due camere nella zona comune (stessa etichetta a meno di un periodo e
        mezzo) è uno solo: vale quello della camera più veloce, più preciso nel tempo.
        """
        camere = list(camere or self._camere_per_analisi())
        uniti = self._ricorda(("eventi uniti", *camere), lambda: tuple(self._unisci_eventi(camere)), TEMPI)
        return list(uniti)

    def _unisci_eventi(self, camere: list[str]) -> list[EventoUnito]:
        grezzi = []
        for id_video in camere:
            traccia = self.sessione.derivate.get(f"{id_video}:eventi")
            if not isinstance(traccia, TracciaEventi):
                continue
            video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
            periodo = float(np.median(np.diff(video.tempi_ns))) / 1e9 if len(video) > 1 else 0.0
            for evento in traccia.eventi:
                indice = int(np.searchsorted(video.pts, evento.pts))
                master = self.sessione.in_master(id_video, video.tempi_ns[[max(indice - 1, 0), indice]])[0]
                prima, t = (float(x) for x in self.secondi_sessione(master))
                istante = (prima + t) / 2 if indice > 0 else t
                grezzi.append(EventoUnito(t, istante, evento.etichetta, id_video, indice, periodo))
        return self._riunisci(grezzi)

    @staticmethod
    def _riunisci(grezzi: Iterable[EventoUnito]) -> list[EventoUnito]:
        """Gli eventi di tutte le camere, con i segni dello stesso evento messi insieme."""
        uniti: list[EventoUnito] = []
        for evento in sorted(grezzi, key=lambda e: e.istante_s):
            doppio = next(
                (i for i, u in enumerate(uniti)
                 if etichetta_standard(u.etichetta) == etichetta_standard(evento.etichetta)
                 and evento.video not in (u.video, *u.anche)
                 and evento.video not in (v for v, _, _ in u.disaccordo)
                 and abs(u.istante_s - evento.istante_s) <= DISACCORDO_S),
                None,
            )  # fmt: skip
            if doppio is None:
                uniti.append(evento)
                continue
            gia = uniti[doppio]
            migliore, altro = (evento, gia) if evento.periodo_s < gia.periodo_s else (gia, evento)
            differenza = altro.istante_s - migliore.istante_s
            # Quello che l'altro si portava dietro (tre camere o più) resta, riferito a quello che vale ora.
            spostato = gia.istante_s - migliore.istante_s
            disaccordo = tuple((video, indice, d + spostato) for video, indice, d in gia.disaccordo)
            frame = dict(gia.altrove)
            anche = gia.anche
            if abs(differenza) <= 1.5 * max(gia.periodo_s, evento.periodo_s):
                anche = (*anche, altro.video) if migliore is gia else (altro.video, *anche)
            else:
                disaccordo = (*disaccordo, (altro.video, altro.indice, differenza))
                if migliore is evento:  # chi era d'accordo con quello di prima non lo è con questo
                    disaccordo = (*disaccordo, *((video, frame[video], differenza) for video in anche))
                    anche = ()
            uniti[doppio] = replace(
                migliore,
                anche=anche,
                disaccordo=disaccordo,
                altrove=(*gia.altrove, (altro.video, altro.indice)),
            )
        return sorted(uniti, key=lambda e: e.istante_s)

    def eventi_in_disaccordo(self, camere: list[str] | None = None) -> list[str]:
        """Gli eventi su cui le camere non sono d'accordo, da correggere: stessa etichetta in frame
        che non coincidono, oppure un contatto (o stacco) destro in una e sinistro nell'altra."""
        camere = list(camere or self._camere_per_analisi())
        righe = self._ricorda(("disaccordo", *camere), lambda: tuple(self._cerca_disaccordo(camere)), TEMPI)
        return list(righe)

    def _cerca_disaccordo(self, camere: list[str]) -> list[str]:
        uniti = self.eventi_uniti(camere)

        def dove(video: str, indice: int) -> str:
            return f"{self.nome_camera(video).split(' · ')[0]} al frame {indice + 1}"

        righe = [
            f"«{e.etichetta}»: {dove(e.video, e.indice)} e {dove(video, indice)} ({abs(d) * 1000:.0f} ms di "
            "differenza)"
            for e in uniti
            for video, indice, d in e.disaccordo
        ]
        for a, b in pairwise(uniti):
            tipo_a, _, lato_a = etichetta_standard(a.etichetta).partition(" ")
            tipo_b, _, lato_b = etichetta_standard(b.etichetta).partition(" ")
            if (
                tipo_a == tipo_b in ("contatto", "stacco")
                and lato_a != lato_b
                and a.video != b.video
                and b.istante_s - a.istante_s <= 1.5 * max(a.periodo_s, b.periodo_s)
            ):
                righe.append(
                    f"{tipo_a}: «{a.etichetta}» {dove(a.video, a.indice)}, «{b.etichetta}» "
                    f"{dove(b.video, b.indice)}"
                )
        return righe

    def passi(self) -> list[PassoCorsa]:
        """Ogni appoggio su tutte le camere sincronizzate: tempi, dove appoggia il piede, lunghezza,
        frequenza, velocità media del passo e, se calcolate, le forze."""
        camere = self._camere_per_analisi()
        eventi = self._eventi_nel_tempo(camere)
        appoggi = appoggi_da_eventi(eventi)
        try:
            forze = {round(a.t_contatto_s, 9): a for a in self.forze().appoggi}
        except ValueError:
            forze = {}
        contatti = sorted(
            e.istante_s for e in eventi if etichetta_standard(e.etichetta).startswith("contatto")
        )
        piedi = {
            (nome, lato): [c for c in self.traiettoria_unita(f"{nome} {lato}", camere) if c.preferito]
            for nome in PUNTI_DEL_PIEDE
            for lato in ("dx", "sx")
        }
        passi: list[PassoCorsa] = []
        punto_prima: str | None = None
        for n, (lato, contatto, stacco) in enumerate(appoggi, start=1):
            dopo = [t for t in contatti if t > stacco.istante_s]
            # Il piede a terra è fermo: la sua posizione è la mediana dei campioni dell'appoggio,
            # sempre dello stesso punto (metatarso, se c'è: tra tallone e punta ci sono 20 cm).
            x, punto = None, None
            for nome in PUNTI_DEL_PIEDE:
                sul_terreno = [
                    c.x for c in piedi[(nome, lato)] if contatto.istante_s <= c.t_s < stacco.istante_s
                ]
                if sul_terreno:
                    x, punto = float(np.median(sul_terreno)), nome
                    break
            precedente = passi[-1] if passi else None
            lunghezza = frequenza = velocita = None
            if precedente is not None:
                durata = contatto.istante_s - precedente.t_contatto_s
                frequenza = 1 / durata if durata > 0 else None
                stesso_punto = punto is not None and punto == punto_prima
                if x is not None and precedente.x_contatto_m is not None and stesso_punto:
                    lunghezza = x - precedente.x_contatto_m
                    velocita = lunghezza * frequenza if frequenza else None
            punto_prima = punto
            video, frame = contatto.chiave
            passi.append(
                PassoCorsa(
                    n,
                    lato,
                    video,
                    frame,
                    contatto.istante_s,
                    stacco.istante_s - contatto.istante_s,
                    dopo[0] - stacco.istante_s if dopo else None,
                    x,
                    lunghezza,
                    frequenza,
                    velocita,
                    forze.get(round(contatto.istante_s, 9)),
                )
            )
        return passi

    def esporta_passi_csv(self, percorso: Path) -> int:
        """La tabella dei passi, formato italiano: punto e virgola e virgola decimale."""
        passi = self.passi()

        def numero(valore: float | None, cifre: int = 3) -> str:
            return "" if valore is None else f"{valore:.{cifre}f}".replace(".", ",")

        with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
            scrittore = csv.writer(file, delimiter=";")
            scrittore.writerow([
                "passo", "lato", "camera", "frame", "contatto_ms", "tempo_contatto_ms", "tempo_volo_ms",
                "piede_x_m", "lunghezza_m", "frequenza_hz", "velocita_m_s", "forza_avanti_n",
                "forza_verticale_n", "pesi_corporei",
            ])  # fmt: skip
            for passo in passi:
                forza = passo.forza
                scrittore.writerow([
                    passo.numero, passo.lato, self.nome_camera(passo.video), passo.frame + 1,
                    numero(passo.t_contatto_s * 1000, 1), numero(passo.contatto_s * 1000, 1),
                    numero(None if passo.volo_s is None else passo.volo_s * 1000, 1),
                    numero(passo.x_contatto_m),
                    numero(passo.lunghezza_m), numero(passo.frequenza_hz, 2), numero(passo.velocita_m_s, 2),
                    numero(forza and forza.forza_avanti_n, 0), numero(forza and forza.forza_verticale_n, 0),
                    numero(forza and forza.in_pesi_corporei, 2),
                ])  # fmt: skip
        return len(passi)

    def confronto_zona_comune(self, punto: str) -> list[tuple[str, str, int, float, float]]:
        """Dove due camere vedono il punto: (A, B, campioni, scarto medio in x, in y), in metri.

        Si confronta ogni campione di B con la traiettoria di A interpolata allo stesso istante:
        solo per il controllo, non entra nei dati.
        """
        per_camera: dict[str, list[CampioneUnito]] = {}
        for campione in self.traiettoria_unita(punto):
            per_camera.setdefault(campione.video, []).append(campione)
        risultati = []
        camere = list(per_camera)
        for i, id_a in enumerate(camere):
            for id_b in camere[i + 1 :]:
                a, b = per_camera[id_a], per_camera[id_b]
                ta = np.array([c.t_s for c in a])
                dentro = [c for c in b if ta[0] <= c.t_s <= ta[-1]]
                if len(dentro) < 2:
                    continue
                tb = np.array([c.t_s for c in dentro])
                dx = np.array([c.x for c in dentro]) - np.interp(tb, ta, [c.x for c in a])
                dy = np.array([c.y for c in dentro]) - np.interp(tb, ta, [c.y for c in a])
                risultati.append((id_a, id_b, len(dentro), float(dx.mean()), float(dy.mean())))
        return risultati

    def voci_unite(self) -> list[str]:
        """Le misure definite in almeno una camera, e le serie delle traiettorie dei punti."""
        camere = set(self.video_della_sessione)
        misure = sorted({n.split(":", 1)[1] for n in self.sessione.misure if n.split(":", 1)[0] in camere})
        calibrate = {v for v in camere if self.calibrazione_di(v) is not None}
        punti = sorted({
            t.punto for t in self.sessione.derivate.values()
            if isinstance(t, TracciaPunti) and not dello_scheletro(t) and not t.fisso
            and t.madre.sorgente in calibrate
        })  # fmt: skip
        return misure + [f"{voce}{punto}" for punto in punti for voce in VOCI_TRAIETTORIA]

    def _serie_dalla_traiettoria(self, voce: str) -> list[tuple[float, float, str, str, Provenienza, bool]]:
        prefisso = next(p for p in VOCI_TRAIETTORIA if voce.startswith(p))
        campioni = self.traiettoria_unita(voce.removeprefix(prefisso))
        if prefisso == "x di ":
            return [(c.t_s, c.x, "m", c.video, c.provenienza, c.preferito) for c in campioni]
        if prefisso == "altezza di ":
            return [(c.t_s, c.y, "m", c.video, c.provenienza, c.preferito) for c in campioni]
        # Velocità: una retta sui campioni preferiti entro ±50 ms. È una stima: Dedotta.
        validi = [c for c in campioni if c.preferito]
        tempi = np.array([c.t_s for c in validi])
        posizioni = np.array([c.x for c in validi])
        risultati = []
        for c in validi:
            vicini = np.abs(tempi - c.t_s) <= SEMIFINESTRA_VELOCITA_S
            if vicini.sum() >= 3:
                velocita = float(np.polyfit(tempi[vicini] - c.t_s, posizioni[vicini], 1)[0])
                risultati.append((c.t_s, velocita, "m/s", c.video, Provenienza.DEDOTTO, True))
        return risultati

    def esporta_csv_unito(self, voce: str, percorso: Path) -> int:
        righe = self.serie_unita(voce)
        with Path(percorso).open("w", newline="", encoding=CODIFICA_CSV) as file:
            scrittore = csv.writer(file, delimiter=";")
            scrittore.writerow(["camera", "tempo_sessione_ms", voce, "unita", "provenienza", "vale"])
            for t, valore, unita, camera, provenienza, preferito in righe:
                scrittore.writerow([
                    self.nome_camera(camera), f"{t * 1000:.3f}".replace(".", ","),
                    f"{valore:.4f}".replace(".", ","), unita, provenienza, "sì" if preferito else "no",
                ])  # fmt: skip
        return len(righe)

    def serie_unita(self, nome_visibile: str) -> list[tuple[float, float, str, str, Provenienza, bool]]:
        """La misura in tutte le camere.

        Per ogni campione: tempo della sessione (s), valore, unità, camera, provenienza, preferito.
        Accetta anche le voci delle traiettorie ("x di …", "altezza di …", "velocità orizzontale di …").
        """
        if nome_visibile.startswith(VOCI_TRAIETTORIA):
            return self._serie_dalla_traiettoria(nome_visibile)
        grezzi = []
        for id_video in self.video_della_sessione:
            nome = f"{id_video}:{nome_visibile}"
            if nome not in self.sessione.misure:
                continue
            try:
                misura = self.sessione.calcola_misura(nome)
            except (ErroreCalibrazione, ValueError):
                continue
            video = self.sessione.traccia(RiferimentoTraccia(id_video, "video"))
            indici = np.searchsorted(video.pts, misura.pts)
            tempi = self.secondi_sessione(self.sessione.in_master(id_video, video.tempi_ns[indici])[0])
            primo = self.sessione.traccia_punti(self.sessione.misure[nome].ingredienti[0])
            posizioni = {int(p): xy for p, xy in zip(primo.pts, primo.xy, strict=True)}
            periodo = float(np.median(np.diff(video.tempi_ns))) / 1e9 if len(video) > 1 else 0.0
            for k, pts in enumerate(misura.pts):
                xy = posizioni.get(int(pts), primo.xy[0] if len(primo) else (0.0, 0.0))
                fuori = float(self._fuori_centro(id_video, xy)[0])
                grezzi.append((float(tempi[k]), fuori, id_video, k, float(misura.valori[k]), misura.unita,
                               misura.provenienze[k], periodo))  # fmt: skip
        if not grezzi:
            return []
        preferiti = self._segna_preferiti([g[:4] for g in grezzi], max(g[7] for g in grezzi) / 2)
        risultati = [(g[0], g[4], g[5], g[2], g[6], p) for g, p in zip(grezzi, preferiti, strict=True)]
        return sorted(risultati, key=lambda r: r[0])

    def punti_altre_camere(self) -> list[tuple[str, float, float, str]]:
        """I punti visti dalle altre camere in questo istante, riportati in questa: (punto, x, y, camera).

        Passano per le coordinate della pista: servono le calibrazioni del piano di moto e camere
        sincronizzate. Un punto fuori dal piano calibrato cade un po' spostato (parallasse), meno se le
        due camere sanno dove stanno (la prospettiva).
        """
        qui = self.calibrazione(Piano.MOTO)
        if qui is None or not self.camera_sincronizzata(self.id_video):
            return []
        adesso = self.tempo_master_ns()
        risultati = []
        for id_video in self.video_della_sessione:
            if id_video == self.id_video or not self.camera_sincronizzata(id_video):
                continue
            madre = RiferimentoTraccia(id_video, "video")
            calibrazione = self.calibrazione_di(id_video)
            if calibrazione is None:
                continue
            video = self.sessione.traccia(madre)
            locale = int(self.sessione.da_master(id_video, adesso))
            periodo = float(np.median(np.diff(video.tempi_ns))) if len(video) > 1 else 0.0
            for traccia in self.sessione.derivate.values():
                if (
                    not isinstance(traccia, TracciaPunti)
                    or dello_scheletro(traccia)
                    or traccia.madre != madre
                    or traccia.fisso
                    or not len(traccia)
                ):
                    continue
                tempi = video.tempi_ns[np.searchsorted(video.pts, traccia.pts)]
                k = int(np.argmin(np.abs(tempi - locale)))
                if abs(int(tempi[k]) - locale) > periodo / 2:
                    continue
                x, y = self._da_un_altra_camera(traccia, traccia.xy[k : k + 1], calibrazione, qui)[0]
                risultati.append((traccia.punto, float(x), float(y), id_video))
        return risultati

    def _da_un_altra_camera(
        self, traccia: TracciaPunti, pixel: np.ndarray, calibrazione: Calibrazione, qui: Calibrazione
    ) -> np.ndarray:
        """Pixel di un punto visto da un'altra camera, riportati in questa: dove sta davvero (la prospettiva
        dell'altra camera), poi dove si vede sul piano della corsa di questa (la sua)."""
        metri = calibrazione.in_metri(pixel)
        if traccia.vocabolario == VOCABOLARIO_MANUALE.id and not traccia.fisso:
            if (la := self.sessione.prospettiva_del_piano(calibrazione)) is not None:
                metri = la.nello_spazio(metri, profondita(traccia.punto, la.verso))
            if (questa := self.sessione.prospettiva_del_piano(qui)) is not None:
                metri = questa.sul_piano(metri, profondita(traccia.punto, questa.verso))
        return qui.in_pixel(metri)

    # ----------------------------------------------------------------------- passaggio tra camere

    def passaggi(self) -> tuple[list[Passaggio], list[str]]:
        """I punti che le altre camere seguono e questa non ancora, con i frame in cui riprenderli.

        La posizione in questa camera viene dalle coordinate della pista: servono le calibrazioni
        del piano di moto e le camere sincronizzate. Come secondo elemento, i punti lasciati e perché.
        """
        if len(self.video_della_sessione) < 2:
            raise ValueError("c'è una sola camera")
        qui = self.calibrazione(Piano.MOTO)
        if qui is None:
            raise ValueError(
                "calibra il piano di moto di questa camera, con x dalla partenza come nelle altre"
            )
        if not self.camera_sincronizzata(self.id_video):
            raise ValueError("sincronizza prima questa camera (Camere…)")
        video = self.video
        master = self.sessione.in_master(self.id_video, video.tempi_ns)[0]
        presenti = {
            p for p in self.tutti_i_punti
            if (t := self.traccia_punti(p)) is not None and len(t) and not t.fisso
        }  # fmt: skip
        migliori: dict[str, tuple[float, Passaggio]] = {}
        visti_altrove: set[str] = set()
        for id_video in self.video_della_sessione:
            calibrazione = self.calibrazione_di(id_video)
            if id_video == self.id_video or calibrazione is None or not self.camera_sincronizzata(id_video):
                continue
            madre = RiferimentoTraccia(id_video, "video")
            altro = self.sessione.traccia(madre)
            if len(altro) < 2:
                continue
            periodo = float(np.median(np.diff(altro.tempi_ns)))
            # I tempi dei frame di questa camera sull'orologio dell'altra.
            t_altro = self.sessione.da_master(id_video, master).astype(np.float64)
            for traccia in self.sessione.derivate.values():
                if (
                    not isinstance(traccia, TracciaPunti)
                    or dello_scheletro(traccia)
                    or traccia.madre != madre
                    or traccia.fisso
                    or len(traccia) < 2
                ):
                    continue
                visti_altrove.add(traccia.punto)
                if traccia.punto in presenti:
                    continue
                tempi = altro.tempi_ns[np.searchsorted(altro.pts, traccia.pts)].astype(np.float64)
                j = np.flatnonzero((t_altro >= tempi[0]) & (t_altro <= tempi[-1]))
                destra = np.clip(np.searchsorted(tempi, t_altro[j]), 1, len(tempi) - 1)
                # Si interpola solo tra campioni vicini: nei buchi non si sa dove fosse il punto.
                vicini = (tempi[destra] - tempi[destra - 1]) <= 2.5 * periodo
                j, destra = j[vicini], destra[vicini]
                if not len(j):
                    continue
                peso = ((t_altro[j] - tempi[destra - 1]) / (tempi[destra] - tempi[destra - 1]))[:, None]
                pixel_altro = traccia.xy[destra - 1] * (1 - peso) + traccia.xy[destra] * peso
                pixel_qui = self._da_un_altra_camera(traccia, pixel_altro, calibrazione, qui)

                def margine(pixel: np.ndarray, larghezza: int, altezza: int) -> np.ndarray:
                    x, y = pixel[:, 0] / larghezza, pixel[:, 1] / altezza
                    return np.min([x, 1 - x, y, 1 - y], axis=0)

                margine_qui = margine(pixel_qui, video.larghezza, video.altezza)
                punteggio = np.minimum(margine_qui, margine(pixel_altro, altro.larghezza, altro.altezza))
                dentro = np.flatnonzero(margine_qui > MARGINE_PASSAGGIO)
                if not len(dentro):
                    continue
                ordine = dentro[np.argsort(-punteggio[dentro], kind="stable")][:CANDIDATI_PASSAGGIO]
                if (gia := migliori.get(traccia.punto)) and gia[0] >= punteggio[ordine[0]]:
                    continue
                primo = ordine[0]
                # L'atleta arriva dall'altra camera: se lei lo vede prima, qui si segue in avanti.
                avanti = float(np.median(tempi)) < t_altro[j[primo]]
                ingresso = int(j[dentro].min() if avanti else j[dentro].max())
                raggio = 1000 * RAGGIO_PASSAGGIO_M / qui.mm_per_pixel(tuple(pixel_qui[primo]))
                migliori[traccia.punto] = (
                    float(punteggio[primo]),
                    Passaggio(
                        traccia.punto, id_video,
                        tuple((int(j[k]), float(pixel_qui[k, 0]), float(pixel_qui[k, 1])) for k in ordine),
                        float(raggio), self.n_frame - 1 if avanti else 0, ingresso,
                    ),
                )  # fmt: skip
        note = [f"«{p}»: c'è già in questa camera, seguilo da lì" for p in sorted(visti_altrove & presenti)]
        note += [
            f"«{p}»: le altre camere non lo vedono mentre è nel campo di questa"
            for p in sorted(visti_altrove - presenti - set(migliori))
        ]
        ordine_punti = {p: i for i, p in enumerate(self.tutti_i_punti)}
        passaggi = sorted((p for _, p in migliori.values()), key=lambda p: ordine_punti.get(p.punto, 0))
        return passaggi, note

    def applica_passaggi(self, esiti: list[EsitoPassaggio]) -> list[str]:
        """Registra il punto ripreso e quelli seguiti; una riga di resoconto per punto."""
        righe = []
        for esito in esiti:
            passaggio = esito.passaggio
            camera = self.nome_camera(passaggio.da_video).split(" · ")[0]
            traccia = self.traccia_punti(passaggio.punto) or self._traccia_vuota(passaggio.punto)
            if esito.marker is not None:
                provenienza = Provenienza.MISURATO_AUTOMATICO
                metodo = (
                    f"{METODO_PASSAGGIO} ({camera}): centro del marker «{esito.marker}» sul punto riportato"
                )
            else:
                provenienza = Provenienza.DEDOTTO
                metodo = f"{METODO_PASSAGGIO} ({camera}): riportato dalle coordinate della pista"
            pts = int(self.video.pts[esito.indice])
            self.sessione.imposta_derivata(traccia.con_campione(pts, *esito.seme, provenienza, metodo))
            seguito, ingresso = esito.inseguimento, esito.verso_ingresso
            n = self.applica_inseguimento(
                passaggio.punto, seguito.indici, seguito.xy, f"{seguito.metodo}, ripreso da {camera}"
            )
            n_ingresso = self.applica_inseguimento(
                passaggio.punto, ingresso.indici, ingresso.xy,
                f"{ingresso.metodo}, ripreso da {camera}, verso l'ingresso nella camera",
            )  # fmt: skip
            riga = f"«{passaggio.punto}» da {camera}, frame {esito.indice + 1}"
            if esito.marker is not None:
                riga += f", sul marker «{esito.marker}»"
            else:
                riga += " dalla posizione riportata (controllala: la parallasse la sposta di qualche cm)"
            riga += f"; {n} frame seguiti" + (f", {seguito.motivo_fine}" if seguito.motivo_fine else "")
            if n_ingresso:
                riga += f"; {n_ingresso} all'indietro, nella zona comune"
            righe.append(riga)
        if esiti:
            self._aggiungi_misure_possibili()
            self.modificata = True
        return righe


def unisci_tratti(tratti: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    """I tratti in ordine, con quelli che si sovrappongono o si toccano uniti."""
    uniti: list[list[float]] = []
    for da, a in sorted((float(x), float(y)) for x, y in tratti if y > x):
        if uniti and da <= uniti[-1][1]:
            uniti[-1][1] = max(uniti[-1][1], a)
        else:
            uniti.append([da, a])
    return [(da, a) for da, a in uniti]
