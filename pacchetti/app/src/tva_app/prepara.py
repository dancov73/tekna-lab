"""Prepara la ripresa: una scena da fare preparata senza video (decisione del 02/12/2026,
`tekna-lab-tipi-di-analisi.md` §4.8, «Come farla», secondo passo).

Senza un video non c'è una prova né una calibrazione: i metri si contano dalla linea di partenza, che sta a 0,
nel verso di corsa, e la destra dell'atleta è in più. La scena si prepara in una finestra sua, con la stessa
pianta e gli stessi conti di «Come farla» (`tva_core.come_farla`): la pista, la camera con la sua ottica, le
paline con le altezze dei loro segni, i segni a terra. Si parte dalla pista vuota o da una scena della
libreria; una scena da fare si può riaprire e risalvare al suo posto. Nella libreria va come scena da fare: i
riferimenti delle paline in metri (dalla linea) e nessun clic.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from tva_app.come_farla import camera_da_fare_nella_pianta
from tva_app.dall_alto import DisegnoDellaPianta, stessa_ottica
from tva_app.foglio import Foglio, fai_il_foglio, menu_del_foglio
from tva_app.lingua import Dato
from tva_app.lingua_qt import proposto, scritto
from tva_app.pianta import (
    CAMPO_DI_PARTENZA_M,
    VERDE,
    X_DEL_SEGNO_M,
    Z_DEL_SEGNO_M,
    Z_DELLA_CAMERA_M,
    CameraNellaPianta,
    CosaNellaPianta,
    Pianta,
    _metri,
    campo,
    contrassegni,
    pianta_da_dict,
    pianta_in_dict,
)
from tva_app.schermo import misura
from tva_app.tema import ARANCIONE
from tva_core import LINEA, Piano, nome_del_tipo
from tva_core.come_farla import (
    GIRATA_MASSIMA_GRADI,
    CameraDaFare,
    Controllo,
    CosaDaVedere,
    Ottica,
    RipresaDaFare,
    cosa_cambia,
    dove_sta_la_camera,
    girata_dalla_ripresa,
    ottica_dalla_ripresa,
    quello_che_vedrai,
)
from tva_core.libreria_scene import CameraDellaScena, RiferimentoSalvato, ScenaDellaLibreria
from tva_core.pianta import NOMI_DELLE_FORME, FormaPista, Pista, Segno, segni_da_lista
from tva_io import nuovo_id
from tva_io.scene import salva_in_libreria

ORIGINE = "dalla linea di partenza"
"""Senza video i metri si contano dalla linea di partenza: è lo zero."""
ALTA_DI_PARTENZA_M = 1.0
"""Senza una scena da cui partire, l'altezza da cui partire: un numero da cambiare, non una misura."""
FUORI_DALLA_PISTA_M = 1.0
PALINE_PER_CALIBRARE = 2
ALTEZZE_PER_PALINA = 2
"""Il piano della corsa si calibra con almeno quattro riferimenti che non stiano tre su una riga
(l'omografia): due paline, ciascuna con due segni ad altezze diverse. Quattro segni su una palina sola, o
tutti a terra, o tre su una e uno sull'altra, non bastano."""


@dataclass(frozen=True)
class Palina:
    x: float
    """Avanti, dalla linea."""
    altezze: tuple[float, ...] = ()
    """Le altezze dei suoi segni, da terra: i riferimenti del piano della corsa."""


@dataclass(frozen=True)
class Preparazione:
    """La scena che si prepara senza video, in metri dalla linea."""

    tipo: str
    camera: CameraDaFare
    pista: Pista = field(default_factory=Pista)
    paline: tuple[Palina, ...] = ()
    segni: tuple[Segno, ...] = ()
    avviso: str = ""
    """Quello che va detto della scena da cui si parte (per esempio: contava i metri da un'altra parte)."""

    def come_ripresa(self) -> RipresaDaFare:
        """Per i conti di «Come farla»: le paline per numero."""
        return RipresaDaFare(
            self.camera, tuple((float(n), p.x) for n, p in enumerate(self.paline)), self.segni, self.pista
        )


def preparazione_vuota(tipo: str, ottica: Ottica | None = None) -> Preparazione:
    """La pista vuota: la linea a 0, l'asse nella corsia dell'atleta e la camera da piazzare, appena fuori
    dalla pista dalla parte destra dell'atleta, a metà del campo di partenza."""
    pista_ = Pista()
    fuori = round(float(pista_.bordi()[-1]) + FUORI_DALLA_PISTA_M, 1)
    mezzo = (CAMPO_DI_PARTENZA_M[0] + CAMPO_DI_PARTENZA_M[1]) / 2
    return Preparazione(tipo, CameraDaFare(mezzo, fuori, ALTA_DI_PARTENZA_M, 0.0, ottica), pista_)


