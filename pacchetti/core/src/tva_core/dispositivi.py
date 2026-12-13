"""Profilo del dispositivo (entità 8 della sessione 01): una camera in una modalità di ripresa.

Il profilo ottico vale per un dispositivo e una modalità (risoluzione, fps, obiettivo, zoom):
cambiando uno di questi cambia l'ottica. Si misura una volta con il bersaglio stampato e si
riusa tra le sessioni; ogni sessione ne tiene una copia. In futuro vi si aggiungono il test del
LED (frequenza vera dei frame) e la latenza dei dispositivi collegati al PC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from tva_core.calibrazione import ProfiloOttico

FORMATO_DISPOSITIVO = "k3iron.tva.dispositivo"
VERSIONE_DISPOSITIVO = (0, 1)
OBIETTIVI = ("principale", "grandangolo", "tele", "unico")


@dataclass
class ProfiloDispositivo:
    id: str
    dispositivo: str
    """Marca e modello, per esempio "Xiaomi Poco F3"."""
    larghezza: int
    altezza: int
    fps: float | None = None
    obiettivo: str = "principale"
    zoom: float | None = None
    profilo_ottico: ProfiloOttico | None = None
    data: date | None = None
    bersaglio: str = ""
    """Il bersaglio usato per il profilo ottico, per esempio "scacchiera 10 × 7, quadrati da 25 mm"."""
    viste: int = 0
    copertura: float | None = None
    """Quota dell'immagine coperta dal bersaglio: sotto il 60% i bordi sono estrapolati."""
    note: str = ""
    campi_sconosciuti: dict[str, Any] = field(default_factory=dict)

    @property
    def nome(self) -> str:
        testo = f"{self.dispositivo} — {self.obiettivo}, {self.larghezza}×{self.altezza}"
        if self.fps:
            testo += f", {self.fps:g} fps"
        return testo + (f", zoom {self.zoom:g}×" if self.zoom else "")


_CHIAVI = {
    "formato", "versione", "id", "dispositivo", "larghezza", "altezza", "fps", "obiettivo", "zoom",
    "profilo_ottico", "data", "bersaglio", "viste", "copertura", "note",
}  # fmt: skip


def dispositivo_in_dict(profilo: ProfiloDispositivo) -> dict[str, Any]:
    return {
        **profilo.campi_sconosciuti,
        "formato": FORMATO_DISPOSITIVO,
        "versione": "{}.{}".format(*VERSIONE_DISPOSITIVO),
        "id": profilo.id,
        "dispositivo": profilo.dispositivo,
        "larghezza": profilo.larghezza,
        "altezza": profilo.altezza,
        "fps": profilo.fps,
        "obiettivo": profilo.obiettivo,
        "zoom": profilo.zoom,
        "profilo_ottico": None if profilo.profilo_ottico is None else profilo.profilo_ottico.in_dict(),
        "data": None if profilo.data is None else profilo.data.isoformat(),
        "bersaglio": profilo.bersaglio,
        "viste": profilo.viste,
        "copertura": profilo.copertura,
        "note": profilo.note,
    }


def dispositivo_da_dict(dati: dict[str, Any]) -> ProfiloDispositivo:
    if dati.get("formato") != FORMATO_DISPOSITIVO:
        raise ValueError(f"non è un profilo di dispositivo ({dati.get('formato')!r})")
    if int(str(dati.get("versione", "0.0")).split(".")[0]) != VERSIONE_DISPOSITIVO[0]:
        raise ValueError(f"versione del profilo di dispositivo non compatibile: {dati.get('versione')!r}")
    ottico = dati.get("profilo_ottico")
    return ProfiloDispositivo(
        id=dati["id"],
        dispositivo=dati["dispositivo"],
        larghezza=dati["larghezza"],
        altezza=dati["altezza"],
        fps=dati.get("fps"),
        obiettivo=dati.get("obiettivo", "principale"),
        zoom=dati.get("zoom"),
        profilo_ottico=None if ottico is None else ProfiloOttico.da_dict(ottico),
        data=None if dati.get("data") is None else date.fromisoformat(dati["data"]),
        bersaglio=dati.get("bersaglio", ""),
        viste=dati.get("viste", 0),
        copertura=dati.get("copertura"),
        note=dati.get("note", ""),
        campi_sconosciuti={k: v for k, v in dati.items() if k not in _CHIAVI},
    )
