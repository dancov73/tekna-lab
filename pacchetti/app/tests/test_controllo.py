import pytest

from tva_app.controllo import Analisi
from tva_core import Provenienza, Verso


@pytest.fixture
def analisi(video_di_prova, cache):
    return Analisi.da_video(video_di_prova, **cache)


def _tocca(analisi, punto, x, y):
    analisi.punto_corrente = punto
    analisi.tocca(x, y)


def test_navigazione_e_tempo(analisi):
    assert analisi.n_frame == 30
    assert analisi.vai(99) == 29 and analisi.sposta(-40) == 0
    analisi.vai(3)
    assert analisi.tempo_ms() == pytest.approx(100.0)


def test_tap_e_angolo_standard(analisi):
    analisi.vai(5)
    _tocca(analisi, "anca dx", 100, 50)
    _tocca(analisi, "ginocchio dx", 100, 100)
    assert analisi.misure_nel_frame() == []  # manca la caviglia
    _tocca(analisi, "caviglia dx", 150, 100)
    (misura,) = analisi.misure_nel_frame()
    assert misura.nome == "angolo interno ginocchio dx"
    assert misura.valore == pytest.approx(90.0)
    assert misura.provenienza is Provenienza.MISURATO_MANUALE
    assert misura.punti == ((100, 50), (100, 100), (150, 100))
    assert analisi.misure_nel_frame(6) == []  # dato assente negli altri frame
    assert analisi.modificata


def test_correzione_e_cancellazione(analisi):
    analisi.vai(2)
    _tocca(analisi, "polso sx", 10, 10)
    _tocca(analisi, "polso sx", 12, 11)
    (punto,) = analisi.punti_nel_frame()
    assert (punto.x, punto.y) == (12, 11)
    assert analisi.cancella() and analisi.punti_nel_frame() == []
    assert not analisi.cancella()


def test_eventi(analisi):
    analisi.vai(7)
    analisi.aggiungi_evento("contatto dx")
    analisi.aggiungi_evento("contatto dx")  # doppio: ignorato
    analisi.vai(4)
    analisi.aggiungi_evento("stacco sx")
    assert analisi.eventi() == [(4, "stacco sx"), (7, "contatto dx")]
    assert analisi.cancella_eventi_nel_frame() == 1
    assert analisi.eventi() == [(7, "contatto dx")]


def test_salva_e_riapri(analisi, tmp_path, cache):
    analisi.vai(5)
    for punto, xy in {"anca dx": (100, 50), "ginocchio dx": (100, 100), "caviglia dx": (150, 100)}.items():
        _tocca(analisi, punto, *xy)
    analisi.aggiungi_evento("contatto dx")
    file_sessione = analisi.salva(tmp_path / "prova.tva.json")
    assert not analisi.modificata

    riaperta = Analisi.da_file_sessione(file_sessione, **cache)
    riaperta.vai(5)
    assert [p.punto for p in riaperta.punti_nel_frame()] == ["anca dx", "ginocchio dx", "caviglia dx"]
    assert riaperta.misure_nel_frame()[0].valore == pytest.approx(90.0)
    assert riaperta.eventi() == [(5, "contatto dx")]
    assert not riaperta.modificata


def test_salvare_richiede_un_percorso(analisi):
    with pytest.raises(ValueError):
        analisi.salva()


def test_misure_orientate_dopo_il_verso_di_corsa(analisi, tmp_path, cache):
    analisi.vai(3)
    # Busto inclinato in avanti (spalla più a destra dell'anca), tibia con il ginocchio avanti.
    for punto, xy in {"anca dx": (100, 100), "spalla dx": (120, 20), "ginocchio dx": (130, 140),
                      "caviglia dx": (110, 175)}.items():  # fmt: skip
        _tocca(analisi, punto, *xy)
    nomi = {m.nome for m in analisi.misure_nel_frame()}
    assert "angolo interno ginocchio dx" in nomi and "inclinazione busto dx" not in nomi
    assert analisi.misure_senza_orientamento() == 5  # flessione anca, busto, coscia, tibia, gamba

    analisi.dichiara_verso(Verso.DESTRA)
    misure = {m.nome: m for m in analisi.misure_nel_frame()}
    assert misure["inclinazione busto dx"].valore > 0
    assert misure["inclinazione tibia dx"].valore > 0
    assert misure["inclinazione busto dx"].provenienza is Provenienza.DICHIARATO
    assert analisi.misure_senza_orientamento() == 0

    analisi.salva(tmp_path / "o.tva.json")
    riaperta = Analisi.da_file_sessione(tmp_path / "o.tva.json", **cache)
    riaperta.vai(3)
    assert {m.nome for m in riaperta.misure_nel_frame()} == set(misure)


