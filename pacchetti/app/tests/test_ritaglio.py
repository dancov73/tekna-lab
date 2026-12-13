"""Il ritaglio delle tracce, nel controllo: «comincia qui» e «finisci qui» per il video, i sensori o tutte
le tracce; i calcoli lavorano sulla parte tenuta; punti, eventi e montaggio la seguono; si salva, si
riapre, si annulla."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from tva_app.controllo import SENSORI, TUTTE, VIDEO, Analisi
from tva_app.storia import Storia
from tva_core import Montaggio, Pezzo, Ritaglio

_spec = importlib.util.spec_from_file_location("finti_ritaglio", Path(__file__).with_name("conftest.py"))
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)

PIEDE = "imu-piede dx"
FRAME = int(
    (finti.PARTENZA_DEL_PIEDE_S + (finti.PASSI_DEL_PIEDE + 1) * finti.PASSO_DEL_PIEDE_S) * finti.FPS_PIEDE
)


def _istante(scena, secondi: float) -> int:
    """L'istante della sessione (ns master) a quei secondi della registrazione intera."""
    analisi = scena.analisi
    return analisi.origine_ns() + round((secondi - _zero(analisi)) * 1e9)


def _zero(analisi: Analisi) -> float:
    """Dove comincia la parte tenuta del video, in secondi della registrazione intera."""
    ritaglio = analisi.sessione.ritagli.get(analisi.id_video, Ritaglio())
    return (ritaglio.inizio_ns or 0) / 1e9


