"""Il modello dell'atleta dentro Tekna Lab: la richiesta dalla sessione, lo stato, il motore lanciato a
parte, il risultato accanto alla sessione; poi le curve dei muscoli per i grafici, la scheda «Muscoli»
nella finestra, i numeri nella scheda del tipo e la finestra grande «Muscoli e angoli». Il motore qui è
finto: quello vero è provato in `tva_modello`, e in fondo c'è una prova dall'inizio alla fine che gira
solo dove OpenSim c'è."""

import importlib.util
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QTabWidget

import tva_app.finestra as modulo_finestra
import tva_app.modello as modello_app
from tva_app.controllo import Analisi
from tva_app.finestra import LARGHEZZA_PANNELLO, LARGHEZZA_PANNELLO_CON_MUSCOLI, Finestra
from tva_app.modello import (
    DA_TEKNA_LAB,
    LISTE_DEI_TIPI,
    QUANTI_NEI_GRAFICI,
    CostruisciModelloCompleto,
    LavoroModello,
    Stato,
    angoli_nel_frame,
    angoli_scelti,
    cambia_lista_del_tipo,
    con_le_braccia,
    coordinata_dell_angolo,
    corsie_dei_muscoli,
    corsie_del_modello,
    descrivi_file_delle_braccia,
    descrivi_risultato,
    esporta_modello_csv,
    lato_dei_muscoli,
    lista_del_tipo,
    lista_di_partenza,
    massimi,
    metti_risultato,
    muscoli_scelti,
    preparazione,
    scegli_angolo,
    scegli_lato,
    scegli_muscolo,
    stato,
    tabella_dei_massimi,
    tratto_del_modello,
)
from tva_app.muscoli import DialogoListaDelTipo, cosa_serve, righe_dei_muscoli
from tva_app.tipo import _Lettore, scheda_del_tipo
from tva_core import Piano, applica_omografia, tipo_di_analisi
from tva_io.sintetici import genera_video
from tva_modello import ESSENZIALI, GRUPPI, MUSCOLI, Risposta, Scena, accanto_alla_sessione
from tva_modello.dove import trova_motore

_spec = importlib.util.spec_from_file_location(
    "omino_del_modello", Path(__file__).parents[2] / "modello" / "tests" / "conftest.py"
)
omino = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(omino)

FPS, FOTOGRAMMI = 240, 96
DA_METRI = np.array([[60.0, 0.0, 20.0], [0.0, -60.0, 160.0], [0.0, 0.0, 1.0]])
"""Dal piano di moto (metri, y in alto) ai pixel: 60 pixel al metro."""
AL_MARKER = {marker: punto for punto, marker in DA_TEKNA_LAB.items()}

MOTORE_FINTO = """
import sys, time
import numpy as np
from tva_modello import Forma, Richiesta, Risposta, Scena
richiesta = Richiesta.leggi(sys.argv[1])
modo = sys.argv[3]
print("AVANZAMENTO 0.000 metto in ordine i punti", flush=True)
if modo == "errore":
    print("ERRORE RKnee c'è in meno di metà dei fotogrammi", flush=True)
    sys.exit(2)
if modo == "cade":
    import os
    os.abort()
if modo == "lento":
    time.sleep(60)
n = len(richiesta.tempi_s)
print(f"AVANZAMENTO 0.500 fotogramma {n // 2} di {n}", flush=True)
# Muscoli inventati: il bicipite femorale va su e giù del 10% cinque volte al secondo, a sinistra al
# contrario; il grande gluteo ha tre fasci fermi a +2, +4 e +6%.
onda = np.sin(2 * np.pi * 5 * (richiesta.tempi_s - richiesta.tempi_s[0]))
muscoli = ("bflh_r", "bflh_l", "semiten_r", "recfem_r", "glmax1_r", "glmax2_r", "glmax3_r", "gasmed_r")
quanto = np.stack(
    [0.10 * onda, -0.10 * onda, 0.05 * onda, -0.08 * onda, 0 * onda + 0.02, 0 * onda + 0.04, 0 * onda + 0.06,
     0.03 * onda], axis=1,
)
coordinate = ("knee_angle_r", "knee_angle_l", "hip_flexion_r", "ankle_angle_r")
valori = np.tile(np.radians([60.0, 30.0, 15.0, -6.0]), (n, 1))
Risposta(
    np.arange(n), richiesta.tempi_s, {"thigh": 1.07}, coordinate, valori, np.ones(4, dtype=bool),
    muscoli, 0.40 * (1 + quanto), np.full(len(muscoli), 0.40), np.full(n, 0.01), ("una nota",),
    "motore finto", richiesta.impronta(), "2026-11-17T14:20:05", 286.4,
).scrivi(sys.argv[2])
if len(sys.argv) > 4 and modo != "senza scena":
    # La scena per il 3D: un bacino che avanza di nove metri al secondo e un femore sotto, a destra.
    tempi = richiesta.tempi_s - richiesta.tempi_s[0]
    posizioni = np.zeros((n, 2, 3), dtype=np.float32)
    posizioni[:, 0] = np.stack([9.0 * tempi, 0 * tempi + 0.95, 0 * tempi], axis=1)
    posizioni[:, 1] = posizioni[:, 0] + [0.0, -0.07, 0.08]
    percorsi = np.repeat(posizioni[:, :1], 5, axis=1) + np.linspace([0, 0, 0.05], [0, -0.45, 0.08], 5)
    posto = np.hstack([np.eye(3), np.zeros((3, 1))])
    Scena(
        np.arange(n), richiesta.tempi_s, ("pelvis", "femur_r"), posizioni,
        np.tile(np.eye(3, dtype=np.float32), (n, 2, 1, 1)),
        (Forma("r_pelvis.vtp", 0, (1.0, 1.0, 1.0), posto), Forma("femur_r.vtp", 1, (1.07,) * 3, posto)),
        ("bflh_r", "recfem_r"), np.array([0, 3, 5]), percorsi.astype(np.float32), richiesta.impronta(),
    ).scrivi(sys.argv[4])
print("AVANZAMENTO 1.000 fatto", flush=True)
"""


def _si_disegna_in_3d() -> bool:
    """Su questa macchina si può aprire un contesto OpenGL fuori schermo (come in `test_vista3d`)."""
    from PySide6.QtGui import QOffscreenSurface, QOpenGLContext

    contesto, superficie = QOpenGLContext(), QOffscreenSurface()
    superficie.create()
    return bool(contesto.create() and contesto.makeCurrent(superficie))


class MotoreFinto:
    def __init__(self, cartella: Path, modo: str = "bene") -> None:
        self.programma, self.modo = cartella / "motore_finto.py", modo
        self.programma.write_text(MOTORE_FINTO, encoding="utf-8")

    def comando(self, richiesta: Path, risposta: Path, scena: Path | None = None) -> list[str]:
        comando = [sys.executable, str(self.programma), str(richiesta), str(risposta), self.modo]
        return comando if scena is None else [*comando, str(scena)]

    def ambiente(self) -> dict[str, str]:
        return dict(os.environ)


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


@pytest.fixture
def analisi(tmp_path) -> Analisi:
    """Una sessione con l'omino che corre: piano di moto calibrato, punti del corpo in ogni fotogramma."""
    video = genera_video(
        tmp_path / "corsa.mov", [i * 375 for i in range(FOTOGRAMMI)], larghezza=320, altezza=180
    )
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    segni = {
        "A0": (0, 0),
        "A1": (0, 1),
        "A2": (0, 2),
        "B0": (3, 0),
        "B1": (3, 1),
        "B2": (3, 2),
        "C": (1.5, 1),
    }
    for nome, reale in segni.items():
        analisi.aggiungi_punto_libero(nome, fisso=True)
        analisi.punto_corrente = nome
        analisi.tocca(*applica_omografia(DA_METRI, [reale])[0])
    analisi.imposta_calibrazione(Piano.MOTO, [(n, *r, n == "C") for n, r in segni.items()])
    return analisi


def _metti_i_punti(analisi: Analisi, salta: tuple[str, ...] = ()) -> None:
    fotogrammi = [omino.omino(i / FPS) for i in range(FOTOGRAMMI)]
    for marker, punto in AL_MARKER.items():
        if punto in salta or marker not in fotogrammi[0]:
            continue
        pixel = applica_omografia(DA_METRI, [f[marker] for f in fotogrammi])
        analisi.applica_inseguimento(punto, list(range(FOTOGRAMMI)), [tuple(p) for p in pixel], "prova")


def _aspetta(lavoro: LavoroModello, secondi: float = 30.0) -> tuple[Risposta | None, str, list]:
    arrivati, avanzamenti = [], []
    lavoro.finito.connect(lambda risposta, errore: arrivati.append((risposta, errore)))
    lavoro.avanzamento.connect(lambda quanto, cosa: avanzamenti.append((quanto, cosa)))
    lavoro.avvia()
    fine = time.monotonic() + secondi
    while not arrivati and time.monotonic() < fine:
        QApplication.processEvents()
        time.sleep(0.01)
    assert arrivati, "il motore non ha finito in tempo"
    return (*arrivati[0], avanzamenti)


# --------------------------------------------------------------------------- la richiesta e lo stato


def test_senza_calibrazione_o_senza_punti_dice_che_cosa_manca(tmp_path, video_di_prova, cache):
    nuda = Analisi.da_video(video_di_prova, **cache)
    pronta = preparazione(nuda)
    assert pronta.richiesta is None and stato(nuda) is Stato.MANCA
    assert pronta.mancano[0] == "la calibrazione del piano di moto"
    assert pronta.mancano[1].startswith("i punti del corpo: spalla sx, spalla dx, anca sx")


