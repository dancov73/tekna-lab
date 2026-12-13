"""Segnali nell'analisi: import, allineamento provvisorio, sincronizzazione da un evento comune."""

from dataclasses import replace

import numpy as np
import pytest

from tva_app.controllo import Analisi
from tva_core import OrigineTimestamp
from tva_io import importa_segnale, leggi_anteprima, proponi_mappa
from tva_io.sintetici import genera_video

IMPATTO_S = 1.235
"""Istante dell'impatto sull'orologio dell'IMU (s): l'IMU parte da 1000 s, il suo orologio."""


def _imu(percorso):
    """IMU a 200 Hz con un picco d'impatto; orologio proprio che parte da 1000 s."""
    righe = ["t (s),ax (g),ay (g),az (g),wz (deg/s)"]
    for i in range(600):
        t = i / 200
        picco = 8.0 if i == round(IMPATTO_S * 200) else 0.0
        righe.append(f"{1000 + t:.4f},{0.02 * np.sin(t * 20):.4f},0,{1 + picco:.3f},{10 * t:.2f}")
    percorso.write_text("\n".join(righe) + "\n")
    return percorso


@pytest.fixture
def analisi(tmp_path):
    video = genera_video(tmp_path / "salto.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    return Analisi.da_video(video, cartella_cache=tmp_path / "cache")


def _aggiungi(analisi, tmp_path):
    file = _imu(tmp_path / "imu bacino.csv")
    # La proposta automatica assume il tempo di ricezione; il coach sa che è quello del dispositivo.
    mappa = replace(proponi_mappa(leggi_anteprima(file)), origine_timestamp=OrigineTimestamp.DISPOSITIVO)
    sorgente = importa_segnale(file, mappa, analisi.nuovo_id_segnale(file)).sorgente
    analisi.aggiungi_segnale(sorgente)
    return sorgente.id


def test_segnale_allineato_in_modo_provvisorio(analisi, tmp_path):
    id_imu = _aggiungi(analisi, tmp_path)
    assert id_imu == "imu-bacino" and analisi.nuovo_id_segnale(tmp_path / "imu bacino.csv") == "imu-bacino-2"
    assert not analisi.sincronizzato(id_imu)
    assert "da sincronizzare" in analisi.descrivi_sincronizzazione(id_imu)
    # Un IMU: si mostra il modulo dell'accelerazione, il canale calcolato dopo i 4 del file.
    assert analisi.canali_visibili() == [(id_imu, 4)]
    assert analisi.canali_del_segnale(id_imu)[4].nome == "|a|"
    # Provvisorio: il primo campione cade sul primo frame.
    tempi, valori = analisi.finestra_segnale(id_imu, 0.0, 0.1)
    assert tempi[0] == pytest.approx(0.0) and len(tempi) == 21 + 1 and valori.shape[1] == 5
    assert np.allclose(valori[:, 4], np.linalg.norm(valori[:, :3], axis=1))
    analisi.mostra_canale(id_imu, "|a|", False)
    analisi.mostra_canale(id_imu, "ay", True)
    analisi.mostra_canale(id_imu, "wz", True)
    assert [c for _, c in analisi.canali_visibili()] == [1, 3]


def test_sincronizzazione_da_un_evento_comune(analisi, tmp_path):
    id_imu = _aggiungi(analisi, tmp_path)
    # Il coach vede l'impatto nel frame 400 e clicca vicino al picco nel segnale.
    clic = analisi.campione_vicino(id_imu, IMPATTO_S + 0.02)
    picco = analisi.picco_vicino(id_imu, clic, [2])
    assert picco == round((1000 + IMPATTO_S) * 1e9)
    analisi.aggiungi_coppia(id_imu, picco, 400, "atterraggio del salto")
    assert analisi.sincronizzato(id_imu)
    master, sigma = analisi.sessione.in_master(id_imu, picco)
    assert master == analisi.video.tempi_ns[400]
    # Un frame a 240 fps e un campione a 200 Hz, ognuno uniforme nel suo periodo.
    assert sigma == pytest.approx(np.hypot(1e9 / 240, 5e6) / np.sqrt(12), rel=1e-3)
    assert "1 coppia, incertezza ±1.9 ms" in analisi.descrivi_sincronizzazione(id_imu)
    # Nella finestra attorno al frame 400 il picco cade sul cursore.
    tempi, valori = analisi.finestra_segnale(
        id_imu, analisi.tempo_frame_s(400) - 0.05, analisi.tempo_frame_s(400) + 0.05
    )
    assert tempi[np.argmax(valori[:, 2])] == pytest.approx(analisi.tempo_frame_s(400), abs=1e-6)
    assert analisi.indice_del_tempo(analisi.tempo_frame_s(400) + 0.001) == 400

    analisi.aggiungi_coppia(id_imu, picco + 500_000_000, 521, "secondo evento")  # un frame di scarto
    descrizione = analisi.descrivi_sincronizzazione(id_imu)
    assert "2 coppie" in descrizione and "scarto massimo" in descrizione
    analisi.rimuovi_coppia(id_imu, 1)
    analisi.rimuovi_coppia(id_imu, 0)
    assert not analisi.sincronizzato(id_imu)


def test_segnali_salvati_e_riaperti(analisi, tmp_path):
    id_imu = _aggiungi(analisi, tmp_path)
    picco = round((1000 + IMPATTO_S) * 1e9)
    analisi.aggiungi_coppia(id_imu, picco, 400, "lampo LED")
    riaperta = Analisi.da_file_sessione(
        analisi.salva(tmp_path / "segnali.tva.json"), cartella_cache=tmp_path / "cache"
    )
    assert riaperta.sincronizzato(id_imu) and riaperta.canali_visibili() == analisi.canali_visibili()
    assert riaperta.sessione.in_master(id_imu, picco)[0] == analisi.video.tempi_ns[400]
    riaperta.rimuovi_segnale(id_imu)
    assert riaperta.sorgenti_segnale == [] and riaperta.canali_visibili() == []


def test_registrazione_tekna_cam_lab(tmp_path):
    """Video e IMU di Tekna-Cam Lab: agganciati, l'impatto cade dove deve entro il ritardo Bluetooth."""
    from tva_app.controllo import AVVISO_RITARDO_LAB, METODO_STESSO_OROLOGIO
    from tva_io.sintetici import genera_registrazione_lab

    js = genera_registrazione_lab(tmp_path, impatto_s=0.8)
    analisi, avvisi = Analisi.da_registrazione_lab(js, cartella_cache=tmp_path / "cache")
    sorgenti = analisi.sorgenti_segnale
    assert len(sorgenti) == 2 and any("Dorso" in a and "non trasmetteva" in a for a in avvisi)
    assert avvisi[-1] == AVVISO_RITARDO_LAB
    assert [s.id for s in sorgenti] == ["imu-piedesx", "imu-sacro"]  # niente nomi dai file
    for sorgente in sorgenti:
        assert analisi.sincronizzato(sorgente.id)
        (coppia,) = analisi.coppie_sincronizzazione(sorgente.id)
        assert coppia.metodo == METODO_STESSO_OROLOGIO and coppia.incertezza_ns >= 200e6
        segnale = analisi.segnale(sorgente.id)
        picco = segnale.tempi_ns[np.argmax(segnale.valori[:, segnale.canale("acc z")])]
        master = analisi.sessione.in_master(sorgente.id, picco)[0]
        secondi = analisi.secondi_dal_primo_frame(master)
        assert 0.8 <= float(secondi) <= 0.8 + 0.040  # il ritardo di ricezione: 12-35 ms
    assert "incertezza ±200.0 ms" in analisi.descrivi_sincronizzazione(sorgenti[0].id)


def test_prova_tekna_cam_lab_con_via_e_ritardo_calibrato(tmp_path):
    """Versione del 13 ottobre: gli IMU in coda al Bluetooth (150-170 ms) si allineano con il ritardo
    calibrato nell'app, corretto per l'orologio ricostruito; il via diventa un evento; il layout delle
    fotocellule resta nella sessione e controlla le porte dell'esportazione Excel."""
    from tva_app.controllo import AVVISO_RITARDO_LAB, METODO_RITARDO_CALIBRATO
    from tva_io.sintetici import genera_fotocellule, genera_registrazione_lab

    js = genera_registrazione_lab(
        tmp_path, impatto_s=0.8, hz={"sacro": 50}, coda_ms={"piedeSX": 150, "sacro": 170}, calibrazione=True,
        via_s=0.5, porte_m=[3, 5, 10, 20],
    )  # fmt: skip
    analisi, avvisi = Analisi.da_registrazione_lab(js, cartella_cache=tmp_path / "cache")
    assert AVVISO_RITARDO_LAB not in avvisi and any("ritardo calibrato" in a for a in avvisi)
    for sorgente in analisi.sorgenti_segnale:
        (coppia,) = analisi.coppie_sincronizzazione(sorgente.id)
        assert coppia.metodo.startswith(METODO_RITARDO_CALIBRATO) and 30e6 <= coppia.incertezza_ns < 40e6
        segnale = analisi.segnale(sorgente.id)
        picco = segnale.tempi_ns[np.argmax(segnale.valori[:, segnale.canale("acc z")])]
        secondi = float(analisi.secondi_dal_primo_frame(analisi.sessione.in_master(sorgente.id, picco)[0]))
        # Senza calibrazione sarebbe a 0,95-1,0 s: la coda è tolta, resta meno di un campione.
        assert secondi == pytest.approx(0.8, abs=0.006 if sorgente.id == "imu-piedesx" else 0.021)

    assert ("via" in dict((e, i) for i, e in analisi.eventi())) and analisi.eventi() == [(120, "via")]
    assert any("via dall'app al frame 121" in a for a in avvisi)
    assert any("layout «Blocchi» (3, 5, 10, 20 m), non collegate" in a for a in avvisi)
    prova = analisi.sessione.impostazioni["prova_lab"]
    assert prova["configurazione"] == "D" and prova["porte"]["distanze_m"] == [3, 5, 10, 20]

    file = genera_fotocellule(tmp_path / "prove.xlsx", [("2026-10-09 18:21", "Atleta", [(1.2, 3), (0.4, 2)])])
    _, avvisi = analisi.aggiungi_fotocellule(file, 2)
    assert any("non sono quelle del layout" in a for a in avvisi)


def test_ritardo_calibrato_sull_orologio_ricostruito(tmp_path):
    """App dal 15 ottobre 2026: i colpi misurati anche sull'orologio ricostruito; il ritardo si usa così
    com'è, senza la correzione con arrivo meno ricostruito, e gli impatti cadono dove sono davvero."""
    from tva_app.controllo import METODO_RITARDO_CALIBRATO
    from tva_io.sintetici import genera_registrazione_lab

    js = genera_registrazione_lab(
        tmp_path, impatto_s=0.8, hz={"sacro": 50}, coda_ms={"piedeSX": 150, "sacro": 170},
        calibrazione=True, calibrazione_ricostruita=True,
    )  # fmt: skip
    analisi, avvisi = Analisi.da_registrazione_lab(js, cartella_cache=tmp_path / "cache")
    assert any("ritardo calibrato" in a for a in avvisi)
    for sorgente in analisi.sorgenti_segnale:
        (coppia,) = analisi.coppie_sincronizzazione(sorgente.id)
        assert coppia.metodo.startswith(METODO_RITARDO_CALIBRATO)
        assert "sull'orologio ricostruito" in coppia.metodo
        assert sorgente.metadati["ritardo_calibrato_ricostruito_ms"].valore > 150
        segnale = analisi.segnale(sorgente.id)
        picco = segnale.tempi_ns[np.argmax(segnale.valori[:, segnale.canale("acc z")])]
        secondi = float(analisi.secondi_dal_primo_frame(analisi.sessione.in_master(sorgente.id, picco)[0]))
        assert secondi == pytest.approx(0.8, abs=0.001)


def test_piedi_allineati_sul_bacino(tmp_path):
    """Corsa sintetica con il piede destro in coda al Bluetooth (120 ms, più 80 tra 1,4 e 1,9 s) e un gruppo
    perso ogni tre: il bacino si allinea su due contatti segnati, i piedi sul bacino tratto per tratto, e gli
    impatti cadono sui contatti veri lungo tutta la corsa. Il destro è in ritardo di più di mezzo passo:
    accoppiato al contatto più vicino di tutti e due i piedi andrebbe su quello del sinistro."""
    from tva_core import impatti_del_piede
    from tva_io.sintetici import genera_registrazione_lab

    contatti = [0.30 + 0.25 * k for k in range(10)]
    passi = [("sx" if k % 2 == 0 else "dx", c) for k, c in enumerate(contatti)]
    js = genera_registrazione_lab(
        tmp_path, richieste=50, passi=passi, perdite={"piedeDX": 3},
        coda_ms={"piedeSX": 40, "piedeDX": 120, "sacro": 20}, ritardo_extra={"piedeDX": (1.4, 1.9, 80)},
    )  # fmt: skip
    analisi, _ = Analisi.da_registrazione_lab(js, cartella_cache=tmp_path / "cache")
    assert analisi.sensore_del_bacino() == "imu-sacro"

    def scarti(lato: str) -> list[float]:
        tempi, modulo = analisi._modulo_nel_tempo(f"imu-piede{lato}")
        veri = np.array([c for lt, c in passi if lt == lato])
        return [float(t - veri[np.argmin(np.abs(veri - t))]) for t in tempi[impatti_del_piede(tempi, modulo)]]

    assert max(scarti("dx")) > 0.2  # il tratto con la coda cresciuta
    with pytest.raises(ValueError, match="nessun contatto del bacino"):
        analisi.allinea_piedi_sul_bacino()  # prima va allineato il bacino
    for lato, c in passi[2:4]:
        analisi.vai(int(np.ceil(c * 240)))
        analisi.aggiungi_evento(f"contatto {lato}")
    _, accoppiati = analisi.allinea_bacino_sui_contatti()
    assert accoppiati == 2
    assert analisi.contatti_del_bacino() == pytest.approx(contatti[1:], abs=0.004)  # il primo non ha volo
    per_lato = analisi.contatti_del_bacino_per_lato()
    assert per_lato["dx"] == pytest.approx(contatti[1::2], abs=0.004)

    risultati = analisi.allinea_piedi_sul_bacino()
    assert [r[0] for r in risultati] == ["imu-piedesx", "imu-piededx"]
    for lato in ("sx", "dx"):
        assert all(abs(s) < 0.004 for s in scarti(lato))

    # Salvata e riaperta: le correzioni restano.
    analisi.salva(tmp_path / "s.tva.json")
    riaperta = Analisi.da_file_sessione(tmp_path / "s.tva.json", cartella_cache=tmp_path / "cache")
    assert np.array_equal(riaperta.segnale("imu-piededx").tempi_ns, analisi.segnale("imu-piededx").tempi_ns)


def test_traccia_spostata_a_mano(tmp_path):
    """Far scorrere la traccia: una coppia «a mano» che prevale su quella dichiarata dallo stesso orologio."""
    from tva_app.controllo import METODO_A_MANO
    from tva_io.sintetici import genera_registrazione_lab

    analisi, _ = Analisi.da_registrazione_lab(
        genera_registrazione_lab(tmp_path), cartella_cache=tmp_path / "c"
    )
    id_sorgente = analisi.sorgenti_segnale[0].id
    campione = int(analisi.segnale(id_sorgente).tempi_ns[300])

    def secondi():
        return float(analisi.secondi_dal_primo_frame(analisi.sessione.in_master(id_sorgente, campione)[0]))

    prima = secondi()
    analisi.vai(100)
    analisi.sposta_segnale(id_sorgente, 10_000_000)
    assert secondi() - prima == pytest.approx(0.010, abs=0.0002)  # quasi tutto: pesa ±30 ms contro ±2
    analisi.sposta_segnale(id_sorgente, -4_000_000)  # aggiorna la stessa coppia, non ne aggiunge
    assert secondi() - prima == pytest.approx(0.006, abs=0.0002)
    metodi = [c.metodo for c in analisi.coppie_sincronizzazione(id_sorgente)]
    assert metodi.count(METODO_A_MANO) == 1 and len(metodi) == 2


def test_vettore_dell_imu_sul_punto(tmp_path):
    """Sensore inclinato (rollio 20°, beccheggio -10°) con accelerazione nota: 0,5 g avanti, 0,3 g su."""
    import math

    from tva_core import Verso

    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(60)], larghezza=64, altezza=48)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    rollio, beccheggio = math.radians(20), math.radians(-10)
    cr, sr, cb, sb = math.cos(rollio), math.sin(rollio), math.cos(beccheggio), math.sin(beccheggio)
    inclinazione = np.array([[cb, 0, sb], [0, 1, 0], [-sb, 0, cb]]) @ np.array(
        [[1, 0, 0], [0, cr, -sr], [0, sr, cr]]
    )
    avanti = (inclinazione @ np.array([0.0, 1.0, 0.0]))[:2]  # montato con +y in avanti
    avanti /= np.hypot(*avanti)
    mondo = np.array([0.5 * avanti[0], 0.5 * avanti[1], 1.0 + 0.3])  # in g, gravità compresa
    sensore = inclinazione.T @ mondo
    righe = ["t (s),ax (g),ay (g),az (g),AngleX (deg),AngleY (deg)"]
    righe += [f"{i / 200:.3f},{sensore[0]:.6f},{sensore[1]:.6f},{sensore[2]:.6f},20,-10" for i in range(200)]
    imu = tmp_path / "imu.csv"
    imu.write_text("\n".join(righe) + "\n")
    analisi.aggiungi_segnale(importa_segnale(imu, proponi_mappa(leggi_anteprima(imu)), "imu").sorgente)
    analisi.aggiungi_punto_libero("imu sacro", fisso=False)
    with pytest.raises(ValueError, match="asse non valido"):
        analisi.imposta_imu_sul_video("imu", "imu sacro", "+w")
    analisi.imposta_imu_sul_video("imu", "imu sacro", "+y")
    analisi.dichiara_verso(Verso.DESTRA)
    analisi.vai(10)
    assert analisi.vettore_imu("imu") is None  # il punto non è ancora toccato in questo frame
    analisi.punto_corrente = "imu sacro"
    analisi.tocca(30.0, 20.0)
    vettore = analisi.vettore_imu("imu")
    assert (vettore.x, vettore.y) == (30.0, 20.0)
    assert vettore.avanti == pytest.approx(0.5 * 9.80665, abs=0.01)
    assert vettore.su == pytest.approx(0.3 * 9.80665, abs=0.01)
    analisi.rimuovi_segnale("imu")
    assert analisi.vettori_imu_da_mostrare() == []


