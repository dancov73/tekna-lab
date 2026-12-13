"""L'esportazione per i programmi 3D: un file glTF binario fatto come dicono le specifiche."""

import json
import shutil
import struct
import subprocess

import numpy as np
import pytest

from tva_modello import Forma, Scena
from tva_modello.esporta import (
    VERSO_GLTF,
    MuscoloDaEsportare,
    OggettoDaEsportare,
    dalla_verticale,
    quaternioni,
    scrivi_glb,
    senza_salti,
)

TRIANGOLO = """solid t
 facet normal 0 0 1
  outer loop
   vertex 0 0 0
   vertex 0.1 0 0
   vertex 0 -0.4 0
  endloop
 endfacet
endsolid t
"""


def _gira(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Un vettore girato da un quaternione x, y, z, w."""
    asse, w = q[:3], q[3]
    return v + 2 * np.cross(asse, np.cross(asse, v) + w * v)


def _scena(k: int = 5) -> Scena:
    """Un bacino che avanza e un femore sotto, a destra, che gira; un muscolo di due tratti."""
    tempi = np.arange(k) / 240
    posizioni = np.zeros((k, 2, 3), dtype=np.float32)
    posizioni[:, 0] = np.stack([9.0 * tempi, np.full(k, 0.95), np.zeros(k)], axis=1)
    posizioni[:, 1] = posizioni[:, 0] + [0.0, -0.07, 0.08]
    rotazioni = np.tile(np.eye(3, dtype=np.float32), (k, 2, 1, 1))
    angoli = np.linspace(0.0, 1.0, k)  # il femore gira attorno all'asse z
    rotazioni[:, 1, 0, 0], rotazioni[:, 1, 0, 1] = np.cos(angoli), -np.sin(angoli)
    rotazioni[:, 1, 1, 0], rotazioni[:, 1, 1, 1] = np.sin(angoli), np.cos(angoli)
    percorsi = np.repeat(posizioni[:, 1:2], 3, axis=1) + np.array([[0, 0, 0], [0, -0.2, 0], [0.1, -0.4, 0]])
    posto = np.hstack([np.eye(3), np.zeros((3, 1))])
    return Scena(
        np.arange(k), tempi, ("pelvis", "femur_r"), posizioni, rotazioni,
        (Forma("r_pelvis.vtp", 0, (1.0, 1.0, 1.0), posto), Forma("femur_r.vtp", 1, (2.0, 2.0, 2.0), posto)),
        ("bflh_r",), np.array([0, 3]), percorsi.astype(np.float32), "abc",
    )  # fmt: skip


def _modello(cartella):
    (cartella / "Geometry").mkdir()
    for nome in ("r_pelvis.stl", "femur_r.stl"):
        (cartella / "Geometry" / nome).write_text(TRIANGOLO)
    return cartella


def _apri(file):
    """Il file com'è scritto: il documento e i numeri, letti pezzo per pezzo."""
    dati = file.read_bytes()
    magia, versione, lunghezza = struct.unpack_from("<III", dati, 0)
    assert (magia, versione, lunghezza) == (0x46546C67, 2, len(dati)) and len(dati) % 4 == 0
    lungo, tipo = struct.unpack_from("<II", dati, 12)
    assert tipo == 0x4E4F534A and lungo % 4 == 0
    documento = json.loads(dati[20 : 20 + lungo].decode("utf-8"))
    lungo_binario, tipo = struct.unpack_from("<II", dati, 20 + lungo)
    assert tipo == 0x004E4942 and lungo_binario % 4 == 0 and 28 + lungo + lungo_binario == len(dati)
    binario = dati[28 + lungo :]
    assert documento["buffers"] == [{"byteLength": lungo_binario}]

    def numeri(accesso: int) -> np.ndarray:
        a = documento["accessors"][accesso]
        vista = documento["bufferViews"][a["bufferView"]]
        assert a["componentType"] == 5126 and vista["byteOffset"] % 4 == 0
        per_riga = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        valori = np.frombuffer(binario, "<f4", a["count"] * per_riga, vista["byteOffset"])
        return valori.reshape(a["count"], per_riga)

    return documento, numeri


def test_da_una_rotazione_al_suo_quaternione():
    assert quaternioni(np.eye(3)) == pytest.approx([0, 0, 0, 1])
    quarto = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])  # un quarto di giro attorno a z
    assert quaternioni(quarto) == pytest.approx([0, 0, np.sin(np.pi / 4), np.cos(np.pi / 4)])
    # Rotazioni qualunque, anche di mezzo giro: il quaternione gira i vettori come la matrice.
    casuale = np.random.default_rng(3)
    for asse, angolo in zip(casuale.normal(size=(40, 3)), casuale.uniform(-np.pi, np.pi, 40), strict=True):
        asse = asse / np.linalg.norm(asse)
        k = np.array([[0, -asse[2], asse[1]], [asse[2], 0, -asse[0]], [-asse[1], asse[0], 0]])
        matrice = np.eye(3) + np.sin(angolo) * k + (1 - np.cos(angolo)) * k @ k
        q = quaternioni(matrice)
        assert np.linalg.norm(q) == pytest.approx(1.0)
        for v in np.eye(3):
            assert _gira(q, v) == pytest.approx(matrice @ v, abs=1e-9)
    mezzo_giro = np.diag([1.0, -1.0, -1.0])
    assert abs(quaternioni(mezzo_giro)[0]) == pytest.approx(1.0)
    # Lungo il tempo non salta al suo opposto.
    salti = senza_salti(np.array([[0, 0, 0, 1.0], [0, 0, -0.1, -0.995], [0, 0, 0.2, 0.98]]))
    assert salti[1] == pytest.approx([0, 0, 0.1, 0.995]) and salti[2, 3] > 0