def test_i_punti_essenziali_servono_tutti(analisi):
    _metti_i_punti(analisi, salta=("ginocchio sx",))
    pronta = preparazione(analisi)
    assert pronta.richiesta is None and pronta.mancano == ("i punti del corpo: ginocchio sx",)


def test_la_richiesta_porta_i_punti_in_metri_con_i_nomi_del_modello(analisi):
    _metti_i_punti(analisi)
    pronta = preparazione(analisi)
    richiesta = pronta.richiesta
    assert pronta.mancano == () and stato(analisi) is Stato.DA_CALCOLARE
    assert set(ESSENZIALI) <= set(richiesta.marker) and "Head" in richiesta.marker
    assert richiesta.punti_m.shape == (FOTOGRAMMI, len(richiesta.marker), 2)
    assert richiesta.tempi_s == pytest.approx(np.arange(FOTOGRAMMI) / FPS)
    # I pixel sono tornati i metri dell'omino, sul piano calibrato.
    vero = np.array([omino.omino(i / FPS)["RKnee"] for i in range(FOTOGRAMMI)])
    assert richiesta.punti_m[:, richiesta.marker.index("RKnee")] == pytest.approx(vero, abs=1e-6)
    # Senza la massa in anagrafica se ne suppone una, e lo si dice.
    assert richiesta.massa_kg == 70.0 and "massa dell'atleta non registrata" in pronta.note[0]
    assert preparazione(analisi) is pronta  # finché la sessione non cambia non si rifà


def test_un_atleta_che_va_all_indietro_sul_piano_viene_girato(analisi):
    fotogrammi = [omino.omino(i / FPS) for i in range(FOTOGRAMMI)]
    for marker, punto in AL_MARKER.items():
        if marker in fotogrammi[0]:
            metri = np.array([f[marker] for f in fotogrammi]) * [-1, 1] + [5, 0]  # corre verso le x negative
            pixel = applica_omografia(DA_METRI, metri)
            analisi.applica_inseguimento(punto, list(range(FOTOGRAMMI)), [tuple(p) for p in pixel], "prova")
    pronta = preparazione(analisi)
    bacino = pronta.richiesta.punti_m[:, pronta.richiesta.marker.index("RHip"), 0]
    assert bacino[-1] > bacino[0] and "l'ho girato" in pronta.note[0]


# --------------------------------------------------------------------------- il motore, a parte


def test_il_motore_lavora_a_parte_e_il_risultato_resta_accanto_alla_sessione(applicazione, analisi, tmp_path):
    _metti_i_punti(analisi)
    richiesta = preparazione(analisi).richiesta
    risposta, errore, avanzamenti = _aspetta(LavoroModello(MotoreFinto(tmp_path), richiesta))
    assert errore == "" and risposta.motore == "motore finto" and risposta.note == ("una nota",)
    assert avanzamenti[0] == (0.0, "metto in ordine i punti") and avanzamenti[-1] == (1.0, "fatto")

    analisi.scheletro = risposta
    assert stato(analisi) is Stato.CALCOLATO
    file = analisi.salva(tmp_path / "corsa.tva.json")
    assert accanto_alla_sessione(file).is_file()
    riaperta = Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache")
    assert riaperta.scheletro.impronta == richiesta.impronta() and stato(riaperta) is Stato.CALCOLATO
    assert riaperta.scena3d is None  # salvato senza la scena: il 3D non c'è, il resto sì

    # Un punto spostato: il risultato c'è ancora, ma non è più quello di questi punti.
    riaperta.vai(10)
    riaperta.punto_corrente = "ginocchio dx"
    riaperta.tocca(100.0, 100.0)
    assert stato(riaperta) is Stato.DA_RIFARE

    # Un file accanto rovinato non impedisce di aprire la sessione.
    accanto_alla_sessione(file).write_bytes(b"non sono un risultato")
    assert Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache").scheletro is None


def test_se_il_motore_dice_perche_non_riesce_lo_si_legge(applicazione, analisi, tmp_path):
    _metti_i_punti(analisi)
    lavoro = LavoroModello(MotoreFinto(tmp_path, "errore"), preparazione(analisi).richiesta)
    risposta, errore, _ = _aspetta(lavoro)
    assert risposta is None and errore == "RKnee c'è in meno di metà dei fotogrammi"


def test_se_il_motore_cade_tekna_lab_resta_in_piedi(applicazione, analisi, tmp_path):
    _metti_i_punti(analisi)
    lavoro = LavoroModello(MotoreFinto(tmp_path, "cade"), preparazione(analisi).richiesta)
    risposta, errore, _ = _aspetta(lavoro)
    assert risposta is None and errore.startswith("il motore si è chiuso da solo")
    assert not lavoro.in_corso and analisi.scheletro is None


def test_il_motore_si_puo_fermare_e_uno_che_non_parte_lo_dice(applicazione, analisi, tmp_path):
    _metti_i_punti(analisi)
    richiesta = preparazione(analisi).richiesta
    lavoro = LavoroModello(MotoreFinto(tmp_path, "lento"), richiesta)
    arrivati = []
    lavoro.finito.connect(lambda risposta, errore: arrivati.append((risposta, errore)))
    lavoro.avvia()
    fine = time.monotonic() + 10
    while lavoro._processo.state() != lavoro._processo.ProcessState.Running and time.monotonic() < fine:
        QApplication.processEvents()
    lavoro.ferma()
    while not arrivati and time.monotonic() < fine:
        QApplication.processEvents()
    assert arrivati == [(None, "")]  # fermato: non è un errore

    assente = MotoreFinto(tmp_path)
    assente.comando = lambda richiesta, risposta, scena=None: [str(tmp_path / "non-c-e"), str(richiesta)]
    risposta, errore, _ = _aspetta(LavoroModello(assente, richiesta))
    assert risposta is None and errore.startswith("il motore non parte")


def test_la_scena_per_il_3d_arriva_con_il_risultato_e_si_salva_con_la_sessione(
    applicazione, analisi, tmp_path
):
    _metti_i_punti(analisi)
    pronta = preparazione(analisi)
    lavoro = LavoroModello(MotoreFinto(tmp_path), pronta.richiesta)
    risposta, errore, _ = _aspetta(lavoro)
    assert errore == "" and lavoro.scena is not None and lavoro.scena.impronta == risposta.impronta
    assert not pronta.girato and modello_app.scena_del_modello(analisi) is None
    metti_risultato(analisi, risposta, scena=lavoro.scena, girato=pronta.girato)
    scena = modello_app.scena_del_modello(analisi)
    assert scena.corpi == ("pelvis", "femur_r") and not modello_app.modello_girato(analisi)

    file = analisi.salva(tmp_path / "corsa.tva.json")
    assert accanto_alla_sessione(file, "scena").is_file()
    riaperta = Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache")
    assert modello_app.scena_del_modello(riaperta).posizioni == pytest.approx(scena.posizioni)
    # Una scena di un altro calcolo non vale: la sessione si apre, senza 3D.
    Scena(**{**scena.__dict__, "impronta": "di un altro calcolo"}).scrivi(
        accanto_alla_sessione(file, "scena")
    )
    altra = Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache")
    assert altra.scheletro is not None and altra.scena3d is None

    # Un motore che non scrive la scena dà lo stesso il risultato: senza 3D.
    lavoro = LavoroModello(MotoreFinto(tmp_path, "senza scena"), pronta.richiesta)
    risposta, errore, _ = _aspetta(lavoro)
    assert errore == "" and risposta is not None and lavoro.scena is None


def test_il_modello_si_riporta_sul_video_con_la_calibrazione(applicazione, analisi, tmp_path):
    _metti_i_punti(analisi)
    pronta = preparazione(analisi)
    lavoro = LavoroModello(MotoreFinto(tmp_path), pronta.richiesta)
    risposta, _errore, _ = _aspetta(lavoro)
    assert modello_app.modello_sul_video(analisi) is None  # senza il modello non c'è niente da disegnare
    metti_risultato(analisi, risposta, scena=lavoro.scena)

    sopra = modello_app.modello_sul_video(analisi, 12)
    # Il motore finto: il bacino a 9 metri al secondo e a 0,95 di altezza, l'anca destra 7 centimetri
    # sotto. Sul video un metro sono 60 pixel, da (20, 160), con le y che scendono.
    (bacino,) = sopra.ossa
    atteso = np.array([[20 + 60 * 0.45, 160 - 60 * 0.88], [20 + 60 * 0.45, 160 - 60 * 0.95]])
    assert bacino == pytest.approx(atteso, abs=0.3)
    assert sopra.testa is None and not sopra.vecchio  # la scena finta non ha la testa
    # I muscoli scelti che la scena ha: il bicipite femorale e il retto femorale, con il loro colore.
    assert [colore for _, colore in sopra.muscoli] == [0, 2]
    dietro = sopra.muscoli[0][0]
    assert dietro.shape == (3, 2) and dietro[0] == pytest.approx([20 + 60 * 0.45, 160 - 60 * 0.95], abs=0.3)

    assert modello_app.modello_sul_video(analisi, 500) is None  # un fotogramma che il modello non ha
    analisi.vai(12)
    assert modello_app.modello_sul_video(analisi).ossa[0] == pytest.approx(bacino)  # di suo, quello corrente

    # Un atleta che sul piano andava all'indietro è stato girato per il modello: sul video torna com'era.
    metti_risultato(analisi, risposta, scena=lavoro.scena, girato=True)
    girato = modello_app.modello_sul_video(analisi, 12).ossa[0]
    assert girato[1] == pytest.approx([20 - 60 * 0.45, 160 - 60 * 0.95], abs=0.3)

    # Un punto spostato: il modello si disegna ancora, tratteggiato, perché è da rifare.
    analisi.punto_corrente = "ginocchio dx"
    analisi.tocca(100.0, 100.0)
    assert modello_app.modello_sul_video(analisi, 12).vecchio


