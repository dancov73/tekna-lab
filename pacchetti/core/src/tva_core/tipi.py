"""I tipi di analisi: un'analisi comincia dicendo di che tipo è (`tekna-lab-tipi-di-analisi.md`).

Ogni tipo è descritto qui, in un posto solo, come dati: chi mostra o propone qualcosa lo legge da qui,
senza condizioni sparse nel programma. Aggiungere un tipo è aggiungere una voce.

Di un tipo si dice: che cosa serve per farlo, gli **eventi** da segnare in ordine e la **scheda** delle
misure già pronte. La scheda non ha calcoli suoi: dice quali misure del programma leggere, e in quale
momento. Chi la mostra le calcola e, dove non può, dice che cosa manca. Finché un tipo non è `pronto`
si vede nell'elenco ma non si può scegliere.

Un gruppo della scheda può venire dal **modello dell'atleta** (scheletro e muscoli, `tva_modello`): dice
quali muscoli guardare, con la loro chiave nel modello. Si vede solo dove il modello si può calcolare.

Un tipo dice anche gli **oggetti della scena** che gli servono (la linea, i blocchi): che cosa sono e dove
stanno è in `tva_core.oggetti`. Un gruppo della scheda può leggere da loro le sue misure.

Le chiavi dei tipi e degli oggetti e le etichette degli eventi finiscono nei file di sessione: una volta
usate non si cambiano.
"""

from __future__ import annotations

from dataclasses import dataclass

ANALISI_LIBERA = "libera"
"""Senza un tipo: tutto il programma, senza proposte. È anche il tipo delle sessioni fatte prima che i
tipi esistessero."""

CONTATTI_E_STACCHI = ("contatto dx", "stacco dx", "contatto sx", "stacco sx")
"""Gli eventi dei passi."""


@dataclass(frozen=True)
class EventoDelTipo:
    """Un evento che il tipo chiede di segnare."""

    chiave: str
    nome: str
    """Come si legge nella lista."""
    etichette: tuple[str, ...]
    """Le etichette degli eventi della sessione che lo fanno: una per un momento solo, quelle dei
    contatti e degli stacchi per i passi."""
    dove: str
    """In quale fotogramma si segna."""
    facoltativo: bool = False
    """Serve solo a qualche misura: la lista lo offre, ma non lo aspetta."""

    @property
    def ripetuto(self) -> bool:
        """Si segna tante volte (i passi), con i pulsanti dei contatti e degli stacchi."""
        return len(self.etichette) > 1


@dataclass(frozen=True)
class OggettoDelTipo:
    """Una cosa ferma della scena che il tipo chiede di mettere (vedi `tva_core.oggetti`)."""

    chiave: str
    nome: str
    forma: str
    """La chiave della sua forma (`tva_core.oggetti.FORME`): come si disegna e che dimensioni ha."""
    dove: str
    """Dove si fa il clic: il suo punto di riferimento."""
    prima_della_linea: bool = False
    """Sta dalla parte da cui l'atleta arriva, come i blocchi: la sua distanza dalla linea si dice
    positiva all'indietro."""


# --------------------------------------------------------------------------- le voci di una scheda


GAMBE = ("davanti", "dietro", "a terra", "in aria")
"""Come una voce sceglie la gamba: quella con il piede più avanti o più indietro, più basso (a terra) o più
alto (in aria) in un fotogramma."""
SEPARAZIONE_CON_SEGNO = "separazione cosce con segno"
"""Nelle misure dei passi: la coscia libera meno quella d'appoggio (dalle due inclinazioni), negativa se la
libera è dietro, come World Athletics (`tekna-lab-angoli.md` §3.1)."""


@dataclass(frozen=True)
class MisuraAlMomento:
    """Una misura standard letta nel fotogramma di un evento. `gamba`: una di GAMBE, decisa nel fotogramma
    dell'evento `lato_da` se c'è (nella partenza la gamba di spinta è quella davanti nei «pronti»), se no in
    quello dell'evento; vuota: la media dei lati che ci sono."""

    nome: str
    momento: str
    misura: str
    gamba: str = ""
    lato_da: str = ""


@dataclass(frozen=True)
class TempoFraEventi:
    nome: str
    da: str
    a: str


@dataclass(frozen=True)
class DislivelloAlMomento:
    """Quanto un punto del corpo è più in alto di un altro, in un momento: serve la calibrazione."""

    nome: str
    momento: str
    sopra: str
    sotto: str


@dataclass(frozen=True)
class VelocitaAlMomento:
    """La velocità del centro di massa in un momento: serve la calibrazione."""

    nome: str
    momento: str