def test_il_quaternione_che_porta_la_verticale_su_una_direzione():
    for direzione in ([1.0, 0, 0], [0, 0, 1.0], [0, 1.0, 0], [0, -1.0, 0], [0.6, 0.0, -0.8]):
        q = dalla_verticale(np.array(direzione))
        assert np.linalg.norm(q) == pytest.approx(1.0)
        assert _gira(q, np.array([0.0, 1.0, 0.0])) == pytest.approx(direzione, abs=1e-9)


def test_il_file_e_fatto_come_dicono_le_specifiche(tmp_path):
    scena = _scena()
    muscolo = MuscoloDaEsportare("bicipite femorale dx", (0,), (0.22, 0.53, 0.90), 0.005)
    fatto = scrivi_glb(scena, tmp_path / "scena.glb", _modello(tmp_path), [muscolo])
    assert (fatto.ossa, fatto.muscoli, fatto.tratti, fatto.fotogrammi) == (2, 1, 2, 5)
    assert fatto.byte == (tmp_path / "scena.glb").stat().st_size and fatto.durata_s == pytest.approx(4 / 240)
    documento, numeri = _apri(tmp_path / "scena.glb")
    assert documento["asset"] == {"version": "2.0", "generator": "Tekna Lab"} and documento["scene"] == 0

    # Un oggetto «atleta» gira gli assi come li vuole glTF, e porta tutto il resto.
    nodi = documento["nodes"]
    assert documento["scenes"][0]["nodes"] == [0] and nodi[0]["children"] == [1, 2, 3, 4]
    assert [n["name"] for n in nodi] == ["atleta", "pelvis", "femur_r", "bflh_r · 1", "bflh_r · 2"]
    verso = np.array(nodi[0]["rotation"])
    assert verso == pytest.approx(VERSO_GLTF)
    assert _gira(verso, np.array([1.0, 0, 0])) == pytest.approx(
        [0, 0, 1], abs=1e-9
    )  # l'avanti del modello è z
    assert _gira(verso, np.array([0, 0, 1.0])) == pytest.approx([-1, 0, 0], abs=1e-9)  # la sua destra è -x
    assert _gira(verso, np.array([0, 1.0, 0])) == pytest.approx([0, 1, 0], abs=1e-9)  # l'alto resta l'alto

    # Le forme: i vertici con minimo e massimo dichiarati, il femore allargato due volte.
    femore = documento["meshes"][nodi[2]["mesh"]]["primitives"][0]
    posizioni = documento["accessors"][femore["attributes"]["POSITION"]]
    assert posizioni["min"] == pytest.approx([0, -0.8, 0]) and posizioni["max"] == pytest.approx([0.2, 0, 0])
    assert documento["bufferViews"][posizioni["bufferView"]]["target"] == 34962
    assert numeri(femore["attributes"]["NORMAL"]) == pytest.approx(np.tile([0, 0, -1.0], (3, 1)))
    assert documento["materials"][femore["material"]]["name"] == "ossa"

    # Il movimento: un'animazione sola, tempi in secondi che crescono, con minimo e massimo dichiarati.
    (animazione,) = documento["animations"]
    bersagli = [(c["target"]["node"], c["target"]["path"]) for c in animazione["channels"]]
    assert len(set(bersagli)) == len(bersagli) == 2 * 2 + 2 * 3  # ogni oggetto e ogni voce una volta sola
    quando = {s["input"] for s in animazione["samplers"]}
    assert len(quando) == 1 and all(s["interpolation"] == "LINEAR" for s in animazione["samplers"])
    tempi = documento["accessors"][quando.pop()]
    assert tempi["type"] == "SCALAR" and tempi["min"] == [0.0] and tempi["max"] == pytest.approx([4 / 240])
    canali = {
        b: animazione["samplers"][c["sampler"]]["output"]
        for b, c in zip(bersagli, animazione["channels"], strict=True)
    }
    assert numeri(canali[1, "translation"]) == pytest.approx(scena.posizioni[:, 0])
    giri = numeri(canali[2, "rotation"])
    assert np.linalg.norm(giri, axis=1) == pytest.approx(np.ones(5), abs=1e-6)
    assert giri[-1] == pytest.approx([0, 0, np.sin(0.5), np.cos(0.5)], abs=1e-6)  # un radiante attorno a z

    # Il muscolo: ogni tratto parte dal suo punto, è lungo quanto il tratto e guarda verso il punto dopo.
    assert numeri(canali[3, "translation"]) == pytest.approx(scena.percorsi[:, 0])
    assert numeri(canali[3, "scale"]) == pytest.approx(np.tile([0.005, 0.2, 0.005], (5, 1)))
    assert numeri(canali[4, "scale"])[0, 1] == pytest.approx(np.hypot(0.1, 0.2))
    secondo = numeri(canali[4, "rotation"])[0]
    assert _gira(secondo.astype(float), np.array([0, 1.0, 0])) == pytest.approx(
        np.array([0.1, -0.2, 0]) / np.hypot(0.1, 0.2), abs=1e-6
    )
    tubo = documento["meshes"][nodi[3]["mesh"]]["primitives"][0]
    assert documento["materials"][tubo["material"]]["pbrMetallicRoughness"]["baseColorFactor"] == [
        0.22,
        0.53,
        0.90,
        1.0,
    ]
    assert documento["accessors"][tubo["attributes"]["POSITION"]]["min"] == pytest.approx([-1, 0, -1])


