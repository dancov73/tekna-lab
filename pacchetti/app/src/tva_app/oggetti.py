"""Gli oggetti della scena nella finestra: la scheda «Oggetti» del passo Scena, e quello che serve a metterli
e a disegnarli. Che cosa sono lo dice `tva_core.oggetti`; quali servono, il tipo di analisi.

Quello che il coach dice di un oggetto sta nella sessione, fra le impostazioni: `scena` → `oggetti` → per
chiave, i clic (uno per camera), la distanza scritta, le dimensioni dette, il numero nella gara; accanto,
`scena` → `gara`, la corsa a ostacoli scelta. Da lì si rilegge ogni volta, con la calibrazione del piano
della corsa della camera su cui si lavora: niente di calcolato si salva.

Si mettono dalla lista: «Metti sul video» e un clic sul punto che la lista dice. Quelli fissi del tipo (la
linea, i blocchi) nell'ordine del tipo; quelli che si ripetono (gli ostacoli) uno per ognuno che si vede,
quanti se ne vuole. I numeri si scrivono nel riquadro dell'oggetto scelto; un campo vuoto vuol dire «non
detto». Per gli ostacoli in cima si può dire la gara: l'altezza viene da lì, finché non se ne scrive una.
Se poi si dice a quanti metri dalla partenza sta lo zero della calibrazione (`scena` →
`zero_dalla_partenza_m`), un ostacolo che ha il suo numero nella gara sta dove dice la gara, senza clic.

Con la camera nello spazio (`tva_core.camera`: servono la calibrazione e il profilo ottico) gli oggetti
larghi, la linea e gli ostacoli, si disegnano sul video con la loro larghezza, in prospettiva.

Una volta messi, sul video si prendono con il mouse (con la scheda «Oggetti» davanti): trascinato, un
oggetto si sposta, e con il piano della corsa calibrato resta alla sua altezza e scorre lungo la corsa
(con Alt va dove lo si porta). Quello scelto ha una maniglia per la sua dimensione: portata sull'oggetto
vero la misura sul video (`scena` → `oggetti` → `dal_video`). Quello che sta dove dice un numero scritto,
o la gara, non si trascina; una dimensione scritta nemmeno.

«Come l'ultima volta» (`tva_core.ultima_scena`): a ogni salvataggio i numeri detti della scena (mai i
clic) si mettono da parte nella cartella dati dell'utente, per tipo di analisi e per atleta; in
un'altra analisi dello stesso tipo un pulsante li riscrive.

Dove c'è il modello dell'atleta (`tva_app.modello`) gli oggetti stanno anche nel suo spazio, per la vista
3D e per il file dei programmi 3D: al loro posto lungo la corsa e in altezza, che sono misurati; di lato
dove li mette il modello, che non è una misura.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from html import escape

import numpy as np
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import SCENA, Analisi
from tva_app.modello import modello_girato, scena_del_modello
from tva_app.tema import ARANCIONE, TESTO_TENUE, ridisegna
from tva_core import (
    FORME,
    GARE_A_OSTACOLI,
    LINEA,
    CameraNelloSpazio,
    Dimensione,
    GaraAOstacoli,
    IncertezzaDellaCamera,
    OggettoDelTipo,
    OggettoMesso,
    OggettoNelVideo,
    Piano,
    TipoAnalisi,
    camera_nello_spazio,
    chiave_del_ripetuto,
    contorno_sul_video,
    gara_a_ostacoli,
    incertezza_della_camera,
    oggetti_della_scena,
    oggetti_nel_video,
    quale_ripetuto,
    solido,
    tipo_di_analisi,
    uno_dei_ripetuti,
)
from tva_core.dinamica import etichetta_standard
from tva_core.gare import FONTE
from tva_core.oggetti import ALTEZZA, dimensione_dalla_maniglia, maniglia
from tva_core.ultima_scena import GARA, ZERO, ScenaRicordata, riprendi_la_scena
from tva_modello import Scena
from tva_modello.esporta import OggettoDaEsportare

MOSTRA_OGGETTI = "vista/oggetti"
VERDE = "#7FD39A"
COLORE_NELLO_SPAZIO = (1.0, 0.6, 0.0)
"""L'arancione degli oggetti nei programmi 3D: rosso, verde e blu, da 0 a 1."""
PIEDI_DEL_MODELLO = ("toes_r", "toes_l")
"""I corpi del modello che dicono dove stanno i piedi."""
LARGHI = ("linea", "ostacolo", "asse")
"""Le forme che stanno di traverso alla corsia: con la camera nello spazio si disegnano larghe."""
POSTO = "posto"
"""Quello che di un oggetto si trascina sul video quando non è una sua dimensione: il punto di riferimento."""
CENTIMETRO_M = 0.01
"""Di quanto un oggetto si sposta lungo la corsa con un colpo di freccia."""
PUNTI_PER_BORDO = 8
"""In quanti pezzi si spezza un bordo per disegnarlo: con la distorsione dell'obiettivo non resta dritto."""


# --------------------------------------------------------------------------- che cosa c'è nella sessione


def ripetuto(analisi: Analisi) -> OggettoDelTipo | None:
    """L'oggetto che nel tipo della sessione si ripete (l'ostacolo), se ce n'è uno."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    return None if tipo is None else tipo.ripetuto


def ha_oggetti(analisi: Analisi) -> bool:
    """Il tipo della sessione ha oggetti della scena da mettere."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    return tipo is not None and (bool(tipo.oggetti) or tipo.ripetuto is not None)


def messi(analisi: Analisi) -> dict[str, OggettoMesso]:
    """Quello che il coach ha detto di ogni oggetto, per chiave."""
    salvati = analisi.sessione.impostazioni.get(SCENA, {}).get("oggetti", {})
    return {chiave: OggettoMesso.da_dict(dati) for chiave, dati in salvati.items()}


def oggetti_del_tipo(analisi: Analisi) -> tuple[OggettoDelTipo, ...]:
    """Gli oggetti della sessione: quelli fissi del tipo, nell'ordine in cui si mettono, e poi quelli che
    si ripetono di cui il coach ha detto qualcosa."""
    return oggetti_della_scena(tipo_di_analisi(analisi.tipo_analisi), messi(analisi))


def gara(analisi: Analisi) -> GaraAOstacoli | None:
    """La corsa a ostacoli scelta, se il tipo ha ostacoli e la gara è detta."""
    il_ripetuto = ripetuto(analisi)
    if il_ripetuto is None or il_ripetuto.forma != "ostacolo":
        return None
    return gara_a_ostacoli(analisi.sessione.impostazioni.get(SCENA, {}).get("gara"))


def zero_dalla_partenza(analisi: Analisi) -> float | None:
    """A quanti metri dalla partenza sta lo zero della calibrazione del piano della corsa, se il coach l'ha
    detto: 0 vuol dire che la calibrazione conta i metri dalla partenza. Vale per tutte le camere."""
    zero = analisi.sessione.impostazioni.get(SCENA, {}).get("zero_dalla_partenza_m")
    return None if zero is None else float(zero)


def _risolvi(analisi: Analisi, oggetti: tuple[OggettoDelTipo, ...], detti: dict) -> list[OggettoNelVideo]:
    """Con la gara e lo zero della calibrazione, la partenza sta in un punto noto del piano della corsa:
    le distanze si contano da lei, e un ostacolo con il suo numero sta dove dice la gara."""
    la_gara, zero, il_ripetuto = gara(analisi), zero_dalla_partenza(analisi), ripetuto(analisi)
    di_gara = {} if la_gara is None else {"ostacolo": {ALTEZZA: la_gara.altezza_m}}
    origine = None
    if la_gara is not None and zero is not None:
        origine = (-zero, 0.0)
        detti = {
            chiave: replace(messo, x_m=la_gara.dalla_partenza_m(messo.numero))
            if messo.numero is not None and quale_ripetuto(il_ripetuto, chiave) is not None
            else messo
            for chiave, messo in detti.items()
        }
    calibrazione = analisi.calibrazione(Piano.MOTO)
    return oggetti_nel_video(oggetti, detti, analisi.id_video, calibrazione, di_gara, origine)


def nel_video(analisi: Analisi) -> list[OggettoNelVideo]:
    """Gli oggetti della sessione come stanno nella camera su cui si lavora. Le dimensioni che il coach
    non ha scritto vengono dalla gara, se è detta."""
    return analisi._ricorda(
        ("oggetti della scena",), lambda: _risolvi(analisi, oggetti_del_tipo(analisi), messi(analisi))
    )


def oggetto(analisi: Analisi, chiave: str) -> OggettoNelVideo | None:
    return next((o for o in nel_video(analisi) if o.chiave == chiave), None)


def prossimo_da_mettere(analisi: Analisi) -> OggettoNelVideo | None:
    """Il primo, fra gli oggetti fissi del tipo, di cui non si sa ancora dove sta."""
    il_ripetuto = ripetuto(analisi)
    fissi = (o for o in nel_video(analisi) if quale_ripetuto(il_ripetuto, o.chiave) is None)
    return next((o for o in fissi if not o.messo), None)


def nuovo_ripetuto(analisi: Analisi) -> str | None:
    """La chiave del prossimo oggetto che si ripete (un altro ostacolo): il primo numero libero dopo quelli
    che ci sono. None se il tipo non ne ha."""
    il_ripetuto = ripetuto(analisi)
    if il_ripetuto is None:
        return None
    presi = [n for chiave in messi(analisi) if (n := quale_ripetuto(il_ripetuto, chiave)) is not None]
    return chiave_del_ripetuto(il_ripetuto, max(presi, default=0) + 1)


