"""Quello che il tipo di analisi propone: la lista degli eventi da segnare e la scheda delle misure.

Il tipo dice che cosa (`tva_core.tipi`); qui si guarda la sessione e si risponde: quali eventi ci sono
già e qual è il prossimo, quanto valgono le misure nei loro momenti e, dove non si possono calcolare,
che cosa manca. Niente di tutto questo si salva: si rilegge ogni volta dalla sessione, e le misure sono
quelle di sempre (misure standard, tabella dei passi, movimento del centro di massa).

I tempi fra due eventi sono la differenza fra i loro fotogrammi: precisi a un fotogramma.

Un gruppo della scheda può venire dal modello dell'atleta (`tva_app.modello`): i muscoli che contano per
quel tipo. C'è solo dove il modello si può calcolare o è già calcolato; se manca lo dice, con un
collegamento alla scheda «Muscoli», dove lo si calcola.

Un gruppo può venire dagli oggetti della scena (`tva_app.oggetti`): la linea e i blocchi, gli ostacoli.
Finché non ce n'è nessuno dice solo dove si mettono, con un collegamento al passo Scena.

Il passaggio di un ostacolo si legge dall'ostacolo messo, dai due eventi (stacco d'attacco, contatto dopo
l'ostacolo), dal piede che sta a terra in quei fotogrammi e dal centro di massa: tutto sul piano della
corsa calibrato.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from html import escape

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tva_app.controllo import (
    CENTRO_DI_MASSA,
    MISURE_CON_CENTRO_DI_MASSA,
    MISURE_CON_SEGNO,
    MISURE_PER_LATO,
    PUNTI_DEL_PIEDE,
    Analisi,
    MisuraNelFrame,
    PassoCorsa,
    formatta_valore,
)
from tva_app.modello import Stato, allungamento_nel_frame, massimo_del_lato, quando_dal_piede, stato
from tva_app.oggetti import dimensione_detta
from tva_app.oggetti import nel_video as oggetti_nel_video
from tva_app.tema import ARANCIONE, ARANCIONE_CHIARO, TESTO_TENUE, ridisegna
from tva_core import LINEA, EventoDelTipo, OggettoNelVideo, Piano, TipoAnalisi, tipo_di_analisi
from tva_core.dinamica import etichetta_standard
from tva_core.oggetti import ALTEZZA
from tva_core.tipi import (
    SEPARAZIONE_CON_SEGNO,
    AngoloDellaVelocita,
    AppoggioDopo,
    AppoggioPrima,
    BalziDelTriplo,
    DestraESinistra,
    DifferenzaAlMomento,
    DimensioneDegliOggetti,
    DislivelloAlMomento,
    FraDueOggetti,
    GinocchioNellAppoggio,
    GinocchioNellAppoggioPrima,
    GruppoScheda,
    MargineSullOstacolo,
    MassimoDelMuscolo,
    MediaSuiPassi,
    MisuraAlMomento,
    MisuraSullOstacolo,
    MuscoloAlMomento,
    NellAppoggioPrima,
    OggettoDallaLinea,
    OstacoloDelPassaggio,
    PassiDopo,
    PiedeDallOstacolo,
    PrimiPassi,
    PuntaDallOggetto,
    PuntoOltreLaLinea,
    RiassuntoDeiPassi,
    SeparazioneSuiPassi,
    TempoFraEventi,
    TreBalzi,
    UltimiPassi,
    VelocitaAlMomento,
    VelocitaInAvantiEInAlto,
    VelocitaPersa,
    VelocitaPersaNellAppoggio,
    VoceScheda,
)

LATI = ("dx", "sx")
VERDE, GIALLO = "#7FD39A", "#F7E3A1"
SENZA_VERSO = "dichiara il verso di corsa"
SENZA_CALIBRAZIONE = "serve la calibrazione"
SENZA_PASSI = "mancano contatti e stacchi"
MODELLO = "modello dell'atleta"
ALLA_SCHEDA_MUSCOLI = "muscoli"
"""Dove porta il collegamento di una riga che viene dal modello: alla scheda «Muscoli»."""
ALLA_SCHEDA_SCENA = "scena"
"""Dove porta il collegamento di una riga che viene dagli oggetti della scena: al passo Scena."""
DA_METTERE = "da mettere"
ALLA_SCENA = {"collegamento": "passo Scena", "porta": ALLA_SCHEDA_SCENA}
SENZA_CENTRO_DI_MASSA = "manca il centro di massa: servono i punti del corpo"
CONTATTI, STACCHI = ("contatto dx", "contatto sx"), ("stacco dx", "stacco sx")
MOMENTI_DI_STACCO = ("attacco", "stacco")
MOMENTI_IN_ARIA = (*MOMENTI_DI_STACCO, "uscita", "stacco_dietro")
APPOGGIO_PIU_LUNGO_S = 0.35
"""Un appoggio di stacco dura un decimo o due di secondo: oltre, fra il contatto trovato e lo stacco c'è un
volo."""
"""Gli eventi segnati nel primo fotogramma in aria: gli angoli si leggono nel fotogramma prima, l'ultimo a
terra, come nella letteratura (lo stacco è l'ultimo istante di contatto)."""
"""Gli eventi dei tipi che si segnano nel primo fotogramma in aria: il piede a terra si legge in quello
prima."""
SENZA_PUNTI_ATTORNO = "servono i punti del corpo anche nei fotogrammi attorno"

_PARTI = {nome: tuple(dict.fromkeys(parti)) for nome, _operazione, parti, _parametri in MISURE_PER_LATO} | {
    nome: tuple(parti) for nome, _operazione, parti, _parametri in MISURE_CON_CENTRO_DI_MASSA
}
"""Per ogni misura standard, i punti che le servono."""
_CON_IL_VERSO = {
    nome for nome, operazione, _parti, _parametri in MISURE_PER_LATO if operazione in MISURE_CON_SEGNO
} | {nome for nome, _operazione, _parti, _parametri in MISURE_CON_CENTRO_DI_MASSA}
"""Le misure che senza il verso di corsa (o il piano calibrato) non si calcolano."""


# --------------------------------------------------------------------------- la lista degli eventi


@dataclass(frozen=True)
class RigaLista:
    evento: EventoDelTipo
    frame: int | None
    """Il primo fotogramma in cui è segnato; None se manca."""
    quanti: int
    fatto: bool
    quando: str
    """Da scrivere accanto: il tempo dal via, il fotogramma, quanti sono, o «da segnare»."""


def _eventi_per_etichetta(analisi: Analisi) -> dict[str, list[int]]:
    """I fotogrammi di ogni evento della camera corrente, per etichetta (i momenti chiave che dicono
    contatto o stacco valgono come quelli)."""
    trovati: dict[str, list[int]] = {}
    for frame, etichetta in analisi.eventi():
        trovati.setdefault(etichetta_standard(etichetta).strip().lower(), []).append(frame)
    return trovati


def _frame_di(evento: EventoDelTipo, trovati: dict[str, list[int]]) -> list[int]:
    return sorted(frame for etichetta in evento.etichette for frame in trovati.get(etichetta, []))


def lista_del_tipo(analisi: Analisi) -> list[RigaLista]:
    """Gli eventi che il tipo della sessione chiede, in ordine, con quello che c'è già. I tempi sono dal
    via, se il tipo ha un via ed è segnato."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    if tipo is None or not tipo.eventi:
        return []
    trovati, secondi = _eventi_per_etichetta(analisi), analisi.secondi_dei_frame()
    via = tipo.evento("via")
    frame_del_via = next(iter(_frame_di(via, trovati)), None) if via is not None else None
    righe = []
    for evento in tipo.eventi:
        suoi = _frame_di(evento, trovati)
        if evento.ripetuto:
            contatti = sum(len(trovati.get(e, [])) for e in evento.etichette if e.startswith("contatto"))
            fatto = 0 < contatti < len(suoi)  # almeno un contatto e uno stacco
            quando = "da segnare" if not suoi else "1 segnato" if len(suoi) == 1 else f"{len(suoi)} segnati"
        else:
            fatto = bool(suoi)
            if not fatto:
                quando = "da segnare"
            elif frame_del_via is None:
                quando = f"frame {suoi[0] + 1}"
            elif suoi[0] == frame_del_via:
                quando = "0.000 s"
            else:
                quando = f"{secondi[suoi[0]] - secondi[frame_del_via]:+.3f} s"
        righe.append(RigaLista(evento, suoi[0] if suoi else None, len(suoi), fatto, quando))
    return righe


def prossimo_da_segnare(righe: list[RigaLista]) -> EventoDelTipo | None:
    """Il primo evento che manca, fra quelli che si segnano una volta sola e che il tipo aspetta: uno
    facoltativo si offre, ma non è mai «il prossimo»."""
    da_fare = (r.evento for r in righe if not r.fatto and not r.evento.ripetuto and not r.evento.facoltativo)
    return next(da_fare, None)


# --------------------------------------------------------------------------- la scheda delle misure


@dataclass(frozen=True)
class RigaScheda:
    nome: str
    valore: str = ""
    manca: str = ""
    """Perché il valore non c'è: un evento, dei punti, il verso di corsa, la calibrazione, il modello."""
    nota: str = ""
    """Una riga di sole parole, larga quanto la scheda, sotto le voci a cui si riferisce."""
    collegamento: str = ""
    """Le parole di un collegamento a un'altra scheda, dopo quello che manca o dopo la nota."""
    porta: str = ALLA_SCHEDA_MUSCOLI
    """Dove porta il collegamento: alla scheda «Muscoli» o al passo Scena."""


class _Lettore:
    """Legge nella sessione le voci di una scheda."""

    def __init__(self, analisi: Analisi, tipo: TipoAnalisi) -> None:
        self.analisi, self.tipo = analisi, tipo
        self.trovati = _eventi_per_etichetta(analisi)
        self.secondi = analisi.secondi_dei_frame()
        self._misure: dict[int, dict[str, MisuraNelFrame]] = {}
        self._passi: list[PassoCorsa] | None = None
        self._serie: dict[str, dict[int, float]] = {}
        self.oggetti = {oggetto.chiave: oggetto for oggetto in oggetti_nel_video(analisi)}
        """Gli oggetti della scena del tipo, come stanno in questa camera."""
        self._del_passaggio: tuple[OggettoNelVideo | None] | None = None
        self._sopra: tuple[int, float] | str | None = None

    def righe(self, voce: VoceScheda) -> list[RigaScheda]:
        match voce:
            case MisuraAlMomento():
                return [self._misura_al_momento(voce)]
            case TempoFraEventi():
                return [self._tempo(voce)]
            case DislivelloAlMomento():
                return [self._dislivello(voce)]
            case VelocitaAlMomento():
                return [self._velocita(voce)]
            case PrimiPassi():
                return self._primi_passi(voce)
            case RiassuntoDeiPassi():
                return self._riassunto()
            case MediaSuiPassi():
                return [self._media_sui_passi(voce)]
            case SeparazioneSuiPassi():
                return [self._separazione_sui_passi(voce)]
            case GinocchioNellAppoggio():
                return self._ginocchio_nell_appoggio(voce)
            case DifferenzaAlMomento():
                return [self._differenza_al_momento(voce)]
            case NellAppoggioPrima():
                return [self._nell_appoggio_prima(voce)]
            case GinocchioNellAppoggioPrima():
                return self._ginocchio_nell_appoggio_prima(voce)
            case BalziDelTriplo():
                return self._balzi_del_triplo(voce)
            case DestraESinistra():
                return [self._destra_e_sinistra(voce)]
            case MassimoDelMuscolo():
                return self._massimo_del_muscolo(voce)
            case MuscoloAlMomento():
                return [self._muscolo_al_momento(voce)]
            case OggettoDallaLinea():
                return [self._oggetto_dalla_linea(voce)]
            case FraDueOggetti():
                return [self._fra_due_oggetti(voce)]
            case DimensioneDegliOggetti():
                return [self._dimensione_degli_oggetti(voce)]
            case PuntoOltreLaLinea():
                return [self._punto_oltre_la_linea(voce)]
            case OstacoloDelPassaggio():
                return [self._ostacolo_del_passaggio(voce)]
            case PiedeDallOstacolo():
                return [self._piede_dall_ostacolo(voce)]
            case MargineSullOstacolo():
                return [self._margine_sull_ostacolo(voce)]
            case MisuraSullOstacolo():
                return [self._misura_sull_ostacolo(voce)]
            case AppoggioDopo():
                return [self._appoggio_dopo(voce)]
            case PassiDopo():
                return [self._passi_dopo(voce)]
            case VelocitaPersa():
                return [self._velocita_persa(voce)]
            case UltimiPassi():
                return [self._ultimi_passi(voce)]
            case PuntaDallOggetto():
                return [self._punta_dall_oggetto(voce)]
            case AppoggioPrima():
                return [self._appoggio_prima(voce)]
            case VelocitaInAvantiEInAlto():
                return [self._velocita_in_avanti_e_in_alto(voce)]
            case AngoloDellaVelocita():
                return [self._angolo_della_velocita(voce)]
            case VelocitaPersaNellAppoggio():
                return [self._velocita_persa_nell_appoggio(voce)]
            case TreBalzi():
                return self._tre_balzi(voce)
        return []

    # ------------------------------------------------------------------- che cosa c'è nella sessione

    def _frame(self, chiave: str) -> int | None:
        evento = self.tipo.evento(chiave)
        return next(iter(_frame_di(evento, self.trovati)), None) if evento is not None else None

    def _manca_evento(self, chiave: str) -> str:
        evento = self.tipo.evento(chiave)
        return f"manca {(evento.nome if evento is not None else chiave).split(':')[0]}"

    def _misura(self, nome: str, lato: str, frame: int) -> MisuraNelFrame | None:
        if frame not in self._misure:
            self._misure[frame] = {m.nome: m for m in self.analisi.misure_nel_frame(frame)}
        return self._misure[frame].get(f"{nome} {lato}")

    def _senza_verso(self) -> bool:
        return self.analisi.orientamento is None and self.analisi.calibrazione(Piano.MOTO) is None

    def _perche_manca(self, misura: str) -> str:
        if misura in _CON_IL_VERSO and self._senza_verso():
            return SENZA_VERSO
        return "mancano i punti: " + ", ".join(_PARTI.get(misura, ()))

    def _punti(self, frame: int) -> dict[str, tuple[float, float]]:
        return {p.punto: (p.x, p.y) for p in self.analisi.punti_nel_frame(frame)}

    def _sul_piano(self, punti: dict[str, tuple[float, float]], nomi: list[str], calibrazione) -> np.ndarray:
        """I punti con quei nomi in metri sul piano della corsa: ognuno sul piano del suo lato, se si sa
        dov'è la camera (la prospettiva)."""
        return self.analisi.in_metri_sul_piano(np.array([punti[n] for n in nomi]), calibrazione, nomi)

    def _lato_davanti(self, frame: int) -> tuple[str | None, str]:
        """Il lato della gamba con il piede più avanti in quel fotogramma, o perché non si può dire."""
        if self._senza_verso():
            return None, SENZA_VERSO
        punti = self._punti(frame)
        nomi = next(
            (
                [f"{nome} dx", f"{nome} sx"]
                for nome in PUNTI_DEL_PIEDE
                if f"{nome} dx" in punti and f"{nome} sx" in punti
            ),
            None,
        )
        if nomi is None:
            return None, "mancano i piedi di tutte e due le gambe"
        piedi = [punti[nome] for nome in nomi]
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is not None:
            in_avanti = self._sul_piano(punti, nomi, calibrazione)[:, 0]
            dx_davanti = in_avanti[0] > in_avanti[1]
        else:
            avanti, _su = self.analisi.orientamento.assi(self.analisi.video.rotazione_gradi)
            dx_davanti = float(np.dot(np.subtract(piedi[0], piedi[1]), avanti)) > 0
        return ("dx" if dx_davanti else "sx"), ""

    def _tutti_i_passi(self) -> list[PassoCorsa]:
        if self._passi is None:
            self._passi = self.analisi.passi()
        return self._passi

    def _frame_dello_stacco(self, passo: PassoCorsa) -> int:
        """Il primo fotogramma con il piede in aria: l'istante dello stacco cade fra quello e il prima."""
        istante = passo.t_contatto_s + passo.contatto_s
        # Meno un decimo di microsecondo: la somma può superare di un niente il tempo del fotogramma giusto.
        return min(int(np.searchsorted(self.secondi, istante - 1e-7)), len(self.secondi) - 1)

    def _ultimo_a_terra(self, passo: PassoCorsa) -> int:
        """L'ultimo fotogramma con il piede a terra: lì si leggono gli angoli «allo stacco»."""
        return max(self._frame_dello_stacco(passo) - 1, passo.frame)

    def _frame_degli_angoli(self, chiave: str, misure: tuple[str, ...] = ()) -> int | None:
        """Il fotogramma in cui leggere gli angoli di un evento: per quelli segnati nel primo fotogramma in
        aria, quello prima; se lì mancano i punti delle `misure`, quello dell'evento."""
        frame = self._frame(chiave)
        if frame is None or chiave not in MOMENTI_IN_ARIA or frame == 0:
            return frame
        prima = frame - 1
        if misure and not any(self._misura(m, lato, prima) for m in misure for lato in LATI):
            return frame
        return prima

    def _valori(self, nome: str) -> dict[int, float]:
        """Una misura standard in tutti i fotogrammi in cui c'è: fotogramma → valore."""
        if nome not in self._serie:
            self._serie[nome] = {}
            for chiave, _ricetta, misura in self.analisi._misure_calcolabili():
                if chiave == nome:
                    frame = np.searchsorted(self.analisi.video.pts, misura.pts)
                    self._serie[nome] = dict(zip(frame.tolist(), misura.valori.tolist(), strict=True))
                    break
        return self._serie[nome]

    # ------------------------------------------------------------------- le voci

    def _lato_della_gamba(self, gamba: str, frame: int) -> tuple[str | None, str]:
        """Il lato della gamba scelta in quel fotogramma («davanti», «dietro», «a terra», «in aria»), o
        perché non si può dire."""
        if gamba in ("davanti", "dietro"):
            scelto, perche = self._lato_davanti(frame)
            primo = "davanti"
        else:
            scelto, perche = self._lato_a_terra(frame)
            primo = "a terra"
        if scelto is None:
            return None, perche
        return (scelto if gamba == primo else self._altro(scelto)), ""

    @staticmethod
    def _altro(lato: str) -> str:
        return next(x for x in LATI if x != lato)

    def _lato_a_terra(self, frame: int) -> tuple[str | None, str]:
        """Il lato del piede più basso in quel fotogramma: a terra, o quello che ha appena lasciato terra."""
        if self._senza_verso():
            return None, SENZA_VERSO
        punti = self._punti(frame)
        nomi = next(
            (
                [f"{nome} dx", f"{nome} sx"]
                for nome in PUNTI_DEL_PIEDE
                if f"{nome} dx" in punti and f"{nome} sx" in punti
            ),
            None,
        )
        if nomi is None:
            return None, "mancano i piedi di tutte e due le gambe"
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is not None:
            in_alto = self._sul_piano(punti, nomi, calibrazione)[:, 1]
            dx_a_terra = in_alto[0] < in_alto[1]
        else:
            _avanti, su = self.analisi.orientamento.assi(self.analisi.video.rotazione_gradi)
            dx_a_terra = float(np.dot(np.subtract(punti[nomi[0]], punti[nomi[1]]), su)) < 0
        return ("dx" if dx_a_terra else "sx"), ""

    def _misura_al_momento(self, voce: MisuraAlMomento) -> RigaScheda:
        frame = self._frame_degli_angoli(voce.momento, (voce.misura,))
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        if voce.gamba:
            decide = frame
            if voce.lato_da:
                decide = self._frame(voce.lato_da)
                if decide is None:
                    return RigaScheda(voce.nome, manca=self._manca_evento(voce.lato_da))
            lato, perche = self._lato_della_gamba(voce.gamba, decide)
            if lato is None:
                return RigaScheda(voce.nome, manca=perche)
            misura = self._misura(voce.misura, lato, frame)
            if misura is None:
                return RigaScheda(f"{voce.nome} ({lato})", manca=self._perche_manca(voce.misura))
            return RigaScheda(f"{voce.nome} ({lato})", formatta_valore(misura))
        presenti = [m for lato in LATI if (m := self._misura(voce.misura, lato, frame)) is not None]
        if not presenti:
            return RigaScheda(voce.nome, manca=self._perche_manca(voce.misura))
        media = replace(presenti[0], valore=float(np.mean([m.valore for m in presenti])))
        return RigaScheda(voce.nome, formatta_valore(media))

    def _tempo(self, voce: TempoFraEventi) -> RigaScheda:
        da, a = self._frame(voce.da), self._frame(voce.a)
        for chiave, frame in ((voce.da, da), (voce.a, a)):
            if frame is None:
                return RigaScheda(voce.nome, manca=self._manca_evento(chiave))
        return RigaScheda(voce.nome, f"{self.secondi[a] - self.secondi[da]:.3f} s")

    def _dislivello(self, voce: DislivelloAlMomento) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        punti, gruppi = self._punti(frame), []
        for nome in (voce.sopra, voce.sotto):
            suoi = [f"{nome} {lato}" for lato in LATI if f"{nome} {lato}" in punti]
            if not suoi:
                return RigaScheda(voce.nome, manca=f"mancano i punti: {voce.sopra}, {voce.sotto}")
            gruppi.append(suoi)
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is None:
            return RigaScheda(voce.nome, manca=SENZA_CALIBRAZIONE)
        # La media dei due lati si fa in metri, dopo aver riportato ogni punto sul piano del suo lato.
        in_alto = [float(np.mean(self._sul_piano(punti, suoi, calibrazione)[:, 1])) for suoi in gruppi]
        return RigaScheda(voce.nome, f"{(in_alto[0] - in_alto[1]) * 100:+.1f} cm")

    def _velocita(self, voce: VelocitaAlMomento) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        moto = self.analisi.moto_di(CENTRO_DI_MASSA)
        if moto is None:
            return RigaScheda(voce.nome, manca="manca il centro di massa: servono i punti del corpo")
        if not moto.in_metri:
            return RigaScheda(voce.nome, manca=SENZA_CALIBRAZIONE)
        righe = np.flatnonzero(moto.frame == frame)
        velocita = moto.moto.velocita[righe[0]] if len(righe) else np.array([np.nan, np.nan])
        if not np.all(np.isfinite(velocita)):
            return RigaScheda(voce.nome, manca="servono i punti del corpo anche nei fotogrammi attorno")
        return RigaScheda(voce.nome, f"{float(np.hypot(*velocita)):.2f} m/s")

    def _primi_passi(self, voce: PrimiPassi) -> list[RigaScheda]:
        passi, dopo = self._tutti_i_passi(), self._frame(voce.dopo)
        if dopo is not None:
            passi = [p for p in passi if p.t_contatto_s >= self.secondi[dopo]]
        if not passi:
            return [RigaScheda("appoggi", manca=SENZA_PASSI)]
        righe = []
        for n, passo in enumerate(passi[: voce.quanti], start=1):
            parti = [f"appoggio {passo.contatto_s:.3f} s"]
            if passo.volo_s is not None:
                parti.append(f"volo {passo.volo_s:.3f} s")
            if passo.lunghezza_m is not None:
                parti.append(f"{passo.lunghezza_m:.2f} m")
            for breve, misura, *quando in voce.misure:
                if passo.video != self.analisi.id_video:
                    continue
                frame = self._ultimo_a_terra(passo) if quando == ["stacco"] else passo.frame
                if misura == SEPARAZIONE_CON_SEGNO:
                    separazione = self._separazione(passo.lato, frame)
                    if separazione is not None:
                        parti.append(f"{breve} {separazione:+.1f}°")
                    continue
                della_gamba = self._misura(misura, passo.lato, frame)
                if della_gamba is not None:
                    parti.append(f"{breve} {formatta_valore(della_gamba)}")
            righe.append(RigaScheda(f"{n}° appoggio ({passo.lato})", " · ".join(parti)))
        return righe

    def _riassunto(self) -> list[RigaScheda]:
        passi = self._tutti_i_passi()
        if not passi:
            return [RigaScheda("passi", manca=SENZA_PASSI)]

        def media(nome: str, valori: list[float | None], formato: str, manca: str) -> RigaScheda:
            buoni = [v for v in valori if v is not None]
            if not buoni:
                return RigaScheda(nome, manca=manca)
            return RigaScheda(nome, formato.format(np.mean(buoni)))

        metri, due = "servono i punti del piede e la calibrazione", "servono due appoggi"
        return [
            RigaScheda("appoggi segnati", str(len(passi))),
            media("appoggio medio", [p.contatto_s for p in passi], "{:.3f} s", SENZA_PASSI),
            media("volo medio", [p.volo_s for p in passi], "{:.3f} s", "serve il contatto dopo lo stacco"),
            media("lunghezza media", [p.lunghezza_m for p in passi], "{:.2f} m", metri),
            media("frequenza media", [p.frequenza_hz for p in passi], "{:.2f} passi/s", due),
            media("velocità media", [p.velocita_m_s for p in passi], "{:.2f} m/s", metri),
        ]

    def _media_sui_passi(self, voce: MediaSuiPassi) -> RigaScheda:
        passi = [p for p in self._tutti_i_passi() if p.video == self.analisi.id_video]
        if not passi:
            return RigaScheda(voce.nome, manca=SENZA_PASSI)
        trovate = []
        for passo in passi:
            frame = passo.frame if voce.quando == "contatto" else self._ultimo_a_terra(passo)
            lato = passo.lato if voce.gamba == "appoggio" else self._altro(passo.lato)
            misura = self._misura(voce.misura, lato, frame)
            if misura is not None:
                trovate.append(misura)
        if not trovate:
            return RigaScheda(voce.nome, manca=self._perche_manca(voce.misura))
        media = replace(trovate[0], valore=float(np.mean([m.valore for m in trovate])))
        quanti = "1 appoggio" if len(trovate) == 1 else f"{len(trovate)} appoggi"
        return RigaScheda(voce.nome, f"{formatta_valore(media)} · {quanti}")

    def _destra_e_sinistra(self, voce: DestraESinistra) -> RigaScheda:
        per_lato = {lato: [p.contatto_s for p in self._tutti_i_passi() if p.lato == lato] for lato in LATI}
        if not all(per_lato.values()):
            return RigaScheda(voce.nome, manca="servono appoggi di tutti e due i piedi")
        return RigaScheda(voce.nome, " · ".join(f"{lato} {np.mean(per_lato[lato]):.3f} s" for lato in LATI))

    # ------------------------------------------------------------------- gli angoli dei passi

    def _separazione(self, appoggio: str, frame: int) -> float | None:
        """La coscia libera meno quella d'appoggio, in gradi (SEPARAZIONE_CON_SEGNO)."""
        ferma = self._misura("inclinazione coscia", appoggio, frame)
        libera = self._misura("inclinazione coscia", self._altro(appoggio), frame)
        return None if ferma is None or libera is None else libera.valore - ferma.valore

    def _separazione_sui_passi(self, voce: SeparazioneSuiPassi) -> RigaScheda:
        passi = [p for p in self._tutti_i_passi() if p.video == self.analisi.id_video]
        if not passi:
            return RigaScheda(voce.nome, manca=SENZA_PASSI)
        valori = []
        for passo in passi:
            frame = passo.frame if voce.quando == "contatto" else self._ultimo_a_terra(passo)
            if (separazione := self._separazione(passo.lato, frame)) is not None:
                valori.append(separazione)
        if not valori:
            return RigaScheda(voce.nome, manca=self._perche_manca("inclinazione coscia"))
        quanti = "1 appoggio" if len(valori) == 1 else f"{len(valori)} appoggi"
        return RigaScheda(voce.nome, f"{np.mean(valori):+.1f}° · {quanti}")

    def _ginocchi(self, lato: str, da: int, a: int) -> list[float]:
        """L'angolo interno del ginocchio di quel lato nei fotogrammi da `da` ad `a` compreso, dove c'è."""
        valori = self._valori(f"angolo interno ginocchio {lato}")
        return [valori[f] for f in range(da, a + 1) if f in valori]

    def _ginocchio_nell_appoggio(self, voce: GinocchioNellAppoggio) -> list[RigaScheda]:
        passi = [p for p in self._tutti_i_passi() if p.video == self.analisi.id_video]
        if not passi:
            return [RigaScheda(voce.nome, manca=SENZA_PASSI)]
        minimi, piega, distende = [], [], []
        for passo in passi:
            ultimo = self._ultimo_a_terra(passo)
            ginocchi = self._ginocchi(passo.lato, passo.frame, ultimo)
            contatto = self._misura("angolo interno ginocchio", passo.lato, passo.frame)
            fine = self._misura("angolo interno ginocchio", passo.lato, ultimo)
            if contatto is None or fine is None or len(ginocchi) < 2:
                continue
            minimo = min(ginocchi)
            minimi.append(minimo)
            piega.append(contatto.valore - minimo)
            distende.append(fine.valore - minimo)
        if not minimi:
            return [RigaScheda(voce.nome, manca="servono i punti della gamba in tutto l'appoggio")]
        quanti = "1 appoggio" if len(minimi) == 1 else f"{len(minimi)} appoggi"
        return [
            RigaScheda(f"{voce.nome}: il più piegato", f"{np.mean(minimi):.1f}° · {quanti}"),
            RigaScheda(f"{voce.nome}: quanto si piega dal contatto", f"{np.mean(piega):.1f}°"),
            RigaScheda(f"{voce.nome}: quanto si distende fino allo stacco", f"{np.mean(distende):.1f}°"),
        ]

    def _differenza_al_momento(self, voce: DifferenzaAlMomento) -> RigaScheda:
        frame = self._frame_degli_angoli(voce.momento, (voce.prima, voce.seconda))
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        prime = [m for lato in LATI if (m := self._misura(voce.prima, lato, frame)) is not None]
        if not prime:
            return RigaScheda(voce.nome, manca=self._perche_manca(voce.prima))
        decide = self._frame(voce.lato_da) if voce.lato_da else frame
        if decide is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.lato_da))
        lato, perche = self._lato_della_gamba(voce.gamba, decide) if voce.gamba else ("dx", "")
        if lato is None:
            return RigaScheda(voce.nome, manca=perche)
        seconda = self._misura(voce.seconda, lato, frame)
        if seconda is None:
            return RigaScheda(voce.nome, manca=self._perche_manca(voce.seconda))
        differenza = float(np.mean([m.valore for m in prime])) - seconda.valore
        return RigaScheda(f"{voce.nome} ({lato})", f"{differenza:+.1f}°")

    def _appoggio_che_finisce(self, momento: str) -> tuple[int, str, int] | str:
        """L'appoggio che finisce con un evento: (fotogramma del contatto, lato, fotogramma dell'evento), o
        perché non c'è."""
        frame = self._frame(momento)
        if frame is None:
            return self._manca_evento(momento)
        contatti = sorted(
            (f, etichetta.removeprefix("contatto "))
            for etichetta in CONTATTI
            for f in self.trovati.get(etichetta, [])
            if f < frame
        )
        if not contatti:
            return "manca il contatto prima (dx o sx)"
        contatto, lato = contatti[-1]
        if any(contatto < f < frame for f in self.trovati.get(f"stacco {lato}", [])):
            # quel piede si è già staccato: il contatto è di un appoggio di prima
            return "manca il contatto dell'appoggio di stacco"
        if self.secondi[frame] - self.secondi[contatto] > APPOGGIO_PIU_LUNGO_S:
            # troppo lungo per un appoggio: in mezzo c'è un volo, il contatto dell'appoggio non è segnato
            return "manca il contatto dell'appoggio di stacco"
        return contatto, lato, frame

    def _nell_appoggio_prima(self, voce: NellAppoggioPrima) -> RigaScheda:
        appoggio = self._appoggio_che_finisce(voce.momento)
        if isinstance(appoggio, str):
            return RigaScheda(voce.nome, manca=appoggio)
        contatto, lato, fine = appoggio
        frame = contatto if voce.quando == "contatto" else max(fine - 1, contatto)
        if voce.misura == "inclinazione busto":
            presenti = [m for x in LATI if (m := self._misura(voce.misura, x, frame)) is not None]
            if not presenti:
                return RigaScheda(voce.nome, manca=self._perche_manca(voce.misura))
            media = replace(presenti[0], valore=float(np.mean([m.valore for m in presenti])))
            return RigaScheda(voce.nome, formatta_valore(media))
        lato = lato if voce.gamba == "appoggio" else self._altro(lato)
        misura = self._misura(voce.misura, lato, frame)
        if misura is None:
            return RigaScheda(f"{voce.nome} ({lato})", manca=self._perche_manca(voce.misura))
        return RigaScheda(f"{voce.nome} ({lato})", formatta_valore(misura))

    def _ginocchio_nell_appoggio_prima(self, voce: GinocchioNellAppoggioPrima) -> list[RigaScheda]:
        appoggio = self._appoggio_che_finisce(voce.momento)
        if isinstance(appoggio, str):
            return [RigaScheda(voce.nome, manca=appoggio)]
        contatto, lato, fine = appoggio
        ginocchi = self._ginocchi(lato, contatto, max(fine - 1, contatto))
        primo = self._misura("angolo interno ginocchio", lato, contatto)
        if primo is None or len(ginocchi) < 2:
            return [RigaScheda(voce.nome, manca="servono i punti della gamba in tutto l'appoggio")]
        return [
            RigaScheda(f"{voce.nome} ({lato}): il più piegato", f"{min(ginocchi):.1f}°"),
            RigaScheda(
                f"{voce.nome} ({lato}): quanto si piega dal contatto", f"{primo.valore - min(ginocchi):.1f}°"
            ),
        ]

    def _balzi_del_triplo(self, voce: BalziDelTriplo) -> list[RigaScheda]:
        """Per hop, step e jump: l'appoggio di stacco di ognuno e i suoi angoli. C'è solo nel triplo."""
        stacco = self._frame(voce.stacco)
        if stacco is None:
            return []
        un_frame = float(np.median(np.diff(self.secondi))) if len(self.secondi) > 1 else 0.0
        dopo = [
            p for p in self._tutti_i_passi()
            if p.video == self.analisi.id_video and p.t_contatto_s >= self.secondi[stacco] - un_frame
        ]  # fmt: skip
        if not dopo:
            return []  # è un lungo
        appoggi = [self._appoggio_che_finisce(voce.stacco)]
        appoggi += [(p.frame, p.lato, self._frame_dello_stacco(p)) for p in dopo[:2]]
        righe = []
        for nome, appoggio in zip(("hop", "step", "jump"), appoggi, strict=False):
            if isinstance(appoggio, str):
                righe.append(RigaScheda(nome, manca=appoggio))
                continue
            contatto, lato, fine = appoggio
            a_terra = max(fine - 1, contatto)
            parti = []
            ginocchi = self._ginocchi(lato, contatto, max(fine - 1, contatto))
            if len(ginocchi) >= 2:
                parti.append(f"ginocchio più piegato {min(ginocchi):.1f}°")
            busto = [
                float(np.mean([m.valore for m in presenti]))
                for f in (contatto, a_terra)
                if (presenti := [m for x in LATI if (m := self._misura("inclinazione busto", x, f))])
            ]
            if len(busto) == 2:
                parti.append(f"busto {busto[0]:+.1f}° → {busto[1]:+.1f}°")
            if (libera := self._misura("inclinazione coscia", self._altro(lato), a_terra)) is not None:
                parti.append(f"coscia libera {libera.valore:+.1f}°")
            veloce = self._velocita_del_centro_di_massa(fine)
            if not isinstance(veloce, str):
                parti.append(f"stacco {np.degrees(np.arctan2(veloce[1], veloce[0])):.1f}°")
            if parti:
                righe.append(RigaScheda(f"{nome} ({lato})", " · ".join(parti)))
            else:
                righe.append(RigaScheda(f"{nome} ({lato})", manca="servono i punti del corpo nell'appoggio"))
        return righe

    # ------------------------------------------------------------------- dal modello dell'atleta

    def _massimo_del_muscolo(self, voce: MassimoDelMuscolo) -> list[RigaScheda]:
        """Il massimo più grande fra i due lati, quando cade rispetto al piede di quel lato (in un
        ciclo intero, fra due suoi contatti) e, se chiesto, i due lati uno accanto all'altro."""
        nome = f"{voce.nome}: massimo"
        per_lato = {
            lato: massimo
            for lato in LATI
            if (massimo := massimo_del_lato(self.analisi, voce.muscolo, lato)) is not None
        }
        if not per_lato:
            return [RigaScheda(nome, manca="nel modello quel muscolo non c'è")]
        lato, massimo = max(per_lato.items(), key=lambda trovato: trovato[1].valore)
        righe = [RigaScheda(nome, f"{massimo.valore:+.1f}%")]
        quando = quando_dal_piede(self.analisi, massimo.fotogramma, lato) if massimo.intero else None
        if quando is not None:
            righe.append(RigaScheda("quando", f"{quando} {lato}"))
        else:  # fuori da un ciclo intero l'evento più vicino può essere lontano: non si dice
            righe.append(RigaScheda("quando", manca=f"servono due contatti del piede {lato}"))
        if voce.lati:
            lati = " · ".join(f"{quale} {suo.valore:+.1f}%" for quale, suo in per_lato.items())
            righe.append(RigaScheda("destra e sinistra", lati))
        return righe

    def _muscolo_al_momento(self, voce: MuscoloAlMomento) -> RigaScheda:
        """Le due gambe si dicono come stanno nei «pronti», anche in un momento dopo: quella davanti
        resta quella del blocco davanti."""
        for momento in (voce.momento, "pronti"):
            if self._frame(momento) is None:
                return RigaScheda(voce.nome, manca=self._manca_evento(momento))
        davanti, perche = self._lato_davanti(self._frame("pronti"))
        if davanti is None:
            return RigaScheda(voce.nome, manca=perche)
        dietro = next(lato for lato in LATI if lato != davanti)
        frame = self._frame(voce.momento)
        valori = [
            allungamento_nel_frame(self.analisi, voce.muscolo, lato, frame) for lato in (davanti, dietro)
        ]
        if None in valori:
            return RigaScheda(voce.nome, manca="lì il modello non c'è")
        return RigaScheda(voce.nome, f"davanti {valori[0]:+.1f}% · dietro {valori[1]:+.1f}%")

    # ------------------------------------------------------------------- dagli oggetti della scena

    def _manca_la_distanza(self, oggetto: OggettoNelVideo | None) -> str:
        """Perché di un oggetto non si sa quanto dista dalla linea."""
        if oggetto is None or not oggetto.messo:
            return DA_METTERE
        if self.analisi.calibrazione(Piano.MOTO) is None:
            return "serve la calibrazione, o la distanza scritta"
        return "manca la linea"

    def _oggetto_dalla_linea(self, voce: OggettoDallaLinea) -> RigaScheda:
        oggetto = self.oggetti.get(voce.oggetto)
        if oggetto is None or oggetto.dalla_linea_m is None:
            return RigaScheda(voce.nome, manca=self._manca_la_distanza(oggetto))
        come = "scritto" if oggetto.scritta else "dal video"
        return RigaScheda(voce.nome, f"{oggetto.dalla_linea_m:.2f} m · {come}")

    def _fra_due_oggetti(self, voce: FraDueOggetti) -> RigaScheda:
        """Dalle distanze dalla linea; se mancano, da dove i due oggetti stanno sul piano della corsa:
        per sapere quanto distano fra loro la linea non serve."""
        due = [self.oggetti.get(chiave) for chiave in (voce.primo, voce.secondo)]
        for oggetto in due:
            if oggetto is None or not oggetto.messo:
                return RigaScheda(voce.nome, manca=DA_METTERE)
        if all(oggetto.x_m is not None for oggetto in due):
            return RigaScheda(voce.nome, f"{abs(due[0].x_m - due[1].x_m):.2f} m")
        if all(oggetto.nel_piano is not None and not oggetto.scritta for oggetto in due):
            return RigaScheda(voce.nome, f"{abs(due[0].nel_piano[0] - due[1].nel_piano[0]):.2f} m")
        mancante = next(oggetto for oggetto in due if oggetto.x_m is None)
        return RigaScheda(voce.nome, manca=self._manca_la_distanza(mancante))

    def _dimensione_degli_oggetti(self, voce: DimensioneDegliOggetti) -> RigaScheda:
        dette = []
        for breve, chiave in voce.oggetti:
            oggetto = self.oggetti.get(chiave)
            detta = None if oggetto is None else dimensione_detta(oggetto, voce.dimensione)
            if detta is not None:
                misurata = " (dal video)" if voce.dimensione in oggetto.dal_video else ""
                dette.append(f"{breve} {detta}{misurata}")
        if not dette:
            return RigaScheda(voce.nome, manca="da scrivere nel passo Scena")
        return RigaScheda(voce.nome, " · ".join(dette))

    def _punto_oltre_la_linea(self, voce: PuntoOltreLaLinea) -> RigaScheda:
        """La media dei due lati del punto, lungo la corsa, meno la linea: positivo oltre la linea."""
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        punti = self._punti(frame)
        suoi = [f"{voce.punto} {lato}" for lato in LATI if f"{voce.punto} {lato}" in punti]
        if not suoi:
            return RigaScheda(voce.nome, manca=f"mancano i punti: {voce.punto}")
        linea = self.oggetti.get(LINEA)
        if linea is None or linea.posto is None:
            return RigaScheda(voce.nome, manca="manca la linea", **ALLA_SCENA)
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is None or linea.nel_piano is None:
            return RigaScheda(voce.nome, manca=SENZA_CALIBRAZIONE)
        in_avanti = float(np.mean(self._sul_piano(punti, suoi, calibrazione)[:, 0]))
        return RigaScheda(voce.nome, f"{(in_avanti - linea.nel_piano[0]) * 100:+.1f} cm")

    def dalla_scena(self, gruppo: GruppoScheda) -> list[RigaScheda]:
        """Le righe di un gruppo che viene dagli oggetti della scena: finché non ce n'è nessuno, una riga
        sola che dice dove si mettono."""
        if not any(oggetto.messo for oggetto in self.oggetti.values()):
            return [RigaScheda("oggetti della scena", manca=DA_METTERE, **ALLA_SCENA)]
        return [riga for voce in gruppo.voci for riga in self.righe(voce)]

    # ------------------------------------------------------------------- il passaggio di un ostacolo

    def _piede_a_terra(self, frame: int) -> tuple[float, float] | None:
        """Sul piano della corsa, il piede più basso in quel fotogramma: è quello che sta a terra. Di ogni
        piede si prende il primo punto che c'è (metatarso, punta, tallone, caviglia)."""
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is None:
            return None
        punti = self._punti(frame)
        piedi = [
            f"{nome} {lato}"
            for lato in LATI
            if (nome := next((n for n in PUNTI_DEL_PIEDE if f"{n} {lato}" in punti), None)) is not None
        ]
        if not piedi:
            return None
        nel_piano = self._sul_piano(punti, piedi, calibrazione)
        avanti, alto = nel_piano[int(np.argmin(nel_piano[:, 1]))]
        return float(avanti), float(alto)

    def _piede_all_evento(self, chiave: str) -> tuple[float, float] | None:
        """Il piede a terra a un evento. Lo stacco è segnato nel primo fotogramma in aria: il piede si
        legge in quello prima, l'ultimo a terra, se lì i punti ci sono."""
        frame = self._frame(chiave)
        if frame is None:
            return None
        prima = self._piede_a_terra(frame - 1) if chiave in MOMENTI_DI_STACCO and frame > 0 else None
        return prima or self._piede_a_terra(frame)

    def _ostacolo(self) -> OggettoNelVideo | None:
        """L'ostacolo che l'atleta passa. Se nel video ce n'è più d'uno: quello più vicino al punto di
        mezzo fra lo stacco d'attacco e l'atterraggio; senza quei due, il primo messo."""
        if self._del_passaggio is None:
            ostacoli = [o for o in self.oggetti.values() if o.oggetto.forma == "ostacolo" and o.messo]
            scelto = ostacoli[0] if ostacoli else None
            piedi = [p for c in ("attacco", "atterraggio") if (p := self._piede_all_evento(c)) is not None]
            con_il_posto = [o for o in ostacoli if o.nel_piano is not None]
            if len(ostacoli) > 1 and piedi and con_il_posto:
                mezzo = float(np.mean([piede[0] for piede in piedi]))
                scelto = min(con_il_posto, key=lambda o: abs(o.nel_piano[0] - mezzo))
            self._del_passaggio = (scelto,)
        return self._del_passaggio[0]

    def _ostacolo_del_passaggio(self, voce: OstacoloDelPassaggio) -> RigaScheda:
        ostacolo = self._ostacolo()
        if ostacolo is None:
            return RigaScheda(voce.nome, manca=DA_METTERE, **ALLA_SCENA)
        alto = dimensione_detta(ostacolo, ALTEZZA)
        if alto is None:
            return RigaScheda(voce.nome, manca="altezza da dire", **ALLA_SCENA)
        numero = [] if ostacolo.numero is None else [f"n° {ostacolo.numero}"]
        da_dove = "scritto"
        if ALTEZZA in ostacolo.della_gara:
            da_dove = "dalla gara"
        elif ALTEZZA in ostacolo.dal_video:
            da_dove = "dal video"
        return RigaScheda(voce.nome, " · ".join([*numero, f"alto {alto}", da_dove]))

    def _manca_l_ostacolo(self) -> str:
        """Perché dell'ostacolo non si sa dove sta sul piano della corsa; vuoto se si sa."""
        ostacolo = self._ostacolo()
        if ostacolo is None or ostacolo.posto is None:
            return "manca l'ostacolo"
        return "" if ostacolo.nel_piano is not None else SENZA_CALIBRAZIONE

    def _piede_dall_ostacolo(self, voce: PiedeDallOstacolo) -> RigaScheda:
        if self._frame(voce.momento) is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        if manca := self._manca_l_ostacolo():
            return RigaScheda(voce.nome, manca=manca)
        piede = self._piede_all_evento(voce.momento)
        if piede is None:
            return RigaScheda(voce.nome, manca="mancano i punti del piede")
        ostacolo = self._ostacolo().nel_piano[0]
        distanza = piede[0] - ostacolo if voce.dopo else ostacolo - piede[0]
        return RigaScheda(voce.nome, f"{distanza:.2f} m")

    def _sopra_l_ostacolo(self) -> tuple[int, float] | str:
        """Il fotogramma più vicino a quando il centro di massa è sopra l'ostacolo, e la sua altezza in
        quel momento sul piano della corsa (fra un fotogramma e l'altro, in proporzione); o perché non
        si può dire. Se i due eventi ci sono, si guarda solo fra loro."""
        if self._sopra is None:
            self._sopra = self._cerca_sopra_l_ostacolo()
        return self._sopra

    def _cerca_sopra_l_ostacolo(self) -> tuple[int, float] | str:
        if manca := self._manca_l_ostacolo():
            return manca
        moto = self.analisi.moto_di(CENTRO_DI_MASSA)
        if moto is None or not len(moto.frame):
            return SENZA_CENTRO_DI_MASSA
        if moto.metri is None:
            return SENZA_CALIBRAZIONE
        dove = moto.metri  # calcolato in metri, con i punti dei due lati ognuno sul piano del suo lato
        frame, ostacolo = np.asarray(moto.frame), self._ostacolo().nel_piano[0]
        da, a = self._frame("attacco"), self._frame("atterraggio")
        for i in range(len(frame) - 1):
            if da is not None and a is not None and not (da - 1 <= frame[i] and frame[i + 1] <= a + 1):
                continue
            prima, dopo = dove[i, 0] - ostacolo, dove[i + 1, 0] - ostacolo
            if prima * dopo > 0 or prima == dopo:
                continue
            quota = -prima / (dopo - prima)
            alto = dove[i, 1] + quota * (dove[i + 1, 1] - dove[i, 1])
            return int(frame[i] if quota < 0.5 else frame[i + 1]), float(alto)
        return "servono i punti del corpo nei fotogrammi sopra l'ostacolo"

    def _margine_sull_ostacolo(self, voce: MargineSullOstacolo) -> RigaScheda:
        ostacolo = self._ostacolo()
        if ostacolo is not None and ALTEZZA not in ostacolo.dimensioni:
            return RigaScheda(voce.nome, manca="altezza da dire", **ALLA_SCENA)
        sopra = self._sopra_l_ostacolo()
        if isinstance(sopra, str):
            return RigaScheda(voce.nome, manca=sopra)
        cima = ostacolo.nel_piano[1] + ostacolo.dimensioni[ALTEZZA]
        return RigaScheda(voce.nome, f"{(sopra[1] - cima) * 100:.1f} cm")

    def _misura_sull_ostacolo(self, voce: MisuraSullOstacolo) -> RigaScheda:
        sopra = self._sopra_l_ostacolo()
        if isinstance(sopra, str):
            return RigaScheda(voce.nome, manca=sopra)
        presenti = [m for lato in LATI if (m := self._misura(voce.misura, lato, sopra[0])) is not None]
        if not presenti:
            return RigaScheda(voce.nome, manca=self._perche_manca(voce.misura))
        media = replace(presenti[0], valore=float(np.mean([m.valore for m in presenti])))
        return RigaScheda(voce.nome, formatta_valore(media))

    def _segnati(self, etichette: tuple[str, ...]) -> list[int]:
        """I fotogrammi degli eventi con quelle etichette, in ordine."""
        return sorted(frame for etichetta in etichette for frame in self.trovati.get(etichetta, []))

    def _appoggio_dopo(self, voce: AppoggioDopo) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        stacco = next((f for f in self._segnati(STACCHI) if f > frame), None)
        if stacco is None:
            return RigaScheda(voce.nome, manca="manca lo stacco dopo (dx o sx)")
        return RigaScheda(voce.nome, f"{self.secondi[stacco] - self.secondi[frame]:.3f} s")

    def _passi_dopo(self, voce: PassiDopo) -> RigaScheda:
        """Le lunghezze dei passi dopo l'evento, dalla tabella dei passi: serve che il contatto dell'evento
        sia segnato anche come contatto di un piede, perché il primo passo parte da lì."""
        frame = self._frame(voce.dopo)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.dopo))
        un_frame = float(np.median(np.diff(self.secondi))) if len(self.secondi) > 1 else 0.0
        quando = self.secondi[frame]
        dopo = [p for p in self._tutti_i_passi() if p.t_contatto_s >= quando - un_frame]
        if not dopo or dopo[0].t_contatto_s > quando + un_frame:
            return RigaScheda(voce.nome, manca="segna quel contatto anche come contatto dx o sx")
        lunghezze = [p.lunghezza_m for p in dopo[1 : voce.quanti + 1] if p.lunghezza_m is not None]
        if not lunghezze:
            return RigaScheda(
                voce.nome, manca="servono i contatti dopo, con i punti del piede e la calibrazione"
            )
        quanti = "" if len(lunghezze) == voce.quanti else f" · {len(lunghezze)} di {voce.quanti}"
        return RigaScheda(voce.nome, " · ".join(f"{lunga:.2f}" for lunga in lunghezze) + f" m{quanti}")

    def _velocita_persa(self, voce: VelocitaPersa) -> RigaScheda:
        """La velocità in avanti del centro di massa al contatto prima del primo evento meno quella allo
        stacco dopo il secondo: quanta se ne va nell'appoggio di stacco, nel volo e nell'atterraggio."""
        da, a = self._frame(voce.da), self._frame(voce.a)
        for chiave, frame in ((voce.da, da), (voce.a, a)):
            if frame is None:
                return RigaScheda(voce.nome, manca=self._manca_evento(chiave))
        contatto = next((f for f in reversed(self._segnati(CONTATTI)) if f < da), None)
        stacco = next((f for f in self._segnati(STACCHI) if f > a), None)
        if contatto is None or stacco is None:
            return RigaScheda(
                voce.nome, manca="servono il contatto prima dello stacco e lo stacco dopo l'atterraggio"
            )
        moto = self.analisi.moto_di(CENTRO_DI_MASSA)
        if moto is None:
            return RigaScheda(voce.nome, manca=SENZA_CENTRO_DI_MASSA)
        if not moto.in_metri:
            return RigaScheda(voce.nome, manca=SENZA_CALIBRAZIONE)
        veloci = []
        for frame in (contatto, stacco):
            righe = np.flatnonzero(moto.frame == frame)
            veloci.append(float(moto.moto.velocita[righe[0], 0]) if len(righe) else float("nan"))
        if not np.all(np.isfinite(veloci)):
            return RigaScheda(voce.nome, manca="servono i punti del corpo anche in quei due appoggi")
        return RigaScheda(
            voce.nome, f"{veloci[0] - veloci[1]:.2f} m/s · da {veloci[0]:.2f} a {veloci[1]:.2f}"
        )

    # ------------------------------------------------------------------- lo stacco di un salto

    def _velocita_del_centro_di_massa(self, frame: int) -> tuple[float, float] | str:
        """In avanti e in alto, in metri al secondo, in quel fotogramma; o perché non si può dire."""
        moto = self.analisi.moto_di(CENTRO_DI_MASSA)
        if moto is None:
            return SENZA_CENTRO_DI_MASSA
        if not moto.in_metri:
            return SENZA_CALIBRAZIONE
        righe = np.flatnonzero(moto.frame == frame)
        veloce = moto.moto.velocita[righe[0]] if len(righe) else np.array([np.nan, np.nan])
        if not np.all(np.isfinite(veloce)):
            return SENZA_PUNTI_ATTORNO
        return float(veloce[0]), float(veloce[1])

    def _ultimi_passi(self, voce: UltimiPassi) -> RigaScheda:
        """Dalla tabella dei passi: gli appoggi prima dell'evento. La lunghezza di un appoggio è quella
        del passo che ci arriva; l'ultimo è quello da cui si stacca."""
        frame = self._frame(voce.prima)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.prima))
        prima = [p for p in self._tutti_i_passi() if p.t_contatto_s < self.secondi[frame]]
        lunghi = [p.lunghezza_m for p in prima[-voce.quanti :]]
        nomi = ["ultimo", "penultimo", "terzultimo"][: len(lunghi)][::-1]
        detti = [
            f"{nome} {lungo:.2f} m" for nome, lungo in zip(nomi, lunghi, strict=True) if lungo is not None
        ]
        if not detti:
            manca = "servono i contatti degli ultimi passi, con i punti del piede e la calibrazione"
            return RigaScheda(voce.nome, manca=manca)
        return RigaScheda(voce.nome, " · ".join(detti))

    def _punta_dall_oggetto(self, voce: PuntaDallOggetto) -> RigaScheda:
        """La punta del piede più basso nell'ultimo fotogramma a terra, e la linea dell'oggetto."""
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        oggetto = self.oggetti.get(voce.oggetto)
        if oggetto is None or oggetto.posto is None:
            return RigaScheda(
                voce.nome, manca=f"manca l'{oggetto.oggetto.nome if oggetto else 'oggetto'}", **ALLA_SCENA
            )
        calibrazione = self.analisi.calibrazione(Piano.MOTO)
        if calibrazione is None or oggetto.nel_piano is None:
            return RigaScheda(voce.nome, manca=SENZA_CALIBRAZIONE)
        for quando in [frame - 1, frame] if frame > 0 else [frame]:
            punti = self._punti(quando)
            punte = [f"punta {lato}" for lato in LATI if f"punta {lato}" in punti]
            if punte:
                nel_piano = self._sul_piano(punti, punte, calibrazione)
                punta = float(nel_piano[int(np.argmin(nel_piano[:, 1])), 0])
                prima = oggetto.nel_piano[0] - punta
                dove = "prima della linea di stacco" if prima >= 0 else "oltre la linea di stacco"
                return RigaScheda(voce.nome, f"{abs(prima) * 100:.1f} cm {dove}")
        return RigaScheda(voce.nome, manca="manca la punta del piede di stacco")

    def _appoggio_prima(self, voce: AppoggioPrima) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        contatto = next((f for f in reversed(self._segnati(CONTATTI)) if f < frame), None)
        if contatto is None:
            return RigaScheda(voce.nome, manca="manca il contatto prima (dx o sx)")
        return RigaScheda(voce.nome, f"{self.secondi[frame] - self.secondi[contatto]:.3f} s")

    def _velocita_in_avanti_e_in_alto(self, voce: VelocitaInAvantiEInAlto) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        veloce = self._velocita_del_centro_di_massa(frame)
        if isinstance(veloce, str):
            return RigaScheda(voce.nome, manca=veloce)
        return RigaScheda(voce.nome, f"{veloce[0]:.2f} m/s in avanti · {veloce[1]:.2f} m/s in alto")

    def _angolo_della_velocita(self, voce: AngoloDellaVelocita) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        veloce = self._velocita_del_centro_di_massa(frame)
        if isinstance(veloce, str):
            return RigaScheda(voce.nome, manca=veloce)
        return RigaScheda(voce.nome, f"{np.degrees(np.arctan2(veloce[1], veloce[0])):.1f}°")

    def _velocita_persa_nell_appoggio(self, voce: VelocitaPersaNellAppoggio) -> RigaScheda:
        frame = self._frame(voce.momento)
        if frame is None:
            return RigaScheda(voce.nome, manca=self._manca_evento(voce.momento))
        contatto = next((f for f in reversed(self._segnati(CONTATTI)) if f < frame), None)
        if contatto is None:
            return RigaScheda(voce.nome, manca="manca il contatto prima (dx o sx)")
        veloci = [self._velocita_del_centro_di_massa(f) for f in (contatto, frame)]
        for veloce in veloci:
            if isinstance(veloce, str):
                return RigaScheda(voce.nome, manca=veloce)
        entra, esce = veloci[0][0], veloci[1][0]
        return RigaScheda(voce.nome, f"{entra - esce:.2f} m/s · da {entra:.2f} a {esce:.2f}")

    def _tre_balzi(self, voce: TreBalzi) -> list[RigaScheda]:
        """Solo nel triplo, cioè se dopo lo stacco ci sono altri contatti: le lunghezze dei tre balzi, da
        dove appoggia il piede, e la parte di ognuno sul totale."""
        stacco = self._frame(voce.stacco)
        if stacco is None:
            return []
        un_frame = float(np.median(np.diff(self.secondi))) if len(self.secondi) > 1 else 0.0
        passi = self._tutti_i_passi()
        dopo = [p for p in passi if p.t_contatto_s >= self.secondi[stacco] - un_frame]
        if not dopo:
            return []  # dopo lo stacco non ci sono contatti: è un lungo
        prima = [p for p in passi if p.t_contatto_s < self.secondi[stacco] - un_frame]
        atterraggio = self._frame(voce.atterraggio)
        piede = None if atterraggio is None else self._piede_a_terra(atterraggio)
        if len(dopo) < 2 or not prima:
            return [RigaScheda(voce.nome, manca="servono i contatti dei due balzi dopo lo stacco")]
        if piede is None:
            perche = (
                self._manca_evento(voce.atterraggio) if atterraggio is None else "mancano i punti del piede"
            )
            return [RigaScheda(voce.nome, manca=perche)]
        dove = [prima[-1].x_contatto_m, dopo[0].x_contatto_m, dopo[1].x_contatto_m, piede[0]]
        if any(x is None for x in dove):
            return [
                RigaScheda(voce.nome, manca="servono i punti del piede a ogni appoggio, e la calibrazione")
            ]
        balzi = np.diff(dove)
        parti = " · ".join(f"{quota:.0f}%" for quota in 100 * balzi / balzi.sum())
        return [
            RigaScheda(voce.nome, " · ".join(f"{balzo:.2f}" for balzo in balzi) + " m"),
            RigaScheda("sul totale", f"{parti} di {balzi.sum():.2f} m"),
        ]

    def dal_modello(self, gruppo: GruppoScheda) -> list[RigaScheda]:
        """Le righe di un gruppo che viene dal modello: i numeri se c'è, altrimenti che manca."""
        come = stato(self.analisi)
        if self.analisi.scheletro is None:
            return [
                RigaScheda(MODELLO, manca="serve il modello", collegamento="calcolalo nella scheda Muscoli")
            ]
        if come is Stato.ALTRA_CAMERA:
            return [RigaScheda(MODELLO, manca="è di un'altra camera", collegamento="scheda Muscoli")]
        righe = [riga for voce in gruppo.voci for riga in self.righe(voce)]
        if come is Stato.DA_RIFARE:
            righe.append(RigaScheda(MODELLO, manca="da rifare", collegamento="scheda Muscoli"))
        nota = "Allungamento in percento della lunghezza in piedi. Solo nel piano della corsa."
        righe.append(
            RigaScheda("", nota=nota, collegamento="" if come is Stato.DA_RIFARE else "scheda Muscoli")
        )
        return righe


