"""Il passo Scena, scheda «Camera e piani»: com'è la camera su cui si lavora e i piani su cui si misura.

Qui si dicono, per la camera su cui si lavora, il verso di corsa, il profilo ottico e la calibrazione di
scena (manuale §9): il piano della corsa e il terreno, ognuno con i suoi riferimenti. Un riferimento è
un punto fermo della scena (il segno su una palina, un cono) di cui il coach scrive le misure in metri
e che mette sul video con un clic. Messo, si sposta trascinandolo, con la lente.

Si fa prima di sincronizzare e di segnare (`tekna-lab-tipi-di-analisi.md` §4.5): con più camere lungo
la pista la sincronizzazione dalla zona comune vuole le camere già calibrate, e gli oggetti della scena
(la scheda accanto) si disegnano con la loro forma solo sul piano calibrato.

I riferimenti sono punti liberi fissi (`Analisi.aggiungi_punto_libero`) e la calibrazione è la ricetta
della sessione (`Analisi.imposta_calibrazione`), come sempre: è cambiato solo dove si fa. Le misure si
scrivono prima del clic, così un riferimento non esiste mai senza. La ricetta si salva anche quando non
basta ancora per calibrare (riferimenti non messi, meno di quattro): finché non è completa le misure
restano in pixel.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from html import escape

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tva_app.controllo import Analisi
from tva_app.oggetti import camera, stato_della_camera
from tva_app.tema import ARANCIONE, TESTO_TENUE, ridisegna
from tva_core import ErroreCalibrazione, Piano, RiferimentoTraccia, Verso
from tva_core.prospettiva import (
    SCRIVI_LA_RIPRESA,
    TIPI_SENZA_PROSPETTIVA,
    FonteDelCentro,
    segno_del_terreno,
)

NOMI_DEI_PIANI = {Piano.MOTO: "piano della corsa", Piano.TERRENO: "terreno"}
AIUTO_PIANO = {
    Piano.MOTO: (
        "Punti fermi nel piano in cui corre l'atleta, per esempio due paline verticali sulla linea di corsa "
        "con segni ad altezze note. x: in avanti nel verso di corsa (m); y: in alto (m). Con più camere "
        "lungo la pista, x è la distanza dalla partenza in tutte."
    ),
    Piano.TERRENO: (
        "Segni sul terreno: linee, coni, nastro. x: in avanti nel verso di corsa (m); z: di traverso, in più "
        "verso la destra dell'atleta (m). Vale solo per punti che stanno al suolo."
    ),
}
"""Gli assi sono quelli dell'ISB (Wu e Cavanagh 1995): x in avanti, y in alto, z di traverso verso la destra
di chi corre, una terna sola per i due piani (scelta dell'utente del 15/12/2026). Il piano della corsa ha x e
y, il terreno x e z."""
PER_CALCOLARE, SENZA_CONTROLLO = 4, 6
"""Quanti riferimenti servono perché la calibrazione valga, e quanti perché se ne sappia l'errore senza un
punto di controllo (`tva_core.calibrazione`)."""
PREFISSO_DEL_NOME = "R"
LARGHEZZE = {"segno": 14, "misura": 50, "controllo": 30, "azione": 66, "togli": 28}
"""Le colonne del riquadro dei riferimenti, in pixel: le righe e l'intestazione restano allineate. Ci stanno
in un pannello di 400 punti (`tva_app.finestra.LARGHEZZA_PANNELLO`)."""
LARGHEZZA_ETICHETTA = 88
"""Le parole a sinistra delle righe della camera: «Camera», «Verso di corsa», «Profilo ottico»."""
GRIGLIA = "vista/griglia"
VERDE = "#7FD39A"
CHIARO = "#FFD9A0"


# --------------------------------------------------------------------------- i riferimenti di un piano


@dataclass(frozen=True)
class RiferimentoDelPiano:
    """Un riferimento della calibrazione di un piano, nella camera su cui si lavora."""

    nome: str
    x: float
    y: float
    """Le sue misure in metri, scritte dal coach. La seconda è la y (in alto) sul piano della corsa, la z (di
    traverso) sul terreno."""
    controllo: bool
    """Non entra nel calcolo: dice di quanto sbaglia la calibrazione."""
    posto: tuple[float, float] | None
    """Il clic in questa camera, nel fotogramma codificato; None se non è ancora sul video."""

    @property
    def messo(self) -> bool:
        return self.posto is not None


def riferimenti(analisi: Analisi, piano: Piano) -> list[RiferimentoDelPiano]:
    """I riferimenti del piano nella camera su cui si lavora, nell'ordine in cui sono stati aggiunti."""
    righe = []
    for nome, x, y, controllo in analisi.righe_calibrazione(piano):
        traccia = analisi.traccia_punti(nome)
        posto = None if traccia is None or not len(traccia) else tuple(float(v) for v in traccia.xy[0])
        righe.append(RiferimentoDelPiano(nome, float(x), float(y), bool(controllo), posto))
    return righe


def _scrivi(analisi: Analisi, piano: Piano, righe: list[RiferimentoDelPiano]) -> None:
    """La ricetta del piano con questi riferimenti; senza riferimenti la ricetta si toglie."""
    if righe:
        analisi.imposta_calibrazione(piano, [(r.nome, r.x, r.y, r.controllo) for r in righe])
    elif analisi.ricetta_calibrazione(piano) is not None:
        analisi.rimuovi_calibrazione(piano)


def nome_libero(analisi: Analisi) -> str:
    """Il primo nome «R1», «R2»… che nella sessione non è ancora di nessun punto."""
    usati, numero = set(analisi.tutti_i_punti), 1
    while f"{PREFISSO_DEL_NOME}{numero}" in usati:
        numero += 1
    return f"{PREFISSO_DEL_NOME}{numero}"


def aggiungi_riferimento(
    analisi: Analisi, piano: Piano, nome: str, x: float, y: float, controllo: bool = False
) -> str:
    """Un riferimento nuovo del piano, con le sue misure: un punto fisso con quel nome (se c'è già uno
    fisso con quel nome, quello: un segno a terra può valere per tutti e due i piani). Si mette sul video
    dopo, con `metti_riferimento`. Restituisce il nome."""
    nome = nome.strip()
    if not nome:
        raise ValueError("serve un nome")
    righe = riferimenti(analisi, piano)
    if any(r.nome == nome for r in righe):
        raise ValueError(f"«{nome}» è già fra i riferimenti del {NOMI_DEI_PIANI[piano]}")
    if nome not in analisi.vocabolario_liberi.fissi:
        if nome in analisi.tutti_i_punti:
            raise ValueError(f"«{nome}» è il nome di un altro punto: scegline un altro")
        analisi.aggiungi_punto_libero(
            nome, fisso=True, descrizione=f"riferimento del {NOMI_DEI_PIANI[piano]}"
        )
    _scrivi(analisi, piano, [*righe, RiferimentoDelPiano(nome, float(x), float(y), bool(controllo), None)])
    return nome


def scrivi_riferimento(
    analisi: Analisi,
    piano: Piano,
    nome: str,
    *,
    x: float | None = None,
    y: float | None = None,
    controllo: bool | None = None,
) -> None:
    """Cambia le misure di un riferimento, o se è di controllo. Quello che non si dice resta com'era."""
    righe = riferimenti(analisi, piano)
    if not any(r.nome == nome for r in righe):
        raise ValueError(f"«{nome}» non è un riferimento del {NOMI_DEI_PIANI[piano]}")
    nuove = [
        replace(
            r,
            x=r.x if x is None else float(x),
            y=r.y if y is None else float(y),
            controllo=r.controllo if controllo is None else bool(controllo),
        )
        if r.nome == nome
        else r
        for r in righe
    ]
    if nuove != righe:
        _scrivi(analisi, piano, nuove)


def togli_riferimento(analisi: Analisi, piano: Piano, nome: str) -> None:
    """Il riferimento esce dalla calibrazione del piano. Il punto fisso resta, con il suo clic: può
    servire all'altro piano o a una misura."""
    righe = riferimenti(analisi, piano)
    if any(r.nome == nome for r in righe):
        _scrivi(analisi, piano, [r for r in righe if r.nome != nome])


def metti_riferimento(analisi: Analisi, nome: str, x: float, y: float) -> None:
    """Il clic di un riferimento sul video della camera su cui si lavora, nel fotogramma codificato. Se
    c'era già, si sposta: un punto fisso ha una posizione sola."""
    if nome not in analisi.vocabolario_liberi.fissi:
        raise ValueError(f"«{nome}» non è un punto fisso")
    prima = analisi.punto_corrente
    analisi.punto_corrente = nome
    try:
        analisi.tocca(float(x), float(y))
    finally:
        analisi.punto_corrente = prima


def metti_qui(
    analisi: Analisi,
    piano: Piano,
    nome: str,
    x: float,
    y: float,
    controllo: bool,
    dove: tuple[float, float] | None,
) -> str:
    """Dalla scheda del clic destro sul video: il riferimento del piano con queste misure, già scritto o
    nuovo (senza nome, «R1», «R2»…), messo nel punto `dove` del fotogramma codificato; con None resta
    dov'è e cambiano solo le misure. Restituisce il nome."""
    nome = nome.strip() or nome_libero(analisi)
    if any(r.nome == nome for r in riferimenti(analisi, piano)):
        scrivi_riferimento(analisi, piano, nome, x=x, y=y, controllo=controllo)
    else:
        aggiungi_riferimento(analisi, piano, nome, x, y, controllo)
    if dove is not None:
        metti_riferimento(analisi, nome, *dove)
    return nome


def prossimo_da_mettere(analisi: Analisi, piano: Piano) -> str | None:
    """Il primo riferimento del piano che in questa camera non è ancora sul video."""
    return next((r.nome for r in riferimenti(analisi, piano) if not r.messo), None)


def stato_del_piano(analisi: Analisi, piano: Piano) -> tuple[bool, str]:
    """Se il piano è calibrato, e in poche parole com'è o che cosa manca."""
    righe = riferimenti(analisi, piano)
    if not righe:
        return False, "non calibrato"
    if analisi.calibrazione(piano) is not None:
        stato = analisi.stato_calibrazione(piano)
        if piano is Piano.TERRENO and z_al_contrario(analisi):
            stato += " · " + Z_AL_CONTRARIO
        return True, stato
    mancano = [r.nome for r in righe if not r.messo]
    if mancano:
        return False, "da mettere sul video: " + ", ".join(mancano)
    usati = sum(not r.controllo for r in righe)
    if usati < PER_CALCOLARE:
        quanti = f"{usati} riferimento" if usati == 1 else f"{usati} riferimenti"
        return False, f"servono almeno {PER_CALCOLARE} riferimenti non di controllo: per ora {quanti}"
    return False, analisi.stato_calibrazione(piano)


Z_AL_CONTRARIO = "la z va al contrario: in più è verso la destra dell'atleta"


def z_al_contrario(analisi: Analisi) -> bool:
    """Le z scritte nei riferimenti del terreno crescono verso la sinistra dell'atleta. Si vede dal terreno
    stesso, che la camera guarda dall'alto. Nella pianta e nella camera nello spazio il programma le gira da
    sé; il coach lo sa e, se vuole, le riscrive."""
    terreno = analisi.calibrazione(Piano.TERRENO)
    if terreno is None:
        return False
    return segno_del_terreno(terreno, analisi.video.larghezza, analisi.video.altezza) < 0


def conto(analisi: Analisi, piano: Piano) -> str:
    """In alto a destra nel riquadro dei riferimenti: quanti sono sul video, o «calibrato»."""
    righe = riferimenti(analisi, piano)
    if not righe:
        return "NESSUNO"
    if analisi.calibrazione(piano) is not None:
        return "CALIBRATO"
    messi = sum(r.messo for r in righe)
    return f"{messi} DI {max(len(righe), PER_CALCOLARE)}"


def scena_pronta(analisi: Analisi) -> bool:
    """Ogni camera della sessione ha il suo piano della corsa calibrato: il passo Scena ha il ✓."""
    if not analisi.video_della_sessione:
        return False
    for id_video in analisi.video_della_sessione:
        try:
            if analisi.sessione.calibrazione(RiferimentoTraccia(id_video, "video"), Piano.MOTO) is None:
                return False
        except ErroreCalibrazione:
            return False
    return True


def posizione_della_camera(analisi: Analisi) -> str | None:
    """Dove sta la camera: quanto è lontana dal piano della corsa, quanto è alta (dallo zero delle y della
    calibrazione, di solito la pista) e da dove si sa. È la camera che corregge la prospettiva; se lei non
    c'è, la camera nello spazio del profilo ottico. Accanto, quello che il coach ha detto della ripresa,
    se l'ha detto e la camera non viene da lì. None se non si sa dove sta."""
    prospettiva = analisi.prospettiva()
    if prospettiva is not None:
        centro, fonte = prospettiva.centro, prospettiva.fonte
    else:
        la_camera = camera(analisi)
        if la_camera is None:
            return None
        centro, fonte = la_camera.centro, FonteDelCentro.PROFILO
    _avanti, alta, di_lato = (float(v) for v in centro)
    testo = f"a {abs(di_lato):.1f} m dalla corsa, alta {alta:.2f} m, {fonte}"
    ripresa = analisi.ripresa()
    detto = [
        f"{nome} {ripresa[voce]:g} m"
        for voce, nome in (("distanza_m", "a"), ("altezza_m", "alta"))
        if isinstance(ripresa.get(voce), int | float)
    ]
    if detto and fonte is not FonteDelCentro.RIPRESA:
        testo += f" (la ripresa dice: {', '.join(detto)})"
    return testo.replace(".", ",")


@dataclass(frozen=True)
class StatoProspettiva:
    """La riga «Prospettiva» del pannello: se la correzione c'è, che cosa dire, e i pulsanti da offrire."""

    corretta: bool
    titolo: str
    testo: str
    calibra_il_terreno: bool = False
    scrivi_la_ripresa: bool = False


def stato_della_prospettiva(analisi: Analisi) -> StatoProspettiva:
    """Se la prospettiva fra lato vicino e lato lontano si corregge, e se no che cosa fare."""
    prospettiva, messaggio = analisi.stato_della_prospettiva()
    if prospettiva is not None:
        testo = (
            f"Lato vicino alla camera: <b>{prospettiva.lato_vicino}</b>, dal verso di corsa. I punti del "
            "lato vicino e del lato lontano tornano ciascuno sul suo piano: le gambe a 10 cm circa dal piano "
            "della corsa, le braccia a 20. L'altezza dei punti si corregge bene; la loro posizione in avanti "
            "dipende da quanto è giusta la distanza della camera."
        )
        if messaggio:
            testo += f"<br>{escape(_frase(messaggio))}"
        return StatoProspettiva(True, "✓ corretta", testo)
    if analisi.tipo_analisi in TIPI_SENZA_PROSPETTIVA:
        return StatoProspettiva(False, "non si corregge", escape(_frase(messaggio)))
    if analisi.calibrazione(Piano.MOTO) is None:
        return StatoProspettiva(False, "! non corretta", escape(_frase(messaggio)))
    return StatoProspettiva(
        False,
        "! non corretta",
        escape(_frase(messaggio)),
        calibra_il_terreno=analisi.calibrazione(Piano.TERRENO) is None,
        scrivi_la_ripresa=messaggio.endswith(SCRIVI_LA_RIPRESA),
    )


def _frase(testo: str) -> str:
    """Un messaggio del programma come frase: la maiuscola all'inizio e il punto alla fine."""
    testo = testo.strip()
    return f"{testo[:1].upper()}{testo[1:]}{'' if testo.endswith('.') else '.'}" if testo else ""


# --------------------------------------------------------------------------- nella finestra


def _numero(testo: str) -> float | None:
    """Un numero scritto con il punto o con la virgola; None se non lo è."""
    try:
        return float(testo.strip().replace(",", "."))
    except ValueError:
        return None


def _campo(suggerimento: str) -> QLineEdit:
    campo = QLineEdit()
    campo.setFixedWidth(LARGHEZZE["misura"])
    campo.setAlignment(Qt.AlignmentFlag.AlignRight)
    campo.setPlaceholderText(suggerimento)
    return campo


class _Riga(QWidget):
    """Un riferimento: il segno, il nome, le misure, se è di controllo, e dove sta."""

    def __init__(self, nome: str, piano: Piano = Piano.MOTO) -> None:
        super().__init__()
        self.nome = nome
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.segno = QLabel()
        self.segno.setFixedWidth(LARGHEZZE["segno"])
        self.etichetta = QLabel(f"<b>{escape(nome)}</b>")
        terreno = piano is Piano.TERRENO
        self.x, self.y = _campo("x"), _campo("z" if terreno else "y")
        self.x.setToolTip(f"x di {nome}, in metri")
        self.y.setToolTip(f"z di {nome}, in metri" if terreno else f"y di {nome}, in metri")
        self.controllo = QCheckBox()
        self.controllo.setFixedWidth(LARGHEZZE["controllo"])
        self.controllo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.controllo.setToolTip(
            "Di controllo: non entra nel calcolo, e dice di quanto sbaglia la calibrazione"
        )
        self.dove = QLabel()
        self.dove.setFixedWidth(LARGHEZZE["azione"])  # al posto del pulsante, della stessa larghezza
        self.dove.setWordWrap(True)
        self.dove.setProperty("ruolo", "tenue")
        self.metti = QPushButton("Metti")
        self.metti.setFixedWidth(LARGHEZZE["azione"])
        self.metti.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.metti.setToolTip(f"Poi un clic sul video, sul segno di {nome}")
        self.togli = QPushButton("×")
        self.togli.setFixedWidth(LARGHEZZE["togli"])
        self.togli.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.togli.setToolTip(f"Togli {nome} dai riferimenti di questo piano")
        riga = QHBoxLayout(self)
        riga.setContentsMargins(6, 1, 2, 1)
        riga.setSpacing(6)
        riga.addWidget(self.segno)
        riga.addWidget(self.etichetta, 1)
        riga.addWidget(self.x)
        riga.addWidget(self.y)
        riga.addWidget(self.controllo)
        riga.addWidget(self.dove)
        riga.addWidget(self.metti)
        riga.addWidget(self.togli)

    def mostra(self, riferimento: RiferimentoDelPiano, in_mano: bool) -> None:
        if in_mano:
            colore, segno = ARANCIONE, "→"
        elif riferimento.messo:
            colore, segno = VERDE, "✓"
        else:
            colore, segno = TESTO_TENUE, "○"
        self.segno.setText(f'<b style="color:{colore}">{segno}</b>')
        for campo, valore in ((self.x, riferimento.x), (self.y, riferimento.y)):
            if not campo.hasFocus():
                campo.setText(f"{valore:.2f}")
        self.controllo.blockSignals(True)
        self.controllo.setChecked(riferimento.controllo)
        self.controllo.blockSignals(False)
        self.dove.setText("<small>clic sul video…</small>")
        self.dove.setVisible(in_mano)
        self.metti.setVisible(not in_mano)
        self.metti.setText("Sposta" if riferimento.messo else "Metti")  # come i sensori nella scheda Vettori
        stato = "in_mano" if in_mano else "messo" if riferimento.messo else "da_mettere"
        if self.property("stato") != stato:
            self.setProperty("stato", stato)
            ridisegna(self)


class SchedaPiani(QWidget):
    """Nel passo Scena: la camera su cui si lavora, il verso di corsa, il profilo ottico, i riferimenti
    del piano della corsa e del terreno, la griglia di verifica, la camera nello spazio e la prospettiva."""

    def __init__(self) -> None:
        super().__init__()
        self.analisi: Analisi | None = None
        self.piano = Piano.MOTO
        """Il piano di cui si vedono i riferimenti: è lo stato dell'interfaccia, non si salva."""
        self.in_mano: str | None = None
        """Il riferimento che il prossimo clic sul video metterà (lo dice la finestra)."""
        self.al_cambio: Callable[[], None] | None = None
        self.al_prendi: Callable[[str | None], None] | None = None
        """«Metti»: la finestra prende in mano il riferimento (None: lo lascia)."""
        self.al_profilo: Callable[[], None] | None = None
        self.al_camera: Callable[[str], None] | None = None
        self.al_griglia: Callable[[bool], None] | None = None
        self.al_messaggio: Callable[[str], None] | None = None
        self.al_ripresa: Callable[[], None] | None = None
        """«Scrivi nella ripresa…»: la finestra apre il passo Prova, sulla distanza della camera."""
        self._righe: dict[str, _Riga] = {}
        self._fatte_per: tuple | None = None
        self._scrivendo = False

        colonna = QVBoxLayout(self)
        colonna.setSpacing(8)

        # La camera: con più camere si sceglie qui su quale lavorare.
        riga = QHBoxLayout()
        etichetta = QLabel("Camera")
        etichetta.setFixedWidth(LARGHEZZA_ETICHETTA)
        riga.addWidget(etichetta)
        self.scelta_camera = QComboBox()
        self.scelta_camera.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scelta_camera.activated.connect(self._camera_scelta)
        riga.addWidget(self.scelta_camera, 1)
        self.nome_camera = QLabel()
        riga.addWidget(self.nome_camera, 1)
        colonna.addLayout(riga)

        riga = QHBoxLayout()
        etichetta = QLabel("Verso di corsa")
        etichetta.setFixedWidth(LARGHEZZA_ETICHETTA)
        riga.addWidget(etichetta)
        self.gruppo_verso = QButtonGroup(self)
        self.pulsanti_verso: dict[Verso, QPushButton] = {}
        for verso, testo in ((Verso.DESTRA, "→ verso destra"), (Verso.SINISTRA, "← verso sinistra")):
            pulsante = QPushButton(testo)
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False, v=verso: self._verso_scelto(v))
            self.gruppo_verso.addButton(pulsante)
            self.pulsanti_verso[verso] = pulsante
            riga.addWidget(pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)
        self.testo_verso = QLabel()
        self.testo_verso.setWordWrap(True)
        self.testo_verso.setProperty("ruolo", "tenue")
        colonna.addWidget(self.testo_verso)

        riga = QHBoxLayout()
        etichetta = QLabel("Profilo ottico")
        etichetta.setFixedWidth(LARGHEZZA_ETICHETTA)
        riga.addWidget(etichetta)
        self.testo_profilo = QLabel()
        self.testo_profilo.setWordWrap(True)
        riga.addWidget(self.testo_profilo, 1)
        profilo = QPushButton("Cambia…")
        profilo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        profilo.setToolTip("Il profilo ottico della camera, dalla libreria dei dispositivi")
        profilo.clicked.connect(lambda: self.al_profilo and self.al_profilo())
        riga.addWidget(profilo, 0, Qt.AlignmentFlag.AlignTop)
        colonna.addLayout(riga)

        # Quale piano: il piano della corsa o il terreno.
        riga = QHBoxLayout()
        self.gruppo_piani = QButtonGroup(self)
        self.pulsanti_piano: dict[Piano, QPushButton] = {}
        for piano in (Piano.MOTO, Piano.TERRENO):
            pulsante = QPushButton(NOMI_DEI_PIANI[piano])
            pulsante.setCheckable(True)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.clicked.connect(lambda _=False, p=piano: self.scegli_piano(p))
            self.gruppo_piani.addButton(pulsante)
            self.pulsanti_piano[piano] = pulsante
            riga.addWidget(pulsante)
        riga.addStretch(1)
        colonna.addLayout(riga)

        self.riquadro = QFrame()
        self.riquadro.setProperty("ruolo", "riquadro")
        self.riquadro.setProperty("scelto", "si")
        dentro = QVBoxLayout(self.riquadro)
        dentro.setContentsMargins(8, 10, 8, 8)
        dentro.setSpacing(2)
        testa = QHBoxLayout()
        self.titolo = QLabel()
        testa.addWidget(self.titolo, 1)
        self.conto = QLabel()
        self.conto.setProperty("ruolo", "occhiello")
        testa.addWidget(self.conto)
        dentro.addLayout(testa)
        intestazione = QHBoxLayout()  # come una riga: le stesse colonne
        intestazione.setContentsMargins(6, 4, 2, 0)
        intestazione.setSpacing(6)
        for testo, larghezza in (
            ("", LARGHEZZE["segno"]), ("nome", 0), ("x (m)", LARGHEZZE["misura"]),
            ("y (m)", LARGHEZZE["misura"]), ("contr.", LARGHEZZE["controllo"]),
            ("", LARGHEZZE["azione"] + 6 + LARGHEZZE["togli"]),
        ):  # fmt: skip
            parola = QLabel(f"<small>{testo}</small>")
            if testo == "y (m)":
                self.testa_seconda = parola  # «z (m)» sul terreno
            parola.setProperty("ruolo", "tenue")
            if larghezza:
                parola.setFixedWidth(larghezza)
            if testo.endswith("(m)"):
                parola.setAlignment(Qt.AlignmentFlag.AlignRight)
            intestazione.addWidget(parola, 0 if larghezza else 1)
        dentro.addLayout(intestazione)
        self.colonna_righe = QVBoxLayout()
        self.colonna_righe.setSpacing(1)
        dentro.addLayout(self.colonna_righe)

        # Un riferimento nuovo: prima il nome e le misure, poi il clic sul video.
        nuovo = QHBoxLayout()
        nuovo.setContentsMargins(6, 6, 2, 0)
        nuovo.setSpacing(6)
        self.nome_nuovo = QLineEdit()
        self.nome_nuovo.setFixedWidth(LARGHEZZE["misura"])
        self.nome_nuovo.setToolTip("Il nome del riferimento nuovo: se lo lasci vuoto, quello in grigio")
        nuovo.addWidget(self.nome_nuovo)
        nuovo.addStretch(1)
        self.x_nuovo, self.y_nuovo = _campo("x"), _campo("y")
        self.x_nuovo.setToolTip("x del riferimento nuovo, in metri")
        self.y_nuovo.setToolTip("y del riferimento nuovo, in metri")
        nuovo.addWidget(self.x_nuovo)
        nuovo.addWidget(self.y_nuovo)
        self.controllo_nuovo = QCheckBox()
        self.controllo_nuovo.setFixedWidth(LARGHEZZE["controllo"])
        self.controllo_nuovo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.controllo_nuovo.setToolTip("Di controllo: non entra nel calcolo, e dice di quanto sbaglia")
        nuovo.addWidget(self.controllo_nuovo)
        self.aggiungi = QPushButton("+ Metti")
        self.aggiungi.setFixedWidth(LARGHEZZE["azione"] + 6 + LARGHEZZE["togli"])
        self.aggiungi.setProperty("tipo", "primario")
        self.aggiungi.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.aggiungi.setToolTip(
            "Un riferimento nuovo con queste misure: poi un clic sul suo segno, sul video"
        )
        self.aggiungi.clicked.connect(self._aggiungi)
        for campo in (self.nome_nuovo, self.x_nuovo, self.y_nuovo):
            campo.returnPressed.connect(self._aggiungi)
        nuovo.addWidget(self.aggiungi)
        dentro.addLayout(nuovo)
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        dentro.addWidget(self.esito)
        self.aiuto = QLabel()
        self.aiuto.setWordWrap(True)
        self.aiuto.setProperty("ruolo", "tenue")
        dentro.addWidget(self.aiuto)
        colonna.addWidget(self.riquadro)

        self.griglia = QCheckBox("griglia di verifica sul video (G)")
        self.griglia.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.griglia.setChecked(QSettings().value(GRIGLIA, False, type=bool))
        self.griglia.toggled.connect(self._griglia_cambiata)
        colonna.addWidget(self.griglia)
        self.testo_camera = QLabel()
        self.testo_camera.setWordWrap(True)
        colonna.addWidget(self.testo_camera)
        self.testo_prospettiva = QLabel()
        self.testo_prospettiva.setWordWrap(True)
        colonna.addWidget(self.testo_prospettiva)
        riga = QHBoxLayout()
        self.calibra_terreno = QPushButton("Calibra il terreno")
        self.calibra_terreno.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.calibra_terreno.setToolTip("I segni sul terreno, con almeno due di traverso alla corsa")
        self.calibra_terreno.clicked.connect(lambda: self.scegli_piano(Piano.TERRENO))
        riga.addWidget(self.calibra_terreno)
        self.scrivi_ripresa = QPushButton("Scrivi nella ripresa…")
        self.scrivi_ripresa.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scrivi_ripresa.setToolTip("Nel passo Prova: la distanza della camera e la sua altezza")
        self.scrivi_ripresa.clicked.connect(self._alla_ripresa)
        riga.addWidget(self.scrivi_ripresa)
        riga.addStretch(1)
        colonna.addLayout(riga)
        colonna.addStretch(1)
        self.pulsanti_piano[self.piano].setChecked(True)

    # ------------------------------------------------------------------- quello che si vede

    def aggiorna(self, analisi: Analisi) -> None:
        self.analisi = analisi
        camere = analisi.video_della_sessione
        self.scelta_camera.setVisible(len(camere) > 1)
        self.nome_camera.setVisible(len(camere) <= 1)
        nomi = [analisi.nome_camera(v) for v in camere]
        if [self.scelta_camera.itemText(i) for i in range(self.scelta_camera.count())] != nomi:
            self.scelta_camera.blockSignals(True)
            self.scelta_camera.clear()
            for id_video, nome in zip(camere, nomi, strict=True):
                self.scelta_camera.addItem(nome, id_video)
            self.scelta_camera.blockSignals(False)
        self.scelta_camera.setCurrentIndex(max(self.scelta_camera.findData(analisi.id_video), 0))
        self.nome_camera.setText(escape(analisi.nome_camera(analisi.id_video)))

        calibrato = analisi.calibrazione(Piano.MOTO) is not None
        verso = None if analisi.orientamento is None else analisi.orientamento.verso.valore
        for chiave, pulsante in self.pulsanti_verso.items():
            pulsante.setChecked(chiave is verso)
        if calibrato:
            self.testo_verso.setText(
                "<small>Non serve: verso e verticale vengono dal piano della corsa calibrato.</small>"
            )
        elif verso is None:
            self.testo_verso.setText(
                "<small>Senza calibrazione serve per gli angoli con il segno e le inclinazioni.</small>"
            )
        else:
            verticale = analisi.orientamento.verticale_gradi
            self.testo_verso.setText(f"<small>Verticale: {escape(str(verticale.metodo))}.</small>")
        self.testo_profilo.setText(f"<small>{escape(analisi.stato_profilo_ottico)}</small>")

        for piano, pulsante in self.pulsanti_piano.items():
            pronto = analisi.calibrazione(piano) is not None
            pulsante.setText(NOMI_DEI_PIANI[piano] + (" ✓" if pronto else ""))
        self._mostra_riferimenti(analisi)

        if self.griglia.isChecked() != QSettings().value(GRIGLIA, False, type=bool):
            self.griglia.blockSignals(True)
            self.griglia.setChecked(QSettings().value(GRIGLIA, False, type=bool))
            self.griglia.blockSignals(False)
        posizione = posizione_della_camera(analisi)
        if camera(analisi) is not None or posizione is None:
            dove = escape(stato_della_camera(analisi)) + (f"<br>{escape(posizione)}" if posizione else "")
        else:
            dove = escape(posizione)  # dai due piani o dalla ripresa: senza il profilo ottico
        self.testo_camera.setText(f"<small><b>Camera nello spazio</b> · {dove}</small>")
        prospettiva = stato_della_prospettiva(analisi)
        colore = TESTO_TENUE
        if prospettiva.corretta or prospettiva.titolo.startswith("!"):
            colore = VERDE if prospettiva.corretta else ARANCIONE
        self.testo_prospettiva.setText(
            f'<small><b>Prospettiva</b> <b style="color:{colore}">{escape(prospettiva.titolo)}</b>'
            f"<br>{prospettiva.testo}</small>"
        )
        self.calibra_terreno.setVisible(prospettiva.calibra_il_terreno)
        self.scrivi_ripresa.setVisible(prospettiva.scrivi_la_ripresa)

    def _mostra_riferimenti(self, analisi: Analisi) -> None:
        righe = riferimenti(analisi, self.piano)
        fatte_per = (analisi.id_video, self.piano, tuple(r.nome for r in righe))
        if fatte_per != self._fatte_per:
            self._ricostruisci(righe)
            self._fatte_per = fatte_per
        for riferimento in righe:
            self._righe[riferimento.nome].mostra(riferimento, riferimento.nome == self.in_mano)
        self.titolo.setText(
            f"<b>{NOMI_DEI_PIANI[self.piano][:1].upper()}{NOMI_DEI_PIANI[self.piano][1:]}</b>"
        )
        self.conto.setText(conto(analisi, self.piano))
        pronto, stato = stato_del_piano(analisi, self.piano)
        colore = VERDE if pronto else CHIARO if righe else TESTO_TENUE
        self.esito.setText(
            f'<small><b style="color:{colore}">{"✓ " if pronto else ""}{escape(stato)}</b></small>'
        )
        if not self.nome_nuovo.hasFocus():
            self.nome_nuovo.setPlaceholderText(nome_libero(analisi))
        quanti = (
            ""
            if len(righe) >= SENZA_CONTROLLO
            else (f" Ne servono {SENZA_CONTROLLO}, oppure {PER_CALCOLARE} e uno di controllo.")
        )
        terreno = self.piano is Piano.TERRENO
        self.testa_seconda.setText("<small>z (m)</small>" if terreno else "<small>y (m)</small>")
        self.y_nuovo.setPlaceholderText("z" if terreno else "y")
        self.y_nuovo.setToolTip(
            "z del riferimento nuovo, in metri" if terreno else "y del riferimento nuovo, in metri"
        )
        self.aiuto.setText(
            f"<small>{escape(AIUTO_PIANO[self.piano])}{escape(quanti)} Scrivi le misure, poi "
            "«Metti» e un clic sul segno; oppure un clic destro sul segno, sul video. Messo, un "
            "riferimento si sposta trascinandolo, con la lente.</small>"
        )

    def _ricostruisci(self, righe: list[RiferimentoDelPiano]) -> None:
        for vecchia in self._righe.values():
            self.colonna_righe.removeWidget(vecchia)
            vecchia.hide()
            vecchia.deleteLater()
        self._righe = {}
        for riferimento in righe:
            riga = _Riga(riferimento.nome, self.piano)
            nome = riferimento.nome
            riga.x.editingFinished.connect(lambda nome=nome: self._scritto(nome, "x"))
            riga.y.editingFinished.connect(lambda nome=nome: self._scritto(nome, "y"))
            riga.controllo.toggled.connect(lambda acceso, nome=nome: self._controllo(nome, acceso))
            riga.metti.clicked.connect(lambda _=False, nome=nome: self._prendi(nome))
            riga.togli.clicked.connect(lambda _=False, nome=nome: self._togli(nome))
            self.colonna_righe.addWidget(riga)
            self._righe[nome] = riga

    # ------------------------------------------------------------------- quello che si fa

    def scegli_piano(self, piano: Piano) -> None:
        self.conferma()
        self.piano = piano
        self.pulsanti_piano[piano].setChecked(True)
        self._cambiato()

    def _alla_ripresa(self) -> None:
        self.conferma()
        if self.al_ripresa is not None:
            self.al_ripresa()

    def _camera_scelta(self, posto: int) -> None:
        id_video = self.scelta_camera.itemData(posto)
        if self.analisi is not None and id_video != self.analisi.id_video and self.al_camera is not None:
            self.conferma()
            self.al_camera(id_video)

    def _verso_scelto(self, verso: Verso) -> None:
        if self.analisi is not None:
            self.analisi.dichiara_verso(verso)
            self._cambiato()

    def _prendi(self, nome: str) -> None:
        self.conferma()
        if self.al_prendi is not None:
            self.al_prendi(nome)

    def _togli(self, nome: str) -> None:
        if self.analisi is None:
            return
        self.conferma()
        if self.in_mano == nome and self.al_prendi is not None:
            self.al_prendi(None)
        togli_riferimento(self.analisi, self.piano, nome)
        self._cambiato()

    def _aggiungi(self) -> None:
        """«+ Metti»: il riferimento nuovo con le sue misure, poi in mano per il clic."""
        if self.analisi is None:
            return
        x, y = _numero(self.x_nuovo.text()), _numero(self.y_nuovo.text())
        if x is None or y is None:
            self._di(
                "Prima scrivi le misure del riferimento nuovo, x e z in metri"
                if self.piano is Piano.TERRENO
                else "Prima scrivi le misure del riferimento nuovo, x e y in metri"
            )
            (self.x_nuovo if x is None else self.y_nuovo).setFocus()
            return
        nome = self.nome_nuovo.text().strip() or nome_libero(self.analisi)
        try:
            aggiungi_riferimento(self.analisi, self.piano, nome, x, y, self.controllo_nuovo.isChecked())
        except ValueError as errore:
            self._di(str(errore)[:1].upper() + str(errore)[1:])
            return
        for campo in (self.nome_nuovo, self.x_nuovo, self.y_nuovo):
            campo.clear()
            campo.clearFocus()
        self.controllo_nuovo.setChecked(False)
        self._cambiato()
        if self.al_prendi is not None:
            self.al_prendi(nome)

    def _scritto(self, nome: str, quale: str) -> None:
        riga = self._righe.get(nome)
        if riga is None or self.analisi is None or self._scrivendo:
            return
        self._scrivendo = True  # lasciare il campo, qui sotto, lo direbbe finito un'altra volta
        campo = riga.x if quale == "x" else riga.y
        valore = _numero(campo.text())
        if valore is None:
            self._di(f"«{campo.text()}» non è un numero")
        else:
            scrivi_riferimento(self.analisi, self.piano, nome, **{quale: valore})
        campo.clearFocus()  # il campo torna a mostrare quello che vale
        self._scrivendo = False
        self._cambiato()

    def _controllo(self, nome: str, acceso: bool) -> None:
        if self.analisi is not None:
            scrivi_riferimento(self.analisi, self.piano, nome, controllo=acceso)
            self._cambiato()

    def conferma(self) -> None:
        """Prima di salvare o di cambiare piano o camera: quello che è scritto in un campo vale, anche se
        il campo non è stato lasciato."""
        for nome, riga in list(self._righe.items()):
            for quale, campo in (("x", riga.x), ("y", riga.y)):
                if campo.hasFocus() and campo.isModified():
                    self._scritto(nome, quale)

    def _griglia_cambiata(self, acceso: bool) -> None:
        QSettings().setValue(GRIGLIA, acceso)
        if self.al_griglia is not None:
            self.al_griglia(acceso)

    def _di(self, testo: str) -> None:
        if self.al_messaggio is not None:
            self.al_messaggio(testo)

    def _cambiato(self) -> None:
        if self.al_cambio is not None:
            self.al_cambio()
        elif self.analisi is not None:
            self.aggiorna(self.analisi)