# --------------------------------------------------------------------------- le curve dei muscoli


def _calcolato(analisi: Analisi, tmp_path: Path) -> Risposta:
    """La sessione con i punti e il risultato del motore finto."""
    _metti_i_punti(analisi)
    risposta, errore, _ = _aspetta(LavoroModello(MotoreFinto(tmp_path), preparazione(analisi).richiesta))
    assert errore == ""
    metti_risultato(analisi, risposta)
    return risposta


def _tre_muscoli(analisi: Analisi) -> None:
    """Nei grafici tre muscoli soli, scelti: le prove delle curve e dei colori non dipendono dalla lista del
    tipo, che ha le sue prove."""
    analisi.sessione.presentazione["muscoli"] = {"scelti": {"bflh": 0, "semiten": 1, "recfem": 2}}


def _appoggi_dx(analisi: Analisi, contatti: tuple[int, ...], durata: int = 8) -> None:
    for contatto in contatti:
        analisi.vai(contatto)
        analisi.aggiungi_evento("contatto dx")
        analisi.vai(contatto + durata)
        analisi.aggiungi_evento("stacco dx")
    analisi.vai(0)


def test_i_muscoli_scelti_diventano_una_corsia_dei_grafici(applicazione, analisi, tmp_path):
    _tre_muscoli(analisi)
    assert lato_dei_muscoli(analisi) == "dx"
    assert corsie_dei_muscoli(analisi) == []  # senza il modello, niente curve
    _calcolato(analisi, tmp_path)
    assert stato(analisi) is Stato.CALCOLATO
    (corsia,) = corsie_dei_muscoli(analisi)
    assert corsia.titolo == "modello · muscoli dx" and corsia.unita == "% in più che in piedi"
    assert corsia.con_segno and not corsia.velata
    assert [(c.tipo, c.nome) for c in corsia.curve] == [
        ("m0", "bicipite femorale, capo lungo"),
        ("m1", "semitendinoso"),
        ("m2", "retto femorale"),
    ]
    dietro = corsia.curve[0]
    assert dietro.tempi_s == pytest.approx(np.arange(FOTOGRAMMI) / FPS)
    assert dietro.valori.max() == pytest.approx(10.0) and dietro.valori.min() == pytest.approx(-10.0)
    # Senza contatti segnati: un pallino solo per curva, al massimo di tutto il tratto.
    assert [(round(t * FPS), testo, tipo) for t, _, testo, tipo in corsia.segni] == [
        (12, "+10.0%", "m0"),
        (12, "+5.0%", "m1"),
        (36, "+8.0%", "m2"),
    ]


def test_con_i_contatti_c_e_un_massimo_per_ogni_ciclo_del_passo(applicazione, analisi, tmp_path):
    _calcolato(analisi, tmp_path)
    _appoggi_dx(analisi, (0, 40, 80))
    trovati = massimi(analisi, "bflh", "dx")
    assert [m.fotogramma for m in trovati] == [12, 60]  # uno fra il primo e il secondo contatto, uno dopo
    assert all(m.intero for m in trovati)  # tutti e due fra due contatti dello stesso piede
    assert [m.valore for m in trovati] == pytest.approx([10.0, 10.0])
    assert trovati[0].istante_s == pytest.approx(12 / FPS)
    (corsia,) = corsie_dei_muscoli(analisi)
    assert sum(tipo == "m0" for *_, tipo in corsia.segni) == 2


def test_ogni_muscolo_tiene_il_suo_colore_e_nei_grafici_ne_stanno_sei(applicazione, analisi, tmp_path):
    _calcolato(analisi, tmp_path)
    _tre_muscoli(analisi)
    assert scegli_muscolo(analisi, "glmax", True) and muscoli_scelti(analisi)["glmax"] == 3
    (corsia,) = corsie_dei_muscoli(analisi)
    assert corsia.curve[3].nome == "grande gluteo" and corsia.curve[3].valori == pytest.approx(4.0)
    # Tolto un muscolo, gli altri non cambiano colore; il prossimo prende quello rimasto libero.
    scegli_muscolo(analisi, "semiten", False)
    assert muscoli_scelti(analisi) == {"bflh": 0, "recfem": 2, "glmax": 3}
    assert scegli_muscolo(analisi, "gasmed", True) and muscoli_scelti(analisi)["gasmed"] == 1
    for chiave in ("psoas", "soleus"):
        assert scegli_muscolo(analisi, chiave, True)
    assert len(muscoli_scelti(analisi)) == QUANTI_NEI_GRAFICI == 6
    assert not scegli_muscolo(analisi, "vaslat", True) and "vaslat" not in muscoli_scelti(analisi)
    # Quelli scelti fuori dalla lista del tipo stanno in elenco anche loro, dopo.
    assert righe_dei_muscoli(analisi) == [*lista_del_tipo("libera"), "soleus"]


def test_il_lato_si_sceglie_e_con_tutti_e_due_le_corsie_sono_due(applicazione, analisi, tmp_path):
    _calcolato(analisi, tmp_path)
    scegli_lato(analisi, "entrambi")
    destra, sinistra = corsie_dei_muscoli(analisi)
    assert (destra.titolo, sinistra.titolo) == ("modello · muscoli dx", "modello · muscoli sx")
    # Il motore finto a sinistra ha solo il bicipite femorale, che va al contrario; il colore è lo stesso.
    assert [(c.tipo, c.nome) for c in sinistra.curve] == [("m0", "bicipite femorale, capo lungo")]
    assert sinistra.curve[0].valori == pytest.approx(-destra.curve[0].valori, abs=1e-4)
    with pytest.raises(ValueError):
        scegli_lato(analisi, "in mezzo")


def test_se_i_punti_cambiano_le_curve_restano_ma_velate(applicazione, analisi, tmp_path):
    _calcolato(analisi, tmp_path)
    analisi.vai(10)
    analisi.punto_corrente = "ginocchio dx"
    analisi.tocca(100.0, 100.0)
    assert stato(analisi) is Stato.DA_RIFARE
    (corsia,) = corsie_dei_muscoli(analisi)
    assert corsia.velata and corsia.titolo == "modello · muscoli dx · da rifare"


def test_il_modello_e_della_camera_su_cui_e_stato_calcolato(applicazione, analisi, tmp_path):
    _calcolato(analisi, tmp_path)
    prima = analisi.id_video
    altra = genera_video(tmp_path / "altra.mov", [i * 375 for i in range(40)], larghezza=320, altezza=180)
    seconda = analisi.aggiungi_video(altra)
    analisi.scegli_video(seconda)
    assert stato(analisi) is Stato.ALTRA_CAMERA and corsie_dei_muscoli(analisi) == []
    assert angoli_nel_frame(analisi) == {} and massimi(analisi, "bflh", "dx") == ()
    analisi.scegli_video(prima)
    assert stato(analisi) is Stato.CALCOLATO and len(corsie_dei_muscoli(analisi)) == 1


def test_gli_angoli_del_modello_nel_fotogramma(applicazione, analisi, tmp_path):
    assert angoli_nel_frame(analisi) == {}
    _calcolato(analisi, tmp_path)
    assert angoli_nel_frame(analisi, 5) == pytest.approx(
        {("anca", "dx"): 15.0, ("ginocchio", "dx"): 60.0, ("ginocchio", "sx"): 30.0, ("caviglia", "dx"): -6.0}
    )


def test_il_risultato_dice_quando_in_quanto_tempo_e_quanto_combacia(applicazione, analisi, tmp_path):
    risposta = _calcolato(analisi, tmp_path)
    assert descrivi_risultato(risposta, datetime(2026, 11, 17, 18, 0)) == (
        "Calcolato oggi alle 14:20 · 4 min 46 s · 96 fotogrammi · in media il modello dista dai punti 1.0 cm"
    )
    assert descrivi_risultato(risposta, datetime(2026, 11, 20)).startswith(
        "Calcolato il 17/11/2026 alle 14:20"
    )


def test_che_cosa_serve_al_calcolo_si_legge_riga_per_riga(tmp_path, analisi, video_di_prova, cache):
    nuda = Analisi.da_video(video_di_prova, **cache)
    assert cosa_serve(nuda) == [
        (False, "punti del corpo: mancano " + preparazione(nuda).mancano[1].split(": ", 1)[1]),
        (False, "piano della corsa da calibrare (passo Scena)"),
        (None, "massa dell'atleta non registrata: uso 70 kg"),
    ]
    _metti_i_punti(analisi)
    assert cosa_serve(analisi) == [
        (True, f"punti del corpo · {FOTOGRAMMI} fotogrammi"),
        (True, "piano della corsa calibrato"),
        (None, "massa dell'atleta non registrata: uso 70 kg"),
    ]


# --------------------------------------------------------------------------- per la finestra grande


def test_ogni_angolo_del_modello_ha_il_suo_colore():
    """Anche spalla e gomito: senza un colore la finestra grande non si disegnava."""
    from tva_app.colori import COLORI_FRECCE
    from tva_app.modello import ANGOLI_DEL_MODELLO, TIPO_ANGOLO

    colori = [COLORI_FRECCE[f"{TIPO_ANGOLO}{posto}"].name() for posto in range(len(ANGOLI_DEL_MODELLO))]
    assert len(set(colori)) == len(ANGOLI_DEL_MODELLO)


