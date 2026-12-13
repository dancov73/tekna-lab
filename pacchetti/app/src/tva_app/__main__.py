"""Avvio: `tva [video, sessione.tva.json o registrazione Tekna-Cam Lab .json]`."""

from __future__ import annotations

import locale
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QSize, QTimer, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from tva_app.errori import installa as installa_errori
from tva_app.finestra import Finestra
from tva_app.lingua import CHIAVE_LINGUA, DI_PARTENZA, Traduttore, carica_traduzioni, lingua_da_usare
from tva_app.lingua_qt import installa as installa_traduzione
from tva_app.lingua_qt import lingua_in_uso
from tva_app.lingua_qt import rimuovi as rimuovi_traduzione
from tva_app.schermo import mostra
from tva_app.tema import applica_tema
from tva_app.versione import NOME, NOME_E_VERSIONE
from tva_io import e_registrazione_lab

ICONA = Path(__file__).parent / "risorse" / "tekna-videoanalisi.svg"
ICONA_PICCOLA = ICONA.with_name(
    "tekna-videoanalisi-piccola.svg"
)  # fino a 24 punti TEKNA non si legge: solo Lab
MISURE_PICCOLE, MISURE_GRANDI = (16, 20, 24), (32, 40, 48, 64, 128, 256)
NOME_LANCIATORE = "tekna-lab" if getattr(sys, "frozen", False) else "tekna-videoanalisi"
"""Il nome del file .desktop della voce di menu (strumenti/installa-menu.sh): il pannello del
desktop associa la finestra alla sua voce, con la stessa icona."""

NOME_VECCHIO = "Tekna Videoanalisi"
"""Il nome di prima del 4 novembre 2026: le sue impostazioni si riprendono una volta."""
TRADUZIONE_DI_QT = "traduzione_di_qt"


def icona() -> QIcon:
    """L'icona del programma: TEKNA sopra Lab, e solo Lab nelle misure piccole."""
    insieme = QIcon()
    for disegno, misure in ((ICONA_PICCOLA, MISURE_PICCOLE), (ICONA, MISURE_GRANDI)):
        sorgente = QIcon(str(disegno))
        for misura in misure:
            insieme.addPixmap(sorgente.pixmap(QSize(misura, misura), 1.0))
    return insieme


def riprendi_impostazioni(organizzazione: str, nome_vecchio: str, nome: str) -> int:
    """Copia le impostazioni salvate con il nome vecchio sotto quello nuovo, se non ce ne sono ancora.
    Il file vecchio resta dov'è. Restituisce quante voci ha copiato."""
    nuove = QSettings(organizzazione, nome)
    if nuove.allKeys():
        return 0
    vecchie = QSettings(organizzazione, nome_vecchio)
    chiavi = vecchie.allKeys()
    for chiave in chiavi:
        nuove.setValue(chiave, vecchie.value(chiave))
    nuove.sync()
    return len(chiavi)


def metti_la_lingua(applicazione: QApplication, lingua: str | None = None) -> str:
    """La lingua dei testi da qui in poi. All'avvio: TVA_LINGUA se c'è (per le prove), la scelta del coach, o
    quella del computer."""
    if lingua is None:
        scelta = os.environ.get("TVA_LINGUA") or QSettings().value(CHIAVE_LINGUA, None)
        lingua = lingua_da_usare(scelta, QLocale.system().name())
    for vecchia in applicazione.findChildren(QTranslator, TRADUZIONE_DI_QT):
        applicazione.removeTranslator(vecchia)
        vecchia.setParent(None)
    rimuovi_traduzione()
    # Nei campi dei numeri la virgola in italiano, il punto in inglese.
    del_computer = QLocale.system()
    gia_italiano = lingua == DI_PARTENZA and del_computer.language() == QLocale.Language.Italian
    QLocale.setDefault(del_computer if gia_italiano else QLocale(lingua))
    if lingua == DI_PARTENZA:
        # Pulsanti e finestre standard di Qt (Chiudi, Annulla…) in italiano, dalla traduzione inclusa.
        traduzione = QTranslator(applicazione)
        traduzione.setObjectName(TRADUZIONE_DI_QT)
        if traduzione.load("qtbase_it", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            applicazione.installTranslator(traduzione)
    else:
        installa_traduzione(Traduttore(carica_traduzioni(lingua)).traduci, lingua)
    return lingua


class Programma:
    """La finestra aperta. Dalla prima pagina, senza un lavoro aperto, la lingua cambia subito: i testi si
    traducono mentre si mettono, quindi la finestra si rifà, uguale e nello stesso posto."""

    def __init__(self, applicazione: QApplication, **cartelle: Path) -> None:
        self.applicazione = applicazione
        self.cartelle = cartelle
        """Nelle prove: le cartelle dei dati al posto di quelle dell'utente."""
        self.finestra = self._nuova()

    def _nuova(self) -> Finestra:
        # Dopo, non durante il clic: il pulsante della lingua è nella finestra che si chiude.
        return Finestra(
            cambia_lingua=lambda lingua: QTimer.singleShot(0, lambda: self.cambia(lingua)), **self.cartelle
        )

    def cambia(self, lingua: str) -> None:
        vecchia = self.finestra
        if vecchia.analisi is not None or lingua == lingua_in_uso():
            return
        metti_la_lingua(self.applicazione, lingua)
        self.finestra = self._nuova()
        self.finestra.restoreGeometry(vecchia.saveGeometry())
        self.finestra.show()  # prima di chiudere l'altra: senza finestre il programma finisce
        vecchia.close()
        vecchia.deleteLater()


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    # Prima di tutto: da qui in poi un errore imprevisto lascia una traccia.
    installa_errori(cosa=NOME_E_VERSIONE)
    applicazione = QApplication.instance() or QApplication(sys.argv[:1])
    # Qt imposta la localizzazione del sistema: con quella italiana le librerie C (FFmpeg)
    # scriverebbero i numeri con la virgola.
    locale.setlocale(locale.LC_NUMERIC, "C")
    applicazione.setOrganizationName("K3iron")
    applicazione.setApplicationName(NOME)
    riprendi_impostazioni("K3iron", NOME_VECCHIO, NOME)
    metti_la_lingua(applicazione)  # prima di costruire la finestra: i testi si traducono mentre si mettono
    applicazione.setDesktopFileName(NOME_LANCIATORE)
    applicazione.setWindowIcon(icona())
    applica_tema(applicazione)
    percorso = Path(argomenti[0]).absolute() if argomenti else None
    finestra = Programma(applicazione).finestra
    mostra(finestra)
    # Sessioni, video e registrazioni si aprono a finestra visibile: possono chiedere (un file spostato da
    # ricollegare) o avvisare (un file che non si legge), e senza finestra non si vedrebbe niente.
    if percorso is not None:
        if percorso.name.endswith(".tva.json"):
            QTimer.singleShot(0, lambda: finestra.apri_sessione_da_file(percorso))
        elif e_registrazione_lab(percorso):
            QTimer.singleShot(0, lambda: finestra.apri_registrazione_lab(percorso))
        else:
            QTimer.singleShot(0, lambda: finestra.apri_video(percorso))
    return applicazione.exec()


if __name__ == "__main__":
    sys.exit(main())
