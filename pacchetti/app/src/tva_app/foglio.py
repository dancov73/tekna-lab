"""Il foglio per il campo (decisione del 02/12/2026, `tekna-lab-tipi-di-analisi.md` §4.8: la prima tavola con
le misure della terza): un A4 con la pianta della scena da fare, in scala, e la tabella di che cosa mettere in
pista, con le caselle da spuntare a penna. Si salva come PDF o si stampa, da «Come farla» nella scheda
«Dall'alto» e dalla finestra «Prepara la ripresa».

Ogni cosa ha due misure che partono da righe che in pista ci sono (`tva_core.foglio`): lungo la corsa dalla
linea di partenza, di traverso dalla riga della corsia più vicina; la camera anche la diagonale fino a ogni
palina, per controllare. Le paline prendono una lettera, dalla linea in avanti: la stessa nella pianta e nella
tabella. Sul foglio non c'è nessun dato dell'atleta: il titolo è il nome della scena (che non ne ha), o
«Prossima ripresa» per una prova aperta, mai il nome del file.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF, QPoint, QSize, QSizeF, QStandardPaths, Qt, QUrl
from PySide6.QtGui import (
    QFont,
    QFontDatabase,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QTextDocument,
    QTextFormat,
    QTextTable,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QPushButton, QWidget

from tva_app.come_farla import DA_VEDERE, DALLA_PROVA, PROFILO_DELLA_PROVA, copia, pianta_da_fare
from tva_app.controllo import Analisi
from tva_app.dall_alto import DisegnoDellaPianta
from tva_app.piani import riferimenti
from tva_app.pianta import CARTA, CosaNellaPianta, Pianta, campo, da_dove
from tva_app.tema import ARANCIONE, FAMIGLIA, NERO
from tva_core import LINEA, Piano, nome_del_tipo
from tva_core.come_farla import CameraDaFare, Controllo, CosaDaVedere, quello_che_vedrai
from tva_core.foglio import (
    PalinaDelFoglio,
    ai_lati,
    controlli_della_camera,
    di_traverso,
    girata_a_parole,
    lettera,
    lungo_la_corsa,
    nota_della_palina,
)
from tva_core.pianta import DA_DOVE, FormaPista, Pista

TITOLO_DELLA_PROVA = "Prossima ripresa"
"""Il titolo del foglio fatto da una prova aperta: il nome del file può avere il nome dell'atleta."""
MARGINE_MM = 12.0
LARGHEZZA_DELLA_PIANTA = 703
"""La pianta sul foglio, in pixel a 96 dpi: 186 mm, la larghezza dell'A4 meno i margini."""
ALTEZZA_DELLA_PIANTA = (230, 330)
"""Fra quanto sta l'altezza della pianta sul foglio, negli stessi pixel: da 61 a 87 mm, perché la tabella stia
sullo stesso foglio anche con quattro paline e qualche segno."""
DENSITA = 4
"""La pianta si disegna quattro volte più fitta: sul foglio sono quasi 400 punti per pollice."""
COLONNE = (4, 17, 18, 34, 27)
"""Le colonne della tabella, in percento: la casella, che cosa, lungo la corsa, di traverso, le note."""
TABELLE_PRIMA_DELLE_RIGHE = 2
"""Nel foglio, prima delle righe da mettere in pista, ci sono due tabelle: l'intestazione e i titoli delle
colonne."""
VERDE_CARTA = "#2E8B57"
GRIGIO_CARTA = "#5C5C5C"
ARANCIONE_CARTA = "#C26A00"

_FORME = {
    FormaPista.APERTO: "all'aperto",
    FormaPista.INDOOR_RETTILINEO: "indoor, rettilineo",
    FormaPista.INDOOR_ANELLO: "indoor, anello",
    FormaPista.SU_MISURA: "pista su misura",
}
OGGETTI_SUL_FOGLIO = ("blocco", "ostacolo", "asse", "fotocellula", "segno")
"""Gli oggetti della pianta che vanno nella tabella, dopo la linea e le paline e prima dei segni del coach."""
SENZA_OTTICA = "scegli un'ottica: senza, non si sa quanto vede la camera"
SENZA_TRATTO = "la camera è sull'asse o guarda troppo di lato: non si sa fin dove vede"
AVVISI_DELLA_CAMERA = ("senza un'ottica", "la camera è sull'asse")
"""Gli avvisi della pianta che il foglio dice già in «Quello che vedrai»."""
_NOTE = {
    "fotocellula": "la porta",
    "blocco": "i blocchi di partenza",
    "asse": "c'è in pista: serve da controllo",
    "segno": "riferimento a terra della calibrazione",
    "contrassegno": "segno a terra",
}


