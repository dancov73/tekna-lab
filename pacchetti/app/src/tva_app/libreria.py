"""La libreria delle scene nel programma: prendere la scena di una prova e metterla in un'altra (decisione del
28/11/2026, `tekna-lab-tipi-di-analisi.md` §4.8: la scena si sceglie quando si apre il video, le scene si
tengono nella finestra «Libreria delle scene»).

Una scena (`tva_core.libreria_scene`) si scrive nella sessione così: per ogni camera, nell'ordine, i
riferimenti dei due piani diventano punti fissi con il loro clic (solo se il video è della stessa grandezza:
altrimenti restano i metri, da rimettere sul video), la ricetta della calibrazione, il profilo ottico, il
verso di corsa e le voci della ripresa; poi la pista, gli oggetti con i loro clic, la gara e lo zero. I
blocchi della prova restano quelli dell'atleta. La sessione ricorda da quale scena viene, per la seconda
camera aggiunta dopo e per la striscia «la camera si è mossa?».
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import date, datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.come_farla import copia, pianta_da_fare
from tva_app.controllo import ID_PUNTI_LIBERI, METODO_TAP, SCENA, Analisi
from tva_app.dall_alto import DisegnoDellaPianta
from tva_app.lingua import Dato
from tva_app.oggetti import messi
from tva_app.pianta import da_dove, pianta, pianta_da_dict, pianta_in_dict, riferimento_della_pianta
from tva_app.schermo import misura
from tva_core import (
    ErroreCalibrazione,
    Orientamento,
    Piano,
    Provenienza,
    RicettaCalibrazione,
    Riferimento,
    RiferimentoTraccia,
    TipoAnalisi,
    TracciaPunti,
    Valore,
    Verso,
    tipo_di_analisi,
)
from tva_core.libreria_scene import (
    OGGETTI_DELL_ATLETA,
    VOCI_DELLA_RIPRESA,
    CameraDellaScena,
    RiferimentoSalvato,
    ScenaDellaLibreria,
    oggetti_della_scena,
    oggetti_per_la_sessione,
)
from tva_core.oggetti import OggettoMesso, quale_ripetuto, uno_dei_ripetuti
from tva_core.pianta import DA_DOVE, NOMI_DELLE_FORME, Pista
from tva_io import leggi_per_la_scena, nuovo_id
from tva_io.scene import (
    elenca_la_libreria,
    leggi_dalla_libreria,
    salva_in_libreria,
    togli_dalla_libreria,
)

DALLA_LIBRERIA = "dalla_libreria"
"""La voce della scena della sessione che dice da quale scena della libreria viene: {"id", "nome"}. Presa da
un altro lavoro, ha anche «altro_lavoro» e nessun nome: quello del file può essere il nome di un atleta."""
PARTE_CAMERA, PARTE_PISTA, PARTE_OGGETTI = "camera", "pista", "oggetti"
PARTI = frozenset({PARTE_CAMERA, PARTE_PISTA, PARTE_OGGETTI})
"""Le parti di una scena che si possono prendere da sole: la camera con la calibrazione (e lo zero, che è
dove comincia la calibrazione), la pista con i segni a terra, gli oggetti con la gara."""
CODA_DELLE_SESSIONI = ".tva.json"


def _madre(id_video: str) -> RiferimentoTraccia:
    return RiferimentoTraccia(id_video, "video")


# --------------------------------------------------------------------------- dalla prova alla libreria


def scena_della_prova(analisi: Analisi, nome: str, id_scena: str, quando: str) -> ScenaDellaLibreria:
    """La scena della prova aperta, da mettere nella libreria con quel nome."""
    sessione, camere = analisi.sessione, analisi.video_della_sessione
    salvate = []
    for id_video in camere:
        madre = _madre(id_video)
        video = sessione.traccia(madre)
        piani = {}
        for piano in Piano:
            ricetta = sessione.calibrazioni.get((madre, piano))
            if ricetta is None:
                continue
            riferimenti = []
            for riferimento in ricetta.riferimenti:
                traccia = sessione.derivate.get(riferimento.traccia)
                punto = (
                    traccia.punto
                    if isinstance(traccia, TracciaPunti)
                    else riferimento.traccia.rsplit(":", 1)[-1]
                )
                clic = None
                if isinstance(traccia, TracciaPunti) and len(traccia):
                    clic = (float(traccia.xy[0][0]), float(traccia.xy[0][1]))
                riferimenti.append(
                    RiferimentoSalvato(
                        punto, tuple(map(float, riferimento.reale)), riferimento.controllo, clic
                    )
                )
            piani[piano] = tuple(riferimenti)
        orientamento = sessione.orientamenti.get(madre)
        salvate.append(
            CameraDellaScena(
                video.larghezza, video.altezza, int(video.rotazione_gradi),
                sessione.profili_ottici.get(id_video),
                None if orientamento is None else orientamento.verso.valore.value,
                0.0 if orientamento is None else float(orientamento.verticale_gradi.valore),
                {v: x for v, x in analisi.ripresa(id_video).items() if v in VOCI_DELLA_RIPRESA}, piani,
            )
        )  # fmt: skip
    scena = sessione.impostazioni.get(SCENA, {})
    anteprima = pianta_in_dict(pianta(analisi))
    anteprima["cose"] = [  # nella libreria non vanno i blocchi dell'atleta né le fotocellule della prova
        cosa for cosa in anteprima["cose"]
        if cosa["chiave"] not in OGGETTI_DELL_ATLETA and cosa["tipo"] != "fotocellula"
    ]  # fmt: skip
    zero = scena.get("zero_dalla_partenza_m")
    return ScenaDellaLibreria(
        id_scena, nome.strip(), analisi.tipo_analisi, quando, tuple(salvate), dict(scena.get("pista", {})),
        oggetti_della_scena(messi(analisi), camere), scena.get("gara") or None,
        float(zero) if isinstance(zero, int | float) else None, anteprima=anteprima,
        segni=tuple(dict(segno) for segno in scena.get("segni", []) if isinstance(segno, dict)),
    )  # fmt: skip


def scena_di_un_lavoro(percorso: Path) -> ScenaDellaLibreria:
    """La scena di una sessione salvata, senza aprirla: con il nome del file e quando è stato scritto. Non
    serve che il suo video ci sia ancora. ValueError o OSError se il file non si legge."""
    percorso = Path(percorso)
    sessione = leggi_per_la_scena(percorso)
    camere = [s.id for s in sessione.sorgenti.values()]
    if not camere:
        raise ValueError("la sessione non contiene video")
    quando = datetime.fromtimestamp(percorso.stat().st_mtime).isoformat(timespec="seconds")
    return scena_della_prova(Analisi(sessione, camere[0]), nome_del_lavoro(percorso), nuovo_id(), quando)


def nome_del_lavoro(percorso: Path) -> str:
    return Path(percorso).name.removesuffix(CODA_DELLE_SESSIONI)


def parti_della_scena(scena: ScenaDellaLibreria) -> frozenset[str]:
    """Le parti che la scena ha da dare. La pista c'è sempre: se il coach non l'ha cambiata è quella di
    partenza, e va presa lo stesso, perché la prova aperta può averne un'altra."""
    camera = any(c.piani or c.profilo is not None or c.verso is not None or c.ripresa for c in scena.camere)
    oggetti = bool(scena.oggetti or scena.gara)
    ci_sono = {PARTE_CAMERA: camera, PARTE_PISTA: True, PARTE_OGGETTI: oggetti}
    return frozenset(parte for parte, c_e in ci_sono.items() if c_e)