def camera(analisi: Analisi) -> CameraNelloSpazio | None:
    """Dove sta la camera su cui si lavora e come è girata; None senza la calibrazione del piano della
    corsa o senza il profilo ottico."""
    return analisi._ricorda(
        ("camera nello spazio",), lambda: camera_nello_spazio(analisi.calibrazione(Piano.MOTO))
    )


_INCERTEZZE: dict[tuple, IncertezzaDellaCamera | None] = {}
"""Quanto sbaglia la camera, per calibrazione: il conto è lungo, e si rifà solo se lei cambia."""


def incertezza(analisi: Analisi) -> IncertezzaDellaCamera | None:
    """Di quanto può sbagliare la camera nello spazio per i clic imprecisi sui riferimenti; None se la
    camera non c'è."""
    calibrazione = analisi.calibrazione(Piano.MOTO)
    if calibrazione is None or calibrazione.profilo is None:
        return None
    profilo = calibrazione.profilo
    chiave = (
        calibrazione.omografia.tobytes(), profilo.fx, profilo.fy, profilo.cx, profilo.cy,
        tuple(profilo.distorsione), calibrazione.errore_m,
        tuple((r.reale, r.controllo) for r in calibrazione.ricetta.riferimenti),
    )  # fmt: skip
    if chiave not in _INCERTEZZE:
        if len(_INCERTEZZE) >= 16:
            _INCERTEZZE.clear()
        _INCERTEZZE[chiave] = incertezza_della_camera(calibrazione)
    return _INCERTEZZE[chiave]


def stato_della_camera(analisi: Analisi) -> str:
    """In poche parole: la camera nello spazio c'è, e quanto sbaglia; o che cosa le manca."""
    calibrazione = analisi.calibrazione(Piano.MOTO)
    if calibrazione is None:
        return "serve il piano di moto calibrato"
    if calibrazione.profilo is None:
        return "serve il profilo ottico"
    quanto = incertezza(analisi)
    if camera(analisi) is None or quanto is None:
        return "non si riesce a ricavare: guarda i riferimenti della calibrazione"
    supposto = " (clic supposti precisi a un pixel)" if quanto.supposto else ""
    return f"c'è · al bordo della corsia sbaglia di circa {quanto.al_bordo_m * 100:.1f} cm{supposto}"


# --------------------------------------------------------------------------- dire qualcosa di un oggetto


def del_tipo(analisi: Analisi, chiave: str) -> OggettoDelTipo:
    """Com'è fatto l'oggetto con quella chiave: uno di quelli fissi del tipo, o uno di quelli che si
    ripetono (anche non ancora messo)."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    fisso = None if tipo is None else tipo.oggetto(chiave)
    if fisso is not None:
        return fisso
    quale = None if tipo is None else quale_ripetuto(tipo.ripetuto, chiave)
    if quale is None:
        raise ValueError(f"«{chiave}» non è un oggetto di questo tipo di analisi")
    return uno_dei_ripetuti(tipo.ripetuto, quale)


def _scrivi_scena(analisi: Analisi, voce: str, valore: object) -> None:
    """Una voce della scena, nella sessione; se resta vuota si toglie, e con lei la scena vuota."""
    scena = dict(analisi.sessione.impostazioni.get(SCENA, {}))
    if valore is None or valore == {}:
        scena.pop(voce, None)
    else:
        scena[voce] = valore
    if scena:
        analisi.sessione.impostazioni[SCENA] = scena
    else:
        analisi.sessione.impostazioni.pop(SCENA, None)  # niente di detto: nel file non resta la voce vuota
    analisi._cambiata()


def _scrivi(analisi: Analisi, chiave: str, messo: OggettoMesso) -> None:
    """Quello che si sa di un oggetto, nella sessione; se non si sa più niente la sua voce si toglie."""
    oggetti = dict(analisi.sessione.impostazioni.get(SCENA, {}).get("oggetti", {}))
    if messo.vuoto:
        oggetti.pop(chiave, None)
    else:
        oggetti[chiave] = messo.in_dict()
    _scrivi_scena(analisi, "oggetti", oggetti)


def scegli_gara(analisi: Analisi, chiave: str | None) -> None:
    """La corsa a ostacoli della sessione (None: nessuna). Da lei vengono l'altezza degli ostacoli, dove
    il coach non ne ha scritta una, e la loro distanza dalla partenza."""
    if chiave is not None and gara_a_ostacoli(chiave) is None:
        raise ValueError(f"«{chiave}» non è una gara a ostacoli che il programma conosce")
    if chiave != analisi.sessione.impostazioni.get(SCENA, {}).get("gara"):
        _scrivi_scena(analisi, "gara", chiave)


def scrivi_zero(analisi: Analisi, metri: float | None) -> None:
    """A quanti metri dalla partenza sta lo zero della calibrazione del piano della corsa; None: non
    detto, e gli ostacoli stanno solo dove si è fatto clic."""
    zero = None if metri is None else round(float(metri), 3) + 0.0
    if zero != zero_dalla_partenza(analisi):
        _scrivi_scena(analisi, "zero_dalla_partenza_m", zero)


def metti_quelli_che_si_vedono(analisi: Analisi) -> list[int]:
    """Mette, senza clic, gli ostacoli della gara che cadono dentro il video di questa camera e che non
    ci sono già: restituisce i loro numeri. Servono la gara, la calibrazione e il suo zero."""
    la_gara, zero, calibrazione = (
        gara(analisi),
        zero_dalla_partenza(analisi),
        analisi.calibrazione(Piano.MOTO),
    )
    if la_gara is None or zero is None or calibrazione is None:
        raise ValueError("servono la gara, il piano della corsa calibrato e lo zero della calibrazione")
    larghezza, altezza = analisi.video.larghezza, analisi.video.altezza
    presenti = {o.numero for o in nel_video(analisi) if o.numero is not None}
    nuovi = []
    for numero in range(1, la_gara.ostacoli + 1):
        nel_piano = (la_gara.dalla_partenza_m(numero) - zero, 0.0)
        x, y = calibrazione.in_pixel([nel_piano])[0]
        if numero in presenti or not (0 <= x < larghezza and 0 <= y < altezza):
            continue
        if not np.allclose(calibrazione.in_metri([(x, y)])[0], nel_piano, atol=0.01):
            continue  # la prospettiva lo ha ribaltato da dietro la camera: lì non c'è
        _scrivi(analisi, nuovo_ripetuto(analisi), OggettoMesso(numero=numero))
        nuovi.append(numero)
    return nuovi


def _numero_proposto(analisi: Analisi, chiave: str, x: float, y: float) -> int | None:
    """Quale ostacolo della gara è quello appena messo. Se si sa dove sta la partenza: quello della gara
    che gli è più vicino, se è vicino davvero. Altrimenti da un altro che ha già il suo numero: quanti
    intervalli di gara li separano sul video. None se non si può dire."""
    la_gara, calibrazione = gara(analisi), analisi.calibrazione(Piano.MOTO)
    if la_gara is None or calibrazione is None:
        return None
    qui = float(calibrazione.in_metri([(x, y)])[0][0])
    zero = zero_dalla_partenza(analisi)
    if zero is not None:
        numero = round((qui + zero - la_gara.al_primo_m) / la_gara.fra_m) + 1
        dove = la_gara.dalla_partenza_m(numero)
        return numero if dove is not None and abs(dove - (qui + zero)) <= la_gara.fra_m / 4 else None
    numerati = [
        o
        for o in nel_video(analisi)
        if o.chiave != chiave and o.numero is not None and o.nel_piano is not None
    ]
    if not numerati:
        return None
    vicino = min(numerati, key=lambda o: abs(o.nel_piano[0] - qui))
    numero = vicino.numero + round((qui - vicino.nel_piano[0]) / la_gara.fra_m)
    return numero if numero != vicino.numero and 1 <= numero <= la_gara.ostacoli else None


def metti(analisi: Analisi, chiave: str, x: float, y: float) -> None:
    """Il clic sul punto di riferimento dell'oggetto, nel fotogramma codificato della camera su cui si
    lavora. Se c'era già, lo sposta. A un ostacolo nuovo, se si può, si propone il numero nella gara."""
    del_tipo(analisi, chiave)
    detti = messi(analisi)
    messo = detti.get(chiave, OggettoMesso())
    numero = messo.numero
    if chiave not in detti and quale_ripetuto(ripetuto(analisi), chiave) is not None:
        numero = _numero_proposto(analisi, chiave, x, y)
    posti = {**messo.posti, analisi.id_video: (float(x), float(y))}
    _scrivi(analisi, chiave, replace(messo, posti=posti, numero=numero))


def togli(analisi: Analisi, chiave: str) -> None:
    """Toglie tutto quello che si è detto dell'oggetto: i clic di ogni camera, la distanza, le dimensioni."""
    if chiave in messi(analisi):
        _scrivi(analisi, chiave, OggettoMesso())


def scrivi_distanza(analisi: Analisi, chiave: str, metri: float | None) -> None:
    """La distanza dalla linea come la si dice (per i blocchi, all'indietro). None la toglie: torna a
    valere il clic."""
    com_e = del_tipo(analisi, chiave)
    if chiave == LINEA:
        raise ValueError("le distanze si contano dalla linea: la linea sta a zero")
    messo = messi(analisi).get(chiave, OggettoMesso())
    x = None
    if metri is not None:
        x = round(-float(metri) if com_e.prima_della_linea else float(metri), 3) + 0.0
    if x != messo.x_m:
        _scrivi(analisi, chiave, replace(messo, x_m=x))


