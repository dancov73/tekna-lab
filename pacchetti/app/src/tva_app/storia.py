"""Annulla e ripeti: le modifiche della sessione, un passo alla volta.

Dopo ogni modifica si tiene una copia della sessione com'era, in tre parti: il file di sessione senza
le tracce di punti ed eventi (poche righe di testo), quelle tracce così come sono, le sorgenti di
quel momento. Tracce e sorgenti non si copiano: chi le cambia (un punto toccato, una correzione
dell'orologio di un sensore) le sostituisce con un oggetto nuovo, e quello vecchio resta com'era. Così
la copia costa pochi millisecondi anche con migliaia di punti seguiti. Annullare rimette la copia
precedente; ripetere quella dopo. Una modifica nuova dopo un annulla cancella i passi da ripetere,
come in ogni programma.

Vale per tutto quello che entra nella sessione: punti, eventi, misure, disegni, calibrazioni,
sincronizzazioni, ritagli delle tracce, montaggio, scelte di visualizzazione salvate. Non per quello
che sta fuori: i file esportati, le impostazioni del programma, la prova B a confronto.

Lo scheletro che si adatta al video (`tva_core.scheletro`) resta fuori: è un calcolo, non una modifica del
coach. Non fa un passo da annullare; annullando resta quello che c'è, e la finestra lo rifà da sola sui punti
rimessi (vedi `Analisi.scheletro_da_rifare`).

Di ogni copia si tiene anche l'impronta di tutto quello che non è contenuto (camere, sensori,
sincronizzazioni, calibrazioni, modello, impostazioni): se fra due copie è uguale, sono cambiati
solo punti, eventi, misure, disegni, montaggio, visibilità, cronometri, i tratti da controllare dei
punti riconosciuti o gli oggetti della scena, e la finestra non va ricostruita: basta aggiornarla.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import numpy as np

from tva_app.controllo import VOCABOLARIO_SCHELETRO, VOCE_SCHELETRO, Analisi
from tva_core import RiferimentoTraccia, Sessione, Sorgente, TracciaDerivata, TracciaPunti
from tva_core.persistenza import sessione_in_dict

PASSI_MASSIMI = 100
"""Quante modifiche si possono annullare: oltre, le più vecchie si dimenticano."""
CONTENUTI = ("derivate", "misure", "disegni", "montaggio")
"""Le parti del file di sessione che la finestra rilegge a ogni aggiornamento: punti ed eventi, misure,
disegni, montaggio."""
PRESENTAZIONE_DEI_CONTENUTI = (
    "visibilita", "cronometri", "corpo", "atleta", "vettori", "riquadro_angoli", "quando_si_vede", "fascia",
    "pagella",
)  # fmt: skip
"""Lo stesso, fra le scelte di presentazione: anche i tratti da controllare dei punti riconosciuti,
l'atleta indicato alla rete, le frecce accese sui punti, il riquadro dei numeri, quando si vede ogni misura,
le immagini chiave della fascia e la pagella della rete (fotogrammi di prova e punti delle reti)."""
IMPOSTAZIONI_DEI_CONTENUTI = ("scena",)
"""Lo stesso, fra le impostazioni: gli oggetti della scena (`tva_app.oggetti`)."""


def _dello_scheletro(traccia: TracciaDerivata) -> bool:
    return isinstance(traccia, TracciaPunti) and traccia.vocabolario == VOCABOLARIO_SCHELETRO.id


def _senza_vuoti(valore: Any) -> Any:
    """Lo stesso valore senza le voci vuote dei dizionari: una scelta mai fatta e una lasciata vuota
    (per esempio i canali da mostrare, creati vuoti alla prima lettura) sono la stessa cosa."""
    if isinstance(valore, dict):
        puliti = {chiave: _senza_vuoti(v) for chiave, v in valore.items()}
        return {chiave: v for chiave, v in puliti.items() if v not in (None, {}, [])}
    if isinstance(valore, list):
        return [_senza_vuoti(v) for v in valore]
    return valore


def _gli_stessi(a: tuple | dict, b: tuple | dict) -> bool:
    """Gli stessi oggetti, non solo uguali, nello stesso ordine (e con gli stessi nomi)."""
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(valore is b[nome] for nome, valore in a.items())
    return len(a) == len(b) and all(x is y for x, y in zip(a, b, strict=True))


def _stesso_video(prima: Sessione, dopo: Sessione, id_video: str) -> bool:
    """Il video c'è in tutte e due, con gli stessi fotogrammi."""
    if id_video not in prima.sorgenti or id_video not in dopo.sorgenti:
        return False
    riferimento = RiferimentoTraccia(id_video, "video")
    return np.array_equal(prima.traccia(riferimento).pts, dopo.traccia(riferimento).pts)


