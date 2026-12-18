"""La riga in fondo alla prima pagina, «Informazioni», la guida e la lingua con un lavoro aperto."""

import getpass
import importlib.metadata
import os
import platform
import re
import tomllib
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from tva_app import documenti, informazioni
from tva_app.benvenuto import Benvenuto
from tva_app.documenti import GUIDA_BREVE, LICENZA, MANUALE, FinestraDocumento, FinestraGuida, documento
from tva_app.finestra import DA_QUANDO_RIAPRI, Finestra
from tva_app.informazioni import PARTI, DialogoInformazioni, DialogoParti, dettagli
from tva_app.lingua import CHIAVE_LINGUA, LINGUE
from tva_app.lingua_qt import lingua_in_uso
from tva_app.tema import logo
from tva_app.versione import NOME_E_VERSIONE, VERSIONE

PROGETTO = Path(__file__).resolve().parents[3]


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
def finestra(applicazione, tmp_path):
    QSettings().clear()
    finestra = Finestra(cartella_proxy=tmp_path / "proxy", cartella_libreria=tmp_path / "libreria")
    finestra.resize(1366, 660)
    finestra.show()
    yield finestra
    if finestra.finestra_guida is not None:
        finestra.finestra_guida.close()
    if finestra.analisi is not None:
        finestra.analisi.modificata = False
    finestra.close()


def _clic(pulsante) -> None:
    QTest.mouseClick(pulsante, Qt.MouseButton.LeftButton)


def test_la_versione_si_legge_nel_titolo_e_in_fondo_alla_prima_pagina(finestra):
    assert re.fullmatch(r"\d+\.\d+(\.\d+)?( beta \d+)?", VERSIONE)
    assert finestra.windowTitle() == NOME_E_VERSIONE == f"Tekna Lab {VERSIONE}"
    assert VERSIONE in finestra.centralWidget().in_fondo.versione.text()


def test_la_riga_resta_in_fondo_anche_se_la_pagina_scorre(finestra):
    finestra.resize(1366, 480)  # più bassa di qualunque schermo: la pagina scorre
    pagina = finestra.centralWidget()
    QApplication.processEvents()
    assert isinstance(pagina, Benvenuto)
    riga = pagina.in_fondo
    in_basso = riga.mapTo(pagina, QPoint(0, riga.height())).y()
    assert riga.isVisible() and in_basso == pagina.height()
    assert pagina.tessere["libera"].visibleRegion().isEmpty()  # la pagina è più alta della finestra


def test_dal_menu_ci_sono_lingua_guida_e_informazioni(finestra):
    voci = [azione.text().replace("&", "") for azione in finestra.menu_principale.actions()]
    assert voci[-3:] == ["Lingua · Language", "Guida", "Informazioni…"]
    assert [a.text() for a in finestra.menu_lingua.actions()] == list(LINGUE.values())
    assert finestra.azioni_lingua[lingua_in_uso()].isChecked()


def test_copia_i_dettagli_senza_dati_personali(applicazione, monkeypatch):
    dialogo = DialogoInformazioni(lambda: None)
    dialogo.copia.click()
    copiato = QGuiApplication.clipboard().text()
    assert copiato == dettagli() and copiato.startswith(NOME_E_VERSIONE)
    assert platform.platform() in copiato and copiato.endswith(lingua_in_uso())
    assert str(Path.home()) not in copiato
    for nome in filter(None, (platform.node(), getpass.getuser())):  # del computer e di chi lo usa
        assert not re.search(rf"\b{re.escape(nome)}\b", copiato)
    assert dialogo.copia.text() == "Copiati ✓"
    dialogo.timer_copiati.timeout.emit()
    assert dialogo.copia.text() == "Copia i dettagli"


def test_la_cartella_degli_errori(applicazione, tmp_path, monkeypatch):
    aperte, dette = [], []
    monkeypatch.setattr(informazioni, "percorso_registro", lambda: tmp_path / "log" / "tva.log")
    monkeypatch.setattr(informazioni.QDesktopServices, "openUrl", lambda url: aperte.append(url) or True)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: dette.append(a[2]))
    dialogo = DialogoInformazioni(lambda: None)
    dialogo.cartella.click()  # non c'è ancora: si dice dove sarebbe
    assert not aperte and str(tmp_path / "log") in dette[0]
    (tmp_path / "log").mkdir()
    dialogo.cartella.click()
    assert len(dette) == 1 and Path(aperte[0].toLocalFile()) == tmp_path / "log"


def test_dalle_informazioni_alla_guida_e_al_codice(applicazione, monkeypatch):
    chiamate, dette = [], []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: dette.append(a[2]))
    dialogo = DialogoInformazioni(lambda: chiamate.append("guida"))
    dialogo.codice.click()
    assert VERSIONE in dette[0] and 'href="https://github.com/dancov73/tekna-lab"' in dette[0]
    dialogo.pulsante_guida.click()
    assert chiamate == ["guida"] and dialogo.result() == dialogo.DialogCode.Accepted


