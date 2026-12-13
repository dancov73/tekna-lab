"""La vista 3D del modello dell'atleta: ossa e muscoli nello spazio, da guardare e da ruotare.

Disegna la scena che il motore ha scritto (`tva_modello.Scena`): le forme delle ossa al loro posto, i
muscoli come linee da un capo all'altro, il terreno e il piano della corsa. Sta accanto al video e ne
segue il fotogramma. Con loro, gli oggetti della scena (`tva_app.oggetti`): la linea, i blocchi.

Che cosa è misurato e che cosa no si legge nella vista: da una camera di fianco il movimento è misurato
solo nel piano della corsa, che è disegnato. Guardando «dalla camera» si vede quello; ruotando, quello che
esce dal piano è il modello. Dove la camera nello spazio c'è (`tva_core.camera`), «dalla camera» guarda
proprio dal punto in cui sta la camera vera: quello che sta davanti e dietro si allinea come nel video.

Il disegno usa OpenGL attraverso Qt: le ossa e le linee sottili con la scheda grafica, le linee spesse dei
muscoli scelti e le scritte sopra, con il pittore di Qt. Le forme delle ossa sono i file arrivati con il
modello (`tva_modello.forme`); se non ci sono, le ossa sono linee fra le articolazioni.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QMatrix4x4,
    QMouseEvent,
    QPainter,
    QPen,
    QPolygonF,
    QSurfaceFormat,
    QWheelEvent,
)
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tva_app.colori import COLORI_MUSCOLI
from tva_app.controllo import Analisi
from tva_app.modello import (
    LATI_DA_MOSTRARE,
    lato_dei_muscoli,
    modello_girato,
    muscoli_scelti,
    scena_del_modello,
)
from tva_app.oggetti import OggettoNelloSpazio, camera, nello_spazio
from tva_app.vista import passi_della_rotella
from tva_modello import MUSCOLI, Scena
from tva_modello.forme import normali, triangoli_dei_corpi
from tva_modello.muscoli import fasci_nel_modello

GL_LINES, GL_TRIANGLES, GL_FLOAT = 0x0001, 0x0004, 0x1406
GL_DEPTH_TEST, GL_BLEND, GL_MULTISAMPLE = 0x0B71, 0x0BE2, 0x809D
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0302, 0x0303
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100

SFONDO = QColor(20, 20, 26)
OSSO = (0.86, 0.83, 0.77)
COLORE_TERRENO = (0.17, 0.17, 0.22, 1.0)
COLORE_PIANO = QColor(255, 153, 0)
COLORE_OGGETTI = (1.0, 0.6, 0.0)
VELO_DEGLI_OGGETTI = 0.32
"""Quanto sono pieni gli oggetti della scena: velati, per vedere i piedi che ci stanno sopra."""
PIU_CORTO, FERMO, PIU_LUNGO = (0.22, 0.53, 0.90), (0.54, 0.54, 0.59), (0.85, 0.35, 0.15)
"""I colori di un muscolo per quanto è allungato: più corto che in piedi, uguale, più lungo."""
ALLUNGAMENTO_PIENO = 0.15
"""A questo allungamento (15% della lunghezza in piedi) il colore è pieno."""
VISTE = {"camera": "Dalla camera", "fronte": "Di fronte", "alto": "Dall'alto", "libera": "Libera"}
ANGOLO_DI_VISTA = 32.0
"""Quanto è aperto, in gradi dal basso all'alto, l'occhio che guarda il modello."""
OSSA_A_LINEE = (
    ("pelvis", "femur_r"), ("femur_r", "tibia_r"), ("tibia_r", "talus_r"), ("talus_r", "toes_r"),
    ("pelvis", "femur_l"), ("femur_l", "tibia_l"), ("tibia_l", "talus_l"), ("talus_l", "toes_l"),
    ("pelvis", "torso"), ("torso", "head"), ("torso", "humerus_r"), ("humerus_r", "ulna_r"),
    ("ulna_r", "hand_r"), ("torso", "humerus_l"), ("humerus_l", "ulna_l"), ("ulna_l", "hand_l"),
)  # fmt: skip
"""Senza le forme delle ossa: le linee fra le articolazioni, dal nome dei corpi del modello."""

OMBRE_OSSA = """#version 330 core
layout(location = 0) in vec3 posizione;
layout(location = 1) in vec3 normale;
uniform mat4 tutto;
uniform mat4 modello;
out vec3 n;
void main() { n = mat3(modello) * normale; gl_Position = tutto * vec4(posizione, 1.0); }
"""
LUCE_OSSA = """#version 330 core
in vec3 n;
uniform vec3 colore;
uniform vec3 luce;
out vec4 uscita;
void main() {
    float di_fronte = abs(dot(normalize(n), normalize(luce)));
    uscita = vec4(colore * (0.32 + 0.68 * di_fronte), 1.0);
}
"""
OMBRE_LINEE = """#version 330 core
layout(location = 0) in vec3 posizione;
layout(location = 1) in vec4 colore;
uniform mat4 tutto;
out vec4 c;
void main() { c = colore; gl_Position = tutto * vec4(posizione, 1.0); }
"""
LUCE_LINEE = """#version 330 core
in vec4 c;
out vec4 uscita;
void main() { uscita = c; }
"""


# --------------------------------------------------------------------------- le scelte di come si vede


@dataclass(frozen=True)
class Opzioni3D:
    """Come si vede il 3D: una preferenza di chi usa il programma, non della sessione."""

    sopra: bool = False
    """Il modello è disegnato sopra il video, sull'atleta: per vedere se combacia."""
    accanto: bool = False
    """La vista 3D è accesa, accanto al video."""
    ossa: bool = True
    terreno: bool = True
    piano: bool = True
    tutti: bool = False
    """Tutti i muscoli del modello, sottili; altrimenti solo quelli scelti."""
    allungamento: bool = False
    """I muscoli colorati per quanto sono allungati; altrimenti quelli scelti con il loro colore."""
    oggetti: bool = True
    """Gli oggetti della scena: la linea, i blocchi."""


