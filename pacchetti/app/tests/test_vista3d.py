"""La vista 3D del modello: la geometria, le scelte e il disegno, su una scena inventata di due ossa."""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QColor, QOffscreenSurface, QOpenGLContext, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tva_app.colori import COLORI_MUSCOLI
from tva_app.controllo import Analisi
from tva_app.oggetti import OggettoNelloSpazio
from tva_app.vista3d import (
    Opzioni3D,
    Ripresa3D,
    Vista3D,
    colore_dell_allungamento,
    guarda,
    imposta_opzione_3d,
    opzioni_3d,
    prospettiva,
    sullo_schermo,
)
from tva_core import solido
from tva_modello import Forma, Scena


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    contesto, superficie = QOpenGLContext(), QOffscreenSurface()
    superficie.create()
    if not contesto.create() or not contesto.makeCurrent(superficie):
        pytest.skip("su questa macchina non si può disegnare in 3D")
    contesto.doneCurrent()
    return applicazione


def _scena(k: int = 6) -> Scena:
    """Un bacino che avanza e un femore sotto, a destra, con due muscoli lungo la coscia."""
    posizioni = np.zeros((k, 2, 3), dtype=np.float32)
    posizioni[:, 0] = np.stack([np.linspace(0.0, 1.0, k), np.full(k, 0.95), np.zeros(k)], axis=1)
    posizioni[:, 1] = posizioni[:, 0] + [0.0, -0.07, 0.08]
    percorsi = np.repeat(posizioni[:, 1:2], 5, axis=1) + np.linspace([0.03, 0, 0], [0.03, -0.42, 0.0], 5)
    posto = np.hstack([np.eye(3), np.zeros((3, 1))])
    return Scena(
        np.arange(10, 10 + k), np.arange(k) / 240, ("pelvis", "femur_r"), posizioni,
        np.tile(np.eye(3, dtype=np.float32), (k, 2, 1, 1)),
        (Forma("femur_r.vtp", 1, (1.0, 1.0, 1.0), posto),),
        ("bflh_r", "recfem_r"), np.array([0, 3, 5]), percorsi.astype(np.float32), "abc",
    )  # fmt: skip


def _colori(immagine) -> set[tuple[int, int, int]]:
    return {
        immagine.pixelColor(x, y).getRgb()[:3]
        for x in range(0, immagine.width(), 2)
        for y in range(0, immagine.height(), 2)
    }


def _vicino(colori, colore: QColor, quanto: int = 40) -> bool:
    r, g, b = colore.getRgb()[:3]
    return any(abs(c[0] - r) + abs(c[1] - g) + abs(c[2] - b) < quanto for c in colori)


# --------------------------------------------------------------------------- la geometria


def test_un_punto_davanti_all_occhio_cade_in_mezzo_allo_schermo_e_uno_dietro_non_si_disegna():
    occhio, bersaglio = np.array([0.0, 1.0, 4.0]), np.array([0.0, 1.0, 0.0])
    tutto = prospettiva(32.0, 2.0, 0.1, 60.0) @ guarda(occhio, bersaglio, np.array([0.0, 1.0, 0.0]))
    punti = np.array([[0.0, 1.0, 0.0], [1.0, 1.0, 0.0], [0.0, 2.0, 0.0], [0.0, 1.0, 9.0]])
    dove, davanti = sullo_schermo(punti, tutto, 800, 400)
    assert dove[0] == pytest.approx([400, 200]) and davanti.tolist() == [True, True, True, False]
    assert dove[1][0] > 400 and dove[1][1] == pytest.approx(200)  # a destra dell'occhio va a destra
    assert dove[2][1] < 200 and dove[2][0] == pytest.approx(400)  # più in alto va in alto


def test_il_colore_dice_se_il_muscolo_e_piu_lungo_o_piu_corto_che_in_piedi():
    corto, fermo, lungo, oltre = colore_dell_allungamento(np.array([-0.15, 0.0, 0.15, 0.6]))
    assert corto[2] > corto[0] and lungo[0] > lungo[2]  # blu se è più corto, arancione se è più lungo
    assert fermo == pytest.approx([0.54, 0.54, 0.59]) and oltre == pytest.approx(
        lungo
    )  # oltre il 15% resta pieno


def test_le_scelte_della_vista_3d_restano_fra_una_volta_e_l_altra(applicazione):
    QSettings().remove("vista3d")
    assert opzioni_3d() == Opzioni3D() and not opzioni_3d().accanto and opzioni_3d().ossa
    imposta_opzione_3d("accanto", True)
    imposta_opzione_3d("ossa", False)
    assert opzioni_3d() == Opzioni3D(accanto=True, ossa=False)
    with pytest.raises(ValueError):
        imposta_opzione_3d("ologramma", True)
    QSettings().remove("vista3d")