def _piede_sintetico(tmp_path, contatti_s, frustata_g=0.0):
    """IMU su un piede a 200 Hz: impatti di 15 g e la rotazione di spinta 0,15 s dopo; con `frustata_g`,
    la frustata del piede che si stacca (un picco di |a| nello stesso istante della spinta)."""
    t = np.arange(0, 2.5, 0.005)
    acc = np.zeros((len(t), 3))
    acc[:, 2] = 1.0
    giro = np.zeros((len(t), 3))
    for c in contatti_s:
        acc[:, 2] += 14 * np.exp(-(((t - c) / 0.008) ** 2))
        acc[:, 1] += frustata_g * np.exp(-(((t - c - 0.15) / 0.008) ** 2))
        giro[:, 0] -= 950 * np.exp(-(((t - c - 0.15) / 0.025) ** 2))
    righe = ["t (s),ax (g),ay (g),az (g),gx (deg/s),gy (deg/s),gz (deg/s)"]
    righe += [
        f"{t[i]:.3f},{acc[i, 0]:.4f},{acc[i, 1]:.4f},{acc[i, 2]:.4f},{giro[i, 0]:.2f},0,0"
        for i in range(len(t))
    ]
    file = tmp_path / "piede.csv"
    file.write_text("\n".join(righe) + "\n")
    return file