@dataclass(frozen=True)
class Copia:
    sessione: str
    """Il file di sessione, senza le tracce di punti ed eventi."""
    derivate: tuple[TracciaDerivata, ...]
    """Le tracce di punti ed eventi di quel momento, così come sono."""
    sorgenti: dict[str, Sorgente]
    struttura: bytes = b""
    """L'impronta di tutto quello che non è contenuto: vedi `stessa_struttura`."""

    def uguale(self, altra: Copia) -> bool:
        return (
            self.sessione == altra.sessione
            and _gli_stessi(self.derivate, altra.derivate)
            and _gli_stessi(self.sorgenti, altra.sorgenti)
        )

    def stessa_struttura(self, altra: Copia) -> bool:
        """Fra le due copie cambiano solo i contenuti: stesse camere e sensori, stesse sincronizzazioni,
        calibrazioni e impostazioni."""
        return self.struttura == altra.struttura and _gli_stessi(self.sorgenti, altra.sorgenti)


class Storia:
    def __init__(self, analisi: Analisi):
        self.analisi = analisi
        self._attuale = self._copia()
        self._revisione = analisi.revisione
        self.indietro: list[Copia] = []
        self.avanti: list[Copia] = []
        self.solo_contenuti = False
        """Dopo un annulla o un ripeti: sono cambiati solo i contenuti, la finestra non va ricostruita."""

    def _copia(self) -> Copia:
        sessione = self.analisi.sessione
        dati = sessione_in_dict(sessione, con_derivate=False)
        # Lo scheletro non è una modifica: fuori dalla copia, le sue tracce, le sue lunghezze, il vocabolario.
        # Un dizionario nuovo: quello di `sessione_in_dict` è lo stesso della sessione viva, e toglierla da lì
        # faceva sparire lo scheletro appena adattato (risultava «da rifare», anche nel file salvato).
        dati["presentazione"] = {
            chiave: valore
            for chiave, valore in dati.get("presentazione", {}).items()
            if chiave != VOCE_SCHELETRO
        }
        dati["vocabolari"] = [
            v for v in dati.get("vocabolari", []) if v.get("id") != VOCABOLARIO_SCHELETRO.id
        ]
        testo = json.dumps(dati, separators=(",", ":"), default=str)
        resto = {chiave: valore for chiave, valore in dati.items() if chiave not in CONTENUTI}
        resto["presentazione"] = {
            chiave: valore
            for chiave, valore in dati.get("presentazione", {}).items()
            if chiave not in PRESENTAZIONE_DEI_CONTENUTI
        }
        resto["impostazioni"] = {
            chiave: valore
            for chiave, valore in dati.get("impostazioni", {}).items()
            if chiave not in IMPOSTAZIONI_DEI_CONTENUTI
        }
        struttura = json.dumps(_senza_vuoti(resto), sort_keys=True, separators=(",", ":"), default=str)
        # Sorgenti e tracce intere, anche le parti tagliate: il ritaglio sta nel testo e si riapplica.
        return Copia(
            testo,
            tuple(d for d in sessione.derivate_intere() if not _dello_scheletro(d)),
            sessione.sorgenti_intere(),
            hashlib.sha256(struttura.encode()).digest(),
        )

    @property
    def si_annulla(self) -> bool:
        return bool(self.indietro)

    @property
    def si_ripete(self) -> bool:
        return bool(self.avanti)

    def registra(self) -> bool:
        """Se la sessione è cambiata dall'ultima copia, quella copia diventa un passo da annullare."""
        if self.analisi.revisione == self._revisione:
            return False
        self._revisione = self.analisi.revisione
        nuova = self._copia()
        if nuova.uguale(self._attuale):
            return False  # segnata come modificata, ma uguale
        self.indietro.append(self._attuale)
        del self.indietro[:-PASSI_MASSIMI]
        self.avanti.clear()
        self._attuale = nuova
        return True

    def annulla(self) -> bool:
        if not self.indietro:
            return False
        self.avanti.append(self._attuale)
        self._ripristina(self.indietro.pop())
        return True

    def ripeti(self) -> bool:
        if not self.avanti:
            return False
        self.indietro.append(self._attuale)
        self._ripristina(self.avanti.pop())
        return True

    def _ripristina(self, copia: Copia) -> None:
        self.solo_contenuti = copia.stessa_struttura(self._attuale)
        self._attuale = copia
        prima = self.analisi.sessione
        scheletro = [d for d in prima.derivate.values() if _dello_scheletro(d)]
        voce = prima.presentazione.get(VOCE_SCHELETRO)
        self.analisi.ripristina(json.loads(copia.sessione), copia.sorgenti, copia.derivate)
        # Lo scheletro che c'era resta: se i punti rimessi sono altri, la finestra lo rifà.
        sessione = self.analisi.sessione
        if scheletro:
            sessione.vocabolari[VOCABOLARIO_SCHELETRO.id] = VOCABOLARIO_SCHELETRO
            for traccia in scheletro:
                with suppress(KeyError, ValueError):  # un video tolto, o ritagliato diversamente
                    sessione.imposta_derivata(traccia)
        # La voce (lunghezze e firma) vale solo per le camere rimaste com'erano: se un video è tornato o è
        # ritagliato in un altro modo, il suo scheletro manca o è a metà, e senza la voce si rifà.
        valide = {v: dati for v, dati in (voce or {}).items() if _stesso_video(prima, sessione, v)}
        if valide:
            sessione.presentazione[VOCE_SCHELETRO] = valide
        self.analisi.togli_gli_scheletri_senza_rete()  # annullato «Riconosci»: senza rete, niente scheletro
        self._revisione = self.analisi.revisione  # la copia rimessa non è una modifica nuova