@dataclass(frozen=True)
class PrimiPassi:
    """I primi passi dopo un evento, uno per riga: appoggio, volo, lunghezza e le `misure` della gamba
    d'appoggio: (nome breve, misura standard) al contatto, o (nome breve, misura, «stacco») allo stacco. La
    misura può essere SEPARAZIONE_CON_SEGNO."""

    quanti: int
    dopo: str
    misure: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class RiassuntoDeiPassi:
    """Quanti passi, e le medie di appoggio, volo, lunghezza, frequenza e velocità."""


@dataclass(frozen=True)
class MediaSuiPassi:
    """Una misura standard, in media su tutti i passi: al «contatto» o allo «stacco», della gamba
    d'appoggio o di quella `libera`."""

    nome: str
    quando: str
    misura: str
    gamba: str = "appoggio"


@dataclass(frozen=True)
class SeparazioneSuiPassi:
    """La separazione delle cosce con il segno (SEPARAZIONE_CON_SEGNO), in media sui passi, al «contatto»
    o allo «stacco»."""

    nome: str
    quando: str


@dataclass(frozen=True)
class GinocchioNellAppoggio:
    """Il ginocchio della gamba d'appoggio, in media sui passi: il più piegato nell'appoggio, quanto si piega
    dal contatto e quanto si distende fino allo stacco (`tekna-lab-angoli.md` §3.1)."""

    nome: str


@dataclass(frozen=True)
class DifferenzaAlMomento:
    """In un momento, una misura standard (la media dei lati) meno un'altra della `gamba` scelta come in
    MisuraAlMomento: l'incidenza busto-tibia della partenza, 0° con i due paralleli."""

    nome: str
    momento: str
    prima: str
    seconda: str
    gamba: str = ""
    lato_da: str = ""


@dataclass(frozen=True)
class NellAppoggioPrima:
    """Una misura standard nell'appoggio che finisce con un evento (lo stacco del salto): al «contatto» o
    allo «stacco», della gamba d'appoggio o di quella `libera`. Il busto è la media dei lati."""

    nome: str
    momento: str
    misura: str
    quando: str = "contatto"
    gamba: str = "appoggio"


@dataclass(frozen=True)
class GinocchioNellAppoggioPrima:
    """Il ginocchio nell'appoggio che finisce con un evento: il più piegato e quanto si piega dal
    contatto."""

    nome: str
    momento: str


@dataclass(frozen=True)
class BalziDelTriplo:
    """Nel triplo, per hop, step e jump: il ginocchio più piegato nell'appoggio, il busto al contatto e allo
    stacco, la coscia libera allo stacco e l'angolo di stacco del centro di massa. C'è solo se dopo lo
    stacco ci sono altri contatti."""

    nome: str
    stacco: str


@dataclass(frozen=True)
class DestraESinistra:
    """L'appoggio medio del piede destro e del sinistro, uno accanto all'altro."""

    nome: str


@dataclass(frozen=True)
class MassimoDelMuscolo:
    """Dal modello dell'atleta: di quanto un muscolo si allunga al massimo rispetto alla lunghezza che ha
    in piedi, e quando, rispetto al contatto o allo stacco più vicino dello stesso piede. `lati`: anche
    destra e sinistra, una accanto all'altra."""

    nome: str
    muscolo: str
    """La chiave del muscolo nel modello (`tva_modello.MUSCOLI`)."""
    lati: bool = False


@dataclass(frozen=True)
class MuscoloAlMomento:
    """Dal modello dell'atleta: quanto un muscolo è più lungo che in piedi nel fotogramma di un evento,
    per la gamba che nei «pronti» sta davanti e per quella che sta dietro."""

    nome: str
    muscolo: str
    momento: str


@dataclass(frozen=True)
class OggettoDallaLinea:
    """Dagli oggetti della scena: quanto un oggetto dista dalla linea, lungo la corsa."""

    nome: str
    oggetto: str


@dataclass(frozen=True)
class FraDueOggetti:
    """Dagli oggetti della scena: la distanza fra due oggetti, lungo la corsa."""

    nome: str
    primo: str
    secondo: str


@dataclass(frozen=True)
class DimensioneDegliOggetti:
    """Dagli oggetti della scena: una dimensione detta dal coach, per più oggetti uno accanto all'altro
    (per ognuno un nome breve e la sua chiave)."""

    nome: str
    dimensione: str
    oggetti: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class PuntoOltreLaLinea:
    """Quanto un punto del corpo sta oltre la linea lungo la corsa (negativo: prima), in un momento:
    servono la linea messa sul video e la calibrazione."""

    nome: str
    momento: str
    punto: str