def test_appoggi_dagli_imu(tmp_path):
    contatti = [0.3 + 0.47 * k for k in range(5)]
    video = genera_video(
        tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48
    )  # 240 fps
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    file = _piede_sintetico(tmp_path, contatti, frustata_g=11)
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "piede-dx").sorgente)
    assert analisi.sensori_dei_piedi() == [("piede-dx", "dx")]
    # Contatti segnati a mano sui primi tre appoggi, 20 ms prima dell'IMU (come un Bluetooth in ritardo),
    # e lo stacco del primo.
    for c in contatti[:3]:
        analisi.vai(int(np.ceil((c - 0.020) * 240)))
        analisi.aggiungi_evento("contatto dx")
    analisi.vai(int(np.ceil((contatti[0] + 0.15 - 0.020) * 240)))
    analisi.aggiungi_evento("stacco dx")
    proposti = analisi.appoggi_dagli_imu("piede-dx", "dx")
    assert len(proposti) == 5 and not any(p.incerto for p in proposti)
    assert all(p.stacco_s - p.contatto_s == pytest.approx(0.15, abs=0.006) for p in proposti)
    scarti = [p.scarto_contatto_ms for p in proposti[:3]]
    assert all(s == pytest.approx(20, abs=3) for s in scarti) and proposti[3].scarto_contatto_ms is None
    assert proposti[0].frame_contatto == int(np.ceil(0.3 * 240))

    assert proposti[0].scarto_stacco_ms == pytest.approx(20, abs=3) and proposti[1].scarto_stacco_ms is None
    assert analisi.ritardo_imu("piede-dx", "dx").ritardo_s == pytest.approx(0.020, abs=0.003)
    spostamento = analisi.allinea_sui_contatti("piede-dx", "dx")
    assert spostamento == pytest.approx(-20, abs=3)
    proposti = analisi.appoggi_dagli_imu("piede-dx", "dx")
    assert all(abs(p.scarto_contatto_ms) < 3 for p in proposti[:3])

    # Come eventi: solo dove non c'è già un evento segnato a mano.
    assert analisi.aggiungi_appoggi_imu("piede-dx", proposti) == 2 + 4
    etichette = [e for _, e in analisi.eventi()]
    assert etichette.count("contatto dx") == 5 and etichette.count("stacco dx") == 5
    assert analisi.aggiungi_appoggi_imu("piede-dx", analisi.appoggi_dagli_imu("piede-dx", "dx")) == 0
    # Gli eventi aggiunti dall'IMU non contano come segnati a mano nel confronto.
    assert sum(p.scarto_contatto_ms is not None for p in analisi.appoggi_dagli_imu("piede-dx", "dx")) == 3