POSA_DEMPSTER = {
    "orecchio dx": (160, 20), "spalla dx": (158, 40), "gomito dx": (170, 60), "gomito sx": (145, 58),
    "polso dx": (185, 52), "polso sx": (138, 75), "anca dx": (152, 90), "ginocchio dx": (178, 105),
    "ginocchio sx": (140, 120), "caviglia dx": (172, 140), "caviglia sx": (125, 140),
    "metatarso dx": (182, 146), "metatarso sx": (122, 150),
}  # fmt: skip


def test_centro_di_massa_con_dempster(analisi):
    analisi.vai(4)
    assert analisi.modello == "dempster-winter"  # modello predefinito, cambiabile
    assert "orecchio dx" in analisi.punti_mancanti_al_modello()
    for punto, xy in POSA_DEMPSTER.items():
        _tocca(analisi, punto, *xy)
    assert analisi.punti_mancanti_al_modello() == []  # anca e spalla lontane: si usano le vicine
    centro = analisi.centro_di_massa_nel_frame()
    assert centro.provenienza is Provenienza.DICHIARATO
    assert 140 < centro.x < 175 and 40 < centro.y < 110  # dentro il corpo, all'altezza del bacino

    analisi.punto_corrente = "gomito sx"
    analisi.tocca(146, 57, nascosto=True)  # braccio lontano, coperto dal busto
    assert analisi.centro_di_massa_nel_frame().provenienza is Provenienza.DEDOTTO

    analisi.dichiara_verso(Verso.DESTRA)
    misure = {m.nome: m for m in analisi.misure_nel_frame()}
    piede = misure["piede davanti al centro di massa dx"]
    assert piede.valore == pytest.approx(182 - centro.x, abs=0.5) and piede.unita == "px"


def test_cambio_di_modello(analisi):
    analisi.vai(4)
    for punto, xy in POSA_DEMPSTER.items():
        _tocca(analisi, punto, *xy)
    analisi.scegli_modello("de-leva-1996-femmine")
    assert analisi.centro_di_massa_nel_frame() is None
    assert analisi.punti_mancanti_al_modello() == [
        "vertice", "mandibola", "mano dx", "mano sx", "tallone dx", "tallone sx", "punta dx", "punta sx",
    ]  # fmt: skip


def test_vocabolario_salvato_si_aggiorna(analisi, tmp_path, cache):
    import json

    file_sessione = analisi.salva(tmp_path / "vecchia.tva.json")
    dati = json.loads(file_sessione.read_text())
    nuovi = {"vertice", "mandibola", "mano dx", "mano sx"}
    for vocabolario in dati["vocabolari"]:
        vocabolario["punti"] = [p for p in vocabolario["punti"] if p not in nuovi]
        vocabolario["guida"] = {p: g for p, g in vocabolario["guida"].items() if p not in nuovi}
    file_sessione.write_text(json.dumps(dati))

    riaperta = Analisi.da_file_sessione(file_sessione, **cache)
    riaperta.punto_corrente = "vertice"
    riaperta.tocca(10, 10)  # senza aggiornamento il punto sarebbe fuori vocabolario
    assert [p.punto for p in riaperta.punti_nel_frame()] == ["vertice"]