@dataclass(frozen=True)
class OstacoloDelPassaggio:
    """Dagli oggetti della scena: l'ostacolo che l'atleta passa, con il suo numero nella gara (se è
    detto) e la sua altezza."""

    nome: str


@dataclass(frozen=True)
class PiedeDallOstacolo:
    """Quanto il piede a terra dista dall'ostacolo, lungo la corsa, nel fotogramma di un evento: prima
    dell'ostacolo (lo stacco) o `dopo` (l'atterraggio). Servono l'ostacolo e la calibrazione."""

    nome: str
    momento: str
    dopo: bool = False


@dataclass(frozen=True)
class MargineSullOstacolo:
    """Quanto il centro di massa sta sopra la cima dell'ostacolo quando gli passa sopra."""

    nome: str


@dataclass(frozen=True)
class MisuraSullOstacolo:
    """Una misura standard letta nel fotogramma in cui il centro di massa è sopra l'ostacolo: la media
    dei lati che ci sono."""

    nome: str
    misura: str


@dataclass(frozen=True)
class AppoggioDopo:
    """Quanto dura l'appoggio che comincia con un evento: fino al primo stacco di un piede dopo di lui."""

    nome: str
    momento: str


@dataclass(frozen=True)
class PassiDopo:
    """Le lunghezze dei primi passi dopo un evento, una accanto all'altra."""

    nome: str
    quanti: int
    dopo: str


@dataclass(frozen=True)
class VelocitaPersa:
    """Quanta velocità in avanti perde il centro di massa in un passaggio: da quella che ha al contatto
    prima del primo evento a quella che ha allo stacco dopo il secondo."""

    nome: str
    da: str
    a: str


@dataclass(frozen=True)
class UltimiPassi:
    """Le lunghezze degli ultimi passi prima di un evento, una accanto all'altra: l'ultimo finisce con
    l'appoggio da cui si stacca."""

    nome: str
    quanti: int
    prima: str


@dataclass(frozen=True)
class PuntaDallOggetto:
    """Quanto la punta del piede a terra sta prima di un oggetto della scena (o oltre), lungo la corsa,
    nell'ultimo fotogramma a terra prima di un evento: la punta e la linea di stacco dell'asse."""

    nome: str
    momento: str
    oggetto: str


@dataclass(frozen=True)
class AppoggioPrima:
    """Quanto dura l'appoggio che finisce con un evento: dal contatto di un piede prima di lui."""

    nome: str
    momento: str


@dataclass(frozen=True)
class VelocitaInAvantiEInAlto:
    """La velocità del centro di massa in un momento, in avanti e in alto: serve la calibrazione."""

    nome: str
    momento: str


@dataclass(frozen=True)
class AngoloDellaVelocita:
    """Di quanto la velocità del centro di massa punta in alto rispetto all'orizzontale, in un momento:
    l'angolo di stacco."""

    nome: str
    momento: str


@dataclass(frozen=True)
class VelocitaPersaNellAppoggio:
    """Quanta velocità in avanti perde il centro di massa nell'appoggio che finisce con un evento: da
    quella che ha al contatto prima a quella che ha all'evento."""

    nome: str
    momento: str


@dataclass(frozen=True)
class TreBalzi:
    """Nel triplo: le lunghezze dei tre balzi e quanto pesa ognuno sul totale. Il primo va dal piede di
    stacco al contatto dopo, il secondo fino al contatto dopo ancora, il terzo fino all'atterraggio. C'è
    solo se dopo lo stacco ci sono altri contatti."""

    nome: str
    stacco: str
    atterraggio: str


type VoceScheda = (
    MisuraAlMomento
    | TempoFraEventi
    | DislivelloAlMomento
    | VelocitaAlMomento
    | PrimiPassi
    | RiassuntoDeiPassi
    | MediaSuiPassi
    | SeparazioneSuiPassi
    | GinocchioNellAppoggio
    | DifferenzaAlMomento
    | NellAppoggioPrima
    | GinocchioNellAppoggioPrima
    | BalziDelTriplo
    | DestraESinistra
    | MassimoDelMuscolo
    | MuscoloAlMomento
    | OggettoDallaLinea
    | FraDueOggetti
    | DimensioneDegliOggetti
    | PuntoOltreLaLinea
    | OstacoloDelPassaggio
    | PiedeDallOstacolo
    | MargineSullOstacolo
    | MisuraSullOstacolo
    | AppoggioDopo
    | PassiDopo
    | VelocitaPersa
    | UltimiPassi
    | PuntaDallOggetto
    | AppoggioPrima
    | VelocitaInAvantiEInAlto
    | AngoloDellaVelocita
    | VelocitaPersaNellAppoggio
    | TreBalzi
)


