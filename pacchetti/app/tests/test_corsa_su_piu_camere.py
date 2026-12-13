"""Forze, passi e cronometri su una corsa che attraversa due camere sincronizzate.

Camera A a 240 fps vede fino a 8 m; camera B a 200 fps, partita 0,3 s dopo, vede da 6,5 m. Negli
appoggi agiscono forze costanti note. Il terzo appoggio cade nella zona comune ed è segnato da
tutte e due; il quarto lo vede solo B.
"""

from datetime import date

import numpy as np
import pytest

from tva_app.controllo import Analisi
from tva_app.cronometri import Cronometro, Partenza
from tva_core import DEMPSTER_WINTER, Atleta, MisuraAtleta, Piano, applica_omografia
from tva_io import salva_atleta
from tva_io.sintetici import genera_video

MASSA, SCARPE = 60.0, 0.5
FZ, FX = 1500.0, 150.0
RITARDO_B = 0.3
FASI = [("volo", 26), ("contatto", 22), ("volo", 28), ("contatto", 23), ("volo", 27), ("contatto", 22),
        ("volo", 28), ("contatto", 23), ("volo", 26), ("contatto", 5)]  # fmt: skip
"""In 1/240 s; le fasi iniziano a metà tra due frame della camera A."""
OMOGRAFIE = {
    "A": np.array([[30.0, 0, 20], [0, -30, 160], [0.0005, 0, 1]]),
    "B": np.array([[30.0, 0, 20 - 180], [0, -30, 160], [0.0005, 0, 1]]),
}
VISTA = {"A": (-1.0, 8.0), "B": (6.5, 14.0)}
PALINE = {"A": (0.0, 4.0, 8.0), "B": (7.0, 10.5, 14.0)}


def _corsa():
    """Contatti (inizio, fine, lato) in secondi e funzione del centro di massa (x, y) nel tempo."""
    passo_fine = 200
    confini, frame = [], 0
    for tipo, durata in FASI:
        confini.append((tipo, (frame - 0.5) / 240, (frame + durata - 0.5) / 240))
        frame += durata
    dt = 1 / 240 / passo_fine
    t = np.arange(-0.5 / 240, 1.2, dt)
    a = np.zeros((len(t), 2))
    a[:, 1] = -9.81
    for tipo, inizio, fine in confini:
        if tipo == "contatto":
            a[(t >= inizio) & (t < fine)] += (FX / (MASSA + SCARPE), FZ / (MASSA + SCARPE))
    v = np.array([8.0, 0.4]) + np.cumsum(a, axis=0) * dt
    xy = np.array([3.0, 1.0]) + np.cumsum(v, axis=0) * dt
    contatti = [(inizio, fine) for tipo, inizio, fine in confini if tipo == "contatto"]
    lati = ["dx", "sx"] * 3

    def centro(tempi):
        return np.column_stack([np.interp(tempi, t, xy[:, 0]), np.interp(tempi, t, xy[:, 1])])

    return [(i, f, lati[k]) for k, (i, f) in enumerate(contatti)], centro


