"""Salvataggio e riapertura della sessione di analisi (§15.6 della sessione 01).

Alla riapertura ogni sorgente passa dal controllo rapido (dimensione e data di modifica) e,
se non torna, dalla verifica completa dell'hash. Una sorgente spostata si ricollega indicando
il nuovo percorso: l'hash deve coincidere.

Se il file manca ma la sua tabella dei PTS è in cache, la sessione si apre lo stesso: la
timeline funziona, i frame non si vedono finché il file non viene ricollegato.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path, PureWindowsPath
from typing import Any

import numpy as np

from tva_core import (
    ErroreFormato,
    ImprontaFile,
    Sessione,
    Sorgente,
    controlla_intestazione,
    impronta_da_dict,
    sessione_da_dict,
    sessione_in_dict,
    sorgente_da_dict,
)
from tva_io.fotocellule import IMPORTATORE_FOTOCELLULE, rileggi_fotocellule
from tva_io.impronta import StatoSorgente, verifica_file
from tva_io.scrittura import scrivi_testo
from tva_io.segnali import rileggi_segnale
from tva_io.tekna_cam_lab import IMPORTATORE_LAB, rileggi_flusso_lab
from tva_io.video import cartella_cache_predefinita, file_cache_pts, leggi_tabella_pts
from tva_io.witmotion import IMPORTATORE_WITMOTION, rileggi_wplay


@dataclass(frozen=True)
class SessioneAperta:
    sessione: Sessione
    stati: dict[str, StatoSorgente]
    """Stato di ogni sorgente dopo la verifica: INTEGRA oppure MANCANTE (aperta dalla cache)."""


class ErroreSorgente(Exception):
    """Sorgenti che non si possono ricostruire: vanno ricollegate."""

    def __init__(self, problemi: dict[str, str]):
        self.problemi = problemi
        super().__init__("; ".join(f"{id_}: {motivo}" for id_, motivo in problemi.items()))


def salva_sessione(sessione: Sessione, percorso: Path) -> None:
    """Scrittura atomica: un file temporaneo accanto, poi la sostituzione."""
    percorso = Path(percorso)
    testo = json.dumps(sessione_in_dict(sessione), indent=2, ensure_ascii=False)
    scrivi_testo(percorso, testo + "\n")


def apri_sessione(
    percorso: Path,
    *,
    ricollega: dict[str, Path] | None = None,
    cartella_cache: Path | None = None,
) -> SessioneAperta:
    dati = json.loads(Path(percorso).read_text(encoding="utf-8"))
    controlla_intestazione(dati)
    cache = cartella_cache or cartella_cache_predefinita()
    nuovi_percorsi = {id_: Path(p).expanduser().resolve() for id_, p in (ricollega or {}).items()}

    sorgenti: dict[str, Sorgente] = {}
    stati: dict[str, StatoSorgente] = {}
    problemi: dict[str, str] = {}
    for voce in dati["sorgenti"]:
        id_ = voce["id"]
        attesa = impronta_da_dict(voce["impronta"])
        ricollegata = id_ in nuovi_percorsi
        file = nuovi_percorsi.get(id_, Path(voce["percorso"]))

        stato = None
        if not ricollegata and not file.is_file():
            # Il file non è più dov'era: la cartella è stata spostata, o la sessione viene da un altro
            # computer (anche da Windows a Linux e viceversa). Se accanto alla sessione ce n'è uno con lo
            # stesso nome ed è proprio quello (stesso contenuto), si prende senza chiedere.
            accanto = Path(percorso).parent / PureWindowsPath(voce["percorso"]).name
            if verifica_file(accanto, attesa, completa=True) is StatoSorgente.INTEGRA:
                file, stato = accanto.resolve(), StatoSorgente.INTEGRA
        if stato is None:
            # La data di modifica di una copia cambia: un file ricollegato si verifica sempre per intero.
            stato = verifica_file(file, attesa, completa=ricollegata)
            if stato is StatoSorgente.MODIFICATA:
                stato = verifica_file(file, attesa, completa=True)
        if stato is StatoSorgente.DIVERSA:
            problemi[id_] = f"{file} non è il file importato (hash diverso)"
            continue
        if stato is StatoSorgente.MANCANTE and voce.get("tipo") == "segnale":
            problemi[id_] = f"{file} non trovato: i valori del segnale stanno nel file, va ricollegato"
            continue
        if stato is StatoSorgente.MANCANTE and not file_cache_pts(cache, attesa.sha256).is_file():
            problemi[id_] = f"{file} non trovato e tabella dei PTS non in cache: va ricollegato"
            continue

        impronta = attesa
        if stato is StatoSorgente.INTEGRA:
            info = file.stat()
            impronta = ImprontaFile(attesa.sha256, info.st_size, info.st_mtime_ns)

        def carica_pts(sorgente: Sorgente, traccia: dict[str, Any], file: Path = file):
            if traccia["tipo"] == "segnale":
                if sorgente.importazione.get("importatore") == IMPORTATORE_WITMOTION:
                    return rileggi_wplay(sorgente, file)
                if sorgente.importazione.get("importatore") == IMPORTATORE_LAB:
                    return rileggi_flusso_lab(sorgente, file)
                if sorgente.importazione.get("importatore") == IMPORTATORE_FOTOCELLULE:
                    return rileggi_fotocellule(sorgente, file)
                return rileggi_segnale(sorgente, file)
            tabella = leggi_tabella_pts(file, sorgente.impronta.sha256, cache)
            if tabella.time_base != Fraction(traccia["time_base"]):
                raise ErroreFormato(f"{sorgente.id}: time base diverso da quello salvato")
            return tabella.pts, tabella.chiave

        sorgenti[id_] = sorgente_da_dict(voce, carica_pts, percorso=file, impronta=impronta)
        stati[id_] = stato

    if problemi:
        raise ErroreSorgente(problemi)
    return SessioneAperta(sessione_da_dict(dati, sorgenti), stati)


# --------------------------------------------------------------------------- solo la scena

_VOCI_PER_LA_SCENA = (
    "formato", "versione", "id", "tipo_analisi", "vocabolari", "profili_ottici",
)  # fmt: skip


def leggi_per_la_scena(percorso: Path) -> Sessione:
    """Di una sessione salvata, solo quello che serve a prenderne la scena: i video con la loro grandezza, la
    ripresa, gli oggetti, il verso di corsa, i profili ottici e le calibrazioni con i clic dei riferimenti.

    Non cerca i video e non li controlla: la scena si prende anche da un lavoro il cui video è stato spostato
    o cancellato. Per questo i tempi dei fotogrammi qui non sono quelli veri, e niente di quello che riguarda
    l'atleta (punti, eventi, misure, nome) viene letto. ValueError se non è una sessione che si capisce."""
    try:
        dati = json.loads(Path(percorso).read_text(encoding="utf-8"))
        if not isinstance(dati, dict):
            raise ErroreFormato("non è un file di sessione")
        controlla_intestazione(dati)
        sorgenti = [voce for voce in dati["sorgenti"] if voce["tipo"] == "video"]
        camere = {voce["id"] for voce in sorgenti}
        servono = {r["traccia"] for voce in dati.get("calibrazioni", []) for r in voce["riferimenti"]}
        impostazioni = dati.get("impostazioni") or {}
        solo_la_scena = {
            **{voce: dati[voce] for voce in _VOCI_PER_LA_SCENA if voce in dati},
            "sorgenti": sorgenti,
            "impostazioni": {v: impostazioni[v] for v in ("scena", "ripresa") if v in impostazioni},
            "derivate": [
                # Un riferimento è fermo: del suo clic basta il posto, e il fotogramma qui è il primo.
                {**voce, "pts": [0] * len(voce["pts"][:1]), "x": voce["x"][:1], "y": voce["y"][:1],
                 "provenienze": voce["provenienze"][:1], "metodi": voce["metodi"][:1]}
                for voce in dati.get("derivate", [])
                if voce["nome"] in servono and voce["madre"]["sorgente"] in camere
            ],
        }  # fmt: skip
        for voce in ("orientamenti", "calibrazioni"):
            solo_la_scena[voce] = [x for x in dati.get(voce, []) if x["madre"]["sorgente"] in camere]

        def fotogrammi_finti(_sorgente: Sorgente, traccia: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
            quanti = int(traccia["frame"])
            return np.arange(quanti, dtype=np.int64), np.ones(quanti, dtype=bool)

        lette = {}
        for voce in sorgenti:
            solo_video = [t for t in voce.get("tracce", []) if t["tipo"] == "video"]
            lette[voce["id"]] = sorgente_da_dict({**voce, "tracce": solo_video}, fotogrammi_finti)
        return sessione_da_dict(solo_la_scena, lette)
    except (KeyError, TypeError, AttributeError, IndexError) as errore:
        raise ErroreFormato(f"la scena non si legge ({errore})") from errore
