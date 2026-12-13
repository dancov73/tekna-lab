"""La taratura degli appoggi su disco: si scrive, si rilegge, e un file rotto non ferma niente."""

from tva_core.taratura_appoggi import CampioneTaratura, Taratura
from tva_io.taratura import NOME_DEL_FILE, leggi_taratura, salva_taratura


def test_la_taratura_si_salva_e_si_rilegge(tmp_path):
    cartella = tmp_path / "taratura"
    assert leggi_taratura(cartella) == Taratura()  # non c'è ancora: vuota, e niente file
    assert not cartella.exists()
    campioni = [
        CampioneTaratura("ab" * 32, "dx", 3385 + 500 * n, 155.0, 135.0 + n, "2026-11-12") for n in range(3)
    ]
    taratura = Taratura().con_prova("ab" * 32, "dx", campioni)
    percorso = salva_taratura(taratura, cartella)
    assert percorso == cartella / NOME_DEL_FILE and leggi_taratura(cartella) == taratura
    testo = percorso.read_text(encoding="utf-8")
    assert "tva.taratura.appoggi" in testo and "nome" not in testo  # solo numeri e impronte
    assert not list(cartella.glob("*.tmp"))
    # Un file che non si legge vale come nessuna taratura: non si lancia niente.
    percorso.write_text("{ non è json", encoding="utf-8")
    assert leggi_taratura(cartella) == Taratura()
    percorso.write_text('{"campioni": [{"prova": "x"}]}', encoding="utf-8")
    assert leggi_taratura(cartella) == Taratura()