# --------------------------------------------------------------------------- il disegno


def test_la_vista_disegna_le_ossa_i_muscoli_scelti_e_il_piano_della_corsa(applicazione):
    vista = Vista3D()
    vista.resize(480, 360)
    vuota = vista.grabFramebuffer()
    assert not vuota.isNull() and vuota.pixelColor(5, 5).getRgb()[:3] == (
        20,
        20,
        26,
    )  # lo sfondo, e una scritta
    assert not _vicino(_colori(vuota), COLORI_MUSCOLI[0]) and not _vicino(
        _colori(vuota), QColor(255, 217, 160)
    )

    scena = _scena()
    vista.imposta_scena(scena, None)  # senza le forme delle ossa: linee fra le articolazioni
    vista.scelti = [(np.array([0]), COLORI_MUSCOLI[0])]
    vista.posto = 3
    immagine = vista.grabFramebuffer()
    colori = _colori(immagine)
    assert vista.errore == "" and _vicino(colori, COLORI_MUSCOLI[0])  # il muscolo scelto, con il suo colore
    assert _vicino(colori, QColor(255, 217, 160))  # la legenda del piano della corsa

    # Tolto il piano e colorati i muscoli per quanto sono allungati: il muscolo scelto cambia colore.
    vista.opzioni = Opzioni3D(piano=False, allungamento=True, tutti=True)
    vista.allungamenti = np.full((len(scena.fotogrammi), 2), 0.15, dtype=np.float32)
    colori = _colori(vista.grabFramebuffer())
    assert not _vicino(colori, COLORI_MUSCOLI[0]) and _vicino(colori, QColor(217, 89, 38))


def test_la_vista_disegna_gli_oggetti_della_scena_e_si_possono_spegnere(applicazione):
    vista = Vista3D()
    vista.resize(480, 360)
    vista.imposta_scena(_scena(), None)
    vista.opzioni = Opzioni3D(piano=False)  # senza il piano della corsa, che è arancione anche lui
    vista.posto = 3
    arancione = QColor(255, 153, 0)

    def arancioni() -> int:
        immagine = vista.grabFramebuffer()
        vicini = 0
        for x in range(0, immagine.width(), 2):
            for y in range(0, immagine.height(), 2):
                r, g, b = immagine.pixelColor(x, y).getRgb()[:3]
                vicini += (
                    abs(r - arancione.red()) + abs(g - arancione.green()) + abs(b - arancione.blue()) < 60
                )
        return vicini

    assert arancioni() == 0
    # Un blocco sotto il bacino, a terra: il suo cuneo, con i bordi pieni e le facce velate.
    blocco = solido("blocco", {"inclinazione_gradi": 50.0})
    posto = np.array([0.6, 0.0, 0.0])
    vista.oggetti = [
        OggettoNelloSpazio(
            "blocco_davanti", "blocco davanti", blocco.triangoli + posto, blocco.spigoli + posto
        )
    ]
    assert arancioni() > 10  # i bordi
    linee, velati = vista._segmenti()
    assert len(velati) == 8 * 3 and velati[0, 6] == pytest.approx(0.32)  # le otto facce, velate
    assert (linee[:, 3:6] == [1.0, 0.6, 0.0]).all(axis=1).sum() == 9 * 2  # i nove spigoli

    vista.opzioni = Opzioni3D(piano=False, oggetti=False)
    assert arancioni() == 0 and len(vista._segmenti()[1]) == 0


def test_dalla_camera_si_guarda_dal_punto_in_cui_sta_la_camera_vera(applicazione):
    vista = Vista3D()
    vista.resize(480, 360)
    vista.imposta_scena(_scena(), None)
    vista.posto = 3
    vista.guarda("camera")
    bersaglio = vista._bersaglio()
    prova = np.array([bersaglio, np.add(bersaglio, [0.0, 1.0, 0.0])])
    di_prima, occhio = vista.matrici()
    assert occhio == pytest.approx(
        np.add(bersaglio, [0.0, 0.0, vista.distanza])
    )  # di fianco, a quattro metri
    alto_di_prima = sullo_schermo(prova, di_prima, 480, 360)[0]

    # La camera vera sta più lontana, più avanti e un po' più in alto: si guarda da lì.
    vista.camera_vera = np.array([bersaglio[0] + 1.5, 1.5, 9.0])
    da_li, occhio = vista.matrici()
    assert occhio == pytest.approx(vista.camera_vera)
    dove = sullo_schermo(prova, da_li, 480, 360)[0]
    assert dove[0] == pytest.approx([240, 180], abs=1e-6)  # il bacino resta in mezzo
    # E l'atleta resta grande com'era: un metro sopra il bacino è alto sullo schermo quasi lo stesso.
    quanto, prima = dove[0, 1] - dove[1, 1], alto_di_prima[0, 1] - alto_di_prima[1, 1]
    assert quanto == pytest.approx(prima, rel=0.05)
    # Un punto più vicino alla camera del piano della corsa: da lì si vede spostato all'indietro.
    davanti = sullo_schermo(np.array([np.add(bersaglio, [0.0, 0.0, 0.6])]), da_li, 480, 360)[0][0]
    assert davanti[0] < 240 - 3

    # Le altre viste non cambiano; trascinando si comincia a ruotare dalla direzione della camera vera.
    vista.guarda("alto")
    assert vista.matrici()[1][1] > 4
    vista.guarda("camera")
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
    QTest.mouseMove(vista, QPoint(202, 200))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=QPoint(202, 200))
    da_dove = vista.camera_vera - bersaglio
    assert vista.vista == "libera"
    assert vista.azimut == pytest.approx(np.degrees(np.arctan2(da_dove[0], da_dove[2])), abs=1.5)
    assert vista.elevazione == pytest.approx(
        np.degrees(np.arcsin(da_dove[1] / np.linalg.norm(da_dove))), abs=1.0
    )