def preparazione_dalla_scena(scena: ScenaDellaLibreria) -> Preparazione:
    """Una scena della libreria come punto di partenza: la sua pista, i segni, le paline con le loro altezze
    e la prima camera (dove è piazzata, o dove stava quando la scena si è salvata)."""
    anteprima = pianta_da_dict(scena.anteprima)
    cam = scena.camere[0] if scena.camere else None
    avviso = ""
    if anteprima is not None and anteprima.origine and anteprima.origine != ORIGINE:
        avviso = f"la scena contava i metri {anteprima.origine}: qui si contano dalla linea di partenza"
    paline = _paline_della_scena(cam, anteprima)
    vecchia = anteprima.camera if anteprima is not None else None
    ripresa = dict(cam.ripresa) if cam is not None else {}
    piazzata = dict(cam.piazzata) if cam is not None else {}
    # Dove sta la camera: quella della pianta della scena (va d'accordo con quello che vede), o la ripresa.
    if vecchia is not None:
        x, z, altezza = vecchia.x, vecchia.z, vecchia.alta_m
    else:
        lato = -1.0 if cam is not None and cam.verso == "sinistra" else 1.0
        distanza, alta = ripresa.get("distanza_m"), ripresa.get("altezza_m")
        x = None
        z = lato * float(distanza) if isinstance(distanza, int | float) else None
        altezza = float(alta) if isinstance(alta, int | float) else None
    if isinstance(piazzata.get("avanti_m"), int | float):
        x = float(piazzata["avanti_m"])
    ottica, girata = None, piazzata.get("girata_gradi")
    if cam is not None and cam.profilo is not None:
        ottica = Ottica.dal_profilo(cam.profilo, cam.larghezza, f"profilo ottico di «{scena.nome}»")
    elif vecchia is not None and vecchia.visto is not None and cam is not None and cam.larghezza > 0:
        dalla = ottica_dalla_ripresa(vecchia.x, vecchia.z, vecchia.visto, cam.larghezza)
        if dalla is not None:
            ottica = replace(dalla[0], nome=f"come in «{scena.nome}»")
    if not isinstance(girata, int | float):  # quanto era girata: da quello che vedeva, con la sua ottica
        visto = vecchia.visto if vecchia is not None else None
        girata = girata_dalla_ripresa(ottica, vecchia.x, vecchia.z, visto) if ottica and visto else 0.0
    vuota = preparazione_vuota(scena.tipo, ottica)
    camera = CameraDaFare(
        x if x is not None else vuota.camera.x_m,
        z if z is not None else vuota.camera.z_m,
        altezza if altezza is not None else vuota.camera.alta_m,
        round(float(girata), 1), ottica,
    )  # fmt: skip
    return Preparazione(
        scena.tipo,
        camera,
        Pista.da_dict(scena.pista),
        paline,
        tuple(segni_da_lista(list(scena.segni))),
        avviso,
    )


def _paline_della_scena(cam: CameraDellaScena | None, anteprima: Pianta | None) -> tuple[Palina, ...]:
    """Le paline di una scena: quelle da fare, se le ha scritte (in ordine, anche senza segni); altrimenti
    quelle dei riferimenti del piano della corsa, raccolte per x, ciascuna dove la mette la pianta della
    scena: quella di una prova le chiama con la loro x della calibrazione, quella di «Come farla» con il
    loro numero, nell'ordine delle x della prova."""
    if cam is None:
        return ()
    if cam.paline_da_fare:
        return tuple(Palina(round(x, 2), tuple(altezze)) for x, altezze in cam.paline_da_fare)
    gruppi: dict[float, set[float]] = {}
    for riferimento in cam.piani.get(Piano.MOTO, ()):
        gruppi.setdefault(round(riferimento.reale[0], 2), set()).add(round(riferimento.reale[1], 3))
    nella_pianta: dict[float, float] = {}
    cose = anteprima.cose if anteprima is not None else ()
    da_fare = [c.x for c in cose if c.tipo == "palina" and c.chiave.startswith("palina da fare ")]
    if da_fare and len(da_fare) == len(gruppi):
        nella_pianta = dict(zip(sorted(gruppi), da_fare, strict=True))
    for cosa in cose:
        if (
            cosa.tipo == "palina"
            and cosa.chiave.startswith("palina ")
            and not cosa.chiave.startswith("palina da")
        ):
            try:
                nella_pianta[round(float(cosa.chiave.removeprefix("palina ")), 2)] = cosa.x
            except ValueError:
                continue
    return tuple(Palina(round(nella_pianta.get(k, k), 2), tuple(sorted(gruppi[k]))) for k in sorted(gruppi))


# --------------------------------------------------------------------------- la pianta e i controlli


def _altezze(palina: Palina) -> str:
    if not palina.altezze:
        return "senza segni"
    return "segni a " + ", ".join(_metri(h, 2).rstrip("0").rstrip(",") for h in palina.altezze) + " m"


def pianta_della_preparazione(p: Preparazione, prima: CameraNellaPianta | None = None) -> Pianta:
    """La pianta della scena da preparare: la linea, le paline, i segni, la camera e, tratteggiata, quella
    della scena da cui si è partiti."""
    cose = [CosaNellaPianta(LINEA, LINEA, "Linea di partenza", 0.0, 0.0, "x 0,00 m", "lo zero dei metri")]
    cose += [
        CosaNellaPianta(
            f"palina da fare {n}",
            "palina",
            "Palina",
            palina.x,
            0.0,
            f"x {_metri(palina.x)} m · {_altezze(palina)}",
            "da mettere in pista",
        )
        for n, palina in enumerate(p.paline)
    ]
    cose += contrassegni(p.segni, ORIGINE)
    camera_ = camera_da_fare_nella_pianta(p.camera)
    da, a = campo(p.pista, cose, camera_, prima)
    avvisi = [*p.pista.avvisi(), *([p.avviso] if p.avviso else [])]
    if p.camera.ottica is None:
        avvisi.append("senza un'ottica non si sa quanto vede la camera: scegline una nella riga «Ottica»")
    elif camera_.visto is None:
        avvisi.append("la camera è sull'asse o guarda troppo di lato: non si sa fin dove vede")
    for palina in p.paline:
        if not palina.altezze:
            avvisi.append(f"la palina a {_metri(palina.x, 1)} m non ha segni: senza, non dà riferimenti")
    buone = [palina for palina in p.paline if len(set(palina.altezze)) >= ALTEZZE_PER_PALINA]
    if len(buone) < PALINE_PER_CALIBRARE:
        avvisi.append(
            f"per calibrare il piano della corsa servono almeno {PALINE_PER_CALIBRARE} paline, ognuna con "
            f"almeno {ALTEZZE_PER_PALINA} segni ad altezze diverse (adesso {len(buone)})"
        )
    return Pianta(
        p.pista, True, ORIGINE, da, a, tuple(cose), camera_, False, tuple(avvisi), camera_prima=prima
    )


