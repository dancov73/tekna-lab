"""Sessione di analisi: contenitore di sorgenti, agganci, timeline e tracce derivate (§3 della sessione 01).

Topologia degli agganci (§4): una sorgente di riferimento; ogni altra sorgente è agganciata
a una sola sorgente già agganciata. È un albero, senza cicli in v1. Il tempo master è
l'orologio del riferimento; le incertezze si sommano lungo la catena come varianze.

Le tracce derivate (punti, eventi) passano da `imposta_derivata`, che le valida contro la
traccia madre e il vocabolario. Le misure si conservano come ricette e si calcolano su richiesta.

Una sorgente può essere ritagliata (`imposta_ritaglio`): in `sorgenti` c'è allora la parte su cui si
lavora, e la registrazione intera resta da parte (`intera`), con i punti e gli eventi segnati fuori.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from tva_core.aggancio import Aggancio
from tva_core.antropometria import RicettaCentroDiMassa, centro_di_massa
from tva_core.calibrazione import (
    Calibrazione,
    ErroreCalibrazione,
    Piano,
    ProfiloOttico,
    RicettaCalibrazione,
    stima_calibrazione,
)
from tva_core.derivate import (
    VOCABOLARIO_MANUALE,
    RiferimentoTraccia,
    TracciaDerivata,
    TracciaPunti,
    Vocabolario,
)
from tva_core.disegni import Disegno
from tva_core.misure import Operazione, Ricetta, RiferimentoPiano, TracciaMisura, calcola
from tva_core.montaggio import Montaggio
from tva_core.orientamento import Orientamento
from tva_core.prospettiva import (
    TIPI_SENZA_PROSPETTIVA,
    Prospettiva,
    profondita,
    prospettiva_della_camera,
    verso_di_corsa,
)
from tva_core.provenienza import Valore
from tva_core.ritaglio import Ritaglio, dividi_derivata, ritaglia_sorgente, unisci_derivata
from tva_core.sorgente import Sorgente
from tva_core.tipi import ANALISI_LIBERA
from tva_core.tracce import Traccia, TracciaVideo


class ErroreTopologia(ValueError):
    pass


def _stessi(prima: tuple, ora: tuple) -> bool:
    """Le stesse cose, una per una e per identità (le tracce non si confrontano per valore: costa)."""
    return len(prima) == len(ora) and all(a is b for a, b in zip(prima, ora, strict=True))


@dataclass
class Sessione:
    id: str
    atleta: str | None = None
    prova: str | None = None
    sorgenti: dict[str, Sorgente] = field(default_factory=dict)
    riferimento: str | None = None
    agganci: dict[str, Aggancio] = field(default_factory=dict)
    t0_ns: Valore[int] | None = None
    """Origine della timeline master (per esempio lo sparo), sull'orologio del riferimento."""
    vocabolari: dict[str, Vocabolario] = field(default_factory=dict)
    derivate: dict[str, TracciaDerivata] = field(default_factory=dict)
    misure: dict[str, Ricetta] = field(default_factory=dict)
    orientamenti: dict[RiferimentoTraccia, Orientamento] = field(default_factory=dict)
    """Verso di corsa e verticale di ogni video, per angoli con segno e inclinazioni."""
    profili_ottici: dict[str, ProfiloOttico] = field(default_factory=dict)
    """Profilo ottico (livello 1) di ogni sorgente video: una copia di quello della libreria dei
    dispositivi, così l'analisi si rifà uguale. Si applica ai punti, mai al video."""
    calibrazioni: dict[tuple[RiferimentoTraccia, Piano], RicettaCalibrazione] = field(default_factory=dict)
    """Calibrazione di scena (entità 9): al massimo una per piano e per video."""
    punti_calcolati: dict[str, RicettaCentroDiMassa] = field(default_factory=dict)
    """Punti ricavati da altri punti, come il centro di massa: ricette, mai risultati salvati."""
    disegni: dict[str, Disegno] = field(default_factory=dict)
    """Linee, frecce, figure, testo e misure tracciate a mano sul video: presentazione, non dati."""
    montaggio: Montaggio | None = None
    """I pezzi del video da esportare; None: tutto il video della camera di riferimento."""
    presentazione: dict[str, Any] = field(default_factory=dict)
    """Scelte di visualizzazione dell'interfaccia (per esempio per quanto resta visibile un
    oggetto). Il motore le conserva senza interpretarle: non sono dati di misura."""
    impostazioni: dict[str, Any] = field(default_factory=dict)
    """Impostazioni degli strumenti di analisi (per esempio i marker da riconoscere). Il motore le
    conserva senza interpretarle; i campioni che producono portano nel metodo la loro descrizione."""
    campi_sconosciuti: dict[str, Any] = field(default_factory=dict)
    """Campi di un file di sessione più recente: ignorati ma conservati al salvataggio."""
    _calcolati: dict[tuple, tuple] = field(default_factory=dict, repr=False, compare=False)
    """I punti calcolati già fatti (il centro di massa, in pixel e in metri), finché le tracce da cui
    nascono sono le stesse: non fanno parte della sessione, non si salvano."""
    _prospettive: dict[RiferimentoTraccia, tuple] = field(default_factory=dict, repr=False, compare=False)
    """La prospettiva di ogni camera già calcolata, finché calibrazioni, profilo, ripresa, tipo e anche sono
    gli stessi: non fa parte della sessione, non si salva."""
    ritagli: dict[str, Ritaglio] = field(default_factory=dict)
    """La parte di ogni sorgente su cui si lavora (vedi `tva_core.ritaglio`); chi non c'è vale tutta."""
    per_l_analisi: Callable[[str], TracciaPunti | None] | None = field(
        default=None, repr=False, compare=False
    )
    """Chi dà, per una traccia di punti, quella su cui si misura, se è un'altra (lo scheletro che si adatta
    al video, con i punti del coach sopra); None, o se risponde None, la traccia com'è. Non si salva."""
    tipo_analisi: str = ANALISI_LIBERA
    """La chiave del tipo di analisi (vedi `tva_core.tipi`). Il motore la conserva com'è, anche se non
    la conosce: può venire da un programma più recente."""
    _intere: dict[str, Sorgente] = field(default_factory=dict, repr=False, compare=False)
    """La registrazione intera di ogni sorgente ritagliata: in `sorgenti` c'è la parte tenuta."""
    _nascoste: dict[str, TracciaDerivata] = field(default_factory=dict, repr=False, compare=False)
    """Per nome, i punti e gli eventi segnati nelle parti tagliate: tornano se il ritaglio si allarga."""
    _unite: dict[str, tuple] = field(default_factory=dict, repr=False, compare=False)
    """Le tracce intere già ricomposte (parte tenuta, parte nascosta, unione), finché le parti sono le
    stesse: chi le confronta per identità (annulla e ripeti) ritrova gli stessi oggetti."""

    def ordine_agganci(self) -> list[str]:
        """Sorgenti agganciate in ordine di catena: ognuna dopo quella a cui è agganciata."""
        ordinate: list[str] = []
        piazzate = {self.riferimento}
        restanti = dict(self.agganci)
        while restanti:
            pronte = [s for s, a in restanti.items() if a.riferimento in piazzate]
            if not pronte:
                raise ErroreTopologia(f"agganci non collegati al riferimento: {sorted(restanti)}")
            for sorgente in pronte:
                ordinate.append(sorgente)
                piazzate.add(sorgente)
                del restanti[sorgente]
        return ordinate

    def aggiungi_sorgente(self, sorgente: Sorgente) -> None:
        if sorgente.id in self.sorgenti:
            raise ValueError(f"sorgente già presente: {sorgente.id}")
        self.sorgenti[sorgente.id] = sorgente

    def imposta_riferimento(self, id_sorgente: str) -> None:
        self._richiedi(id_sorgente)
        if self.agganci:
            raise ErroreTopologia("il riferimento si sceglie prima di agganciare le altre sorgenti")
        self.riferimento = id_sorgente

    def agganciata(self, id_sorgente: str) -> bool:
        return id_sorgente == self.riferimento or id_sorgente in self.agganci

    def aggancia(self, id_sorgente: str, aggancio: Aggancio) -> None:
        self._richiedi(id_sorgente)
        self._richiedi(aggancio.riferimento)
        if self.riferimento is None:
            raise ErroreTopologia("manca la sorgente di riferimento")
        if id_sorgente == self.riferimento:
            raise ErroreTopologia("il riferimento non si aggancia")
        if not self.agganciata(aggancio.riferimento):
            raise ErroreTopologia(f"{aggancio.riferimento} non è ancora agganciata")
        if id_sorgente in self._catena(aggancio.riferimento):
            raise ErroreTopologia("l'aggancio creerebbe un ciclo")
        self.agganci[id_sorgente] = aggancio

    def da_master(self, id_sorgente: str, t_master_ns: np.ndarray | int) -> np.ndarray:
        """Tempo locale della sorgente per tempi master: l'inversa di `in_master`."""
        self._richiedi(id_sorgente)
        if not self.agganciata(id_sorgente):
            raise ErroreTopologia(f"{id_sorgente} non è agganciata")
        t = np.asarray(t_master_ns, dtype=np.int64)
        for corrente in reversed(self._catena(id_sorgente)[:-1]):
            t = self.agganci[corrente].inversa(t)
        return t

    def rimuovi_sorgente(self, id_sorgente: str) -> None:
        """Toglie una sorgente e il suo aggancio, se niente dipende da lei."""
        self._richiedi(id_sorgente)
        if id_sorgente == self.riferimento:
            raise ErroreTopologia("il riferimento non si toglie")
        appese = [s for s, a in self.agganci.items() if a.riferimento == id_sorgente]
        if appese:
            raise ErroreTopologia(f"altre sorgenti sono agganciate a {id_sorgente}: {sorted(appese)}")
        madri = {d.madre.sorgente for d in self.derivate.values()}
        madri |= {r.madre.sorgente for r in self.punti_calcolati.values()}
        if id_sorgente in madri:
            raise ErroreTopologia(f"ci sono tracce derivate da {id_sorgente}")
        self.agganci.pop(id_sorgente, None)
        del self.sorgenti[id_sorgente]
        self._intere.pop(id_sorgente, None)
        self.ritagli.pop(id_sorgente, None)

    def in_master(self, id_sorgente: str, t_locale_ns: np.ndarray | int) -> tuple[np.ndarray, np.ndarray]:
        """Tempo master e sua incertezza (deviazione standard, ns) di tempi locali della sorgente."""
        self._richiedi(id_sorgente)
        if not self.agganciata(id_sorgente):
            raise ErroreTopologia(f"{id_sorgente} non è agganciata")
        t = np.asarray(t_locale_ns, dtype=np.int64)
        varianza = np.zeros(t.shape, dtype=np.float64)
        corrente = id_sorgente
        while corrente != self.riferimento:
            aggancio = self.agganci[corrente]
            varianza = varianza + aggancio.incertezza_ns(t) ** 2
            t = aggancio.applica(t)
            corrente = aggancio.riferimento
        return t, np.sqrt(varianza)

    # ----------------------------------------------------------------------- tracce derivate

    def traccia(self, riferimento: RiferimentoTraccia) -> Traccia:
        self._richiedi(riferimento.sorgente)
        for traccia in self.sorgenti[riferimento.sorgente].tracce:
            if traccia.nome == riferimento.traccia:
                return traccia
        raise KeyError(f"traccia sconosciuta: {riferimento.sorgente}/{riferimento.traccia}")

    def imposta_derivata(self, derivata: TracciaDerivata) -> None:
        """Aggiunge una traccia derivata o sostituisce quella con lo stesso nome."""
        madre = self.traccia(derivata.madre)
        if not isinstance(madre, TracciaVideo):
            raise ValueError("per ora punti ed eventi si appoggiano solo a tracce video")
        if isinstance(derivata, TracciaPunti):
            vocabolario = self.vocabolari.get(derivata.vocabolario)
            if vocabolario is None:
                raise KeyError(f"vocabolario non dichiarato: {derivata.vocabolario}")
            if derivata.punto not in vocabolario.punti:
                raise ValueError(f"{derivata.punto!r} non è nel vocabolario {vocabolario.id}")
            if derivata.fisso != (derivata.punto in vocabolario.fissi):
                raise ValueError(f"{derivata.punto!r}: fisso o mobile come dice il vocabolario")
        fuori = np.setdiff1d(derivata.pts, madre.pts)
        if len(fuori):
            raise ValueError(f"{derivata.nome}: frame inesistenti nella madre ({fuori[:5].tolist()}…)")
        precedente = self.derivate.get(derivata.nome)
        cambia = precedente is not None and (
            type(precedente) is not type(derivata) or precedente.madre != derivata.madre
        )
        if cambia and self._usata(derivata.nome):
            raise ValueError(f"{derivata.nome} è usata da una misura: non può cambiare tipo né video")
        self.derivate[derivata.nome] = derivata

    def rimuovi_derivata(self, nome: str) -> None:
        if usata_da := self._usata(nome):
            raise ValueError(f"{nome} è usata dalle misure {usata_da}")
        del self.derivate[nome]
        self._nascoste.pop(nome, None)  # anche quello che il ritaglio teneva da parte
        self._unite.pop(nome, None)

    # ----------------------------------------------------------------------- ritaglio delle tracce

    def intera(self, id_sorgente: str) -> Sorgente:
        """Tutta la registrazione di una sorgente, anche se è ritagliata."""
        self._richiedi(id_sorgente)
        return self._intere.get(id_sorgente, self.sorgenti[id_sorgente])

    def sorgenti_intere(self) -> dict[str, Sorgente]:
        """Le sorgenti come sono nei file, nello stesso ordine: è quello che si salva."""
        return {id_: self._intere.get(id_, sorgente) for id_, sorgente in self.sorgenti.items()}

    def derivate_intere(self) -> list[TracciaDerivata]:
        """Le tracce di punti ed eventi con anche quello che sta nelle parti tagliate: è quello che si
        salva. Senza ritagli sono le tracce stesse."""
        intere = []
        for nome, derivata in self.derivate.items():
            nascosta = self._nascoste.get(nome)
            if nascosta is None:
                intere.append(derivata)
                continue
            fatta = self._unite.get(nome)
            if fatta is None or fatta[0] is not derivata or fatta[1] is not nascosta:
                fatta = self._unite[nome] = (derivata, nascosta, unisci_derivata(derivata, nascosta))
            intere.append(fatta[2])
        return intere

    def fuori_ritaglio(self) -> int:
        """Quanti punti ed eventi stanno nelle parti tagliate, da parte."""
        return sum(len(nascosta.pts) for nascosta in self._nascoste.values())

    def imposta_ritaglio(self, id_sorgente: str, ritaglio: Ritaglio | None) -> None:
        """La parte della sorgente su cui lavorare; None (o un ritaglio senza estremi) la rimette
        intera. ValueError, senza cambiare nulla, se di una traccia non resterebbe quasi nulla.

        I punti e gli eventi dei frame tagliati passano da parte, quelli dei frame tornati rientrano."""
        self._richiedi(id_sorgente)
        intera = self.intera(id_sorgente)
        if ritaglio is not None and ritaglio.intero:
            ritaglio = None
        ritagliata = intera if ritaglio is None else ritaglia_sorgente(intera, ritaglio)
        # Prima tutto torna intero, poi si taglia da capo: i due passi sono semplici e sempre giusti.
        self.sorgenti[id_sorgente] = intera
        self._intere.pop(id_sorgente, None)
        self.ritagli.pop(id_sorgente, None)
        for nome in [n for n, d in self._nascoste.items() if d.madre.sorgente == id_sorgente]:
            nascosta = self._nascoste.pop(nome)
            self._unite.pop(nome, None)
            if nome in self.derivate:
                self.derivate[nome] = unisci_derivata(self.derivate[nome], nascosta)
        if ritaglio is not None:
            self.sorgenti[id_sorgente] = ritagliata
            self._intere[id_sorgente] = intera
            self.ritagli[id_sorgente] = ritaglio
            for traccia in ritagliata.tracce:
                if not isinstance(traccia, TracciaVideo):
                    continue
                madre = RiferimentoTraccia(id_sorgente, traccia.nome)
                primo, ultimo = int(traccia.pts[0]), int(traccia.pts[-1])
                for nome, derivata in list(self.derivate.items()):
                    if derivata.madre != madre:
                        continue
                    dentro, fuori = dividi_derivata(derivata, primo, ultimo)
                    if fuori is not None:
                        self.derivate[nome] = dentro
                        self._nascoste[nome] = fuori
        self._calcolati.clear()

    def sostituisci_sorgente(self, sorgente: Sorgente) -> None:
        """Al posto di una sorgente la sua versione nuova, intera (per esempio con l'orologio
        corretto). Il ritaglio resta, se con i tempi nuovi lascia ancora qualcosa."""
        self._richiedi(sorgente.id)
        ritaglio = self.ritagli.get(sorgente.id)
        self.imposta_ritaglio(sorgente.id, None)
        self.sorgenti[sorgente.id] = sorgente
        if ritaglio is not None:
            with suppress(ValueError):  # con i tempi nuovi non resterebbe nulla: resta intera
                self.imposta_ritaglio(sorgente.id, ritaglio)

    def tempi_locali(self, derivata: TracciaDerivata) -> np.ndarray:
        """Tempo locale (ns, orologio della sorgente madre) di ogni campione della derivata."""
        madre = self.traccia(derivata.madre)
        return madre.tempi_ns[np.searchsorted(madre.pts, derivata.pts)]

    def imposta_punto_calcolato(self, nome: str, ricetta: RicettaCentroDiMassa) -> None:
        if nome in self.derivate:
            raise ValueError(f"{nome} è già una traccia di punti toccati")
        if not isinstance(self.traccia(ricetta.madre), TracciaVideo):
            raise ValueError("il centro di massa si calcola sui punti di un video")
        self.punti_calcolati[nome] = ricetta

    def calcola_punto(self, nome: str) -> TracciaPunti:
        return self._calcolato(nome)

    def _calcolato(self, nome: str, calibrazione: Calibrazione | None = None) -> TracciaPunti:
        """Un punto calcolato (il centro di massa), in pixel oppure in metri sul piano: lì si ricalcola
        dai punti già in metri, perché la media pesata va fatta sul piano. Lo chiedono tante misure a
        ogni modifica: si rifà solo quando cambia una delle tracce da cui nasce, la ricetta o il piano.
        Le tracce non si modificano mai, si sostituiscono: basta guardare se sono le stesse."""
        ricetta = self.punti_calcolati[nome]
        usate = tuple(self.per_le_misure(traccia) for traccia in sorted(ricetta.tracce.values()))
        profilo = None if calibrazione is None else calibrazione.profilo
        chiave = (nome, None if calibrazione is None else calibrazione.omografia.tobytes())
        prospettiva = None if calibrazione is None else self.prospettiva_del_piano(calibrazione)
        voce = self._calcolati.get(chiave)
        if (
            voce is not None
            and voce[0] is ricetta
            and voce[1] is profilo
            and voce[4] is prospettiva
            and len(voce[2]) == len(usate)
            and all(a is b for a, b in zip(voce[2], usate, strict=True))
        ):
            return voce[3]
        punti = {t.nome: t for t in usate if isinstance(t, TracciaPunti)}
        if calibrazione is not None:
            punti = {n: self.sul_piano(t, calibrazione) for n, t in punti.items()}
        risultato = centro_di_massa(nome, ricetta, punti)
        if len(self._calcolati) > 16:
            self._calcolati.clear()  # piani di prima
        self._calcolati[chiave] = (ricetta, profilo, usate, risultato, prospettiva)
        return risultato

    def _madre_di(self, nome: str) -> RiferimentoTraccia:
        """Il video a cui appartiene una traccia di punti, senza calcolarla."""
        if nome in self.punti_calcolati:
            return self.punti_calcolati[nome].madre
        return self.traccia_punti(nome).madre

    def traccia_punti(self, nome: str) -> TracciaPunti:
        """Una traccia di punti toccati oppure calcolati, quella su cui si misura (`per_l_analisi`)."""
        if nome in self.punti_calcolati:
            return self.calcola_punto(nome)
        traccia = self.per_le_misure(nome)
        if not isinstance(traccia, TracciaPunti):
            raise KeyError(f"{nome} non è una traccia di punti della sessione")
        return traccia

    def per_le_misure(self, nome: str) -> TracciaDerivata | None:
        """La traccia su cui si misura (`per_l_analisi`), o quella com'è; None se non c'è."""
        if self.per_l_analisi is not None:
            traccia = self.per_l_analisi(nome)
            if traccia is not None:
                return traccia
        return self.derivate.get(nome)

    def imposta_misura(self, nome: str, ricetta: Ricetta) -> None:
        madri = set()
        for ingrediente in ricetta.ingredienti:
            if ingrediente in self.punti_calcolati:
                madri.add(self.punti_calcolati[ingrediente].madre)
            elif isinstance(self.derivate.get(ingrediente), TracciaPunti):
                madri.add(self.derivate[ingrediente].madre)
            else:
                raise KeyError(f"{ingrediente} non è una traccia di punti della sessione")
        if len(madri) != 1:
            raise ValueError("gli ingredienti di una misura devono venire dallo stesso video")
        self.misure[nome] = ricetta

    def imposta_orientamento(self, madre: RiferimentoTraccia, orientamento: Orientamento) -> None:
        if not isinstance(self.traccia(madre), TracciaVideo):
            raise ValueError("l'orientamento si dichiara per una traccia video")
        self.orientamenti[madre] = orientamento

    # ----------------------------------------------------------------------- calibrazione

    def imposta_calibrazione(self, ricetta: RicettaCalibrazione) -> None:
        if not isinstance(self.traccia(ricetta.madre), TracciaVideo):
            raise ValueError("la calibrazione si fa sui punti di un video")
        self.calibrazioni[(ricetta.madre, ricetta.piano)] = ricetta

    def imposta_profilo_ottico(self, id_sorgente: str, profilo: ProfiloOttico | None) -> None:
        """Il profilo ottico del video; None lo toglie. Deve valere per la sua risoluzione."""
        self._richiedi(id_sorgente)
        if profilo is None:
            self.profili_ottici.pop(id_sorgente, None)
            return
        for traccia in self.sorgenti[id_sorgente].tracce:
            if isinstance(traccia, TracciaVideo) and not profilo.vale_per(traccia.larghezza, traccia.altezza):
                raise ValueError(
                    f"il profilo è per {profilo.larghezza}×{profilo.altezza}, "
                    f"il video è {traccia.larghezza}×{traccia.altezza}"
                )
        self.profili_ottici[id_sorgente] = profilo

    def _corretta(self, traccia: TracciaPunti) -> TracciaPunti:
        """I punti di un video senza la distorsione dell'obiettivo, se c'è il profilo ottico."""
        profilo = self.profili_ottici.get(traccia.madre.sorgente)
        if profilo is None or not len(traccia):
            return traccia
        return replace(traccia, xy=profilo.correggi(traccia.xy))

    def calibrazione(self, madre: RiferimentoTraccia, piano: Piano) -> Calibrazione | None:
        """La calibrazione del piano, stimata dai riferimenti; None se non c'è la ricetta."""
        ricetta = self.calibrazioni.get((madre, piano))
        if ricetta is None:
            return None
        punti = {n: t for n, t in self.derivate.items() if isinstance(t, TracciaPunti)}
        return stima_calibrazione(ricetta, punti, self.profili_ottici.get(madre.sorgente))

    def piano_della_misura(self, nome: str) -> Piano | None:
        """Il piano su cui si calcola la misura: None è il piano dell'immagine, in pixel.

        Parametro "piano" della ricetta: "immagine", "terreno" o "piano di moto". Senza, si usa il
        piano di moto se è calibrato: il terreno va chiesto, perché vale solo per punti al suolo.
        """
        ricetta = self.misure[nome]
        richiesto = ricetta.parametri.get("piano")
        if richiesto == "immagine":
            return None
        if richiesto is not None:
            return Piano(richiesto)
        madre = self._madre_di(ricetta.ingredienti[0])
        if (madre, Piano.MOTO) not in self.calibrazioni:
            return None
        try:
            self.calibrazione(madre, Piano.MOTO)
        except ErroreCalibrazione:
            return None  # calibrazione da completare: intanto le misure restano in pixel
        return Piano.MOTO

    def traccia_sul_piano(self, nome: str, calibrazione: Calibrazione) -> TracciaPunti:
        """Una traccia di punti (anche calcolata, come il centro di massa) in metri sul piano."""
        return self._tracce_sul_piano((nome,), calibrazione)[0]

    def _tracce_sul_piano(
        self, ingredienti: tuple[str, ...], calibrazione: Calibrazione
    ) -> list[TracciaPunti]:
        tracce = []
        for nome in ingredienti:
            if nome in self.punti_calcolati:
                # Il centro di massa si ricalcola dai punti in metri: la media pesata va fatta sul piano.
                tracce.append(self._calcolato(nome, calibrazione))
            else:
                tracce.append(self.sul_piano(self.traccia_punti(nome), calibrazione))
        return tracce

    # ----------------------------------------------------------------------- la prospettiva

    def sul_piano(self, traccia: TracciaPunti, calibrazione: Calibrazione) -> TracciaPunti:
        """Una traccia di punti in metri sul piano calibrato. Sul piano della corsa i punti del corpo del lato
        vicino e del lato lontano tornano sul loro piano, se si sa dov'è la camera (`tva_core.prospettiva`):
        è l'unico posto da cui passano misure, centro di massa e tracce in metri. I punti fissi e quelli della
        scena (riferimenti, oggetti, punti liberi) restano dove sono: stanno davvero sul piano."""
        if not len(traccia):
            return traccia
        xy = calibrazione.in_metri(traccia.xy)
        if not traccia.fisso and traccia.vocabolario == VOCABOLARIO_MANUALE.id:
            prospettiva = self.prospettiva_del_piano(calibrazione)
            if prospettiva is not None:
                xy = prospettiva.nello_spazio(xy, profondita(traccia.punto, prospettiva.verso))
        return replace(traccia, xy=xy)

    def prospettiva_del_piano(self, calibrazione: Calibrazione) -> Prospettiva | None:
        """La prospettiva da usare con una calibrazione: solo sul piano della corsa."""
        if calibrazione.ricetta.piano is not Piano.MOTO:
            return None  # sul terreno stanno i piedi a terra, e altezze non ce ne sono
        return self.prospettiva(calibrazione.ricetta.madre)

    def prospettiva(self, madre: RiferimentoTraccia) -> Prospettiva | None:
        """Dove sta la camera di un video per correggere la prospettiva; None se non si sa."""
        return self.stato_della_prospettiva(madre)[0]

    def stato_della_prospettiva(self, madre: RiferimentoTraccia) -> tuple[Prospettiva | None, str]:
        """La prospettiva di un video e il messaggio per il coach (vuoto se c'è e nessuna fonte è stata
        scartata). La camera si rifà solo quando cambiano le calibrazioni dei due piani, i loro riferimenti,
        il profilo ottico, la ripresa o il tipo di analisi; il verso di corsa quando cambiano le anche."""
        if self.tipo_analisi in TIPI_SENZA_PROSPETTIVA:
            return None, "in questa analisi l'atleta non corre di fianco: la prospettiva non si corregge"
        moto_r = self.calibrazioni.get((madre, Piano.MOTO))
        if moto_r is None:
            return None, "serve il piano della corsa calibrato"
        terreno_r = self.calibrazioni.get((madre, Piano.TERRENO))
        riferimenti = tuple(
            self.derivate.get(r.traccia)
            for ricetta in (moto_r, terreno_r)
            if ricetta
            for r in ricetta.riferimenti
        )
        anche = tuple(
            t for t in self.derivate.values()
            if isinstance(t, TracciaPunti) and t.madre == madre and t.vocabolario == VOCABOLARIO_MANUALE.id
            and t.punto in ("anca dx", "anca sx") and not t.fisso
        )  # fmt: skip
        profilo = self.profili_ottici.get(madre.sorgente)
        ripresa = dict(self.impostazioni.get("ripresa", {}).get(madre.sorgente, {}))
        firma = (moto_r, terreno_r, profilo, *riferimenti)
        voce = self._prospettive.get(madre)
        stessa_camera = (
            voce is not None
            and voce[1] == ripresa
            and voce[2] == self.tipo_analisi
            and _stessi(voce[0], firma)
        )
        if stessa_camera and _stessi(voce[3], anche):
            return voce[5]
        try:
            moto = self.calibrazione(madre, Piano.MOTO)
        except ErroreCalibrazione:
            moto = None
        if stessa_camera:
            camera = voce[4]
        else:
            terreno = None
            if terreno_r is not None:
                with suppress(ErroreCalibrazione):
                    terreno = self.calibrazione(madre, Piano.TERRENO)
            video = self.traccia(madre)
            larghezza, altezza = getattr(video, "larghezza", 0), getattr(video, "altezza", 0)
            camera = (None, "serve il piano della corsa calibrato")
            if moto is not None and larghezza and altezza:
                camera = prospettiva_della_camera(moto, terreno, larghezza, altezza, ripresa=ripresa)
        risultato = camera
        if camera[0] is not None and moto is not None and anche:
            # Il bacino di ogni fotogramma, la media delle anche che ci sono: come il modello decide se
            # girare l'atleta.
            per_frame: dict[int, list[float]] = {}
            for traccia in anche:
                for pts, x in zip(traccia.pts, moto.in_metri(traccia.xy)[:, 0], strict=True):
                    per_frame.setdefault(int(pts), []).append(float(x))
            verso = verso_di_corsa(np.array([np.mean(per_frame[pts]) for pts in sorted(per_frame)]))
            if verso != camera[0].verso:
                risultato = (replace(camera[0], verso=verso), camera[1])
        if voce is not None and voce[5] == risultato:
            risultato = voce[5]  # lo stesso oggetto: chi lo tiene in memoria per identità non rifà niente
        self._prospettive[madre] = (firma, ripresa, self.tipo_analisi, anche, camera, risultato)
        return risultato

    def calcola_misura(self, nome: str) -> TracciaMisura:
        ricetta = self.misure[nome]
        madre = self._madre_di(ricetta.ingredienti[0])
        video = self.traccia(madre)
        piano = self.piano_della_misura(nome)
        if piano is None:
            # Nel piano dell'immagine si misura sui punti senza la distorsione dell'obiettivo.
            tracce = [self._corretta(self.traccia_punti(i)) for i in ricetta.ingredienti]
            orientamento = self.orientamenti.get(madre)
            return calcola(nome, ricetta, tracce, orientamento, video.rotazione_gradi, frame_madre=video.pts)
        if piano is Piano.TERRENO and ricetta.operazione in (
            Operazione.INCLINAZIONE,
            Operazione.DISTANZA_IN_ALTO,
        ):
            raise ErroreCalibrazione(f"{nome}: sul terreno non ci sono altezze né verticale")
        calibrazione = self.calibrazione(madre, piano)
        if calibrazione is None:
            raise ErroreCalibrazione(f"{nome}: manca la calibrazione del {piano}")
        tracce = self._tracce_sul_piano(ricetta.ingredienti, calibrazione)
        riferimento = RiferimentoPiano(str(piano), calibrazione.provenienza)
        return calcola(nome, ricetta, tracce, frame_madre=video.pts, piano=riferimento)

    def _usata(self, nome_derivata: str) -> list[str]:
        misure = [m for m, r in self.misure.items() if nome_derivata in r.ingredienti]
        return sorted(misure)

    # ----------------------------------------------------------------------- interni

    def _catena(self, id_sorgente: str) -> list[str]:
        catena = [id_sorgente]
        while catena[-1] in self.agganci:
            catena.append(self.agganci[catena[-1]].riferimento)
        return catena

    def _richiedi(self, id_sorgente: str) -> None:
        if id_sorgente not in self.sorgenti:
            raise KeyError(f"sorgente sconosciuta: {id_sorgente}")
