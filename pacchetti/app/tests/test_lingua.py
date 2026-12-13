"""L'italiano e l'inglese: la frase composta si riconosce e si traduce, i nomi e le note restano com'erano, e
il programma continua a leggere l'italiano anche quando a schermo c'è l'inglese."""

import importlib.util
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QTreeWidgetItem,
)

from tva_app.lingua import Dato, Traduttore, carica_traduzioni, lingua_da_usare
from tva_app.lingua_qt import installa, proposto, rimuovi, scritto

FRASI = {
    "Scena «{0}» · la camera si è mossa?": "Scene “{0}” · has the camera moved?",
    "{0} camer{1}": "{0} camera{1|a:|e:s}",
    "calibrata": "calibrated",
    "contatto {0}": "{0} contact",
    "destro": "right",
    "Ginocchio destro": "Right knee",
    ", atleta in corsia {0}": ", athlete in lane {0}",
    "Pista: {0}": "Track: {0}",
    "all'aperto": "outdoor",
    "Punti fermi nel piano in cui corre l'atleta": "Fixed points in the running plane",
    "Corsa libera o lanciata": "Free or flying run",
    "a {0} m": "{0} m away",
    "Non trovo <b>{0}</b> qui": "Cannot find <b>{0}</b> here",
}


@pytest.fixture
def t():
    return Traduttore(FRASI).traduci


def test_le_frasi_composte(t):
    assert (
        t("Scena «Campo di casa» · la camera si è mossa?") == "Scene “Campo di casa” · has the camera moved?"
    )
    assert t("1 camera · calibrata") == "1 camera · calibrated" and t("3 camere") == "3 cameras"
    assert t("contatto destro") == "right contact"
    assert t("Pista: all'aperto, atleta in corsia 4") == "Track: outdoor, athlete in lane 4"
    assert t("CORSA LIBERA O LANCIATA") == "FREE OR FLYING RUN"
    assert t("ginocchio destro") == "right knee"


def test_i_testi_con_i_segni_di_html(t):
    assert t("<small>Punti fermi nel piano in cui corre l&#x27;atleta</small>") == (
        "<small>Fixed points in the running plane</small>"
    )
    assert (
        t("<small>Non trovo <b>prova.mov</b> qui</small>")
        == "<small>Cannot find <b>prova.mov</b> here</small>"
    )
    assert t("<b>Ginocchio destro</b><br>calibrata") == "<b>Right knee</b><br>calibrated"


def test_i_numeri_prendono_il_punto_e_i_nomi_restano(t):
    assert t("3,42 m") == "3.42 m" and t("−12,5°") == "−12.5°" and t("9,8 m/s²") == "9.8 m/s²"
    assert t("a 12,4 m") == "12.4 m away"
    for nome in ("Rossi Inventato", "corsa-prova-07", "Campo 2,5", "una nota del coach, scritta così"):
        assert t(nome) == nome
    assert t("Scena «calibrata» · la camera si è mossa?").startswith("Scene “calibrated”")


def test_quale_lingua():
    assert lingua_da_usare(None, "it_IT") == "it" and lingua_da_usare(None, "fr_FR") == "en"
    assert lingua_da_usare("en", "it_IT") == "en" and lingua_da_usare("xx", "it-IT") == "it"


# --------------------------------------------------------------------------- dove i testi arrivano a schermo


@pytest.fixture
def in_inglese():
    applicazione = QApplication.instance() or QApplication([])
    installa(Traduttore(FRASI).traduci)
    yield applicazione
    rimuovi()


def test_a_schermo_l_inglese_e_al_programma_l_italiano(in_inglese):
    for classe in (QLabel, QPushButton, QCheckBox):
        cosa = classe("calibrata")
        assert classe.__mro__ and cosa.text() == "calibrata" and _a_schermo(cosa) == "calibrated"
        cosa.setText("3 camere")
        assert cosa.text() == "3 camere" and _a_schermo(cosa) == "3 cameras"
        cosa.setText("corsa-prova-07")
        assert cosa.text() == _a_schermo(cosa) == "corsa-prova-07"
        cosa.setText(Dato("calibrata"))  # l'ha scritto il coach
        assert _a_schermo(cosa) == "calibrata"
        cosa.setToolTip("calibrata")
        assert cosa.toolTip() == "calibrated"