def test_le_corsie_della_finestra_grande_lunghezza_velocita_e_angoli(applicazione, analisi, tmp_path):
    assert corsie_del_modello(analisi) == [] and tratto_del_modello(analisi) is None
    _calcolato(analisi, tmp_path)
    _tre_muscoli(analisi)
    assert tratto_del_modello(analisi) == pytest.approx((0.0, (FOTOGRAMMI - 1) / FPS))
    lunghezza, velocita, angoli = corsie_del_modello(analisi)
    assert lunghezza == corsie_dei_muscoli(analisi)[0]
    assert (velocita.titolo, velocita.unita) == ("modello · velocità di allungamento dx", "% al secondo")
    assert [c.tipo for c in velocita.curve] == ["m0", "m1", "m2"] and velocita.con_segno
    # Il bicipite femorale finto va su e giù del 10% cinque volte al secondo: la sua velocità arriva a
    # 10 · 2π · 5 = 314 % al secondo, un filo meno per la lisciatura.
    assert np.nanmax(velocita.curve[0].valori) == pytest.approx(314.2, rel=0.03)
    assert velocita.curve[0].valori[12] == pytest.approx(0.0, abs=5.0)  # al massimo della lunghezza è ferma
    assert (angoli.titolo, angoli.unita) == ("modello · angoli dx", "gradi")
    assert [(c.tipo, c.nome) for c in angoli.curve] == [("g0", "anca"), ("g1", "ginocchio")]
    assert angoli.curve[1].valori == pytest.approx(60.0)

    # Gli angoli da mostrare si scelgono; il colore è dell'angolo, non del suo posto in elenco.
    assert angoli_scelti(analisi) == ("anca", "ginocchio")
    scegli_angolo(analisi, "caviglia", True)
    scegli_angolo(analisi, "anca", False)
    assert angoli_scelti(analisi) == ("ginocchio", "caviglia")
    assert [(c.tipo, c.nome) for c in corsie_del_modello(analisi)[2].curve] == [
        ("g1", "ginocchio"),
        ("g2", "caviglia"),
    ]
    with pytest.raises(ValueError):
        scegli_angolo(analisi, "polso", True)
    for nome in ("ginocchio", "caviglia"):
        scegli_angolo(analisi, nome, False)
    assert [c.titolo.split(" · ")[1] for c in corsie_del_modello(analisi)] == [
        "muscoli dx",
        "velocità di allungamento dx",
    ]  # nessun angolo scelto: la corsia non c'è

    # Con tutti e due i lati le corsie raddoppiano, a coppie.
    scegli_angolo(analisi, "ginocchio", True)
    scegli_lato(analisi, "entrambi")
    assert [c.titolo.removeprefix("modello · ") for c in corsie_del_modello(analisi)] == [
        "muscoli dx",
        "muscoli sx",
        "velocità di allungamento dx",
        "velocità di allungamento sx",
        "angoli dx",
        "angoli sx",
    ]


def test_la_tabella_dei_massimi_e_le_curve_in_csv(applicazione, analisi, tmp_path):
    assert tabella_dei_massimi(analisi) == []
    with pytest.raises(ValueError):
        esporta_modello_csv(analisi, tmp_path / "niente.csv")
    _calcolato(analisi, tmp_path)
    _tre_muscoli(analisi)
    righe = tabella_dei_massimi(analisi)
    assert [(r.chiave, r.lato, r.posto) for r in righe] == [
        ("bflh", "dx", 0),
        ("semiten", "dx", 1),
        ("recfem", "dx", 2),
    ]
    assert [r.massimo.valore for r in righe] == pytest.approx([10.0, 5.0, 8.0], abs=1e-3)
    assert [r.quando for r in righe] == [None, None, None]  # senza contatti non si dice quando
    assert [r.velocita for r in righe] == pytest.approx([314.2, 157.1, 251.3], rel=0.03)
    _appoggi_dx(analisi, (16, 64))
    assert [r.quando for r in tabella_dei_massimi(analisi)] == [
        "15 ms prima del contatto",
        "15 ms prima del contatto",
        "52 ms dopo lo stacco",
    ]

    file = tmp_path / "muscoli.csv"
    assert esporta_modello_csv(analisi, file) == FOTOGRAMMI
    testa, prima, *_ = file.read_text(encoding="utf-8-sig").splitlines()
    assert testa.split(";") == [
        "frame",
        "tempo_ms",
        "bicipite femorale, capo lungo dx (% in più che in piedi)",
        "bicipite femorale, capo lungo dx (% al secondo)",
        "semitendinoso dx (% in più che in piedi)",
        "semitendinoso dx (% al secondo)",
        "retto femorale dx (% in più che in piedi)",
        "retto femorale dx (% al secondo)",
        "anca dx (gradi)",
        "ginocchio dx (gradi)",
    ]
    celle = prima.split(";")
    assert celle[:3] == ["1", "0,000", "0,000"] and celle[-2:] == ["15,000", "60,000"]
    assert len(file.read_text(encoding="utf-8-sig").splitlines()) == FOTOGRAMMI + 1


# --------------------------------------------------------------------------- nella scheda del tipo


def _gruppo_dei_muscoli(analisi: Analisi, con_il_modello: bool = True) -> list[tuple[str, str, str]]:
    """Le righe del gruppo «Muscoli, dal modello»: nome, valore, che cosa manca."""
    gruppi = dict(scheda_del_tipo(analisi, con_il_modello))
    return [(r.nome or r.nota, r.valore, r.manca) for r in gruppi.get("Muscoli, dal modello", [])]


def test_i_muscoli_dei_tipi_sono_muscoli_del_modello():
    for chiave in ("blocchi", "corsa"):
        gruppi = [g for g in tipo_di_analisi(chiave).scheda if g.dal_modello]
        assert len(gruppi) == 1 and gruppi[0].titolo == "Muscoli, dal modello"
        assert all(voce.muscolo in MUSCOLI for voce in gruppi[0].voci)


def test_nella_scheda_della_corsa_i_muscoli_che_contano(applicazione, analisi, tmp_path):
    analisi.imposta_tipo_analisi("corsa")
    assert _gruppo_dei_muscoli(analisi, con_il_modello=False) == []  # un PC senza motore: la scheda di prima
    # Dove il modello si può calcolare ma non c'è ancora, la scheda lo dice e rimanda alla scheda Muscoli.
    (manca,) = dict(scheda_del_tipo(analisi, True))["Muscoli, dal modello"]
    assert (manca.nome, manca.manca) == ("modello dell'atleta", "serve il modello")
    assert manca.collegamento == "calcolalo nella scheda Muscoli"

    _calcolato(analisi, tmp_path)
    # Senza appoggi il massimo c'è, ma non si può dire quando cade rispetto al piede.
    assert _gruppo_dei_muscoli(analisi)[:2] == [
        ("bicipite femorale: massimo", "+10.0%", ""),
        ("quando", "", "servono due contatti del piede dx"),
    ]
    _appoggi_dx(analisi, (16, 64))  # il piede destro tocca quattro fotogrammi dopo ogni massimo
    assert _gruppo_dei_muscoli(analisi, con_il_modello=False) == [  # il modello c'è: si legge comunque
        ("bicipite femorale: massimo", "+10.0%", ""),
        ("quando", "15 ms prima del contatto dx", ""),
        ("destra e sinistra", "dx +10.0% · sx +10.0%", ""),
        ("retto femorale: massimo", "+8.0%", ""),
        ("quando", "52 ms dopo lo stacco dx", ""),
        ("Allungamento in percento della lunghezza in piedi. Solo nel piano della corsa.", "", ""),
    ]

    # Un punto spostato: i numeri restano, con scritto che il modello è da rifare.
    analisi.vai(10)
    analisi.punto_corrente = "ginocchio dx"
    analisi.tocca(100.0, 100.0)
    assert ("modello dell'atleta", "", "da rifare") in _gruppo_dei_muscoli(analisi)
    assert _gruppo_dei_muscoli(analisi)[0][1] == "+10.0%"


def test_il_momento_si_dice_rispetto_all_evento_piu_vicino_dello_stesso_piede(
    applicazione, analisi, tmp_path
):
    _calcolato(analisi, tmp_path)
    assert modello_app.quando_dal_piede(analisi, 20, "dx") is None  # nessun appoggio di quel piede
    _appoggi_dx(analisi, (16, 64))  # contatti a 16 e 64, stacchi a 24 e 72
    quando = modello_app.quando_dal_piede
    # L'istante di un evento sta a metà fra il fotogramma in cui è segnato e quello prima.
    assert quando(analisi, 16, "dx") == "al contatto" == quando(analisi, 15, "dx")
    assert quando(analisi, 72, "dx") == "allo stacco"
    assert quando(analisi, 18, "dx") == "10 ms dopo il contatto"  # due fotogrammi e mezzo a 240 al secondo
    assert quando(analisi, 22, "dx") == "6 ms prima dello stacco"
    assert quando(analisi, 60, "dx") == "15 ms prima del contatto"
    assert quando(analisi, 20, "sx") is None
    assert modello_app.allungamento_nel_frame(analisi, "bflh", "dx", 12) == pytest.approx(10.0, abs=1e-4)
    assert modello_app.allungamento_nel_frame(analisi, "bflh", "dx", 500) is None  # lì il modello non c'è
    assert modello_app.allungamento_nel_frame(analisi, "psoas", "dx", 12) is None  # il motore finto non lo dà


