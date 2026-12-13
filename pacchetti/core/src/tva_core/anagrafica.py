"""Anagrafica degli atleti: dati biometrici e misure di ogni genere, con la loro data (sessione 02, §15).

Ogni misura è un valore datato con unità, provenienza e metodo: la massa del 20 settembre presa
con la bilancia, la statura dichiarata dall'atleta, il salto di un test. Le misure non si
sovrascrivono: se ne aggiungono di nuove, e per un'analisi si usa quella valida alla data della
ripresa. Chi la usa (per esempio le forze) ne conserva una copia nella sessione, così
un'analisi resta riproducibile anche se l'anagrafica cambia.

Un atleta può essere una copia di un atleta di Tekna Dok (il database condiviso della squadra):
allora porta il suo collegamento, e le misure copiate da lì portano il loro record di Dok, così una
nuova copia aggiunge solo quelle che mancano.

Sono dati personali, spesso di minori: il motore non sa dove stanno, li salva `tva_io` nella
cartella dati dell'utente, mai nel repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from tva_core.provenienza import Provenienza

FORMATO_ATLETA = "k3iron.tva.atleta"
VERSIONE_ATLETA = (0, 2)
"""0.2: il collegamento a Tekna Dok e il record di Dok delle misure copiate da lì."""


@dataclass(frozen=True)
class Grandezza:
    nome: str
    unita: str
    descrizione: str


GRANDEZZE_NOTE = {
    g.nome: g
    for g in (
        Grandezza("massa", "kg", "massa corporea; per le forze si aggiungono scarpe e abbigliamento"),
        Grandezza("statura", "m", "in piedi, scalzo"),
        Grandezza("altezza da seduto", "m", "dal piano della seduta al vertice"),
        Grandezza("apertura delle braccia", "m", "da punta a punta delle dita"),
        Grandezza("lunghezza del piede", "m", "dal tallone alla punta del dito più lungo"),
        Grandezza("lunghezza dell'arto inferiore", "m", "dal grande trocantere al suolo"),
        Grandezza("circonferenza della coscia", "cm", "a metà coscia"),
    )
}
"""Grandezze con unità e significato fissati. Se ne possono registrare anche altre, libere."""


@dataclass(frozen=True)
class MisuraAtleta:
    grandezza: str
    valore: float
    unita: str
    data: date
    provenienza: Provenienza = Provenienza.DICHIARATO
    metodo: str = ""
    """Come è stata presa: "bilancia", "stadiometro", "dichiarata dall'atleta"…"""
    nota: str = ""
    id_dok: str = ""
    """Copiata da Tekna Dok: il record della prova da cui viene; vuoto per quelle messe qui."""

    def descrizione(self) -> str:
        return f"{self.valore:g} {self.unita} del {self.data.strftime('%d/%m/%Y')}" + (
            f" ({self.metodo})" if self.metodo else ""
        )


METODO_DOK = "da Dok"
"""Il «come» delle misure copiate da Tekna Dok."""


@dataclass(frozen=True)
class CollegamentoDok:
    """L'atleta di Tekna Dok di cui questo è una copia."""

    id: str
    """L'identificativo dell'atleta in Dok."""
    codice: str = ""
    """Il codice che il coach gli ha dato in Dok, per esempio «A12»."""
    gruppo: str = ""
    squadra: str = ""
    copiato: date | None = None
    """L'ultimo giorno in cui è stato copiato o aggiornato da Dok."""


@dataclass
class Atleta:
    id: str
    nome: str
    data_di_nascita: date | None = None
    sesso: str | None = None
    """"F" o "M", se dichiarato: serve per esempio a scegliere il modello di de Leva."""
    misure: list[MisuraAtleta] = field(default_factory=list)
    note: str = ""
    dok: CollegamentoDok | None = None
    """Se è una copia di un atleta di Tekna Dok."""
    campi_sconosciuti: dict[str, Any] = field(default_factory=dict)

    def aggiungi(self, misura: MisuraAtleta) -> None:
        nota = GRANDEZZE_NOTE.get(misura.grandezza)
        if nota is not None and misura.unita != nota.unita:
            raise ValueError(f"{misura.grandezza} va in {nota.unita}, non in {misura.unita}")
        self.misure.append(misura)

    def storico(self, grandezza: str) -> list[MisuraAtleta]:
        """Le misure di una grandezza, dalla più vecchia alla più recente."""
        return sorted((m for m in self.misure if m.grandezza == grandezza), key=lambda m: m.data)

    def valida(self, grandezza: str, al_giorno: date | None = None) -> MisuraAtleta | None:
        """L'ultima misura presa entro quel giorno (senza giorno, la più recente)."""
        prese = [m for m in self.storico(grandezza) if al_giorno is None or m.data <= al_giorno]
        return prese[-1] if prese else None


