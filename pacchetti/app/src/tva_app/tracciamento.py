"""Inseguimento di un punto e riconoscimento dei marker nel video, senza Qt (sessione 02, §13).

Legge i frame originali e li passa agli algoritmi di `tva_vision`: in scala di grigi per
Lucas-Kanade, a colori per i marker. In avanti la lettura è sequenziale e veloce; all'indietro
si leggono blocchi di frame in avanti e li si percorre al contrario, perché saltare all'indietro
frame per frame costerebbe mezzo secondo a frame con i file dei telefoni.

Il riconoscimento del corpo passa ogni frame alla rete dei punti (`tva_vision.posa`): la persona si
cerca nel fotogramma solo all'inizio e quando l'atleta si perde, perché da un frame al successivo il
riquadro si ricava dai punti appena trovati.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np

from tva_core.corpo import (
    DA_HALPE26,
    FIDUCIA_MINIMA,
    MEMORIA_MOTO,
    RIPROVA_FRAME,
    da_chiedere,
    persona_vicina,
    riquadro_dei_punti,
    riquadro_previsto,
    scegli_persona,
)
from tva_io import LettoreFrame
from tva_vision import (
    Bersaglio,
    DefinizioneMarker,
    Inseguitore,
    InseguitoreMarker,
    ParametriInseguimento,
    ParametriMarker,
    TipoMarker,
    Vista,
    in_grigio,
    rileva,
    rileva_bersaglio,
    vicino,
)

SEME_SUL_MARKER_PX = 1.5
"""Un seme a questa distanza dal centro di un marker rilevato è quel marker: lo si segue come tale."""
BLOCCO_ALL_INDIETRO = 120
"""Frame letti insieme per andare all'indietro: circa 110 MB in grigio a 720p (un terzo a colori)."""


@dataclass
class EsitoInseguimento:
    indici: list[int] = field(default_factory=list)
    xy: list[tuple[float, float]] = field(default_factory=list)
    motivo_fine: str = ""
    metodo: str = ""


def _immagine(
    lettore: LettoreFrame, indice: int, annulla: Callable[[], bool] | None, formato: str
) -> np.ndarray | None:
    frame = lettore.frame(indice, annulla=annulla)
    return None if frame is None else frame.to_ndarray(format=formato)


def frame_in_ordine(
    lettore: LettoreFrame,
    indici: list[int],
    annulla: Callable[[], bool] | None = None,
    formato: str = "gray",
) -> Iterator[tuple[int, np.ndarray]]:
    """I frame richiesti, nell'ordine dato (crescente o decrescente), letti in modo efficiente.

    `formato`: "gray" oppure "rgb24".
    """
    if len(indici) < 2 or indici[1] > indici[0]:
        for indice in indici:
            immagine = _immagine(lettore, indice, annulla, formato)
            if immagine is None:
                return
            yield indice, immagine
        return
    blocco_massimo = BLOCCO_ALL_INDIETRO if formato == "gray" else BLOCCO_ALL_INDIETRO // 3
    for inizio in range(0, len(indici), blocco_massimo):
        blocco = indici[inizio : inizio + blocco_massimo]
        immagini = {}
        for indice in sorted(blocco):  # in avanti: sequenziale, senza salti
            immagine = _immagine(lettore, indice, annulla, formato)
            if immagine is None:
                return
            immagini[indice] = immagine
        for indice in blocco:
            yield indice, immagini.pop(indice)


def _uguale(immagine: np.ndarray) -> np.ndarray:
    return immagine