@dataclass(frozen=True)
class GruppoScheda:
    titolo: str
    voci: tuple[VoceScheda, ...]
    dal_modello: bool = False
    """Le voci si leggono dal modello dell'atleta: il gruppo c'è solo dove il modello si può calcolare,
    o dove è già calcolato."""
    dalla_scena: bool = False
    """Le voci si leggono dagli oggetti della scena: finché non ce n'è nessuno il gruppo dice solo dove
    si mettono."""


MUSCOLI_DAL_MODELLO = "Muscoli, dal modello"


# --------------------------------------------------------------------------- i tipi


@dataclass(frozen=True)
class TipoAnalisi:
    chiave: str
    nome: str
    gruppo: str
    guarda: str
    """Che cosa guarda, in poche parole."""
    serve: tuple[str, ...] = ()
    """Che cosa serve per farla: riprese, sensori, oggetti della scena. Si scrive quando il tipo è pronto."""
    pronto: bool = False
    """Si può scegliere."""
    eventi: tuple[EventoDelTipo, ...] = ()
    """Gli eventi da segnare, nell'ordine in cui accadono."""
    oggetti: tuple[OggettoDelTipo, ...] = ()
    """Gli oggetti della scena da mettere, nell'ordine in cui si mettono: per prima la linea."""
    ripetuto: OggettoDelTipo | None = None
    """Un oggetto di cui nella scena ce ne possono essere quanti si vuole, come gli ostacoli: se ne mette
    uno per ognuno che si vede. Le loro chiavi sono la sua con un numero: `ostacolo_1`, `ostacolo_2`."""
    nome_scheda: str = ""
    scheda: tuple[GruppoScheda, ...] = ()
    """Le misure già pronte, a gruppi."""
    angoli_sul_video: tuple[str, ...] = ()
    """Le misure standard (senza il lato) che «quelli del tipo» mette sul video, nella scheda Misure
    (`tekna-lab-angoli.md` §6.4): quelle che la scheda del tipo legge nei suoi momenti."""
    muscoli: tuple[str, ...] = ()
    """I muscoli del modello che in questo tipo si guardano per primi (le chiavi di `tva_modello.muscoli`):
    stanno sempre nell'elenco della scheda Muscoli, e i primi sei vanno nei grafici. Il coach può cambiare la
    lista per sé; questa è quella di partenza."""

    def evento(self, chiave: str) -> EventoDelTipo | None:
        return next((evento for evento in self.eventi if evento.chiave == chiave), None)

    def oggetto(self, chiave: str) -> OggettoDelTipo | None:
        return next((oggetto for oggetto in self.oggetti if oggetto.chiave == chiave), None)


_PASSI = "con i pulsanti dei contatti e degli stacchi qui sotto, o dai sensori dei piedi"
_MUSCOLI_DELLA_CORSA = ("bflh", "semiten", "recfem", "gasmed", "psoas", "glmax", "DELT1", "DELT3")
_MUSCOLI_DEI_LANCI = ("PECMst", "DELT1", "DELT3", "LD", "TRIlong", "SUBSC")
"""Da dove partiranno i lanci, quando ci saranno."""