def scheda_del_tipo(analisi: Analisi, con_il_modello: bool = False) -> list[tuple[str, list[RigaScheda]]]:
    """Le misure pronte del tipo della sessione, a gruppi: per ogni voce il valore o che cosa manca.
    I gruppi che vengono dal modello dell'atleta ci sono solo se il modello è già calcolato, o se su
    questo PC lo si può calcolare (`con_il_modello`)."""
    tipo = tipo_di_analisi(analisi.tipo_analisi)
    if tipo is None or not tipo.scheda:
        return []
    lettore = _Lettore(analisi, tipo)
    gruppi = []
    for gruppo in tipo.scheda:
        if gruppo.dalla_scena:
            gruppi.append((gruppo.titolo, lettore.dalla_scena(gruppo)))
        elif not gruppo.dal_modello:
            gruppi.append((gruppo.titolo, [riga for voce in gruppo.voci for riga in lettore.righe(voce)]))
        elif con_il_modello or analisi.scheletro is not None:
            gruppi.append((gruppo.titolo, lettore.dal_modello(gruppo)))
    return [(titolo, righe) for titolo, righe in gruppi if righe]  # un gruppo senza righe non serve


# --------------------------------------------------------------------------- nella finestra


class _Riga(QWidget):
    """Una riga della lista: il segno, il nome (un clic porta al fotogramma), il tempo o «Segna qui»."""

    def __init__(self, evento: EventoDelTipo) -> None:
        super().__init__()
        self.evento = evento
        self.frame: int | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.segno = QLabel()
        self.segno.setFixedWidth(16)
        self.nome = QPushButton(evento.nome)
        self.nome.setProperty("riga", "lista")
        self.nome.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.nome.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nome.setToolTip(f"Si segna in: {evento.dove}")
        self.quando = QLabel()
        self.quando.setProperty("ruolo", "tenue")
        self.segna = QPushButton("Segna qui · Invio")
        self.segna.setProperty("tipo", "primario")
        self.segna.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.segna.setToolTip(f"Segna nel fotogramma in cui sei: {evento.dove}")
        riga = QHBoxLayout(self)
        riga.setContentsMargins(8, 2, 4, 2)
        riga.setSpacing(6)
        riga.addWidget(self.segno)
        riga.addWidget(self.nome, 1)
        riga.addWidget(self.quando)
        riga.addWidget(self.segna)

    def mostra(self, riga: RigaLista, prossima: bool) -> None:
        self.frame = riga.frame
        colore, segno = (VERDE, "✓") if riga.fatto else (ARANCIONE, "→") if prossima else (TESTO_TENUE, "○")
        self.segno.setText(f'<b style="color:{colore}">{segno}</b>')
        offerta = riga.evento.facoltativo and not riga.fatto  # si può segnare, ma nessuno lo aspetta
        self.quando.setText(riga.quando)
        self.quando.setVisible(not prossima and not offerta)
        self.segna.setVisible(prossima or offerta)
        self.segna.setText("Segna qui · Invio" if prossima else "Segna qui")
        tipo = "primario" if prossima else ""
        if (self.segna.property("tipo") or "") != tipo:
            self.segna.setProperty("tipo", tipo)
            ridisegna(self.segna)
        stato = "prossima" if prossima else "fatta" if riga.fatto else "dopo"
        if self.property("riga_lista") != stato:
            self.setProperty("riga_lista", stato)
            for widget in (self, self.nome):
                widget.setProperty("stato", stato)
                ridisegna(widget)