def _prepara(analisi, nome, inizio_s, contatti, centro):
    video = analisi.video
    veri = inizio_s + (video.tempi_ns - video.tempi_ns[0]) / 1e9
    righe = []
    for x in PALINE[nome]:
        for h in (0.0, 1.0, 2.0):
            punto = f"palina {x:g} m {h:g}"
            if punto not in analisi.tutti_i_punti:
                analisi.aggiungi_punto_libero(punto, fisso=True)
            analisi.vai(0)
            analisi.punto_corrente = punto
            analisi.tocca(*applica_omografia(OMOGRAFIE[nome], [(x, h)])[0])
            righe.append((punto, x, h, False))
    analisi.imposta_calibrazione(Piano.MOTO, righe)
    posizioni = centro(veri)
    visibile = (posizioni[:, 0] >= VISTA[nome][0]) & (posizioni[:, 0] <= VISTA[nome][1])
    a_terra = np.zeros(len(veri), dtype=bool)
    for inizio, fine, _ in contatti:
        a_terra |= (veri >= inizio) & (veri < fine)
    # Il corpo nei voli: tutti i punti del modello sul centro di massa, che quindi è lui.
    in_volo = np.flatnonzero(visibile & ~a_terra)
    pixel = applica_omografia(OMOGRAFIE[nome], posizioni[in_volo])
    for punto in DEMPSTER_WINTER.punti:
        analisi.applica_inseguimento(punto, in_volo.tolist(), [tuple(p) for p in pixel], "prova")
    # La punta del piede a terra, 35 cm davanti al centro di massa al contatto.
    for inizio, fine, lato in contatti:
        dentro = np.flatnonzero(visibile & (veri >= inizio) & (veri < fine))
        x_piede = centro(np.array([inizio]))[0, 0] + 0.35
        pixel = applica_omografia(OMOGRAFIE[nome], [(x_piede, 0.02)] * len(dentro))
        analisi.applica_inseguimento(f"punta {lato}", dentro.tolist(), [tuple(p) for p in pixel], "prova")
    # Gli eventi che la camera vede: nel primo frame dopo l'istante vero.
    eventi = [(0.0 - 0.5 / 240, "stacco sx")]
    for n, (inizio, fine, lato) in enumerate(contatti):
        eventi.append((inizio, f"contatto {lato}"))
        if n < len(contatti) - 1:
            eventi.append((fine, f"stacco {lato}"))
    for istante, etichetta in eventi:
        indice = int(np.searchsorted(veri, istante))
        x = centro(np.array([istante]))[0, 0]
        if indice < len(veri) and VISTA[nome][0] <= x <= VISTA[nome][1]:
            analisi.vai(indice)
            analisi.aggiungi_evento(etichetta)


@pytest.fixture
def corsa_due_camere(tmp_path):
    contatti, centro = _corsa()
    a = genera_video(tmp_path / "corsa_a.mov", [i * 375 for i in range(265)], larghezza=320, altezza=180)
    b = genera_video(tmp_path / "corsa_b.mov", [i * 450 for i in range(160)], larghezza=320, altezza=180)
    analisi = Analisi.da_video(a, cartella_cache=tmp_path / "cache")
    analisi.cartella_atleti = tmp_path / "atleti"
    id_a = analisi.id_video
    _prepara(analisi, "A", 0.0, contatti, centro)
    id_b = analisi.aggiungi_video(b, cartella_cache=tmp_path / "cache")
    analisi.scegli_video(id_b)
    _prepara(analisi, "B", RITARDO_B, contatti, centro)
    # Sincronizzazione esatta da un evento comune: 0,5 s è il frame 120 di A e il 40 di B.
    analisi.scegli_video(id_a)
    analisi.vai(120)
    analisi.segna_evento_comune()
    analisi.scegli_video(id_b)
    analisi.vai(40)
    analisi.aggancia_a_evento_comune("lampo")
    atleta = Atleta("a1b2c3", "Atleta di prova")
    atleta.aggiungi(MisuraAtleta("massa", MASSA, "kg", date(2026, 9, 1)))
    salva_atleta(atleta, analisi.cartella_atleti)
    analisi.scegli_atleta(atleta)
    analisi.imposta_equipaggiamento(SCARPE)
    return analisi, id_a, id_b, contatti, centro


def test_eventi_uniti_senza_doppioni(corsa_due_camere):
    analisi, id_a, id_b, contatti, _ = corsa_due_camere
    eventi = analisi.eventi_uniti()
    contatti_uniti = [e for e in eventi if e.etichetta.startswith("contatto")]
    assert len(contatti_uniti) == len(contatti)  # il terzo, visto da tutte e due, conta una volta
    terzo = contatti_uniti[2]
    assert terzo.video == id_a and terzo.anche == (id_b,)  # vale la camera più veloce
    assert contatti_uniti[3].video == id_b and contatti_uniti[3].anche == ()
    assert all(abs(e.istante_s - c[0]) < 1 / 200 for e, c in zip(contatti_uniti, contatti, strict=True))