_BLOCCHI = TipoAnalisi(
    "blocchi", "Partenza dai blocchi", "Corsa", "«pronti», uscita, primi passi",
    serve=(
        "una camera di fianco, da vicino, allineata in modo standard",
        "i sensori dei piedi e del sacro, se ci sono",
        "le fotocellule, se ci sono",
        "il via dato da Dok, se c'è",
        "la linea di partenza e i blocchi, da mettere sul video",
    ),
    pronto=True,
    eventi=(
        EventoDelTipo("pronti", "«pronti»", ("pronti",), "un fotogramma con l'atleta fermo nei «pronti»"),
        EventoDelTipo("via", "via", ("via",), "il fotogramma del via; con una prova di Dok c'è già"),
        EventoDelTipo(
            "primo_movimento", "primo movimento", ("primo movimento",),
            "il primo fotogramma in cui l'atleta si muove",
        ),
        EventoDelTipo(
            "stacco_dietro", "stacco dal blocco dietro", ("stacco dal blocco dietro",),
            "il primo fotogramma in cui il piede dietro ha lasciato il blocco",
        ),
        EventoDelTipo(
            "uscita", "uscita: stacco dal blocco davanti", ("uscita dai blocchi",),
            "il primo fotogramma in cui il piede davanti ha lasciato il blocco",
        ),
        EventoDelTipo("passi", "primi passi: contatti e stacchi", CONTATTI_E_STACCHI, _PASSI),
    ),
    oggetti=(
        OggettoDelTipo(
            "linea", "linea di partenza", "linea",
            "a terra, sul bordo della linea dalla parte dei blocchi, nella corsia dell'atleta",
        ),
        OggettoDelTipo(
            "blocco_davanti", "blocco davanti", "blocco",
            "dove la pedana del blocco davanti tocca terra, dalla parte della linea",
            prima_della_linea=True,
        ),
        OggettoDelTipo(
            "blocco_dietro", "blocco dietro", "blocco",
            "dove la pedana del blocco dietro tocca terra, dalla parte della linea",
            prima_della_linea=True,
        ),
    ),
    muscoli=("glmax", "bflh", "recfem", "psoas", "gasmed", "soleus", "DELT1", "DELT3"),
    angoli_sul_video=(
        "inclinazione busto", "angolo interno ginocchio", "flessione anca", "inclinazione tibia",
        "inclinazione del corpo",
    ),
    nome_scheda="Scheda della partenza",
    scheda=(
        GruppoScheda(
            "Linea e blocchi",
            (
                OggettoDallaLinea("blocco davanti dalla linea", "blocco_davanti"),
                OggettoDallaLinea("blocco dietro dalla linea", "blocco_dietro"),
                FraDueOggetti("fra i due blocchi", "blocco_davanti", "blocco_dietro"),
                DimensioneDegliOggetti(
                    "inclinazione dei blocchi", "inclinazione_gradi",
                    (("davanti", "blocco_davanti"), ("dietro", "blocco_dietro")),
                ),
            ),
            dalla_scena=True,
        ),
        GruppoScheda(
            "Nei «pronti»",
            (
                MisuraAlMomento("ginocchio davanti", "pronti", "angolo interno ginocchio", "davanti"),
                MisuraAlMomento("ginocchio dietro", "pronti", "angolo interno ginocchio", "dietro"),
                MisuraAlMomento("anca davanti", "pronti", "flessione anca", "davanti"),
                MisuraAlMomento("anca dietro", "pronti", "flessione anca", "dietro"),
                MisuraAlMomento("inclinazione del busto", "pronti", "inclinazione busto"),
                MisuraAlMomento("tibia davanti", "pronti", "inclinazione tibia", "davanti"),
                MisuraAlMomento("tibia dietro", "pronti", "inclinazione tibia", "dietro"),
                MisuraAlMomento("coscia davanti", "pronti", "inclinazione coscia", "davanti"),
                MisuraAlMomento("coscia dietro", "pronti", "inclinazione coscia", "dietro"),
                MisuraAlMomento("caviglia davanti (tibia-piede)", "pronti", "angolo tibia-piede", "davanti"),
                MisuraAlMomento("caviglia dietro (tibia-piede)", "pronti", "angolo tibia-piede", "dietro"),
                DislivelloAlMomento("bacino sopra le spalle", "pronti", "anca", "spalla"),
                PuntoOltreLaLinea("spalle oltre la linea", "pronti", "spalla"),
            ),
        ),
        GruppoScheda(
            "Uscita dai blocchi",
            (
                TempoFraEventi("dal via al primo movimento", "via", "primo_movimento"),
                TempoFraEventi("dal via all'uscita", "via", "uscita"),
                MisuraAlMomento("inclinazione del busto", "uscita", "inclinazione busto"),
                VelocitaAlMomento("velocità del centro di massa", "uscita"),
                AngoloDellaVelocita("proiezione del centro di massa", "uscita"),
                MisuraAlMomento(
                    "anca della gamba di spinta", "uscita", "flessione anca", "davanti", "pronti"
                ),
                MisuraAlMomento(
                    "ginocchio della gamba di spinta", "uscita", "angolo interno ginocchio", "davanti",
                    "pronti",
                ),
                MisuraAlMomento(
                    "caviglia della gamba di spinta (tibia-piede)", "uscita", "angolo tibia-piede", "davanti",
                    "pronti",
                ),
                MisuraAlMomento(
                    "coscia della gamba libera", "uscita", "inclinazione coscia", "dietro", "pronti"
                ),
                MisuraAlMomento(
                    "inclinazione del corpo sulla gamba di spinta", "uscita", "inclinazione del corpo",
                    "davanti", "pronti",
                ),
                DifferenzaAlMomento(
                    "incidenza busto-tibia di spinta", "uscita", "inclinazione busto", "inclinazione tibia",
                    "davanti", "pronti",
                ),
            ),
        ),
        GruppoScheda(
            "Primi passi",
            (
                PrimiPassi(
                    4, "uscita",
                    (
                        ("piede davanti al CM", "piede davanti al centro di massa"),
                        ("tibia", "inclinazione tibia"), ("piede", "inclinazione piede"),
                        ("busto", "inclinazione busto"),
                        ("tibia allo stacco", "inclinazione tibia", "stacco"),
                        ("busto allo stacco", "inclinazione busto", "stacco"),
                        ("cosce allo stacco", SEPARAZIONE_CON_SEGNO, "stacco"),
                    ),
                ),
            ),
        ),
        GruppoScheda(
            MUSCOLI_DAL_MODELLO,
            (
                MuscoloAlMomento("bicipite femorale nei «pronti»", "bflh", "pronti"),
                MuscoloAlMomento("bicipite femorale all'uscita", "bflh", "uscita"),
            ),
            dal_modello=True,
        ),
    ),
)  # fmt: skip