def test_le_viste_fisse_e_il_trascinamento(applicazione):
    vista = Vista3D()
    vista.resize(480, 360)
    vista.imposta_scena(_scena(), None)
    viste = []
    vista.al_cambio_vista = viste.append
    vista.guarda("camera")
    assert (vista.azimut, vista.elevazione) == (0.0, 0.0)  # dal lato da cui l'atleta va verso destra
    _tutto, occhio = vista.matrici()
    assert occhio[2] > 3 and occhio[0] == pytest.approx(vista.scena.posizioni[0, 0, 0])  # segue il bacino
    vista.guarda("alto")
    assert vista.elevazione == 88.0
    with pytest.raises(ValueError):
        vista.guarda("da sotto")

    # Un atleta che nel video va verso sinistra: la camera sta dall'altra parte.
    vista.imposta_scena(_scena(), None, girato=True)
    vista.guarda("camera")
    assert vista.azimut == 180.0 and vista.matrici()[1][2] < -3

    # Trascinando si ruota, e la vista diventa «libera»; un doppio clic torna dalla camera.
    QTest.mousePress(vista, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
    QTest.mouseMove(vista, QPoint(260, 180))
    QTest.mouseRelease(vista, Qt.MouseButton.LeftButton, pos=QPoint(260, 180))
    assert vista.vista == "libera" and vista.azimut != 180.0 and viste[-1] == "libera"
    QTest.mouseDClick(vista, Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
    assert vista.vista == "camera" and vista.azimut == 180.0

    # La rotella scorre i fotogrammi come sul video; con Ctrl avvicina.
    passi = []
    vista.al_passo = passi.append

    def rotella(modificatori):
        return QWheelEvent(
            QPointF(100, 100), QPointF(100, 100), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
            modificatori, Qt.ScrollPhase.NoScrollPhase, False,
        )  # fmt: skip

    vista.wheelEvent(rotella(Qt.KeyboardModifier.NoModifier))
    assert len(passi) == 1 and passi[0] != 0
    distanza = vista.distanza
    vista.wheelEvent(rotella(Qt.KeyboardModifier.ControlModifier))
    assert vista.distanza != distanza and len(passi) == 1


def test_la_ripresa_per_il_video_disegna_il_fotogramma_giusto_della_misura_chiesta(
    applicazione, video_di_prova, cache
):
    analisi = Analisi.da_video(video_di_prova, **cache)
    come = Vista3D()
    come.guarda("fronte")
    come.distanza = 3.0
    ripresa = Ripresa3D(analisi, None, come)  # una sessione senza modello: la scena si mette a mano
    vista = ripresa.pannello.vista
    # L'inquadratura è quella di chi guarda la vista 3D accanto al video.
    assert (vista.vista, vista.azimut, vista.distanza) == ("fronte", 90.0, 3.0)
    ripresa.scena = _scena()  # i fotogrammi del video da 10 a 15
    vista.imposta_scena(ripresa.scena, None)
    vista.scelti = [(np.array([0]), COLORI_MUSCOLI[0])]
    immagine = ripresa.immagine(12, 400, 300)
    assert (immagine.width(), immagine.height()) == (400, 300) and vista.posto == 2 and not vista.fuori_tratto
    assert _vicino(_colori(immagine), COLORI_MUSCOLI[0])
    ripresa.immagine(40, 400, 300)  # fuori dal tratto calcolato: il fotogramma più vicino, e lo si dice
    assert vista.posto == 5 and vista.fuori_tratto
    piccola = ripresa.immagine(11, 160, 120)
    assert (piccola.width(), piccola.height()) == (160, 120) and vista.posto == 1
    ripresa.chiudi()