@dataclass(frozen=True)
class RigaDelFoglio:
    cosa: str
    lungo: str
    traverso: str
    note: str = ""


@dataclass(frozen=True)
class Foglio:
    titolo: str
    sottotitolo: str
    quando: date
    pianta: Pianta
    """La pianta da disegnare: solo quello che va messo in pista, le paline con la loro lettera."""
    righe: tuple[RigaDelFoglio, ...]
    camera: tuple[str, ...]
    """Le misure per controllare la camera montata."""
    telefono: str
    vedrai: tuple[Controllo, ...]
    piede: tuple[str, ...]
    da_sapere: tuple[str, ...] = ()
    """Quello che la scena non dice e conta per le misure: una larghezza delle corsie non scritta, una palina
    senza segni, paline che non bastano per calibrare."""


# --------------------------------------------------------------------------- che cosa c'è sul foglio


def _metri(valore: float) -> str:
    return f"{valore:.2f}".replace(".", ",")


def _pista_a_parole(pista: Pista) -> str:
    if pista.senza_corsie:
        larga = pista.bordi()[-1] - pista.bordi()[0]
        return f"senza corsie, campo largo {_metri(float(larga))} m"
    return (
        f"{_FORME[pista.forma]}, {pista.quante_corsie} corsie da {_metri(pista.larghezza_della_corsia_m)} m"
        f" · atleta in corsia {min(pista.corsia_atleta, pista.quante_corsie)}"
    )


def _piede(pista: Pista, origine: str) -> list[str]:
    righe = []
    if pista.senza_corsie:
        righe.append(
            "Senza corsie: di traverso si misura dall'asse di corsa, da segnare prima a terra (un nastro "
            "all'inizio e uno alla fine). Destra e sinistra sono quelle di chi corre."
        )
    else:
        if pista.forma in (FormaPista.APERTO, FormaPista.INDOOR_RETTILINEO):
            righe.append(
                "Corsie da 1,22 m compresa la riga di destra, righe da 5 cm (World Athletics, Competition "
                "and Technical Rules, TR14)."
            )
        elif pista.larghezza_m is None:
            righe.append(
                f"Corsie da {_metri(pista.larghezza_della_corsia_m)} m: la larghezza non è scritta, è "
                + ("una via di mezzo (sull'anello indoor World Athletics le vuole fra 0,90 e 1,10 m)."
                   if pista.forma is FormaPista.INDOOR_ANELLO else "quella delle piste all'aperto.")
            )  # fmt: skip
        elif pista.forma is FormaPista.INDOOR_ANELLO:
            righe.append(
                f"Corsie da {_metri(pista.larghezza_della_corsia_m)} m, come le ha scritte il coach "
                "(sull'anello indoor World Athletics le vuole fra 0,90 e 1,10 m)."
            )
        else:
            righe.append(f"Corsie da {_metri(pista.larghezza_della_corsia_m)} m, misurate dal coach.")
        righe.append(
            "Di traverso si misura dal bordo della riga dalla parte della cosa da mettere, dove si aggancia "
            "il metro. Destra e sinistra sono quelle di chi corre."
        )
    if origine != "dalla linea di partenza":
        righe.append(f"I metri lungo la corsa si contano {origine}: la scena non ha la linea di partenza.")
    righe.append("Scena da fare preparata con Tekna Lab · sul foglio non c'è nessun dato dell'atleta.")
    return righe


def _telefono(camera: CameraDaFare) -> str:
    ottica = camera.ottica
    if ottica is None:
        return "nessuna ottica scelta: non si sa quanto vede la camera"
    stesso = "con lo stesso obiettivo, la stessa risoluzione e lo stesso zoom"
    if ottica.id is not None:  # un dispositivo della libreria
        return ottica.nome
    if ottica.nome in (DALLA_PROVA, PROFILO_DELLA_PROVA):
        return f"lo stesso della prova, {stesso}"
    return f"lo stesso della scena da cui si parte ({ottica.nome}), {stesso}"