def test_senza_le_forme_delle_ossa_si_esportano_i_muscoli_e_senza_niente_lo_dice(tmp_path):
    scena = _scena()
    muscolo = MuscoloDaEsportare("bicipite femorale dx", (0,), (0.2, 0.5, 0.9))
    fatto = scrivi_glb(scena, tmp_path / "muscoli.glb", None, [muscolo])
    assert (fatto.ossa, fatto.tratti) == (0, 2)
    documento, _ = _apri(tmp_path / "muscoli.glb")
    assert [m["name"] for m in documento["materials"]] == ["bicipite femorale dx"]
    assert scrivi_glb(scena, tmp_path / "ossa.glb", _modello(tmp_path), ossa=True).tratti == 0
    with pytest.raises(ValueError, match="niente da esportare"):
        scrivi_glb(scena, tmp_path / "vuoto.glb", None)
    with pytest.raises(ValueError, match="due fotogrammi"):
        scrivi_glb(_scena(1), tmp_path / "fermo.glb", tmp_path, [muscolo])


DENTRO_BLENDER = """
import sys
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[sys.argv.index("--") + 1])
scena = bpy.context.scene
femore, tratto = bpy.data.objects["femur_r"], bpy.data.objects["bflh_r · 2"]
scena.render.fps = 240
scena.frame_set(0)
prima = femore.matrix_world.translation.copy()
scena.frame_set(4)
dopo = femore.matrix_world.translation.copy()
print("TROVATI", len(bpy.data.objects), len(bpy.data.actions), sorted(m.name for m in bpy.data.materials))
print("FEMORE", *(round(v, 4) for v in (*prima, *dopo)))
print("TRATTO", *(round(v, 4) for v in tratto.matrix_world.to_scale()))
"""