def test_nella_scheda_della_partenza_i_muscoli_nei_pronti_e_all_uscita(applicazione, analisi, tmp_path):
    analisi.imposta_tipo_analisi("blocchi")
    _calcolato(analisi, tmp_path)
    nomi = ("bicipite femorale nei «pronti»", "bicipite femorale all'uscita")
    assert _gruppo_dei_muscoli(analisi)[:2] == [
        (nomi[0], "", "manca «pronti»"),
        (nomi[1], "", "manca uscita"),
    ]
    analisi.vai(5)
    analisi.aggiungi_evento("pronti")
    assert _gruppo_dei_muscoli(analisi)[1] == (nomi[1], "", "manca uscita")
    analisi.vai(30)
    analisi.aggiungi_evento("uscita dai blocchi")

    # Le due gambe sono quelle dei «pronti», anche all'uscita. Il motore finto: a destra +10·onda, a
    # sinistra il contrario.
    davanti, _ = _Lettore(analisi, tipo_di_analisi("blocchi"))._lato_davanti(5)
    segno = 1 if davanti == "dx" else -1
    onda = [10 * segno * np.sin(2 * np.pi * 5 * frame / FPS) for frame in (5, 30)]
    assert _gruppo_dei_muscoli(analisi)[:2] == [
        (nomi[0], f"davanti {onda[0]:+.1f}% · dietro {-onda[0]:+.1f}%", ""),
        (nomi[1], f"davanti {onda[1]:+.1f}% · dietro {-onda[1]:+.1f}%", ""),
    ]


def test_il_modello_di_un_altra_camera_non_da_numeri_alla_scheda(applicazione, analisi, tmp_path):
    analisi.imposta_tipo_analisi("corsa")
    _calcolato(analisi, tmp_path)
    altra = genera_video(tmp_path / "altra.mov", [i * 375 for i in range(40)], larghezza=320, altezza=180)
    analisi.scegli_video(analisi.aggiungi_video(altra))
    assert _gruppo_dei_muscoli(analisi) == [("modello dell'atleta", "", "è di un'altra camera")]


# --------------------------------------------------------------------------- la scheda Muscoli


def _attendi(condizione, secondi=20.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        QApplication.processEvents()
        if condizione():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def finestra(applicazione, analisi, tmp_path):
    QSettings().setValue("vista/passo", "analizza")
    QSettings().remove("vista3d")  # le scelte della vista 3D sono di chi usa il programma: si riparte da capo
    _metti_i_punti(analisi)
    finestra = Finestra(analisi, cartella_proxy=tmp_path / "proxy")
    finestra.motore_modello, finestra.python_del_modello = MotoreFinto(tmp_path), True
    finestra.cartella_opensim = tmp_path / "opensim"
    finestra.resize(1500, 900)
    finestra.show()
    assert _attendi(lambda: finestra.vista.tap_possibile)
    finestra._aggiorna()
    yield finestra
    finestra.analisi.modificata = False
    finestra.close()


def _apri_muscoli(finestra) -> QTabWidget:
    finestra._scegli_passo("analizza")
    schede = finestra.pagine.currentWidget()
    nomi = [schede.tabText(i) for i in range(schede.count())]
    assert nomi == ["Misure", "Disegni", "Confronto", "Forze", "Vettori", "Muscoli", "Cronometri"]
    schede.setCurrentIndex(nomi.index("Muscoli"))
    assert _attendi(finestra.scheda_muscoli.isVisible)
    return schede


def test_dalla_scheda_muscoli_si_calcola_il_modello_e_le_curve_vanno_nei_grafici(finestra):
    analisi, scheda = finestra.analisi, finestra.scheda_muscoli
    schede = _apri_muscoli(finestra)
    assert schede.isTabVisible(schede.currentIndex())
    assert finestra.pannello_dei_passi.minimumWidth() == LARGHEZZA_PANNELLO_CON_MUSCOLI
    assert "da calcolare" in scheda.segno_stato.text() and "✓" in scheda.serve.text()
    assert scheda.calcola.isVisible() and scheda.calcola.isEnabled() and scheda.calcola.text() == "Calcola"
    assert not scheda.ferma.isVisible() and not scheda.scarica.isVisible() and not scheda.barra.isVisible()
    assert not scheda.riquadro_angoli.isVisible() and not finestra.grafici.isVisible()
    assert scheda._valori["bflh"].text() == "—" and not scheda._valori["bflh"].isEnabled()

    scheda.calcola.click()
    assert finestra.lavoro_modello is not None and scheda.ferma.isVisible() and not scheda.calcola.isVisible()
    assert "sto calcolando" in scheda.segno_stato.text() and scheda.barra.isVisible()
    assert _attendi(lambda: finestra.lavoro_modello is None)
    assert analisi.scheletro is not None and stato(analisi) is Stato.CALCOLATO and analisi.modificata
    assert "✓ calcolato" in scheda.segno_stato.text() and scheda.calcola.text() == "Rifai"
    assert "4 min 46 s" in scheda.esito.text() and "Una nota" in scheda.esito.text()
    assert not scheda.barra.isVisible() and not scheda.ferma.isVisible()

    # Le curve sono sotto il video, e si disegnano.
    assert finestra.grafici.isVisible()
    assert not finestra.grafici.grab().isNull()
    # Accanto a ogni muscolo il suo massimo: un clic porta lì.
    assert scheda._valori["bflh"].text() == "+10.0%" and scheda._valori["recfem"].text() == "+8.0%"
    assert scheda._valori["psoas"].text() == "—"  # nel motore finto non c'è
    scheda._valori["recfem"].click()
    assert analisi.indice == 36
    assert scheda._angoli["ginocchio", "dx"].text() == "+60°" and scheda._angoli["anca", "sx"].text() == "—"
    assert scheda.riquadro_angoli.isVisible()

    # Si tolgono e si mettono; il lato si sceglie in testa al riquadro.
    # All'inizio nei grafici i primi sei della lista del tipo che il risultato ha (lo psoas no).
    assert muscoli_scelti(analisi) == {"bflh": 0, "semiten": 1, "recfem": 2, "gasmed": 3, "glmax": 4}
    scheda._caselle["semiten"].click()
    assert [c.nome for c in corsie_dei_muscoli(analisi)[0].curve] == [
        "bicipite femorale, capo lungo",
        "retto femorale",
        "gastrocnemio mediale",
        "grande gluteo",
    ]
    scheda.pulsanti_lato["entrambi"].click()
    assert lato_dei_muscoli(analisi) == "entrambi" and len(corsie_dei_muscoli(analisi)) == 2
    assert not finestra.grafici.grab().isNull()
    # «Altri muscoli…»: tutti quelli del modello, per zona; uno scelto lì entra in elenco. Quelli che il
    # calcolo non ha restano spenti: qui il soleo, e le braccia.
    cambia_lista_del_tipo("libera", ["bflh", "recfem"])
    scheda.aggiorna()
    assert "semiten" not in scheda._caselle
    menu = scheda.menu_dei_muscoli()
    zone = [azione.menu() for azione in menu.actions()]
    assert len(zone) == len(GRUPPI) and sum(len(zona.actions()) for zona in zone) == len(MUSCOLI)
    spalla = next(zona for zona in zone if zona.title() == "Spalla")
    assert not any(azione.isEnabled() for azione in spalla.actions())  # nel calcolo finto le braccia no
    polpaccio = next(zona for zona in zone if zona.title() == "Polpaccio e piede")
    assert not next(a for a in polpaccio.actions() if a.text() == "soleo").isEnabled()
    dietro = next(zona for zona in zone if zona.title() == "Dietro la coscia")
    next(a for a in dietro.actions() if a.text() == "semitendinoso").trigger()
    assert "semiten" in muscoli_scelti(analisi) and "semiten" in scheda._caselle


def test_la_finestra_grande_muscoli_e_angoli(finestra, tmp_path):
    analisi, scheda = finestra.analisi, finestra.scheda_muscoli
    _apri_muscoli(finestra)
    assert not scheda.ingrandisci.isEnabled()  # senza il modello non c'è niente da ingrandire
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and analisi.scheletro is not None)
    assert scheda.ingrandisci.isEnabled() and finestra.dialogo_muscoli is None
    scheda.ingrandisci.click()
    dialogo = finestra.dialogo_muscoli
    assert _attendi(dialogo.isVisible) and dialogo.windowTitle() == "Muscoli e angoli — modello dell'atleta"
    assert (
        "✓</span> Calcolato" in dialogo.stato.text() and "solo nel piano della corsa" in dialogo.stato.text()
    )
    assert dialogo.grafico.fonte_appoggi == "eventi"  # sotto il video non si mostrano: qui quelli segnati

    # La tabella: una riga per muscolo scelto, e un doppio clic porta al suo massimo.
    tabella = dialogo.tabella
    assert tabella.rowCount() == 5 and [tabella.item(r, 0).text() for r in range(5)] == [
        "bicipite femorale, capo lungo dx",
        "semitendinoso dx",
        "retto femorale dx",
        "gastrocnemio mediale dx",
        "grande gluteo dx",
    ]
    assert tabella.item(0, 1).text() == "+10.0%" and tabella.item(0, 2).text() == "—"
    assert tabella.item(0, 3).text().endswith("% al secondo")
    tabella.cellDoubleClicked.emit(2, 0)
    assert analisi.indice == 36

    # Le curve grandi vanno da un capo all'altro del tratto; un clic porta il video a quell'istante.
    grafico = dialogo.grafico
    assert not grafico.grab().isNull()
    da, a = grafico._intervallo()
    assert da < 0 < (FOTOGRAMMI - 1) / FPS < a
    x = round(float(grafico._x(60 / FPS, da, a)))
    QTest.mouseClick(grafico, Qt.MouseButton.LeftButton, pos=QPoint(x, grafico.height() // 2))
    assert abs(analisi.indice - 60) <= 1
    # Scorrendo il video la finestra resta, e si ridisegna soltanto.
    finestra._vai(20, leggero=True)
    assert dialogo.isVisible() and tabella.rowCount() == 5

    # Le scelte sono le stesse della scheda: cambiate qui, cambiano là e sotto il video.
    dialogo.scelta._caselle["semiten"].click()
    assert "semiten" not in muscoli_scelti(analisi) and tabella.rowCount() == 4
    assert not scheda._caselle["semiten"].isChecked()
    dialogo.scelta.pulsanti_lato["entrambi"].click()
    assert lato_dei_muscoli(analisi) == "entrambi" and scheda.pulsanti_lato["entrambi"].isChecked()
    assert tabella.rowCount() == 5  # il bicipite femorale da tutti e due i lati, gli altri da uno
    dialogo.caselle_angoli["caviglia"].click()
    assert angoli_scelti(analisi) == ("anca", "ginocchio", "caviglia")
    assert not grafico.grab().isNull()

    assert dialogo.esporta.isEnabled() and dialogo.esporta_in(tmp_path / "muscoli.csv") == FOTOGRAMMI
    assert "fotogrammi salvati" in dialogo.nota.text()
    # Chiusa, il calcolo e le scelte restano; riaperta è la stessa finestra.
    dialogo.close()
    assert analisi.scheletro is not None and lato_dei_muscoli(analisi) == "entrambi"
    scheda.ingrandisci.click()
    assert finestra.dialogo_muscoli is dialogo and _attendi(dialogo.isVisible)
    dialogo.close()


def test_la_vista_3d_sta_accanto_al_video_e_segue_il_fotogramma(finestra, tmp_path):
    analisi, scheda = finestra.analisi, finestra.scheda_muscoli
    _apri_muscoli(finestra)
    assert not scheda.riquadro_3d.isVisible() and finestra.pannello_3d is None  # senza modello non c'è 3D
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and analisi.scheletro is not None)
    assert modello_app.scena_del_modello(analisi) is not None
    assert scheda.riquadro_3d.isVisible() and scheda.accanto.isEnabled() and not scheda.accanto.isChecked()
    assert not scheda.scelte_3d.isVisible() and finestra.pannello_3d is None and finestra.viste.count() == 1

    # Accesa: una vista in più accanto al video, sullo stesso fotogramma.
    scheda.accanto.click()
    pannello = finestra.pannello_3d
    assert pannello is not None and finestra.viste.count() == 2 and finestra.viste.indexOf(pannello) == 1
    assert scheda.scelte_3d.isVisible() and pannello.vista.scena is modello_app.scena_del_modello(analisi)
    # Dei tre muscoli scelti, nella scena del motore finto ci sono il bicipite femorale e il retto femorale.
    assert len(pannello.vista.scelti) == 2
    finestra._vai(20, leggero=True)
    assert pannello.vista.posto == 20 and not pannello.vista.fuori_tratto
    if _si_disegna_in_3d():  # senza scheda grafica (le macchine di prova) non c'è niente da fotografare
        assert not pannello.vista.grabFramebuffer().isNull() and pannello.vista.errore == ""
    # I pulsanti delle viste; trascinando torna «libera».
    pannello.pulsanti["camera"].click()
    assert pannello.vista.vista == "camera" and pannello.vista.azimut == 0.0
    pannello.vista.guarda("libera")
    assert pannello.pulsanti["libera"].isChecked()

    # Che cosa mostra si sceglie nella scheda, e resta fra una volta e l'altra.
    scheda.pulsanti_3d["tutti", True].click()
    scheda.caselle_3d["terreno"].click()
    assert pannello.vista.opzioni.tutti and not pannello.vista.opzioni.terreno and pannello.vista.opzioni.ossa
    assert finestra.pannello_3d is pannello  # la stessa vista: non si rilegge niente
    scheda.pulsanti_lato["entrambi"].click()
    assert len(pannello.vista.scelti) == 2  # a sinistra il motore finto non ha percorsi

    # Spenta, torna il video da solo; riaccesa c'è di nuovo.
    scheda.accanto.click()
    assert finestra.pannello_3d is None and finestra.viste.count() == 1
    scheda.accanto.click()
    assert finestra.pannello_3d is not None and finestra.viste.count() == 2


def test_il_modello_si_disegna_sopra_il_video_per_vedere_se_combacia(finestra):
    analisi, scheda, vista = finestra.analisi, finestra.scheda_muscoli, finestra.vista
    _apri_muscoli(finestra)
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and analisi.scheletro is not None)
    assert scheda.sopra.isEnabled() and not scheda.sopra.isChecked() and vista.modello_sopra is None

    def bianchi() -> int:
        """Quanti pixel bianchi ci sono attorno al bacino del modello, sul video: lì passa l'osso."""
        linea = modello_app.modello_sul_video(analisi).ossa[0]
        mezzo = vista._a_widget(vista._adattamento(), *linea.mean(axis=0))
        immagine = vista.grab().toImage()
        attorno = [
            immagine.pixelColor(round(mezzo.x()) + dx, round(mezzo.y()) + dy)
            for dx in range(-30, 31)
            for dy in range(-30, 31)
        ]
        return sum(min(c.red(), c.green(), c.blue()) > 235 for c in attorno)

    for chiave in ("bflh", "semiten", "recfem"):  # nella scena finta i muscoli passano sopra quell'osso
        scegli_muscolo(analisi, chiave, False)
    analisi.imposta_posto_del_riquadro("spento")  # in un video così piccolo il riquadro coprirebbe il bacino
    finestra._vai(12)
    assert _attendi(
        lambda: vista.indice_immagine == 12
    )  # sopra un'immagine di un altro fotogramma non si disegna
    senza = bianchi()
    scheda.sopra.click()
    assert vista.modello_sopra is not None and vista.modello_sopra.muscoli == ()
    assert bianchi() > senza + 15  # l'osso bianco fra l'anca e il bacino, e le due articolazioni
    assert "dovrebbero stare sull'atleta" in scheda.nota_3d.text()
    assert finestra.pannello_3d is None  # sopra il video e accanto al video sono due scelte diverse

    # Scorrendo, il modello segue il fotogramma.
    prima = vista.modello_sopra.ossa[0].copy()
    finestra._vai(40, leggero=True)
    assert vista.modello_sopra.ossa[0][0, 0] > prima[0, 0] + 30
    assert _attendi(lambda: vista.indice_immagine == 40)
    con = bianchi()
    scheda.sopra.click()
    assert vista.modello_sopra is None and bianchi() < con - 15