class ListaDelTipo(QFrame):
    """Nel passo Segna: gli eventi che il tipo chiede, in ordine: fatti, da fare adesso, mancanti."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("ruolo", "riquadro")
        self.setProperty("scelto", "si")
        self.al_segna: Callable[[EventoDelTipo], None] | None = None
        self.al_vai: Callable[[int], None] | None = None
        self.prossimo: EventoDelTipo | None = None
        """L'evento che Invio segnerebbe adesso."""
        self._tipo: str | None = None
        self._righe: list[_Riga] = []
        self.titolo = QLabel()
        self.conto = QLabel()
        self.conto.setProperty("ruolo", "occhiello")
        testa = QHBoxLayout()
        testa.addWidget(self.titolo, 1)
        testa.addWidget(self.conto)
        self.colonna = QVBoxLayout(self)
        self.colonna.setContentsMargins(8, 10, 8, 8)
        self.colonna.setSpacing(2)
        self.colonna.addLayout(testa)

    def aggiorna(self, analisi: Analisi) -> None:
        righe = lista_del_tipo(analisi)
        self.setVisible(bool(righe))
        self.prossimo = prossimo_da_segnare(righe)
        if not righe:
            return
        if analisi.tipo_analisi != self._tipo:
            self._ricostruisci(analisi.tipo_analisi, righe)
        attese = [riga for riga in righe if riga.fatto or not riga.evento.facoltativo]
        fatti = sum(riga.fatto for riga in attese)
        self.conto.setText(f"{fatti} DI {len(attese)}" if fatti < len(attese) else "TUTTI SEGNATI")
        for widget, riga in zip(self._righe, righe, strict=True):
            widget.mostra(riga, riga.evento is self.prossimo)

    def _ricostruisci(self, tipo: str, righe: list[RigaLista]) -> None:
        for vecchia in self._righe:
            self.colonna.removeWidget(vecchia)
            vecchia.deleteLater()
        self._tipo, self._righe = tipo, []
        self.titolo.setText(f"<b>{escape(tipo_di_analisi(tipo).nome)}</b>")
        for riga in righe:
            widget = _Riga(riga.evento)
            widget.nome.clicked.connect(lambda _=False, w=widget: self._vai(w))
            widget.segna.clicked.connect(lambda _=False, w=widget: self._segna(w))
            self.colonna.addWidget(widget)
            self._righe.append(widget)

    def _vai(self, riga: _Riga) -> None:
        if riga.frame is not None and self.al_vai is not None:
            self.al_vai(riga.frame)

    def _segna(self, riga: _Riga) -> None:
        if self.al_segna is not None:
            self.al_segna(riga.evento)


