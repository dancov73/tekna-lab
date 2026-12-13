import numpy as np
import pytest

from tva_modello import VERSIONE, ErroreScambio, Forma, Richiesta, Risposta, Scena, accanto_alla_sessione


def _risposta(k: int = 4) -> Risposta:
    return Risposta(
        fotogrammi=np.arange(2, 2 + k),
        tempi_s=np.arange(k) / 240,
        fattori={"thigh": 1.07, "shank": 0.95},
        coordinate=("pelvis_tx", "knee_angle_r"),
        valori=np.arange(k * 2, dtype=float).reshape(k, 2),
        angoli=np.array([False, True]),
        muscoli=("bflh_r", "recfem_r"),
        lunghezze_m=np.array([[0.44, 0.40]] * k) + np.arange(k)[:, None] * 0.01,
        in_piedi_m=np.array([0.40, 0.40]),
        errore_m=np.full(k, 0.012),
        note=("Nose lasciato fuori: c'è in meno di metà dei fotogrammi",),
        motore="OpenSim 4.6 · modello di prova",
        impronta="0123456789abcdef01234567",
    )


def test_la_richiesta_va_e_torna_dal_file(corsa, tmp_path):
    corsa.scrivi(tmp_path / "richiesta.npz")
    letta = Richiesta.leggi(tmp_path / "richiesta.npz")
    assert letta.marker == corsa.marker and letta.massa_kg == corsa.massa_kg
    assert np.array_equal(letta.tempi_s, corsa.tempi_s) and np.array_equal(letta.punti_m, corsa.punti_m)
    assert letta.impronta() == corsa.impronta()


def test_l_impronta_cambia_con_quello_che_il_motore_riceve(corsa):
    punti = corsa.punti_m.copy()
    punti[10, 3, 0] += 0.001  # un punto spostato di un millimetro
    assert Richiesta(corsa.tempi_s, corsa.marker, punti, corsa.massa_kg).impronta() != corsa.impronta()
    assert Richiesta(corsa.tempi_s, corsa.marker, corsa.punti_m, 70.0).impronta() != corsa.impronta()
    punti = corsa.punti_m.copy()
    punti[5, 2] = np.nan  # un punto che manca: l'impronta c'è lo stesso, ed è un'altra
    assert Richiesta(corsa.tempi_s, corsa.marker, punti, corsa.massa_kg).impronta() != corsa.impronta()
    assert Richiesta(corsa.tempi_s, corsa.marker, corsa.punti_m.copy(), 68.0).impronta() == corsa.impronta()


def test_una_richiesta_sbagliata_si_rifiuta(corsa):
    with pytest.raises(ErroreScambio, match="non conosce"):
        Richiesta(corsa.tempi_s, ("Coda", *corsa.marker[1:]), corsa.punti_m, 68.0)
    with pytest.raises(ErroreScambio, match="due volte"):
        Richiesta(corsa.tempi_s, (corsa.marker[1], *corsa.marker[1:]), corsa.punti_m, 68.0)
    with pytest.raises(ErroreScambio, match="attesi"):
        Richiesta(corsa.tempi_s[:-1], corsa.marker, corsa.punti_m, 68.0)
    with pytest.raises(ErroreScambio, match="crescere"):
        Richiesta(corsa.tempi_s[::-1], corsa.marker, corsa.punti_m, 68.0)


def test_la_risposta_va_e_torna_dal_file(tmp_path):
    risposta = _risposta()
    risposta.scrivi(tmp_path / "risposta.npz")
    letta = Risposta.leggi(tmp_path / "risposta.npz")
    assert (
        letta.fattori == risposta.fattori and letta.note == risposta.note and letta.motore == risposta.motore
    )
    assert letta.coordinate == risposta.coordinate and letta.muscoli == risposta.muscoli
    assert np.array_equal(letta.fotogrammi, risposta.fotogrammi) and np.array_equal(
        letta.angoli, risposta.angoli
    )
    assert np.allclose(
        letta.lunghezze_m, risposta.lunghezze_m, atol=1e-6
    )  # nel file sono a precisione singola
    # L'allungamento è in percento della lunghezza in piedi: 100 è il muscolo a riposo.
    assert letta.allungamento("bflh_r") == pytest.approx([110.0, 112.5, 115.0, 117.5], abs=1e-3)
    assert np.array_equal(letta.coordinata("knee_angle_r"), [1.0, 3.0, 5.0, 7.0])