_CORSA = TipoAnalisi(
    "corsa", "Corsa libera o lanciata", "Corsa", "passi, appoggi, voli, posizioni",
    serve=(
        "una camera di fianco, anche da lontano, o più in fila: la ripresa è libera",
        "i sensori dei piedi e del sacro, se ci sono",
        "le fotocellule, se ci sono",
    ),
    pronto=True,
    eventi=(EventoDelTipo("passi", "contatti e stacchi", CONTATTI_E_STACCHI, _PASSI),),
    muscoli=_MUSCOLI_DELLA_CORSA,
    angoli_sul_video=(
        "inclinazione busto", "angolo interno ginocchio", "inclinazione coscia", "inclinazione tibia",
        "inclinazione piede", "inclinazione del corpo",
    ),
    nome_scheda="Scheda della corsa",
    scheda=(
        GruppoScheda("Passi", (RiassuntoDeiPassi(),)),
        GruppoScheda(
            "Al contatto, in media",
            (
                MediaSuiPassi(
                    "piede davanti al centro di massa", "contatto", "piede davanti al centro di massa"
                ),
                MediaSuiPassi("ginocchio", "contatto", "angolo interno ginocchio"),
                MediaSuiPassi("inclinazione del busto", "contatto", "inclinazione busto"),
                MediaSuiPassi("coscia d'appoggio", "contatto", "inclinazione coscia"),
                MediaSuiPassi("coscia libera", "contatto", "inclinazione coscia", "libera"),
                SeparazioneSuiPassi("separazione delle cosce", "contatto"),
                MediaSuiPassi("tibia", "contatto", "inclinazione tibia"),
                MediaSuiPassi("piede", "contatto", "inclinazione piede"),
                MediaSuiPassi("anca", "contatto", "flessione anca"),
                MediaSuiPassi("inclinazione del corpo", "contatto", "inclinazione del corpo"),
            ),
        ),
        GruppoScheda("Nell'appoggio, in media", (GinocchioNellAppoggio("ginocchio"),)),
        GruppoScheda(
            "Allo stacco, in media",
            (
                MediaSuiPassi("flessione dell'anca", "stacco", "flessione anca"),
                MediaSuiPassi("ginocchio", "stacco", "angolo interno ginocchio"),
                MediaSuiPassi("coscia d'appoggio", "stacco", "inclinazione coscia"),
                MediaSuiPassi("coscia libera", "stacco", "inclinazione coscia", "libera"),
                SeparazioneSuiPassi("separazione delle cosce", "stacco"),
                MediaSuiPassi("tibia", "stacco", "inclinazione tibia"),
                MediaSuiPassi("inclinazione del corpo", "stacco", "inclinazione del corpo"),
            ),
        ),
        GruppoScheda("Destra e sinistra", (DestraESinistra("appoggio"),)),
        GruppoScheda(
            MUSCOLI_DAL_MODELLO,
            (
                MassimoDelMuscolo("bicipite femorale", "bflh", lati=True),
                MassimoDelMuscolo("retto femorale", "recfem"),
            ),
            dal_modello=True,
        ),
    ),
)  # fmt: skip