def _a_schermo(cosa) -> str:
    return cosa.property("text")


def test_il_menu_a_tendina_ridà_l_italiano_e_non_tocca_i_dati(in_inglese):
    menu = QComboBox()
    menu.addItem("calibrata", "destro")
    menu.addItems(["all'aperto", "corsa-prova-07"])
    menu.setCurrentText("all'aperto")
    assert menu.currentIndex() == 1 and menu.currentText() == "all'aperto"
    assert (
        menu.findText("calibrata") == 0 and menu.itemText(0) == "calibrata" and menu.itemData(0) == "destro"
    )
    assert menu.property("currentText") == "outdoor"
    menu.setEditable(True)
    menu.setCurrentText("una mia")
    assert menu.currentText() == "una mia"
    menu.setCurrentText("calibrata")
    assert menu.currentText() == "calibrata" and menu.property("currentText") == "calibrated"


def test_gli_elenchi_e_le_tabelle(in_inglese):
    elenco = QListWidget()
    elenco.addItem("calibrata")
    elenco.addItems(["all'aperto"])
    assert [elenco.item(n).text() for n in range(2)] == ["calibrata", "all'aperto"]
    assert elenco.item(0).data(0) == "calibrated"
    casella = QTableWidgetItem("calibrata")
    assert casella.text() == "calibrata" and casella.data(0) == "calibrated"
    ramo = QTreeWidgetItem(["calibrata", "x"])
    assert ramo.text(0) == "calibrata" and ramo.data(0, 0) == "calibrated" and ramo.text(1) == "x"


def test_le_finestre_che_chiedono(in_inglese, monkeypatch):
    visto = []
    rimuovi()
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: visto.append(a[1:]))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: (visto.append((a[1:], k)), ("x", True))[1])
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **_k: (a[3][1], True))
    installa(Traduttore(FRASI).traduci)
    QMessageBox.warning(None, "calibrata", "3 camere")
    QInputDialog.getText(None, "calibrata", "calibrata", text="calibrata")
    assert visto == [("calibrated", "3 cameras"), (("calibrated", "calibrated"), {"text": "calibrata"})]
    assert QInputDialog.getItem(None, "a", "b", ["calibrata", "all'aperto"], 0, False) == ("all'aperto", True)


def test_i_nomi_proposti_nei_campi(in_inglese):
    """Un campo non si traduce da sé (quello che c'è scritto è del coach): solo il nome proposto."""
    campo = QLineEdit(proposto("calibrata"))
    assert campo.text() == "calibrated"
    campo.setText("calibrata")
    assert campo.text() == "calibrata"
    rimuovi()
    assert proposto("calibrata") == "calibrata"


def test_senza_la_lingua_qt_e_quello_di_sempre():
    prima = {
        (c, n): c.__dict__.get(n) for c in (QLabel, QComboBox, QMessageBox) for n in ("setText", "addItem")
    }
    installa(str.upper)
    rimuovi()
    assert prima == {(c, n): c.__dict__.get(n) for (c, n) in prima}


# --------------------------------------------------------------------------- le frasi raccolte dal codice


def _strumento():
    file = Path(__file__).parents[3] / "strumenti" / "lingua.py"
    modulo = importlib.util.spec_from_file_location("strumento_lingua", file)
    strumento = importlib.util.module_from_spec(modulo)
    modulo.loader.exec_module(strumento)
    return strumento


def test_le_frasi_si_raccolgono_dal_codice():
    import ast

    strumento = _strumento()
    raccolta = strumento._Raccolta()
    raccolta.visit(
        ast.parse(
            '"""Descrizione del modulo."""\n'
            'x.setText(f"Scena «{nome}»: {n} camere")\n'
            'y.setObjectName("Un Nome Di Qt")\n'
            'if z == "una chiave qualsiasi": raise ValueError("Non si legge")\n'
            '__all__ = ["Nome"]\n'
            'w = "<b style=\'color:red\'>Attenzione</b> qui" if a else "dx"\n'
        )
    )
    assert [frase for frase, _riga in raccolta.trovate] == [
        "Scena «{0}»: {1} camere", "Non si legge", "<b style='color:red'>Attenzione</b> qui",
    ]  # fmt: skip