def test_la_scena_3d_si_esporta_per_blender_con_i_muscoli_scelti(finestra, tmp_path, monkeypatch):
    analisi, scheda = finestra.analisi, finestra.scheda_muscoli
    _apri_muscoli(finestra)
    with pytest.raises(ValueError, match="non c'è un modello da esportare"):
        modello_app.esporta_scena_3d(analisi, tmp_path / "niente.glb", None)
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and analisi.scheletro is not None)
    assert scheda.esporta_3d.isEnabled()

    # Senza le forme delle ossa sul PC nel file vanno i muscoli scelti che la scena ha, con il loro nome.
    fatto = modello_app.esporta_scena_3d(analisi, tmp_path / "scelti.glb", None)
    assert (fatto.ossa, fatto.muscoli, fatto.tratti, fatto.fotogrammi) == (0, 2, 3, FOTOGRAMMI)
    testo = (tmp_path / "scelti.glb").read_bytes()
    assert testo[:4] == b"glTF" and b"bicipite femorale, capo lungo dx" in testo
    assert b"retto femorale dx" in testo and b"altri muscoli" not in testo
    # Con «tutti», anche gli altri: qui non ce ne sono, quindi il file è lo stesso.
    assert modello_app.esporta_scena_3d(analisi, tmp_path / "tutti.glb", None, tutti=True).muscoli == 2

    # Dal pulsante: chiede dove salvare, propone il nome della prova e scrive il file.
    chiesto = []

    def scegli(_genitore, _titolo, proposta, _filtro):
        chiesto.append(proposta)
        return str(tmp_path / "dalla-finestra"), ""

    monkeypatch.setattr("tva_app.finestra.QFileDialog.getSaveFileName", scegli)
    scheda.esporta_3d.click()
    assert chiesto[0].endswith("corsa-3d.glb") and (tmp_path / "dalla-finestra.glb").is_file()
    assert "Scena 3D salvata in dalla-finestra.glb" in finestra.statusBar().currentMessage()
    monkeypatch.setattr("tva_app.finestra.QFileDialog.getSaveFileName", lambda *a: ("", ""))
    scheda.esporta_3d.click()  # annullato: non succede niente
    assert len(list(tmp_path.glob("*.glb"))) == 3


def test_un_modello_senza_scena_non_ha_il_3d_e_lo_dice(finestra, tmp_path):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    QSettings().setValue("vista3d/accanto", True)  # era accesa con un'altra prova
    finestra.motore_modello = MotoreFinto(tmp_path, "senza scena")
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and finestra.analisi.scheletro is not None)
    assert (
        scheda.riquadro_3d.isVisible() and not scheda.accanto.isEnabled() and not scheda.accanto.isChecked()
    )
    assert not scheda.sopra.isEnabled() and finestra.vista.modello_sopra is None
    assert not scheda.esporta_3d.isEnabled()
    assert "«Rifai»" in scheda.nota_3d.text() and finestra.pannello_3d is None and finestra.viste.count() == 1