def test_ritardo_grande_misurato_su_un_appoggio(tmp_path):
    """Come sulla prova reale: il sensore segue il video di 190 ms. Con un solo contatto segnato non si
    misura; con contatto e stacco dello stesso appoggio sì, e l'allineamento lo toglie. Gli eventi sono
    momenti chiave con un nome proprio, come li ha segnati il coach: valgono come contatto e stacco."""
    contatti = [0.3 + 0.47 * k for k in range(5)]
    video = genera_video(tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48)
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    file = _piede_sintetico(tmp_path, contatti, frustata_g=11)
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "piede-dx").sorgente)
    analisi.vai(int(np.ceil((contatti[1] - 0.19) * 240)))
    analisi.aggiungi_evento("primo appoggio dx")
    assert not analisi.ritardo_imu("piede-dx", "dx").affidabile
    assert all(p.scarto_contatto_ms is None for p in analisi.appoggi_dagli_imu("piede-dx", "dx"))
    with pytest.raises(ValueError, match="contatto e stacco"):
        analisi.allinea_sui_contatti("piede-dx", "dx")

    analisi.vai(int(np.ceil((contatti[1] + 0.15 - 0.19) * 240)))
    analisi.aggiungi_evento("Primo stacco dx")
    ritardo = analisi.ritardo_imu("piede-dx", "dx")
    assert ritardo.affidabile and ritardo.ritardo_s == pytest.approx(0.19, abs=0.004)
    proposti = analisi.appoggi_dagli_imu("piede-dx", "dx")
    assert [p.scarto_contatto_ms is not None for p in proposti] == [False, True, False, False, False]
    assert proposti[1].scarto_contatto_ms == pytest.approx(190, abs=4)
    assert proposti[1].scarto_stacco_ms == pytest.approx(190, abs=4)
    assert analisi.allinea_sui_contatti("piede-dx", "dx") == pytest.approx(-190, abs=4)
    proposti = analisi.appoggi_dagli_imu("piede-dx", "dx")
    assert (
        abs(proposti[1].scarto_contatto_ms) < 3
        and abs(analisi.ritardo_imu("piede-dx", "dx").ritardo_s) < 0.003
    )


