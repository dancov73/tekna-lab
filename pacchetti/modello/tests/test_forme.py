"""Le forme delle ossa: i file `.stl` della cartella del modello, scritti a parole o a numeri."""

import numpy as np
import pytest

from tva_modello.forme import file_della_forma, leggi_forma, leggi_vtp, normali, scrivi_stl, scrivi_vtp

A_PAROLE = """solid prova
 facet normal 0 0 1
  outer loop
   vertex 0 0 0
   vertex 1 0 0
   vertex 0 2 0
  endloop
 endfacet
 facet normal 0 0 0
  outer loop
   vertex 0 0 1.5e-1
   vertex 0 1 0.15
   vertex -1 0 0.15
  endloop
 endfacet
endsolid prova
"""


def test_una_forma_scritta_a_parole_e_una_a_numeri_danno_gli_stessi_triangoli(tmp_path):
    (tmp_path / "parole.stl").write_text(A_PAROLE)
    triangoli = leggi_forma(tmp_path / "parole.stl")
    assert triangoli.shape == (2, 3, 3) and triangoli.dtype == np.float32
    assert triangoli[0].tolist() == [[0, 0, 0], [1, 0, 0], [0, 2, 0]] and triangoli[1, 0, 2] == pytest.approx(
        0.15
    )

    a_numeri = np.zeros(2, dtype=[("normale", "<f4", 3), ("vertici", "<f4", (3, 3)), ("altro", "<u2")])
    a_numeri["vertici"] = triangoli
    (tmp_path / "numeri.stl").write_bytes(b"\0" * 80 + np.uint32(2).tobytes() + a_numeri.tobytes())
    assert leggi_forma(tmp_path / "numeri.stl") == pytest.approx(triangoli)

    # Ogni triangolo guarda dalla parte in cui i suoi vertici girano in senso antiorario.
    assert normali(triangoli) == pytest.approx(np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]]))
    (tmp_path / "rotta.stl").write_text("solid x\n vertex 0 0 0\n vertex 1 0 0\nendsolid")
    with pytest.raises(ValueError):
        leggi_forma(tmp_path / "rotta.stl")


def test_il_file_di_una_forma_e_il_gemello_stl_di_quello_che_dice_il_modello(tmp_path):
    (tmp_path / "Geometry").mkdir()
    (tmp_path / "Geometry" / "femur_r.stl").write_text(A_PAROLE)
    assert file_della_forma(tmp_path, "femur_r.vtp") == tmp_path / "Geometry" / "femur_r.stl"
    assert file_della_forma(tmp_path, "tibia_r.vtp") is None
    assert (
        file_della_forma(tmp_path, "../fuori/femur_r.vtp") == tmp_path / "Geometry" / "femur_r.stl"
    )  # solo il nome


# --------------------------------------------------------------------------- i .vtp di MoBL-ARMS


def _vtp_compresso(punti: np.ndarray, legami: np.ndarray, fini: np.ndarray) -> bytes:
    """Un .vtp come quelli specchiati di MoBL-ARMS: dati in coda al file, compressi con zlib e in base64,
    con la testata di ogni array codificata per conto suo."""
    import base64
    import zlib

    pezzi, posto, coda = [], 0, b""
    for valori in (punti.astype("<f4"), legami.astype("<i8"), fini.astype("<i8")):
        compresso = zlib.compress(valori.tobytes())
        testata = np.array([1, len(valori.tobytes()), len(valori.tobytes()), len(compresso)], dtype="<u4")
        pezzo = base64.b64encode(testata.tobytes()) + base64.b64encode(compresso)
        pezzi.append(posto)
        posto += len(pezzo)
        coda += pezzo
    return (
        (
            '<?xml version="1.0"?>\n<VTKFile type="PolyData" version="0.1" byte_order="LittleEndian" '
            'compressor="vtkZLibDataCompressor">\n<PolyData>\n'
            f'<Piece NumberOfPoints="{len(punti)}" NumberOfPolys="{len(fini)}">\n'
            '<Points><DataArray type="Float32" NumberOfComponents="3" format="appended" '
            f'offset="{pezzi[0]}"/>'
            "</Points>\n"
            f'<Polys><DataArray type="Int64" Name="connectivity" format="appended" offset="{pezzi[1]}"/>'
            f'<DataArray type="Int64" Name="offsets" format="appended" offset="{pezzi[2]}"/></Polys>\n'
            '</Piece>\n</PolyData>\n<AppendedData encoding="base64">\n_'
        ).encode()
        + coda
        + b"\n</AppendedData>\n</VTKFile>\n"
    )


def test_un_vtp_a_parole_scritto_da_noi_si_rilegge_uguale(tmp_path):
    triangoli = np.array(
        [[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [0, 1, 0]]], dtype=np.float32
    )
    scrivi_vtp(tmp_path / "osso.vtp", triangoli)
    assert leggi_vtp(tmp_path / "osso.vtp") == pytest.approx(triangoli)
    scrivi_stl(tmp_path / "osso.stl", triangoli)
    assert leggi_forma(tmp_path / "osso.stl") == pytest.approx(triangoli)


def test_un_vtp_compresso_in_coda_e_i_poligoni_a_ventaglio(tmp_path):
    punti = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    legami = np.array([0, 1, 2, 3, 0, 1, 4])  # un quadrato e un triangolo
    fini = np.array([4, 7])
    (tmp_path / "specchio.vtp").write_bytes(_vtp_compresso(punti, legami, fini))
    triangoli = leggi_vtp(tmp_path / "specchio.vtp")
    assert triangoli.shape == (3, 3, 3)  # il quadrato diventa due triangoli
    assert triangoli[0] == pytest.approx(punti[[0, 1, 2]]) and triangoli[1] == pytest.approx(punti[[0, 2, 3]])
    assert triangoli[2] == pytest.approx(punti[[0, 1, 4]])
    (tmp_path / "rotto.vtp").write_text("<VTKFile><PolyData></PolyData></VTKFile>")
    with pytest.raises(ValueError):
        leggi_vtp(tmp_path / "rotto.vtp")