_OSTACOLI = TipoAnalisi(
    "ostacoli", "Ostacoli", "Corsa", "attacco, passaggio, ripresa",
    serve=(
        "una camera di fianco, che veda lo stacco, l'ostacolo e l'atterraggio",
        "il piano della corsa calibrato, per le distanze e per il margine sopra l'ostacolo",
        "gli ostacoli che si vedono, da mettere sul video con la loro altezza",
        "i sensori dei piedi e del sacro, se ci sono",
    ),
    pronto=True,
    eventi=(
        EventoDelTipo(
            "attacco", "stacco d'attacco", ("stacco d'attacco",),
            "il primo fotogramma in cui il piede di stacco ha lasciato terra, prima dell'ostacolo",
        ),
        EventoDelTipo(
            "atterraggio", "contatto dopo l'ostacolo", ("contatto dopo l'ostacolo",),
            "il primo fotogramma con il piede a terra dopo l'ostacolo",
        ),
        EventoDelTipo("passi", "contatti e stacchi fra gli ostacoli", CONTATTI_E_STACCHI, _PASSI),
    ),
    ripetuto=OggettoDelTipo(
        "ostacolo", "ostacolo", "ostacolo", "a terra, al piede dell'ostacolo, sotto la sbarra"
    ),
    muscoli=("psoas", "recfem", "bflh", "addlong", "glmax", "gasmed", "DELT1", "PECM1"),
    angoli_sul_video=(
        "inclinazione busto", "angolo interno ginocchio", "flessione anca", "inclinazione coscia",
        "inclinazione del corpo",
    ),
    nome_scheda="Scheda dell'ostacolo",
    scheda=(
        GruppoScheda(
            "Passaggio dell'ostacolo",
            (
                OstacoloDelPassaggio("ostacolo"),
                PiedeDallOstacolo("distanza di stacco", "attacco"),
                PiedeDallOstacolo("distanza di atterraggio", "atterraggio", dopo=True),
                TempoFraEventi("tempo di volo sull'ostacolo", "attacco", "atterraggio"),
                MargineSullOstacolo("centro di massa sopra l'ostacolo"),
                MisuraSullOstacolo("inclinazione del busto nel passaggio", "inclinazione busto"),
            ),
            dalla_scena=True,
        ),
        GruppoScheda(
            "Allo stacco e all'atterraggio",
            (
                MisuraAlMomento(
                    "ginocchio d'attacco, allo stacco", "attacco", "angolo interno ginocchio", "in aria"
                ),
                MisuraAlMomento("anca d'attacco, allo stacco", "attacco", "flessione anca", "in aria"),
                MisuraAlMomento("coscia d'attacco, allo stacco", "attacco", "inclinazione coscia", "in aria"),
                MisuraAlMomento(
                    "ginocchio di spinta, allo stacco", "attacco", "angolo interno ginocchio", "a terra"
                ),
                MisuraAlMomento(
                    "inclinazione del corpo, allo stacco", "attacco", "inclinazione del corpo", "a terra"
                ),
                MisuraAlMomento("inclinazione del busto, allo stacco", "attacco", "inclinazione busto"),
                MisuraAlMomento(
                    "ginocchio d'attacco, all'atterraggio", "atterraggio", "angolo interno ginocchio",
                    "a terra",
                ),
                MisuraAlMomento(
                    "inclinazione del corpo, all'atterraggio", "atterraggio", "inclinazione del corpo",
                    "a terra",
                ),
                MisuraAlMomento(
                    "inclinazione del busto, all'atterraggio", "atterraggio", "inclinazione busto"
                ),
            ),
        ),
        GruppoScheda(
            "Dopo l'ostacolo",
            (
                AppoggioDopo("appoggio dopo l'atterraggio", "atterraggio"),
                PassiDopo("lunghezza dei tre passi", 3, "atterraggio"),
                VelocitaPersa("velocità persa nel passaggio", "attacco", "atterraggio"),
            ),
        ),
    ),
)  # fmt: skip