def fai_il_foglio(
    titolo: str,
    tipo: str,
    fatta: Pianta,
    camera: CameraDaFare,
    altezze: Mapping[str, tuple[float, ...]],
    quando: date | None = None,
) -> Foglio:
    """Il foglio dalla pianta della ripresa da fare e dalla camera da piazzare; `altezze` dà, per la chiave
    di ogni palina della pianta, le altezze dei suoi segni."""
    da, pista = da_dove(fatta.origine), fatta.pista
    sulla = [c for c in fatta.cose if c.sulla_pianta]
    paline = sorted((c for c in sulla if c.tipo == "palina"), key=lambda c: c.x)
    nomi = {c.chiave: lettera(n) for n, c in enumerate(paline)}
    righe = []
    linea = next((c for c in sulla if c.tipo == LINEA), None)
    if linea is not None:
        dove = "lo zero dei metri" if da == "linea" else lungo_la_corsa(linea.x, da)
        righe.append(RigaDelFoglio("Linea di partenza", dove, "", "c'è in pista: da qui si misura in avanti"))
    for cosa in paline:
        palina = PalinaDelFoglio(cosa.x, tuple(altezze.get(cosa.chiave, ())))
        righe.append(
            RigaDelFoglio(
                f"Palina {nomi[cosa.chiave]}", lungo_la_corsa(cosa.x, da), di_traverso(0.0, pista),
                nota_della_palina(palina),
            )
        )  # fmt: skip
    oggetti = sorted((c for c in fatta.cose if c.tipo in OGGETTI_SUL_FOGLIO), key=lambda c: c.x)
    segni = [c for c in fatta.cose if c.tipo == "contrassegno"]
    for cosa in [*oggetti, *segni]:
        righe.append(_riga(cosa, da, pista))
    righe.append(
        RigaDelFoglio(
            "Camera", lungo_la_corsa(camera.x_m, da), di_traverso(camera.z_m, pista),
            f"alta {_metri(camera.alta_m)} m, da terra al centro dell'obiettivo · "
            f"{girata_a_parole(camera.girata_gradi)}",
        )
    )  # fmt: skip
    # La pianta del foglio mostra tutto quello che va messo in pista: non si ferma al campo di analisi.
    tutta = replace(pista, campo_da_m=None, campo_a_m=None)
    con_le_lettere = tuple(replace(c, nome=nomi[c.chiave]) if c.chiave in nomi else c for c in sulla)
    da_m, a_m = campo(tutta, list(con_le_lettere), fatta.camera)
    disegnata = replace(
        fatta, pista=tutta, cose=con_le_lettere, camera_prima=None, avvisi=(), da_m=da_m, a_m=a_m
    )
    da_vedere = [CosaDaVedere(c.tipo, c.nome, c.x) for c in con_le_lettere if c.tipo in DA_VEDERE]
    vedrai = quello_che_vedrai(camera.tratto(), da_vedere, camera.mm_per_pixel(), paline_per_nome=True)
    if not vedrai:
        vedrai = [Controllo(False, SENZA_OTTICA if camera.ottica is None else SENZA_TRATTO)]
    da_sapere = [a for a in fatta.avvisi if not a.startswith(AVVISI_DELLA_CAMERA)]
    if pista.forma is FormaPista.SU_MISURA and pista.larghezza_m is None and not pista.senza_corsie:
        da_sapere.append("scrivi quanto sono larghe le corsie: le misure di traverso dipendono da loro")
    palina_x = [PalinaDelFoglio(c.x) for c in paline]
    return Foglio(
        titolo.strip() or "Scena da fare",
        f"{nome_del_tipo(tipo)} · {_pista_a_parole(pista)} · metri {fatta.origine}",
        quando or date.today(),
        disegnata,
        tuple(righe),
        tuple(controlli_della_camera(camera, palina_x, da)),
        _telefono(camera),
        tuple(vedrai),
        tuple(_piede(pista, fatta.origine)),
        tuple(da_sapere),
    )


