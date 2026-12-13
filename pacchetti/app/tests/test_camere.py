"""Più camere nella stessa sessione: sincronizzazione, traiettorie e misure unite, punti riportati."""

import numpy as np
import pytest

from tva_app.controllo import TIPI_MISURA_LIBERA

RITARDO_S = 0.3


def _corpo(t):
    anca = np.column_stack([5 + 9.5 * t, 1.0 + 0.04 * np.sin(2 * np.pi * t / 0.23)])
    caviglia = np.column_stack([
        5 + 9.5 * t + 0.9 * np.sin(2 * np.pi * t / 0.46),
        0.1 + 0.25 * np.clip(np.sin(2 * np.pi * t / 0.46), 0, None),
    ])  # fmt: skip
    return {"anca dx": anca, "caviglia dx": caviglia}


def test_sincronizzazione_dalla_zona_comune(due_camere):
    analisi, id_a, id_b = due_camere
    assert analisi.video_della_sessione == [id_a, id_b] and analisi.nome_camera(id_b).startswith("camera 2")
    assert not analisi.camera_sincronizzata(id_b) and "da sincronizzare" in analisi.descrivi_camera(id_b)
    with pytest.raises(ValueError, match="riferimento non si aggancia"):
        analisi.sincronizza_da_zona_comune(id_a, id_b)

    stima = analisi.sincronizza_da_zona_comune(id_b, id_a)
    assert stima.ritardo_ns == pytest.approx(RITARDO_S * 1e9, abs=max(3 * stima.sigma_ns, 0.05e6))
    assert stima.punti == ["anca dx", "caviglia dx"] and not any("bordo" in a for a in stima.avvisi)
    assert analisi.camera_sincronizzata(id_b)
    descrizione = analisi.descrivi_camera(id_b)
    assert "agganciata a camera 1" in descrizione and "zona comune" in descrizione
    # Lo stesso istante nelle due camere: frame 132 di A (0,55 s) e frame 50 di B.
    master_a = analisi.tempo_master_ns(132, id_a)
    assert analisi.indice_del_master(master_a, id_b) == 50

    # Cambiare camera tiene lo stesso istante.
    analisi.scegli_video(id_a)
    analisi.vai(132)
    analisi.scegli_video(id_b)
    assert analisi.indice == 50 and analisi.modello is not None  # anche il modello del centro di massa