def test_il_risultato_di_una_sessione_sta_accanto_al_suo_file(tmp_path):
    assert accanto_alla_sessione(tmp_path / "prova.tva.json") == tmp_path / "prova.tva.modello.npz"
    risposta = _risposta()
    risposta.scrivi(accanto_alla_sessione(tmp_path / "prova.tva.json"))
    assert Risposta.leggi(tmp_path / "prova.tva.modello.npz").impronta == risposta.impronta


def test_una_risposta_con_i_pezzi_di_misura_diversa_si_rifiuta():
    buona = _risposta()
    with pytest.raises(ErroreScambio, match="lunghezze_m"):
        Risposta(**{**buona.__dict__, "lunghezze_m": buona.lunghezze_m[:-1]})


def test_un_file_di_un_altra_versione_non_si_legge(corsa, tmp_path):
    file = tmp_path / "vecchia.npz"
    corsa.scrivi(file)
    with np.load(file) as dati:
        np.savez(file, **{**dict(dati), "versione": VERSIONE + 1})
    with pytest.raises(ErroreScambio, match="versione"):
        Richiesta.leggi(file)


def _scena(k: int = 3) -> Scena:
    posizioni = np.zeros((k, 2, 3), dtype=np.float32)
    posizioni[:, 0, 0] = np.linspace(0.0, 9.0, k)  # il bacino avanza di nove metri
    posizioni[:, 1] = posizioni[:, 0] + [0.0, -0.4, 0.08]
    rotazioni = np.tile(np.eye(3, dtype=np.float32), (k, 2, 1, 1))
    percorsi = np.zeros((k, 5, 3), dtype=np.float32)
    percorsi[:, :, 0] = posizioni[:, :1, 0] + np.linspace(-0.1, 0.1, 5)
    percorsi[:, :, 1] = 0.87654
    posto = np.hstack([np.eye(3), [[0.0], [0.1], [0.0]]])
    forme = (Forma("femur_r.vtp", 1, (1.07, 1.07, 1.07), posto),)
    return Scena(
        np.arange(k), np.arange(k) / 240, ("pelvis", "femur_r"), posizioni, rotazioni, forme,
        ("bflh_r", "recfem_r"), np.array([0, 3, 5]), percorsi, "abc",
    )  # fmt: skip


def test_la_scena_va_e_torna_e_i_percorsi_perdono_meno_di_un_millimetro(tmp_path):
    scena = _scena()
    scena.scrivi(tmp_path / "scena.npz")
    letta = Scena.leggi(tmp_path / "scena.npz")
    assert letta.corpi == scena.corpi and letta.muscoli == scena.muscoli and letta.impronta == "abc"
    assert letta.posizioni == pytest.approx(scena.posizioni) and letta.rotazioni == pytest.approx(
        scena.rotazioni
    )
    # I percorsi sono scritti rispetto al bacino, con numeri corti: anche a nove metri restano giusti.
    assert np.abs(letta.percorsi - scena.percorsi).max() < 0.001
    assert letta.percorso(0, 2).shape == (3, 3) and letta.percorso(1, 2).shape == (2, 3)
    (forma,) = letta.forme
    assert (forma.file, forma.corpo, forma.scala) == ("femur_r.vtp", 1, (1.07, 1.07, 1.07))
    assert forma.posto == pytest.approx(scena.forme[0].posto)


def test_una_scena_che_non_torna_non_si_costruisce():
    buona = _scena()
    with pytest.raises(ErroreScambio):
        Scena(**{**buona.__dict__, "rotazioni": buona.rotazioni[:, :1]})
    with pytest.raises(ErroreScambio):
        Scena(
            **{**buona.__dict__, "inizi": np.array([0, 3, 4])}
        )  # i percorsi hanno cinque punti, non quattro
    with pytest.raises(ErroreScambio):
        Scena(**{**buona.__dict__, "forme": (Forma("x.vtp", 7, (1, 1, 1), np.zeros((3, 4))),)})


def test_il_risultato_e_la_scena_stanno_accanto_alla_sessione(tmp_path):
    sessione = tmp_path / "prova.tva.json"
    assert accanto_alla_sessione(sessione).name == "prova.tva.modello.npz"
    assert accanto_alla_sessione(sessione, "scena").name == "prova.tva.scena.npz"