def scena_da_fare(analisi: Analisi, nome: str, id_scena: str, quando: str) -> ScenaDellaLibreria:
    """La ripresa preparata in «Come farla», da mettere nella libreria come scena da fare: la camera su cui si
    lavora, piazzata dove dice la copia, con i riferimenti in metri (le paline spostate) e senza nessun clic,
    perché la camera sarà un'altra; la pista, gli oggetti in metri e i segni della copia."""
    base = scena_della_prova(analisi, nome, id_scena, quando)
    da_fare = copia(analisi)
    camera = base.camere[analisi.video_della_sessione.index(analisi.id_video)]
    x0, verso, origine = riferimento_della_pianta(analisi)
    # Ogni palina della copia sa da quale palina della prova viene (la sua x della calibrazione).
    dove_vanno = {round(da, 2): x0 + verso * x for da, x in da_fare.paline}
    piani = {}
    for piano, riferimenti in camera.piani.items():
        nuovi = []
        for riferimento in riferimenti:
            x = riferimento.reale[0]
            if piano is Piano.MOTO:
                x = dove_vanno.get(round(x, 2), x)
            nuovi.append(replace(riferimento, reale=(round(x, 3), riferimento.reale[1]), clic=None))
        piani[piano] = tuple(nuovi)
    piazzata, prima = da_fare.camera, pianta(analisi).camera
    ottica = piazzata.ottica
    profilo = ottica.profilo if ottica is not None else None  # senza un'ottica, nessun profilo della prova
    larghezza, altezza = camera.larghezza, camera.altezza
    if profilo is not None and profilo.larghezza and profilo.altezza:
        larghezza, altezza = profilo.larghezza, profilo.altezza
    verso_di_corsa = camera.verso
    if prima is not None and verso_di_corsa is not None and (prima.z > 0) != (piazzata.z_m > 0):
        # dall'altra parte della pista si vede correre nell'altro verso
        verso_di_corsa = "sinistra" if verso_di_corsa == "destra" else "destra"
    # Della ripresa restano distanza e altezza della camera da piazzare: l'allineamento era della prova.
    ripresa = {"distanza_m": round(abs(piazzata.z_m), 2), "altezza_m": round(piazzata.alta_m, 2)}
    dove = {
        "avanti_m": piazzata.x_m, "girata_gradi": piazzata.girata_gradi, "da": da_dove(origine),
        "preparata": "da una prova",
    }  # fmt: skip
    altezze: dict[float, set[float]] = {}
    for riferimento in camera.piani.get(Piano.MOTO, ()):
        altezze.setdefault(round(riferimento.reale[0], 2), set()).add(round(riferimento.reale[1], 3))
    paline = tuple((round(x, 3), tuple(sorted(altezze.get(round(da, 2), ())))) for da, x in da_fare.paline)
    nuova = replace(
        camera, larghezza=larghezza, altezza=altezza, profilo=profilo, verso=verso_di_corsa, ripresa=ripresa,
        piani=piani, piazzata=dove, paline_da_fare=paline,
    )  # fmt: skip
    anteprima = pianta_in_dict(replace(pianta_da_fare(analisi), camera_prima=None))
    anteprima["cose"] = [
        cosa for cosa in anteprima["cose"]
        if cosa["chiave"] not in OGGETTI_DELL_ATLETA and cosa["tipo"] != "fotocellula"
    ]  # fmt: skip
    return replace(
        base, camere=(nuova,), pista=da_fare.pista.in_dict(),
        oggetti={chiave: replace(messo, posti={}) for chiave, messo in base.oggetti.items()},
        segni=tuple(segno.in_dict() for segno in da_fare.segni), anteprima=anteprima,
    )  # fmt: skip


