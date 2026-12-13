import json
import os
import shutil

import numpy as np
import pytest

from tva_core import CoppiaTempi, Provenienza, Sessione, stima_aggancio
from tva_io import ErroreSorgente, StatoSorgente, apri_sessione, importa_video, salva_sessione

A_30_FPS = [i * 3000 for i in range(30)]


@pytest.fixture
def salvata(crea_video, cache, tmp_path):
    """Due video importati, il secondo agganciato al primo, sessione salvata."""
    riferimento = importa_video(crea_video("camera.mov", A_30_FPS), cartella_cache=cache).sorgente
    telefono = importa_video(crea_video("telefono.mov", [i * 194 for i in range(40)]), cartella_cache=cache)
    sessione = Sessione("prova-1", atleta="atleta-3")
    sessione.aggiungi_sorgente(riferimento)
    sessione.aggiungi_sorgente(telefono.sorgente)
    sessione.imposta_riferimento(riferimento.id)
    coppia = CoppiaTempi(0, 42_000_000, 1.2e6, Provenienza.MISURATO_MANUALE, "tap")
    sessione.aggancia(telefono.sorgente.id, stima_aggancio([coppia], riferimento.id))
    file_sessione = tmp_path / "prova-1.tva.json"
    salva_sessione(sessione, file_sessione)
    return file_sessione, sessione, telefono.sorgente


def test_salva_e_riapri(salvata, cache):
    file_sessione, _originale, telefono = salvata
    assert not file_sessione.with_name(file_sessione.name + ".tmp").exists()
    aperta = apri_sessione(file_sessione, cartella_cache=cache)
    assert set(aperta.stati.values()) == {StatoSorgente.INTEGRA}
    riaperto = aperta.sessione.sorgenti[telefono.id].tracce[0]
    assert np.array_equal(riaperto.pts, telefono.tracce[0].pts)
    assert int(aperta.sessione.in_master(telefono.id, 0)[0]) == 42_000_000
    assert aperta.sessione.atleta == "atleta-3"


def test_data_di_modifica_cambiata_ma_file_uguale(salvata, cache):
    file_sessione, _, telefono = salvata
    info = telefono.percorso.stat()
    os.utime(telefono.percorso, ns=(info.st_atime_ns, info.st_mtime_ns + 10**9))
    aperta = apri_sessione(file_sessione, cartella_cache=cache)
    assert aperta.stati[telefono.id] is StatoSorgente.INTEGRA
    assert aperta.sessione.sorgenti[telefono.id].impronta.modificato_ns == info.st_mtime_ns + 10**9


def test_file_spostato_si_apre_dalla_cache(salvata, cache, tmp_path):
    file_sessione, _, telefono = salvata
    telefono.percorso.rename(tmp_path / "altrove.mov")
    aperta = apri_sessione(file_sessione, cartella_cache=cache)
    assert aperta.stati[telefono.id] is StatoSorgente.MANCANTE
    assert len(aperta.sessione.sorgenti[telefono.id].tracce[0]) == 40


def test_file_spostato_senza_cache_va_ricollegato(salvata, cache, tmp_path):
    file_sessione, _, telefono = salvata
    nuovo = tmp_path / "spostato" / "telefono.mov"
    nuovo.parent.mkdir()
    shutil.copy2(telefono.percorso, nuovo)
    telefono.percorso.unlink()
    shutil.rmtree(cache)

    with pytest.raises(ErroreSorgente) as errore:
        apri_sessione(file_sessione, cartella_cache=cache)
    assert list(errore.value.problemi) == [telefono.id]

    aperta = apri_sessione(file_sessione, cartella_cache=cache, ricollega={telefono.id: nuovo})
    assert aperta.stati[telefono.id] is StatoSorgente.INTEGRA
    assert aperta.sessione.sorgenti[telefono.id].percorso == nuovo.resolve()
    salva_sessione(aperta.sessione, file_sessione)  # il nuovo percorso resta nel file
    dati = json.loads(file_sessione.read_text())
    assert next(s for s in dati["sorgenti"] if s["id"] == telefono.id)["percorso"] == str(nuovo.resolve())


def test_file_diverso_rifiutato(salvata, cache, crea_video):
    file_sessione, _, telefono = salvata
    altro = crea_video("altro.mov", [i * 194 for i in range(40)], metadati={"com.android.model": "X"})
    with pytest.raises(ErroreSorgente, match="hash diverso"):
        apri_sessione(file_sessione, cartella_cache=cache, ricollega={telefono.id: altro})


def test_cartella_spostata_il_file_accanto_alla_sessione_si_ritrova_da_solo(salvata, cache, tmp_path):
    """Sessione e video spostati insieme (un'altra cartella, un altro computer): niente da ricollegare."""
    file_sessione, _, telefono = salvata
    altrove = tmp_path / "portata altrove"
    altrove.mkdir()
    nuova = altrove / file_sessione.name
    shutil.copy2(file_sessione, nuova)
    nuovo = altrove / telefono.percorso.name
    shutil.copy2(telefono.percorso, nuovo)
    os.utime(nuovo, ns=(1, 1))  # una copia fatta da un altro programma non tiene la data
    telefono.percorso.unlink()
    shutil.rmtree(cache)

    aperta = apri_sessione(nuova, cartella_cache=cache)
    assert aperta.stati[telefono.id] is StatoSorgente.INTEGRA
    assert aperta.sessione.sorgenti[telefono.id].percorso == nuovo.resolve()
    assert len(aperta.sessione.sorgenti[telefono.id].tracce[0]) == 40


def test_una_sessione_scritta_su_windows_trova_il_video_accanto(salvata, cache, tmp_path):
    file_sessione, _, telefono = salvata
    dati = json.loads(file_sessione.read_text(encoding="utf-8"))
    voce = next(s for s in dati["sorgenti"] if s["id"] == telefono.id)
    voce["percorso"] = "C:\\Users\\coach\\Videos\\" + telefono.percorso.name
    altrove = tmp_path / "da windows"
    altrove.mkdir()
    nuova = altrove / file_sessione.name
    nuova.write_text(json.dumps(dati), encoding="utf-8")
    nuovo = altrove / telefono.percorso.name
    shutil.copy2(telefono.percorso, nuovo)

    aperta = apri_sessione(nuova, cartella_cache=cache)
    assert aperta.sessione.sorgenti[telefono.id].percorso == nuovo.resolve()


def test_un_file_con_lo_stesso_nome_ma_diverso_non_si_prende(salvata, cache, tmp_path, crea_video):
    file_sessione, _, telefono = salvata
    altrove = tmp_path / "con un altro video"
    altrove.mkdir()
    nuova = altrove / file_sessione.name
    shutil.copy2(file_sessione, nuova)
    altro = crea_video("altro.mov", [i * 194 for i in range(40)], metadati={"com.android.model": "X"})
    shutil.copy2(altro, altrove / telefono.percorso.name)
    telefono.percorso.unlink()

    aperta = apri_sessione(nuova, cartella_cache=cache)  # si apre dalla cache, senza il video
    assert aperta.stati[telefono.id] is StatoSorgente.MANCANTE
    shutil.rmtree(cache)
    with pytest.raises(ErroreSorgente, match="va ricollegato"):
        apri_sessione(nuova, cartella_cache=cache)