def test_punti_liberi_e_misura_replicata_frame_per_frame(analisi, tmp_path, cache):
    from tva_app.controllo import TIPI_MISURA_LIBERA

    analisi.aggiungi_punto_libero("linea di partenza", fisso=True, descrizione="bordo anteriore della linea")
    analisi.aggiungi_punto_libero("cono", fisso=False)
    with pytest.raises(ValueError):
        analisi.aggiungi_punto_libero("cono", fisso=False)  # già usato
    with pytest.raises(ValueError):
        analisi.aggiungi_punto_libero("anca dx", fisso=True)  # è già un punto del corpo
    assert analisi.tutti_i_punti[-2:] == ("linea di partenza", "cono")

    analisi.vai(2)
    _tocca(analisi, "linea di partenza", 50, 150)  # toccata una volta sola
    analisi.vai(20)
    assert [(p.punto, p.fisso) for p in analisi.punti_nel_frame()] == [("linea di partenza", True)]

    orizzontale = next(t for t in TIPI_MISURA_LIBERA if "orizzontale" in t.etichetta)
    nome = analisi.aggiungi_misura_libera(
        "caviglia dalla linea", orizzontale, ["linea di partenza", "caviglia dx"]
    )
    analisi.dichiara_verso(Verso.DESTRA)
    for indice, x in ((5, 60), (10, 90), (15, 130)):  # la stessa misura, frame per frame
        analisi.vai(indice)
        _tocca(analisi, "caviglia dx", x, 140)
    righe = analisi.serie(f"misura: {nome}")
    assert [(r[0], r[2]) for r in righe] == [(5, 10.0), (10, 40.0), (15, 80.0)]
    assert {r[4] for r in righe} == {Provenienza.DICHIARATO}  # punto fisso fuori dal suo frame + verticale
    analisi.vai(10)
    (misura,) = [m for m in analisi.misure_nel_frame() if m.libera]
    assert misura.nome == nome and misura.valore == pytest.approx(40.0)

    csv = tmp_path / "misura.csv"
    assert analisi.esporta_csv(f"misura: {nome}", csv) == 3
    assert csv.read_text().splitlines()[1] == "6;166,667;10,000;px;dichiarato"  # formato italiano

    file_sessione = analisi.salva(tmp_path / "liberi.tva.json")
    riaperta = Analisi.da_file_sessione(file_sessione, **cache)
    assert riaperta.misure_libere() == [nome]
    assert [r[2] for r in riaperta.serie(f"misura: {nome}")] == [10.0, 40.0, 80.0]
    riaperta.rimuovi_misura_libera(nome)
    assert riaperta.misure_libere() == []


def test_distanza_di_un_punto_da_una_retta(analisi):
    from tva_app.controllo import TIPI_MISURA_LIBERA

    tipo = next(t for t in TIPI_MISURA_LIBERA if "retta" in t.etichetta and "distanza" in t.etichetta)
    analisi.aggiungi_misura_libera("anca dalla linea", tipo, ["anca dx", "caviglia dx", "caviglia sx"])
    analisi.vai(4)
    for punto, xy in {"anca dx": (100, 60), "caviglia dx": (80, 140), "caviglia sx": (140, 140)}.items():
        _tocca(analisi, punto, *xy)
    (misura,) = [m for m in analisi.misure_nel_frame() if m.libera]
    assert misura.valore == pytest.approx(80.0)  # l'anca è 80 px sopra la retta delle caviglie