def _riga(cosa: CosaNellaPianta, da: str, pista: Pista) -> RigaDelFoglio:
    """La riga di un oggetto o di un segno. Uno che non sta sulla pianta (si sa solo la sua distanza da un
    punto che la pianta non ha) va sul foglio lo stesso, con la distanza che ha."""
    traverso = ai_lati(cosa.z, pista) if cosa.tipo == "fotocellula" else di_traverso(cosa.z, pista)
    alto = [parte for parte in cosa.misure.split(" · ") if parte.startswith("alto ")]
    note = [*([_NOTE[cosa.tipo]] if cosa.tipo in _NOTE else []), *alto]
    if cosa.sulla_pianta:
        return RigaDelFoglio(cosa.nome, lungo_la_corsa(cosa.x, da), traverso, " · ".join(note))
    perche = cosa.stato.removeprefix("fuori pianta: ")
    if cosa.tipo == "contrassegno":
        # i suoi metri si contano da dove li contava la pianta quando è stato messo
        suo = next((chiave for chiave, detto in DA_DOVE.items() if perche.endswith(detto)), da)
        lungo = lungo_la_corsa(cosa.x, suo)
    else:
        lungo = cosa.misure.split(" · ")[0]
    return RigaDelFoglio(cosa.nome, lungo, traverso, " · ".join([*note, f"non è sulla pianta: {perche}"]))


def foglio_della_prova(analisi: Analisi, quando: date | None = None) -> Foglio:
    """Il foglio della ripresa da fare preparata in «Come farla» sulla prova aperta."""
    fatta, da_fare = pianta_da_fare(analisi), copia(analisi)
    per_x: dict[float, set[float]] = {}
    for riferimento in riferimenti(analisi, Piano.MOTO):
        per_x.setdefault(round(riferimento.x, 2), set()).add(round(riferimento.y, 3))
    altezze = {
        f"palina da fare {n}": tuple(sorted(per_x.get(round(da, 2), ())))
        for n, (da, _x) in enumerate(da_fare.paline)
    }
    return fai_il_foglio(TITOLO_DELLA_PROVA, analisi.tipo_analisi, fatta, da_fare.camera, altezze, quando)


# --------------------------------------------------------------------------- il foglio stampato


def immagine_della_pianta(fatta: Pianta, larghezza: int = LARGHEZZA_DELLA_PIANTA) -> QImage:
    """La pianta con i colori da carta, le paline con la loro lettera: un'immagine fitta, da mettere sul
    foglio larga `larghezza` pixel a 96 dpi."""
    disegno = DisegnoDellaPianta()
    disegno.setMinimumHeight(0)  # sullo schermo almeno 240 pixel; sul foglio quanto serve alla pianta
    disegno.colori, disegno.lettere = CARTA, True
    altezza = disegno.altezza_per(fatta, larghezza, *ALTEZZA_DELLA_PIANTA)
    disegno.resize(larghezza, altezza)
    disegno.mostra(fatta)
    immagine = QImage(
        QSize(larghezza * DENSITA, altezza * DENSITA), QImage.Format.Format_ARGB32_Premultiplied
    )
    immagine.setDevicePixelRatio(DENSITA)
    immagine.fill(Qt.GlobalColor.white)
    pittore = QPainter(immagine)
    disegno.render(pittore, QPoint(0, 0))
    pittore.end()
    disegno.deleteLater()
    return immagine