def test_il_modello_si_salva_con_la_sessione_e_si_rilegge_anche_senza_il_motore(
    finestra, tmp_path, applicazione
):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and finestra.analisi.scheletro is not None)
    file = finestra.analisi.salva(tmp_path / "corsa.tva.json")
    assert accanto_alla_sessione(file).is_file()

    riaperta = Analisi.da_file_sessione(file, cartella_cache=tmp_path / "cache")
    altra = Finestra(riaperta, cartella_proxy=tmp_path / "proxy")
    altra.motore_modello, altra.python_del_modello = None, False  # un PC senza OpenSim
    altra.resize(1500, 900)
    altra.show()
    try:
        assert _attendi(lambda: altra.vista.tap_possibile)
        altra._aggiorna()
        schede = _apri_muscoli(altra)
        assert schede.isTabVisible(schede.currentIndex()) and altra.grafici.isVisible()
        assert "✓ calcolato" in altra.scheda_muscoli.segno_stato.text()
        assert not altra.scheda_muscoli.calcola.isVisible() and not altra.scheda_muscoli.scarica.isVisible()
        assert "il motore non è installato" in altra.scheda_muscoli.esito.text()
        assert altra.scheda_muscoli._valori["bflh"].text() == "+10.0%"
    finally:
        altra.analisi.modificata = False
        altra.close()


def test_senza_motore_e_senza_modello_la_scheda_non_c_e(finestra):
    finestra._cambia_tipo("corsa")
    assert "MUSCOLI, DAL MODELLO" in finestra.scheda_del_tipo.testo.text()
    finestra.motore_modello, finestra.python_del_modello = None, False
    finestra._aggiorna()
    finestra._scegli_passo("analizza")
    schede = finestra.pagine.currentWidget()
    posto = [schede.tabText(i) for i in range(schede.count())].index("Muscoli")
    assert not schede.isTabVisible(posto)
    assert finestra.pannello_dei_passi.minimumWidth() == LARGHEZZA_PANNELLO
    # E nella scheda del tipo il gruppo dei muscoli non c'è: è il pannello di prima.
    assert "Scheda della corsa" in finestra.scheda_del_tipo.titolo.text()
    assert "MUSCOLI, DAL MODELLO" not in finestra.scheda_del_tipo.testo.text()


def test_dalla_scheda_del_tipo_si_va_alla_scheda_muscoli_e_poi_ci_sono_i_numeri(finestra):
    scheda, muscoli = finestra.scheda_del_tipo, finestra.scheda_muscoli
    finestra._cambia_tipo("corsa")
    schede = finestra.pagine.currentWidget()
    assert schede.tabText(schede.currentIndex()) == "Misure" and scheda.isVisible()
    assert "serve il modello" in scheda.testo.text() and 'href="muscoli"' in scheda.testo.text()
    scheda.testo.linkActivated.emit("muscoli")  # un clic su «calcolalo nella scheda Muscoli»
    assert schede.tabText(schede.currentIndex()) == "Muscoli" and _attendi(muscoli.isVisible)
    muscoli.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and finestra.analisi.scheletro is not None)
    schede.setCurrentIndex(0)
    assert _attendi(scheda.isVisible)
    testo = scheda.testo.text()
    assert "bicipite femorale: massimo" in testo and "+10.0%" in testo
    assert "serve il modello" not in testo and "servono due contatti del piede dx" in testo


def test_se_il_calcolo_non_riesce_la_scheda_dice_perche(finestra, tmp_path):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    finestra.motore_modello = MotoreFinto(tmp_path, "errore")
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None)
    assert finestra.analisi.scheletro is None and scheda.errore.isVisible()
    assert scheda.errore.text() == "Il calcolo non è riuscito: rknee c&#x27;è in meno di metà dei fotogrammi"
    assert scheda.calcola.isVisible() and "da calcolare" in scheda.segno_stato.text()


def test_il_calcolo_si_ferma_dalla_scheda_e_alla_chiusura(finestra, tmp_path):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    finestra.motore_modello = MotoreFinto(tmp_path, "lento")
    scheda.calcola.click()
    assert _attendi(
        lambda: (
            finestra.lavoro_modello._processo.state()
            == finestra.lavoro_modello._processo.ProcessState.Running
        )
    )
    scheda.ferma.click()
    assert _attendi(lambda: finestra.lavoro_modello is None)
    assert finestra.analisi.scheletro is None and not scheda.errore.isVisible() and scheda.calcola.isVisible()
    # Rilanciato e lasciato lì: chiudendo la prova il motore viene fermato.
    scheda.calcola.click()
    lavoro = finestra.lavoro_modello
    assert _attendi(lambda: lavoro._processo.state() == lavoro._processo.ProcessState.Running)
    finestra._chiudi_lavori()
    assert (
        finestra.lavoro_modello is None
        and lavoro._processo.state() == lavoro._processo.ProcessState.NotRunning
    )


def test_i_file_del_modello_si_scaricano_solo_con_un_si(finestra, monkeypatch, tmp_path):
    scheda = finestra.scheda_muscoli
    motore, finestra.motore_modello = finestra.motore_modello, None  # c'è il Python, mancano i file
    finestra._motore_alla_scheda()
    _apri_muscoli(finestra)
    finestra._aggiorna()
    assert scheda.scarica.isVisible() and not scheda.calcola.isVisible()
    assert "Mancano i file del modello" in scheda.esito.text()
    testo = modello_app.descrivi_file_del_modello(finestra.cartella_opensim)
    assert "pose2sim-0.10.49-py3-none-any.whl" in testo and "51 MB" in testo and "PyPI" in testo
    assert str(tmp_path / "opensim" / "modello") in testo

    chiamate = []

    def scarica(cartella=None, avanzamento=None, annulla=None):
        chiamate.append(cartella)
        avanzamento(25_000_000, 51_189_031)
        return cartella

    monkeypatch.setattr(modello_app, "scarica_modello", scarica)
    monkeypatch.setattr("tva_app.finestra.trova_motore", lambda cartella=None: motore)
    monkeypatch.setattr(finestra, "_chiedi_i_file_del_modello", lambda: False)
    scheda.scarica.click()
    assert chiamate == [] and finestra.scarico_del_modello is None  # ha detto no: non si scarica niente

    monkeypatch.setattr(finestra, "_chiedi_i_file_del_modello", lambda: True)
    scheda.scarica.click()
    assert _attendi(lambda: finestra.scarico_del_modello is None)
    assert chiamate == [tmp_path / "opensim"] and finestra.motore_modello is motore
    assert scheda.calcola.isVisible() and not scheda.scarica.isVisible()


# --------------------------------------------------------------------------- dall'inizio alla fine


@pytest.mark.skipif(trova_motore() is None, reason="il motore con OpenSim non è installato")
def test_dalla_sessione_ai_muscoli_con_il_motore_vero(applicazione, analisi):
    _metti_i_punti(analisi)
    richiesta = preparazione(analisi).richiesta
    risposta, errore, avanzamenti = _aspetta(LavoroModello(trova_motore(), richiesta), secondi=300)
    assert errore == "" and risposta.impronta == richiesta.impronta()
    assert len(risposta.fotogrammi) == FOTOGRAMMI and len(avanzamenti) > 5
    assert risposta.fattori["thigh"] == pytest.approx(omino.COSCIA / 0.383, rel=0.03)
    dietro_la_coscia = risposta.allungamento("bflh_r")
    assert dietro_la_coscia.max() > 104 and dietro_la_coscia.min() < 96
    analisi.scheletro = risposta
    assert stato(analisi) is Stato.CALCOLATO


# --------------------------------------------------------------------------- il modello con le braccia


def _risposta_finta(muscoli: tuple[str, ...], coordinate: tuple[str, ...] = ()) -> Risposta:
    n = 4
    return Risposta(
        np.arange(n),
        np.arange(n) / 100,
        {},
        coordinate,
        np.tile(np.radians(np.arange(len(coordinate), dtype=float) * 10 + 10), (n, 1)),
        np.ones(len(coordinate), dtype=bool),
        muscoli,
        np.full((n, len(muscoli)), 0.40),
        np.full(len(muscoli), 0.40),
        np.full(n, 0.01),
    )


# --------------------------------------------------------------------------- le liste dei tipi


def test_ogni_tipo_ha_la_sua_lista_e_il_coach_la_cambia_per_se():
    assert lista_di_partenza("lungo_triplo")[:6] == ("bflh", "recfem", "glmax", "gasmed", "DELT1", "DELT3")
    assert lista_di_partenza("staffetta") == lista_di_partenza("corsa")[:6]  # senza lista: quella di sempre
    for tipo in ("blocchi", "corsa", "ostacoli", "lungo_triplo", "libera", "giavellotto"):
        assert all(chiave in MUSCOLI for chiave in tipo_di_analisi(tipo).muscoli), tipo
    assert lista_del_tipo("ostacoli") == lista_di_partenza("ostacoli")
    cambia_lista_del_tipo(
        "ostacoli", ["psoas", "DELT1", "nessuno", "psoas"]
    )  # le chiavi strane no, i doppi no
    assert lista_del_tipo("ostacoli") == ("psoas", "DELT1")
    assert QSettings().value(f"{LISTE_DEI_TIPI}/ostacoli") == "psoas DELT1"
    cambia_lista_del_tipo("ostacoli", [])  # vuota: nell'elenco solo quelli scelti a mano
    assert lista_del_tipo("ostacoli") == ()
    cambia_lista_del_tipo("ostacoli", None)  # come all'inizio
    assert lista_del_tipo("ostacoli") == lista_di_partenza("ostacoli")


def test_all_inizio_nei_grafici_i_primi_sei_del_tipo_che_il_calcolo_ha(applicazione, analisi):
    analisi.imposta_tipo_analisi("lungo_triplo")
    assert list(muscoli_scelti(analisi)) == ["bflh", "recfem", "glmax", "gasmed", "DELT1", "DELT3"]
    # Un calcolo fatto senza le braccia: i deltoidi non ci sono, e il loro posto lo prendono psoas e soleo.
    senza = _risposta_finta(("bflh_r", "recfem_r", "glmax1_r", "gasmed_r", "psoas_r", "soleus_r"))
    metti_risultato(analisi, senza)
    assert not con_le_braccia(senza)
    assert list(muscoli_scelti(analisi)) == ["bflh", "recfem", "glmax", "gasmed", "psoas", "soleus"]
    assert righe_dei_muscoli(analisi) == list(lista_del_tipo("lungo_triplo"))
    con = _risposta_finta(("bflh_r", "DELT1_r", "DELT3_r"))
    assert con_le_braccia(con)