def insegui(
    lettore: LettoreFrame,
    partenza: int,
    xy: tuple[float, float],
    fino_a: int,
    *,
    parametri: ParametriInseguimento | None = None,
    marker: DefinizioneMarker | None = None,
    marker_possibili: Sequence[DefinizioneMarker] = (),
    parametri_marker: ParametriMarker | None = None,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> EsitoInseguimento:
    """Segue il punto da `partenza` (esclusa) fino a `fino_a` (inclusa), avanti o indietro.

    Con `marker` segue il centro del marker di quel tipo che sta sul punto. Con
    `marker_possibili` lo decide dal primo frame: se il punto di partenza è il centro di uno di
    quei marker segue il marker, altrimenti l'aspetto del punto, con Lucas-Kanade.
    """
    passo = 1 if fino_a > partenza else -1
    indici = list(range(partenza, fino_a + passo, passo))
    esito = EsitoInseguimento()
    a_colori = marker is not None or bool(marker_possibili)
    frame = frame_in_ordine(lettore, indici, annulla, "rgb24" if a_colori else "gray")
    try:
        _, primo = next(frame)
    except StopIteration:
        esito.motivo_fine = "annullato"
        return esito
    if marker is None and marker_possibili:
        sotto = vicino(rileva(primo, list(marker_possibili)), xy, SEME_SUL_MARKER_PX)
        marker = next((d for d in marker_possibili if sotto and d.nome == sotto.definizione), None)
    if marker is not None:
        inseguitore = InseguitoreMarker(marker, primo, xy, parametri_marker)
        prepara = _uguale
    else:
        prepara = in_grigio if a_colori else _uguale
        inseguitore = Inseguitore(prepara(primo), xy, parametri)
    esito.metodo = inseguitore.descrizione
    for indice, immagine in frame:
        risultato = inseguitore.avanza(prepara(immagine))
        if risultato.perso:
            esito.motivo_fine = f"fermo al frame {indice + 1}: {risultato.motivo}"
            return esito
        esito.indici.append(indice)
        esito.xy.append(risultato.xy)
        if avanzamento is not None:
            avanzamento(indice)
    if annulla is not None and annulla():
        esito.motivo_fine = "fermato"
    else:
        esito.motivo_fine = f"arrivato al frame {fino_a + 1}"
    return esito


# --------------------------------------------------------------------------- passaggio tra camere

AMBIGUITA_PASSAGGIO = 1.5
"""Il marker più vicino al punto riportato si prende solo se il secondo è almeno una volta e
mezza più lontano: due adesivi uguali sulle due caviglie non si devono scambiare."""


@dataclass(frozen=True)
class Passaggio:
    """Un punto che un'altra camera vede già, da riprendere in questa (sessione 02, §19)."""

    punto: str
    da_video: str
    candidati: tuple[tuple[int, float, float], ...]
    """Frame di questa camera e posizione riportata (pixel), dal più adatto: dove il punto è più
    lontano dai bordi di tutte e due le camere, e quindi con meno distorsione e parallasse."""
    raggio_px: float
    """Entro quanto cercare il marker attorno alla posizione riportata."""
    fino_a: int
    """Fin dove seguirlo: l'ultimo frame, o il primo se l'atleta arriva dall'altra parte."""
    fino_a_ingresso: int | None = None
    """Fin dove seguirlo dall'altra parte, verso l'ingresso nella camera: l'ultimo frame in cui
    le due camere lo vedono tutte e due, lontano dal bordo. Più campioni sovrapposti servono a
    sincronizzare e a confrontare le calibrazioni."""


@dataclass
class EsitoPassaggio:
    passaggio: Passaggio
    indice: int
    seme: tuple[float, float]
    marker: str | None = None
    """Il marker agganciato nel punto riportato; None: si parte dalla posizione riportata."""
    inseguimento: EsitoInseguimento = field(default_factory=EsitoInseguimento)
    verso_ingresso: EsitoInseguimento = field(default_factory=EsitoInseguimento)


def _marker_sul_punto(
    immagine: np.ndarray,
    definizioni: Sequence[DefinizioneMarker],
    punto: str,
    xy: tuple[float, float],
    raggio: float,
) -> tuple[tuple[float, float], DefinizioneMarker] | None:
    """Il marker attorno alla posizione riportata, se la scelta non è ambigua."""
    # Un ArUco vale solo se il suo codice è di questo punto: gli altri codici sono di altri punti,
    # o fermi sulla pista.
    candidati = [
        r for r in rileva(immagine, list(definizioni)) if r.tipo is not TipoMarker.ARUCO or r.punto == punto
    ]
    distanze = sorted((float(np.hypot(r.xy[0] - xy[0], r.xy[1] - xy[1])), i) for i, r in enumerate(candidati))
    if not distanze or distanze[0][0] > raggio:
        return None
    if len(distanze) > 1 and distanze[1][0] < AMBIGUITA_PASSAGGIO * distanze[0][0] + 2:
        return None
    trovato = candidati[distanze[0][1]]
    return trovato.xy, next(d for d in definizioni if d.nome == trovato.definizione)


def passa_di_camera(
    lettore: LettoreFrame,
    passaggi: Sequence[Passaggio],
    *,
    definizioni: Sequence[DefinizioneMarker] = (),
    parametri: ParametriInseguimento | None = None,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> list[EsitoPassaggio]:
    """Riprende ogni punto dove le altre camere lo riportano, e lo segue in questa.

    Con i marker dichiarati si cerca, nei frame candidati, un marker attorno alla posizione
    riportata e si segue quello: la parallasse non conta più. Senza marker (o se non se ne
    trova uno senza ambiguità) si parte dalla posizione riportata, con Lucas-Kanade.
    """
    esiti = []
    for passaggio in passaggi:
        if annulla is not None and annulla():
            break
        indice, x, y = passaggio.candidati[0]
        seme, marker = (x, y), None
        for candidato, cx, cy in passaggio.candidati if definizioni else ():
            immagine = _immagine(lettore, candidato, annulla, "rgb24")
            if immagine is None:
                break
            trovato = _marker_sul_punto(immagine, definizioni, passaggio.punto, (cx, cy), passaggio.raggio_px)
            if trovato is not None:
                (seme, marker), indice = trovato, candidato
                break
        esito = EsitoPassaggio(passaggio, indice, (float(seme[0]), float(seme[1])))
        if marker is not None:
            esito.marker = marker.nome
        if indice != passaggio.fino_a:
            esito.inseguimento = insegui(
                lettore, indice, esito.seme, passaggio.fino_a, parametri=parametri, marker=marker,
                annulla=annulla, avanzamento=avanzamento,
            )  # fmt: skip
        ingresso = passaggio.fino_a_ingresso
        if ingresso is not None and ingresso != indice and not (annulla is not None and annulla()):
            esito.verso_ingresso = insegui(
                lettore, indice, esito.seme, ingresso, parametri=parametri, marker=marker,
                annulla=annulla, avanzamento=avanzamento,
            )  # fmt: skip
        esiti.append(esito)
    return esiti


@dataclass
class EsitoRiconoscimento:
    punti: dict[str, tuple[list[int], list[tuple[float, float]]]] = field(default_factory=dict)
    """Per ogni punto associato a un codice: frame e posizioni del centro del marker."""
    codici_liberi: set[int] = field(default_factory=set)
    """Codici visti ma non associati a nessun punto."""
    doppi: int = 0
    """Frame scartati per un punto perché il suo codice compariva due volte."""
    metodi: dict[str, str] = field(default_factory=dict)
    motivo_fine: str = ""


def riconosci_aruco(
    lettore: LettoreFrame,
    definizioni: list[DefinizioneMarker],
    indici: list[int],
    *,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> EsitoRiconoscimento:
    """Scorre i frame e assegna a ogni punto il marker ArUco con il suo codice."""
    aruco = [d for d in definizioni if d.tipo is TipoMarker.ARUCO]
    esito = EsitoRiconoscimento()
    for indice, immagine in frame_in_ordine(lettore, sorted(indici), annulla, "rgb24"):
        rilevati = rileva(immagine, aruco)
        per_punto: dict[str, list] = {}
        for r in rilevati:
            if r.punto is None:
                esito.codici_liberi.add(int(r.codice))
            else:
                per_punto.setdefault(r.punto, []).append(r)
        for punto, suoi in per_punto.items():
            if len(suoi) > 1:
                esito.doppi += 1  # lo stesso codice due volte: non si sa quale sia il punto
                continue
            (r,) = suoi
            frame, posizioni = esito.punti.setdefault(punto, ([], []))
            frame.append(indice)
            posizioni.append(r.xy)
            esito.metodi[punto] = f"centro del marker «{r.definizione}» (ArUco), codice {r.codice}"
        if avanzamento is not None:
            avanzamento(indice)
    esito.motivo_fine = "fermato" if annulla is not None and annulla() else "finito"
    return esito


def rileva_nel_video(
    lettore: LettoreFrame,
    bersaglio: Bersaglio,
    indici: list[int],
    *,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> list[Vista]:
    """Il bersaglio del profilo ottico nei frame indicati (in avanti, senza salti all'indietro)."""
    viste = []
    for indice, immagine in frame_in_ordine(lettore, sorted(indici), annulla):
        vista = rileva_bersaglio(immagine, bersaglio, indice)
        if vista is not None:
            viste.append(vista)
        if avanzamento is not None:
            avanzamento(indice)
    return viste


def frame_da_esaminare(n_frame: int, massimo: int = 200) -> list[int]:
    """Frame distribuiti su tutto il video: il bersaglio si muove piano, non serve guardarli tutti."""
    passo = max(1, n_frame // massimo)
    return list(range(0, n_frame, passo))


# --------------------------------------------------------------------------- punti del corpo

CERCA_OGNI = 10
"""Con l'atleta perso, ogni quanti frame lo si cerca di nuovo: cercarlo costa più che trovarne i punti."""
AGGANCIO_AL_MARKER = 0.04
"""Un punto della rete prende il centro di un marker entro questa frazione della taglia dell'atleta."""


@dataclass
class EsitoCorpo:
    """I 26 punti della rete in ogni frame riconosciuto, nel frame come è codificato."""

    indici: list[int] = field(default_factory=list)
    xy: list[np.ndarray] = field(default_factory=list)
    """Per ogni frame, 26 × 2."""
    fiducia: list[np.ndarray] = field(default_factory=list)
    """Per ogni frame, i 26 voti della rete (da 0 a 1)."""
    taglia: list[float] = field(default_factory=list)
    """Per ogni frame, il lato più lungo del riquadro dell'atleta, in pixel."""
    agganciati: list[np.ndarray] = field(default_factory=list)
    """Per ogni frame, quali punti hanno preso il centro di un marker."""
    visti: list[int] = field(default_factory=list)
    """Tutti i frame guardati, anche quelli in cui l'atleta non c'era."""
    persi: list[int] = field(default_factory=list)
    """I frame in cui l'atleta, già trovato, non si è ritrovato: restano senza punti."""
    modello: str = ""
    motivo_fine: str = ""
    """ "finito", "fermato", oppure "da scegliere": le persone sono più di una e serve il coach."""
    da_scegliere: int | None = None
    """Il frame in cui ci si è fermati a chiedere chi è l'atleta."""
    persone: np.ndarray | None = None
    """Le persone trovate in quel frame: righe x1, y1, x2, y2 nel frame come è codificato."""


def _in_codificato(uv: np.ndarray, larghezza: int, altezza: int, quarti: int) -> np.ndarray:
    """Dall'immagine ruotata per lo schermo al frame codificato (larghezza × altezza), per tanti punti:
    le stesse formule di `tva_app.geometria`, che qui non si usa per restare senza Qt."""
    u, v = uv[:, 0], uv[:, 1]
    if quarti == 1:
        return np.column_stack([larghezza - 1 - v, u])
    if quarti == 2:
        return np.column_stack([larghezza - 1 - u, altezza - 1 - v])
    if quarti == 3:
        return np.column_stack([v, altezza - 1 - u])
    return uv.copy()


def _a_schermo(xy: np.ndarray, larghezza: int, altezza: int, quarti: int) -> np.ndarray:
    x, y = xy[:, 0], xy[:, 1]
    if quarti == 1:
        return np.column_stack([y, larghezza - 1 - x])
    if quarti == 2:
        return np.column_stack([larghezza - 1 - x, altezza - 1 - y])
    if quarti == 3:
        return np.column_stack([altezza - 1 - y, x])
    return xy.copy()


def _riquadro_a_schermo(riquadro: np.ndarray, larghezza: int, altezza: int, quarti: int) -> np.ndarray:
    """Un riquadro (x1, y1, x2, y2) dal frame codificato all'immagine ruotata per lo schermo."""
    angoli = _a_schermo(np.asarray(riquadro, dtype=float)[:4].reshape(2, 2), larghezza, altezza, quarti)
    return np.concatenate([angoli.min(axis=0), angoli.max(axis=0)])


def _riquadri_in_codificato(riquadri: np.ndarray, larghezza: int, altezza: int, quarti: int) -> np.ndarray:
    """I riquadri delle persone (righe x1, y1, x2, y2) dall'immagine ruotata al frame codificato."""
    codificati = []
    for riquadro in np.asarray(riquadri, dtype=float)[:, :4]:
        angoli = _in_codificato(riquadro.reshape(2, 2), larghezza, altezza, quarti)
        codificati.append(np.concatenate([angoli.min(axis=0), angoli.max(axis=0)]))
    return np.array(codificati).reshape(-1, 4)


def _aggancia_ai_marker(xy: np.ndarray, fiducia: np.ndarray, marker: list, raggio: float) -> np.ndarray:
    """Sposta sul centro di un marker i punti del vocabolario che gli stanno entro `raggio`: ogni
    marker al punto più vicino, ogni punto a un marker solo. Ritorna quali punti sono stati spostati."""
    agganciati = np.zeros(len(xy), dtype=bool)
    posti = [k for k in DA_HALPE26 if fiducia[k] >= FIDUCIA_MINIMA]
    coppie = sorted(
        (float(np.hypot(*(xy[k] - np.asarray(m.xy)))), k, n) for n, m in enumerate(marker) for k in posti
    )
    usati: set[int] = set()
    for distanza, k, n in coppie:
        if distanza > raggio:
            break
        if agganciati[k] or n in usati:
            continue
        xy[k] = marker[n].xy
        agganciati[k] = True
        usati.add(n)
    return agganciati


def riconosci_corpo(
    lettore: LettoreFrame,
    stimatore,
    indici: list[int],
    *,
    quarti: int = 0,
    semi: dict[int, np.ndarray] | None = None,
    indicazioni: dict[int, np.ndarray] | None = None,
    definizioni: list[DefinizioneMarker] | None = None,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> EsitoCorpo:
    """I punti del corpo in ogni frame di `indici`, seguendo un atleta solo. I frame si guardano in
    ordine crescente; dati in ordine decrescente, all'indietro.

    `stimatore`: trova le persone (`persone`) e i punti (`punti`) in un'immagine RGB, come
    `tva_vision.StimatorePosa`. `quarti`: la rotazione con cui il video si guarda, perché la rete vuole
    le persone in piedi. `definizioni`: i marker a cui agganciare i punti, se ci sono.

    Chi è l'atleta:
    - `indicazioni`: per frame, il riquadro (nel frame codificato) in cui il coach ha indicato l'atleta.
      Vale più di tutto: da lì si segue chi sta nel riquadro;
    - altrimenti, la prima volta, lo si cerca fra le persone del fotogramma. `semi`: per frame, i punti
      già segnati dal coach, che dicono chi è. Senza, se le persone di taglia confrontabile sono più
      di una ci si ferma a chiedere (`da_scegliere`); se è una, o le altre sono piccole, la più grande;
    - trovato, lo si segue da un frame all'altro. Se si perde lo si riprova dove dovrebbe essere, poi
      fra le persone lì vicino: mai su un'altra figura. I frame in cui manca restano vuoti (`persi`).
    """
    esito = EsitoCorpo(modello=stimatore.nome)
    semi, indicazioni = semi or {}, indicazioni or {}
    ordine = list(indici) if len(indici) > 1 and indici[1] < indici[0] else sorted(indici)
    riquadro, da_cercare = None, 0
    ultimi: list[tuple[int, np.ndarray]] = []
    """Gli ultimi riquadri buoni dell'atleta (o quello indicato dal coach): dicono dov'è e come si muove."""
    perso_da = 0
    for indice, immagine in frame_in_ordine(lettore, ordine, annulla, "rgb24"):
        altezza, larghezza = immagine.shape[:2]
        # np.rot90 ruota in senso antiorario, come si vede a schermo.
        dritta = np.ascontiguousarray(np.rot90(immagine, k=quarti)) if quarti else immagine
        if indice in indicazioni:
            riquadro = _riquadro_a_schermo(indicazioni[indice], larghezza, altezza, quarti)
            ultimi, perso_da, da_cercare = [(indice, riquadro)], 0, 0
        elif riquadro is None and not ultimi:  # mai visto: lo si cerca fra le persone del fotogramma
            if da_cercare == 0:
                persone = stimatore.persone(dritta)
                suoi = semi.get(indice)
                if suoi is not None:
                    suoi = _a_schermo(np.asarray(suoi, float), larghezza, altezza, quarti)
                if da_chiedere(persone, suoi):
                    esito.da_scegliere = indice
                    esito.persone = _riquadri_in_codificato(persone, larghezza, altezza, quarti)
                    esito.motivo_fine = "da scegliere"
                    return esito
                riquadro = scegli_persona(persone, suoi)
            da_cercare = (da_cercare + 1) % CERCA_OGNI if riquadro is None else 0
        elif riquadro is None:  # perso: prima dove dovrebbe essere, poi fra le persone lì vicino
            previsto = riquadro_previsto(ultimi, indice)
            if perso_da <= RIPROVA_FRAME:
                riquadro = previsto
            else:
                if da_cercare == 0:
                    riquadro = persona_vicina(stimatore.persone(dritta), previsto)
                da_cercare = (da_cercare + 1) % CERCA_OGNI if riquadro is None else 0
        esito.visti.append(indice)
        if riquadro is not None:
            uv, fiducia = stimatore.punti(dritta, riquadro)
            prossimo = riquadro_dei_punti(uv, fiducia)
            if prossimo is not None:  # altrimenti l'atleta è perso: il frame resta senza punti
                xy = _in_codificato(uv, larghezza, altezza, quarti)
                taglia = float(max(prossimo[2] - prossimo[0], prossimo[3] - prossimo[1]))
                agganciati = np.zeros(len(xy), dtype=bool)
                if definizioni:
                    marker = rileva(immagine, definizioni)
                    agganciati = _aggancia_ai_marker(xy, fiducia, marker, AGGANCIO_AL_MARKER * taglia)
                esito.indici.append(indice)
                esito.xy.append(xy)
                esito.fiducia.append(fiducia)
                esito.taglia.append(taglia)
                esito.agganciati.append(agganciati)
                ultimi = [*ultimi[-(MEMORIA_MOTO - 1) :], (indice, prossimo)]
                perso_da = 0
            riquadro = prossimo
        if riquadro is None and ultimi:
            perso_da += 1
            esito.persi.append(indice)
        if avanzamento is not None:
            avanzamento(indice)
    esito.motivo_fine = "fermato" if annulla is not None and annulla() else "finito"
    return esito


def _unisci_esiti(avanti: EsitoCorpo, indietro: EsitoCorpo, comune: int) -> EsitoCorpo:
    """Un esito solo da quello in avanti e da quello all'indietro, con i frame in ordine: il frame di
    partenza, guardato due volte, vale una volta (quello in avanti)."""
    unito = EsitoCorpo(modello=avanti.modello, motivo_fine=indietro.motivo_fine)
    righe = [(i, n, avanti) for n, i in enumerate(avanti.indici)]
    righe += [(i, n, indietro) for n, i in enumerate(indietro.indici) if i != comune]
    for indice, n, esito in sorted(righe, key=lambda riga: riga[0]):
        unito.indici.append(indice)
        unito.xy.append(esito.xy[n])
        unito.fiducia.append(esito.fiducia[n])
        unito.taglia.append(esito.taglia[n])
        unito.agganciati.append(esito.agganciati[n])
    unito.visti = sorted({*avanti.visti, *indietro.visti})
    unito.persi = sorted({*avanti.persi, *(i for i in indietro.persi if i != comune)})
    return unito


def riconosci_nel_tratto(
    lettore: LettoreFrame,
    stimatore,
    indici: list[int],
    *,
    indicazioni: dict[int, np.ndarray] | None = None,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
    **opzioni,
) -> EsitoCorpo:
    """`riconosci_corpo` su tutto un tratto. Se in un frame del tratto il coach ha indicato l'atleta, si
    parte da lì (dalla prima indicazione): in avanti fino alla fine e poi all'indietro fino all'inizio.
    Così basta indicarlo in un fotogramma qualsiasi, dove si vede meglio. Senza indicazioni, dall'inizio.

    `avanzamento` riceve quanti frame sono fatti, non quale: all'indietro il frame non dice a che punto si è.
    """
    indici, fatti, da_saltare = sorted(indici), [0], [False]

    def avanza(_indice: int) -> None:
        if da_saltare[0]:  # il frame di partenza si guarda due volte e conta una
            da_saltare[0] = False
            return
        fatti[0] += 1
        if avanzamento is not None:
            avanzamento(fatti[0])

    comuni = dict(indicazioni=indicazioni, annulla=annulla, avanzamento=avanza, **opzioni)
    nel_tratto = set(indici)
    indicati = sorted(i for i in (indicazioni or {}) if i in nel_tratto)
    if not indicati:
        return riconosci_corpo(lettore, stimatore, indici, **comuni)
    primo = indicati[0]
    avanti = riconosci_corpo(lettore, stimatore, [i for i in indici if i >= primo], **comuni)
    prima = [i for i in indici if i <= primo][::-1]
    if len(prima) < 2 or avanti.motivo_fine != "finito":
        return avanti
    da_saltare[0] = True
    return _unisci_esiti(avanti, riconosci_corpo(lettore, stimatore, prima, **comuni), primo)


# --------------------------------------------------------------------------- la pagella della rete


@dataclass
class EsitoPagella:
    """Che cosa hanno trovato le reti nei fotogrammi di prova."""

    punti: dict[str, dict[int, dict[str, tuple[float, float, float]]]] = field(default_factory=dict)
    """Per rete, per fotogramma, i punti del vocabolario trovati: x, y nel frame codificato e voto. Un
    fotogramma in cui la rete non ha trovato l'atleta c'è, vuoto: conta come punti mancati."""
    fermato: bool = False


def reti_nei_fotogrammi(
    lettore: LettoreFrame,
    reti: Sequence[tuple[str, Callable[[], object], Sequence[int]]],
    *,
    quarti: int = 0,
    semi: dict[int, np.ndarray] | None = None,
    di_scorta: dict[int, np.ndarray] | None = None,
    annulla: Callable[[], bool] | None = None,
    avanzamento: Callable[[int], None] | None = None,
) -> EsitoPagella:
    """Ogni rete nei suoi fotogrammi di prova (`reti`: nome, come crearla la prima volta che serve, in quali
    fotogrammi farla girare). Ogni fotogramma si legge una volta sola.

    In ogni fotogramma l'atleta si cerca fra le persone una volta sola, per tutte le reti, con la prima
    rete dell'elenco (l'unica che deve saper trovare le persone): è quello che contiene i punti segnati
    dal coach (`semi`, per frame, nel frame codificato). Se non si trova nessuno, vale il riquadro di
    scorta del frame (`di_scorta`: x1, y1, x2, y2, dai punti che ci sono); senza, il frame resta vuoto. I
    punti con il voto sotto FIDUCIA_MINIMA non si tengono, come nel riconoscimento. `avanzamento` riceve
    quanti passi (un frame per una rete) sono fatti."""
    esito = EsitoPagella({nome: {} for nome, _, _ in reti})
    if not reti:
        return esito
    semi, di_scorta = semi or {}, di_scorta or {}
    dove = {nome: set(int(i) for i in indici) for nome, _, indici in reti}
    tutti = sorted(set().union(*dove.values()))
    pronte: dict[str, object] = {}

    def rete(nome: str, crea: Callable[[], object]):
        if nome not in pronte:
            pronte[nome] = crea()
        return pronte[nome]

    fatti = 0
    for indice, immagine in frame_in_ordine(lettore, tutti, annulla, "rgb24"):
        altezza, larghezza = immagine.shape[:2]
        dritta = np.ascontiguousarray(np.rot90(immagine, k=quarti)) if quarti else immagine
        suoi = semi.get(indice)
        if suoi is not None and len(suoi):
            suoi = _a_schermo(np.asarray(suoi, float), larghezza, altezza, quarti)
        riquadro = scegli_persona(rete(reti[0][0], reti[0][1]).persone(dritta), suoi)
        if riquadro is None and indice in di_scorta:
            riquadro = _riquadro_a_schermo(di_scorta[indice], larghezza, altezza, quarti)
        for nome, crea, _ in reti:
            if indice not in dove[nome]:
                continue
            if annulla is not None and annulla():
                esito.fermato = True
                return esito
            trovati: dict[str, tuple[float, float, float]] = {}
            if riquadro is not None:
                uv, fiducia = rete(nome, crea).punti(dritta, riquadro)
                xy = _in_codificato(uv, larghezza, altezza, quarti)
                trovati = {
                    punto: (float(xy[posto, 0]), float(xy[posto, 1]), float(fiducia[posto]))
                    for posto, punto in DA_HALPE26.items()
                    if fiducia[posto] >= FIDUCIA_MINIMA
                }
            esito.punti[nome][indice] = trovati
            fatti += 1
            if avanzamento is not None:
                avanzamento(fatti)
    esito.fermato = annulla is not None and annulla()
    return esito