def html_del_foglio(foglio: Foglio, larghezza: int, altezza: int) -> str:
    """Il foglio come pagina: l'intestazione, la pianta (l'immagine «pianta.png»), la tabella, la camera, il
    telefono, quello che vedrai e le regole."""
    e = lambda testo: escape(testo, quote=False)  # noqa: E731
    cella = 'style="border-bottom: 1px solid #C8C8C8"'
    larghe = [f'{cella} width="{w}%"' for w in COLONNE]
    tabella = (
        '<table width="100%" border="0" cellspacing="0" cellpadding="3" style="border-collapse:collapse">'
    )
    # Ogni riga è una tabella a sé, con le stesse colonne: così una riga non si spezza fra due fogli.
    righe = "".join(
        f'{tabella}<tr><td {larghe[0]}><span style="font-size:12pt">☐</span></td>'
        f"<td {larghe[1]}><b>{e(r.cosa)}</b></td><td {larghe[2]}>{e(r.lungo)}</td>"
        f"<td {larghe[3]}>{e(r.traverso)}</td><td {larghe[4]}>{e(r.note)}</td></tr></table>"
        for r in foglio.righe
    )
    da_sapere = "".join(
        f'<br><b style="color:{ARANCIONE_CARTA}">!</b> {e(testo)}' for testo in foglio.da_sapere
    )
    camera = "".join(f"<li>{e(c)}</li>" for c in foglio.camera)
    segni = [(VERDE_CARTA, "✓") if c.va_bene else (ARANCIONE_CARTA, "!") for c in foglio.vedrai]
    vedrai = "<br>".join(
        f'<b style="color:{colore}">{segno}</b> {e(c.testo)}'
        for (colore, segno), c in zip(segni, foglio.vedrai, strict=True)
    )
    piede = " ".join(e(r) for r in foglio.piede)
    return f"""
<table width="100%" cellspacing="0" cellpadding="0"><tr>
<td><span style="color:{ARANCIONE}; font-size:8pt; font-weight:600">FOGLIO PER IL CAMPO</span><br>
<span style="font-size:16pt; font-weight:600">{e(foglio.titolo)}</span><br>
<span style="color:{GRIGIO_CARTA}">{e(foglio.sottotitolo)}</span>{da_sapere}</td>
<td align="right" valign="top" style="color:{GRIGIO_CARTA}; font-size:8pt">Tekna Lab<br>preparato il
{foglio.quando:%d/%m/%Y}</td></tr></table>
<p><img src="pianta.png" width="{larghezza}" height="{altezza}"></p>
<p style="font-size:10pt; font-weight:600; margin-top:6px">Da mettere in pista</p>
{tabella}<tr style="color:{GRIGIO_CARTA}"><th {larghe[0]}></th>
<th {larghe[1]} align="left">Che cosa</th><th {larghe[2]} align="left">Lungo la corsa</th>
<th {larghe[3]} align="left">Di traverso</th><th {larghe[4]} align="left">Note</th></tr></table>
{righe}
<p style="font-weight:600; margin-top:8px; margin-bottom:0">Controllo della camera</p>
<ul style="margin-top:2px">{camera}</ul>
<p><b>Telefono:</b> {e(foglio.telefono)}</p>
<p><b>Quello che vedrai</b><br>{vedrai}</p>
<p style="color:{GRIGIO_CARTA}; font-size:7.5pt; margin-top:10px">{piede}</p>
"""


def stampante_a4(percorso: Path | None = None) -> QPrinter:
    """Un A4 in verticale con 12 mm di margine; con `percorso`, un PDF."""
    stampante = QPrinter(QPrinter.PrinterMode.HighResolution)
    stampante.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    stampante.setPageOrientation(QPageLayout.Orientation.Portrait)
    stampante.setPageMargins(
        QMarginsF(MARGINE_MM, MARGINE_MM, MARGINE_MM, MARGINE_MM), QPageLayout.Unit.Millimeter
    )
    stampante.setCreator("Tekna Lab")
    if percorso is not None:
        stampante.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        stampante.setOutputFileName(str(percorso))
    return stampante


def documento_del_foglio(foglio: Foglio, stampante: QPrinter) -> QTextDocument:
    """Il foglio impaginato nei punti della stampante, così i caratteri e la pianta hanno la loro misura vera
    sulla carta; una riga della tabella che starebbe a cavallo di due fogli va tutta sul foglio dopo."""
    immagine = immagine_della_pianta(foglio.pianta)
    altezza = round(immagine.height() / DENSITA)
    documento = QTextDocument()
    documento.documentLayout().setPaintDevice(stampante)
    documento.setDocumentMargin(0)
    carattere = QFont(FAMIGLIA if FAMIGLIA in QFontDatabase.families() else QFont().family())
    carattere.setPointSizeF(9.0)
    documento.setDefaultFont(carattere)
    documento.setDefaultStyleSheet(f"body {{ color: {NERO}; }} th {{ font-weight: 600; }}")
    documento.addResource(QTextDocument.ResourceType.ImageResource, QUrl("pianta.png"), immagine)
    documento.setHtml(html_del_foglio(foglio, LARGHEZZA_DELLA_PIANTA, altezza))
    area = stampante.pageLayout().paintRectPixels(stampante.resolution())
    documento.setPageSize(QSizeF(area.size()))
    _non_spezzare_le_righe(documento, len(foglio.righe))
    return documento


def righe_del_documento(documento: QTextDocument, quante: int) -> list:
    """Le tabelle delle righe da mettere in pista, una per riga, nell'ordine."""
    # Solo le tabelle: l'immagine della pianta fa un riquadro suo, che non è una tabella.
    tabelle = [f for f in documento.rootFrame().childFrames() if isinstance(f, QTextTable)]
    return tabelle[TABELLE_PRIMA_DELLE_RIGHE : TABELLE_PRIMA_DELLE_RIGHE + quante]