def scrivi_dimensione(analisi: Analisi, chiave: str, dimensione: str, valore: float | None) -> None:
    """Una dimensione dell'oggetto (l'inclinazione di un blocco, l'altezza di un ostacolo); None la
    toglie: torna a valere quella della gara, se c'è."""
    definita = FORME[del_tipo(analisi, chiave).forma].dimensione(dimensione)
    if definita is None:
        raise ValueError(f"«{dimensione}» non è una dimensione di questo oggetto")
    messo = messi(analisi).get(chiave, OggettoMesso())
    dimensioni = dict(messo.dimensioni)
    if valore is None:
        dimensioni.pop(dimensione, None)
    elif not definita.minimo <= valore <= definita.massimo:
        raise ValueError(f"{definita.nome}: fra {definita.minimo:g} e {definita.massimo:g}{_unita(definita)}")
    else:
        dimensioni[dimensione] = float(valore)
    if dimensioni != dict(messo.dimensioni):
        _scrivi(analisi, chiave, replace(messo, dimensioni=dimensioni))


def misura_dimensione(analisi: Analisi, chiave: str, dimensione: str, valore: float | None) -> None:
    """Una dimensione dell'oggetto misurata sul video, con la maniglia della sagoma; None la toglie.
    Vale finché il coach non ne scrive una, e più di quella della gara."""
    definita = FORME[del_tipo(analisi, chiave).forma].dimensione(dimensione)
    if definita is None:
        raise ValueError(f"«{dimensione}» non è una dimensione di questo oggetto")
    messo = messi(analisi).get(chiave, OggettoMesso())
    dal_video = dict(messo.dal_video)
    if valore is None:
        dal_video.pop(dimensione, None)
    else:
        dal_video[dimensione] = float(min(max(valore, definita.minimo), definita.massimo))
    if dal_video != dict(messo.dal_video):
        _scrivi(analisi, chiave, replace(messo, dal_video=dal_video))


def scrivi_numero(analisi: Analisi, chiave: str, numero: int | None) -> None:
    """Quale ostacolo della gara è, contando da 1 dalla partenza; None lo toglie."""
    if quale_ripetuto(ripetuto(analisi), chiave) is None:
        raise ValueError("il numero nella gara è degli oggetti che si ripetono, come gli ostacoli")
    la_gara = gara(analisi)
    quanti = None if la_gara is None else la_gara.ostacoli
    if numero is not None and (numero < 1 or (quanti is not None and numero > quanti)):
        raise ValueError(
            f"numero nella gara: fra 1 e {quanti}" if quanti else "numero nella gara: da 1 in su"
        )
    messo = messi(analisi).get(chiave, OggettoMesso())
    if numero != messo.numero:
        _scrivi(analisi, chiave, replace(messo, numero=numero))


# --------------------------------------------------------------------------- come l'ultima volta


def ultima_volta(analisi: Analisi) -> ScenaRicordata | None:
    """La scena da offrire con «Come l'ultima volta»: l'ultima ricordata per questo tipo di analisi,
    dello stesso atleta se c'è. None se non ce n'è una, o se i suoi numeri sono già quelli di adesso."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    if tipo is None or not ha_oggetti(analisi):
        return None
    ricordata = analisi.scene_ricordate.ultima(tipo.chiave, analisi.sessione.atleta)
    if ricordata is None:
        return None
    scena = analisi.sessione.impostazioni.get(SCENA, {})
    if riprendi_la_scena(scena, ricordata.numeri, tipo) == riprendi_la_scena(scena, {}, tipo):
        return None
    return ricordata


def come_l_ultima_volta(analisi: Analisi) -> ScenaRicordata | None:
    """Scrive nella scena i numeri dell'ultima volta (distanze, dimensioni, gara): valgono al posto di
    quelli di adesso, dove quella volta se ne è detto uno. I clic restano quelli di adesso; gli ostacoli
    si riprendono solo se non ce n'è ancora nessuno. Restituisce la scena ripresa; None se non c'era
    niente da riprendere."""
    ricordata = ultima_volta(analisi)
    if ricordata is None:
        return None
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    adesso = analisi.sessione.impostazioni.get(SCENA, {})
    nuova = riprendi_la_scena(adesso, ricordata.numeri, tipo)
    for voce in ("pista", "segni", "come_farla", "dalla_libreria"):  # sono di questa prova: restano
        if adesso.get(voce):
            nuova[voce] = adesso[voce]
    if nuova:
        analisi.sessione.impostazioni[SCENA] = nuova
    else:
        analisi.sessione.impostazioni.pop(SCENA, None)
    analisi._cambiata()
    return ricordata


def _tanti(quanti: int, nome: str) -> str:
    """«1 ostacolo», «3 ostacoli»."""
    return f"{quanti} {nome[:-1] + 'i' if quanti != 1 and nome.endswith('o') else nome}"


def racconta_i_numeri(numeri: Mapping, tipo: TipoAnalisi) -> str:
    """In una riga, che cosa c'è fra i numeri di una scena ricordata: la gara, lo zero, e di ogni oggetto
    la distanza scritta e le dimensioni dette."""
    parti = []
    la_gara = gara_a_ostacoli(numeri.get(GARA))
    if la_gara is not None:
        parti.append(la_gara.nome)
    if numeri.get(ZERO) is not None:
        parti.append(f"lo zero a {numeri[ZERO]:g} m dalla partenza")
    detti = {chiave: OggettoMesso.da_dict(dati) for chiave, dati in numeri.get("oggetti", {}).items()}

    def dette(forma: str, dimensioni: Mapping[str, float]) -> list[str]:
        definite = [(d, dimensioni[d.chiave]) for d in FORME[forma].dimensioni if d.chiave in dimensioni]
        return [f"{_valore(definita, valore)}{_unita(definita)}" for definita, valore in definite]

    for com_e in tipo.oggetti:
        messo = detti.get(com_e.chiave)
        if messo is None:
            continue
        cose = dette(com_e.forma, messo.dimensioni)
        if messo.x_m is not None:
            cose.insert(0, f"{(-messo.x_m if com_e.prima_della_linea else messo.x_m) + 0.0:.2f} m")
        parti.append(f"{com_e.nome} {', '.join(cose)}")
    ripetuti = [m for chiave, m in detti.items() if quale_ripetuto(tipo.ripetuto, chiave) is not None]
    if ripetuti:
        uguali = {tuple(dette(tipo.ripetuto.forma, messo.dimensioni)) for messo in ripetuti}
        come = next(iter(uguali)) if len(uguali) == 1 else ()  # detta, e la stessa per tutti
        alti = f" {'alti' if len(ripetuti) > 1 else 'alto'} {come[0]}" if come else ""
        parti.append(_tanti(len(ripetuti), tipo.ripetuto.nome) + alti)
    return " · ".join(parti)


def di_quando(ricordata: ScenaRicordata, analisi: Analisi) -> str:
    """«del 15/11/2026, con lo stesso atleta»: il giorno della scena ricordata e, se si sa, di chi era."""
    try:
        giorno = f"del {date.fromisoformat(ricordata.quando[:10]).strftime('%d/%m/%Y')}"
    except ValueError:
        giorno = "dell'ultima volta"
    atleta = analisi.sessione.atleta
    if ricordata.atleta is None or atleta is None:
        return giorno
    return f"{giorno}, con {'lo stesso' if ricordata.atleta == atleta else 'un altro'} atleta"


# --------------------------------------------------------------------------- come si leggono


def _unita(dimensione: Dimensione) -> str:
    """L'unità dopo il numero: i gradi attaccati, il resto con uno spazio."""
    return dimensione.unita if dimensione.unita == "°" else f" {dimensione.unita}"


def _valore(dimensione: Dimensione, valore: float) -> str:
    """Come si scrive il valore di una dimensione: i metri con due decimali, il resto com'è."""
    return f"{valore:.2f}" if dimensione.unita == "m" else f"{valore:g}"


def dimensione_detta(risolto: OggettoNelVideo, chiave: str) -> str | None:
    """Una dimensione che vale per l'oggetto, come si legge («50°», «0.91 m»); None se non è detta."""
    definita = FORME[risolto.oggetto.forma].dimensione(chiave)
    if definita is None or chiave not in risolto.dimensioni:
        return None
    return f"{_valore(definita, risolto.dimensioni[chiave])}{_unita(definita)}"


def dimensioni_dette(risolto: OggettoNelVideo) -> list[str]:
    """Le dimensioni che valgono per l'oggetto, come si leggono, nell'ordine della forma; di quelle
    misurate sul video lo si dice («52° dal video»)."""
    chiavi = [definita.chiave for definita in FORME[risolto.oggetto.forma].dimensioni]
    return [
        f"{detta} dal video" if chiave in risolto.dal_video else detta
        for chiave in chiavi
        if (detta := dimensione_detta(risolto, chiave)) is not None
    ]


def nome_di(risolto: OggettoNelVideo) -> str:
    """Il nome da mostrare: quello del tipo; per un ostacolo che ha il suo numero nella gara, «n° 3»."""
    if risolto.numero is None:
        return risolto.oggetto.nome
    return f"{risolto.oggetto.nome.rsplit(' ', 1)[0]} n° {risolto.numero}"


def dalla_partenza_m(analisi: Analisi, risolto: OggettoNelVideo) -> float | None:
    """A quanti metri dalla partenza sta un ostacolo, dalla gara e dal suo numero; None se mancano."""
    la_gara = gara(analisi)
    if la_gara is None or risolto.numero is None:
        return None
    return la_gara.dalla_partenza_m(risolto.numero)


def dal_precedente_m(analisi: Analisi, risolto: OggettoNelVideo) -> float | None:
    """Quanto un ostacolo dista da quello che lo precede lungo la corsa, misurato sul video; None se non
    ce n'è uno prima, o senza calibrazione."""
    if risolto.nel_piano is None or quale_ripetuto(ripetuto(analisi), risolto.chiave) is None:
        return None
    prima = [
        risolto.nel_piano[0] - altro.nel_piano[0]
        for altro in nel_video(analisi)
        if altro.chiave != risolto.chiave
        and altro.oggetto.forma == risolto.oggetto.forma
        and altro.nel_piano is not None
        and altro.nel_piano[0] < risolto.nel_piano[0]
    ]
    return min(prima, default=None)


