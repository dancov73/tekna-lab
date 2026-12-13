"""Aspetto della finestra: tema scuro con i colori K3IRON, il carattere Rubik e le icone disegnate.

I colori del marchio sono nelle linee guida K3IRON v1.1: arancione #FF9900, blu #088ADC, nero #171717.
Le parti dell'interfaccia si riconoscono dal nome (objectName) o da una proprietà («tipo», «passo»,
«ruolo»): il foglio di stile qui sotto le disegna.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QIcon,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

ARANCIONE = "#FF9900"
ARANCIONE_SCURO = "#3A2A10"
ARANCIONE_CHIARO = "#FFD9A0"
BLU = "#088ADC"
BLU_CHIARO = "#4FB3F0"
NERO = "#171717"
FONDO = "#121212"
SUPERFICIE = "#1A1A1A"
PANNELLO = "#181818"
RIQUADRO = "#1C1C1C"
CONTROLLO = "#242424"
BORDO = "#2A2A2A"
BORDO_CONTROLLO = "#3A3A3A"
TESTO = "#EDEDED"
TESTO_TENUE = "#A8A8A8"
TESTO_SPENTO = "#6A6A6A"
VERDE_FATTO = "#46BE64"

RISORSE = Path(__file__).parent / "risorse"
CARATTERI = RISORSE / "caratteri"
FAMIGLIA = "Rubik"
LOGO = RISORSE / "lab.svg"
"""La scritta Lab del marchio, per fondo scuro. Dentro il programma c'è solo lei, senza «Tekna»."""
SPUNTA = RISORSE / "spunta.svg"