def test_forze_su_tutte_e_due_le_camere(corsa_due_camere):
    analisi, id_a, id_b, contatti, _ = corsa_due_camere
    forze = analisi.forze()
    assert [a.contatto[0] for a in forze.appoggi] == [id_a, id_a, id_a, id_b]
    for appoggio in forze.appoggi:
        assert abs(appoggio.forza_verticale_n - FZ) < max(3 * appoggio.incertezza_verticale_n, 5)
        assert abs(appoggio.forza_avanti_n - FX) < max(3 * appoggio.incertezza_avanti_n, 5)
    assert forze.g_misurata == pytest.approx(9.81, abs=0.05)
    # La freccia nella camera B durante l'ultimo appoggio, che solo lei vede.
    analisi.scegli_video(id_b)
    inizio, fine, _ = contatti[3]
    analisi.vai(int(np.searchsorted(RITARDO_B + np.arange(160) / 200, (inizio + fine) / 2)))
    appoggio, _ = analisi.forza_nel_frame()
    assert appoggio.contatto[0] == id_b


def test_passi_sui_due_tratti(corsa_due_camere):
    analisi, _, id_b, contatti, centro = corsa_due_camere
    passi = analisi.passi()
    assert [p.lato for p in passi] == ["dx", "sx", "dx", "sx"] and passi[3].video == id_b
    piedi = [centro(np.array([inizio]))[0, 0] + 0.35 for inizio, _, _ in contatti]
    for k in range(1, 4):
        assert passi[k].lunghezza_m == pytest.approx(piedi[k] - piedi[k - 1], abs=0.01)
        assert passi[k].frequenza_hz == pytest.approx(1 / (contatti[k][0] - contatti[k - 1][0]), rel=0.03)
    assert passi[0].contatto_s == pytest.approx(22 / 240, abs=1e-6)
    assert passi[3].contatto_s == pytest.approx(23 / 240, abs=0.006)  # solo B, a 200 fps
    assert passi[0].volo_s == pytest.approx(28 / 240, abs=1e-6) and passi[3].volo_s == pytest.approx(
        26 / 240, abs=0.006
    )
    assert all(p.forza is not None for p in passi)


def test_cronometro_dalla_camera_a_letto_nella_b(corsa_due_camere):
    analisi, id_a, id_b, _, _ = corsa_due_camere
    analisi.imposta_cronometro(Cronometro("gara", Partenza.EVENTO, evento_partenza="contatto dx"))
    analisi.scegli_video(id_b)
    analisi.vai(100)  # 0,3 + 0,5 = 0,8 s
    ((_, lettura),) = analisi.cronometri_da_mostrare()
    assert lettura.secondi == pytest.approx(0.8 - 26 / 240, abs=1e-6)  # dal primo contatto, visto in A
    analisi.scegli_video(id_a)
    analisi.vai(20)
    cronometro = analisi.cronometro_da_qui()
    assert cronometro.video_partenza == id_a
    analisi.scegli_video(id_b)
    analisi.vai(100)
    letture = {c.nome: lettura for c, lettura in analisi.cronometri_da_mostrare()}
    assert letture[cronometro.nome].secondi == pytest.approx(0.8 - 20 / 240, abs=1e-6)
    assert "camera 1" in analisi.descrivi_cronometro(cronometro)