def descrivi(risolto: OggettoNelVideo, analisi: Analisi | None = None) -> str:
    """Accanto al nome, nella lista: dove sta e com'è fatto, o «da mettere». Con la sessione, per un
    ostacolo anche la distanza dalla partenza che viene dalla gara."""
    if not risolto.messo:
        return "da mettere"
    if risolto.chiave == LINEA:
        return "0 m"
    if risolto.oggetto.forma == "ostacolo":
        partenza = None if analisi is None else dalla_partenza_m(analisi, risolto)
        dove = [] if partenza is None else [f"{partenza:.2f} m dalla partenza"]
        if partenza is None and risolto.x_m is not None:  # senza numero: misurato sul video dalla partenza
            dove = [f"circa {risolto.x_m:.2f} m dalla partenza"]
        alto = dimensione_detta(risolto, ALTEZZA)
        misurato = ", dal video" if ALTEZZA in risolto.dal_video else ""
        return " · ".join([*dove, "altezza da dire" if alto is None else f"alto {alto}{misurato}"])
    dove = "sul video" if risolto.dalla_linea_m is None else f"{risolto.dalla_linea_m:.2f} m dalla linea"
    return " · ".join([dove, *dimensioni_dette(risolto)])


# --------------------------------------------------------------------------- sul video


@dataclass(frozen=True)
class OggettoDaDisegnare:
    """Un oggetto come si disegna sul video, nel fotogramma codificato."""

    chiave: str
    nome: str
    forma: str
    posto: tuple[float, float]
    """Il suo punto di riferimento."""
    contorno: np.ndarray | None
    """La sua forma di fianco, sul piano della corsa, con la prospettiva; None senza la calibrazione: lì è
    solo un segno."""
    etichetta: str
    """Poche parole accanto: la distanza dalla linea o l'altezza, se si sanno."""
    a_occhio: bool
    """Una dimensione che serve a disegnarlo non è detta: la forma è indicativa, e si tratteggia."""
    bordi: tuple[np.ndarray, ...] = ()
    """Di un oggetto largo, con la camera nello spazio: i suoi bordi, ognuno una spezzata."""
    fermo: bool = False
    """Sta dove dice un numero scritto, o la gara: sul video non si trascina."""
    maniglia: tuple[float, float] | None = None
    """Dove sta la maniglia della sua dimensione (in cima all'ostacolo, in cima alla pedana del blocco);
    None se la forma non ha dimensioni, o senza la calibrazione."""
    dimensione: str | None = None
    """La dimensione che la maniglia regola."""
    maniglia_ferma: bool = False
    """La dimensione è scritta: la maniglia non si trascina."""


def _bordi(risolto: OggettoNelVideo, la_camera: CameraNelloSpazio | None) -> tuple[np.ndarray, ...]:
    """I bordi di un oggetto largo riportati sul video, a cavallo del piano della corsa."""
    if la_camera is None or risolto.nel_piano is None or risolto.oggetto.forma not in LARGHI:
        return ()
    posto = np.array([*risolto.nel_piano, 0.0])
    quote = np.linspace(0.0, 1.0, PUNTI_PER_BORDO)[:, None]
    bordi = []
    for da, a in solido(risolto.oggetto.forma, risolto.dimensioni).spigoli:
        sul_video = la_camera.in_pixel(posto + da + quote * (a - da))
        if np.all(np.isfinite(sul_video)):
            bordi.append(sul_video)
    return tuple(bordi)


def _da_disegnare(risolto: OggettoNelVideo, analisi: Analisi) -> OggettoDaDisegnare | None:
    if risolto.posto is None:
        return None
    com_e = risolto.oggetto
    if risolto.chiave == LINEA:
        etichetta = "linea"
    elif com_e.forma == "asse":
        etichetta = "asse"
    elif com_e.forma == "ostacolo":
        etichetta = dimensione_detta(risolto, ALTEZZA) or ""
    else:
        etichetta = "" if risolto.dalla_linea_m is None else f"{risolto.dalla_linea_m:.2f} m"
    calibrazione = analisi.calibrazione(Piano.MOTO)
    la_maniglia, dove, dimensione = maniglia(com_e.forma, risolto.dimensioni), None, None
    if la_maniglia is not None and calibrazione is not None and risolto.nel_piano is not None:
        dimensione, (avanti, in_alto) = la_maniglia
        x, y = calibrazione.in_pixel([(risolto.nel_piano[0] + avanti, risolto.nel_piano[1] + in_alto)])[0]
        dove = (float(x), float(y))
    scritta = dimensione in risolto.dimensioni and dimensione not in (risolto.della_gara | risolto.dal_video)
    return OggettoDaDisegnare(
        risolto.chiave,
        nome_di(risolto),
        com_e.forma,
        risolto.posto,
        contorno_sul_video(risolto, calibrazione),
        etichetta,
        any(d.chiave not in risolto.dimensioni for d in FORME[com_e.forma].dimensioni),
        _bordi(risolto, camera(analisi)),
        risolto.dal_numero,
        dove,
        dimensione if dove is not None else None,
        scritta,
    )


def da_disegnare(analisi: Analisi) -> list[OggettoDaDisegnare]:
    """Gli oggetti che in questa camera si possono disegnare."""

    def calcola() -> list[OggettoDaDisegnare]:
        disegni = [_da_disegnare(risolto, analisi) for risolto in nel_video(analisi)]
        return [disegno for disegno in disegni if disegno is not None]

    return analisi._ricorda(("oggetti da disegnare",), calcola)


def anteprima(analisi: Analisi, chiave: str, x: float, y: float) -> OggettoDaDisegnare:
    """L'oggetto come verrebbe con un clic in (x, y): si disegna sotto il puntatore mentre lo si mette."""
    com_e = del_tipo(analisi, chiave)
    tutti = messi(analisi)
    qui = replace(tutti.get(chiave, OggettoMesso()), posti={analisi.id_video: (float(x), float(y))}, x_m=None)
    return _da_disegnare(_risolvi(analisi, (com_e,), {**tutti, chiave: qui})[0], analisi)


# --------------------------------------------------------------------------- trascinare sul video


def fermo(analisi: Analisi, chiave: str, cosa: str) -> str:
    """Perché sul video non si può trascinare una parte di un oggetto (`POSTO`, o la chiave di una sua
    dimensione); vuoto se si può."""
    risolto = oggetto(analisi, chiave)
    if risolto is None or risolto.posto is None:
        return "in questa camera non è ancora sul video"
    if cosa == POSTO:
        if not risolto.dal_numero:
            return ""
        if risolto.oggetto.forma == "ostacolo":
            return "sta dove dice la gara: per spostarlo a occhio cancella il suo numero"
        return "sta dove dice il numero scritto: per spostarlo a occhio cancella il numero"
    definita = FORME[risolto.oggetto.forma].dimensione(cosa)
    if definita is None:
        return "non ha una dimensione da regolare"
    if cosa in messi(analisi).get(chiave, OggettoMesso()).dimensioni:
        return f"l'{definita.nome} è scritta: per misurarla sul video cancella il numero"
    if analisi.calibrazione(Piano.MOTO) is None or risolto.nel_piano is None:
        return f"per misurare l'{definita.nome} sul video serve il piano della corsa calibrato"
    return ""


def _dove_va(analisi: Analisi, risolto: OggettoNelVideo, x: float, y: float, libero: bool) -> tuple:
    """Dove va il punto di riferimento di un oggetto portato fino a (x, y). Con il piano della corsa
    calibrato resta all'altezza a cui stava, e scorre lungo la corsa; `libero`, o senza calibrazione, va
    dove lo si porta."""
    calibrazione = analisi.calibrazione(Piano.MOTO)
    if libero or calibrazione is None or risolto.nel_piano is None:
        return float(x), float(y)
    lungo_la_corsa = float(calibrazione.in_metri([(x, y)])[0][0])
    a_terra = calibrazione.in_pixel([(lungo_la_corsa, risolto.nel_piano[1])])[0]
    return float(a_terra[0]), float(a_terra[1])


def _portato(
    analisi: Analisi, chiave: str, cosa: str, x: float, y: float, libero: bool
) -> OggettoMesso | None:
    """Quello che si direbbe dell'oggetto lasciando in (x, y) la parte che si trascina; None se quella
    parte non si trascina."""
    if fermo(analisi, chiave, cosa):
        return None
    risolto, messo = oggetto(analisi, chiave), messi(analisi).get(chiave, OggettoMesso())
    if cosa == POSTO:
        qui = _dove_va(analisi, risolto, x, y, libero)
        return replace(messo, posti={**messo.posti, analisi.id_video: qui})
    qui = analisi.calibrazione(Piano.MOTO).in_metri([(x, y)])[0]
    trovata = dimensione_dalla_maniglia(
        risolto.oggetto.forma, float(qui[0]) - risolto.nel_piano[0], float(qui[1]) - risolto.nel_piano[1]
    )
    if trovata is None or trovata[0] != cosa:
        return None
    return replace(messo, dal_video={**messo.dal_video, cosa: trovata[1]})


def _in_poche_parole(risolto: OggettoNelVideo, cosa: str) -> str:
    """Accanto all'oggetto mentre lo si trascina: il numero che sta cambiando."""
    if cosa != POSTO:
        detta = dimensione_detta(risolto, cosa) or ""
        return f"alto {detta}" if cosa == ALTEZZA else detta
    if risolto.chiave == LINEA or risolto.x_m is None:
        return ""
    if risolto.oggetto.forma == "ostacolo":
        return f"circa {risolto.x_m:.2f} m dalla partenza"
    return f"{risolto.dalla_linea_m:.2f} m dalla linea"


