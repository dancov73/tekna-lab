"""Dove i testi arrivano a schermo: con una lingua diversa dall'italiano si traducono qui, e solo qui.

`installa(traduci)` mette la traduzione davanti ai metodi di Qt che prendono un testo: etichette, pulsanti,
menu, finestre, scritte disegnate e le loro larghezze. Il resto del programma continua a lavorare in italiano,
anche quando rilegge un testo da un elenco o da un'etichetta: qui si ricorda l'originale e si ridà quello.

In italiano non si installa niente: il programma è quello di sempre.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QAction,
    QFontMetrics,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QToolTip,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from tva_app.lingua import DI_PARTENZA, Dato

ORIGINALE = "testo_italiano"
"""La proprietà di Qt in cui un'etichetta o un pulsante tiene il testo com'era."""
RUOLO_ORIGINALE = int(Qt.ItemDataRole.UserRole) + 7001
"""Lo stesso, per le voci degli elenchi e delle tabelle."""

Traduci = Callable[[str], str]

_TUTTI = (
    (QGroupBox, "__init__"), (QGroupBox, "setTitle"), (QMenu, "__init__"), (QMenu, "setTitle"),
    (QMenu, "addAction"), (QMenu, "addMenu"), (QMenu, "addSection"), (QToolBar, "addAction"),
    (QAction, "__init__"), (QAction, "setText"), (QAction, "setIconText"), (QAction, "setToolTip"),
    (QAction, "setStatusTip"), (QWidget, "setToolTip"), (QWidget, "setStatusTip"),
    (QWidget, "setWhatsThis"), (QWidget, "setWindowTitle"), (QWidget, "setAccessibleName"),
    (QWidget, "setAccessibleDescription"), (QLineEdit, "setPlaceholderText"),
    (QProgressDialog, "__init__"), (QProgressDialog, "setLabelText"),
    (QProgressDialog, "setCancelButtonText"), (QProgressBar, "setFormat"), (QStatusBar, "showMessage"),
    (QTabWidget, "addTab"), (QTabWidget, "insertTab"), (QTabWidget, "setTabText"),
    (QTabWidget, "setTabToolTip"), (QTableWidget, "setHorizontalHeaderLabels"),
    (QTableWidget, "setVerticalHeaderLabels"), (QTreeWidget, "setHeaderLabels"),
    (QListWidgetItem, "setToolTip"), (QTableWidgetItem, "setToolTip"), (QTreeWidgetItem, "setToolTip"),
    (QSpinBox, "setSuffix"), (QSpinBox, "setPrefix"), (QDoubleSpinBox, "setSuffix"),
    (QDoubleSpinBox, "setPrefix"), (QAbstractSpinBox, "setSpecialValueText"),
    (QFormLayout, "addRow"), (QFormLayout, "insertRow"), (QDialogButtonBox, "addButton"),
    (QMessageBox, "__init__"), (QMessageBox, "setText"), (QMessageBox, "setInformativeText"),
    (QMessageBox, "setDetailedText"), (QMessageBox, "setWindowTitle"), (QMessageBox, "addButton"),
    (QPainter, "drawText"), (QPainterPath, "addText"), (QTextDocument, "setHtml"),
    (QTextDocument, "setPlainText"), (QFontMetrics, "horizontalAdvance"), (QFontMetrics, "boundingRect"),
    (QFontMetrics, "elidedText"), (QFontMetrics, "size"), (QFontMetricsF, "horizontalAdvance"),
    (QFontMetricsF, "boundingRect"), (QFontMetricsF, "elidedText"), (QFontMetricsF, "size"),
)  # fmt: skip
"""I metodi di cui si traducono tutti i testi che ricevono."""

_FINESTRE = (
    # (classe, metodo, quali argomenti sono testi: gli altri sono percorsi o quello che il coach ha scritto)
    (QMessageBox, "information", (1, 2)), (QMessageBox, "warning", (1, 2)),
    (QMessageBox, "question", (1, 2)), (QMessageBox, "critical", (1, 2)), (QMessageBox, "about", (1, 2)),
    (QFileDialog, "getOpenFileName", (1, 3)), (QFileDialog, "getOpenFileNames", (1, 3)),
    (QFileDialog, "getSaveFileName", (1, 3)), (QFileDialog, "getExistingDirectory", (1,)),
    (QInputDialog, "getText", (1, 2)), (QToolTip, "showText", (1,)),
)  # fmt: skip

_da_rimettere: list[tuple[type, str, Any, bool]] = []
_adesso: list[tuple[Traduci, str]] = []
"""La traduzione in uso e la sua lingua; nessuna in italiano."""


def lingua_in_uso() -> str:
    """La lingua dei testi che arrivano a schermo adesso."""
    return _adesso[0][1] if _adesso else DI_PARTENZA


def proposto(nome: str) -> str:
    """Il nome che il programma propone in un campo («cronometro 1»), nella lingua dello schermo: un campo
    non si traduce da sé, perché quello che c'è scritto è del coach."""
    return _adesso[0][0](nome) if _adesso else nome


