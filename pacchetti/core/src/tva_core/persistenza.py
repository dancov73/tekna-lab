"""Sessione di analisi ↔ JSON K3iron versionato (§15.6 della sessione 01).

Il motore converte il modello in dizionari; leggere e scrivere i file, e ritrovare le
sorgenti sul disco, spetta a `tva_io`.

Cosa si salva e cosa no:
- le sorgenti come riferimento al file (percorso e impronta), con metadati e dichiarazioni;
- le tracce come descrizione; la tabella dei PTS è ricostruibile e sta nella cache;
- gli agganci come coppie di tempi più la soglia di deriva: alla riapertura si ricalcolano,
  così restano correggibili;
- punti ed eventi con la loro provenienza campione per campione, e i vocabolari dichiarati;
- le misure come ricette: il risultato si ricalcola sempre dai punti;
- i ritagli come estremi sull'orologio di ogni sorgente: sorgenti, punti ed eventi si scrivono
  sempre interi, anche la parte tagliata, e alla riapertura il ritaglio si riapplica;
- il tipo di analisi come chiave (dalla 0.15): un file che non lo dice è un'analisi libera.

Versione "maggiore.minore": una minore più recente si legge ignorando i campi nuovi, che però
si conservano e si riscrivono al salvataggio; una maggiore diversa non si legge.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from tva_core.aggancio import CoppiaTempi, stima_aggancio
from tva_core.antropometria import RicettaCentroDiMassa
from tva_core.calibrazione import Piano, ProfiloOttico, RicettaCalibrazione, Riferimento
from tva_core.derivate import (
    Evento,
    RiferimentoTraccia,
    TracciaDerivata,
    TracciaEventi,
    TracciaPunti,
    Vocabolario,
)
from tva_core.disegni import Disegno
from tva_core.misure import Operazione, Ricetta
from tva_core.montaggio import Montaggio, formato_vecchio
from tva_core.orientamento import Orientamento, Verso
from tva_core.provenienza import Provenienza, Valore
from tva_core.ritaglio import Ritaglio
from tva_core.sessione import Sessione
from tva_core.sorgente import ImprontaFile, Sorgente
from tva_core.tempo import OrigineTimestamp
from tva_core.tipi import ANALISI_LIBERA
from tva_core.tracce import Canale, Traccia, TracciaAudio, TracciaSegnale, TracciaVideo

FORMATO = "k3iron.tva.sessione"
VERSIONE = (0, 15)
"""Maggiore 0: formato in sviluppo, può ancora cambiare senza compatibilità."""

type CaricaPts = Callable[[Sorgente, dict[str, Any]], tuple[np.ndarray, np.ndarray]]
"""Rilegge i dati di una traccia dalla cache o dal file: pts e keyframe per un video, tempi e
valori per un segnale."""


class ErroreFormato(ValueError):
    pass


# --------------------------------------------------------------------------- valori


def _valore_in_dict(valore: Valore | None) -> dict[str, Any] | None:
    if valore is None:
        return None
    dati: dict[str, Any] = {"provenienza": str(valore.provenienza)}
    if isinstance(valore.valore, Fraction):
        dati["valore"], dati["frazione"] = str(valore.valore), True
    else:
        dati["valore"] = valore.valore
    if valore.metodo is not None:
        dati["metodo"] = valore.metodo
    return dati


def _valore_da_dict(dati: dict[str, Any] | None) -> Valore | None:
    if dati is None:
        return None
    grezzo = dati["valore"]
    return Valore(
        Fraction(grezzo) if dati.get("frazione") else grezzo,
        Provenienza(dati["provenienza"]),
        dati.get("metodo"),
    )


def _extra(dati: dict[str, Any], noti: set[str]) -> dict[str, Any]:
    return {k: v for k, v in dati.items() if k not in noti}


# --------------------------------------------------------------------------- tracce


def _traccia_in_dict(traccia: Traccia) -> dict[str, Any]:
    if isinstance(traccia, TracciaVideo):
        dati: dict[str, Any] = {
            "tipo": "video",
            "nome": traccia.nome,
            "time_base": str(traccia.time_base),
            "frame": len(traccia),
            "larghezza": traccia.larghezza,
            "altezza": traccia.altezza,
            "rotazione_gradi": traccia.rotazione_gradi,
            "origine_timestamp": str(traccia.origine_timestamp),
        }
        if traccia.fattore_scala is not None:
            dati["fattore_scala"] = _valore_in_dict(traccia.fattore_scala)
        return dati
    if isinstance(traccia, TracciaSegnale):
        return {
            "tipo": "segnale",
            "nome": traccia.nome,
            "campioni": len(traccia),
            "canali": [
                {"nome": c.nome, "grandezza": c.grandezza, "unita": c.unita, "asse": c.asse}
                for c in traccia.canali
            ],
            "origine_timestamp": str(traccia.origine_timestamp),
            "frequenza_nominale_hz": traccia.frequenza_nominale_hz,
        }
    return {
        "tipo": "audio",
        "nome": traccia.nome,
        "indice_stream": traccia.indice_stream,
        "frequenza_hz": traccia.frequenza_hz,
        "canali": traccia.canali,
        "inizio_ns": traccia.inizio_ns,
        "origine_timestamp": str(traccia.origine_timestamp),
    }


def _traccia_da_dict(dati: dict[str, Any], sorgente: Sorgente, carica_pts: CaricaPts) -> Traccia:
    if dati["tipo"] == "video":
        pts, chiave = carica_pts(sorgente, dati)
        if len(pts) != dati["frame"]:
            raise ErroreFormato(
                f"{sorgente.id}/{dati['nome']}: attesi {dati['frame']} frame, trovati {len(pts)}"
            )
        return TracciaVideo(
            nome=dati["nome"],
            pts=pts,
            time_base=Fraction(dati["time_base"]),
            chiave=chiave,
            larghezza=dati["larghezza"],
            altezza=dati["altezza"],
            rotazione_gradi=dati["rotazione_gradi"],
            origine_timestamp=OrigineTimestamp(dati["origine_timestamp"]),
            fattore_scala=_valore_da_dict(dati.get("fattore_scala")),
        )
    if dati["tipo"] == "segnale":
        tempi, valori = carica_pts(sorgente, dati)
        if len(tempi) != dati["campioni"]:
            raise ErroreFormato(
                f"{sorgente.id}/{dati['nome']}: attesi {dati['campioni']} campioni, trovati {len(tempi)}"
            )
        return TracciaSegnale(
            nome=dati["nome"],
            tempi_ns=tempi,
            valori=valori,
            canali=tuple(
                Canale(c["nome"], c["grandezza"], c["unita"], c.get("asse")) for c in dati["canali"]
            ),
            origine_timestamp=OrigineTimestamp(dati["origine_timestamp"]),
            frequenza_nominale_hz=dati.get("frequenza_nominale_hz"),
        )
    if dati["tipo"] == "audio":
        return TracciaAudio(
            nome=dati["nome"],
            indice_stream=dati["indice_stream"],
            frequenza_hz=dati["frequenza_hz"],
            canali=dati["canali"],
            inizio_ns=dati["inizio_ns"],
            origine_timestamp=OrigineTimestamp(dati["origine_timestamp"]),
        )
    raise ErroreFormato(f"tipo di traccia sconosciuto: {dati['tipo']}")


# --------------------------------------------------------------------------- sorgenti

_CHIAVI_SORGENTE = {
    "id", "tipo", "percorso", "impronta", "orologio", "dispositivo", "metadati", "importazione", "tracce",
}  # fmt: skip


def sorgente_in_dict(sorgente: Sorgente) -> dict[str, Any]:
    return {
        **sorgente.campi_sconosciuti,
        "id": sorgente.id,
        "tipo": sorgente.tipo,
        "percorso": str(sorgente.percorso),
        "impronta": {
            "sha256": sorgente.impronta.sha256,
            "dimensione": sorgente.impronta.dimensione,
            "modificato_ns": sorgente.impronta.modificato_ns,
        },
        "orologio": sorgente.orologio,
        "dispositivo": _valore_in_dict(sorgente.dispositivo),
        "metadati": {k: _valore_in_dict(v) for k, v in sorgente.metadati.items()},
        "importazione": sorgente.importazione,
        "tracce": [_traccia_in_dict(t) for t in sorgente.tracce],
    }


def impronta_da_dict(dati: dict[str, Any]) -> ImprontaFile:
    return ImprontaFile(dati["sha256"], dati["dimensione"], dati["modificato_ns"])


def sorgente_da_dict(
    dati: dict[str, Any],
    carica_pts: CaricaPts,
    *,
    percorso: Path | None = None,
    impronta: ImprontaFile | None = None,
) -> Sorgente:
    """`percorso` e `impronta` sostituiscono quelli salvati quando il file è stato ricollegato."""
    senza_tracce = Sorgente(
        id=dati["id"],
        percorso=percorso or Path(dati["percorso"]),
        tipo=dati["tipo"],
        impronta=impronta or impronta_da_dict(dati["impronta"]),
        orologio=dati["orologio"],
        tracce=(),
        dispositivo=_valore_da_dict(dati.get("dispositivo")),
        metadati={k: _valore_da_dict(v) for k, v in dati.get("metadati", {}).items()},
        importazione=dati.get("importazione", {}),
        campi_sconosciuti=_extra(dati, _CHIAVI_SORGENTE),
    )
    tracce = tuple(_traccia_da_dict(t, senza_tracce, carica_pts) for t in dati.get("tracce", []))
    return replace(senza_tracce, tracce=tracce)


# --------------------------------------------------------------------------- derivate


def _madre_in_dict(madre: RiferimentoTraccia) -> dict[str, str]:
    return {"sorgente": madre.sorgente, "traccia": madre.traccia}


def _derivata_in_dict(derivata: TracciaDerivata) -> dict[str, Any]:
    if isinstance(derivata, TracciaPunti):
        return {
            "tipo": "punti",
            "nome": derivata.nome,
            "madre": _madre_in_dict(derivata.madre),
            "vocabolario": derivata.vocabolario,
            "punto": derivata.punto,
            "pts": derivata.pts.tolist(),
            "x": derivata.xy[:, 0].tolist(),
            "y": derivata.xy[:, 1].tolist(),
            "provenienze": [str(p) for p in derivata.provenienze],
            "metodi": list(derivata.metodi),
            "fisso": derivata.fisso,
        }
    return {
        "tipo": "eventi",
        "nome": derivata.nome,
        "madre": _madre_in_dict(derivata.madre),
        "eventi": [
            {"pts": e.pts, "etichetta": e.etichetta, "provenienza": str(e.provenienza), "metodo": e.metodo}
            for e in derivata.eventi
        ],
    }


def _derivata_da_dict(dati: dict[str, Any]) -> TracciaDerivata:
    madre = RiferimentoTraccia(dati["madre"]["sorgente"], dati["madre"]["traccia"])
    if dati["tipo"] == "punti":
        return TracciaPunti(
            nome=dati["nome"],
            madre=madre,
            vocabolario=dati["vocabolario"],
            punto=dati["punto"],
            pts=np.asarray(dati["pts"], dtype=np.int64),
            xy=np.column_stack([dati["x"], dati["y"]]).astype(np.float64).reshape(-1, 2),
            provenienze=tuple(Provenienza(p) for p in dati["provenienze"]),
            metodi=tuple(dati["metodi"]),
            fisso=dati.get("fisso", False),
        )
    if dati["tipo"] == "eventi":
        eventi = tuple(
            Evento(e["pts"], e["etichetta"], Provenienza(e["provenienza"]), e.get("metodo"))
            for e in dati["eventi"]
        )
        return TracciaEventi(dati["nome"], madre, eventi)
    raise ErroreFormato(f"tipo di traccia derivata sconosciuto: {dati['tipo']}")


# --------------------------------------------------------------------------- sessione

_CHIAVI_SESSIONE = {
    "formato",
    "versione",
    "id",
    "atleta",
    "prova",
    "riferimento",
    "t0_ns",
    "sorgenti",
    "agganci",
    "vocabolari",
    "derivate",
    "misure",
    "orientamenti",
    "punti_calcolati",
    "presentazione",
    "disegni",
    "montaggio",
    "calibrazioni",
    "impostazioni",
    "profili_ottici",
    "ritagli",
    "tipo_analisi",
}


def sessione_in_dict(sessione: Sessione, con_derivate: bool = True) -> dict[str, Any]:
    """`con_derivate=False` lascia fuori le tracce di punti ed eventi, che sono quasi tutto il peso:
    serve a chi le tiene a parte così come sono (annulla e ripeti)."""
    agganci = []
    for id_sorgente in sessione.ordine_agganci():
        aggancio = sessione.agganci[id_sorgente]
        agganci.append(
            {
                "sorgente": id_sorgente,
                "riferimento": aggancio.riferimento,
                "deriva_attesa_ppm": aggancio.deriva_attesa_ppm,
                "coppie": [
                    {
                        "t_locale_ns": c.t_locale_ns,
                        "t_riferimento_ns": c.t_riferimento_ns,
                        "incertezza_ns": c.incertezza_ns,
                        "provenienza": str(c.provenienza),
                        "metodo": c.metodo,
                    }
                    for c in aggancio.coppie
                ],
            }
        )
    return {
        **sessione.campi_sconosciuti,
        "formato": FORMATO,
        "versione": f"{VERSIONE[0]}.{VERSIONE[1]}",
        "id": sessione.id,
        "tipo_analisi": sessione.tipo_analisi,
        "atleta": sessione.atleta,
        "prova": sessione.prova,
        "riferimento": sessione.riferimento,
        "t0_ns": _valore_in_dict(sessione.t0_ns),
        "sorgenti": [sorgente_in_dict(s) for s in sessione.sorgenti_intere().values()],
        "agganci": agganci,
        "vocabolari": [
            {
                "id": v.id,
                "descrizione": v.descrizione,
                "significato": v.significato,
                "punti": list(v.punti),
                "guida": v.guida,
                "fissi": list(v.fissi),
            }
            for v in sessione.vocabolari.values()
        ],
        "derivate": [_derivata_in_dict(d) for d in sessione.derivate_intere()] if con_derivate else [],
        "misure": [
            {
                "nome": nome,
                "operazione": str(r.operazione),
                "ingredienti": list(r.ingredienti),
                "parametri": r.parametri,
            }
            for nome, r in sessione.misure.items()
        ],
        "orientamenti": [
            {
                "madre": _madre_in_dict(madre),
                "verso": _valore_in_dict(o.verso),
                "verticale_gradi": _valore_in_dict(o.verticale_gradi),
            }
            for madre, o in sessione.orientamenti.items()
        ],
        "punti_calcolati": [
            {
                "nome": nome,
                "tipo": "centro di massa",
                "modello": r.modello,
                "madre": _madre_in_dict(r.madre),
                "tracce": r.tracce,
            }
            for nome, r in sessione.punti_calcolati.items()
        ],
        "presentazione": sessione.presentazione,
        "disegni": [d.in_dict() for d in sessione.disegni.values()],
        "montaggio": None if sessione.montaggio is None else sessione.montaggio.in_dict(),
        "impostazioni": sessione.impostazioni,
        "profili_ottici": [{"sorgente": id_, **p.in_dict()} for id_, p in sessione.profili_ottici.items()],
        "ritagli": [{"sorgente": id_, **r.in_dict()} for id_, r in sessione.ritagli.items()],
        "calibrazioni": [
            {
                "madre": _madre_in_dict(r.madre),
                "piano": str(r.piano),
                "riferimenti": [
                    {"traccia": x.traccia, "reale": list(x.reale), "controllo": x.controllo}
                    for x in r.riferimenti
                ],
            }
            for r in sessione.calibrazioni.values()
        ],
    }


def controlla_intestazione(dati: dict[str, Any]) -> tuple[int, int]:
    if dati.get("formato") != FORMATO:
        raise ErroreFormato(f"non è un file di sessione ({dati.get('formato')!r})")
    try:
        maggiore, minore = (int(x) for x in str(dati["versione"]).split("."))
    except (KeyError, ValueError) as errore:
        raise ErroreFormato(f"versione non valida: {dati.get('versione')!r}") from errore
    if maggiore != VERSIONE[0]:
        raise ErroreFormato(f"versione {maggiore}.{minore} non compatibile con {VERSIONE[0]}.{VERSIONE[1]}")
    return maggiore, minore


def sessione_da_dict(
    dati: dict[str, Any],
    sorgenti: dict[str, Sorgente],
    derivate: Iterable[TracciaDerivata] | None = None,
) -> Sessione:
    """Le sorgenti, già ricostruite da `tva_io`, sono indicizzate per id: intere, come sono nei file.
    Con `derivate` le tracce di punti ed eventi sono quelle date, già pronte (intere anche loro), e non
    quelle scritte in `dati`. I ritagli si applicano alla fine."""
    controlla_intestazione(dati)
    sessione = Sessione(
        id=dati["id"],
        tipo_analisi=str(dati.get("tipo_analisi") or ANALISI_LIBERA),
        atleta=dati.get("atleta"),
        prova=dati.get("prova"),
        t0_ns=_valore_da_dict(dati.get("t0_ns")),
        presentazione=dati.get("presentazione", {}),
        impostazioni=dati.get("impostazioni", {}),
        disegni={d.id: d for d in map(Disegno.da_dict, dati.get("disegni", []))},
        montaggio=(
            Montaggio.da_dict(dati["montaggio"])
            if dati.get("montaggio") and not formato_vecchio(dati["montaggio"])
            else None
        ),
        campi_sconosciuti=_extra(dati, _CHIAVI_SESSIONE),
    )
    if dati.get("montaggio") and formato_vecchio(dati["montaggio"]):
        # A fotogrammi di una camera (0.12): lo converte chi conosce i tempi delle camere.
        sessione.presentazione["montaggio_da_convertire"] = dati["montaggio"]
    for voce in dati["sorgenti"]:
        sessione.aggiungi_sorgente(sorgenti[voce["id"]])
    if dati.get("riferimento") is not None:
        sessione.imposta_riferimento(dati["riferimento"])
    for voce in dati.get("agganci", []):
        coppie = [
            CoppiaTempi(
                c["t_locale_ns"],
                c["t_riferimento_ns"],
                c["incertezza_ns"],
                Provenienza(c["provenienza"]),
                c["metodo"],
            )
            for c in voce["coppie"]
        ]
        aggancio = stima_aggancio(coppie, voce["riferimento"], voce["deriva_attesa_ppm"])
        sessione.aggancia(voce["sorgente"], aggancio)
    for voce in dati.get("vocabolari", []):
        vocabolario = Vocabolario(
            voce["id"],
            voce["descrizione"],
            voce["significato"],
            tuple(voce["punti"]),
            voce.get("guida", {}),
            tuple(voce.get("fissi", ())),
        )
        sessione.vocabolari[vocabolario.id] = vocabolario
    for voce in dati.get("orientamenti", []):
        verso = _valore_da_dict(voce["verso"])
        orientamento = Orientamento(
            Valore(Verso(verso.valore), verso.provenienza, verso.metodo),
            _valore_da_dict(voce["verticale_gradi"]),
        )
        madre = RiferimentoTraccia(voce["madre"]["sorgente"], voce["madre"]["traccia"])
        sessione.imposta_orientamento(madre, orientamento)
    for derivata in map(_derivata_da_dict, dati.get("derivate", [])) if derivate is None else derivate:
        sessione.imposta_derivata(derivata)
    for voce in dati.get("profili_ottici", []):
        sessione.imposta_profilo_ottico(voce["sorgente"], ProfiloOttico.da_dict(voce))
    for voce in dati.get("calibrazioni", []):
        riferimenti = tuple(
            Riferimento(x["traccia"], tuple(x["reale"]), x.get("controllo", False))
            for x in voce["riferimenti"]
        )
        madre = RiferimentoTraccia(voce["madre"]["sorgente"], voce["madre"]["traccia"])
        sessione.imposta_calibrazione(RicettaCalibrazione(madre, Piano(voce["piano"]), riferimenti))
    for voce in dati.get("punti_calcolati", []):
        if voce["tipo"] != "centro di massa":
            raise ErroreFormato(f"punto calcolato sconosciuto: {voce['tipo']}")
        madre = RiferimentoTraccia(voce["madre"]["sorgente"], voce["madre"]["traccia"])
        sessione.imposta_punto_calcolato(
            voce["nome"], RicettaCentroDiMassa(voce["modello"], madre, voce["tracce"])
        )
    for voce in dati.get("misure", []):
        ricetta = Ricetta(
            Operazione(voce["operazione"]), tuple(voce["ingredienti"]), voce.get("parametri", {})
        )
        sessione.imposta_misura(voce["nome"], ricetta)
    # Per ultimi i ritagli: sorgenti e tracce arrivano intere, come sono nei file.
    for voce in dati.get("ritagli", []):
        if voce.get("sorgente") in sessione.sorgenti:
            with suppress(ValueError):  # il file è cambiato e non resterebbe nulla: resta intera
                sessione.imposta_ritaglio(voce["sorgente"], Ritaglio.da_dict(voce))
    return sessione