def _non_spezzare_le_righe(documento: QTextDocument, quante: int) -> None:
    altezza = documento.pageSize().height()
    for _volta in range(quante):
        disposizione = documento.documentLayout()
        for tabella in righe_del_documento(documento, quante):
            rettangolo = disposizione.frameBoundingRect(tabella)
            a_cavallo = int(rettangolo.top() // altezza) != int((rettangolo.bottom() - 1) // altezza)
            if a_cavallo and rettangolo.height() < altezza:
                formato = tabella.frameFormat()
                formato.setPageBreakPolicy(QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore)
                tabella.setFrameFormat(formato)
                break  # le righe dopo si spostano: si ricontrolla da capo
        else:
            return


def stampa_su(foglio: Foglio, stampante: QPrinter) -> None:
    """Il foglio sulla stampante, o nel PDF."""
    stampante.setDocName(f"Foglio per il campo · {foglio.titolo}")
    documento_del_foglio(foglio, stampante).print_(stampante)


def salva_pdf(foglio: Foglio, percorso: Path) -> None:
    """Il foglio in un PDF A4; OSError se il file non si scrive. Si scrive prima accanto, con un altro nome,
    e poi prende il posto del file: un PDF che c'era resta intero se qualcosa va storto."""
    percorso = Path(percorso)
    provvisorio = percorso.with_name(f".{percorso.stem}.provvisorio.pdf")
    provvisorio.unlink(missing_ok=True)  # uno rimasto da una volta andata storta non deve passare per nuovo
    try:
        stampa_su(foglio, stampante_a4(provvisorio))
        if not provvisorio.is_file() or provvisorio.stat().st_size == 0:
            raise OSError(f"non si scrive {percorso}")
        os.replace(provvisorio, percorso)
    finally:
        provvisorio.unlink(missing_ok=True)


# --------------------------------------------------------------------------- il pulsante


def nome_del_file(foglio: Foglio) -> str:
    """«Foglio per il campo - <titolo>.pdf», senza i caratteri che un nome di file non vuole."""
    titolo = re.sub(r'[\\/:*?"<>|\s]+', " ", foglio.titolo).strip() or "Scena da fare"
    return f"Foglio per il campo - {titolo}.pdf"


def _salva_con_la_finestra(genitore: QWidget, fai: Callable[[], Foglio | None]) -> None:
    foglio = fai()
    if foglio is None:
        return
    cartella = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    proposto = str(Path(cartella or Path.home()) / nome_del_file(foglio))
    scelto, _filtro = QFileDialog.getSaveFileName(
        genitore, "Salva il foglio per il campo", proposto, "PDF (*.pdf)"
    )
    if not scelto:
        return
    percorso = Path(scelto)
    if percorso.suffix.lower() != ".pdf":
        percorso = percorso.with_name(percorso.name + ".pdf")
        # la finestra ha chiesto di sostituire il nome scritto, non questo
        domanda = f"«{percorso.name}» c'è già. Lo sostituisco?"
        if percorso.exists() and QMessageBox.question(genitore, "Foglio per il campo", domanda) != (
            QMessageBox.StandardButton.Yes
        ):
            return
    try:
        salva_pdf(foglio, percorso)
    except OSError as errore:
        QMessageBox.warning(genitore, "Foglio per il campo", f"Il foglio non si è salvato: {errore}")


def _stampa_con_la_finestra(genitore: QWidget, fai: Callable[[], Foglio | None]) -> None:
    foglio = fai()
    if foglio is None:
        return
    stampante = stampante_a4()
    dialogo = QPrintDialog(stampante, genitore)
    dialogo.setWindowTitle("Stampa il foglio per il campo")
    if dialogo.exec() == QDialog.DialogCode.Accepted:
        stampa_su(foglio, stampante)
        if stampante.printerState() == QPrinter.PrinterState.Error:
            QMessageBox.warning(
                genitore, "Foglio per il campo", "La stampa non è andata: controlla la stampante."
            )


def menu_del_foglio(pulsante: QPushButton, fai: Callable[[], Foglio | None]) -> QMenu:
    """«Foglio per il campo…» apre il menu: «Salva PDF…» e «Stampa…». `fai` prepara il foglio al momento,
    con quello che è scritto nei campi."""
    menu = QMenu(pulsante)
    menu.addAction("Salva PDF…", lambda: _salva_con_la_finestra(pulsante.window(), fai))
    menu.addAction("Stampa…", lambda: _stampa_con_la_finestra(pulsante.window(), fai))
    pulsante.setMenu(menu)
    return menu