def controlli_della_preparazione(p: Preparazione, prima: CameraNellaPianta | None = None) -> list[Controllo]:
    fatta = pianta_della_preparazione(p, prima)
    cose = [CosaDaVedere(c.tipo, c.nome, c.x) for c in fatta.cose if c.sulla_pianta]
    confronto = None if prima is None else (prima.visto, prima.mm_per_pixel)
    vedrai = quello_che_vedrai(fatta.camera.visto, cose, fatta.camera.mm_per_pixel, confronto, "com'era")
    return [dove_sta_la_camera(p.camera, p.pista), *vedrai]


def cambi_della_preparazione(p: Preparazione, partenza: Preparazione | None) -> list[str]:
    if partenza is None:
        return []
    cambi = cosa_cambia(partenza.come_ripresa(), p.come_ripresa())
    if [q.altezze for q in partenza.paline] != [q.altezze for q in p.paline]:
        cambi.append("I segni sulle paline sono altri")
    return cambi


def foglio_della_preparazione(p: Preparazione, nome: str, quando: date | None = None) -> Foglio:
    """Il foglio per il campo della scena che si prepara: il nome è quello della scena."""
    altezze = {f"palina da fare {n}": palina.altezze for n, palina in enumerate(p.paline)}
    return fai_il_foglio(nome, p.tipo, pianta_della_preparazione(p), p.camera, altezze, quando)


# --------------------------------------------------------------------------- nella libreria


def scena_dalla_preparazione(
    p: Preparazione, nome: str, id_scena: str, quando: str, base: ScenaDellaLibreria | None = None
) -> ScenaDellaLibreria:
    """La scena da fare per la libreria. I riferimenti del piano della corsa sono i segni delle paline, in
    metri dalla linea («R1», «R2»… dalla prima palina), senza clic; la camera è da piazzare, e le paline si
    tengono anche come le ha messe il coach (per riaprirla com'era). Da `base` (la scena da cui si è partiti)
    restano gli oggetti in metri e la gara; lo zero dalla partenza solo se anche lei era preparata senza
    video (le altre contavano i metri da un'altra parte); riaprendo una scena da fare, quante volte è stata
    usata e quello che questo programma non conosce."""
    riferimenti, numero = [], 1
    for palina in sorted(p.paline, key=lambda q: q.x):
        for altezza in palina.altezze:
            riferimenti.append(RiferimentoSalvato(f"R{numero}", (round(palina.x, 3), round(altezza, 3))))
            numero += 1
    cam, ottica = p.camera, p.camera.ottica
    profilo = ottica.profilo if ottica is not None else None
    vecchia = base.camere[0] if base is not None and base.camere else None
    if profilo is not None and profilo.larghezza and profilo.altezza:
        larghezza, altezza = profilo.larghezza, profilo.altezza
    elif vecchia is not None:
        larghezza, altezza = vecchia.larghezza, vecchia.altezza
    else:
        larghezza, altezza = (ottica.larghezza if ottica is not None else 0), 0
    camera = CameraDellaScena(
        larghezza, altezza, 0, profilo, "destra" if cam.z_m > 0 else "sinistra", 0.0,
        {"distanza_m": round(abs(cam.z_m), 2), "altezza_m": round(cam.alta_m, 2)},
        {Piano.MOTO: tuple(riferimenti)} if riferimenti else {},
        {"avanti_m": cam.x_m, "girata_gradi": cam.girata_gradi, "da": "linea", "preparata": "senza video"},
        tuple((round(palina.x, 3), tuple(palina.altezze)) for palina in p.paline),
    )  # fmt: skip
    stessa = base is not None and base.id == id_scena
    zero = base.zero_dalla_partenza_m if base is not None and base.preparata_senza_video else None
    return ScenaDellaLibreria(
        id_scena, nome.strip(), p.tipo, quando, (camera,), p.pista.in_dict(),
        {k: replace(m, posti={}) for k, m in base.oggetti.items()} if base is not None else {},
        base.gara if base is not None else None, zero,
        base.usata if stessa else 0, base.usata_il if stessa else None,
        pianta_in_dict(pianta_della_preparazione(p)), tuple(segno.in_dict() for segno in p.segni),
        campi_sconosciuti=base.campi_sconosciuti if stessa else {},
    )  # fmt: skip


# --------------------------------------------------------------------------- la finestra