ICONE = {
    "momento": '<path d="M5 21V4"/><path d="M5 4h12l-3 4 3 4H5"/>',
    "segno_prima": '<path d="M5 5v14"/><path d="M17 6l-7 6 7 6"/>',
    "segno_dopo": '<path d="M19 5v14"/><path d="M7 6l7 6-7 6"/>',
    "togli_punto": '<circle cx="12" cy="12" r="3.5"/><path d="M4 4l16 16"/>',
    "zoom_intero": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "segui": '<circle cx="17" cy="7" r="2.5"/><path d="M4 19c3-1 4-5 7-6s4-3 5-4" stroke-dasharray="2 3"/>',
    "immagine": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/>'
    '<path d="M21 16l-5-5-8 8"/>',
    "salva": '<path d="M5 4h11l4 4v11a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1z"/><path d="M8 4v5h7V4"/>'
    '<path d="M8 20v-6h8v6"/>',
    "a_parte": '<path d="M14 4h6v6"/><path d="M20 4l-8 8"/>'
    '<path d="M18 14v4a2 2 0 01-2 2H6a2 2 0 01-2-2V8a2 2 0 012-2h4"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "annulla": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 010 12h-3"/>',
    "ripeti": '<path d="M15 14l5-5-5-5"/><path d="M20 9H10a6 6 0 000 12h3"/>',
    "avanti": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "seleziona": '<path d="M5 3l13 8-6 1.5L9 19z"/>',
    "mano": '<path d="M8 12V5.5a1.5 1.5 0 013 0V11M11 10.5V4a1.5 1.5 0 013 0v7M14 11V6a1.5 1.5 0 013 0v7'
    'c0 4-2.5 7-6 7-2.5 0-4-1.4-5.5-3.6L4 14a1.4 1.4 0 012.3-1.6L8 14"/>',
    "punto": '<circle cx="12" cy="12" r="3"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    "linea": '<path d="M5 19L19 5"/>',
    "polilinea": '<path d="M4 18l5-9 6 5 5-9"/>',
    "matita": '<path d="M4 20l1-4L16 5l3 3L8 19z"/><path d="M14 7l3 3"/>',
    "freccia": '<path d="M5 19L19 5M10 5h9v9"/>',
    "freccia_curva": '<path d="M4 18c3-9 9-12 15-11"/><path d="M15 3l4 4-4 4"/>',
    "cerchio": '<circle cx="12" cy="12" r="8"/>',
    "rettangolo": '<rect x="4" y="6" width="16" height="12" rx="1.5"/>',
    "etichetta": '<path d="M5 6h14M12 6v13"/>',
    "numero": '<circle cx="12" cy="12" r="8.5"/><path d="M10.5 9l2-1.5V16.5"/>',
    "angolo": '<path d="M4 19h16M4 19L15 6"/><path d="M10 19a6 6 0 00-2.2-4.6"/>',
    "inclinazione": '<path d="M7 20V4" stroke-dasharray="2 2.5"/><path d="M7 20L16 5"/>'
    '<path d="M7 11a4 4 0 003.2-1.2"/>',
    "distanza": '<path d="M4 12h16M4 8v8M20 8v8"/>',
    "occhio": '<path d="M2 12c3.2-5.6 16.8-5.6 20 0-3.2 5.6-16.8 5.6-20 0z"/><circle cx="12" cy="12" r="3"/>',
    "occhio_chiuso": '<path d="M2 12c3.2-5.6 16.8-5.6 20 0-3.2 5.6-16.8 5.6-20 0z"/><path d="M4 4l16 16"/>',
    "cestino": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "lama": '<circle cx="6" cy="7" r="3"/><circle cx="6" cy="17" r="3"/>'
    '<path d="M8.5 8.5L20 19M8.5 15.5L20 5"/>',
    "riflettore": '<circle cx="12" cy="12" r="4.5"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21"/>'
    '<path d="M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"/>',
    "lente": '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5"/><path d="M7.5 10h5M10 7.5v5"/>',
    "griglia": '<rect x="4" y="4" width="16" height="16" rx="1"/>'
    '<path d="M4 9.3h16M4 14.6h16M9.3 4v16M14.6 4v16"/>',
    "ruota": '<path d="M20 12a8 8 0 11-2.4-5.7"/><path d="M20 4v5h-5"/>',
    "specchia": '<path d="M12 3v18" stroke-dasharray="2 2"/><path d="M9 7L3 17h6zM15 7l6 10h-6z"/>',
    "schermo_intero": '<path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/>',
    "pannello": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
    "grafici": '<path d="M3 17l5-6 4 4 7-9"/>',
    "linea_del_tempo": '<path d="M3 15h18M7 11v8M14 11v8"/>',
    "sul_video": '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z"/><path d="M8 12h8M12 8v8"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10l5-3v10l-5-3"/>',
    # I tipi di analisi, per chiave (tva_core.tipi): le tessere della pagina di benvenuto.
    "tipo_blocchi": '<path d="M2 20h20M6 20l6-5v5M14 20l6-5v5"/>',
    "tipo_corsa": '<path d="M2 20h20M4 20c1.5-7 5-7 6.5 0M13 20c1.5-7 5-7 6.5 0"/>',
    "tipo_ostacoli": '<path d="M6 21V8h12v13M6 12h12"/>',
    "tipo_staffetta": '<rect x="3.5" y="10" width="17" height="4" rx="2" transform="rotate(-35 12 12)"/>',
    "tipo_lungo_triplo": '<path d="M2 20h9M4.5 17.5c4-11.5 11.5-11.5 16 .7"/>'
    '<path d="M13 20h9" stroke-dasharray="1.5 2.5"/>',
    "tipo_alto": '<path d="M4.5 21V6M19.5 21V6M4.5 10h15M8.5 19c1.5-16 5.5-16 7 0"/>',
    "tipo_asta": '<path d="M3 21c2-9 7.5-14.5 15-16M16 4.5h6M20.5 4.5V21"/>',
    "tipo_giavellotto": '<path d="M4 20L20.5 4.5M20.5 4.5H16M20.5 4.5V9"/>',
    "tipo_lanci_in_pedana": '<circle cx="10.5" cy="14.5" r="6.8"/><path d="M10.5 14.5l5.2-4.5"/>'
    '<circle cx="19.5" cy="5.3" r="1.6"/>',
    "tipo_bici": '<circle cx="6" cy="16.5" r="4.1"/><circle cx="18" cy="16.5" r="4.1"/>'
    '<path d="M6 16.5l3.8-7.5h6l2.2 7.5M9.8 9l3.7 7.5M8.2 6.8h3M15.8 9l-.8-2.2h2.2"/>',
    "tipo_misure_3d": '<ellipse cx="12" cy="19.5" rx="8.2" ry="2.6"/><path d="M12 18V7.5"/>'
    '<circle cx="12" cy="4.9" r="1.9"/>'
    '<path d="M18.8 9.8c0 1.5-1.5 2.7-3.8 3.1M15 12.9l1.8-1.7M15 12.9l2.2 1.1"/>',
    "tipo_posturale": '<path d="M12 7.5V22" stroke-dasharray="1.5 2.5"/>'
    '<path d="M6.8 9.8h10.4M8.2 15.8h7.6"/><circle cx="12" cy="4.5" r="1.9"/>',
    "tipo_libera": '<path d="M4 4h6.5v6.5H4zM13.5 4H20v6.5h-6.5zM4 13.5h6.5V20H4zM13.5 13.5H20V20h-6.5z"/>',
}
"""Icone a tratto su una griglia 24×24, come quelle delle tavole di progetto."""