def test_visibilita_di_punti_misure_ed_eventi(analisi, tmp_path, cache):
    from tva_app.visibilita import Durata, Visibilita

    analisi.vai(5)
    for punto, xy in {"anca dx": (100, 50), "ginocchio dx": (100, 100), "caviglia dx": (150, 100)}.items():
        _tocca(analisi, punto, *xy)
    analisi.aggiungi_evento("contatto dx")
    analisi.imposta_visibilita("punto:caviglia dx", Visibilita(Durata.FRAME, 3))
    analisi.imposta_visibilita("misura:angolo interno ginocchio dx", Visibilita(Durata.SEMPRE))
    analisi.imposta_visibilita("eventi", Visibilita(Durata.SECONDI, 0.1))  # 3 frame a 30 fps

    analisi.vai(7)
    assert analisi.punti_nel_frame() == []  # i dati del frame non cambiano
    assert analisi.misure_nel_frame() == []
    (caviglia,) = analisi.punti_da_mostrare()
    assert caviglia.punto == "caviglia dx" and caviglia.tenuto
    (angolo,) = analisi.misure_da_mostrare()
    assert angolo.tenuta and angolo.valore == pytest.approx(90.0)
    assert analisi.eventi_da_mostrare() == [("contatto dx", True)]

    analisi.vai(9)
    assert analisi.punti_da_mostrare() == []  # oltre i 3 frame
    assert analisi.eventi_da_mostrare() == []  # oltre 0,1 s
    assert [m.tenuta for m in analisi.misure_da_mostrare()] == [True]  # sempre

    analisi.imposta_visibilita("misura:angolo interno ginocchio dx", Visibilita(Durata.MAI))
    analisi.vai(5)
    assert analisi.misure_da_mostrare() == []  # nascosta anche nel suo frame
    assert len(analisi.misure_nel_frame()) == 1  # ma il dato c'è

    file_sessione = analisi.salva(tmp_path / "visibilita.tva.json")
    riaperta = Analisi.da_file_sessione(file_sessione, **cache)
    assert riaperta.visibilita("punto:caviglia dx") == Visibilita(Durata.FRAME, 3)
    assert riaperta.visibilita("punto:anca dx") == Visibilita()  # predefinita, non salvata


def test_segmento_solo_disegno(analisi):
    from tva_app.controllo import TIPI_MISURA_LIBERA

    segmento = next(t for t in TIPI_MISURA_LIBERA if t.etichetta.startswith("segmento"))
    analisi.aggiungi_misura_libera("busto", segmento, ["anca dx", "spalla dx"])
    analisi.vai(2)
    _tocca(analisi, "anca dx", 10, 90)
    _tocca(analisi, "spalla dx", 14, 40)
    (linea,) = [m for m in analisi.misure_nel_frame() if m.libera]
    assert linea.ricetta.parametri["solo_disegno"] is True


def _con_paline(analisi):
    """Due paline con segni a 0, 1 e 2 m, 3 m l'una dall'altra, più un segno di controllo."""
    import numpy as np

    from tva_core import applica_omografia

    vera = np.array([[60.0, 4.0, 60.0], [-2.0, -55.0, 150.0], [0.01, 0.02, 1.0]])  # metri → pixel
    segni = {
        "A0": (0, 0), "A1": (0, 1), "A2": (0, 2), "B0": (3, 0), "B1": (3, 1), "B2": (3, 2), "C": (1.5, 1),
    }  # fmt: skip
    analisi.vai(0)
    for nome, reale in segni.items():
        analisi.aggiungi_punto_libero(nome, fisso=True)
        _tocca(analisi, nome, *applica_omografia(vera, [reale])[0])
    return vera, [(n, *r, n == "C") for n, r in segni.items()]


def test_calibrazione_e_misure_in_metri(analisi, tmp_path, cache):
    from tva_app.controllo import formatta_valore
    from tva_core import Piano, applica_omografia

    vera, righe = _con_paline(analisi)
    assert analisi.stato_calibrazione(Piano.MOTO) == "non impostata"
    analisi.vai(5)
    for punto, reale in {
        "anca dx": (1.0, 0.95),
        "ginocchio dx": (1.4, 0.55),
        "caviglia dx": (1.2, 0.15),
    }.items():
        _tocca(analisi, punto, *applica_omografia(vera, [reale])[0])
    (in_pixel,) = analisi.misure_nel_frame()
    assert in_pixel.nome == "angolo interno ginocchio dx"

    analisi.imposta_calibrazione(Piano.MOTO, righe[:4])  # 4 punti: vale, ma senza margine
    assert "margine non quantificato" in analisi.stato_calibrazione(Piano.MOTO)
    analisi.imposta_calibrazione(Piano.MOTO, righe)
    assert analisi.stato_calibrazione(Piano.MOTO) == "6 punti + 1 di controllo, errore 0.0 cm"
    assert analisi.righe_calibrazione(Piano.MOTO) == righe

    from tva_app.controllo import TIPI_MISURA_LIBERA

    distanza = TIPI_MISURA_LIBERA[0]
    analisi.aggiungi_misura_libera("tibia", distanza, ["ginocchio dx", "caviglia dx"])
    analisi.aggiungi_misura_libera("tibia px", distanza, ["ginocchio dx", "caviglia dx"], piano="immagine")
    misure = {m.nome: m for m in analisi.misure_nel_frame()}
    assert misure["tibia"].unita == "m" and misure["tibia"].valore == pytest.approx((0.2**2 + 0.4**2) ** 0.5)
    assert formatta_valore(misure["tibia"]) == "44.7 cm"
    assert misure["tibia px"].unita == "px"
    assert misure["angolo interno ginocchio dx"].provenienza is Provenienza.DICHIARATO

    file_sessione = analisi.salva(tmp_path / "calibrata.tva.json")
    riaperta = Analisi.da_file_sessione(file_sessione, **cache)
    assert riaperta.stato_calibrazione(Piano.MOTO) == analisi.stato_calibrazione(Piano.MOTO)