def test_tutte_le_frasi_del_programma_hanno_la_traduzione():
    """Chi aggiunge una frase la traduce: `uv run python strumenti/lingua.py mancano` dice quali."""
    strumento = _strumento()
    assert strumento.mancano() == {}
    assert strumento.posti_diversi() == []


# ------------------------------------------------------------------------ l'inglese vero, quello dei file


@pytest.fixture(scope="module")
def inglese():
    return Traduttore(carica_traduzioni("en"))


@pytest.mark.parametrize(
    ("italiano", "in_inglese"),
    [
        ("contatto dx", "touchdown R"),
        ("inclinazione coscia sx", "thigh angle L"),
        ("#3 caviglia dx", "#3 ankle R"),
        ("corsia 3", "lane 3"),
        ("Annulla l'ultima modifica (Ctrl+Z)", "Undo the last change (Ctrl+Z)"),
        ("intorno a contatto dx ▾", "around touchdown R ▾"),
        ("altro.mov · sessione modifiche da salvare", "altro.mov · session with unsaved changes"),
        ("✓ le paline a 0,0 e 4,0 m", "✓ the poles at 0.0 and 4.0 m"),
        (
            "Contatti: 3 confrontati, IMU +30 ms in mediana, dispersione ±1 ms.",
            "Touchdowns: 3 compared, IMU +30 ms median, spread ±1 ms.",
        ),
        (
            "«anca dx»: c'è già in questa camera, seguilo da lì; «caviglia dx»: c'è già in questa camera, "
            "seguilo da lì",
            "“hip R”: it’s already in this camera, track it from there; “ankle R”: it’s already in this "  # noqa: RUF001
            "camera, track it from there",
        ),
    ],
)
def test_frasi_composte_del_programma(inglese, italiano, in_inglese):
    assert inglese.traduci(italiano) == in_inglese


@pytest.mark.parametrize(
    "italiano, in_inglese",
    [
        ("angolo anca dx", "angle at hip R"),
        ("✎ angolo anca dx (2)", "✎ angle at hip R (2)"),
        ("C'è già la misura «angolo anca dx» su questi punti",
         "The measure “angle at hip R” on these points already exists"),
        ("angolo tra due rette (0-180°)", "angle between two lines (0-180°)"),
        ("dal frame 3 (camera 1) fino al frame 20", "from frame 3 (camera 1) to frame 20"),
        ("cronometro 2", "stopwatch 2"),
    ],
)  # fmt: skip
def test_i_nomi_fatti_dal_programma(inglese, italiano, in_inglese):
    """Una parola e un dato: si traducono solo con un numero o un nome nostro, anche fra virgolette."""
    assert inglese.traduci(italiano) == in_inglese
    assert inglese.traduci("angolo della corsia") == "angolo della corsia"  # l'ha scritto il coach


def test_un_nome_proposto_lasciato_com_e_resta_in_italiano_nel_file(in_inglese):
    assert proposto("calibrata") == "calibrated"
    assert scritto("calibrated", "calibrata") == "calibrata"
    assert scritto("my stopwatch", "calibrata") == "my stopwatch"


@pytest.mark.parametrize(
    "nome",
    ["Atleta di prova", "Squadra di prova", "«Campo di casa»", "piede.mov", "Verdi Sara", "imu-piede dx"],
)
def test_i_nomi_scritti_dal_coach_restano(inglese, nome):
    assert inglese.traduci(nome).strip("“”") == nome.strip("«»")


def test_una_parola_minuscola_non_diventa_maiuscola(inglese):
    for parola in ("nessuno", "il 17/11/2026", "cm"):
        assert not inglese.traduci(parola)[:2].isupper()


def test_un_testo_lungo_non_ferma_il_programma(inglese):
    import time

    righe = [f"frame {n} · {n * 33.3:.1f} ms · contatto dx<br>" for n in range(60)]
    inizio = time.perf_counter()
    tradotto = inglese.traduci("".join(righe) + "una nota (mia, con dei segni): x · y · z")
    assert time.perf_counter() - inizio < 5
    assert tradotto.count("touchdown R") == 60