def carica_caratteri() -> str | None:
    """Registra Rubik (licenza SIL OFL 1.1, in risorse/caratteri); None se non si carica."""
    famiglie = set()
    for file in sorted(CARATTERI.glob("*.ttf")):
        identificativo = QFontDatabase.addApplicationFont(str(file))
        if identificativo >= 0:
            famiglie.update(QFontDatabase.applicationFontFamilies(identificativo))
    return FAMIGLIA if FAMIGLIA in famiglie else None


def tavolozza() -> QPalette:
    colori = {
        QPalette.ColorRole.Window: FONDO,
        QPalette.ColorRole.WindowText: TESTO,
        QPalette.ColorRole.Base: RIQUADRO,
        QPalette.ColorRole.AlternateBase: "#222222",
        QPalette.ColorRole.Text: TESTO,
        QPalette.ColorRole.Button: CONTROLLO,
        QPalette.ColorRole.ButtonText: TESTO,
        QPalette.ColorRole.BrightText: "#FFFFFF",
        QPalette.ColorRole.Highlight: ARANCIONE,
        QPalette.ColorRole.HighlightedText: NERO,
        QPalette.ColorRole.Mid: BORDO_CONTROLLO,
        QPalette.ColorRole.Dark: "#0E0E0E",
        QPalette.ColorRole.Light: "#3A3A3A",
        QPalette.ColorRole.Midlight: "#2E2E2E",
        QPalette.ColorRole.Shadow: "#000000",
        QPalette.ColorRole.ToolTipBase: CONTROLLO,
        QPalette.ColorRole.ToolTipText: TESTO,
        QPalette.ColorRole.PlaceholderText: "#777777",
        QPalette.ColorRole.Link: BLU_CHIARO,
    }
    palette = QPalette()
    for ruolo, colore in colori.items():
        palette.setColor(ruolo, QColor(colore))
    for ruolo in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, ruolo, QColor(TESTO_SPENTO))
    return palette