def scritto(testo: str, nome: str) -> str:
    """Quello che il coach ha lasciato in un campo: se è ancora il nome proposto, il nome com'era, in
    italiano come tutti i nomi del programma."""
    return nome if testo == proposto(nome) else testo


def installa(traduci: Traduci, lingua: str = "en") -> None:
    """Da qui in poi i testi arrivano a schermo tradotti. `rimuovi` rimette tutto com'era (per le prove)."""
    rimuovi()
    _adesso.append((traduci, lingua))

    def t(testo: Any) -> Any:
        if isinstance(testo, Dato):
            return str(testo)
        if type(testo) is str:
            return traduci(testo)
        if type(testo) in (list, tuple) and any(type(voce) is str for voce in testo):
            return [t(voce) for voce in testo]
        return testo

    for classe, nome in _TUTTI:
        _metti(classe, nome, _che_traduce(getattr(classe, nome), t))
    for classe, nome, quali in _FINESTRE:
        _metti(classe, nome, staticmethod(_che_traduce_alcuni(getattr(classe, nome), t, quali)))
    _metti(QInputDialog, "getItem", staticmethod(_scelta_fra_voci(QInputDialog.getItem, t)))
    _metti_i_testi_che_si_rileggono(t)
    _metti_gli_elenchi(t)
    _metti_il_menu_a_tendina(t)


def rimuovi() -> None:
    _adesso.clear()
    while _da_rimettere:
        classe, nome, vecchio, era_suo = _da_rimettere.pop()
        if era_suo:
            setattr(classe, nome, vecchio)
        else:
            delattr(classe, nome)


def _metti(classe: type, nome: str, nuovo: Any) -> None:
    _da_rimettere.append((classe, nome, classe.__dict__.get(nome), nome in classe.__dict__))
    setattr(classe, nome, nuovo)


def _che_traduce(vecchio: Callable, t: Callable[[Any], Any]) -> Callable:
    @wraps(vecchio)
    def nuovo(questo, *argomenti, **per_nome):
        return vecchio(questo, *map(t, argomenti), **{k: t(v) for k, v in per_nome.items()})

    return nuovo


def _che_traduce_alcuni(vecchio: Callable, t: Callable[[Any], Any], quali: tuple[int, ...]) -> Callable:
    def nuovo(*argomenti, **per_nome):
        return vecchio(
            *(t(a) if numero in quali else a for numero, a in enumerate(argomenti)),
            **{k: t(v) if k in ("caption", "title", "label", "filter") else v for k, v in per_nome.items()},
        )

    return nuovo


def _scelta_fra_voci(vecchio: Callable, t: Callable[[Any], Any]) -> Callable:
    """«Scegli una voce»: si vedono tradotte, si ridà quella italiana."""

    def nuovo(genitore, titolo, domanda, voci, *altro, **per_nome):
        tradotte = [t(voce) for voce in voci]
        testo, va = vecchio(genitore, t(titolo), t(domanda), tradotte, *altro, **per_nome)
        return (voci[tradotte.index(testo)] if testo in tradotte else testo), va

    return nuovo


def _metti_i_testi_che_si_rileggono(t: Callable[[Any], Any]) -> None:
    """Etichette e pulsanti: `text()` ridà l'italiano, perché il programma a volte ci aggiunge qualcosa."""
    for classe in (QLabel, QAbstractButton):
        imposta, leggi = classe.setText, classe.text

        def set_text(questo, testo, _imposta=imposta):
            tradotto = t(testo)
            _imposta(questo, tradotto)
            questo.setProperty(ORIGINALE, None if tradotto == testo else str(testo))

        def text(questo, _leggi=leggi):
            return questo.property(ORIGINALE) or _leggi(questo)

        _metti(classe, "setText", set_text)
        _metti(classe, "text", text)
    for classe in (QLabel, QPushButton, QCheckBox, QRadioButton):
        crea = classe.__init__

        def init(questo, *argomenti, _crea=crea, **per_nome):
            _crea(questo, *map(t, argomenti), **{k: t(v) for k, v in per_nome.items()})
            originale = next((a for a in argomenti if isinstance(a, str)), per_nome.get("text"))
            if originale is not None and t(originale) != originale:
                questo.setProperty(ORIGINALE, str(originale))

        _metti(classe, "__init__", init)