def test_la_lingua_si_mette_all_avvio(monkeypatch):
    from PySide6.QtCore import QLocale

    from tva_app.__main__ import metti_la_lingua

    applicazione, prima = QApplication.instance() or QApplication([]), QLocale()
    try:
        monkeypatch.setenv("TVA_LINGUA", "en")
        assert metti_la_lingua(applicazione) == "en"
        assert _a_schermo(QLabel("contatto dx")) == "touchdown R" and QLocale().decimalPoint() == "."
    finally:
        rimuovi()
        QLocale.setDefault(prima)


def test_dalla_prima_pagina_la_lingua_cambia_subito(tmp_path, monkeypatch):
    """La finestra si rifà nell'altra lingua, nello stesso posto e con il tipo scelto; poi si torna."""
    import time

    from PySide6.QtCore import QLocale, QSettings, QTranslator
    from PySide6.QtGui import QGuiApplication

    from tva_app.__main__ import TRADUZIONE_DI_QT, Programma, metti_la_lingua
    from tva_app.lingua import CHIAVE_LINGUA
    from tva_app.lingua_qt import lingua_in_uso

    def aspetta(condizione):
        fine = time.monotonic() + 10
        while time.monotonic() < fine and not condizione():
            QApplication.processEvents()
            time.sleep(0.01)
        assert condizione()

    monkeypatch.delenv("TVA_LINGUA", raising=False)
    applicazione, prima = QApplication.instance() or QApplication([]), QLocale()
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "qt"))
    QSettings().clear()
    chiude_alla_fine = QGuiApplication.quitOnLastWindowClosed()
    try:
        metti_la_lingua(applicazione, "it")
        programma = Programma(
            applicazione, cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria"
        )
        italiana = programma.finestra
        italiana.setGeometry(20, 50, 760, 600)  # lo schermo finto è di 800 × 800
        italiana.show()
        pagina = italiana.centralWidget()
        pagina.scegli("ostacoli")
        assert pagina.in_fondo.lingua.pulsanti["it"].isChecked() and QLocale().decimalPoint() == ","
        pagina.in_fondo.lingua.pulsanti["it"].click()  # è già quella
        QApplication.processEvents()
        assert programma.finestra is italiana

        pagina.in_fondo.lingua.pulsanti["en"].click()
        aspetta(lambda: programma.finestra is not italiana)
        inglese = programma.finestra
        assert lingua_in_uso() == "en" and QSettings().value(CHIAVE_LINGUA) == "en"
        assert inglese.isVisible() and not italiana.isVisible() and inglese.height() == italiana.height()
        # con certi caratteri la larghezza minima arriva a quella dello schermo finto, e cambia con la lingua
        assert abs(inglese.width() - italiana.width()) < 20
        fondo = inglese.centralWidget().in_fondo
        assert _a_schermo(fondo.informazioni) == "About" and fondo.lingua.pulsanti["en"].isChecked()
        assert inglese.centralWidget().tipo() == "ostacoli" and QLocale().decimalPoint() == "."
        assert not applicazione.findChildren(QTranslator, TRADUZIONE_DI_QT)

        inglese.azioni_lingua["it"].trigger()  # anche dal menu, senza un lavoro aperto
        aspetta(lambda: programma.finestra is not inglese)
        assert lingua_in_uso() == "it" and programma.finestra.windowTitle().startswith("Tekna Lab")
        assert _a_schermo(programma.finestra.centralWidget().in_fondo.informazioni) == "Informazioni"
        assert len(applicazione.findChildren(QTranslator, TRADUZIONE_DI_QT)) == 1
        assert QSettings().value(CHIAVE_LINGUA) == "it" and QLocale().decimalPoint() == ","
        programma.finestra.close()
    finally:
        rimuovi()
        for traduzione in applicazione.findChildren(QTranslator, TRADUZIONE_DI_QT):
            applicazione.removeTranslator(traduzione)
            traduzione.deleteLater()
        QGuiApplication.setQuitOnLastWindowClosed(chiude_alla_fine)
        QLocale.setDefault(prima)