FOGLIO_DI_STILE = f"""
QWidget {{ color: {TESTO}; }}
QMainWindow, QWidget#centro, QWidget#benvenuto {{ background: {FONDO}; }}
QToolTip {{ background: {CONTROLLO}; color: {TESTO}; border: 1px solid {BORDO_CONTROLLO}; padding: 5px; }}
QMenu {{ background: #1F1F1F; border: 1px solid #333333; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {ARANCIONE_SCURO}; color: {ARANCIONE_CHIARO}; }}
QMenu::item:disabled {{ background: transparent; color: {TESTO_SPENTO}; }}
QMenu::separator {{ height: 1px; background: #333333; margin: 4px 8px; }}

QPushButton, QToolButton {{
    background: {CONTROLLO}; border: 1px solid {BORDO_CONTROLLO}; border-radius: 7px; padding: 5px 11px;
}}
QPushButton:hover, QToolButton:hover {{ background: #2C2C2C; border-color: #555555; }}
QPushButton:pressed, QToolButton:pressed {{ background: {RIQUADRO}; }}
QPushButton:checked, QToolButton:checked {{
    background: {ARANCIONE_SCURO}; border-color: {ARANCIONE}; color: {ARANCIONE_CHIARO};
}}
QPushButton:disabled, QToolButton:disabled {{ color: {TESTO_SPENTO}; border-color: {BORDO}; }}
QPushButton[tipo="primario"], QToolButton[tipo="primario"] {{
    background: {ARANCIONE}; color: {NERO}; border: 0; font-weight: 600;
}}
QPushButton[tipo="primario"]:hover, QToolButton[tipo="primario"]:hover {{ background: #FFAD33; }}
QPushButton[tipo="primario"]:disabled, QToolButton[tipo="primario"]:disabled {{
    background: #2A2418; color: {TESTO_SPENTO};
}}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QWidget#barra_alta {{ background: {SUPERFICIE}; border-bottom: 1px solid {BORDO}; }}
QLabel#sessione {{
    background: {CONTROLLO}; border-radius: 13px; padding: 4px 12px; color: #D6D6D6;
}}
QToolButton#menu_principale, QToolButton#icona_barra {{ background: transparent; border: 0; padding: 6px; }}
QToolButton#tipo_analisi {{ border-radius: 13px; padding: 4px 12px; color: #D6D6D6; }}
QToolButton#tipo_analisi[col_tipo="si"] {{
    background: {ARANCIONE_SCURO}; border-color: {ARANCIONE}; color: {ARANCIONE_CHIARO}; font-weight: 600;
}}
QToolButton#menu_principale:hover, QToolButton#icona_barra:hover {{ background: #262626; }}
QToolButton[solo_icona="si"] {{ background: transparent; border: 1px solid transparent; padding: 5px; }}
QToolButton[solo_icona="si"]:hover {{ background: #262626; }}
QToolButton[solo_icona="si"]:checked {{ background: {ARANCIONE_SCURO}; border-color: {ARANCIONE}; }}
QToolButton#tipo_analisi[solo_icona="si"] {{ padding: 2px 0px; border: 1px solid {ARANCIONE}; }}
QToolButton#tipo_analisi[solo_icona="si"]::menu-indicator {{ image: none; }}
QPushButton[passo] {{ border: 0; border-radius: 13px; padding: 6px 12px; }}
QPushButton[passo][fitto="si"] {{ padding: 6px 6px; }}
QPushButton[passo="fatto"] {{ background: #1E2A1F; color: #B9EBC6; }}
QPushButton[passo="attivo"] {{ background: {ARANCIONE}; color: {NERO}; font-weight: 600; }}
QPushButton[passo="dopo"] {{ background: #222222; color: #BDBDBD; }}
QPushButton[passo]:disabled {{ background: #1C1C1C; color: #555555; }}
QFrame[ruolo="trattino"] {{ background: #3A3A3A; }}
QFrame[ruolo="trattino"][fatto="si"] {{ background: {ARANCIONE}; }}

QToolBar#strumenti {{
    background: {SUPERFICIE}; border: 0; border-right: 1px solid {BORDO}; spacing: 2px; padding: 8px 6px;
}}
QToolBar#strumenti QToolButton {{ background: transparent; border: 0; border-radius: 9px; padding: 8px; }}
QToolBar#strumenti QToolButton:hover {{ background: #262626; }}
QToolBar#strumenti QToolButton:checked {{ background: {ARANCIONE_SCURO}; }}
QToolBar#strumenti QToolButton[popupMode="1"] {{ padding-right: 13px; }}
QToolBar#strumenti QToolButton::menu-button {{ border: 0; width: 11px; background: transparent; }}
QToolBar#strumenti QToolButton::menu-arrow {{ width: 7px; height: 7px; }}
QToolBar#strumenti::separator {{ background: #333333; height: 1px; margin: 5px 8px; }}

QWidget#pannello {{ background: {PANNELLO}; }}
QWidget#pannello QScrollArea, QWidget#pannello QScrollArea > QWidget > QWidget {{ background: {PANNELLO}; }}
QLabel[ruolo="occhiello"] {{ color: #FFB84D; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel[ruolo="titolo"] {{ font-size: 18px; font-weight: 600; }}
QLabel[ruolo="sezione"] {{ color: {TESTO_TENUE}; font-weight: 600; margin-top: 6px; }}
QLabel[ruolo="benvenuto"] {{ font-size: 26px; font-weight: 600; }}
QLabel[ruolo="versione"] {{ font-size: 22px; font-weight: 600; }}
QWidget#riga_in_fondo {{ background: {SUPERFICIE}; border-top: 1px solid {BORDO}; }}
QPushButton[tipo="collegamento"] {{
    background: transparent; border: 0; padding: 4px; color: {BLU_CHIARO}; text-decoration: underline;
}}
QPushButton[tipo="collegamento"]:hover {{ color: {TESTO}; }}
QPushButton[tessera="tipo"] {{
    background: {RIQUADRO}; border: 1px solid {BORDO_CONTROLLO}; border-radius: 10px; padding: 0;
}}
QPushButton[tessera="tipo"]:hover {{ background: #222222; border-color: #555555; }}
QPushButton[tessera="tipo"]:checked {{ background: {ARANCIONE_SCURO}; border-color: {ARANCIONE}; }}
QPushButton[tessera="tipo"]:disabled {{ background: #161616; border-color: {BORDO}; }}
QPushButton[tessera="tipo"] QLabel {{ background: transparent; border: 0; }}
QPushButton[tessera="tipo"] QLabel:disabled {{ color: {TESTO_SPENTO}; }}
QLabel[ruolo="nome_tipo"] {{ font-size: 14px; font-weight: 600; }}
QLabel[ruolo="nome_tipo"][scelta="si"] {{ color: {ARANCIONE_CHIARO}; }}
QFrame[ruolo="riquadro"][scelto="si"] {{ border-color: {ARANCIONE}; }}
QPushButton[tipo="voce"] {{ background: transparent; border: 0; border-radius: 6px; padding: 0; }}
QPushButton[tipo="voce"]:hover, QPushButton[tipo="voce"]:focus {{ background: {ARANCIONE_SCURO}; }}
QPushButton[tipo="voce"] QLabel {{ background: transparent; border: 0; }}
QPushButton[riga="lista"] {{ background: transparent; border: 0; text-align: left; padding: 5px 2px; }}
QPushButton[riga="lista"]:hover {{ background: transparent; color: {ARANCIONE_CHIARO}; }}
QPushButton[riga="lista"][stato="prossima"] {{ color: {ARANCIONE_CHIARO}; font-weight: 600; }}
QWidget[riga_lista="prossima"] {{
    background: {ARANCIONE_SCURO}; border: 1px solid {ARANCIONE}; border-radius: 7px;
}}
QWidget[riga_lista="prossima"] QLabel {{ background: transparent; border: 0; }}
QLabel[ruolo="tenue"] {{ color: {TESTO_TENUE}; }}
QFrame[ruolo="riquadro"] {{ background: {RIQUADRO}; border: 1px solid {BORDO}; border-radius: 9px; }}
QFrame[ruolo="riquadro"] QLabel {{ background: transparent; border: 0; }}

QWidget#trasporto {{ background: {SUPERFICIE}; border-top: 1px solid {BORDO}; }}
QStatusBar {{ background: #0E0E0E; color: #8A8A8A; border-top: 1px solid #222222; }}
QStatusBar::item {{ border: 0; }}
QSplitter::handle {{ background: {BORDO}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 3px; background: {FONDO}; }}

QTabWidget::pane {{ border: 0; border-top: 1px solid {BORDO}; }}
QTabBar::tab {{
    background: transparent; color: {TESTO_TENUE}; padding: 7px 9px; border: 0;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{ color: {TESTO}; }}
QTabBar::tab:selected {{ color: {TESTO}; border-bottom: 2px solid {ARANCIONE}; }}

QListWidget, QTableWidget, QLineEdit, QTextEdit, QPlainTextEdit {{
    background: {RIQUADRO}; border: 1px solid #2E2E2E; border-radius: 7px; padding: 3px 6px;
    selection-background-color: {ARANCIONE_SCURO}; selection-color: {ARANCIONE_CHIARO};
}}
QListWidget::item {{ padding: 3px 2px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border: 1px solid #5A5A5A; border-radius: 4px; background: {RIQUADRO};
}}
QCheckBox::indicator:hover {{ border-color: {ARANCIONE}; }}
QCheckBox::indicator:checked {{
    background: {ARANCIONE}; border-color: {ARANCIONE}; image: url("{SPUNTA.as_posix()}");
}}
QCheckBox::indicator:disabled {{ border-color: #3A3A3A; background: #161616; }}
QRadioButton::indicator {{
    width: 14px; height: 14px; border: 1px solid #5A5A5A; border-radius: 8px; background: {RIQUADRO};
}}
QRadioButton::indicator:hover {{ border-color: {ARANCIONE}; }}
QRadioButton::indicator:checked {{
    border-color: {ARANCIONE};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {ARANCIONE}, stop:0.5 {ARANCIONE}, stop:0.62 {RIQUADRO}, stop:1 {RIQUADRO});
}}
QRadioButton::indicator:disabled {{ border-color: #3A3A3A; background: #161616; }}
QHeaderView::section {{
    background: #1F1F1F; color: {TESTO_TENUE}; border: 0; border-bottom: 1px solid {BORDO}; padding: 4px;
}}
QTableCornerButton::section {{ background: #1F1F1F; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {BORDO_CONTROLLO}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: #505050; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QDialog {{ background: {PANNELLO}; }}
QFrame#riquadro_barra {{ background: #1F1F1F; border: 1px solid #333333; }}
QFrame#riquadro_barra QLabel {{ background: transparent; }}
"""


