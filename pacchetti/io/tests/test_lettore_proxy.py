import hashlib

import numpy as np
import pytest

from tva_io import LettoreFrame, genera_proxy, importa_video, leggi_tabella_pts, percorso_proxy
from tva_io.sintetici import genera_video

PTS = [i * 3000 for i in range(60)]


def _impronta(immagine):
    return hashlib.blake2b(immagine.tobytes(), digest_size=8).hexdigest()


def _riferimento(percorso, tabella):
    """Impronte di tutti i frame letti in sequenza, dall'inizio."""
    with LettoreFrame(percorso, tabella.pts) as lettore:
        return [_impronta(lettore.rgb(i)) for i in range(len(tabella.pts))]


@pytest.fixture
def con_gop(crea_video):
    """MPEG-4 con un keyframe ogni 10 frame, come i file reali."""
    percorso = crea_video("gop.mp4", PTS, codec="mpeg4", gop=10, larghezza=96, altezza=64)
    return percorso, leggi_tabella_pts(percorso)


def test_il_file_di_prova_ha_davvero_un_gop(con_gop):
    _, tabella = con_gop
    assert 3 <= tabella.chiave.sum() < len(PTS)


def test_accesso_casuale_esatto(con_gop):
    percorso, tabella = con_gop
    attese = _riferimento(percorso, tabella)
    ordine = np.random.default_rng(3).permutation(len(PTS)).tolist()
    with LettoreFrame(percorso, tabella.pts, tabella.chiave) as lettore:
        for i in [*ordine, 59, 0, 9, 10, 11, 58]:
            assert _impronta(lettore.rgb(i)) == attese[i]


def test_avanti_di_un_frame_senza_salti(con_gop):
    percorso, tabella = con_gop
    with LettoreFrame(percorso, tabella.pts, tabella.chiave) as lettore:
        lettore.frame(12)
        salti = lettore.salti
        for i in range(13, 20):  # nessun keyframe tra 12 e 19
            lettore.frame(i)
        assert lettore.salti == salti
        lettore.frame(25)  # il keyframe 20 sta in mezzo: conviene saltarci
        assert lettore.salti == salti + 1


def test_quanti_frame_da_decodificare(con_gop):
    """Un passo avanti costa un frame; un salto, tutti quelli dal keyframe che lo precede."""
    percorso, tabella = con_gop
    with LettoreFrame(percorso, tabella.pts, tabella.chiave) as lettore:
        assert lettore.frame_da_decodificare(0) == 1 and lettore.frame_da_decodificare(17) == 8
        lettore.frame(12)
        assert lettore.frame_da_decodificare(13) == 1 and lettore.frame_da_decodificare(19) == 7
        assert lettore.frame_da_decodificare(25) == 6  # dal keyframe 20, che sta in mezzo
        assert lettore.frame_da_decodificare(12) == 3  # indietro: di nuovo dal keyframe 10
    with LettoreFrame(percorso, tabella.pts) as senza_keyframe_noti:
        assert senza_keyframe_noti.frame_da_decodificare(17) == 18
    with LettoreFrame(percorso, tabella.pts, solo_intra=True) as intra:
        assert intra.frame_da_decodificare(40) == 1


def test_lettura_annullata_e_ripresa(con_gop):
    percorso, tabella = con_gop
    attese = _riferimento(percorso, tabella)
    with LettoreFrame(percorso, tabella.pts, tabella.chiave) as lettore:
        assert lettore.frame(19, annulla=lambda: True) is None
        assert _impronta(lettore.rgb(19)) == attese[19]


def test_proxy_stessi_pts_tutti_keyframe_e_fedele(con_gop, tmp_path):
    percorso, tabella = con_gop
    sha = importa_video(percorso, cartella_cache=tmp_path / "cache").sorgente.impronta.sha256
    avanzamento = []
    proxy = genera_proxy(percorso, sha, tmp_path / "proxy", avanzamento=avanzamento.append)
    assert proxy == percorso_proxy(sha, tmp_path / "proxy")
    assert avanzamento[-1] == len(PTS)
    tabella_proxy = leggi_tabella_pts(proxy)
    assert np.array_equal(tabella_proxy.pts, tabella.pts)
    assert tabella_proxy.chiave.all()
    with LettoreFrame(percorso, tabella.pts) as a, LettoreFrame(proxy, tabella_proxy.pts) as b:
        for i in (0, 17, 59):
            differenza = a.rgb(i).astype(float) - b.rgb(i).astype(float)
            assert 10 * np.log10(255**2 / np.mean(differenza**2)) > 35

    istante = proxy.stat().st_mtime_ns
    assert genera_proxy(percorso, sha, tmp_path / "proxy") == proxy  # già pronto: non si rigenera
    assert proxy.stat().st_mtime_ns == istante


def test_proxy_annullato_non_lascia_file(con_gop, tmp_path):
    percorso, _ = con_gop
    contati = []
    risultato = genera_proxy(
        percorso, "abc", tmp_path / "proxy", avanzamento=contati.append, annulla=lambda: len(contati) >= 5
    )
    assert risultato is None
    assert list((tmp_path / "proxy").iterdir()) == []


def test_campione_reale_accesso_casuale(campione_reale):
    tabella = leggi_tabella_pts(campione_reale)
    indici = [479, 0, 960, 1263, 481, 480, 5]
    with LettoreFrame(campione_reale, tabella.pts) as sequenziale:
        attese = {}
        for i in range(max(indici) + 1):
            immagine = sequenziale.rgb(i)
            if i in indici:
                attese[i] = _impronta(immagine)
    with LettoreFrame(campione_reale, tabella.pts, tabella.chiave) as lettore:
        for i in indici:
            assert _impronta(lettore.rgb(i)) == attese[i]


def test_i_frame_precedenti_si_possono_raccogliere(con_gop):
    percorso, tabella = con_gop
    attese = _riferimento(percorso, tabella)
    raccolti = {}
    voluti = {int(tabella.pts[i]): i for i in range(12, 19)}
    with LettoreFrame(percorso, tabella.pts, tabella.chiave) as lettore:
        lettore.frame(
            19,
            raccogli=lambda pts, frame: raccolti.update(
                {voluti[pts]: _impronta(frame.to_ndarray(format="rgb24"))}
            ),
            da_raccogliere=set(voluti),
        )
    assert raccolti == {i: attese[i] for i in range(12, 19)}


def test_lettore_solo_intra_per_il_proxy(tmp_path):
    """Con soli keyframe si decodifica solo il pacchetto richiesto: stessi frame, anche saltando."""
    pts = [i * 375 for i in range(60)]
    video = genera_video(tmp_path / "intra.mov", pts, codec="mjpeg", larghezza=64, altezza=48)
    with (
        LettoreFrame(video, np.array(pts)) as normale,
        LettoreFrame(video, np.array(pts), solo_intra=True) as intra,
    ):
        for indice in (0, 1, 9, 40, 41, 3, 59):  # avanti con salti, poi indietro
            assert np.array_equal(normale.rgb(indice), intra.rgb(indice))
        # All'inizio, tornando indietro e nei due salti lunghi in avanti (da 9 a 40, da 3 a 59): da
        # vicino si scorrono i pacchetti, da lontano si salta senza leggere quelli in mezzo.
        assert intra.salti == 4
        assert intra.rgb(10, annulla=lambda: True) is None
        assert np.array_equal(intra.rgb(10), normale.rgb(10))