def _cuneo() -> np.ndarray:
    """Un oggetto fermo: due triangoli a terra, mezzo metro davanti all'origine."""
    a, b, c, d = (0.5, 0.0, -0.1), (0.7, 0.0, -0.1), (0.7, 0.0, 0.1), (0.5, 0.0, 0.1)
    return np.array([(a, b, c), (a, c, d)])


def test_gli_oggetti_della_scena_stanno_fermi_accanto_all_atleta(tmp_path):
    scena = _scena()
    blocco = OggettoDaEsportare("blocco davanti", _cuneo(), (1.0, 0.6, 0.0))
    fatto = scrivi_glb(scena, tmp_path / "scena.glb", _modello(tmp_path), oggetti=[blocco])
    assert (fatto.ossa, fatto.muscoli, fatto.oggetti) == (2, 0, 1)
    documento, numeri = _apri(tmp_path / "scena.glb")
    nodi = documento["nodes"]
    # È figlio di «atleta» come le ossa, così gira con gli stessi assi; non ha posto né giro suoi.
    assert [n["name"] for n in nodi] == ["atleta", "pelvis", "femur_r", "blocco davanti"]
    assert nodi[0]["children"] == [1, 2, 3] and set(nodi[3]) == {"name", "mesh"}
    mossi = {canale["target"]["node"] for canale in documento["animations"][0]["channels"]}
    assert mossi == {1, 2}  # si muovono solo le ossa
    forma = documento["meshes"][nodi[3]["mesh"]]["primitives"][0]
    posizioni = documento["accessors"][forma["attributes"]["POSITION"]]
    assert posizioni["count"] == 6 and posizioni["min"] == pytest.approx([0.5, 0, -0.1])
    assert posizioni["max"] == pytest.approx([0.7, 0, 0.1])
    assert numeri(forma["attributes"]["POSITION"]) == pytest.approx(_cuneo().reshape(-1, 3))
    materiale = documento["materials"][forma["material"]]
    assert materiale["name"] == "blocco davanti" and materiale["doubleSided"]
    assert materiale["pbrMetallicRoughness"]["baseColorFactor"] == pytest.approx([1.0, 0.6, 0.0, 1.0])

    # Senza l'atleta (né ossa né muscoli) non si esporta: gli oggetti da soli non sono una scena.
    with pytest.raises(ValueError, match="niente da esportare"):
        scrivi_glb(scena, tmp_path / "vuota.glb", None, oggetti=[blocco])