def applica_tema(applicazione: QApplication) -> None:
    """Stile Fusion con la tavolozza scura, Rubik se si carica, il foglio di stile della finestra."""
    applicazione.setStyle("Fusion")
    applicazione.setPalette(tavolozza())
    famiglia = carica_caratteri()
    if famiglia is not None:
        carattere = QFont(famiglia)
        carattere.setPointSizeF(max(applicazione.font().pointSizeF(), 10.0))
        applicazione.setFont(carattere)
    applicazione.setStyleSheet(FOGLIO_DI_STILE)


def logo(altezza: int) -> QPixmap:
    """La scritta Lab alta così, nelle sue proporzioni, nitida anche sugli schermi ad alta densità."""
    renderer = QSvgRenderer(str(LOGO))
    misura = renderer.defaultSize()
    schermo = QGuiApplication.primaryScreen()
    scala = max(2.0, schermo.devicePixelRatio() if schermo is not None else 1.0)
    larghezza = round(altezza * misura.width() / misura.height())
    immagine = QPixmap(round(larghezza * scala), round(altezza * scala))
    immagine.fill(Qt.GlobalColor.transparent)
    pittore = QPainter(immagine)
    renderer.render(pittore, QRectF(immagine.rect()))
    pittore.end()
    immagine.setDevicePixelRatio(scala)
    return immagine