class SchedaDelTipo(QFrame):
    """Nel passo Analizza: le misure pronte del tipo, con il valore o con quello che manca."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("ruolo", "riquadro")
        self._visto: tuple | None = None
        self.con_il_modello = False
        """Su questo PC il modello dell'atleta si può calcolare: la scheda mostra anche i suoi gruppi."""
        self.al_muscoli: Callable[[], None] | None = None
        """Un clic su un collegamento delle righe del modello: la finestra apre la scheda «Muscoli»."""
        self.alla_scena: Callable[[], None] | None = None
        """Un clic su un collegamento delle righe degli oggetti: la finestra apre il passo Scena."""
        self.titolo = QLabel()
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setTextFormat(Qt.TextFormat.RichText)
        self.testo.setOpenExternalLinks(False)
        self.testo.linkActivated.connect(self._collegamento)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(12, 10, 12, 10)
        colonna.setSpacing(4)
        colonna.addWidget(self.titolo)
        colonna.addWidget(self.testo)

    def aggiorna(self, analisi: Analisi) -> None:
        tipo = tipo_di_analisi(analisi.tipo_analisi)
        self.setVisible(tipo is not None and bool(tipo.scheda))
        visto = (analisi.tipo_analisi, analisi.id_video, analisi.revisione, self.con_il_modello)
        if not self.isVisible() or visto == self._visto:
            # Non dipende dal fotogramma: si rifà quando la sessione cambia, e solo se si vede (legge i
            # passi e le misure di tutta la prova).
            return
        self._visto = visto
        self.titolo.setText(f"<b>{escape(tipo.nome_scheda)}</b>")
        self.testo.setText(in_html(scheda_del_tipo(analisi, self.con_il_modello)))

    def _collegamento(self, dove: str) -> None:
        if dove == ALLA_SCHEDA_MUSCOLI and self.al_muscoli is not None:
            self.al_muscoli()
        elif dove == ALLA_SCHEDA_SCENA and self.alla_scena is not None:
            self.alla_scena()