# --------------------------------------------------------------------------- dalla libreria alla prova


def usa_la_scena(
    analisi: Analisi,
    scena: ScenaDellaLibreria,
    solo: int | None = None,
    parti: frozenset[str] = PARTI,
    altro_lavoro: bool = False,
) -> list[str]:
    """Scrive la scena nella prova aperta: tutte le camere che ci sono, nell'ordine, o solo la camera numero
    `solo` (una camera aggiunta dopo). Con `parti` solo alcune cose: senza la camera i clic degli oggetti
    non valgono, e di loro restano i metri. `altro_lavoro`: la scena viene da un'altra sessione, il cui nome
    non si scrive qui. Restituisce quello che non si è potuto fare, da dire al coach."""
    camere = analisi.video_della_sessione
    quante = min(len(camere), len(scena.camere)) if PARTE_CAMERA in parti else 0
    numeri = range(quante) if solo is None else [solo] if solo < quante else []
    avvisi, con_i_clic = [], [False] * len(camere)
    detto = "dalla scena di un altro lavoro" if altro_lavoro else f"dalla scena «{scena.nome}»"
    for numero in numeri:
        id_video, salvata = camere[numero], scena.camere[numero]
        con_i_clic[numero], suoi = _metti_la_camera(analisi, id_video, numero, salvata, detto)
        avvisi += suoi
    if solo is None and PARTE_CAMERA in parti and len(scena.camere) > len(camere):
        dopo = (
            "per le altre aggiungi i loro video, nello stesso ordine, e carica di nuovo la scena"
            if altro_lavoro
            else "le altre si mettono quando aggiungi i loro video, nello stesso ordine"
        )
        avvisi.append(f"la scena ha {len(scena.camere)} camere, la prova {len(camere)}: {dopo}")
    if PARTE_OGGETTI in parti and PARTE_CAMERA not in parti:
        tipo = tipo_di_analisi(scena.tipo)
        senza = [
            nome_dell_oggetto(tipo, chiave)
            for chiave, messo in scena.oggetti.items()
            if messo.posti and replace(messo, posti={}).vuoto
        ]
        if senza:
            avvisi.append(f"senza la camera della scena, da mettere sul video: {', '.join(senza)}")
    _metti_gli_oggetti(analisi, scena, camere, con_i_clic, solo, parti, altro_lavoro)
    analisi.modificata = True  # calibrazioni, profili e ripresa cambiano i metri: si rifà tutto
    return avvisi


def nome_dell_oggetto(tipo: TipoAnalisi | None, chiave: str) -> str:
    """Come si chiama un oggetto della scena, dalla sua chiave: «linea di partenza», «ostacolo 2»."""
    if tipo is None:
        return chiave
    fisso = tipo.oggetto(chiave)
    if fisso is not None:
        return fisso.nome
    quale = quale_ripetuto(tipo.ripetuto, chiave)
    return chiave if quale is None else uno_dei_ripetuti(tipo.ripetuto, quale).nome


def _metti_la_camera(
    analisi: Analisi, id_video: str, numero: int, salvata: CameraDellaScena, detto: str
) -> tuple[bool, list[str]]:
    sessione, madre = analisi.sessione, _madre(id_video)
    video = sessione.traccia(madre)
    stessa = salvata.stessa_ripresa(video.larghezza, video.altezza, int(video.rotazione_gradi))
    avvisi = []
    senza_clic = not any(r.clic is not None for riferimenti in salvata.piani.values() for r in riferimenti)
    if not stessa and not senza_clic:  # senza clic (una scena da fare) non c'è niente da tenere
        avvisi.append(
            f"camera {numero + 1}: il video è di un'altra grandezza ({video.larghezza}×{video.altezza}, "
            f"la scena {salvata.larghezza}×{salvata.altezza}): i riferimenti sono da rimettere sul video"
        )
    metodo = f"{METODO_TAP} · {detto}"
    for piano, riferimenti in salvata.piani.items():
        nuovi = []
        for riferimento in riferimenti:
            if riferimento.nome not in analisi.vocabolario_liberi.fissi:
                if riferimento.nome in analisi.tutti_i_punti:
                    avvisi.append(
                        f"«{riferimento.nome}» è già un punto che si muove: quel riferimento non si mette"
                    )
                    continue
                analisi.aggiungi_punto_libero(
                    riferimento.nome, fisso=True, descrizione="riferimento della scena"
                )
            nome_traccia = f"{id_video}:{ID_PUNTI_LIBERI}:{riferimento.nome}"
            if stessa and riferimento.clic is not None:
                traccia = TracciaPunti.vuota(
                    nome_traccia, madre, ID_PUNTI_LIBERI, riferimento.nome, fisso=True
                )
                sessione.imposta_derivata(
                    traccia.con_campione(
                        int(video.pts[0]), *riferimento.clic, Provenienza.MISURATO_MANUALE, metodo
                    )
                )
            elif (vecchia := sessione.derivate.get(nome_traccia)) is not None and len(vecchia):
                # un clic di prima, su un video diverso, non vale: il riferimento si rimette
                sessione.imposta_derivata(replace(vecchia, pts=vecchia.pts[:0], xy=vecchia.xy[:0],
                                                  provenienze=(), metodi=()))  # fmt: skip
            nuovi.append(Riferimento(nome_traccia, riferimento.reale, riferimento.controllo))
        sessione.imposta_calibrazione(RicettaCalibrazione(madre, piano, tuple(nuovi)))
    if salvata.profilo is not None:
        if salvata.profilo.vale_per(video.larghezza, video.altezza):
            sessione.imposta_profilo_ottico(id_video, salvata.profilo)
        else:
            avvisi.append(f"camera {numero + 1}: il profilo ottico della scena è di un'altra risoluzione")
    if salvata.verso is not None:
        sessione.imposta_orientamento(
            madre,
            Orientamento(Valore(Verso(salvata.verso), Provenienza.DICHIARATO, detto),
                         Valore(salvata.verticale_gradi, Provenienza.DICHIARATO, detto)),
        )  # fmt: skip
    ripresa = {
        v: x for v, x in analisi.ripresa(id_video).items() if v not in VOCI_DELLA_RIPRESA
    }  # la nota resta
    ripresa.update(salvata.ripresa)
    tutte = {**sessione.impostazioni.get("ripresa", {}), id_video: ripresa}
    sessione.impostazioni["ripresa"] = {camera: voci for camera, voci in tutte.items() if voci}
    if not sessione.impostazioni["ripresa"]:
        del sessione.impostazioni["ripresa"]
    return stessa, avvisi


