"""Il registro degli errori: un errore imprevisto finisce nel file e si dice al coach, una volta."""

import os
import sys
import threading
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from tva_app import errori


@pytest.fixture(scope="module")
def applicazione():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ganci(monkeypatch):
    """Dopo la prova tornano i ganci di prima (li rimette `monkeypatch`)."""
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)


@pytest.fixture
def avvisi(monkeypatch, applicazione):
    """Le finestre d'avviso, senza aprirle. Quelle ancora in coda alla fine si chiudono qui: dopo sarebbero
    finestre vere, che nessuno chiude, e la prova successiva resterebbe ferma."""
    avvisi = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _genitore, _titolo, testo, *_a: avvisi.append(testo))
    yield avvisi
    applicazione.processEvents()


def _errore(messaggio: str = "il file non c'è", tipo: type[Exception] = ValueError):
    try:
        raise tipo(messaggio)
    except tipo:
        return sys.exc_info()


def test_un_errore_imprevisto_va_nel_registro_e_si_dice_una_volta(applicazione, ganci, avvisi, tmp_path):
    registro = tmp_path / "registro" / "tva.log"
    gestore = errori.installa(registro, "Tekna Lab di prova")
    assert sys.excepthook == gestore.nel_programma and threading.excepthook == gestore.in_un_lavoro
    assert "avvio: Tekna Lab di prova" in registro.read_text(encoding="utf-8")

    sys.excepthook(*_errore())
    testo = registro.read_text(encoding="utf-8")
    assert "Traceback" in testo and "ValueError: il file non c'è" in testo
    assert avvisi == []  # la finestra si apre dopo, non dentro l'errore
    applicazione.processEvents()
    assert len(avvisi) == 1 and "ValueError: il file non c'è" in avvisi[0] and str(registro) in avvisi[0]

    # Lo stesso errore un'altra volta: nel registro sì, al coach no.
    for _ in range(3):
        sys.excepthook(*_errore())
    applicazione.processEvents()
    assert len(avvisi) == 1 and registro.read_text(encoding="utf-8").count("Traceback") == 4


def test_tanti_errori_diversi_non_aprono_tante_finestre(applicazione, ganci, avvisi, tmp_path):
    errori.installa(tmp_path / "tva.log")

    # Quattro errori diversi (uno stesso errore si dice una volta sola): al quarto non si apre più niente.
    for tipo in (ValueError, KeyError, RuntimeError, ArithmeticError):
        sys.excepthook(*_errore("un errore", tipo))
        applicazione.processEvents()
    assert len(avvisi) == errori.AVVISI_MASSIMI
    assert (tmp_path / "tva.log").read_text(encoding="utf-8").count("Traceback") == 4


def test_l_errore_di_un_lavoro_in_secondo_piano_va_solo_nel_registro(applicazione, ganci, avvisi, tmp_path):
    errori.installa(tmp_path / "tva.log")

    def cade():
        raise RuntimeError("il lavoro è caduto")

    lavoro = threading.Thread(target=cade, name="lavoro di prova")
    lavoro.start()
    lavoro.join()
    applicazione.processEvents()
    testo = (tmp_path / "tva.log").read_text(encoding="utf-8")
    assert "Nel lavoro «lavoro di prova»" in testo and "RuntimeError: il lavoro è caduto" in testo
    assert avvisi == []


def test_senza_console_si_scrive_nel_registro(applicazione, ganci, avvisi, tmp_path, monkeypatch):
    """Su Windows, nel programma installato, `sys.stdout` e `sys.stderr` non ci sono."""
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    errori.installa(tmp_path / "tva.log")
    assert sys.stdout is not None and sys.stderr is sys.stdout
    print("una riga che prima avrebbe dato errore")
    sys.excepthook(*_errore())
    testo = (tmp_path / "tva.log").read_text(encoding="utf-8")
    assert "una riga che prima avrebbe dato errore" in testo and testo.count("Traceback") == 1


def test_il_registro_non_cresce_senza_fine_e_se_non_si_scrive_si_va_avanti(
    applicazione, ganci, avvisi, tmp_path
):
    registro = tmp_path / "tva.log"
    registro.write_text("".join(f"riga {n}\n" for n in range(errori.RIGHE_MASSIME + 10)), encoding="utf-8")
    errori.installa(registro)
    righe = registro.read_text(encoding="utf-8").splitlines()
    assert len(righe) == errori.RIGHE_DA_TENERE + 1 and righe[0] == f"riga {errori.RIGHE_MASSIME + 10 - 2000}"

    occupato = tmp_path / "un file"
    occupato.write_text("x", encoding="utf-8")
    gestore = errori.installa(occupato / "tva.log")  # la cartella non si può creare
    assert gestore.percorso is None and gestore.file is None
    sys.excepthook(*_errore())  # e non dà un altro errore


def test_con_il_disco_pieno_il_programma_parte_lo_stesso(ganci):
    """Il registro si apre ma non si riesce a scriverci."""
    pieno = Path("/dev/full")
    if not pieno.exists():
        pytest.skip("solo dove c'è /dev/full")
    errori.installa(pieno)