def test_calibrazione_da_completare_lascia_i_pixel(analisi):
    from tva_core import Piano

    analisi.aggiungi_punto_libero("palo alto", fisso=True)
    righe = [("palo alto", 0, 2, False)]
    for n in range(5):
        analisi.aggiungi_punto_libero(f"segno {n}", fisso=True)
        righe.append((f"segno {n}", n, 0, False))
    analisi.imposta_calibrazione(Piano.MOTO, righe)  # nessun punto ancora toccato
    assert analisi.stato_calibrazione(Piano.MOTO).startswith("da completare")
    analisi.vai(3)
    for punto, xy in {"anca dx": (100, 50), "ginocchio dx": (100, 100), "caviglia dx": (150, 100)}.items():
        _tocca(analisi, punto, *xy)
    (angolo,) = analisi.misure_nel_frame()
    assert angolo.valore == pytest.approx(90.0)  # intanto in pixel
    with pytest.raises(ValueError, match="fissi"):
        analisi.imposta_calibrazione(Piano.MOTO, [("anca dx", 0, 0, False)])


def test_cronometri(analisi, tmp_path, cache):
    from dataclasses import replace

    from tva_app.cronometri import Arrivo, Cronometro, Partenza, Stato

    analisi.vai(3)
    primo = analisi.cronometro_da_qui()
    assert primo.nome == "cronometro 1"
    analisi.vai(9)
    ((_, lettura),) = analisi.cronometri_da_mostrare()
    assert lettura.secondi == pytest.approx(0.2) and lettura.stato is Stato.IN_CORSA
    assert analisi.cronometri_da_mostrare(2) == []  # prima della partenza: nascosto
    assert analisi.descrivi_cronometro(primo) == "dal frame 4, senza arrivo"

    analisi.vai(5)
    analisi.aggiungi_evento("sparo")
    analisi.vai(20)
    analisi.aggiungi_evento("arrivo")
    gara = Cronometro(
        "gara", Partenza.EVENTO, evento_partenza="sparo", arrivo=Arrivo.EVENTO, evento_arrivo="arrivo"
    )
    analisi.imposta_cronometro(gara)
    letture = {c.nome: lettura for c, lettura in analisi.cronometri_da_mostrare(25)}
    assert letture["gara"].stato is Stato.FERMO and letture["gara"].secondi == pytest.approx(0.5)
    assert analisi.descrivi_cronometro(gara) == "dal primo «sparo» fino al successivo «arrivo»"

    with pytest.raises(ValueError, match="già usato"):
        analisi.imposta_cronometro(Cronometro("gara", pts_partenza=0))
    with pytest.raises(ValueError, match="evento di partenza"):
        analisi.imposta_cronometro(Cronometro("x", Partenza.EVENTO))
    analisi.imposta_cronometro(replace(gara, nome="100 m"), sostituisce="gara")
    assert [c.nome for c in analisi.cronometri] == ["cronometro 1", "100 m"]
    assert analisi.cronometro_da_qui().nome == "cronometro 2"
    analisi.rimuovi_cronometro("cronometro 2")
    assert analisi.periodo_frame_ms == pytest.approx(100 / 3)

    riaperta = Analisi.da_file_sessione(analisi.salva(tmp_path / "cronometri.tva.json"), **cache)
    assert riaperta.cronometri == analisi.cronometri