def _metti_gli_oggetti(
    analisi: Analisi,
    scena: ScenaDellaLibreria,
    camere: list[str],
    con_i_clic: list[bool],
    solo: int | None,
    parti: frozenset[str] = PARTI,
    altro_lavoro: bool = False,
) -> None:
    impostazioni = analisi.sessione.impostazioni
    adesso = dict(impostazioni.get(SCENA, {}))
    prima = messi(analisi)
    dalla_scena = oggetti_per_la_sessione(scena.oggetti, camere, con_i_clic)
    if solo is None and PARTE_OGGETTI not in parti:
        oggetti = prima
    elif solo is None:  # valgono gli oggetti della scena, i blocchi restano quelli della prova
        oggetti = {k: m for k, m in prima.items() if k in OGGETTI_DELL_ATLETA} | dalla_scena
        coperte = set(camere[: len(scena.camere)]) if PARTE_CAMERA in parti else set()
        for chiave, messo in prima.items():  # i clic sulle camere che la scena non ha restano
            altri = {c: xy for c, xy in messo.posti.items() if c not in coperte}
            if chiave in OGGETTI_DELL_ATLETA or not altri:
                continue
            nuovo = oggetti.get(chiave, OggettoMesso())
            oggetti[chiave] = replace(nuovo, posti={**altri, **nuovo.posti})
    else:  # una camera aggiunta dopo: ai suoi oggetti si aggiungono i clic di quella camera
        oggetti = dict(prima)
        for chiave, messo in dalla_scena.items():
            vecchio = oggetti.get(chiave)
            oggetti[chiave] = (
                messo if vecchio is None else replace(vecchio, posti={**vecchio.posti, **messo.posti})
            )
    if solo is None:
        for parte, voce, valore in (
            (PARTE_PISTA, "pista", dict(scena.pista)),
            (PARTE_PISTA, "segni", [dict(s) for s in scena.segni]),
            (PARTE_OGGETTI, "gara", scena.gara),
            (PARTE_CAMERA, "zero_dalla_partenza_m", scena.zero_dalla_partenza_m),
        ):
            if parte not in parti:
                continue
            if valore in (None, {}, []):
                adesso.pop(voce, None)
            else:
                adesso[voce] = valore
        if PARTE_CAMERA in parti:  # da qui si controlla se la camera è rimasta ferma
            adesso[DALLA_LIBRERIA] = {"id": scena.id, "nome": "" if altro_lavoro else scena.nome}
            if altro_lavoro:
                adesso[DALLA_LIBRERIA]["altro_lavoro"] = True
            elif scena.da_fare:  # preparata senza video: con i clic di questa prova si potrà completare
                adesso[DALLA_LIBRERIA]["da_fare"] = True
    detti = {chiave: messo.in_dict() for chiave, messo in oggetti.items() if not messo.vuoto}
    if detti:
        adesso["oggetti"] = detti
    else:
        adesso.pop("oggetti", None)
    if adesso:
        impostazioni[SCENA] = adesso
    else:
        impostazioni.pop(SCENA, None)


def togli_i_clic_della_camera(analisi: Analisi) -> list[str]:
    """«Ricalibra»: la camera si è mossa, quindi i clic di questa camera non valgono più. Si tolgono quelli
    dei riferimenti dei due piani (i metri restano) e quelli degli oggetti della scena (le distanze scritte
    restano); i blocchi, che sono dell'atleta, no. Restituisce i nomi degli oggetti da rimettere sul
    video."""
    for piano in Piano:
        for nome, *_ in analisi.righe_calibrazione(piano):
            analisi.cancella(nome)
    impostazioni = analisi.sessione.impostazioni
    scena = dict(impostazioni.get(SCENA, {}))
    oggetti, tolti = messi(analisi), []
    for chiave, messo in list(oggetti.items()):
        if chiave in OGGETTI_DELL_ATLETA or analisi.id_video not in messo.posti:
            continue
        posti = {c: xy for c, xy in messo.posti.items() if c != analisi.id_video}
        oggetti[chiave] = replace(messo, posti=posti)
        tolti.append(chiave)
    if tolti:
        scena["oggetti"] = {k: m.in_dict() for k, m in oggetti.items() if not m.vuoto}
        if not scena["oggetti"]:
            del scena["oggetti"]
        impostazioni[SCENA] = scena
        analisi._cambiata()
    return tolti