def opzioni_3d() -> Opzioni3D:
    impostazioni = QSettings()
    return Opzioni3D(
        **{
            nome: impostazioni.value(f"vista3d/{nome}", valore, type=bool)
            for nome, valore in Opzioni3D().__dict__.items()
        }
    )


def imposta_opzione_3d(nome: str, valore: bool) -> None:
    if nome not in Opzioni3D().__dict__:
        raise ValueError(f"la vista 3D non ha la scelta «{nome}»")
    QSettings().setValue(f"vista3d/{nome}", bool(valore))


# --------------------------------------------------------------------------- un po' di geometria


def guarda(occhio: np.ndarray, bersaglio: np.ndarray, su: np.ndarray) -> np.ndarray:
    """La matrice che porta lo spazio davanti a un occhio che guarda un bersaglio."""
    avanti = bersaglio - occhio
    avanti = avanti / np.linalg.norm(avanti)
    destra = np.cross(avanti, su)
    destra = destra / np.linalg.norm(destra)
    alto = np.cross(destra, avanti)
    matrice = np.eye(4)
    matrice[0, :3], matrice[1, :3], matrice[2, :3] = destra, alto, -avanti
    matrice[:3, 3] = -matrice[:3, :3] @ occhio
    return matrice


def prospettiva(
    angolo_gradi: float, larghezza_su_altezza: float, vicino: float, lontano: float
) -> np.ndarray:
    stretta = 1.0 / np.tan(np.radians(angolo_gradi) / 2)
    matrice = np.zeros((4, 4))
    matrice[0, 0], matrice[1, 1] = stretta / larghezza_su_altezza, stretta
    matrice[2, 2] = (lontano + vicino) / (vicino - lontano)
    matrice[2, 3] = 2 * lontano * vicino / (vicino - lontano)
    matrice[3, 2] = -1.0
    return matrice


def sullo_schermo(
    punti: np.ndarray, tutto: np.ndarray, larghezza: float, altezza: float
) -> tuple[np.ndarray, np.ndarray]:
    """Dove cadono sullo schermo dei punti dello spazio (n × 3), e quali stanno davanti all'occhio."""
    omogenei = np.hstack([punti, np.ones((len(punti), 1))]) @ tutto.T
    davanti = omogenei[:, 3] > 1e-6
    w = np.where(davanti, omogenei[:, 3], 1.0)
    x = (omogenei[:, 0] / w + 1) / 2 * larghezza
    y = (1 - omogenei[:, 1] / w) / 2 * altezza
    return np.stack([x, y], axis=1), davanti


def colore_dell_allungamento(quanto: np.ndarray) -> np.ndarray:
    """Per ogni valore (0,05 = 5% più lungo che in piedi) il suo colore: n × 3, da 0 a 1."""
    quota = np.clip(np.asarray(quanto, dtype=float) / ALLUNGAMENTO_PIENO, -1.0, 1.0)[:, None]
    verso = np.where(quota >= 0, np.array(PIU_LUNGO), np.array(PIU_CORTO))
    return np.array(FERMO) + np.abs(quota) * (verso - np.array(FERMO))