def icona(nome: str, colore: str = "#D6D6D6", lato: int = 22) -> QIcon:
    """L'icona a tratto, nitida anche sugli schermi ad alta densità; spenta in grigio."""
    icona_ = QIcon()
    for modo, tinta in ((QIcon.Mode.Normal, colore), (QIcon.Mode.Disabled, TESTO_SPENTO)):
        for scala in (1, 2):
            icona_.addPixmap(_disegna(ICONE[nome], tinta, lato * scala), modo)
    return icona_


def icona_interruttore(nome: str, lato: int = 18) -> QIcon:
    """L'icona di un interruttore: grigia se spento, arancione chiaro se acceso."""
    icona_ = QIcon()
    for stato, tinta in ((QIcon.State.Off, TESTO_TENUE), (QIcon.State.On, ARANCIONE_CHIARO)):
        for scala in (1, 2):
            icona_.addPixmap(_disegna(ICONE[nome], tinta, lato * scala), QIcon.Mode.Normal, stato)
            icona_.addPixmap(_disegna(ICONE[nome], TESTO_SPENTO, lato * scala), QIcon.Mode.Disabled, stato)
    return icona_


def _disegna(tracciato: str, colore: str, lato: int) -> QPixmap:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colore}" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{tracciato}</svg>'
    )
    immagine = QPixmap(lato, lato)
    immagine.fill(Qt.GlobalColor.transparent)
    pittore = QPainter(immagine)
    QSvgRenderer(QByteArray(svg.encode())).render(pittore, QRectF(0, 0, lato, lato))
    pittore.end()
    return immagine


def ridisegna(widget: QWidget) -> None:
    """Dopo aver cambiato una proprietà usata dal foglio di stile."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