def _di_cui_ha_bisogno() -> set[str]:
    """I pacchetti che finiscono nel programma, su tutti i sistemi, da `uv.lock`; quelli nostri esclusi."""
    scritti = tomllib.loads((PROGETTO / "uv.lock").read_text(encoding="utf-8"))["package"]
    per_nome = {pacchetto["name"]: pacchetto for pacchetto in scritti}
    visti: set[str] = set()
    da_vedere = ["tva-app", "opensim"]
    while da_vedere:
        nome = da_vedere.pop()
        if nome not in visti:
            visti.add(nome)
            da_vedere += [d["name"] for d in per_nome[nome].get("dependencies", [])]
    return {nome for nome in visti if not nome.startswith("tva-")}


def test_le_parti_fatte_da_altri_ci_sono_tutte(applicazione):
    """Un pacchetto nuovo va aggiunto all'elenco con la sua licenza, uno tolto va tolto."""
    scritte = [pacchetto for parte in PARTI for pacchetto in parte.pacchetti]
    assert len(scritte) == len(set(scritte)) and set(scritte) == _di_cui_ha_bisogno()
    dialogo = DialogoParti()
    tabella = dialogo.tabella
    assert tabella.rowCount() == len(PARTI) and tabella.item(1, 2).text() == "LGPL 3"


def test_le_licenze_sono_quelle_dichiarate_dai_pacchetti():
    sigle = {
        "MIT": "MIT", "MIT-0": "MIT", "BSD 3": "BSD", "Apache 2.0": "Apache", "LGPL 3": "LGPL-3.0",
        "Apache 2.0 o BSD 3": "Apache", "Apache 2.0 o BSD 2": "Apache",
        "Apache 2.0 (dentro, FFmpeg LGPL 2.1)": "Apache",
    }  # fmt: skip
    guardati = 0
    for parte in PARTI:
        for pacchetto in parte.pacchetti:
            try:
                dati = importlib.metadata.metadata(pacchetto)
            except importlib.metadata.PackageNotFoundError:
                continue  # è di un altro sistema, o OpenSim non è installato
            dichiarata = " ".join(
                [
                    dati.get("License-Expression") or "",
                    dati.get("License") or "",
                    *dati.get_all("Classifier", []),
                ]
            )
            assert sigle[parte.licenza] in dichiarata, pacchetto
            guardati += 1
    assert guardati > 10


def test_la_guida_e_nella_lingua_dello_schermo(finestra):
    assert documenti.guida_della_lingua("it") == MANUALE and documenti.guida_della_lingua("en") == GUIDA_BREVE
    _clic(finestra.centralWidget().in_fondo.guida)
    guida = finestra.finestra_guida
    assert guida.isVisible() and guida.percorso.name == documenti.guida_della_lingua(lingua_in_uso())
    guida.close()
    finestra.azione_guida.trigger()
    assert finestra.finestra_guida is guida and guida.isVisible()  # sempre la stessa


def test_l_indice_porta_al_capitolo_e_la_ricerca_gira(applicazione):
    guida = FinestraGuida(documento(MANUALE))
    guida.show()
    QApplication.processEvents()
    assert not guida.altra.isVisible()
    titoli = [guida.indice.item(n).text().strip() for n in range(guida.indice.count())]
    assert (
        titoli[0] == "1. A cosa serve" and "La lingua" in titoli and titoli[-1] == "Storico delle modifiche"
    )
    guida._vai_al_titolo(guida.indice.item(titoli.index("La lingua")))
    assert guida.testo.textCursor().block().text() == "La lingua"
    assert 0 <= guida.testo.cursorRect().top() < 20 and guida.testo.verticalScrollBar().value() > 0
    guida.cerca.setText("pagella della rete")
    assert guida.cerca_ancora() and guida.testo.textCursor().selectedText().lower() == "pagella della rete"
    guida.cerca.setText("principi")  # sta prima di qui: si riparte dall'inizio
    while not guida.esito.text():
        assert guida.cerca_ancora()
    assert guida.esito.text() == "Ricomincia dall'inizio"
    guida.cerca.setText("una parola che non c'è davvero")
    assert not guida.cerca_ancora() and guida.esito.text() == "Non c'è"
    guida.close()


def test_dalla_guida_breve_al_manuale_e_ritorno(applicazione):
    guida = FinestraGuida(documento(GUIDA_BREVE))
    guida.show()
    assert guida.altra.isVisible() and guida.indice.item(0).text() == "Install"
    guida.altra.click()
    assert guida.percorso.name == MANUALE and guida.indice.count() > 50
    guida.altra.click()
    assert guida.percorso.name == GUIDA_BREVE and guida.indice.item(0).text() == "Install"
    guida.close()


