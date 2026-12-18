"""Avvio dal menu del desktop: icona del programma e installatore della voce di menu."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tva_app.__main__ import MISURE_GRANDI, MISURE_PICCOLE, NOME_LANCIATORE, icona

PROGETTO = Path(__file__).resolve().parents[3]
INSTALLATORE = PROGETTO / "strumenti" / "installa-menu.sh"


def test_icona_del_programma():
    """TEKNA sopra Lab da 64 px in su; sotto, dove TEKNA non si legge, solo Lab, più grande."""
    from PySide6.QtWidgets import QApplication

    _ = QApplication.instance() or QApplication([])
    insieme = icona()
    assert sorted(m.width() for m in insieme.availableSizes()) == sorted(MISURE_PICCOLE + MISURE_GRANDI)
    for misura in MISURE_PICCOLE + MISURE_GRANDI:
        disegno = insieme.pixmap(misura, misura).toImage()
        lato = disegno.width()
        assert lato >= misura and disegno.pixelColor(lato // 2, lato // 20).name() == "#171717"
        prima = min(y for y in range(lato) for x in range(lato) if _bianco(disegno.pixelColor(x, y)))
        assert (prima / lato < 0.36) == (misura in MISURE_PICCOLE)  # sopra la b c'è posto per TEKNA, o no


def _bianco(colore) -> bool:
    return colore.alpha() > 200 and min(colore.red(), colore.green(), colore.blue()) > 200


@pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("bash") is None,
    reason="la voce di menu del desktop è di Linux (su Windows la mette l'installatore) e serve bash",
)
def test_installatore_della_voce_di_menu(tmp_path):
    ambiente = {**os.environ, "XDG_DATA_HOME": str(tmp_path)}
    esito = subprocess.run([str(INSTALLATORE)], env=ambiente, capture_output=True, text=True, check=False)
    assert esito.returncode == 0, esito.stdout + esito.stderr  # comprende desktop-file-validate, se c'è
    desktop = tmp_path / "applications" / f"{NOME_LANCIATORE}.desktop"
    testo = desktop.read_text(encoding="utf-8")
    assert f'Exec="{PROGETTO}/strumenti/tekna-videoanalisi" %f' in testo
    assert f"Icon={NOME_LANCIATORE}" in testo and "StartupWMClass=Tekna Lab" in testo
    assert "Name=Tekna Lab" in testo
    assert (tmp_path / "icons" / "hicolor" / "scalable" / "apps" / f"{NOME_LANCIATORE}.svg").is_file()
    piccola = tmp_path / "icons" / "hicolor" / "48x48" / "apps" / f"{NOME_LANCIATORE}.svg"
    assert piccola.is_file() and "sotto i 64 px" in piccola.read_text(encoding="utf-8")
    assert os.access(PROGETTO / "strumenti" / "tekna-videoanalisi", os.X_OK)

    esito = subprocess.run([str(INSTALLATORE), "--rimuovi"], env=ambiente, capture_output=True, text=True)
    assert esito.returncode == 0 and not desktop.exists() and not piccola.exists()


def test_impostazioni_dal_nome_vecchio(tmp_path):
    """Col nome nuovo il programma riprende le impostazioni salvate col vecchio, una volta sola."""
    from PySide6.QtCore import QSettings

    from tva_app.__main__ import NOME, NOME_VECCHIO, riprendi_impostazioni

    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    vecchie = QSettings("prova-org", NOME_VECCHIO)
    vecchie.setValue("vista/disposizione", "affiancate")
    vecchie.setValue("riproduzione/velocita", 0.25)
    vecchie.sync()
    assert riprendi_impostazioni("prova-org", NOME_VECCHIO, NOME) == 2
    nuove = QSettings("prova-org", NOME)
    assert nuove.value("vista/disposizione") == "affiancate"
    assert nuove.value("riproduzione/velocita", type=float) == 0.25
    assert QSettings("prova-org", NOME_VECCHIO).value("vista/disposizione") == "affiancate"  # resta
    nuove.setValue("vista/disposizione", "una")
    assert riprendi_impostazioni("prova-org", NOME_VECCHIO, NOME) == 0  # non sovrascrive
    assert QSettings("prova-org", NOME).value("vista/disposizione") == "una"


def test_su_uno_schermo_piccolo_la_finestra_si_apre_a_tutto_schermo():
    from tva_app.schermo import ALTEZZA, BORDI_A, LARGHEZZA, entra_nello_schermo

    assert entra_nello_schermo(1920, 1040)  # un 1920 × 1080 al 100%
    assert entra_nello_schermo(LARGHEZZA, ALTEZZA + BORDI_A // 2)
    assert not entra_nello_schermo(1536, 824)  # lo stesso schermo con le scritte al 125%
    assert not entra_nello_schermo(1280, 680)  # al 150%
    assert not entra_nello_schermo(1366, 728)  # un portatile da 1366 × 768
    assert not entra_nello_schermo(1920, ALTEZZA)  # largo abbastanza, ma la barra del titolo non ci sta


def test_mostra_sceglie_dalla_misura_dello_schermo(monkeypatch):
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication, QMainWindow

    from tva_app import schermo as avvio

    _ = QApplication.instance() or QApplication([])

    class Schermo:
        def __init__(self, larghezza, altezza):
            self._libero = QRect(0, 0, larghezza, altezza)

        def availableGeometry(self):
            return self._libero

    finestra = QMainWindow()
    monkeypatch.setattr(finestra, "screen", lambda: Schermo(1366, 728), raising=False)
    avvio.mostra(finestra)
    assert finestra.isMaximized()
    finestra.close()

    finestra = QMainWindow()
    monkeypatch.setattr(finestra, "screen", lambda: Schermo(2560, 1400), raising=False)
    avvio.mostra(finestra)
    assert not finestra.isMaximized() and finestra.size().width() == avvio.LARGHEZZA
    finestra.close()


def test_una_finestra_non_si_apre_piu_grande_dello_schermo():
    from PySide6.QtCore import QRect

    from tva_app.schermo import misura_che_entra

    assert misura_che_entra(1500, 900, QRect(0, 0, 2560, 1400)) == (1500, 900)
    assert misura_che_entra(1500, 900, QRect(0, 0, 1280, 672)) == (1240, 592)  # un Full HD al 150%
    assert misura_che_entra(640, 520, QRect(0, 0, 1280, 672)) == (640, 520)
    assert misura_che_entra(900, 760, None) == (900, 760)  # senza schermo noto resta com'è