class FinestraPrepara(QDialog):
    """«Prepara la ripresa»: la pianta grande a sinistra, a destra la pista, la camera, le paline, i segni,
    che cosa cambia e quello che vedrai; «Salva nella libreria» la mette fra le scene, da fare."""

    def __init__(
        self,
        tipo: str,
        cartella_libreria: Path | None,
        ottiche: Sequence[Ottica] = (),
        scene: Sequence[ScenaDellaLibreria] = (),
        modifica: ScenaDellaLibreria | None = None,
        genitore: QWidget | None = None,
    ) -> None:
        super().__init__(genitore)
        self.cartella = cartella_libreria
        self.ottiche = list(ottiche)
        self.scene = [s for s in scene if modifica is None or s.id != modifica.id]
        self.modifica = modifica
        self.salvata: ScenaDellaLibreria | None = None
        """La scena salvata, quando la finestra si chiude dopo «Salva»."""
        self._scrivendo = False
        self._base: ScenaDellaLibreria | None = modifica
        self._indice_parti_da = 0
        if modifica is not None:
            self.partenza: Preparazione | None = self._riconosci(preparazione_dalla_scena(modifica))
        else:
            self.partenza = None
        self.prep = self.partenza or preparazione_vuota(tipo, self.ottiche[0] if self.ottiche else None)
        self.setWindowTitle(
            "Prepara la ripresa" if modifica is None else f"Prepara la ripresa · {modifica.nome}"
        )
        misura(self, 1500, 900)

        riga = QHBoxLayout(self)
        sinistra = QVBoxLayout()
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setProperty("ruolo", "tenue")
        sinistra.addWidget(self.testo)
        self.disegno = DisegnoDellaPianta()
        self.disegno.trascinabili = frozenset({"contrassegno", "palina", "camera"})
        self.disegno.nome_di_prima = "com'era"
        self.disegno.tratto_per = lambda x, z: replace(self.prep.camera, x_m=x, z_m=z).tratto()
        self.disegno.al_sposta = self._spostato
        sinistra.addWidget(self.disegno, 1)
        riga.addLayout(sinistra, 1)
        scorre = QScrollArea()
        scorre.setWidgetResizable(True)
        scorre.setFixedWidth(500)
        pannello = QWidget()
        self.colonna = QVBoxLayout(pannello)
        self.colonna.setSpacing(8)
        scorre.setWidget(pannello)
        riga.addWidget(scorre)
        self._fai_il_pannello(tipo)
        # Invio in un campo conferma il numero: non preme anche un tasto della finestra.
        for pulsante in self.findChildren(QPushButton):
            pulsante.setAutoDefault(False)
            pulsante.setDefault(False)
        self._aggiorna()

    # ---- il pannello

    def _numero(self, da: float, a: float, decimali: int, passo: float, unita: str) -> QDoubleSpinBox:
        campo_ = QDoubleSpinBox()
        campo_.setRange(da, a)
        campo_.setDecimals(decimali)
        campo_.setSingleStep(passo)
        campo_.setSuffix(unita)
        campo_.setKeyboardTracking(False)
        campo_.editingFinished.connect(lambda: campo_.lineEdit().setModified(False))
        return campo_

    def _fai_il_pannello(self, tipo: str) -> None:
        colonna = self.colonna
        intestazione = QLabel(f"<b>Scena da fare</b> · {escape(nome_del_tipo(tipo))}")
        colonna.addWidget(intestazione)
        riga = QHBoxLayout()
        etichetta = QLabel("Parti da")
        self.parti_da = QComboBox()
        self.parti_da.addItem("la pista vuota", None)
        for scena in self.scene:
            self.parti_da.addItem(Dato(scena.nome), scena.id)
        etichetta.setBuddy(self.parti_da)
        self.parti_da.activated.connect(self._parti_da)
        riga.addWidget(etichetta)
        riga.addWidget(self.parti_da, 1)
        self.riga_parti_da = QWidget()
        self.riga_parti_da.setLayout(riga)
        self.riga_parti_da.setVisible(self.modifica is None)
        colonna.addWidget(self.riga_parti_da)
        riga = QHBoxLayout()
        etichetta = QLabel("Nome")
        self.nome = QLineEdit(self.modifica.nome if self.modifica is not None else "")
        self.nome.setPlaceholderText("la prova e il posto, senza nomi di atleti")
        etichetta.setBuddy(self.nome)
        riga.addWidget(etichetta)
        riga.addWidget(self.nome, 1)
        colonna.addLayout(riga)

        # La pista.
        griglia = QGridLayout()
        griglia.addWidget(QLabel("<b>Pista</b>"), 0, 0)
        self.forma = QComboBox()
        for forma, nome in NOMI_DELLE_FORME.items():
            self.forma.addItem(nome, forma.value)
        self.forma.activated.connect(self._pista_scritta)
        griglia.addWidget(self.forma, 0, 1, 1, 3)
        self.corsie, self.corsia = QSpinBox(), QSpinBox()
        for campo_ in (self.corsie, self.corsia):
            campo_.setRange(1, 12)
            campo_.setKeyboardTracking(False)
            campo_.valueChanged.connect(self._pista_scritta)
        self.larga = self._numero(0.5, 2.0, 2, 0.01, " m")
        self.larga.valueChanged.connect(self._pista_scritta)
        self.senza = QCheckBox("senza corsie")
        self.senza.toggled.connect(self._pista_scritta)
        for n, (testo, campo_) in enumerate((("Corsie", self.corsie), ("Larga", self.larga))):
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo_)
            griglia.addWidget(etichetta, 1, 2 * n)
            griglia.addWidget(campo_, 1, 2 * n + 1)
        etichetta = QLabel("Corsia dell'atleta")
        etichetta.setBuddy(self.corsia)
        griglia.addWidget(etichetta, 2, 0)
        griglia.addWidget(self.corsia, 2, 1)
        griglia.addWidget(self.senza, 2, 2, 1, 2)
        colonna.addLayout(griglia)

        # La camera.
        colonna.addWidget(QLabel("<b>Camera</b> <small>· si trascina anche sulla pianta</small>"))
        griglia = QGridLayout()
        self.x_camera = self._numero(*X_DEL_SEGNO_M, 2, 0.05, " m")
        self.z_camera = self._numero(-Z_DELLA_CAMERA_M, Z_DELLA_CAMERA_M, 2, 0.05, " m")
        self.alta_camera = self._numero(0.05, 30.0, 2, 0.05, " m")
        self.girata_camera = self._numero(-GIRATA_MASSIMA_GRADI, GIRATA_MASSIMA_GRADI, 1, 1.0, "°")
        self.z_camera.setToolTip("Dall'asse di corsa: in più a destra dell'atleta, in meno a sinistra")
        self.girata_camera.setToolTip(
            "Girata in pianta: in più verso il verso di corsa, zero dritta verso l'asse"
        )
        for chiave, testo, campo_, riga_, col in (
            ("x_m", "Avanti, x", self.x_camera, 0, 0), ("z_m", "Dall'asse, z", self.z_camera, 0, 2),
            ("alta_m", "Alta, y", self.alta_camera, 1, 0),
            ("girata_gradi", "Girata", self.girata_camera, 1, 2),
        ):  # fmt: skip
            campo_.valueChanged.connect(
                lambda _v, chiave=chiave, campo_=campo_: self._camera_scritta(chiave, campo_)
            )
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo_)
            griglia.addWidget(etichetta, riga_, col)
            griglia.addWidget(campo_, riga_, col + 1)
        self.ottica = QComboBox()
        self.ottica.activated.connect(self._ottica_scelta)
        etichetta = QLabel("Ottica")
        etichetta.setBuddy(self.ottica)
        griglia.addWidget(etichetta, 2, 0)
        griglia.addWidget(self.ottica, 2, 1, 1, 3)
        colonna.addLayout(griglia)

        # Le paline.
        riga = QHBoxLayout()
        riga.addWidget(QLabel("<b>Paline</b> <small>· i riferimenti del piano della corsa</small>"), 1)
        self.aggiungi_palina = QPushButton("+ Palina")
        self.aggiungi_palina.clicked.connect(self._aggiungi_palina)
        riga.addWidget(self.aggiungi_palina)
        colonna.addLayout(riga)
        self.elenco_paline = QListWidget()
        self.elenco_paline.setMaximumHeight(110)
        self.elenco_paline.currentRowChanged.connect(lambda riga: self._scelta(f"palina da fare {riga}"))
        colonna.addWidget(self.elenco_paline)
        self.riga_palina = QWidget()
        griglia = QGridLayout(self.riga_palina)
        griglia.setContentsMargins(0, 0, 0, 0)
        self.x_palina = self._numero(*X_DEL_SEGNO_M, 2, 0.05, " m")
        self.x_palina.valueChanged.connect(lambda _v: self._palina_scritta("x"))
        self.altezze = QLineEdit()
        self.altezze.setPlaceholderText("le altezze dei segni, per esempio 0; 1; 2")
        self.altezze.setToolTip("In metri da terra, separate da punto e virgola")
        self.altezze.editingFinished.connect(lambda: self._palina_scritta("altezze"))
        self.togli_palina = QPushButton("Togli")
        self.togli_palina.clicked.connect(self._togli_palina)
        for testo, campo_, col in (("Avanti", self.x_palina, 0), ("Segni a", self.altezze, 2)):
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo_)
            griglia.addWidget(etichetta, 0, col)
            griglia.addWidget(campo_, 0, col + 1)
        griglia.addWidget(QLabel("m"), 0, 4)
        griglia.addWidget(self.togli_palina, 0, 5)
        griglia.setColumnStretch(3, 1)
        colonna.addWidget(self.riga_palina)

        # I segni a terra.
        riga = QHBoxLayout()
        riga.addWidget(QLabel("<b>Segni a terra</b> <small>· nastri, coni</small>"), 1)
        self.aggiungi_segno = QPushButton("+ Segno")
        self.aggiungi_segno.clicked.connect(self._aggiungi_segno)
        riga.addWidget(self.aggiungi_segno)
        colonna.addLayout(riga)
        self.elenco_segni = QListWidget()
        self.elenco_segni.setMaximumHeight(90)
        self.elenco_segni.currentRowChanged.connect(lambda riga: self._scelta(f"contrassegno {riga}"))
        colonna.addWidget(self.elenco_segni)
        self.riga_segno = QWidget()
        griglia = QGridLayout(self.riga_segno)
        griglia.setContentsMargins(0, 0, 0, 0)
        self.nome_segno = QLineEdit()
        self.nome_segno.editingFinished.connect(lambda: self._segno_scritto("nome"))
        self.x_segno = self._numero(*X_DEL_SEGNO_M, 2, 0.05, " m")
        self.z_segno = self._numero(-Z_DEL_SEGNO_M, Z_DEL_SEGNO_M, 2, 0.05, " m")
        self.x_segno.valueChanged.connect(lambda _v: self._segno_scritto("x"))
        self.z_segno.valueChanged.connect(lambda _v: self._segno_scritto("z"))
        self.togli_segno = QPushButton("Togli")
        self.togli_segno.clicked.connect(self._togli_segno)
        for testo, campo_, riga_, col in (
            ("Segno", self.nome_segno, 0, 0),
            ("avanti, x", self.x_segno, 1, 0),
            ("di traverso, z", self.z_segno, 1, 2),
        ):
            etichetta = QLabel(testo)
            etichetta.setBuddy(campo_)
            griglia.addWidget(etichetta, riga_, col)
        griglia.addWidget(self.nome_segno, 0, 1, 1, 3)
        griglia.addWidget(self.togli_segno, 0, 4)
        griglia.addWidget(self.x_segno, 1, 1)
        griglia.addWidget(self.z_segno, 1, 3)
        colonna.addWidget(self.riga_segno)

        self.avvisi = QLabel()
        self.avvisi.setWordWrap(True)
        colonna.addWidget(self.avvisi)
        riga = QHBoxLayout()
        self.cambia = QLabel()
        self.cambia.setWordWrap(True)
        riga.addWidget(self.cambia, 1)
        self.rimetti = QPushButton("Rimetti com'era")
        self.rimetti.clicked.connect(self._rimetti)
        riga.addWidget(self.rimetti, 0, Qt.AlignmentFlag.AlignTop)
        colonna.addLayout(riga)
        self.vedrai = QLabel()
        self.vedrai.setWordWrap(True)
        colonna.addWidget(self.vedrai)
        colonna.addStretch(1)
        pulsanti = QHBoxLayout()
        self.salva = QPushButton("Salva nella libreria")
        self.salva.setProperty("tipo", "primario")
        self.salva.clicked.connect(self._salva)
        pulsanti.addWidget(self.salva, 1)
        self.foglio = QPushButton("Foglio per il campo…")
        self.foglio.setToolTip(
            "Un A4 con la pianta e le misure per mettere la scena in pista: si salva come PDF o si stampa"
        )
        menu_del_foglio(self.foglio, self._foglio)
        pulsanti.addWidget(self.foglio)
        chiudi = QPushButton("Chiudi")
        chiudi.clicked.connect(self.reject)
        pulsanti.addWidget(chiudi)
        colonna.addLayout(pulsanti)

    # ---- quello che si vede

    def _prima(self) -> CameraNellaPianta | None:
        return camera_da_fare_nella_pianta(self.partenza.camera) if self.partenza is not None else None

    def pianta(self) -> Pianta:
        return pianta_della_preparazione(self.prep, self._prima())

    def _scrivi(self, campo_, valore) -> None:
        """Riscrive un campo con la preparazione, salvo quello che il coach sta scrivendo."""
        modificato = campo_.isModified() if isinstance(campo_, QLineEdit) else campo_.lineEdit().isModified()
        if campo_.hasFocus() and modificato:
            return
        campo_.blockSignals(True)
        if isinstance(campo_, QLineEdit):
            campo_.setText(valore)
        else:
            campo_.setValue(valore)
        campo_.blockSignals(False)

    def _aggiorna(self) -> None:
        p = self.prep
        self._scrivendo = True
        fatta = self.pianta()
        self.testo.setText(
            "<small>La scena da fare vista dall'alto, in scala: metri dalla linea di partenza, nel verso "
            "di corsa da sinistra a destra, la destra dell'atleta in basso. Si trascinano la camera, le "
            "paline e i segni.</small>"
        )
        self.forma.setCurrentIndex(max(self.forma.findData(p.pista.forma.value), 0))
        for campo_, valore in ((self.corsie, p.pista.quante_corsie), (self.corsia, p.pista.corsia_atleta)):
            if not campo_.hasFocus():
                campo_.blockSignals(True)
                campo_.setValue(valore)
                campo_.blockSignals(False)
        self._scrivi(self.larga, p.pista.larghezza_della_corsia_m)
        self.larga.setEnabled(p.pista.larghezza_scrivibile and not p.pista.senza_corsie)
        self.senza.blockSignals(True)
        self.senza.setChecked(p.pista.senza_corsie)
        self.senza.blockSignals(False)
        cam = p.camera
        for campo_, valore in (
            (self.x_camera, cam.x_m), (self.z_camera, cam.z_m), (self.alta_camera, cam.alta_m),
            (self.girata_camera, cam.girata_gradi),
        ):  # fmt: skip
            self._scrivi(campo_, valore)
        offerte: list[Ottica | None] = list(self.ottiche)
        # quella della scena di partenza resta fra le scelte anche dopo averne presa un'altra
        for propria in (self.partenza.camera.ottica if self.partenza else None, cam.ottica):
            if propria is not None and not any(stessa_ottica(propria, o) for o in offerte if o is not None):
                offerte.insert(0, propria)
        offerte.append(None)
        self._offerte = offerte
        self.ottica.clear()
        self.ottica.addItems([o.nome if o is not None else "nessuna: non si sa quanto vede" for o in offerte])
        scelta = next(
            (
                n
                for n, o in enumerate(offerte)
                if o is not None and cam.ottica and stessa_ottica(o, cam.ottica)
            ),
            len(offerte) - 1,
        )
        self.ottica.setCurrentIndex(scelta)
        self._riempi(self.elenco_paline, [f"Palina · x {_metri(q.x)} m · {_altezze(q)}" for q in p.paline])
        self._riempi(
            self.elenco_segni,
            [f"{s.nome} · x {_metri(s.x_m)} m · di traverso {_metri(s.z_m)} m" for s in p.segni],
        )
        self._scrivendo = False
        self._mostra_la_palina()
        self._mostra_il_segno()
        self.disegno.mostra(fatta, self.disegno.scelta)
        righe = [
            f'<small><b style="color:{ARANCIONE}">!</b> {escape(a, quote=False)}</small>'
            for a in fatta.avvisi
        ]
        self.avvisi.setText("<br>".join(righe))
        self.avvisi.setVisible(bool(fatta.avvisi))
        cambi = cambi_della_preparazione(p, self.partenza)
        self.cambia.setVisible(self.partenza is not None)
        self.rimetti.setVisible(self.partenza is not None)
        self.rimetti.setEnabled(p != self.partenza)
        righe = "<br>".join(escape(c, quote=False) for c in cambi) or "niente"
        self.cambia.setText(f"<b>Che cosa cambia</b><br><small>{righe}</small>")
        vedrai = [
            f'<b style="color:{VERDE if c.va_bene else ARANCIONE}">{"✓" if c.va_bene else "!"}</b> '
            f"{escape(c.testo, quote=False)}"
            for c in controlli_della_preparazione(p, self._prima())
        ]
        self.vedrai.setText(
            "<b>Quello che vedrai</b><br><small>"
            + ("<br>".join(vedrai) or "scegli un'ottica: senza, non si sa quanto vede la camera")
            + "</small>"
        )

    def _riempi(self, elenco: QListWidget, righe: list[str]) -> None:
        """Le righe nell'ordine in cui sono state messe: un elenco che si riordina sposterebbe la riga sotto
        il clic."""
        riga = elenco.currentRow()
        elenco.blockSignals(True)
        if [elenco.item(n).text() for n in range(elenco.count())] != righe:
            elenco.clear()
            elenco.addItems(righe)
        elenco.setCurrentRow(min(riga, len(righe) - 1))
        elenco.blockSignals(False)

    def _scelta(self, chiave: str) -> None:
        """Una riga scelta nell'elenco: si accende anche nella pianta."""
        self._mostra_la_palina()
        self._mostra_il_segno()
        self.disegno.scelta = None if chiave.endswith(" -1") else chiave
        self.disegno.update()

    def _mostra_la_palina(self) -> None:
        numero = self.elenco_paline.currentRow()
        self.riga_palina.setVisible(0 <= numero < len(self.prep.paline))
        if 0 <= numero < len(self.prep.paline):
            palina = self.prep.paline[numero]
            self._scrivendo = True
            self._scrivi(self.x_palina, palina.x)
            self._scrivi(
                self.altezze, "; ".join(_metri(h, 2).rstrip("0").rstrip(",") for h in palina.altezze)
            )
            self._scrivendo = False

    def _mostra_il_segno(self) -> None:
        numero = self.elenco_segni.currentRow()
        self.riga_segno.setVisible(0 <= numero < len(self.prep.segni))
        if 0 <= numero < len(self.prep.segni):
            segno = self.prep.segni[numero]
            self._scrivendo = True
            self._scrivi(self.nome_segno, proposto(segno.nome))
            self._scrivi(self.x_segno, segno.x_m)
            self._scrivi(self.z_segno, segno.z_m)
            self._scrivendo = False

    # ---- quello che si fa

    def _cambia(self, nuova: Preparazione) -> None:
        if nuova != self.prep:
            self.prep = nuova
            self._aggiorna()

    def _riconosci(self, p: Preparazione) -> Preparazione:
        """L'ottica di una scena è il profilo ottico, senza il dispositivo: se un dispositivo della libreria
        ha proprio quel profilo, è lui."""
        ottica = p.camera.ottica
        if ottica is None or ottica.profilo is None:
            return p
        uguale = next((o for o in self.ottiche if o.profilo == ottica.profilo), None)
        return p if uguale is None else replace(p, camera=replace(p.camera, ottica=uguale))

    def _parti_da(self, indice: int) -> None:
        id_scena = self.parti_da.itemData(indice)
        if self._cambiata():
            risposta = QMessageBox.question(
                self, "Prepara la ripresa", "Ripartire da qui? Quello che hai preparato finora si perde."
            )
            if risposta != QMessageBox.StandardButton.Yes:
                self.parti_da.setCurrentIndex(self._indice_parti_da)  # resta quella da cui si è partiti
                return
        self._indice_parti_da = indice
        scena = next((s for s in self.scene if s.id == id_scena), None)
        self._base = scena
        self.partenza = self._riconosci(preparazione_dalla_scena(scena)) if scena is not None else None
        ottica = self.ottiche[0] if self.ottiche else None
        self.prep = self.partenza or preparazione_vuota(self.prep.tipo, ottica)
        self._aggiorna()

    def _cambiata(self) -> bool:
        """Il coach ha cambiato qualcosa da dove è partito."""
        if self.partenza is not None:
            return self.prep != self.partenza
        return self.prep != preparazione_vuota(self.prep.tipo, self.ottiche[0] if self.ottiche else None)

    def reject(self) -> None:
        """Chiudere senza salvare quello che si è preparato si chiede."""
        if self.salvata is None and self._cambiata():
            risposta = QMessageBox.question(
                self, "Prepara la ripresa", "Chiudere senza salvare? Quello che hai preparato si perde."
            )
            if risposta != QMessageBox.StandardButton.Yes:
                return
        super().reject()

    def _pista_scritta(self, *_argomenti) -> None:
        if self._scrivendo:
            return
        prima = self.prep.pista
        forma = FormaPista(self.forma.currentData())
        if forma is not prima.forma:
            nuova = replace(prima, forma=forma, corsie=None, larghezza_m=None)
        else:
            larga = round(self.larga.value(), 2)
            scritta = prima.larghezza_m is not None or abs(larga - prima.larghezza_della_corsia_m) > 1e-6
            corsie = self.corsie.value()
            nuova = replace(
                prima, corsie=corsie if corsie != Pista(forma).quante_corsie else None,
                larghezza_m=larga if prima.larghezza_scrivibile and scritta else None,
                corsia_atleta=self.corsia.value(), senza_corsie=self.senza.isChecked(),
            )  # fmt: skip
        self._cambia(replace(self.prep, pista=nuova))

    def _camera_scritta(self, chiave: str, campo_: QDoubleSpinBox) -> None:
        if self._scrivendo:
            return
        campo_.lineEdit().setModified(False)
        valore = round(campo_.value(), campo_.decimals())
        self._cambia(replace(self.prep, camera=replace(self.prep.camera, **{chiave: valore})))

    def _ottica_scelta(self, indice: int) -> None:
        if not self._scrivendo and 0 <= indice < len(self._offerte):
            self._cambia(replace(self.prep, camera=replace(self.prep.camera, ottica=self._offerte[indice])))

    def _aggiungi_palina(self) -> None:
        paline = self.prep.paline
        x = round((max(q.x for q in paline) + 2.0) if paline else 0.0, 2)
        altezze = paline[-1].altezze if paline else ()  # la palina dopo propone i segni della precedente
        self._cambia(replace(self.prep, paline=(*paline, Palina(x, altezze))))
        self.elenco_paline.setCurrentRow(len(self.prep.paline) - 1)
        if not altezze:
            self.altezze.setFocus()

    def _palina_scritta(self, chi: str) -> None:
        numero = self.elenco_paline.currentRow()
        if self._scrivendo or not 0 <= numero < len(self.prep.paline):
            return
        palina = self.prep.paline[numero]
        if chi == "x":
            self.x_palina.lineEdit().setModified(False)
            nuova = replace(palina, x=round(self.x_palina.value(), 2))
        else:
            altezze = _leggi_altezze(self.altezze.text())
            self.altezze.setModified(False)
            if altezze is None:
                self._scrivi(self.altezze, "; ".join(_metri(h, 2) for h in palina.altezze))
                return
            nuova = replace(palina, altezze=altezze)
        paline = list(self.prep.paline)
        paline[numero] = nuova
        self._cambia(replace(self.prep, paline=tuple(paline)))

    def _togli_palina(self) -> None:
        numero = self.elenco_paline.currentRow()
        if 0 <= numero < len(self.prep.paline):
            paline = list(self.prep.paline)
            del paline[numero]
            self.elenco_paline.setCurrentRow(-1)
            self.disegno.scelta = None  # i numeri dopo scalano: niente resta acceso
            self._cambia(replace(self.prep, paline=tuple(paline)))

    def _aggiungi_segno(self) -> None:
        usati, numero = {s.nome for s in self.prep.segni}, 1
        while f"segno {numero}" in usati:
            numero += 1
        fatta = self.pianta()
        mezzo = round((fatta.da_m + fatta.a_m) / 2 * 2) / 2
        self._cambia(
            replace(self.prep, segni=(*self.prep.segni, Segno(f"segno {numero}", mezzo, 0.0, "linea")))
        )
        self.elenco_segni.setCurrentRow(len(self.prep.segni) - 1)

    def _segno_scritto(self, chi: str) -> None:
        numero = self.elenco_segni.currentRow()
        if self._scrivendo or not 0 <= numero < len(self.prep.segni):
            return
        segno = self.prep.segni[numero]
        if chi == "nome":
            self.nome_segno.setModified(False)
            nuovo = replace(segno, nome=scritto(self.nome_segno.text().strip(), segno.nome) or segno.nome)
        elif chi == "x":
            self.x_segno.lineEdit().setModified(False)
            nuovo = replace(segno, x_m=round(self.x_segno.value(), 2))
        else:
            self.z_segno.lineEdit().setModified(False)
            nuovo = replace(segno, z_m=round(self.z_segno.value(), 2))
        segni = list(self.prep.segni)
        segni[numero] = nuovo
        self._cambia(replace(self.prep, segni=tuple(segni)))

    def _togli_segno(self) -> None:
        numero = self.elenco_segni.currentRow()
        if 0 <= numero < len(self.prep.segni):
            segni = list(self.prep.segni)
            del segni[numero]
            self.elenco_segni.setCurrentRow(-1)
            self.disegno.scelta = None
            self._cambia(replace(self.prep, segni=tuple(segni)))

    def _spostato(self, chiave: str, dove: tuple[float, float] | None) -> None:
        """La camera, una palina o un segno trascinati sulla pianta (o solo toccati: diventano scelti)."""
        self._conferma()
        if chiave == "camera":
            if dove is not None:
                for campo_ in (self.x_camera, self.z_camera):
                    campo_.lineEdit().setModified(False)
                z = min(max(round(dove[1], 2), -Z_DELLA_CAMERA_M), Z_DELLA_CAMERA_M)
                self._cambia(
                    replace(self.prep, camera=replace(self.prep.camera, x_m=round(dove[0], 2), z_m=z))
                )
        elif chiave.startswith("palina da fare "):
            numero = int(chiave.removeprefix("palina da fare "))
            self.elenco_paline.setCurrentRow(numero)
            if dove is not None and numero < len(self.prep.paline):
                self.x_palina.lineEdit().setModified(False)
                paline = list(self.prep.paline)
                paline[numero] = replace(paline[numero], x=round(dove[0], 2))
                self._cambia(replace(self.prep, paline=tuple(paline)))
        elif chiave.startswith("contrassegno "):
            numero = int(chiave.removeprefix("contrassegno "))
            self.elenco_segni.setCurrentRow(numero)
            if dove is not None and numero < len(self.prep.segni):
                for campo_ in (self.x_segno, self.z_segno):
                    campo_.lineEdit().setModified(False)
                segni = list(self.prep.segni)
                segni[numero] = replace(segni[numero], x_m=round(dove[0], 2), z_m=round(dove[1], 2))
                self._cambia(replace(self.prep, segni=tuple(segni)))
        self.disegno.scelta = chiave
        self.disegno.update()

    def _rimetti(self) -> None:
        if self.partenza is not None:
            self.prep = self.partenza
            self._aggiorna()

    def _conferma(self) -> None:
        """Quello che è scritto in un campo e non ancora confermato vale."""
        for campo_ in (self.x_camera, self.z_camera, self.alta_camera, self.girata_camera, self.larga,
                       self.x_palina, self.x_segno, self.z_segno):  # fmt: skip
            if campo_.hasFocus() and campo_.lineEdit().isModified():
                campo_.interpretText()
                campo_.lineEdit().setModified(False)
        if self.altezze.hasFocus() and self.altezze.isModified():
            self._palina_scritta("altezze")
        if self.nome_segno.hasFocus() and self.nome_segno.isModified():
            self._segno_scritto("nome")

    def _foglio(self) -> Foglio:
        """Il foglio per il campo della scena com'è adesso, con quello che è scritto nei campi."""
        self._conferma()
        return foglio_della_preparazione(self.prep, self.nome.text())

    def _salva(self) -> None:
        self._conferma()
        nome = self.nome.text().strip()
        if not nome:
            QMessageBox.information(
                self, "Prepara la ripresa", "Scrivi il nome della scena: la prova e il posto."
            )
            self.nome.setFocus()
            return
        id_scena = self.modifica.id if self.modifica is not None else nuovo_id()
        quando = datetime.now().isoformat(timespec="seconds")
        scena = scena_dalla_preparazione(self.prep, nome, id_scena, quando, self._base)
        try:
            salva_in_libreria(scena, self.cartella)
        except OSError as errore:
            QMessageBox.warning(self, "Prepara la ripresa", f"La scena non si è salvata: {errore}")
            return
        self.salvata = scena
        self.accept()


def _leggi_altezze(testo: str) -> tuple[float, ...] | None:
    """«0; 1; 2» → (0, 1, 2), in ordine e senza doppi; None se una parola non è un numero o è sotto terra."""
    altezze = set()
    for parola in testo.replace("−", "-").split(";"):
        parola = parola.strip().removesuffix("m").strip().replace(",", ".")
        if not parola:
            continue
        try:
            valore = float(parola)
        except ValueError:
            return None
        if valore < 0:
            return None
        altezze.add(round(valore, 3))
    return tuple(sorted(altezze))


def apri_prepara(
    genitore: QWidget, tipo: str, cartella_libreria: Path | None, ottiche: Callable[[], Sequence[Ottica]],
    scene: Callable[[str], Sequence[ScenaDellaLibreria]], modifica: ScenaDellaLibreria | None = None,
) -> ScenaDellaLibreria | None:  # fmt: skip
    """Apre «Prepara la ripresa»; restituisce la scena salvata, o None."""
    finestra = FinestraPrepara(tipo, cartella_libreria, ottiche(), scene(tipo), modifica, genitore)
    finestra.exec()
    return finestra.salvata