_LUNGO_TRIPLO = TipoAnalisi(
    "lungo_triplo", "Lungo e triplo", "Salti", "ultimi passi, stacco, i tre balzi",
    serve=(
        "una camera di fianco all'asse di battuta, che veda gli ultimi passi e lo stacco",
        "il piano della corsa calibrato, per le distanze e le velocità",
        "l'asse di battuta, da mettere sul video",
        "per il triplo: una ripresa, o più camere in fila, che veda i tre balzi e l'atterraggio",
    ),
    pronto=True,
    eventi=(
        EventoDelTipo(
            "stacco", "stacco del salto", ("stacco del salto",),
            "il primo fotogramma in cui il piede di stacco ha lasciato l'asse",
        ),
        EventoDelTipo(
            "atterraggio", "atterraggio in buca (triplo)", ("atterraggio in buca",),
            "il primo fotogramma in cui i piedi toccano la sabbia: serve solo per i tre balzi del triplo",
            facoltativo=True,
        ),
        EventoDelTipo("passi", "contatti e stacchi degli ultimi passi", CONTATTI_E_STACCHI, _PASSI),
    ),
    oggetti=(
        OggettoDelTipo(
            "asse", "asse di battuta", "asse",
            "a terra, sul bordo dell'asse dalla parte della buca (la linea di stacco), in mezzo alla pedana",
        ),
    ),
    muscoli=("bflh", "recfem", "glmax", "gasmed", "DELT1", "DELT3", "psoas", "soleus"),
    angoli_sul_video=(
        "inclinazione busto", "angolo interno ginocchio", "inclinazione gamba", "inclinazione coscia",
        "inclinazione del corpo",
    ),
    nome_scheda="Scheda del salto",
    scheda=(
        GruppoScheda("Rincorsa", (UltimiPassi("ultimi due passi", 2, "stacco"),)),
        GruppoScheda(
            "Stacco",
            (
                PuntaDallOggetto("punta del piede e linea di stacco", "stacco", "asse"),
                AppoggioPrima("appoggio allo stacco", "stacco"),
                VelocitaInAvantiEInAlto("velocità del centro di massa", "stacco"),
                AngoloDellaVelocita("angolo di stacco", "stacco"),
                VelocitaPersaNellAppoggio("velocità persa nell'appoggio di stacco", "stacco"),
            ),
        ),
        GruppoScheda(
            "Angoli nell'appoggio di stacco",
            (
                NellAppoggioPrima("ginocchio al contatto", "stacco", "angolo interno ginocchio"),
                GinocchioNellAppoggioPrima("ginocchio", "stacco"),
                NellAppoggioPrima("gamba al contatto (anca-caviglia)", "stacco", "inclinazione gamba"),
                NellAppoggioPrima("inclinazione del corpo al contatto", "stacco", "inclinazione del corpo"),
                NellAppoggioPrima("busto al contatto", "stacco", "inclinazione busto"),
                NellAppoggioPrima("busto allo stacco", "stacco", "inclinazione busto", "stacco"),
                NellAppoggioPrima(
                    "coscia libera allo stacco", "stacco", "inclinazione coscia", "stacco", "libera"
                ),
                NellAppoggioPrima(
                    "inclinazione del corpo allo stacco", "stacco", "inclinazione del corpo", "stacco"
                ),
            ),
        ),
        GruppoScheda(
            "I tre balzi",
            (
                TreBalzi("lunghezze e proporzioni", "stacco", "atterraggio"),
                BalziDelTriplo("ogni balzo", "stacco"),
            ),
        ),
    ),
)  # fmt: skip

TIPI_DI_ANALISI: tuple[TipoAnalisi, ...] = (
    _BLOCCHI,
    _CORSA,
    _OSTACOLI,
    TipoAnalisi("staffetta", "Cambi della staffetta", "Corsa", "i due atleti nella zona, il testimone"),
    _LUNGO_TRIPLO,
    TipoAnalisi("alto", "Salto in alto", "Salti", "stacco e passaggio, in linea con l'asticella"),
    TipoAnalisi("asta", "Salto con l'asta", "Salti", "imbucata, stacco, asta, asticella"),
    TipoAnalisi(
        "giavellotto", "Giavellotto", "Lanci", "ultimi passi, puntello, rilascio", muscoli=_MUSCOLI_DEI_LANCI
    ),
    TipoAnalisi(
        "lanci_in_pedana", "Peso, disco, martello", "Lanci", "le fasi in pedana, il rilascio",
        muscoli=_MUSCOLI_DEI_LANCI,
    ),
    TipoAnalisi("bici", "Posizionamento in bici", "Corpo e posizione", "la pedalata sui rulli"),
    TipoAnalisi("misure_3d", "Misure e modello 3D", "Corpo e posizione", "l'atleta sulla pedana che gira"),
    TipoAnalisi(
        "posturale", "Analisi posturale", "Corpo e posizione", "foto ferme: allineamenti e simmetrie"
    ),
    TipoAnalisi(
        ANALISI_LIBERA, "Analisi libera", "Senza un tipo", "tutto il programma, senza proposte",
        serve=("un video, o più camere", "sensori e fotocellule, se ci sono"),
        pronto=True,
        angoli_sul_video=("inclinazione busto", "angolo interno ginocchio", "flessione anca"),
        muscoli=_MUSCOLI_DELLA_CORSA,
    ),
)  # fmt: skip
"""Nell'ordine in cui si mostrano."""

GRUPPI_DI_ANALISI: tuple[str, ...] = tuple(dict.fromkeys(tipo.gruppo for tipo in TIPI_DI_ANALISI))
"""I gruppi, nell'ordine in cui si mostrano."""

_PER_CHIAVE = {tipo.chiave: tipo for tipo in TIPI_DI_ANALISI}


def tipo_di_analisi(chiave: str) -> TipoAnalisi | None:
    """Il tipo con quella chiave; None se non c'è (una sessione scritta da un programma più recente)."""
    return _PER_CHIAVE.get(chiave)


def nome_del_tipo(chiave: str) -> str:
    """Il nome da mostrare: quello del tipo, o la chiave così com'è se il tipo non è noto."""
    tipo = tipo_di_analisi(chiave)
    return chiave if tipo is None else tipo.nome
