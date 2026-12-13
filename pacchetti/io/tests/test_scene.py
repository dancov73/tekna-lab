"""Le scene ricordate su disco: si scrivono, si rileggono, e un file rotto non ferma niente."""

from tva_core.ultima_scena import ScenaRicordata, SceneRicordate
from tva_io.scene import NOME_DEL_FILE, leggi_scene, salva_scene


def test_le_scene_ricordate_si_salvano_e_si_rileggono(tmp_path):
    cartella = tmp_path / "scene"
    assert leggi_scene(cartella) == SceneRicordate()  # non c'è ancora: nessuna, e niente file
    assert not cartella.exists()
    numeri = {"oggetti": {"blocco_davanti": {"x_m": -0.54, "dimensioni": {"inclinazione_gradi": 50.0}}}}
    scene = SceneRicordate().con(ScenaRicordata("blocchi", "a1b2c3d4e5f6", "2026-11-17T18:05:00", numeri))
    percorso = salva_scene(scene, cartella)
    assert percorso == cartella / NOME_DEL_FILE and leggi_scene(cartella) == scene
    testo = percorso.read_text(encoding="utf-8")
    assert "tva.scene.ricordate" in testo and "nome" not in testo and "posti" not in testo
    assert not list(cartella.glob("*.tmp"))
    # Un file che non si legge vale come nessuna scena: non si lancia niente.
    for rotto in ("{ non è json", '{"scene": [{"tipo": "blocchi"}]}', '{"scene": [3]}', "[]"):
        percorso.write_text(rotto, encoding="utf-8")
        assert leggi_scene(cartella) == SceneRicordate()