def test_comincia_qui_e_finisci_qui(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.n_frame == FRAME and analisi.riassunto_del_ritaglio().startswith("Nessun ritaglio")
    assert len(analisi.appoggi_quieti(PIEDE)) == finti.PASSI_DEL_PIEDE
    campioni = len(analisi.segnale(PIEDE))
    # Il video comincia due secondi prima di quello che serve: via.
    analisi.vai(scena.frame(2.0))
    assert analisi.comincia_da(analisi.tempo_master_ns(), VIDEO) == []
    assert analisi.n_frame == FRAME - scena.frame(2.0) and analisi.indice == 0  # lo stesso fotogramma
    assert analisi.tempo_ms() == 0 and analisi.secondi_dei_frame()[0] == 0  # il tempo riparte da zero
    assert len(analisi.segnale(PIEDE)) == campioni  # i sensori no: c'è il fermo in piedi
    assert analisi.frame_del_file() == FRAME
    camera, sensore = analisi.tracce_intere()
    assert (camera.tipo, camera.ritagliata, sensore.tipo, sensore.ritagliata) == (
        "camera",
        True,
        "sensore",
        False,
    )
    assert camera.tenuta_ns[0] - camera.inizio_ns == 2_000_000_000 and camera.tenuta_ns[1] == camera.fine_ns
    assert analisi.riassunto_del_ritaglio() == "Lavori su 5.5 s di video e 7.5 s di sensori"
    # I punti dei frame tagliati sono da parte; gli appoggi sono gli stessi, due secondi prima.
    assert len(analisi.traccia_punti("caviglia dx")) == analisi.n_frame
    assert analisi.sessione.fuori_ritaglio() == 2 * scena.frame(2.0)
    contatti = [p.contatto_s for p in analisi.appoggi_dagli_imu(PIEDE, "dx")]
    assert contatti == pytest.approx(finti.contatti_del_piede() - 2.0, abs=0.006)
    # Tutte le tracce finiscono a 5 s: restano i primi appoggi, gli altri non entrano più nei calcoli.
    assert analisi.finisci_a(_istante(scena, 5.0), TUTTE) == []
    assert analisi.n_frame == scena.frame(3.0) + 1
    assert len(analisi.segnale(PIEDE)) == scena.frame(5.0) + 1
    assert 3 <= len(analisi.appoggi_quieti(PIEDE)) <= 4
    assert analisi.riassunto_del_ritaglio() == "Lavori su 3.0 s di video e 5.0 s di sensori"
    # Già così: non cambia nulla, nemmeno la revisione.
    revisione = analisi.revisione
    assert analisi.finisci_a(_istante(scena, 5.0), TUTTE) == [] and analisi.revisione == revisione
    # Tutto torna intero.
    analisi.rimetti_tracce()
    assert (
        analisi.n_frame == FRAME and not analisi.sessione.ritagli and analisi.sessione.fuori_ritaglio() == 0
    )
    assert len(analisi.traccia_punti("caviglia dx")) == FRAME
    assert len(analisi.appoggi_quieti(PIEDE)) == finti.PASSI_DEL_PIEDE
    assert analisi.indice == scena.frame(2.0)  # ancora quel fotogramma


def test_senza_il_fermo_in_piedi_il_reset_non_si_fa(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.fermo_dei_sensori() is not None
    # I sensori da un secondo: il fermo in piedi c'è ancora.
    analisi.comincia_da(_istante(scena, 1.0), SENSORI)
    assert analisi.n_frame == FRAME and analisi.fermo_dei_sensori() is not None
    assert len(analisi.appoggi_quieti(PIEDE)) == finti.PASSI_DEL_PIEDE
    # Tagliati troppo stretti, a corsa cominciata: niente fermo, niente reset, niente tratto quieto.
    analisi.comincia_da(_istante(scena, 3.3), SENSORI)
    assert analisi.fermo_dei_sensori() is None
    assert analisi.allineamento_del_sensore(PIEDE).allineamento is None
    assert analisi.appoggi_quieti(PIEDE) == []
    # La maniglia più in fuori riprende la parte tagliata.
    assert analisi.sposta_bordo(PIEDE, "inizio", _istante(scena, 0.5))
    assert analisi.fermo_dei_sensori() is not None
    # Un ritaglio che non lascia nulla non si fa.
    assert not analisi.sposta_bordo(PIEDE, "fine", _istante(scena, 0.2))
    assert analisi.sessione.ritagli[PIEDE].fine_ns is None


def test_eventi_e_montaggio_seguono_il_ritaglio(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    scena.segna([0, 5])
    assert len(analisi.eventi()) == 4
    analisi.imposta_montaggio(Montaggio((Pezzo(1.0, 4.0), Pezzo(4.0, 7.0, 0.25))))
    analisi.comincia_da(_istante(scena, 2.0), TUTTE)
    analisi.finisci_a(_istante(scena, 5.0), TUTTE)
    # Gli eventi del primo appoggio restano, quelli del sesto (verso i 6 s) sono da parte.
    assert [etichetta for _, etichetta in analisi.eventi()] == ["contatto dx", "stacco dx"]
    assert analisi.eventi()[0][0] == scena.frame(float(finti.contatti_del_piede()[0]) - 2.0) + 1
    # Il montaggio: gli stessi istanti, contati dal nuovo zero, e solo quello che c'è ancora (una camera
    # vale da mezzo fotogramma prima del primo a mezzo dopo l'ultimo).
    mezzo = 0.5 / finti.FPS_PIEDE + 1e-9
    primo, secondo = analisi.montaggio.pezzi
    assert (primo.inizio_s, primo.fine_s, primo.velocita) == (pytest.approx(0.0, abs=mezzo), 2.0, 1.0)
    assert (secondo.inizio_s, secondo.fine_s, secondo.velocita) == (2.0, pytest.approx(3.0, abs=mezzo), 0.25)
    # L'inizio del video un secondo più in fuori: il montaggio si sposta di un secondo.
    assert analisi.sposta_bordo(analisi.id_video, "inizio", _istante(scena, 1.0))
    assert analisi.n_frame == scena.frame(4.0) + 1
    primo, secondo = analisi.montaggio.pezzi
    assert (primo.inizio_s, primo.fine_s) == (pytest.approx(1.0, abs=mezzo), pytest.approx(3.0))
    assert (secondo.inizio_s, secondo.fine_s) == (pytest.approx(3.0), pytest.approx(4.0, abs=mezzo))
    analisi.rimetti_tracce()
    assert len(analisi.eventi()) == 4


def test_si_salva_si_riapre_e_si_annulla(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    scena.segna([0, 5])
    storia = Storia(analisi)
    analisi.comincia_da(_istante(scena, 2.0), VIDEO)
    analisi.finisci_a(_istante(scena, 5.0), TUTTE)
    assert storia.registra()
    file = analisi.salva(scena.cartella / "prova.tva.json")
    dati = json.loads(file.read_text(encoding="utf-8"))
    assert dati["versione"] == "0.15" and {r["sorgente"] for r in dati["ritagli"]} == {
        analisi.id_video,
        PIEDE,
    }
    assert next(s for s in dati["sorgenti"] if s["tipo"] == "video")["tracce"][0]["frame"] == FRAME
    caviglia = next(d for d in dati["derivate"] if d.get("punto") == "caviglia dx")
    assert len(caviglia["pts"]) == FRAME  # nel file c'è tutto, anche i punti dei frame tagliati
    riaperta = Analisi.da_file_sessione(file, cartella_cache=scena.cartella / "cache")
    assert riaperta.n_frame == analisi.n_frame == scena.frame(3.0) + 1
    assert riaperta.sessione.ritagli == analisi.sessione.ritagli
    assert len(riaperta.segnale(PIEDE)) == len(analisi.segnale(PIEDE))
    assert len(riaperta.eventi()) == 2 and len(riaperta.traccia_punti("caviglia dx")) == riaperta.n_frame
    assert len(riaperta.appoggi_quieti(PIEDE)) == len(analisi.appoggi_quieti(PIEDE))
    # Annulla: le registrazioni tornano intere, con tutti i punti e gli eventi. Ripeti: di nuovo tagliate.
    assert storia.annulla() and not storia.solo_contenuti  # la finestra va ricostruita
    assert analisi.n_frame == FRAME and not analisi.sessione.ritagli and len(analisi.eventi()) == 4
    assert len(analisi.traccia_punti("caviglia dx")) == FRAME
    assert storia.ripeti()
    assert analisi.n_frame == scena.frame(3.0) + 1 and len(analisi.eventi()) == 2
    assert analisi.sessione.fuori_ritaglio() == 2 * (FRAME - analisi.n_frame) + 2


def test_il_profilo_di_tutta_la_registrazione(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    analisi.comincia_da(_istante(scena, 3.0), TUTTE)
    istanti, basso, alto = analisi.profilo_intero(PIEDE, 150)
    assert len(istanti) == len(basso) == len(alto) == 150
    sensore = analisi.tracce_intere()[1]
    assert istanti[0] == sensore.inizio_ns < sensore.tenuta_ns[0]  # anche la parte tagliata
    assert np.all(alto >= basso)
    # Fermo in piedi il sensore sente solo la gravità; in corsa i colpi sono molto più forti.
    fermo = istanti < sensore.tenuta_ns[0] - 500_000_000
    assert float(np.max(alto[fermo])) < 12 < float(np.max(alto[~fermo]))
    assert analisi.profilo_intero(PIEDE, 150)[1] is basso  # lo stesso calcolo, ricordato


def test_con_due_camere_ognuna_ha_il_suo_ritaglio(due_camere):
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    a, b = analisi.tracce_intere()
    assert (a.id, b.id) == (id_a, id_b) and a.fine_ns < b.fine_ns
    # «Comincia qui» dopo la fine della camera A: di lei non resterebbe nulla, non si tocca.
    frame_b = analisi.n_frame
    dopo_a = a.fine_ns + 200_000_000
    assert analisi.comincia_da(dopo_a, VIDEO) == ["camera 1"]
    assert id_a not in analisi.sessione.ritagli and id_b in analisi.sessione.ritagli
    assert analisi.id_video == id_b and analisi.n_frame < frame_b
    # La camera di riferimento ritagliata all'inizio: lo zero della sessione si sposta con lei, e la
    # camera B resta dov'era sull'orologio comune.
    inizio_b = analisi.tracce_intere()[1].tenuta_ns[0]
    assert analisi.sposta_bordo(id_a, "inizio", a.inizio_ns + 300_000_000)
    assert analisi.origine_ns() == pytest.approx(a.inizio_ns + 300_000_000, abs=5_000_000)
    assert analisi.tracce_intere()[1].tenuta_ns[0] == inizio_b
    assert analisi.secondi_camera(id_a)[0] == 0


def test_lavora_solo_sul_montaggio(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.lavora_sul_montaggio() == [] and not analisi.sessione.ritagli  # senza montaggio, niente
    # Tolti dal montaggio i tempi morti: prima dei 2,9 s e dopo i 6,5 s. In mezzo, un pezzo tolto.
    analisi.imposta_montaggio(Montaggio((Pezzo(2.9, 4.0), Pezzo(4.5, 6.5, 0.25))))
    revisione = analisi.revisione
    assert analisi.lavora_sul_montaggio() == []
    # Il video va dal primo all'ultimo pezzo: la linea del tempo e la riproduzione sono quelle.
    assert analisi.n_frame == scena.frame(3.6) + 1 and analisi.secondi_dei_frame()[0] == 0
    camera, sensore = analisi.tracce_intere()
    assert camera.tenuta_ns[0] - camera.inizio_ns == 2_900_000_000
    assert camera.fine_ns - camera.tenuta_ns[1] == pytest.approx(1e9, abs=1e7)
    # I sensori finiscono con il video, ma cominciano prima: quanto basta a tenere il fermo in piedi.
    assert sensore.tenuta_ns[1] == pytest.approx(camera.tenuta_ns[1], abs=1e7)
    assert sensore.tenuta_ns[0] < camera.tenuta_ns[0] - 1_000_000_000
    assert analisi.fermo_dei_sensori() is not None
    assert analisi.allineamento_del_sensore(PIEDE).allineamento is not None
    # Il montaggio segue: gli stessi pezzi contati dal nuovo zero, con il buco in mezzo che resta suo.
    pezzi = [(round(p.inizio_s, 3), round(p.fine_s, 3), p.velocita) for p in analisi.montaggio.pezzi]
    assert pezzi == [(0.0, 1.1, 1.0), (1.6, 3.6, 0.25)]
    # Già fatto: una seconda volta non cambia nulla.
    dopo = analisi.revisione
    assert dopo > revisione and analisi.lavora_sul_montaggio() == [] and analisi.revisione == dopo
    # «Rimetti tutto» riporta le registrazioni intere.
    analisi.rimetti_tracce()
    assert analisi.n_frame == FRAME and not analisi.sessione.ritagli


def test_lavora_solo_sul_montaggio_senza_fermo_e_con_due_camere(tmp_path, due_camere):
    # Con il fermo in piedi dentro il montaggio i sensori cominciano con il video: non c'è niente da
    # tenere prima (qui il reset è dato a mano a 2,95 s, e il montaggio parte da 1 s).
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    analisi.vai(scena.frame(2.95))
    analisi.azzera_qui()
    analisi.imposta_montaggio(Montaggio((Pezzo(1.0, 6.0),)))
    analisi.lavora_sul_montaggio()
    camera, sensore = analisi.tracce_intere()
    assert sensore.tenuta_ns[0] == pytest.approx(camera.tenuta_ns[0], abs=1e7)
    # Con due camere in fila ognuna si accorcia per la sua parte; quella che resta fuori non si tocca.
    analisi, id_a, id_b = due_camere
    analisi.sincronizza_da_zona_comune(id_b, id_a)
    a, b = analisi.tracce_intere()
    dopo_a = (a.fine_ns - analisi.origine_ns()) / 1e9 + 0.05
    fine_b = (b.fine_ns - analisi.origine_ns()) / 1e9
    analisi.imposta_montaggio(Montaggio((Pezzo(dopo_a, fine_b - 0.05),)))
    assert analisi.lavora_sul_montaggio() == ["camera 1"]
    assert id_a not in analisi.sessione.ritagli and id_b in analisi.sessione.ritagli