def test_spalla_e_gomito_si_leggono_con_tutti_e_due_i_modelli(applicazione, analisi):
    nuovo = _risposta_finta(("bflh_r",), ("spalla_avanti_r", "elbow_flexion_r"))
    vecchio = _risposta_finta(("bflh_r",), ("arm_flex_r", "elbow_flex_r"))
    assert coordinata_dell_angolo(nuovo, "elbow_flexion", "_r") == "elbow_flexion_r"
    assert coordinata_dell_angolo(vecchio, "elbow_flexion", "_r") == "elbow_flex_r"
    assert coordinata_dell_angolo(vecchio, "spalla_avanti", "_r") is None  # un calcolo di prima: non c'è
    metti_risultato(analisi, nuovo)
    analisi.vai(0)
    angoli = angoli_nel_frame(analisi)
    assert angoli["spalla", "dx"] == pytest.approx(10.0) and angoli["gomito", "dx"] == pytest.approx(20.0)


def test_la_lista_del_tipo_si_cambia_scegliendo_e_l_ordine_e_quello_delle_scelte(applicazione):
    dialogo = DialogoListaDelTipo("corsa")
    assert "Corsa" in dialogo.windowTitle() and dialogo.lista() == lista_di_partenza("corsa")
    dialogo.caselle["semiten"].click()  # tolto
    dialogo.caselle["TRIlong"].click()  # aggiunto: va in fondo
    assert dialogo.lista() == ("bflh", "recfem", "gasmed", "psoas", "glmax", "DELT1", "DELT3", "TRIlong")
    assert "<b>bicipite femorale, capo lungo</b>" in dialogo.ordine.text()  # i primi sei, in grassetto
    assert "<b>tricipite" not in dialogo.ordine.text()
    dialogo.di_partenza.click()
    assert dialogo.lista() == lista_di_partenza("corsa") and dialogo.caselle["semiten"].isChecked()
    for casella in dialogo.caselle.values():
        casella.setChecked(False)
    assert dialogo.lista() == () and "Nessun muscolo" in dialogo.ordine.text()


# --------------------------------------------------------------------------- nella scheda


def test_dalla_scheda_si_cambia_la_lista_del_tipo(finestra, monkeypatch):
    analisi, scheda = finestra.analisi, finestra.scheda_muscoli
    _apri_muscoli(finestra)
    scelta = scheda.scelta
    assert "Analisi libera" in scelta.del_tipo.text() and scelta.cambia_lista.isVisible()
    assert list(scelta._caselle) == list(lista_di_partenza("libera"))
    assert scelta.griglia.itemAtPosition(0, 2).widget().text() == "coscia"  # la zona accanto al nome

    def accetta(dialogo):
        dialogo.caselle["bflh"].click()
        dialogo.caselle["TRIlong"].click()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(DialogoListaDelTipo, "exec", accetta)
    scelta.cambia_lista.click()
    assert lista_del_tipo("libera")[-1] == "TRIlong" and "bflh" not in lista_del_tipo("libera")
    # Finché non si sceglie a mano, nei grafici vanno i primi sei della lista: il bicipite femorale esce.
    assert list(scelta._caselle)[-1] == "TRIlong" and "bflh" not in scelta._caselle

    def come_all_inizio(dialogo):
        dialogo.di_partenza.click()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(DialogoListaDelTipo, "exec", come_all_inizio)
    scelta.cambia_lista.click()
    assert not QSettings().contains(
        f"{LISTE_DEI_TIPI}/libera"
    )  # uguale a quella di partenza: niente da tenere
    assert analisi.tipo_analisi == "libera"


def test_i_muscoli_delle_braccia_nel_calcolo_di_prima_non_ci_sono_e_la_scheda_lo_dice(finestra):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    finestra.analisi.imposta_tipo_analisi("lungo_triplo")
    scheda.calcola.click()
    assert _attendi(lambda: finestra.lavoro_modello is None and finestra.analisi.scheletro is not None)
    scheda.aggiorna()
    # Il motore finto non ha le braccia: i deltoidi stanno in elenco, ma spenti.
    assert not scheda.scelta._caselle["DELT1"].isEnabled()
    assert "Rifai" in scheda.scelta._caselle["DELT1"].toolTip()
    # Senza il modello completo: la riga lo dice, e il pulsante per il file c'è.
    assert "braccia senza muscoli" in scheda.braccia.text() and scheda.scegli_braccia.isVisible()
    scheda.imposta_motore(True, False, con_le_braccia=True)
    scheda.aggiorna()
    assert "✓" in scheda.braccia.text() and "«Rifai» aggiunge" in scheda.braccia.text()
    assert not scheda.scegli_braccia.isVisible()
    scheda.imposta_motore(False, False, con_le_braccia=True)  # senza motore la riga non serve
    scheda.aggiorna()
    assert not scheda.braccia.isVisible() and not scheda.scegli_braccia.isVisible()


# --------------------------------------------------------------------------- il modello completo


COSTRUTTORE_FINTO = """
import sys, time
print("AVANZAMENTO 0.000 controllo e apro il file delle braccia", flush=True)
if sys.argv[-1].endswith("rotto.zip"):
    print("ERRORE «rotto.zip» non è il file di MoBL-ARMS atteso", flush=True)
    sys.exit(2)
print("AVANZAMENTO 0.450 preparo le forme delle ossa", flush=True)
print("AVANZAMENTO 1.000 fatto", flush=True)
"""


class MotoreConLeBraccia(MotoreFinto):
    """Il motore finto, che sa anche costruire il modello completo (finto anche quello)."""

    def __init__(self, cartella: Path, con_le_braccia: bool = False) -> None:
        super().__init__(cartella)
        self.costruttore = cartella / "costruttore_finto.py"
        self.costruttore.write_text(COSTRUTTORE_FINTO, encoding="utf-8")
        self.con_le_braccia = con_le_braccia

    def comando_completo(self, cartella: Path, archivio: Path) -> list[str]:
        return [sys.executable, str(self.costruttore), str(cartella), str(archivio)]

    def ambiente(self) -> dict[str, str]:
        return dict(os.environ)


def _costruisci(comando: list[str]) -> tuple[str, list[tuple[float, str]]]:
    lavoro = CostruisciModelloCompleto(comando, dict(os.environ))
    passi, esiti = [], []
    lavoro.avanzamento.connect(lambda quanto, cosa: passi.append((quanto, cosa)))
    lavoro.finito.connect(esiti.append)
    lavoro.avvia()
    assert _attendi(lambda: bool(esiti), secondi=30)
    return esiti[0], passi


def test_la_costruzione_dice_a_che_punto_e_e_perche_non_riesce(applicazione, tmp_path):
    motore = MotoreConLeBraccia(tmp_path)
    errore, passi = _costruisci(motore.comando_completo(tmp_path, tmp_path / "mobl.zip"))
    assert errore == "" and passi[-1] == (1.0, "fatto") and passi[1][1] == "preparo le forme delle ossa"
    errore, _ = _costruisci(motore.comando_completo(tmp_path, tmp_path / "rotto.zip"))
    assert "non è il file di MoBL-ARMS atteso" in errore
    errore, _ = _costruisci([str(tmp_path / "non-esiste")])
    assert errore.startswith("OpenSim non parte")
    testo = descrivi_file_delle_braccia(tmp_path / "mobl.zip", tmp_path / "opensim")
    assert "mobl.zip" in testo and "completo" in testo and "licenza" in testo


def test_il_file_delle_braccia_si_sceglie_e_dopo_un_si_il_modello_completo_si_costruisce(
    finestra, tmp_path, monkeypatch
):
    scheda = finestra.scheda_muscoli
    _apri_muscoli(finestra)
    finestra.motore_modello = MotoreConLeBraccia(tmp_path)
    finestra._motore_alla_scheda()
    scheda.aggiorna()
    assert scheda.scegli_braccia.isVisible()
    archivio = tmp_path / "MoBL-ARMSDynamicUpperLimb-latest.zip"
    archivio.write_bytes(b"finto")
    monkeypatch.setattr(modulo_finestra.QFileDialog, "getOpenFileName", lambda *a, **k: (str(archivio), ""))
    domande = []

    def rispondi(dialogo):
        domande.append(dialogo.text())
        risposta = next(b for b in dialogo.buttons() if b.text() == rispondi.con)
        dialogo.clickedButton = lambda: risposta
        return 0

    rispondi.con = "Non adesso"
    monkeypatch.setattr(QMessageBox, "exec", rispondi)
    scheda.scegli_braccia.click()
    assert finestra.costruzione_completo is None and "MoBL-ARMS" in domande[0]  # senza un sì non parte niente

    rispondi.con = "Costruisci il modello completo"
    completo = MotoreConLeBraccia(tmp_path, con_le_braccia=True)
    monkeypatch.setattr(modulo_finestra, "trova_motore", lambda cartella=None: completo)
    scheda.scegli_braccia.click()
    assert finestra.costruzione_completo is not None
    assert _attendi(lambda: finestra.costruzione_completo is None, secondi=30)
    assert finestra.motore_modello is completo and scheda.con_le_braccia
    assert "Modello completo pronto" in finestra.statusBar().currentMessage()
    assert "✓" in scheda.braccia.text() and not scheda.scegli_braccia.isVisible()