def trascinato(
    analisi: Analisi, chiave: str, cosa: str, x: float, y: float, libero: bool = False
) -> OggettoDaDisegnare | None:
    """L'oggetto come verrebbe lasciando in (x, y), nel fotogramma codificato, quello che di lui si sta
    trascinando: il punto di riferimento (`POSTO`) o la maniglia di una dimensione. Si disegna mentre lo
    si porta; None se quella parte non si trascina."""
    qui = _portato(analisi, chiave, cosa, x, y, libero)
    if qui is None:
        return None
    risolto = _risolvi(analisi, (del_tipo(analisi, chiave),), {**messi(analisi), chiave: qui})[0]
    disegno = _da_disegnare(risolto, analisi)
    parole = _in_poche_parole(risolto, cosa)
    return disegno if disegno is None or not parole else replace(disegno, etichetta=parole)


def lascia_trascinato(
    analisi: Analisi, chiave: str, cosa: str, x: float, y: float, libero: bool = False
) -> bool:
    """Lascia in (x, y) quello che si trascinava: il clic dell'oggetto si sposta lì, o la dimensione
    diventa quella misurata. Falso se non è cambiato niente: la parte è ferma, o il punto di riferimento
    finirebbe fuori dal video."""
    qui, prima = _portato(analisi, chiave, cosa, x, y, libero), messi(analisi).get(chiave)
    if qui is None or qui == prima:
        return False
    if cosa == POSTO:
        a, b = qui.posti[analisi.id_video]
        if not (0 <= a < analisi.video.larghezza and 0 <= b < analisi.video.altezza):
            return False
        c_era = None if prima is None else prima.posti.get(analisi.id_video)
        if c_era is not None and math.hypot(a - c_era[0], b - c_era[1]) < 1e-6:
            return False  # è già lì
    _scrivi(analisi, chiave, qui)
    return True


def ritocca(analisi: Analisi, chiave: str, lungo: int = 0, dimensione: int = 0) -> str:
    """Un colpo di freccia: sposta l'oggetto di tanti centimetri lungo la corsa (`lungo`, positivo nel
    verso di corsa) o cambia la sua dimensione di tanti passi (un centimetro, un grado). Restituisce
    perché non si può; vuoto se è fatto."""
    risolto = oggetto(analisi, chiave)
    if risolto is None:
        return "non è un oggetto di questa scena"
    calibrazione = analisi.calibrazione(Piano.MOTO)
    if lungo:
        perche = fermo(analisi, chiave, POSTO)
        if not perche and (calibrazione is None or risolto.nel_piano is None):
            perche = "per spostarlo di un centimetro serve il piano della corsa calibrato"
        if perche:
            return perche
        vicino = (risolto.nel_piano[0] + lungo * CENTIMETRO_M, risolto.nel_piano[1])
        x, y = calibrazione.in_pixel([vicino])[0]
        if not lascia_trascinato(analisi, chiave, POSTO, float(x), float(y), libero=True):
            return "più in là il video finisce"
    if dimensione:
        la_maniglia = maniglia(risolto.oggetto.forma, risolto.dimensioni)
        if la_maniglia is None:
            return "non ha una dimensione da regolare"
        perche = fermo(analisi, chiave, la_maniglia[0])
        if perche:
            return perche
        definita = FORME[risolto.oggetto.forma].dimensione(la_maniglia[0])
        adesso = risolto.dimensioni.get(definita.chiave, definita.per_disegnare)
        passi = round(adesso / definita.passo) + dimensione
        misura_dimensione(analisi, chiave, definita.chiave, round(passi * definita.passo, 6))
    return ""


# --------------------------------------------------------------------------- nello spazio del modello


@dataclass(frozen=True)
class OggettoNelloSpazio:
    """Un oggetto nello spazio del modello dell'atleta, in metri: x dove va l'atleta, y in alto, z verso
    la sua destra."""

    chiave: str
    nome: str
    triangoli: np.ndarray
    """Le sue facce: n × 3 vertici × 3."""
    spigoli: np.ndarray
    """I suoi bordi: m × 2 capi × 3."""


def _piedi_del_modello(analisi: Analisi, scena: Scena) -> list[tuple[float, float]]:
    """Dove stanno i piedi del modello, in avanti e di lato, nel fotogramma dei «pronti» (se il tipo ce
    l'ha, è segnato e il modello lì c'è) o nel primo del tratto calcolato."""
    posti = {nome: posto for posto, nome in enumerate(scena.corpi)}
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    pronti = tipo.evento("pronti") if tipo is not None else None
    etichette = () if pronti is None else pronti.etichette
    segnati = sorted(f for f, e in analisi.eventi() if etichetta_standard(e).strip().lower() in etichette)
    quando = segnati[0] - int(scena.fotogrammi[0]) if segnati else 0
    if not 0 <= quando < len(scena.fotogrammi):
        quando = 0
    dove = scena.posizioni[quando]
    return [(float(dove[posti[n], 0]), float(dove[posti[n], 2])) for n in PIEDI_DEL_MODELLO if n in posti]


def nello_spazio(analisi: Analisi) -> list[OggettoNelloSpazio]:
    """Gli oggetti messi, nello spazio del modello di questa camera; nessuno se il modello non c'è.

    Lungo la corsa e in altezza stanno dove li mette il piano della corsa calibrato. Di lato il video
    non dice niente: la linea e gli ostacoli stanno a cavallo del piano, e ogni blocco sotto il piede del
    modello che gli è più vicino. È il modello, non una misura."""

    def calcola() -> list[OggettoNelloSpazio]:
        scena = scena_del_modello(analisi)
        if scena is None or not len(scena.fotogrammi):
            return []
        verso = -1.0 if modello_girato(analisi) else 1.0  # il modello guarda sempre in avanti
        piedi = _piedi_del_modello(analisi, scena)
        nello_spazio = []
        for risolto in nel_video(analisi):
            if risolto.nel_piano is None:
                continue
            avanti, alto = verso * risolto.nel_piano[0], risolto.nel_piano[1]
            di_lato = 0.0
            if risolto.oggetto.forma == "blocco" and piedi:
                di_lato = min(piedi, key=lambda piede: abs(piede[0] - avanti))[1]
            forma = solido(risolto.oggetto.forma, risolto.dimensioni)
            specchio, posto = np.array([verso, 1.0, 1.0]), np.array([avanti, alto, di_lato])
            triangoli = forma.triangoli * specchio + posto
            if verso < 0:  # allo specchio le facce si rovesciano: si rimettono dritte
                triangoli = triangoli[:, ::-1]
            nello_spazio.append(
                OggettoNelloSpazio(
                    risolto.chiave, nome_di(risolto), triangoli, forma.spigoli * specchio + posto
                )
            )
        return nello_spazio

    return analisi._ricorda(("oggetti nello spazio", id(analisi.scena3d)), calcola)


def da_esportare(analisi: Analisi) -> list[OggettoDaEsportare]:
    """Gli oggetti della scena per il file dei programmi 3D."""
    return [OggettoDaEsportare(o.nome, o.triangoli, COLORE_NELLO_SPAZIO) for o in nello_spazio(analisi)]


# --------------------------------------------------------------------------- nella finestra


class _Riga(QWidget):
    """Una riga della lista: il segno, il nome (un clic lo sceglie), dove sta o «Metti sul video»."""

    def __init__(self, com_e: OggettoDelTipo) -> None:
        super().__init__()
        self.chiave = com_e.chiave
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.segno = QLabel()
        self.segno.setFixedWidth(16)
        self.nome = QPushButton(com_e.nome)
        self.nome.setProperty("riga", "lista")
        self.nome.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nome.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nome.setToolTip(f"Il clic va {com_e.dove}")
        self.quanto = QLabel()
        self.quanto.setProperty("ruolo", "tenue")
        self.metti = QPushButton("Metti sul video")
        self.metti.setProperty("tipo", "primario")
        self.metti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.metti.setToolTip(f"Poi un clic sul video: {com_e.dove}")
        riga = QHBoxLayout(self)
        riga.setContentsMargins(8, 2, 4, 2)
        riga.setSpacing(6)
        riga.addWidget(self.segno)
        riga.addWidget(self.nome, 1)
        riga.addWidget(self.quanto)
        riga.addWidget(self.metti)

    def mostra(
        self, nome: str, quanto: str, fatto: bool, prossima: bool, scelta: bool, in_mano: bool
    ) -> None:
        colore, segno = (VERDE, "✓") if fatto else (ARANCIONE, "→") if prossima else (TESTO_TENUE, "○")
        self.segno.setText(f'<b style="color:{colore}">{segno}</b>')
        self.nome.setText(nome)
        self.quanto.setText("un clic sul video…" if in_mano else quanto)
        self.quanto.setVisible(in_mano or not prossima)
        self.metti.setVisible(prossima and not in_mano)
        stato = "prossima" if prossima else "fatta" if fatto else "dopo"
        if self.property("riga_lista") != stato:
            self.setProperty("riga_lista", stato)
            for widget in (self, self.nome):
                widget.setProperty("stato", stato)
                ridisegna(widget)
        carattere = self.nome.font()
        if carattere.underline() != scelta:
            carattere.setUnderline(scelta)
            self.nome.setFont(carattere)