def test_la_licenza_e_quella_vera(applicazione):
    finestra = FinestraDocumento("Testo della licenza", documento(LICENZA))
    testo = finestra.testo.toPlainText()
    assert "GNU GENERAL PUBLIC LICENSE" in testo and "Version 3, 29 June 2007" in testo
    assert not finestra.indice.isVisibleTo(finestra)


def test_un_documento_che_manca_si_dice(finestra, monkeypatch):
    dette = []
    monkeypatch.setattr("tva_app.finestra.documento", lambda nome: None)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: dette.append(a[2]))
    finestra._guida()
    assert finestra.finestra_guida is None and "non c'è" in dette[0]


def test_con_un_lavoro_aperto_la_lingua_vale_dalla_prossima_volta(finestra, video_di_prova, monkeypatch):
    rifatte, dette = [], []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: dette.append(a[2]))
    finestra._cambia_lingua = rifatte.append
    finestra.apri_video(video_di_prova, chiedi=False)
    in_uso = lingua_in_uso()
    altra = next(lingua for lingua in LINGUE if lingua != in_uso)
    finestra.azioni_lingua[altra].trigger()
    assert QSettings().value(CHIAVE_LINGUA) == altra
    assert dette == [DA_QUANDO_RIAPRI[altra]] and rifatte == [] and lingua_in_uso() == in_uso
    finestra.azioni_lingua[in_uso].trigger()  # ci ha ripensato: niente da dire
    assert QSettings().value(CHIAVE_LINGUA) == in_uso and len(dette) == 1
    assert finestra.windowTitle().endswith(f"— {NOME_E_VERSIONE}")


def test_il_logo_tiene_le_sue_proporzioni(applicazione):
    disegno = logo(52)
    largo, alto = (misura / disegno.devicePixelRatio() for misura in (disegno.width(), disegno.height()))
    assert alto == pytest.approx(52, abs=0.5) and largo / alto == pytest.approx(1723.6 / 909, rel=0.01)
    immagine = disegno.toImage()

    def colore(x: float, y: float) -> str:
        punto = immagine.pixelColor(int(x / 1723.6 * immagine.width()), int(y / 909 * immagine.height()))
        return punto.name() if punto.alpha() > 200 else ""

    lettere = [colore(115, 500), colore(654, 450), colore(1150, 450), colore(1495, 680)]
    assert lettere == ["#ff9900", "#088adc", "#ffffff", "#088adc"]
    assert colore(1495, 150) == colore(800, 800) == ""  # attorno alle lettere si vede il fondo


def test_logo_e_icona_sono_quelli_dei_file_del_marchio(applicazione):
    """Dentro il programma la scritta Lab; nell'icona TEKNA sopra Lab, sotto i 64 px solo Lab. Lab è il v5."""
    originale = PROGETTO.parents[1] / "Loghi" / "lab_wordmark_negativo_v5.svg"
    if not originale.is_file():
        pytest.skip("la cartella dei loghi sta fuori dal modulo")
    com_era = _disegna(originale, (26, 23, 1723.6, 909))
    scala, piccola = (
        0.381239,
        0.431402,
    )  # la stessa scala dei nomi in tutte le icone (linee guida dei loghi v2)
    lab_in_icona = (171.44, 271.07 + 292 * scala, 1723.6 * scala, 909 * scala)  # Lab, sotto TEKNA
    for nostro in (
        _disegna(documenti.RISORSE / "lab.svg", (0, 0, 1723.6, 909)),
        _disegna(documenti.RISORSE / "tekna-videoanalisi.svg", lab_in_icona),
        _disegna(
            documenti.RISORSE / "tekna-videoanalisi-piccola.svg",
            (128.21, 303.93, 1723.6 * piccola, 909 * piccola),
        ),
    ):
        diversi = sum(
            max(abs(a - b) for a, b in zip(_rgb(nostro, x, y), _rgb(com_era, x, y), strict=True)) > 60
            for x in range(nostro.width())
            for y in range(nostro.height())
        )
        assert diversi < 0.005 * nostro.width() * nostro.height()
    sopra = _disegna(
        documenti.RISORSE / "tekna-videoanalisi.svg", (171.44, 271.07, 1723.6 * scala, 231 * scala)
    )
    colori = {sopra.pixelColor(x, y).name() for x in range(sopra.width()) for y in range(sopra.height())}
    assert "#088adc" in colori and "#ff9900" not in colori and "#ffffff" not in colori


def _rgb(immagine, x: int, y: int) -> tuple[int, int, int]:
    colore = immagine.pixelColor(x, y)
    return colore.red(), colore.green(), colore.blue()


def _disegna(percorso: Path, riquadro: tuple[float, float, float, float]):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    disegno = QSvgRenderer(str(percorso))
    disegno.setViewBox(QRectF(*riquadro))
    immagine = QImage(314, 182, QImage.Format.Format_RGB32)
    immagine.fill(QColor("#171717"))
    pittore = QPainter(immagine)
    disegno.render(pittore, QRectF(immagine.rect()))
    pittore.end()
    return immagine