def misura_in_dict(m: MisuraAtleta) -> dict[str, Any]:
    dati = {
        "grandezza": m.grandezza,
        "valore": m.valore,
        "unita": m.unita,
        "data": m.data.isoformat(),
        "provenienza": str(m.provenienza),
        "metodo": m.metodo,
        "nota": m.nota,
    }
    if m.id_dok:
        dati["id_dok"] = m.id_dok
    return dati


def misura_da_dict(dati: dict[str, Any]) -> MisuraAtleta:
    return MisuraAtleta(
        dati["grandezza"],
        float(dati["valore"]),
        dati["unita"],
        date.fromisoformat(dati["data"]),
        Provenienza(dati.get("provenienza", Provenienza.DICHIARATO)),
        dati.get("metodo", ""),
        dati.get("nota", ""),
        dati.get("id_dok", ""),
    )


def collegamento_in_dict(c: CollegamentoDok) -> dict[str, Any]:
    return {
        "id": c.id,
        "codice": c.codice,
        "gruppo": c.gruppo,
        "squadra": c.squadra,
        "copiato": None if c.copiato is None else c.copiato.isoformat(),
    }


def _collegamento_valido(dati: Any) -> bool:
    """Un collegamento a Dok che si può leggere. Uno rovinato si lascia: l'atleta resta, scollegato."""
    return isinstance(dati, dict) and isinstance(dati.get("id"), str) and bool(dati["id"])


def collegamento_da_dict(dati: dict[str, Any]) -> CollegamentoDok:
    return CollegamentoDok(
        dati["id"],
        dati.get("codice", ""),
        dati.get("gruppo", ""),
        dati.get("squadra", ""),
        _data(dati.get("copiato")),
    )


def _data(testo: str | None) -> date | None:
    return None if testo is None else date.fromisoformat(testo)


_CHIAVI_ATLETA = {"formato", "versione", "id", "nome", "data_di_nascita", "sesso", "misure", "note", "dok"}


def atleta_in_dict(atleta: Atleta) -> dict[str, Any]:
    return {
        **atleta.campi_sconosciuti,
        "formato": FORMATO_ATLETA,
        "versione": "{}.{}".format(*VERSIONE_ATLETA),
        "id": atleta.id,
        "nome": atleta.nome,
        "data_di_nascita": None if atleta.data_di_nascita is None else atleta.data_di_nascita.isoformat(),
        "sesso": atleta.sesso,
        "misure": [misura_in_dict(m) for m in atleta.misure],
        "note": atleta.note,
        **({} if atleta.dok is None else {"dok": collegamento_in_dict(atleta.dok)}),
    }


def atleta_da_dict(dati: dict[str, Any]) -> Atleta:
    if dati.get("formato") != FORMATO_ATLETA:
        raise ValueError(f"non è un file di atleta ({dati.get('formato')!r})")
    maggiore = int(str(dati.get("versione", "0.0")).split(".")[0])
    if maggiore != VERSIONE_ATLETA[0]:
        raise ValueError(f"versione del file di atleta non compatibile: {dati.get('versione')!r}")
    return Atleta(
        id=dati["id"],
        nome=dati["nome"],
        data_di_nascita=_data(dati.get("data_di_nascita")),
        sesso=dati.get("sesso"),
        misure=[misura_da_dict(m) for m in dati.get("misure", [])],
        note=dati.get("note", ""),
        dok=collegamento_da_dict(dati["dok"]) if _collegamento_valido(dati.get("dok")) else None,
        campi_sconosciuti={k: v for k, v in dati.items() if k not in _CHIAVI_ATLETA},
    )


def con_misura(atleta: Atleta, misura: MisuraAtleta) -> Atleta:
    """Una copia dell'atleta con una misura in più."""
    copia = replace(atleta, misure=list(atleta.misure))
    copia.aggiungi(misura)
    return copia