def scena_usata(analisi: Analisi) -> tuple[str, str] | None:
    """(id, nome) della scena della libreria da cui viene la prova, se viene da una."""
    voce = analisi.sessione.impostazioni.get(SCENA, {}).get(DALLA_LIBRERIA)
    if isinstance(voce, dict) and voce.get("id"):
        return str(voce["id"]), str(voce.get("nome", ""))
    return None


def qualche_camera_calibrata(analisi: Analisi) -> bool:
    """Il piano della corsa è calibrato in almeno una camera (non solo scritto in metri, da mettere)."""
    for id_video in analisi.video_della_sessione:
        with suppress(ErroreCalibrazione):
            if analisi.sessione.calibrazione(_madre(id_video), Piano.MOTO) is not None:
                return True
    return False


def segna_la_scena(analisi: Analisi, scena: ScenaDellaLibreria) -> None:
    """La prova da adesso è di quella scena della libreria (appena salvata da lei)."""
    impostazioni = analisi.sessione.impostazioni
    impostazioni[SCENA] = {
        **impostazioni.get(SCENA, {}),
        DALLA_LIBRERIA: {"id": scena.id, "nome": scena.nome},
    }
    analisi._cambiata()


def scena_di_un_altro_lavoro(analisi: Analisi) -> bool:
    """La scena della prova è stata presa da un'altra sessione, non dalla libreria."""
    voce = analisi.sessione.impostazioni.get(SCENA, {}).get(DALLA_LIBRERIA)
    return isinstance(voce, dict) and bool(voce.get("altro_lavoro"))


def scena_usata_da_fare(analisi: Analisi) -> bool:
    """La prova viene da una scena da fare (preparata senza video): non c'è niente da verificare sul video, e
    calibrata la prova la scena si può completare con i suoi clic."""
    voce = analisi.sessione.impostazioni.get(SCENA, {}).get(DALLA_LIBRERIA)
    return isinstance(voce, dict) and bool(voce.get("da_fare"))


def scena_completata(analisi: Analisi, vecchia: ScenaDellaLibreria, quando: str) -> ScenaDellaLibreria:
    """La scena da fare con i clic della prova: la scena della prova, con lo stesso nome e lo stesso posto
    nella libreria, quante volte è stata usata e, per ogni camera, dove andava piazzata."""
    nuova = scena_della_prova(analisi, vecchia.nome, vecchia.id, quando)
    camere = tuple(
        replace(camera, piazzata=vecchia.camere[n].piazzata, paline_da_fare=vecchia.camere[n].paline_da_fare)
        if n < len(vecchia.camere) else camera
        for n, camera in enumerate(nuova.camere)
    )  # fmt: skip
    return replace(
        nuova, camere=camere, usata=vecchia.usata, usata_il=vecchia.usata_il,
        campi_sconosciuti=vecchia.campi_sconosciuti,
    )  # fmt: skip


# --------------------------------------------------------------------------- la striscia sul video