@pytest.mark.skipif(shutil.which("blender") is None, reason="su questa macchina Blender non c'è")
def test_blender_apre_anche_gli_oggetti_della_scena(tmp_path):
    blocco = OggettoDaEsportare("blocco davanti", _cuneo(), (1.0, 0.6, 0.0))
    scrivi_glb(_scena(), tmp_path / "scena.glb", _modello(tmp_path), oggetti=[blocco])
    programma = (
        "import sys, bpy\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "bpy.ops.import_scene.gltf(filepath=sys.argv[-1])\n"
        "blocco = bpy.data.objects['blocco davanti']\n"
        "angoli = [blocco.matrix_world @ v.co for v in blocco.data.vertices]\n"
        "minimi = [round(min(a[i] for a in angoli), 3) for i in range(3)]\n"
        "massimi = [round(max(a[i] for a in angoli), 3) for i in range(3)]\n"
        "print('BLOCCO', blocco.animation_data is None, *minimi, *massimi)\n"
    )
    (tmp_path / "apri.py").write_text(programma, encoding="utf-8")
    comando = ["blender", "--background", "--factory-startup", "--python", str(tmp_path / "apri.py")]
    esito = subprocess.run(
        [*comando, "--", str(tmp_path / "scena.glb")], capture_output=True, text=True, timeout=180
    )
    riga = next((r for r in esito.stdout.splitlines() if r.startswith("BLOCCO")), None)
    assert riga is not None, esito.stdout[-1500:] + esito.stderr[-1500:]
    fermo, *estremi = riga.split()[1:]
    # In Blender l'alto è z, il davanti dell'atleta sono le y che calano, la sua destra le x che calano:
    # il blocco sta a terra, fra 50 e 70 centimetri davanti, a cavallo del piano della corsa. Non si muove.
    assert fermo == "True"
    assert [float(v) for v in estremi] == pytest.approx([-0.1, -0.7, 0.0, 0.1, -0.5, 0.0], abs=1e-3)


@pytest.mark.skipif(shutil.which("blender") is None, reason="su questa macchina Blender non c'è")
def test_blender_apre_il_file_con_il_movimento(tmp_path):
    scena = _scena()
    muscolo = MuscoloDaEsportare("bicipite femorale dx", (0,), (0.22, 0.53, 0.90), 0.005)
    scrivi_glb(scena, tmp_path / "scena.glb", _modello(tmp_path), [muscolo])
    (tmp_path / "apri.py").write_text(DENTRO_BLENDER, encoding="utf-8")
    comando = ["blender", "--background", "--factory-startup", "--python", str(tmp_path / "apri.py")]
    esito = subprocess.run(
        [*comando, "--", str(tmp_path / "scena.glb")], capture_output=True, text=True, timeout=180
    )
    righe = {
        r.split()[0]: r.split(maxsplit=1)[1]
        for r in esito.stdout.splitlines()
        if r[:6] in ("TROVAT", "FEMORE", "TRATTO")
    }
    assert set(righe) == {"TROVATI", "FEMORE", "TRATTO"}, esito.stdout[-1500:] + esito.stderr[-1500:]
    # L'oggetto «atleta», due ossa e due tratti di muscolo; un'azione per ogni oggetto che si muove.
    assert righe["TROVATI"].startswith("5 4 ['bicipite femorale dx', 'ossa']")
    # In Blender l'alto è z e il davanti è -y: il femore sta a 0,88 di altezza, alla destra dell'atleta
    # (x che calano), e in quattro fotogrammi avanza di 15 centimetri.
    x0, y0, z0, x1, y1, z1 = (float(v) for v in righe["FEMORE"].split())
    assert (x0, z0) == pytest.approx((-0.08, 0.88), abs=1e-3) and (x1, z1) == pytest.approx(
        (x0, z0), abs=1e-3
    )
    assert y0 == pytest.approx(0.0, abs=1e-3) and y1 == pytest.approx(-9.0 * 4 / 240, abs=1e-3)
    # Il tratto di muscolo è sottile e lungo quanto il tratto.
    scala = sorted(float(v) for v in righe["TRATTO"].split())
    assert scala == pytest.approx([0.005, 0.005, np.hypot(0.1, 0.2)], abs=1e-3)