def in_html(scheda: list[tuple[str, list[RigaScheda]]]) -> str:
    """La scheda come tabella: il nome a sinistra, il valore a destra; quello che manca in giallo."""
    righe = []
    for titolo, voci in scheda:
        righe.append(
            f'<tr><td colspan="2" style="padding-top:6px"><span style="color:{TESTO_TENUE}; '
            f'font-size:11px; font-weight:600">{escape(titolo.upper())}</span></td></tr>'
        )
        for voce in voci:
            collegamento = (
                f' <a href="{voce.porta}" style="color:{ARANCIONE_CHIARO}">{escape(voce.collegamento)}</a>'
                if voce.collegamento
                else ""
            )
            if voce.nota:
                righe.append(
                    f'<tr><td colspan="2"><span style="color:{TESTO_TENUE}; font-size:11px">'
                    f"{escape(voce.nota)}</span>{collegamento}</td></tr>"
                )
                continue
            valore = (
                f"<b>{escape(voce.valore)}</b>"
                if not voce.manca
                else f'<span style="color:{GIALLO}">! {escape(voce.manca)}</span>'
                + ("<br>" + collegamento if collegamento else "")
            )
            righe.append(f'<tr><td>{escape(voce.nome)}</td><td align="right">{valore}</td></tr>')
    return f'<table width="100%" cellspacing="0" cellpadding="2">{"".join(righe)}</table>'