def _metti_gli_elenchi(t: Callable[[Any], Any]) -> None:
    """Le voci degli elenchi, delle tabelle e degli alberi."""
    for classe in (QListWidgetItem, QTableWidgetItem):
        crea, imposta, leggi = classe.__init__, classe.setText, classe.text

        def init(questo, *argomenti, _crea=crea, **per_nome):
            _crea(questo, *map(t, argomenti), **per_nome)
            originale = next((a for a in argomenti if isinstance(a, str)), None)
            if originale is not None and t(originale) != originale:
                questo.setData(RUOLO_ORIGINALE, str(originale))

        def set_text(questo, testo, _imposta=imposta):
            tradotto = t(testo)
            _imposta(questo, tradotto)
            questo.setData(RUOLO_ORIGINALE, None if tradotto == testo else str(testo))

        def text(questo, _leggi=leggi):
            return questo.data(RUOLO_ORIGINALE) or _leggi(questo)

        _metti(classe, "__init__", init)
        _metti(classe, "setText", set_text)
        _metti(classe, "text", text)

    aggiungi, inserisci = QListWidget.addItem, QListWidget.insertItem

    def add_item(questo, voce):
        aggiungi(questo, QListWidgetItem(voce) if isinstance(voce, str) else voce)

    def add_items(questo, voci):
        for voce in voci:
            add_item(questo, voce)

    def insert_item(questo, riga, voce):
        inserisci(questo, riga, QListWidgetItem(voce) if isinstance(voce, str) else voce)

    _metti(QListWidget, "addItem", add_item)
    _metti(QListWidget, "addItems", add_items)
    _metti(QListWidget, "insertItem", insert_item)

    crea_ramo, imposta_ramo, leggi_ramo = (
        QTreeWidgetItem.__init__, QTreeWidgetItem.setText, QTreeWidgetItem.text,
    )  # fmt: skip

    def init_ramo(questo, *argomenti, **per_nome):
        crea_ramo(questo, *map(t, argomenti), **per_nome)
        testi = next((a for a in argomenti if isinstance(a, (list, tuple))), ())
        for colonna, testo in enumerate(testi):
            if isinstance(testo, str) and t(testo) != testo:
                questo.setData(colonna, RUOLO_ORIGINALE, str(testo))

    def set_text_ramo(questo, colonna, testo):
        tradotto = t(testo)
        imposta_ramo(questo, colonna, tradotto)
        questo.setData(colonna, RUOLO_ORIGINALE, None if tradotto == testo else str(testo))

    def text_ramo(questo, colonna):
        return questo.data(colonna, RUOLO_ORIGINALE) or leggi_ramo(questo, colonna)

    _metti(QTreeWidgetItem, "__init__", init_ramo)
    _metti(QTreeWidgetItem, "setText", set_text_ramo)
    _metti(QTreeWidgetItem, "text", text_ramo)


def _metti_il_menu_a_tendina(t: Callable[[Any], Any]) -> None:
    """I menu a tendina: il dato di una voce (può essere un testo) non si tocca, e `currentText` ridà
    l'italiano. Dove si può anche scrivere, quello che il coach scrive resta com'è."""
    aggiungi, inserisci = QComboBox.addItem, QComboBox.insertItem
    imposta_voce, leggi_voce = QComboBox.setItemText, QComboBox.itemText
    testo_ora, imposta_ora = QComboBox.currentText, QComboBox.setCurrentText

    def ricorda(questo, riga: int, testo: str) -> None:
        questo.setItemData(riga, str(testo), RUOLO_ORIGINALE)

    def separa(argomenti: tuple, per_nome: dict) -> tuple[list, str]:
        """Gli argomenti con il primo testo tradotto, e quel testo: quello dopo è il dato della voce."""
        pronti, testo = [], ""
        for argomento in argomenti:
            if testo == "" and isinstance(argomento, str):
                testo = argomento
                argomento = t(argomento)
            pronti.append(argomento)
        if "text" in per_nome:
            testo = per_nome["text"]
            per_nome["text"] = t(testo)
        return pronti, testo

    def add_item(questo, *argomenti, **per_nome):
        pronti, testo = separa(argomenti, per_nome)
        aggiungi(questo, *pronti, **per_nome)
        ricorda(questo, questo.count() - 1, testo)

    def add_items(questo, testi):
        for testo in testi:
            add_item(questo, testo)

    def insert_item(questo, riga, *argomenti, **per_nome):
        pronti, testo = separa(argomenti, per_nome)
        inserisci(questo, riga, *pronti, **per_nome)
        ricorda(questo, min(max(riga, 0), questo.count() - 1), testo)

    def set_item_text(questo, riga, testo):
        imposta_voce(questo, riga, t(testo))
        ricorda(questo, riga, testo)

    def item_text(questo, riga):
        originale = questo.itemData(riga, RUOLO_ORIGINALE)
        return leggi_voce(questo, riga) if originale is None else originale

    def current_text(questo):
        scritto = testo_ora(questo)
        righe = [questo.currentIndex(), *range(questo.count())]
        for riga in righe:
            if riga >= 0 and leggi_voce(questo, riga) == scritto:
                return item_text(questo, riga)
        return scritto

    def find_text(questo, testo, *_come):
        return next((r for r in range(questo.count()) if item_text(questo, r) == testo), -1)

    def set_current_text(questo, testo):
        riga = find_text(questo, testo)
        if riga >= 0:
            questo.setCurrentIndex(riga)
        if riga < 0 or questo.isEditable():
            imposta_ora(questo, testo if riga < 0 else leggi_voce(questo, riga))

    for nome, nuovo in (
        ("addItem", add_item), ("addItems", add_items), ("insertItem", insert_item),
        ("setItemText", set_item_text), ("itemText", item_text), ("currentText", current_text),
        ("findText", find_text), ("setCurrentText", set_current_text),
    ):  # fmt: skip
        _metti(QComboBox, nome, nuovo)