def test_fasi_di_appoggio_e_voli(tmp_path):
    """Appoggi dagli eventi segnati e dall'IMU di un piede; i voli tra uno stacco e il contatto dell'altro."""
    video = genera_video(
        tmp_path / "v.mov", [i * 375 for i in range(600)], larghezza=64, altezza=48
    )  # 240 fps
    analisi = Analisi.da_video(video, cartella_cache=tmp_path / "cache")
    for frame, etichetta in ((24, "contatto dx"), (48, "stacco dx"), (78, "contatto sx"), (102, "stacco sx"),
                             (132, "contatto dx"), (156, "stacco dx")):  # fmt: skip
        analisi.vai(frame)
        analisi.aggiungi_evento(etichetta)
    fasi = analisi.fasi_di_appoggio("eventi")
    assert [(f.lato, f.fonte) for f in fasi] == [("dx", "eventi"), ("sx", "eventi"), ("dx", "eventi")]
    assert fasi[0].fine_s - fasi[0].inizio_s == pytest.approx(24 / 240)
    voli = analisi.voli(fasi)
    assert len(voli) == 2 and voli[0][1] - voli[0][0] == pytest.approx(30 / 240)

    fase = analisi.fase_nel_frame("eventi", 36)
    assert (fase.tipo, fase.lato) == ("appoggio", "dx") and fase.durata_s == pytest.approx(0.1)
    assert fase.trascorso_s == pytest.approx(12.5 / 240)  # il contatto è a metà tra i frame 23 e 24
    assert analisi.fase_nel_frame("eventi", 60).tipo == "volo"
    assert analisi.fase_nel_frame("eventi", 300) is None and analisi.fase_nel_frame("nessuna", 36) is None

    # Dall'IMU del piede destro: tre appoggi da 0,15 s; con "entrambi" la fase viene dagli eventi.
    file = _piede_sintetico(tmp_path, [0.3, 0.77, 1.24])
    analisi.aggiungi_segnale(importa_segnale(file, proponi_mappa(leggi_anteprima(file)), "piede-dx").sorgente)
    dall_imu = analisi.fasi_di_appoggio("imu")
    assert len(dall_imu) == 3 and all(f.fonte == "imu" and f.lato == "dx" for f in dall_imu)
    assert len(analisi.fasi_di_appoggio("entrambi")) == 6
    assert analisi.fase_nel_frame("entrambi", 36).fonte == "eventi"
    analisi.imposta_parametri_appoggi_imu("piede-dx", 30.0, None)  # soglia sopra gli impatti
    assert analisi.fasi_di_appoggio("imu") == []