class _RigaInPiu(QWidget):
    """In fondo alla lista, per gli oggetti che si ripetono: «un altro ostacolo», da mettere sul video."""

    def __init__(self, com_e: OggettoDelTipo) -> None:
        super().__init__()
        self.cosa = com_e.nome
        self.segno = QLabel(f'<b style="color:{TESTO_TENUE}">+</b>')
        self.segno.setFixedWidth(16)
        self.nome = QLabel()
        self.quanto = QLabel("un clic sul video…")
        self.quanto.setProperty("ruolo", "tenue")
        self.metti = QPushButton("Metti sul video")
        self.metti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.metti.setToolTip(f"Poi un clic sul video: {com_e.dove}")
        riga = QHBoxLayout(self)
        riga.setContentsMargins(8, 2, 4, 2)
        riga.setSpacing(6)
        riga.addWidget(self.segno)
        riga.addWidget(self.nome, 1)
        riga.addWidget(self.quanto)
        riga.addWidget(self.metti)

    def mostra(self, il_primo: bool, in_mano: bool) -> None:
        self.nome.setText(f"un {self.cosa}" if il_primo else f"un altro {self.cosa}")
        self.quanto.setVisible(in_mano)
        self.metti.setVisible(not in_mano)
        tipo = "primario" if il_primo else ""
        if (self.metti.property("tipo") or "") != tipo:
            self.metti.setProperty("tipo", tipo)
            ridisegna(self.metti)