class BarraDaCompletare(QFrame):
    """In alto a sinistra sul video, quando la prova che viene da una scena da fare ha il piano della corsa
    calibrato: aggiornare la scena con i clic di questa prova? Così per i ragazzi dopo si parte calibrati."""

    def __init__(self, genitore: QWidget):
        super().__init__(genitore)
        self.al_aggiorna: Callable[[], None] | None = None
        self.al_no: Callable[[], None] | None = None
        self.setObjectName("barra_da_completare")
        self.setStyleSheet(
            "QFrame#barra_da_completare { background: rgba(23,23,23,0.92); border: 1px solid #FF9900;"
            " border-radius: 10px; } QFrame#barra_da_completare QLabel { background: transparent; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        riga = QHBoxLayout(self)
        riga.setContentsMargins(12, 8, 10, 8)
        riga.setSpacing(10)
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setMinimumWidth(320)
        riga.addWidget(self.testo, 1)
        self.aggiorna = QPushButton("Aggiorna la scena")
        self.aggiorna.setProperty("tipo", "primario")
        self.aggiorna.clicked.connect(lambda: self.al_aggiorna and self.al_aggiorna())
        self.no = QPushButton("No")
        self.no.clicked.connect(lambda: self.al_no and self.al_no())
        for pulsante in (self.aggiorna, self.no):
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            riga.addWidget(pulsante)
        self.hide()

    def mostra(self, nome: str) -> None:
        self.testo.setText(
            f"<b>La scena «{escape(nome)}» era da fare</b> · aggiornarla con i clic di questa prova?<br>"
            "<small>Per i ragazzi dopo si parte già calibrati, se la camera resta dov'è.</small>"
        )
        self.show()
        self.sistema()
        self.raise_()

    def sistema(self) -> None:
        genitore = self.parentWidget()
        if genitore is None:
            return
        self.setMaximumWidth(max(genitore.width() - 24, 200))
        self.adjustSize()
        self.move(12, 10)


class BarraScena(QFrame):
    """In alto a sinistra sul video, dopo aver usato una scena della libreria: la camera si è mossa? La
    griglia di verifica è accesa; «Va bene» la lascia com'era, «Ricalibra» toglie i clic e porta ai
    riferimenti."""

    def __init__(self, genitore: QWidget):
        super().__init__(genitore)
        self.al_va_bene: Callable[[], None] | None = None
        self.al_ricalibra: Callable[[], None] | None = None
        self.setObjectName("barra_scena")
        self.setStyleSheet(
            "QFrame#barra_scena { background: rgba(23,23,23,0.92); border: 1px solid #FF9900;"
            " border-radius: 10px; } QFrame#barra_scena QLabel { background: transparent; }"
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        riga = QHBoxLayout(self)
        riga.setContentsMargins(12, 8, 10, 8)
        riga.setSpacing(10)
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setMinimumWidth(320)
        riga.addWidget(self.testo, 1)
        self.va_bene = QPushButton("Va bene")
        self.va_bene.setProperty("tipo", "primario")
        self.va_bene.clicked.connect(lambda: self.al_va_bene and self.al_va_bene())
        self.ricalibra = QPushButton("Ricalibra")
        self.ricalibra.setToolTip("Toglie i clic dei riferimenti di questa camera: si rimettono sul video")
        self.ricalibra.clicked.connect(lambda: self.al_ricalibra and self.al_ricalibra())
        for pulsante in (self.va_bene, self.ricalibra):
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            riga.addWidget(pulsante)
        self.hide()

    def mostra(self, nome: str, altro_lavoro: bool = False) -> None:
        da_dove = "da un altro lavoro" if altro_lavoro else "dalla libreria"
        self.testo.setText(
            f"<b>Scena «{escape(nome)}» {da_dove}</b> · la camera si è mossa?<br>"
            "<small>La griglia deve cadere sulle righe della pista e sulle paline.</small>"
        )
        self.show()
        self.sistema()
        self.raise_()

    def sistema(self) -> None:
        genitore = self.parentWidget()
        if genitore is None:
            return
        self.setMaximumWidth(max(genitore.width() - 24, 200))
        self.adjustSize()
        self.move(12, 10)


# --------------------------------------------------------------------------- salvare la scena della prova


def chiedi_il_nome(genitore: QWidget, titolo: str, proposta: str = "") -> str | None:
    nome, va = QInputDialog.getText(
        genitore, titolo, "Il nome della scena: la prova e il posto, senza nomi di atleti.", text=proposta
    )
    nome = nome.strip()
    return nome if va and nome else None


def salva_la_scena(genitore: QWidget, analisi: Analisi, cartella: Path | None) -> ScenaDellaLibreria | None:
    """Mette nella libreria la scena della prova aperta: chiede il nome o, se la prova viene da una scena che
    è ancora lì, se aggiornare quella. Restituisce la scena salvata; None se non si è salvato niente."""
    if analisi.calibrazione(Piano.MOTO) is None:
        QMessageBox.information(
            genitore, "Salva la scena", "Prima calibra il piano della corsa: la scena serve a non rifarlo."
        )
        return None
    vecchia = _da_aggiornare(analisi, cartella)
    if vecchia is not None:
        scelta = _aggiorna_o_nuova(genitore, vecchia.nome)
        if scelta is None:
            return None
        vecchia = vecchia if scelta == "aggiorna" else None
    try:
        if vecchia is not None:
            scena = scena_completata(analisi, vecchia, _adesso())
        else:
            nome = chiedi_il_nome(genitore, "Salva la scena")
            if nome is None:
                return None
            scena = scena_della_prova(analisi, nome, nuovo_id(), _adesso())
        salva_in_libreria(scena, cartella)
    except OSError as errore:
        QMessageBox.warning(genitore, "Salva la scena", f"La scena non si è salvata: {errore}")
        return None
    return scena


def _da_aggiornare(analisi: Analisi, cartella: Path | None) -> ScenaDellaLibreria | None:
    """La scena della libreria da cui viene la prova, se si può riscrivere con questa senza perderne le
    camere: una prova con una camera sola non aggiorna una scena che ne ha due."""
    usata = scena_usata(analisi)
    if usata is None or scena_di_un_altro_lavoro(analisi):
        return None
    try:
        scena = leggi_dalla_libreria(usata[0], cartella)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None
    stessa = scena.tipo == analisi.tipo_analisi and len(scena.camere) <= len(analisi.video_della_sessione)
    return scena if stessa else None


def _aggiorna_o_nuova(genitore: QWidget, nome: str) -> str | None:
    """«aggiorna», «nuova», o None se si lascia stare."""
    scatola = QMessageBox(
        QMessageBox.Icon.Question, "Salva la scena",
        f"Questa prova viene dalla scena «{nome}». Vuoi aggiornarla con la calibrazione e gli oggetti di "
        "adesso, o salvarne una nuova?\n\nLe prove già fatte con quella scena restano come sono.",
        parent=genitore,
    )  # fmt: skip
    aggiorna = scatola.addButton("Aggiorna la scena", QMessageBox.ButtonRole.AcceptRole)
    nuova = scatola.addButton("Scena nuova…", QMessageBox.ButtonRole.ActionRole)
    scatola.addButton(QMessageBox.StandardButton.Cancel)
    scatola.setDefaultButton(nuova)
    scatola.exec()
    premuto = scatola.clickedButton()
    return "aggiorna" if premuto is aggiorna else "nuova" if premuto is nuova else None


# --------------------------------------------------------------------------- la finestra della libreria


class DialogoLibreriaScene(QDialog):
    """Le scene della libreria: si guardano con la loro pianta, si rinominano, si duplicano, si eliminano; si
    salva qui la scena della prova aperta, e «Usa per questa prova» la mette nella sessione."""

    def __init__(
        self,
        cartella: Path | None,
        analisi: Analisi | None,
        genitore: QWidget | None = None,
        prepara: Callable[[ScenaDellaLibreria | None], ScenaDellaLibreria | None] | None = None,
    ):
        super().__init__(genitore)
        self.cartella, self.analisi = cartella, analisi
        self.prepara = prepara
        """«Prepara la ripresa» (`tva_app.prepara`): None per una scena nuova, o la scena da fare da
        riaprire; restituisce la scena salvata."""
        self.usata: tuple[str, list[str]] | None = None
        """(nome, avvisi) della scena messa nella prova, se se n'è usata una."""
        self.setWindowTitle("Libreria delle scene")
        misura(self, 980, 600)
        colonna = QVBoxLayout(self)
        spiegazione = QLabel(
            "Una scena tiene quello che resta uguale fra un atleta e l'altro: la pista, gli oggetti, e per "
            "ogni camera il profilo ottico, la ripresa e la calibrazione con i suoi clic. Nei nomi niente "
            "nomi di atleti: la prova e il posto."
        )
        spiegazione.setWordWrap(True)
        spiegazione.setProperty("ruolo", "tenue")
        colonna.addWidget(spiegazione)
        centro = QHBoxLayout()
        self.elenco = QListWidget()
        self.elenco.setMinimumWidth(320)
        self.elenco.currentRowChanged.connect(self._scelta)
        centro.addWidget(self.elenco, 1)
        destra = QVBoxLayout()
        self.titolo = QLabel()
        self.titolo.setProperty("ruolo", "titolo")
        destra.addWidget(self.titolo)
        self.disegno = DisegnoDellaPianta()
        destra.addWidget(self.disegno, 1)
        self.dettagli = QLabel()
        self.dettagli.setWordWrap(True)
        self.dettagli.setAlignment(Qt.AlignmentFlag.AlignTop)
        destra.addWidget(self.dettagli)
        centro.addLayout(destra, 2)
        colonna.addLayout(centro, 1)

        pulsanti = QHBoxLayout()
        self.usa = QPushButton("Usa per questa prova")
        self.usa.setProperty("tipo", "primario")
        self.usa.clicked.connect(self._usa)
        self.rinomina = QPushButton("Rinomina…")
        self.rinomina.clicked.connect(self._rinomina)
        self.duplica = QPushButton("Duplica")
        self.duplica.clicked.connect(self._duplica)
        self.elimina = QPushButton("Elimina…")
        self.elimina.clicked.connect(self._elimina)
        for pulsante in (self.usa, self.rinomina, self.duplica):
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsanti.addWidget(pulsante)
        pulsanti.addStretch(1)
        self.elimina.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        pulsanti.addWidget(self.elimina)
        colonna.addLayout(pulsanti)
        sotto = QHBoxLayout()
        self.nuova = QPushButton("+ Prepara una scena nuova…")
        self.nuova.setToolTip(
            "Senza video: la pista, la camera da piazzare, le paline e i segni, sulla pianta"
        )
        self.nuova.clicked.connect(lambda: self._prepara(None))
        self.modifica = QPushButton("Modifica…")
        self.modifica.setToolTip("Riapre una scena da fare per cambiarla")
        self.modifica.clicked.connect(lambda: self._prepara(self.scena_scelta()))
        for pulsante in (self.nuova, self.modifica):
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setVisible(prepara is not None)
            sotto.addWidget(pulsante)
        self.salva = QPushButton("Salva la scena di questa prova…")
        self.salva.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.salva.clicked.connect(self._salva)
        self.salva.setEnabled(analisi is not None)
        sotto.addWidget(self.salva)
        sotto.addStretch(1)
        chiudi = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        chiudi.rejected.connect(self.reject)
        sotto.addWidget(chiudi)
        colonna.addLayout(sotto)
        self._scene: list[ScenaDellaLibreria] = []
        self._riempi()

    # ---- l'elenco

    def _riempi(self, scegli: str | None = None) -> None:
        self._scene = elenca_la_libreria(self.cartella)
        self.elenco.blockSignals(True)
        self.elenco.clear()
        for scena in self._scene:
            voce = QListWidgetItem(f"{scena.nome}\n{riga_della_scena(scena)}")
            voce.setData(Qt.ItemDataRole.UserRole, scena.id)
            self.elenco.addItem(voce)
        self.elenco.blockSignals(False)
        posto = next((n for n, s in enumerate(self._scene) if s.id == scegli), 0 if self._scene else -1)
        self.elenco.setCurrentRow(posto)
        self._scelta(posto)

    def scena_scelta(self) -> ScenaDellaLibreria | None:
        riga = self.elenco.currentRow()
        return self._scene[riga] if 0 <= riga < len(self._scene) else None

    def _scelta(self, _riga: int) -> None:
        scena = self.scena_scelta()
        for pulsante in (self.rinomina, self.duplica, self.elimina):
            pulsante.setEnabled(scena is not None)
        # solo finché è da fare: completata con i clic, risalvarla da qui li toglierebbe
        self.modifica.setEnabled(scena is not None and scena.preparata_senza_video and scena.da_fare)
        if scena is None:
            self.titolo.setText("La libreria è vuota")
            self.dettagli.setText(
                "Con una prova aperta e calibrata, «Salva la scena di questa prova…» la mette qui."
            )
            self.disegno.mostra(None)
            self.usa.setEnabled(False)
            return
        self.titolo.setText(Dato(scena.nome))
        self.disegno.mostra(pianta_da_dict(scena.anteprima))
        self.dettagli.setText(dettagli_della_scena(scena))
        stesso_tipo = self.analisi is not None and self.analisi.tipo_analisi == scena.tipo
        self.usa.setEnabled(stesso_tipo)
        self.usa.setToolTip(
            "" if stesso_tipo else "Serve una prova aperta dello stesso tipo di analisi della scena"
        )

    # ---- quello che si fa

    def _salva(self) -> None:
        if self.analisi is None:
            return
        scena = salva_la_scena(self, self.analisi, self.cartella)
        if scena is not None:
            self._riempi(scegli=scena.id)

    def _prepara(self, scena: ScenaDellaLibreria | None) -> None:
        if self.prepara is None:
            return
        salvata = self.prepara(scena)
        if salvata is not None:
            self._riempi(scegli=salvata.id)

    def _usa(self) -> None:
        scena = self.scena_scelta()
        if scena is None or self.analisi is None:
            return
        avvisi = usa_la_scena(self.analisi, scena)
        with suppress(OSError):
            salva_in_libreria(scena.usata_adesso(_adesso()), self.cartella)
        self.usata = (scena.nome, avvisi)
        self.accept()

    def _rinomina(self) -> None:
        scena = self.scena_scelta()
        if scena is None:
            return
        nome = chiedi_il_nome(self, "Rinomina la scena", scena.nome)
        if nome is not None and nome != scena.nome:
            salva_in_libreria(replace(scena, nome=nome), self.cartella)
            self._riempi(scegli=scena.id)

    def _duplica(self) -> None:
        scena = self.scena_scelta()
        if scena is None:
            return
        copia = replace(
            scena, id=nuovo_id(), nome=f"{scena.nome} (copia)", salvata=_adesso(), usata=0, usata_il=None
        )
        salva_in_libreria(copia, self.cartella)
        self._riempi(scegli=copia.id)

    def _elimina(self) -> None:
        scena = self.scena_scelta()
        if scena is None:
            return
        risposta = QMessageBox.question(
            self, "Elimina la scena",
            f"Eliminare la scena «{scena.nome}» dalla libreria? Non si recupera.\n"
            "Le sessioni che l'hanno usata restano come sono.",
        )  # fmt: skip
        if risposta == QMessageBox.StandardButton.Yes:
            togli_dalla_libreria(scena.id, self.cartella)
            self._riempi()


def _adesso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def detto_il_giorno(quando: str, oggi: date | None = None) -> str:
    """«oggi», «ieri», o la data."""
    try:
        giorno = datetime.fromisoformat(quando).date()
    except ValueError:
        return ""
    passati = ((oggi or date.today()) - giorno).days
    return {0: "oggi", 1: "ieri"}.get(passati, f"{giorno.day}/{giorno.month}/{giorno.year}")


def riga_della_scena(scena: ScenaDellaLibreria) -> str:
    tipo = tipo_di_analisi(scena.tipo)
    parti = [tipo.nome if tipo is not None else scena.tipo]
    parti.append("1 camera" if len(scena.camere) == 1 else f"{len(scena.camere)} camere")
    if scena.con_i_clic:
        parti.append("✓ calibrazione con i clic")
    elif scena.da_fare:
        parti.append("da fare")
    return " · ".join(parti)


def dettagli_della_scena(scena: ScenaDellaLibreria) -> str:
    righe = [escape(riga_della_scena(scena))]
    pista_ = Pista.da_dict(scena.pista)
    righe.append(f"Pista: {escape(NOMI_DELLE_FORME[pista_.forma].split(' · ')[0].lower())}"
                 + ("" if pista_.senza_corsie else f", atleta in corsia {pista_.corsia_atleta}"))  # fmt: skip
    for numero, camera in enumerate(scena.camere, start=1):
        voci = [f"{camera.larghezza}×{camera.altezza}"] if camera.larghezza and camera.altezza else []
        if camera.profilo is not None:
            voci.append("profilo ottico")
        if "distanza_m" in camera.ripresa:
            voci.append(f"a {float(camera.ripresa['distanza_m']):.1f} m".replace(".", ","))
        if camera.piazzata:
            avanti = f"{float(camera.piazzata.get('avanti_m', 0.0)):.1f}".replace(".", ",").replace("-", "−")
            da = DA_DOVE.get(str(camera.piazzata.get("da", "")), "")
            voci.append(f"da piazzare a {avanti} m {da}".rstrip())
        voci.append("calibrazione con i clic" if camera.con_i_clic else "calibrazione da rimettere sul video")
        righe.append(f"Camera {numero}: {escape(' · '.join(voci))}")
    tipo = tipo_di_analisi(scena.tipo)
    oggetti = ", ".join(nome_dell_oggetto(tipo, chiave) for chiave in sorted(scena.oggetti)) or "nessuno"
    righe.append(f"Oggetti: {escape(oggetti)}")
    giorno = detto_il_giorno(scena.salvata)
    quando = f"salvata {giorno}" if giorno in ("oggi", "ieri") else f"salvata il {giorno}"
    if scena.usata:
        quando += f" · usata {scena.usata} {'volta' if scena.usata == 1 else 'volte'}"
    righe.append(f'<span style="color:#A8A8A8">{escape(quando)}</span>')
    return "<br>".join(righe)