def test_evento_comune_e_togli(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    analisi.vai(132)
    analisi.segna_evento_comune()
    with pytest.raises(ValueError, match="nell'altra"):
        analisi.aggancia_a_evento_comune("atterraggio")
    analisi.scegli_video(id_b)  # provvisoriamente B è 0,3 s fuori: si va a mano al frame giusto
    analisi.vai(50)
    analisi.aggancia_a_evento_comune("atterraggio")
    assert analisi.indice_del_master(analisi.tempo_master_ns(132, id_a), id_b) == 50
    assert "evento comune" in analisi.descrivi_camera(id_b)
    analisi.togli_sincronizzazione(id_b)
    assert not analisi.camera_sincronizzata(id_b)


def test_traiettorie_e_misure_unite(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    unita = analisi.traiettoria_unita("caviglia dx")
    assert {c.video for c in unita} == {id_a, id_b}
    tempi = np.array([c.t_s for c in unita])
    assert np.all(np.diff(tempi) >= 0) and tempi[-1] == pytest.approx(RITARDO_S + 249 / 200, abs=1e-4)
    vere = _corpo(tempi)["caviglia dx"]
    scarti = np.hypot(
        np.array([c.x for c in unita]) - vere[:, 0], np.array([c.y for c in unita]) - vere[:, 1]
    )
    assert np.max(scarti) < 0.002
    # Nella zona comune vale una sola camera per istante: quella che vede il punto più al centro.
    preferiti = [c for c in unita if c.preferito]
    comune = [c for c in unita if 9 <= c.x <= 11]
    assert len({c.video for c in comune}) == 2 and len(preferiti) < len(unita)
    ((camera_a, camera_b, n, dx, dy),) = analisi.confronto_zona_comune("caviglia dx")
    assert (camera_a, camera_b) == (id_a, id_b) and n >= 15 and abs(dx) < 0.01 and abs(dy) < 0.01

    tipo = next(t for t in TIPI_MISURA_LIBERA if t.etichetta.startswith("distanza verticale"))
    for id_video in (id_a, id_b):
        analisi.scegli_video(id_video)
        analisi.aggiungi_misura_libera("caviglia sotto l'anca", tipo, ["caviglia dx", "anca dx"])
    serie = analisi.serie_unita("misura: caviglia sotto l'anca")
    assert {camera for _, _, _, camera, _, _ in serie} == {id_a, id_b}
    assert serie[0][2] == "m" and all(serie[k][0] <= serie[k + 1][0] for k in range(len(serie) - 1))


def test_punti_delle_altre_camere_e_rimozione(due_camere):
    analisi, id_a, id_b = due_camere
    assert analisi.punti_altre_camere() == []  # finché B non è sincronizzata non si riportano
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    analisi.scegli_video(id_b)
    analisi.vai(40)  # 0,5 s: anca a 9,75 m e caviglia a 10,2 m, nella zona comune
    riportati = {p: (x, y) for p, x, y, camera in analisi.punti_altre_camere() if camera == id_a}
    propri = {p.punto: (p.x, p.y) for p in analisi.punti_nel_frame()}
    assert set(riportati) >= {"anca dx", "caviglia dx"}
    for punto, (x, y) in riportati.items():
        assert np.hypot(x - propri[punto][0], y - propri[punto][1]) < 3  # entro 3 pixel: sync e calibrazione

    with pytest.raises(ValueError, match="riferimento non si toglie"):
        analisi.rimuovi_video(id_a)
    analisi.rimuovi_video(id_b)
    assert analisi.video_della_sessione == [id_a] and analisi.id_video == id_a
    assert not any(n.startswith(f"{id_b}:") for n in analisi.sessione.derivate)


def test_velocita_su_tutto_il_tratto(due_camere, tmp_path):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    voci = analisi.voci_unite()
    assert "velocità orizzontale di anca dx" in voci and "x di caviglia dx" in voci
    velocita = analisi.serie_unita("velocità orizzontale di anca dx")
    assert {camera for _, _, _, camera, _, _ in velocita} == {id_a, id_b}
    assert all(r[1] == pytest.approx(9.5, abs=0.01) for r in velocita)  # 9,5 m/s su 15 m, due camere
    assert velocita[0][4] == "dedotto"
    assert analisi.esporta_csv_unito("x di anca dx", tmp_path / "x.csv") == 152 + 225  # le due camere
    riga = (tmp_path / "x.csv").read_text(encoding="utf-8").splitlines()[1]
    assert riga.startswith("camera 1 · camera_a;0,000;5,0000;m;")


def test_camera_fatta_scorrere_a_mano(due_camere):
    """Con le viste affiancate si allinea a vista: la camera B, partita 0,3 s dopo, si fa scorrere
    finché mostra lo stesso istante di A."""
    from tva_app.controllo import METODO_CAMERA_A_MANO

    analisi, id_a, id_b = due_camere
    analisi.scegli_video(id_a)
    analisi.vai(132)  # 0,55 s
    assert analisi.frame_nell_istante(id_b) == (110, True)  # provvisoria: primo frame sul primo frame
    with analisi.in_camera(id_b, 7):
        assert (analisi.id_video, analisi.indice, analisi.n_frame) == (id_b, 7, 250)
    assert (analisi.id_video, analisi.indice) == (id_a, 132)

    for _ in range(6):
        analisi.scorri_camera(id_b, -10)  # nella vista di B, dieci frame indietro
    assert analisi.frame_nell_istante(id_b) == (50, True)
    assert analisi.camera_sincronizzata(id_b) and "allineamento a mano" in analisi.descrivi_camera(id_b)
    assert [c.metodo for c in analisi.coppie_camera(id_b)] == [METODO_CAMERA_A_MANO]
    analisi.vai(10)
    assert analisi.frame_nell_istante(id_b) == (0, False)  # B non è ancora partita

    with pytest.raises(ValueError, match="riferimento non si sposta"):
        analisi.sposta_camera(id_a, 1_000_000)
    # Da B, far scorrere A (il riferimento) sposta B al contrario: A mostra il frame dopo.
    analisi.scegli_video(id_b)
    analisi.vai(50)
    assert analisi.frame_nell_istante(id_a) == (132, True)
    analisi.scorri_camera(id_a, 1)
    assert analisi.frame_nell_istante(id_a) == (133, True) and analisi.indice == 50
    assert len(analisi.coppie_camera(id_b)) == 1  # la coppia «a mano» si aggiorna, non si somma

    a, b = analisi.tracce_camere()
    assert (a.id_video, a.riferimento, b.id_video, b.sincronizzata) == (id_a, True, id_b, True)
    assert b.inizio_s == pytest.approx(0.3 + 1 / 240, abs=0.001)
    assert b.fine_s - b.inizio_s == pytest.approx(249 / 200, abs=0.001)