class SchedaScena(QWidget):
    """Nel passo Scena: gli oggetti della scena, in ordine, e il riquadro di quello scelto, dove si
    scrivono i suoi numeri. Per gli ostacoli, in cima, la gara. Sopra tutto, quando c'è qualcosa da
    riprendere, «Come l'ultima volta»."""

    def __init__(self) -> None:
        super().__init__()
        self.analisi: Analisi | None = None
        self.scelto: str | None = None
        """L'oggetto di cui si vede il riquadro: è lo stato dell'interfaccia, non si salva."""
        self.in_mano: str | None = None
        """L'oggetto che il prossimo clic sul video metterà (lo dice la finestra)."""
        self.al_prendi: Callable[[str | None], None] | None = None
        """«Metti sul video»: la finestra prende in mano l'oggetto (None: lo lascia)."""
        self.al_cambio: Callable[[], None] | None = None
        """Qualcosa è cambiato nella sessione, o nella scelta: la finestra si aggiorna."""
        self.al_mostra: Callable[[bool], None] | None = None
        self.al_messaggio: Callable[[str], None] | None = None
        self._fatte_per: tuple | None = None
        """Il tipo e le chiavi degli oggetti per cui le righe sono fatte."""
        self._righe: list[_Riga] = []
        self._in_piu: _RigaInPiu | None = None
        self._campi: dict[str, QLineEdit] = {}
        """I campi del riquadro: «distanza», «numero» e le chiavi delle dimensioni dell'oggetto scelto."""
        self._tocchi: dict[tuple[str, float], QPushButton] = {}
        """I pulsanti con i valori di gara di una dimensione: un tocco la scrive."""
        self._di_chi: tuple | None = None
        """Per che cosa i campi del riquadro sono fatti."""
        self._scrivendo = False

        colonna = QVBoxLayout(self)
        self.riquadro_ultima = QFrame()
        """Si vede solo se c'è una scena ricordata che cambierebbe qualcosa."""
        self.riquadro_ultima.setProperty("ruolo", "riquadro")
        dell_ultima = QVBoxLayout(self.riquadro_ultima)
        dell_ultima.setContentsMargins(12, 10, 12, 10)
        dell_ultima.setSpacing(6)
        self.come_ultima = QPushButton("Come l'ultima volta")
        self.come_ultima.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.come_ultima.setToolTip(
            "Scrive qui i numeri detti l'ultima volta in un'analisi di questo tipo: distanze, dimensioni, "
            "gara. I clic sul video non si portano. Si annulla con Ctrl+Z"
        )
        self.come_ultima.clicked.connect(self._come_l_ultima_volta)
        dell_ultima.addWidget(self.come_ultima, 0, Qt.AlignmentFlag.AlignLeft)
        self.testo_ultima = QLabel()
        self.testo_ultima.setWordWrap(True)
        self.testo_ultima.setProperty("ruolo", "tenue")
        dell_ultima.addWidget(self.testo_ultima)
        colonna.addWidget(self.riquadro_ultima)

        self.riquadro_gara = QFrame()
        self.riquadro_gara.setProperty("ruolo", "riquadro")
        della_gara = QVBoxLayout(self.riquadro_gara)
        della_gara.setContentsMargins(12, 10, 12, 10)
        della_gara.setSpacing(6)
        testa = QHBoxLayout()
        testa.addWidget(QLabel("<b>Gara</b>"))
        self.scelta_gara = QComboBox()
        self.scelta_gara.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_gara.addItem("nessuna gara", None)
        for una in GARE_A_OSTACOLI:
            self.scelta_gara.addItem(una.nome, una.chiave)
        self.scelta_gara.activated.connect(self._gara_scelta)
        testa.addWidget(self.scelta_gara, 1)
        della_gara.addLayout(testa)
        self.testo_gara = QLabel()
        self.testo_gara.setWordWrap(True)
        della_gara.addWidget(self.testo_gara)
        self.dalla_partenza = QWidget()
        """Con una gara: dove sta la partenza sul piano della corsa, per mettere gli ostacoli senza clic."""
        dalla_partenza = QVBoxLayout(self.dalla_partenza)
        dalla_partenza.setContentsMargins(0, 4, 0, 0)
        dalla_partenza.setSpacing(4)
        in_fila = QHBoxLayout()
        in_fila.addWidget(QLabel("Lo zero della calibrazione sta a"))
        self.campo_zero = QLineEdit()
        self.campo_zero.setFixedWidth(76)
        self.campo_zero.setPlaceholderText("non detto")
        self.campo_zero.setToolTip(
            "A quanti metri dalla partenza sta lo zero dei metri del piano della corsa. Scrivi 0 se la "
            "calibrazione conta i metri dalla partenza"
        )
        self.campo_zero.editingFinished.connect(self._zero_scritto)
        in_fila.addWidget(self.campo_zero)
        in_fila.addWidget(QLabel("m dalla partenza"))
        in_fila.addStretch(1)
        dalla_partenza.addLayout(in_fila)
        self.metti_visibili = QPushButton("Metti gli ostacoli che si vedono")
        self.metti_visibili.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.metti_visibili.clicked.connect(self._metti_visibili)
        dalla_partenza.addWidget(self.metti_visibili, 0, Qt.AlignmentFlag.AlignLeft)
        self.testo_zero = QLabel()
        self.testo_zero.setWordWrap(True)
        self.testo_zero.setProperty("ruolo", "tenue")
        dalla_partenza.addWidget(self.testo_zero)
        della_gara.addWidget(self.dalla_partenza)
        colonna.addWidget(self.riquadro_gara)

        self.lista = QFrame()
        self.lista.setProperty("ruolo", "riquadro")
        self.lista.setProperty("scelto", "si")
        self.titolo = QLabel()
        self.conto = QLabel()
        self.conto.setProperty("ruolo", "occhiello")
        testa = QHBoxLayout()
        testa.addWidget(self.titolo, 1)
        testa.addWidget(self.conto)
        self.colonna_lista = QVBoxLayout(self.lista)
        self.colonna_lista.setContentsMargins(8, 10, 8, 8)
        self.colonna_lista.setSpacing(2)
        self.colonna_lista.addLayout(testa)
        colonna.addWidget(self.lista)

        self.riquadro = QFrame()
        self.riquadro.setProperty("ruolo", "riquadro")
        dentro = QVBoxLayout(self.riquadro)
        dentro.setContentsMargins(12, 10, 12, 10)
        dentro.setSpacing(6)
        self.nome_scelto = QLabel()
        self.dove_scelto = QLabel()
        self.dove_scelto.setWordWrap(True)
        self.dove_scelto.setProperty("ruolo", "tenue")
        self.griglia = QGridLayout()
        self.griglia.setColumnStretch(3, 1)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        self.nota.setProperty("ruolo", "tenue")
        self.rimetti = QPushButton("Metti di nuovo")
        self.rimetti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rimetti.clicked.connect(lambda: self._prendi(self.scelto))
        self.togli = QPushButton("Togli")
        self.togli.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.togli.clicked.connect(self._togli)
        pulsanti = QHBoxLayout()
        pulsanti.addWidget(self.rimetti)
        pulsanti.addWidget(self.togli)
        for parte in (self.nome_scelto, self.dove_scelto):
            dentro.addWidget(parte)
        dentro.addLayout(self.griglia)
        dentro.addWidget(self.nota)
        dentro.addLayout(pulsanti)
        colonna.addWidget(self.riquadro)

        self.mostra = QCheckBox("mostra gli oggetti sul video")
        self.mostra.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mostra.setChecked(QSettings().value(MOSTRA_OGGETTI, True, type=bool))
        self.mostra.toggled.connect(self._mostra_cambiato)
        colonna.addWidget(self.mostra)
        self.spiegazione = QLabel()
        self.spiegazione.setWordWrap(True)
        colonna.addWidget(self.spiegazione)
        colonna.addStretch(1)

    # ------------------------------------------------------------------- quello che si vede

    def aggiorna(self, analisi: Analisi) -> None:
        self.analisi = analisi
        if not ha_oggetti(analisi):
            return  # il tipo non ha oggetti: la finestra non mostra la scheda
        risolti, il_ripetuto = nel_video(analisi), ripetuto(analisi)
        fatte_per = (analisi.tipo_analisi, tuple(r.chiave for r in risolti))
        if fatte_per != self._fatte_per:
            self._ricostruisci(analisi)
            self._fatte_per = fatte_per
        if self.scelto not in {r.chiave for r in risolti} and self.scelto != self.in_mano:
            self.scelto = None  # tolto, o di un altro tipo; uno nuovo che si sta mettendo resta scelto
        self._mostra_ultima(analisi)
        self._mostra_gara(analisi)
        prossimo = prossimo_da_mettere(analisi)
        fatti = sum(r.messo for r in risolti)
        if il_ripetuto is not None and not tipo_di_analisi(analisi.tipo_analisi).oggetti:
            self.conto.setText("NESSUNO" if not fatti else "1 MESSO" if fatti == 1 else f"{fatti} MESSI")
        else:
            self.conto.setText(f"{fatti} DI {len(risolti)}" if fatti < len(risolti) else "TUTTI MESSI")
        for riga, risolto in zip(self._righe, risolti, strict=True):
            chiave = risolto.chiave
            riga.mostra(
                nome_di(risolto), descrivi(risolto, analisi), risolto.messo, risolto is prossimo,
                chiave == self.scelto, chiave == self.in_mano,
            )  # fmt: skip
        if self._in_piu is not None:
            self._in_piu.mostra(
                not risolti, self.in_mano is not None and self.in_mano == nuovo_ripetuto(analisi)
            )
        self._mostra_riquadro(next((r for r in risolti if r.chiave == self.scelto), None))
        self.spiegazione.setText(f"<small>{self._spiegazione(analisi)}</small>")

    def _spiegazione(self, analisi: Analisi) -> str:
        con_la_linea = any(o.chiave == LINEA for o in oggetti_del_tipo(analisi))
        if analisi.calibrazione(Piano.MOTO) is None:
            return (
                "Il piano della corsa non è calibrato: gli oggetti sono un segno sul video, e i metri "
                + ("vanno scritti. " if con_la_linea else "non si hanno. ")
                + "Con la calibrazione (scheda «Camera e piani», qui accanto) si disegnano con la loro "
                "forma e si misurano sul video. Sul video un oggetto si prende e si trascina."
            )
        numero = " Un numero scritto vale più del clic." if con_la_linea else ""
        numero += (
            " Sul video un oggetto si prende e si trascina lungo la corsa (con Alt, dove vuoi); quello "
            "scelto ha una maniglia tonda per la sua dimensione. Alt+← → lo sposta di un centimetro, "
            "Alt+↑ ↓ cambia la dimensione."
            if any(FORME[o.forma].dimensioni for o in oggetti_del_tipo(analisi)) or ripetuto(analisi)
            else " Sul video un oggetto si prende e si trascina lungo la corsa (con Alt, dove vuoi); "
            "Alt+← → lo sposta di un centimetro."
        )
        if camera(analisi) is None:
            return (
                "Con il piano della corsa calibrato gli oggetti si disegnano con la loro forma, di fianco, e "
                "le distanze si misurano sul video. Con il profilo ottico (scheda «Camera e piani») quelli "
                "larghi si disegnano anche con la loro larghezza." + numero
            )
        quanto = incertezza(analisi)
        sbaglia = (
            ""
            if quanto is None
            else f" Al bordo della corsia il disegno sbaglia di circa {quanto.al_bordo_m * 100:.1f} cm"
            + (", con i clic supposti precisi a un pixel." if quanto.supposto else ".")
        )
        return (
            "Con il piano della corsa calibrato e il profilo ottico gli oggetti si disegnano con la loro "
            "forma e, quelli larghi, con la loro larghezza in prospettiva; le distanze si misurano sul "
            "video." + sbaglia + numero
        )

    def _mostra_ultima(self, analisi: Analisi) -> None:
        ricordata = ultima_volta(analisi)
        self.riquadro_ultima.setVisible(ricordata is not None)
        if ricordata is not None:
            numeri = racconta_i_numeri(ricordata.numeri, tipo_di_analisi(analisi.tipo_analisi))
            self.testo_ultima.setText(
                f"<small>I numeri {escape(di_quando(ricordata, analisi))}: {escape(numeri)}. I clic sul "
                "video restano quelli di adesso.</small>"
            )

    def _mostra_gara(self, analisi: Analisi) -> None:
        il_ripetuto = ripetuto(analisi)
        con_la_gara = il_ripetuto is not None and il_ripetuto.forma == "ostacolo"
        self.riquadro_gara.setVisible(con_la_gara)
        if not con_la_gara:
            return
        la_gara = gara(analisi)
        self.scelta_gara.blockSignals(True)
        self.scelta_gara.setCurrentIndex(
            max(self.scelta_gara.findData(la_gara.chiave if la_gara else None), 0)
        )
        self.scelta_gara.blockSignals(False)
        self.dalla_partenza.setVisible(la_gara is not None)
        if la_gara is None:
            self.testo_gara.setText(
                "<small>Senza una gara l'altezza si dice per ogni ostacolo. Le gare sono quelle delle norme "
                f"({escape(FONTE)}).</small>"
            )
            return
        zero, calibrata = zero_dalla_partenza(analisi), analisi.calibrazione(Piano.MOTO) is not None
        if not self.campo_zero.hasFocus():
            self.campo_zero.setText("" if zero is None else f"{zero:g}")
        self.campo_zero.setEnabled(calibrata)
        self.metti_visibili.setEnabled(calibrata and zero is not None)
        if not calibrata:
            come = "Serve il piano della corsa calibrato."
        elif zero is None:
            come = (
                "Se lo dici (0 se la calibrazione conta i metri dalla partenza), un ostacolo con il suo "
                "numero nella gara sta dove dice la gara, senza clic."
            )
        else:
            come = (
                "Un ostacolo con il suo numero sta dove dice la gara: se sul video non cade su quello "
                "vero, lo zero o la calibrazione non tornano."
            )
        self.testo_zero.setText(f"<small>{come}</small>")
        self.testo_gara.setText(
            f"{la_gara.ostacoli} ostacoli alti <b>{la_gara.altezza_m:.2f} m</b> · il primo a "
            f"<b>{la_gara.al_primo_m:.2f} m</b>, poi ogni <b>{la_gara.fra_m:.2f} m</b>"
            f"<br><small>Dalle norme ({escape(FONTE)}). L'altezza di ogni ostacolo si può cambiare nel suo "
            "riquadro.</small>"
        )

    def _ricostruisci(self, analisi: Analisi) -> None:
        for vecchia in (*self._righe, *([self._in_piu] if self._in_piu is not None else [])):
            self.colonna_lista.removeWidget(vecchia)
            vecchia.hide()  # finché non è tolta davvero non si deve vedere sopra le righe nuove
            vecchia.deleteLater()
        self._righe, self._in_piu = [], None
        self.titolo.setText(f"<b>{escape(tipo_di_analisi(analisi.tipo_analisi).nome)}</b>")
        for com_e in oggetti_del_tipo(analisi):
            riga = _Riga(com_e)
            riga.nome.clicked.connect(lambda _=False, chiave=com_e.chiave: self.scegli(chiave))
            riga.metti.clicked.connect(lambda _=False, chiave=com_e.chiave: self._prendi(chiave))
            self.colonna_lista.addWidget(riga)
            self._righe.append(riga)
        il_ripetuto = ripetuto(analisi)
        if il_ripetuto is not None:
            self._in_piu = _RigaInPiu(il_ripetuto)
            self._in_piu.metti.clicked.connect(lambda: self._prendi(nuovo_ripetuto(self.analisi)))
            self.colonna_lista.addWidget(self._in_piu)

    def _mostra_riquadro(self, risolto: OggettoNelVideo | None) -> None:
        self.riquadro.setVisible(risolto is not None)
        if risolto is None:
            return
        analisi, com_e = self.analisi, risolto.oggetto
        self._prepara_campi(analisi, com_e)
        self.nome_scelto.setText(f"<b>{escape(nome_di(risolto))}</b>")
        sul_video = ""
        if risolto.posto is not None and not risolto.dal_numero:
            sul_video = " Sul video si prende e si trascina."
        self.dove_scelto.setText(f"<small>Il clic va {escape(com_e.dove)}.{sul_video}</small>")
        note = []
        distanza = self._campi.get("distanza")
        if distanza is not None and not distanza.hasFocus():
            distanza.setText(f"{risolto.dalla_linea_m:.2f}" if risolto.scritta else "")
            dal_clic = risolto.dal_clic_m
            if dal_clic is not None and com_e.prima_della_linea:
                dal_clic = -dal_clic + 0.0
            if risolto.scritta:
                distanza.setPlaceholderText("")
                if dal_clic is not None:
                    note.append(f"Sul video, dal clic: {dal_clic:.2f} m.")
            else:
                distanza.setPlaceholderText("non detta" if dal_clic is None else f"{dal_clic:.2f} dal video")
        numero = self._campi.get("numero")
        if numero is not None and not numero.hasFocus():
            numero.setText("" if risolto.numero is None else str(risolto.numero))
        for definita in FORME[com_e.forma].dimensioni:
            campo = self._campi[definita.chiave]
            vale = risolto.dimensioni.get(definita.chiave)
            della_gara = definita.chiave in risolto.della_gara
            dal_video = definita.chiave in risolto.dal_video
            if not campo.hasFocus():
                campo.setText("" if vale is None or della_gara or dal_video else _valore(definita, vale))
                campo.setPlaceholderText(
                    f"{_valore(definita, vale)} dalla gara"
                    if della_gara
                    else f"{_valore(definita, vale)} dal video"
                    if dal_video
                    else "non detta"
                )
            if dal_video:
                note.append(
                    f"L'{definita.nome} è misurata sul video, con la maniglia: se la scrivi vale la tua."
                )
            for (chiave, valore), tocco in self._tocchi.items():
                if chiave == definita.chiave:
                    tocco.setChecked(vale is not None and abs(vale - valore) < 1e-9)
        un_ostacolo = com_e.forma == "ostacolo"
        partenza, precedente = dalla_partenza_m(analisi, risolto), dal_precedente_m(analisi, risolto)
        if partenza is not None:
            note.append(f"Dalla partenza: {partenza:.2f} m, dalla gara.")
        if un_ostacolo and risolto.dal_clic_m is not None:
            note.append(f"Dal clic: {risolto.dal_clic_m:.2f} m dalla partenza.")
        if precedente is not None:
            note.append(f"Dall'ostacolo prima: {precedente:.2f} m, dal video.")
        if risolto.dal_numero and un_ostacolo:
            note.append("Sta dove dice la gara: per metterlo a occhio, cancella il suo numero.")
        elif risolto.dal_numero:
            note.append("Sta dove dice il numero: per metterlo a occhio, cancella il numero.")
        elif risolto.scritta and risolto.posto is None:
            note.append("Per vederlo sul video servono la linea e la calibrazione, o un clic.")
        if risolto.dalla_linea_m is not None and risolto.dalla_linea_m < 0:
            note.append(
                "Sta prima della partenza: guarda lo zero della calibrazione."
                if un_ostacolo
                else "Sta dalla parte sbagliata della linea: se non è un errore del clic, nella "
                "calibrazione la x non va nel verso di corsa."
            )
        self.nota.setText("<small>" + " ".join(note) + "</small>")
        self.nota.setVisible(bool(note))
        self.rimetti.setText("Metti di nuovo" if risolto.posto is not None else "Metti sul video")
        self.rimetti.setEnabled(not risolto.dal_numero and risolto.chiave != self.in_mano)
        self.togli.setEnabled(risolto.chiave in messi(analisi))

    def _prepara_campi(self, analisi: Analisi, com_e: OggettoDelTipo) -> None:
        """I campi dei numeri dell'oggetto scelto: la distanza dalla linea (dove il tipo ha una linea, e
        non per lei), il numero nella gara (per un ostacolo, se la gara è detta) e le sue dimensioni, con
        i valori di gara da toccare. Si rifanno solo quando cambia che cosa c'è da scrivere."""
        con_la_distanza = com_e.chiave != LINEA and any(o.chiave == LINEA for o in oggetti_del_tipo(analisi))
        con_il_numero = (
            quale_ripetuto(ripetuto(analisi), com_e.chiave) is not None and gara(analisi) is not None
        )
        di_chi = (com_e.forma, con_la_distanza, con_il_numero)
        if di_chi == self._di_chi:
            return
        self._di_chi = di_chi
        while self.griglia.count():
            cosa = self.griglia.takeAt(0)
            if cosa.widget() is not None:
                cosa.widget().deleteLater()
        self._campi, self._tocchi = {}, {}
        voci: list[tuple[str, str, str, tuple[float, ...]]] = []
        if con_la_distanza:
            voci.append(("distanza", "dalla linea", "m", ()))
        if con_il_numero:
            voci.append(("numero", "numero nella gara", "", ()))
        voci += [(d.chiave, d.nome, d.unita, d.scelte) for d in FORME[com_e.forma].dimensioni]
        riga = 0
        for chiave, nome, unita, scelte in voci:
            campo = QLineEdit()
            campo.setFixedWidth(130)
            campo.setPlaceholderText("non detto" if chiave == "numero" else "non detta")
            campo.editingFinished.connect(lambda chiave=chiave: self._scritto(chiave))
            self.griglia.addWidget(QLabel(nome), riga, 0)
            self.griglia.addWidget(campo, riga, 1)
            self.griglia.addWidget(QLabel(unita), riga, 2)
            self._campi[chiave] = campo
            riga += 1
            if scelte:
                tocchi = QWidget()
                in_fila = QHBoxLayout(tocchi)
                in_fila.setContentsMargins(0, 0, 0, 0)
                in_fila.setSpacing(4)
                for valore in scelte:
                    tocco = QPushButton(f"{valore:.2f}")
                    tocco.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    tocco.setCheckable(True)
                    tocco.setToolTip(f"{nome}: {valore:.2f} {unita}, una di quelle delle gare")
                    tocco.clicked.connect(lambda _=False, c=chiave, v=valore: self._toccato(c, v))
                    in_fila.addWidget(tocco)
                    self._tocchi[chiave, valore] = tocco
                in_fila.addStretch(1)
                self.griglia.addWidget(tocchi, riga, 0, 1, 4)
                riga += 1

    # ------------------------------------------------------------------- quello che si fa

    def scegli(self, chiave: str | None) -> None:
        """Apre il riquadro di un oggetto; un altro clic sul suo nome lo chiude."""
        self.conferma(lascia=True)
        self.scelto = None if chiave == self.scelto else chiave
        self._cambiato()

    def _prendi(self, chiave: str | None) -> None:
        self.conferma(lascia=True)
        if chiave is not None:
            self.scelto = chiave
        if self.al_prendi is not None:
            self.al_prendi(chiave)

    def _togli(self) -> None:
        if self.analisi is not None and self.scelto is not None:
            togli(self.analisi, self.scelto)
            self._cambiato()

    def _come_l_ultima_volta(self) -> None:
        """«Come l'ultima volta»: i numeri della scena ricordata, al posto di quelli di adesso."""
        if self.analisi is None:
            return
        self.conferma(lascia=True)
        ricordata = come_l_ultima_volta(self.analisi)
        if ricordata is not None and self.al_messaggio is not None:
            quando = di_quando(ricordata, self.analisi)
            self.al_messaggio(f"Ripresi i numeri {quando}. Per tornare a prima: Annulla (Ctrl+Z)")
        self._cambiato()

    def _gara_scelta(self, posto: int) -> None:
        if self.analisi is not None:
            scegli_gara(self.analisi, self.scelta_gara.itemData(posto))
            self._cambiato()

    def _zero_scritto(self) -> None:
        """Il campo dello zero è stato lasciato: vuoto vuol dire «non detto»."""
        if self.analisi is None or self._scrivendo:
            return
        self._scrivendo = True
        testo = self.campo_zero.text().strip().replace(",", ".")
        if testo and not _numero(testo):
            if self.al_messaggio is not None:
                self.al_messaggio(f"«{self.campo_zero.text()}» non è un numero")
        else:
            scrivi_zero(self.analisi, float(testo) if testo else None)
        self.campo_zero.clearFocus()
        self._scrivendo = False
        self._cambiato()

    def _metti_visibili(self) -> None:
        """«Metti gli ostacoli che si vedono»: quelli della gara che cadono dentro il video, senza clic."""
        if self.analisi is None:
            return
        self.conferma(lascia=True)
        try:
            messi_ora = metti_quelli_che_si_vedono(self.analisi)
        except ValueError as errore:
            messi_ora, detto = [], str(errore)[:1].upper() + str(errore)[1:]
        else:
            numeri = " e ".join(f"n° {n}" for n in messi_ora)
            detto = (
                f"Messi dalla gara: {numeri}"
                if messi_ora
                else "Nessun altro ostacolo della gara cade nel video: se ne manca uno, guarda lo zero "
                "della calibrazione"
            )
        if self.al_messaggio is not None:
            self.al_messaggio(detto)
        self._cambiato()

    def _toccato(self, chiave: str, valore: float) -> None:
        """Un tocco su un valore di gara: la dimensione dell'oggetto scelto diventa quella."""
        if self.analisi is None or self.scelto is None:
            return
        self.conferma(lascia=True)
        scrivi_dimensione(self.analisi, self.scelto, chiave, valore)
        self._cambiato()

    def _scritto(self, chiave: str) -> None:
        """Un campo è stato lasciato: quello che c'è scritto vale; vuoto vuol dire «non detto»."""
        campo = self._campi.get(chiave)
        if campo is None or self.analisi is None or self.scelto is None or self._scrivendo:
            return
        self._scrivendo = True  # lasciare il campo, qui sotto, lo direbbe finito un'altra volta
        testo = campo.text().strip().replace(",", ".")
        try:
            if chiave == "numero":
                if testo and not testo.isdigit():
                    raise ValueError(f"«{campo.text()}» non è un numero intero")
                scrivi_numero(self.analisi, self.scelto, int(testo) if testo else None)
            else:
                if testo and not _numero(testo):
                    raise ValueError(f"«{campo.text()}» non è un numero")
                valore = float(testo) if testo else None
                if chiave == "distanza":
                    scrivi_distanza(self.analisi, self.scelto, valore)
                else:
                    scrivi_dimensione(self.analisi, self.scelto, chiave, valore)
        except ValueError as errore:
            if self.al_messaggio is not None:
                self.al_messaggio(str(errore)[:1].upper() + str(errore)[1:])
        campo.clearFocus()  # il campo torna a mostrare quello che vale
        self._scrivendo = False
        self._cambiato()

    def conferma(self, lascia: bool = False) -> None:
        """Prima di salvare, di chiudere o di cambiare oggetto: quello che è scritto in un campo vale,
        anche se il campo non è stato ancora lasciato. `lascia`: i campi si lasciano comunque, così
        tornano a mostrare quello che vale."""
        for chiave, campo in list(self._campi.items()):
            if campo.hasFocus() and campo.isModified():
                self._scritto(chiave)
            elif lascia:
                campo.clearFocus()
        if self.campo_zero.hasFocus() and self.campo_zero.isModified():
            self._zero_scritto()
        elif lascia:
            self.campo_zero.clearFocus()

    def _mostra_cambiato(self, acceso: bool) -> None:
        QSettings().setValue(MOSTRA_OGGETTI, acceso)
        if self.al_mostra is not None:
            self.al_mostra(acceso)

    def _cambiato(self) -> None:
        if self.al_cambio is not None:
            self.al_cambio()
        elif self.analisi is not None:
            self.aggiorna(self.analisi)


def _numero(testo: str) -> bool:
    try:
        float(testo)
    except ValueError:
        return False
    return True