def _matrice(valori: np.ndarray) -> QMatrix4x4:
    return QMatrix4x4(*(float(v) for v in valori.flatten()))


# --------------------------------------------------------------------------- la vista


class Vista3D(QOpenGLWidget):
    """Il modello nello spazio, in un fotogramma. Si trascina per ruotare; la rotella scorre i
    fotogrammi come sul video, con Ctrl avvicina; un doppio clic torna a guardare dalla camera."""

    def __init__(self, genitore: QWidget | None = None):
        super().__init__(genitore)
        formato = QSurfaceFormat()
        formato.setVersion(3, 3)
        formato.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        formato.setDepthBufferSize(24)
        formato.setSamples(4)
        self.setFormat(formato)
        self.setMinimumSize(240, 200)
        self.scena: Scena | None = None
        self.posto = 0
        """Quale fotogramma della scena si vede: il suo posto nel tratto calcolato."""
        self.fuori_tratto = False
        """Il video è su un fotogramma dove il modello non c'è: si vede il più vicino."""
        self.girato = False
        self.opzioni = Opzioni3D()
        self.scelti: list[tuple[np.ndarray, QColor]] = []
        """I muscoli scelti: per ognuno i suoi fasci (i loro posti fra i muscoli della scena) e il colore."""
        self.allungamenti: np.ndarray | None = None
        """Fotogrammi × muscoli: quanto ogni muscolo è più lungo che in piedi (0,05 = 5%)."""
        self.oggetti: list[OggettoNelloSpazio] = []
        """Gli oggetti della scena, fermi nello spazio del modello."""
        self.camera_vera: np.ndarray | None = None
        """Dove sta la camera del video nello spazio del modello, se si sa: «dalla camera» guarda da lì."""
        self.vista = "libera"
        self.azimut, self.elevazione, self.distanza = 35.0, 14.0, 4.4
        self.al_passo: Callable[[int], None] | None = None
        self.al_cambio_vista: Callable[[str], None] | None = None
        self.errore = ""
        """Perché non si riesce a disegnare, se la scheda grafica non ce la fa."""
        self._altezza = 0.95
        self._corpi: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        """Per corpo, i triangoli delle sue forme (nel suo quadro) e come guardano."""
        self._da_caricare = False
        self._ossa: dict[int, tuple[QOpenGLVertexArrayObject, QOpenGLBuffer, int]] = {}
        self._linee: tuple[QOpenGLVertexArrayObject, QOpenGLBuffer] | None = None
        self._programmi: tuple[QOpenGLShaderProgram, QOpenGLShaderProgram] | None = None
        self._premuto: QPointF | None = None
        self._rotella = 0.0
        self.setToolTip(
            "Trascina: ruota · rotella: fotogrammi avanti e indietro · Ctrl+rotella: avvicina · "
            "doppio clic: torna a guardare dalla camera"
        )

    # ------------------------------------------------------------------- che cosa si vede

    def imposta_scena(self, scena: Scena | None, cartella_modello: Path | None, girato: bool = False) -> None:
        """La scena da disegnare, e dove stanno le forme delle ossa (None: ossa come linee)."""
        if scena is self.scena and girato == self.girato:
            return
        self.scena, self.girato, self._corpi = scena, girato, {}
        if scena is not None:
            self._altezza = float(scena.posizioni[:, 0, 1].mean()) if len(scena.corpi) else 0.95
            for corpo, triangoli in triangoli_dei_corpi(scena.forme, cartella_modello).items():
                self._corpi[corpo] = (triangoli, normali(triangoli))
        self._da_caricare = True
        self.guarda(self.vista)  # le viste fisse dipendono dal lato da cui riprende la camera
        self.update()

    def guarda(self, vista: str) -> None:
        """Una delle viste fisse, o «libera» (quella di tre quarti da cui si comincia a ruotare)."""
        dietro = 180.0 if self.girato else 0.0  # la camera vera sta dal lato da cui l'atleta va in avanti
        match vista:
            case "camera":
                self.azimut, self.elevazione = dietro, 0.0
            case "fronte":
                self.azimut, self.elevazione = 90.0, 4.0
            case "alto":
                self.azimut, self.elevazione = dietro, 88.0
            case "libera":
                self.azimut, self.elevazione = (145.0 if self.girato else 35.0), 14.0
            case _:
                raise ValueError(f"vista «{vista}»: può essere {', '.join(VISTE)}")
        self.vista = vista
        if self.al_cambio_vista is not None:
            self.al_cambio_vista(vista)
        self.update()

    def _bersaglio(self) -> np.ndarray:
        """Dove guarda l'occhio: il bacino dell'atleta, alla sua altezza media. La vista lo segue."""
        avanti = float(self.scena.posizioni[self.posto, 0, 0]) if self.scena is not None else 0.0
        return np.array([avanti, self._altezza, 0.0])

    def matrici(self) -> tuple[np.ndarray, np.ndarray]:
        """La matrice che porta lo spazio sullo schermo, e dove sta l'occhio."""
        azimut, elevazione = np.radians(self.azimut), np.radians(self.elevazione)
        verso = np.array(
            [np.cos(elevazione) * np.sin(azimut), np.sin(elevazione), np.cos(elevazione) * np.cos(azimut)]
        )
        bersaglio = self._bersaglio()
        occhio = bersaglio + self.distanza * verso
        aspetto = max(self.width(), 1) / max(self.height(), 1)
        angolo, in_fondo = ANGOLO_DI_VISTA, 60.0
        if self.vista == "camera" and self.camera_vera is not None:
            # Dal punto in cui sta la camera vera, di solito più lontana: l'occhio si stringe quanto serve
            # perché l'atleta resti grande com'era.
            occhio = np.asarray(self.camera_vera, dtype=float)
            lontano = max(float(np.linalg.norm(occhio - bersaglio)), 0.5)
            mezza = self.distanza * np.tan(np.radians(ANGOLO_DI_VISTA) / 2)
            angolo, in_fondo = float(np.degrees(2 * np.arctan(mezza / lontano))), max(60.0, 3 * lontano)
        tutto = prospettiva(angolo, aspetto, 0.1, in_fondo) @ guarda(
            occhio, bersaglio, np.array([0.0, 1.0, 0.0])
        )
        return tutto, occhio

    # ------------------------------------------------------------------- il disegno

    def initializeGL(self) -> None:
        ossa, linee = QOpenGLShaderProgram(self), QOpenGLShaderProgram(self)
        fatti = (
            ossa.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, OMBRE_OSSA)
            and ossa.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, LUCE_OSSA)
            and ossa.link()
            and linee.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, OMBRE_LINEE)
            and linee.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, LUCE_LINEE)
            and linee.link()
        )
        if not fatti:
            self.errore = "la scheda grafica non riesce a disegnare il 3D: " + (ossa.log() or linee.log())
            return
        self._programmi = (ossa, linee)
        vao, vbo = QOpenGLVertexArrayObject(self), QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        vao.create()
        vbo.create()
        vbo.setUsagePattern(QOpenGLBuffer.UsagePattern.DynamicDraw)
        vao.bind()
        vbo.bind()
        linee.enableAttributeArray(0)
        linee.setAttributeBuffer(0, GL_FLOAT, 0, 3, 28)
        linee.enableAttributeArray(1)
        linee.setAttributeBuffer(1, GL_FLOAT, 12, 4, 28)
        vao.release()
        vbo.release()
        self._linee = (vao, vbo)
        self._da_caricare = True

    def _carica_ossa(self) -> None:
        """Le forme delle ossa passano alla scheda grafica: una volta per scena."""
        for vao, vbo, _ in self._ossa.values():
            vao.destroy()
            vbo.destroy()
        self._ossa = {}
        ossa = self._programmi[0]
        for corpo, (triangoli, direzioni) in self._corpi.items():
            dati = np.empty((len(triangoli) * 3, 6), dtype=np.float32)
            dati[:, :3] = triangoli.reshape(-1, 3)
            dati[:, 3:] = np.repeat(direzioni, 3, axis=0)
            vao, vbo = QOpenGLVertexArrayObject(self), QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
            vao.create()
            vbo.create()
            vao.bind()
            vbo.bind()
            vbo.allocate(dati.tobytes(), dati.nbytes)
            ossa.enableAttributeArray(0)
            ossa.setAttributeBuffer(0, GL_FLOAT, 0, 3, 24)
            ossa.enableAttributeArray(1)
            ossa.setAttributeBuffer(1, GL_FLOAT, 12, 3, 24)
            vao.release()
            vbo.release()
            self._ossa[corpo] = (vao, vbo, len(dati))
        self._da_caricare = False

    def paintGL(self) -> None:
        pittore = QPainter(self)
        pittore.beginNativePainting()
        f = self.context().functions()
        f.glClearColor(SFONDO.redF(), SFONDO.greenF(), SFONDO.blueF(), 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        tutto = None
        if self.scena is not None and self._programmi is not None and len(self.scena.fotogrammi):
            f.glEnable(GL_DEPTH_TEST)
            f.glEnable(GL_MULTISAMPLE)
            if self._da_caricare:
                self._carica_ossa()
            tutto, occhio = self.matrici()
            self._disegna_ossa(f, tutto, occhio)
            self._disegna_linee(f, tutto)
            f.glDisable(GL_DEPTH_TEST)
        pittore.endNativePainting()
        self._disegna_sopra(pittore, tutto)
        pittore.end()

    def _disegna_ossa(self, f, tutto: np.ndarray, occhio: np.ndarray) -> None:
        if not self.opzioni.ossa or not self._ossa:
            return
        ossa = self._programmi[0]
        ossa.bind()
        ossa.setUniformValue("colore", *OSSO)
        luce = occhio - self._bersaglio() + np.array([0.0, 1.5, 0.0])  # da dove si guarda, un po' dall'alto
        ossa.setUniformValue("luce", float(luce[0]), float(luce[1]), float(luce[2]))
        scena = self.scena
        for corpo, (vao, _vbo, quanti) in self._ossa.items():
            modello = np.eye(4)
            modello[:3, :3] = scena.rotazioni[self.posto, corpo]
            modello[:3, 3] = scena.posizioni[self.posto, corpo]
            ossa.setUniformValue("modello", _matrice(modello))
            ossa.setUniformValue("tutto", _matrice(tutto @ modello))
            vao.bind()
            f.glDrawArrays(GL_TRIANGLES, 0, quanti)
            vao.release()
        ossa.release()

    def _segmenti(self) -> tuple[np.ndarray, np.ndarray]:
        """Le linee sottili del fotogramma (terreno, ossa a linee, tutti i muscoli, i bordi degli oggetti)
        e i triangoli velati (il piano della corsa, le facce degli oggetti): per ognuno posizione e
        colore (n × 7)."""
        scena, opzioni = self.scena, self.opzioni
        centro = self._bersaglio()[0]
        linee: list[np.ndarray] = []

        def aggiungi(capi: np.ndarray, colori: np.ndarray) -> None:
            linee.append(np.hstack([capi.reshape(-1, 3), np.broadcast_to(colori, (capi.size // 3, 4))]))

        if opzioni.terreno:
            in_lungo = np.arange(np.floor(centro) - 4, np.floor(centro) + 6)
            di_lato = np.arange(-2.0, 2.01, 1.0)
            traverse = np.array([[[x, 0, di_lato[0]], [x, 0, di_lato[-1]]] for x in in_lungo])
            lunghe = np.array([[[in_lungo[0], 0, z], [in_lungo[-1], 0, z]] for z in di_lato])
            aggiungi(np.concatenate([traverse, lunghe]), np.array(COLORE_TERRENO))
        if opzioni.ossa and not self._ossa:  # senza le forme: linee fra le articolazioni
            posti = {nome: posto for posto, nome in enumerate(scena.corpi)}
            coppie = [(posti[a], posti[b]) for a, b in OSSA_A_LINEE if a in posti and b in posti]
            if coppie:
                capi = scena.posizioni[self.posto][np.array(coppie)]
                aggiungi(capi, np.array([*OSSO, 1.0]))
        if opzioni.tutti and len(scena.muscoli):
            punti = scena.percorsi[self.posto]
            primi = np.concatenate(
                [np.arange(a, b - 1) for a, b in zip(scena.inizi[:-1], scena.inizi[1:], strict=True)]
            )
            capi = np.stack([punti[primi], punti[primi + 1]], axis=1)
            colori = np.tile(np.array([0.48, 0.48, 0.54, 1.0]), (len(primi), 2, 1))
            if opzioni.allungamento and self.allungamenti is not None:
                del_muscolo = np.repeat(np.arange(len(scena.muscoli)), np.diff(scena.inizi) - 1)
                tinte = colore_dell_allungamento(self.allungamenti[self.posto][del_muscolo])
                colori[:, :, :3] = tinte[:, None, :]
            linee.append(np.hstack([capi.reshape(-1, 3), colori.reshape(-1, 4)]))
        velati = [np.zeros((0, 7))]
        if opzioni.oggetti:
            for oggetto in self.oggetti:
                aggiungi(oggetto.spigoli, np.array([*COLORE_OGGETTI, 1.0]))
                facce = oggetto.triangoli.reshape(-1, 3)
                velati.append(
                    np.hstack([facce, np.tile([*COLORE_OGGETTI, VELO_DEGLI_OGGETTI], (len(facce), 1))])
                )
        if opzioni.piano:
            a, b, alto = centro - 2.6, centro + 2.6, 2.0 * self._altezza
            angoli = np.array([[a, 0, 0], [b, 0, 0], [b, alto, 0], [a, 0, 0], [b, alto, 0], [a, alto, 0]])
            tinta = [COLORE_PIANO.redF(), COLORE_PIANO.greenF(), COLORE_PIANO.blueF(), 0.05]
            velati.append(np.hstack([angoli, np.tile(tinta, (6, 1))]))
        return (np.concatenate(linee) if linee else np.zeros((0, 7))), np.concatenate(velati)

    def _disegna_linee(self, f, tutto: np.ndarray) -> None:
        linee, piano = self._segmenti()
        if not len(linee) and not len(piano):
            return
        dati = np.concatenate([linee, piano]).astype(np.float32)
        programma = self._programmi[1]
        vao, vbo = self._linee
        programma.bind()
        programma.setUniformValue("tutto", _matrice(tutto))
        vao.bind()
        vbo.bind()
        vbo.allocate(dati.tobytes(), dati.nbytes)
        vbo.release()
        if len(linee):
            f.glDrawArrays(GL_LINES, 0, len(linee))
        if len(piano):  # velato: si vede attraverso, e non nasconde quello che gli sta dietro
            f.glEnable(GL_BLEND)
            f.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            f.glDepthMask(False)
            f.glDrawArrays(GL_TRIANGLES, len(linee), len(piano))
            f.glDepthMask(True)
            f.glDisable(GL_BLEND)
        vao.release()
        programma.release()

    def _disegna_sopra(self, pittore: QPainter, tutto: np.ndarray | None) -> None:
        """Con il pittore, sopra il 3D: i muscoli scelti (linee spesse), il bordo del piano della corsa
        e le scritte."""
        pittore.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Un carattere solo suo: le lettere disegnate con OpenGL restano legate al carattere, e se è lo stesso
        # delle altre finestre Qt può buttarle via dopo aver chiuso OpenGL, e cadere uscendo (visto in prova).
        carattere = QFont(self.font().family(), 9)
        carattere.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        pittore.setFont(carattere)
        larghezza, altezza = self.width(), self.height()
        if tutto is None:
            pittore.setPen(QColor(170, 170, 170))
            testo = self.errore or "Qui non c'è un modello da mostrare: si calcola nella scheda Muscoli"
            pittore.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, testo)
            return
        scena = self.scena
        if self.opzioni.piano:
            centro, alto = self._bersaglio()[0], 2.0 * self._altezza
            angoli = np.array(
                [[centro - 2.6, 0, 0], [centro + 2.6, 0, 0], [centro + 2.6, alto, 0], [centro - 2.6, alto, 0]]
            )
            dove, davanti = sullo_schermo(angoli, tutto, larghezza, altezza)
            if davanti.all():
                bordo = QColor(COLORE_PIANO)
                bordo.setAlpha(150)
                pittore.setPen(QPen(bordo, 1, Qt.PenStyle.DashLine))
                pittore.drawPolygon(QPolygonF([QPointF(*p) for p in dove]))
            # La sua legenda sta in alto a sinistra, dove si legge da qualunque parte si guardi.
            pittore.setPen(QPen(COLORE_PIANO, 1.5, Qt.PenStyle.DashLine))
            pittore.drawLine(QPointF(12, 17), QPointF(34, 17))
            pittore.setPen(QColor(255, 217, 160))
            pittore.drawText(QPointF(42, 21), "piano della corsa: qui il movimento è misurato")
        for fasci, colore in self.scelti:
            for muscolo in fasci:
                punti = scena.percorso(int(muscolo), self.posto)
                tinta = QColor(colore)
                if self.opzioni.allungamento and self.allungamenti is not None:
                    rgb = colore_dell_allungamento(self.allungamenti[self.posto][[int(muscolo)]])[0]
                    tinta = QColor.fromRgbF(*(float(v) for v in rgb))
                dove, davanti = sullo_schermo(punti, tutto, larghezza, altezza)
                if not davanti.all():
                    continue
                pittore.setPen(
                    QPen(
                        SFONDO, 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
                    )
                )
                pittore.drawPolyline(
                    QPolygonF([QPointF(*p) for p in dove])
                )  # un bordo scuro: stacca dalle ossa
                pittore.setPen(
                    QPen(
                        tinta, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
                    )
                )
                pittore.drawPolyline(QPolygonF([QPointF(*p) for p in dove]))
        pittore.setPen(QColor(168, 168, 168))
        if self.fuori_tratto:
            pittore.drawText(
                QPointF(12, 42), "il video è fuori dal tratto calcolato: questo è il fotogramma più vicino"
            )
        if self.vista != "camera":
            avviso = "fuori dal piano della corsa è il modello, non una misura"
            largo = pittore.fontMetrics().horizontalAdvance(avviso) + 20
            riquadro = QRectF(larghezza - largo - 10, altezza - 34, largo, 24)
            pittore.setPen(QColor(107, 83, 32))
            pittore.setBrush(QColor(36, 28, 12))
            pittore.drawRoundedRect(riquadro, 6, 6)
            pittore.setPen(QColor(255, 217, 160))
            pittore.drawText(riquadro, Qt.AlignmentFlag.AlignCenter, avviso)
        else:
            pittore.setPen(QColor(185, 235, 198))
            da_dove = "dal punto in cui sta la camera" if self.camera_vera is not None else "dalla camera"
            pittore.drawText(QPointF(12, altezza - 14), f"{da_dove}: quello che vedi qui è misurato")

    # ------------------------------------------------------------------- con il mouse

    def mousePressEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._premuto = evento.position()

    def mouseMoveEvent(self, evento: QMouseEvent) -> None:
        if self._premuto is None:
            return
        spostato = evento.position() - self._premuto
        self._premuto = evento.position()
        if self.vista == "camera" and self.camera_vera is not None:
            # Si comincia a ruotare da dove si guardava: dalla direzione della camera vera.
            da_dove = np.asarray(self.camera_vera, dtype=float) - self._bersaglio()
            da_dove = da_dove / max(float(np.linalg.norm(da_dove)), 1e-9)
            self.azimut = float(np.degrees(np.arctan2(da_dove[0], da_dove[2]))) % 360.0
            self.elevazione = float(np.clip(np.degrees(np.arcsin(da_dove[1])), -8.0, 88.0))
        self.azimut = (self.azimut - 0.4 * spostato.x()) % 360.0
        self.elevazione = float(np.clip(self.elevazione + 0.3 * spostato.y(), -8.0, 88.0))
        if self.vista != "libera":
            self.vista = "libera"
            if self.al_cambio_vista is not None:
                self.al_cambio_vista("libera")
        self.update()

    def mouseReleaseEvent(self, evento: QMouseEvent) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._premuto = None

    def mouseDoubleClickEvent(self, _evento: QMouseEvent) -> None:
        self.guarda("camera")

    def wheelEvent(self, evento: QWheelEvent) -> None:
        passi, self._rotella = passi_della_rotella(evento, self._rotella)
        if not passi:
            return
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.distanza = float(np.clip(self.distanza * (1.1 ** np.sign(passi)), 1.2, 14.0))
            self.update()
        elif self.al_passo is not None:
            self.al_passo(passi)


def camera_nel_modello(analisi: Analisi) -> np.ndarray | None:
    """Dove sta la camera del video nello spazio del modello, se la camera nello spazio c'è. Un atleta
    che sul piano andava all'indietro è stato girato per il modello: con lui si gira lo spazio (avanti e
    destra cambiano verso, l'alto resta)."""
    la_camera = camera(analisi)
    if la_camera is None:
        return None
    verso = -1.0 if modello_girato(analisi) else 1.0
    return la_camera.centro * [verso, 1.0, verso]


# --------------------------------------------------------------------------- accanto al video


class Pannello3D(QWidget):
    """La vista 3D con i suoi pulsanti, da mettere accanto al video: segue la sessione e il fotogramma."""

    def __init__(self, analisi: Analisi, cartella_modello: Path | None, genitore: QWidget | None = None):
        super().__init__(genitore)
        self.analisi, self.cartella_modello = analisi, cartella_modello
        self.vista = Vista3D()
        self.vista.al_cambio_vista = self._vista_cambiata
        self.pulsanti: dict[str, QPushButton] = {}
        gruppo = QButtonGroup(self)
        riga = QHBoxLayout()
        riga.setContentsMargins(8, 6, 8, 6)
        riga.setSpacing(4)
        for chiave, nome in VISTE.items():
            pulsante = QPushButton(nome)
            pulsante.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pulsante.setCheckable(True)
            pulsante.clicked.connect(lambda _=False, quale=chiave: self.vista.guarda(quale))
            gruppo.addButton(pulsante)
            riga.addWidget(pulsante)
            self.pulsanti[chiave] = pulsante
        self.pulsanti["camera"].setToolTip(
            "Di fianco, da dove riprende la camera: è il piano in cui il movimento è misurato"
        )
        self.pulsanti["libera"].setToolTip("Di tre quarti: da qui si trascina per ruotare")
        riga.addStretch(1)
        nome = QLabel("3D · modello dell'atleta")
        nome.setProperty("ruolo", "tenue")
        riga.addWidget(nome)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(0, 0, 0, 0)
        colonna.setSpacing(0)
        colonna.addLayout(riga)
        colonna.addWidget(self.vista, 1)
        self._risposta = None
        self._vista_cambiata(self.vista.vista)

    def _vista_cambiata(self, vista: str) -> None:
        self.pulsanti[vista].setChecked(True)

    def aggiorna(self, leggero: bool = False) -> None:
        """Dopo ogni modifica: scena, scelte e fotogramma. `leggero` (scorrendo il video): solo il
        fotogramma."""
        analisi, vista = self.analisi, self.vista
        scena = scena_del_modello(analisi)
        if not leggero or scena is not vista.scena:
            vista.imposta_scena(scena, self.cartella_modello, modello_girato(analisi))
            vista.opzioni = opzioni_3d()
            vista.oggetti = nello_spazio(analisi)
            vista.camera_vera = camera_nel_modello(analisi) if scena is not None else None
            risposta = analisi.scheletro
            if scena is not None and risposta is not self._risposta:
                vista.allungamenti = (risposta.lunghezze_m / risposta.in_piedi_m - 1.0).astype(np.float32)
            self._risposta = risposta if scena is not None else None
            vista.scelti = []
            if scena is not None:
                for chiave, posto in sorted(muscoli_scelti(analisi).items(), key=lambda scelto: scelto[1]):
                    for lato in LATI_DA_MOSTRARE[lato_dei_muscoli(analisi)]:
                        fasci = fasci_nel_modello(MUSCOLI[chiave], lato, scena.muscoli)
                        if fasci:
                            vista.scelti.append(
                                (np.array(fasci), COLORI_MUSCOLI[posto % len(COLORI_MUSCOLI)])
                            )
        if scena is not None and len(scena.fotogrammi):
            posto = analisi.indice - int(scena.fotogrammi[0])
            vista.fuori_tratto = not 0 <= posto < len(scena.fotogrammi)
            vista.posto = int(np.clip(posto, 0, len(scena.fotogrammi) - 1))
        vista.update()


# --------------------------------------------------------------------------- nel video esportato


class Ripresa3D:
    """La vista 3D per un video esportato: la stessa scena, le stesse scelte e la stessa inquadratura
    della vista accanto al video (o quella di partenza), fotogramma per fotogramma, della dimensione
    che serve. Disegna fuori dallo schermo, su una vista che non si mostra."""

    def __init__(self, analisi: Analisi, cartella_modello: Path | None, come: Vista3D | None = None):
        self.pannello = Pannello3D(analisi, cartella_modello)
        self.pannello.aggiorna()
        vista = self.pannello.vista
        if come is not None:
            vista.guarda(come.vista)
            vista.azimut, vista.elevazione, vista.distanza = come.azimut, come.elevazione, come.distanza
        self.scena = vista.scena

    def immagine(self, frame: int, larghezza: int, altezza: int) -> QImage:
        """Il modello nel fotogramma `frame` del video (della camera del modello)."""
        vista = self.pannello.vista
        if self.scena is not None and len(self.scena.fotogrammi):
            posto = frame - int(self.scena.fotogrammi[0])
            vista.fuori_tratto = not 0 <= posto < len(self.scena.fotogrammi)
            vista.posto = int(np.clip(posto, 0, len(self.scena.fotogrammi) - 1))
        if vista.size() != QSize(larghezza, altezza):
            vista.setMinimumSize(1, 1)
            vista.resize(larghezza, altezza)
        immagine = vista.grabFramebuffer()
        if immagine.size() != QSize(larghezza, altezza):  # uno schermo ad alta densità la fa più grande
            immagine = immagine.scaled(
                larghezza,
                altezza,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        return immagine.convertToFormat(QImage.Format.Format_RGB32)

    def chiudi(self) -> None:
        self.pannello.deleteLater()
