"""Gli appoggi dal sensore allineato di un piede, nel controllo: il tratto quieto al posto dei picchi, il
ritardo misurato sugli appoggi, la taratura che si fa da sola salvando, la frenata come freccia e curva."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from tva_app import controllo
from tva_app.controllo import PREFISSO_IMU, Analisi
from tva_core.taratura_appoggi import CAMPIONI_MINIMI
from tva_io.taratura import NOME_DEL_FILE

_spec = importlib.util.spec_from_file_location("finti_app_quieti", Path(__file__).with_name("conftest.py"))
finti = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finti)

PIEDE = "imu-piede dx"
CHI = f"{PREFISSO_IMU}{PIEDE}"


def test_con_il_sensore_allineato_gli_appoggi_vengono_dal_tratto_quieto(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.allineamento_del_sensore(PIEDE).allineamento is not None
    assert len(analisi.appoggi_quieti(PIEDE)) == finti.PASSI_DEL_PIEDE
    proposti = analisi.appoggi_dagli_imu(PIEDE, "dx")
    assert len(proposti) == finti.PASSI_DEL_PIEDE and all(p.quieto and not p.stimato for p in proposti)
    assert [p.contatto_s for p in proposti] == pytest.approx(finti.contatti_del_piede(), abs=0.006)
    primo = proposti[0]
    assert (primo.stacco_s - primo.contatto_s) == pytest.approx(finti.APPOGGIO_DEL_SENSORE_S, abs=0.02)
    assert primo.durata_sensore_ms == pytest.approx(1000 * (primo.stacco_s - primo.contatto_s))
    assert primo.frenata == pytest.approx(0.3, abs=0.15) and primo.decelerazione_g < -5
    assert primo.frame_contatto == pytest.approx(scena.frame(primo.contatto_s), abs=1)
    assert primo.scarto_contatto_ms is None  # niente di segnato a mano
    # Le fasce degli appoggi sulla linea del tempo e nei grafici sono queste.
    fasi = analisi.fasi_di_appoggio("imu")
    assert len(fasi) == finti.PASSI_DEL_PIEDE and not any(f.incerto for f in fasi)
    assert analisi.volo_dopo("dx", primo.stacco_s) is None  # c'è un piede solo: nessun volo
    # Un sensore che non è di un piede, o senza reset, resta ai picchi di prima.
    assert analisi.appoggi_quieti("non c'è") == []
    analisi.vai(scena.frame(2.9))
    analisi.azzera_qui()
    analisi.vai(scena.frame(3.2))  # il coach azzera mentre il piede si muove: niente reset
    analisi.azzera_qui()
    assert analisi.appoggi_quieti(PIEDE) == []
    assert not any(p.quieto for p in analisi.appoggi_dagli_imu(PIEDE, "dx"))
    analisi.fermo_da_solo()
    assert len(analisi.appoggi_imu(PIEDE, "dx")) == finti.PASSI_DEL_PIEDE


def test_il_ritardo_si_misura_sugli_appoggi_e_si_toglie(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.ritardo_imu(PIEDE, "dx") is None  # niente di segnato
    with pytest.raises(ValueError, match="segna il contatto"):
        analisi.allinea_sui_contatti(PIEDE, "dx")
    scena.segna([2, 3])
    ritardo = analisi.ritardo_imu(PIEDE, "dx")
    assert ritardo.dagli_appoggi and ritardo.affidabile and abs(ritardo.ritardo_s) < 0.006
    proposti = analisi.appoggi_imu(PIEDE, "dx")
    assert [p.scarto_contatto_ms is not None for p in proposti] == [False, False, True, True, *[False] * 4]
    assert abs(proposti[2].scarto_contatto_ms) < 6
    # Lo stacco del sensore viene 20 ms prima di quello segnato: è quello che la taratura deve imparare.
    assert proposti[2].scarto_stacco_ms == pytest.approx(-20, abs=7)
    # Il sensore in ritardo di 130 ms, come via Bluetooth: si misura e si toglie.
    analisi.sposta_segnale(PIEDE, 130_000_000)
    assert analisi.ritardo_imu(PIEDE, "dx").ritardo_s == pytest.approx(0.130, abs=0.006)
    assert analisi.allinea_sui_contatti(PIEDE, "dx") == pytest.approx(-130, abs=6)
    assert abs(analisi.ritardo_imu(PIEDE, "dx").ritardo_s) < 0.006
    # Come eventi: contatti e stacchi misurati dove non c'è già quello segnato a mano.
    aggiunti = analisi.aggiungi_appoggi_imu(PIEDE, analisi.appoggi_imu(PIEDE, "dx"))
    assert aggiunti == 2 * (finti.PASSI_DEL_PIEDE - 2)
    metodi = {e.metodo for e in analisi.sessione.derivate[analisi.nome_eventi].eventi}
    assert any("tratto quieto" in (m or "") for m in metodi)
    assert analisi.ritardo_imu(PIEDE, "dx").segnati == 4  # quelli aggiunti dal sensore non contano


def test_la_taratura_si_fa_da_sola_salvando_un_appoggio_o_due_per_prova(tmp_path, taratura_finta):
    """Tre prove, due appoggi segnati per ognuna, come nei video ripresi da vicino."""
    assert not taratura_finta.exists()
    prime = []
    for variante in range(3):
        scena = finti.scena_del_piede(tmp_path, variante)
        analisi = scena.analisi
        assert analisi.confronti_per_la_taratura() == []
        # Senza appoggi segnati, salvando non si scrive niente.
        analisi.salva(scena.cartella / "prova.tva.json")
        assert (taratura_finta / NOME_DEL_FILE).exists() == (variante > 0)
        scena.segna([1 + variante, 4])
        confronti = analisi.confronti_per_la_taratura()
        assert len(confronti) == 2 and {c.lato for c in confronti} == {"dx"}
        assert all(c.differenza_ms == pytest.approx(20, abs=7) for c in confronti)
        prima = [p.stacco_s for p in analisi.appoggi_imu(PIEDE, "dx")]
        prime.append(prima)
        analisi.salva()
        analisi.salva()  # salvare due volte non conta due volte
        assert len(analisi.taratura.campioni) == 2 * (variante + 1)
        pronta = 2 * (variante + 1) >= CAMPIONI_MINIMI
        assert analisi.taratura.pronta == pronta
        dopo = [p.stacco_s for p in analisi.appoggi_imu(PIEDE, "dx")]
        if pronta:
            # Dal quinto appoggio la correzione si applica: gli stacchi vanno 20 ms più in là…
            assert analisi.taratura.correzione_ms() == pytest.approx(20, abs=6)
            assert np.subtract(dopo, prima) == pytest.approx(0.020, abs=0.006)
            # …e quello che il sensore sbagliava sullo stacco sparisce.
            segnati = [p for p in analisi.appoggi_imu(PIEDE, "dx") if p.scarto_stacco_ms is not None]
            assert len(segnati) == 2 and all(abs(p.scarto_stacco_ms) < 8 for p in segnati)
            assert analisi.taratura.precisione_ms() < 8
        else:
            assert dopo == prima and analisi.taratura.correzione_ms() is None
    # Il file ha solo numeri e impronte; tre prove, tre impronte diverse.
    scritto = json.loads((taratura_finta / NOME_DEL_FILE).read_text(encoding="utf-8"))
    assert len(scritto["campioni"]) == 6 and len({c["prova"] for c in scritto["campioni"]}) == 3
    assert set(scritto["campioni"][0]) == {
        "prova",
        "lato",
        "contatto_ms",
        "segnato_ms",
        "sensore_ms",
        "giorno",
    }
    # La prima prova, riaperta, prende la correzione fatta con le altre.
    riaperta = Analisi.da_file_sessione(tmp_path / "prova0" / "prova.tva.json", cartella_cache=tmp_path / "c")
    assert riaperta.taratura.pronta
    stacchi = [p.stacco_s for p in riaperta.appoggi_imu(PIEDE, "dx")]
    assert np.subtract(stacchi, prime[0]) == pytest.approx(0.020, abs=0.006)
    # Tolti gli eventi segnati e salvato, i suoi confronti escono dalla taratura.
    for indice in sorted({indice for indice, _ in riaperta.eventi()}):
        riaperta.vai(indice)
        riaperta.cancella_eventi_nel_frame()
    riaperta.salva()
    assert len(riaperta.taratura.campioni) == 4 and not riaperta.taratura.pronta
    riaperta.ricomincia_taratura()
    assert (
        riaperta.taratura.campioni == ()
        and json.loads((taratura_finta / NOME_DEL_FILE).read_text(encoding="utf-8"))["campioni"] == []
    )


def test_la_frenata_e_una_freccia_sul_piede_con_la_sua_curva(tmp_path):
    scena = finti.scena_del_piede(tmp_path)
    analisi = scena.analisi
    assert analisi.frecce_possibili(CHI) == ("v", "a", "imu", "inc", "rot", "fr")
    assert analisi.frecce_accese() == {}
    analisi.accendi_freccia(CHI, "fr")
    contatto = float(finti.contatti_del_piede()[2])
    # In volo niente freccia; durante l'appoggio una freccia all'indietro (si corre verso destra).
    assert analisi.frecce_nel_frame(scena.frame(contatto - 0.1)) == []
    (freccia,) = analisi.frecce_nel_frame(scena.frame(contatto + 0.05))
    assert (freccia.chi, freccia.tipo, freccia.unita) == (CHI, "fr", "m/s")
    assert freccia.valore == pytest.approx(0.3, abs=0.15) and freccia.testo == controllo.testo_frenata(
        freccia.valore
    )
    assert freccia.punta_x < freccia.x and freccia.punta_y == pytest.approx(freccia.y)
    assert freccia.x - freccia.punta_x == pytest.approx(60 * freccia.valore, rel=0.01)  # 60 pixel per m/s
    assert (freccia.x, freccia.y) == pytest.approx((30.0, 32.0))  # fra caviglia e metatarso
    assert analisi.valori_delle_frecce(CHI, scena.frame(contatto + 0.05))["fr"].startswith("frena 0.")
    assert analisi.valori_delle_frecce(CHI, scena.frame(contatto + 0.2))["fr"].startswith(
        "frena"
    )  # appena finito
    assert analisi.valori_delle_frecce(CHI, scena.frame(1.5))["fr"] == ""
    assert controllo.testo_frenata(-0.2) == "non frena" and controllo.testo_frenata(0.62) == "frena 0.6 m/s"
    # La curva: l'accelerazione in avanti del piede, con gli appoggi di quel piede e la frenata colorata.
    (corsia,) = analisi.corsie_dei_vettori()
    assert corsia.titolo == "IMU imu-piede dx · accelerazione in avanti" and corsia.unita == "g"
    assert corsia.con_segno and corsia.lato == "dx" and len(corsia.aree) == finti.PASSI_DEL_PIEDE
    (curva,) = corsia.curve
    assert curva.tipo == "fr_imu" and float(np.nanmin(curva.valori)) == pytest.approx(-10, abs=1.5)
    da, a, testo = corsia.aree[2]
    assert da < contatto < a < contatto + 0.03 and testo.endswith("m/s")
    analisi.accendi_freccia(CHI, "fr", False)
    assert analisi.corsie_dei_vettori() == [] and analisi.frecce_nel_frame(scena.frame(contatto + 0.05)) == []
