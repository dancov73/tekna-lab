"""«Come l'ultima volta»: i numeri detti di una scena, da riprendere in un'altra analisi dello stesso tipo.

Di una scena (`tva_core.oggetti`) si ricordano solo i numeri che il coach ha detto: le distanze scritte,
le dimensioni (l'inclinazione di un blocco, l'altezza di un ostacolo), il numero di un ostacolo nella
gara, la gara e lo zero della calibrazione. Mai i clic né le dimensioni misurate sul video: sono di un
video, e in un altro non valgono.

Si ricorda una scena per tipo di analisi e per atleta (i blocchi sono regolati sull'atleta). Quando si
riprende vale quella dello stesso atleta, se c'è; altrimenti l'ultima di quel tipo, di chiunque sia.

Sono numeri e chiavi: niente nomi, niente video. Dell'atleta c'è solo l'identificativo casuale
dell'anagrafica. Dove stanno su disco lo sa `tva_io.scene`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from tva_core.gare import gara_a_ostacoli
from tva_core.oggetti import FORME, LINEA, OggettoMesso, chiave_del_ripetuto, quale_ripetuto
from tva_core.tipi import TipoAnalisi

GARA, ZERO = "gara", "zero_dalla_partenza_m"
"""Le voci della scena accanto agli oggetti: la corsa a ostacoli scelta e lo zero della calibrazione."""


def _oggetti(scena: Mapping) -> dict[str, OggettoMesso]:
    return {str(k): OggettoMesso.da_dict(v) for k, v in dict(scena.get("oggetti") or {}).items()}


def _scena(oggetti: Mapping[str, OggettoMesso], gara: object, zero: object) -> dict:
    """Una scena come sta nella sessione: senza le voci vuote."""
    scena: dict = {}
    detti = {chiave: messo.in_dict() for chiave, messo in oggetti.items() if not messo.vuoto}
    if detti:
        scena["oggetti"] = detti
    if gara:
        scena[GARA] = str(gara)
    if zero is not None:
        scena[ZERO] = float(zero)
    return scena


def numeri_della_scena(scena: Mapping) -> dict:
    """Di una scena, quello che si può riprendere un'altra volta: i numeri detti, senza i clic e senza
    le dimensioni misurate sul video. Vuoto se il coach non ha detto nessun numero."""
    senza_clic = {chiave: replace(messo, posti={}, dal_video={}) for chiave, messo in _oggetti(scena).items()}
    return _scena(senza_clic, scena.get(GARA), scena.get(ZERO))


def riprendi_la_scena(scena: Mapping, numeri: Mapping, tipo: TipoAnalisi) -> dict:
    """La scena di adesso con i numeri di un'altra volta. Dove quella volta si è detto un numero, vale
    quello; dove non si è detto niente resta com'è adesso; i clic restano quelli di adesso.

    Gli oggetti che si ripetono (gli ostacoli) si riprendono solo se adesso non ce n'è nessuno: se il
    coach ne ha già messi, sono i suoi e non se ne aggiungono altri. Dei numeri ricordati si tiene solo
    quello che il tipo conosce ancora: i suoi oggetti, le dimensioni delle loro forme dentro i loro
    limiti, una gara che il programma ha."""
    adesso, ricordati = _oggetti(scena), _oggetti(numeri)
    ci_sono_gia = any(quale_ripetuto(tipo.ripetuto, chiave) is not None for chiave in adesso)
    in_ordine = sorted(ricordati, key=lambda chiave: (quale_ripetuto(tipo.ripetuto, chiave) or 0, chiave))
    aggiunti = 0
    for chiave in in_ordine:
        ricordato, fisso = ricordati[chiave], tipo.oggetto(chiave)
        if fisso is not None:
            dove, forma, numero = chiave, fisso.forma, None
        elif quale_ripetuto(tipo.ripetuto, chiave) is not None and not ci_sono_gia:
            aggiunti += 1
            dove = chiave_del_ripetuto(tipo.ripetuto, aggiunti)
            forma, numero = tipo.ripetuto.forma, ricordato.numero
        else:
            continue
        dimensioni = {
            nome: valore
            for nome, valore in ricordato.dimensioni.items()
            if (definita := FORME[forma].dimensione(nome)) is not None
            and definita.minimo <= valore <= definita.massimo
        }
        c_era = adesso.get(dove, OggettoMesso())
        x = c_era.x_m if ricordato.x_m is None or dove == LINEA else ricordato.x_m
        adesso[dove] = replace(
            c_era,
            x_m=x,
            dimensioni={**c_era.dimensioni, **dimensioni},
            numero=c_era.numero if numero is None else numero,
        )
    gara, zero = scena.get(GARA), scena.get(ZERO)
    con_la_gara = tipo.ripetuto is not None and tipo.ripetuto.forma == "ostacolo"
    if con_la_gara and gara_a_ostacoli(numeri.get(GARA)) is not None:
        gara = numeri[GARA]
    if con_la_gara and numeri.get(ZERO) is not None:
        zero = numeri[ZERO]
    return _scena(adesso, gara, zero)


@dataclass(frozen=True)
class ScenaRicordata:
    """I numeri della scena di un'analisi salvata."""

    tipo: str
    """La chiave del tipo di analisi."""
    atleta: str | None
    """L'identificativo dell'atleta nell'anagrafica; None se l'analisi non ne aveva uno."""
    quando: str
    """Quando è stata salvata: data e ora, nel formato ISO («2026-11-17T18:05:00»)."""
    numeri: Mapping = field(default_factory=dict)
    """Come li dà `numeri_della_scena`."""


@dataclass(frozen=True)
class SceneRicordate:
    """Le scene ricordate: una per tipo di analisi e per atleta."""

    scene: tuple[ScenaRicordata, ...] = ()

    def di(self, tipo: str, atleta: str | None) -> ScenaRicordata | None:
        """Quella di quel tipo e proprio di quell'atleta (o proprio di nessuno)."""
        return next((s for s in self.scene if (s.tipo, s.atleta) == (tipo, atleta)), None)

    def ultima(self, tipo: str, atleta: str | None) -> ScenaRicordata | None:
        """Quella da riprendere: dello stesso atleta, se c'è; altrimenti la più recente di quel tipo."""
        sua = self.di(tipo, atleta) if atleta is not None else None
        if sua is not None:
            return sua
        return max((s for s in self.scene if s.tipo == tipo), key=lambda s: s.quando, default=None)

    def con(self, scena: ScenaRicordata) -> SceneRicordate:
        """Con questa scena al posto di quella che c'era per il suo tipo e il suo atleta. Se i numeri sono
        gli stessi resta quella di prima, con la sua data: non è un'altra volta."""
        c_era = self.di(scena.tipo, scena.atleta)
        if c_era is not None and dict(c_era.numeri) == dict(scena.numeri):
            return self
        return SceneRicordate((*(s for s in self.scene if s is not c_era), scena))

    def in_dict(self) -> dict:
        return {
            "formato": "tva.scene.ricordate",
            "versione": 1,
            "scene": [
                {"tipo": s.tipo, "atleta": s.atleta, "quando": s.quando, "numeri": dict(s.numeri)}
                for s in self.scene
            ],
        }

    @classmethod
    def da_dict(cls, dati: Mapping) -> SceneRicordate:
        return cls(
            tuple(
                ScenaRicordata(
                    str(s["tipo"]),
                    None if s.get("atleta") is None else str(s["atleta"]),
                    str(s["quando"]),
                    numeri_della_scena(s.get("numeri") or {}),
                )
                for s in dati.get("scene", [])
            )
        )