def test_tabella_dei_passi_e_csv(corsa_due_camere, tmp_path):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from tva_app.dialoghi import DialogoPassi

    _ = QApplication.instance() or QApplication([])
    analisi, _, id_b, _, _ = corsa_due_camere
    visitati = []
    dialogo = DialogoPassi(analisi, lambda video, frame: visitati.append((video, frame)))
    try:
        assert dialogo.tabella.rowCount() == 4
        assert [dialogo.tabella.item(r, 2).text() for r in range(4)] == ["camera 1"] * 3 + ["camera 2"]
        assert dialogo.tabella.item(0, 6).text() == "—"  # il primo appoggio non ha lunghezza
        dialogo._vai(3, 0)
        assert visitati == [(id_b, analisi.passi()[3].frame)]
        assert "4 appoggi" in dialogo.nota.text()
    finally:
        dialogo.close()

    assert analisi.esporta_passi_csv(tmp_path / "passi.csv") == 4
    righe = (tmp_path / "passi.csv").read_text(encoding="utf-8-sig").splitlines()
    assert righe[0].startswith("passo;lato;camera;frame;contatto_ms") and len(righe) == 5
    campi = righe[4].split(";")
    assert campi[:3] == ["4", "sx", analisi.nome_camera(id_b)] and campi[8].startswith("1,8")


def test_camere_in_disaccordo(corsa_due_camere):
    analisi, id_a, id_b, _, _ = corsa_due_camere
    assert analisi.eventi_in_disaccordo() == []
    prima = analisi.forze().appoggi[2]
    # In B il terzo contatto, nella zona comune, segnato 4 frame dopo: 20 ms, oltre un periodo e mezzo.
    analisi.scegli_video(id_b)
    indice = next(i for i, e in analisi.eventi() if e == "contatto dx")
    analisi.vai(indice)
    analisi.cancella_eventi_nel_frame()
    analisi.vai(indice + 4)
    analisi.aggiungi_evento("contatto dx")
    (riga,) = analisi.eventi_in_disaccordo()
    assert "«contatto dx»" in riga and "camera 1" in riga and f"camera 2 al frame {indice + 5}" in riga
    assert "20 ms" in riga or "19 ms" in riga or "21 ms" in riga
    contatti = [e for e in analisi.eventi_uniti() if e.etichetta.startswith("contatto")]
    assert (
        len(contatti) == 5
        and contatti[2].video == id_a
        and contatti[2].disaccordo[0][:2] == (id_b, indice + 4)
    )
    # Intanto vale la camera più veloce: le forze non cambiano, ma lo dicono.
    forze = analisi.forze()
    assert forze.appoggi[2].forza_verticale_n == pytest.approx(prima.forza_verticale_n)
    assert any("camere in disaccordo" in a for a in forze.avvisi)

    # Stesso frame, ma per B è il piede sinistro.
    analisi.cancella_eventi_nel_frame()
    analisi.vai(indice)
    analisi.aggiungi_evento("contatto sx")
    (riga,) = analisi.eventi_in_disaccordo()
    assert (
        riga.startswith("contatto: ")
        and "«contatto dx» camera 1" in riga
        and "«contatto sx» camera 2" in riga
    )


def test_tre_camere_lo_stesso_evento_e_uno_solo():
    """Due camere lente d'accordo e una veloce no: vale la veloce, e le altre due restano in elenco."""
    from tva_app.controllo import EventoUnito

    analisi = Analisi.__new__(Analisi)
    grezzi = [
        EventoUnito(1.000, 1.000, "contatto dx", "a", 60, 1 / 60),
        EventoUnito(1.010, 1.010, "contatto dx", "b", 61, 1 / 60),
        EventoUnito(1.055, 1.055, "contatto dx", "c", 253, 1 / 240),
    ]
    (unito,) = analisi._riunisci(grezzi)
    assert (unito.video, unito.anche) == ("c", ())
    assert dict(unito.altrove) == {"a": 60, "b": 61}
    assert {video: indice for video, indice, _ in unito.disaccordo} == {"a": 60, "b": 61}
    assert all(d < 0 for _, _, d in unito.disaccordo)  # prima di quello che vale
