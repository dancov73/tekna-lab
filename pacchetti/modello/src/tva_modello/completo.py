"""Il modello completo: quello di Pose2Sim con le braccia di MoBL-ARMS e i loro muscoli.

Si costruisce sul PC, una volta, dai file dei due modelli (`tva_modello.installa`, `tva_modello.braccia`), con
OpenSim: per questo è un programma a parte, come il motore.

    PYTHONPATH=<cartella che contiene tva_modello> <python con opensim> -m tva_modello.completo \\
        <cartella opensim> [file di MoBL-ARMS scaricato da SimTK]

Che cosa fa (le scelte vengono dalla prova del 26/11/2026 su un atleta inventato):
1. legge MoBL-ARMS, scritto per OpenSim 3, e lo riscrive per OpenSim 4;
2. dal modello di Pose2Sim toglie omero, ulna, radio e mano dei due lati con le loro articolazioni;
3. attacca al tronco clavicola, scapola, braccio, avambraccio e mano di MoBL-ARMS, con il ritmo della spalla
   (clavicola e scapola seguono l'elevazione del braccio) e i loro muscoli: il torace di MoBL ha gli assi del
   tronco di Pose2Sim, e basta spostarlo perché le teste degli omeri cadano dove Pose2Sim ha le spalle;
4. del gran dorsale tiene i 28 fasci di Pose2Sim, che partono da vertebre, costole e bacino, e ne sposta
   l'attacco sull'omero nuovo, nello stesso punto del corpo; quello di MoBL, attaccato a un torace rigido, no;
5. lascia fuori i legamenti e le forze che limitano le articolazioni di MoBL: servono solo alla dinamica, e
   quelle del polso sono scritte in gradi (lo dice il leggimi di MoBL-ARMS);
6. tiene fermi la rotazione dell'avambraccio e il polso: dai punti non si vedono, l'ultimo del braccio è il
   polso;
7. mette i marker di gomito e polso nel centro delle articolazioni nuove; il cinto della spalla si scala
   con il tronco, il carpo con l'avambraccio;
8. dalla forma del tronco toglie scapole e clavicole, che ora si muovono con il braccio, e scrive il gemello
   `.stl` delle ossa di MoBL, che arrivano solo in `.vtp`.

Alla fine controlla che il modello si carichi, che le spalle e gli attacchi del gran dorsale siano rimasti al
loro posto, e scrive `completo.json` con le fonti. Tutto va in `…/opensim/completo`, scritto in una cartella
provvisoria che prende il suo nome alla fine. Mentre lavora scrive righe `AVANZAMENTO`, come il motore; se non
riesce, una riga `ERRORE <perché>` ed esce con 2.
"""

from __future__ import annotations

import copy
import json
import locale
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import numpy as np

from tva_modello.braccia import (
    BIMANUALE,
    MODELLO_DELLE_BRACCIA,
    OSSA,
    braccia_estratte,
    cartella_braccia,
    estrai_braccia,
)
from tva_modello.dove import cartella_opensim
from tva_modello.forme import leggi_forma, leggi_vtp, scrivi_stl, scrivi_vtp
from tva_modello.installa import (
    ARCHIVIO,
    ErroreInstallazione,
    cartella_modello,
    metti_al_suo_posto,
    modello_installato,
)
from tva_modello.motore import (
    CINEMATICA,
    MARKER_DEL_MODELLO,
    MODELLO,
    MODELLO_COMPLETO,
    SCALA,
    avanzamento,
)

NOME_DEL_MODELLO = "TeknaLab_completo"
INFORMAZIONI = "completo.json"
VERSIONE = 1
LATI = ("r", "l")
VECCHIE = {f"{osso}_{lato}" for osso in ("humerus", "ulna", "radius", "hand") for lato in LATI}
"""Le ossa del braccio di Pose2Sim, che quelle di MoBL-ARMS sostituiscono."""
CINTO = ("clavicle", "clavphant", "scapula", "scapphant", "humphant", "humphant1")
"""Il cinto della spalla di MoBL-ARMS (con i corpi senza massa del ritmo): si scala come il tronco."""
FERME = {"pro_sup": 0.0, "deviation": 0.0, "flexion": 0.0}
"""Rotazione dell'avambraccio e polso: dai punti non si vedono, restano a zero."""
RIPOSO_DI_MOBL = {"shoulder_elv": 0.0, "elv_angle": 0.0, "shoulder_rot": 0.0, "elbow_flexion": 0.0}
RIPOSO_DI_POSE2SIM = {"arm_flex": 0.0, "arm_add": 0.0, "arm_rot": 0.0, "elbow_flex": 0.0}
"""La posa di riferimento dei due modelli: braccia lungo il corpo, gomiti distesi."""
GRAN_DORSALE_DI_MOBL = ("LAT1", "LAT2", "LAT3")
FORMA_DEL_TRONCO, FORMA_NUOVA_DEL_TRONCO = "hat_ribs_scap.vtp", "hat_ribs_tekna.vtp"
PEZZI_DEL_CINTO = 4
"""Nella forma del tronco di Pose2Sim, i pezzi del cinto: le due scapole e le due clavicole."""
TOLLERANZA_M = 1e-3


def cartella_completo(cartella: Path | None = None) -> Path:
    return (cartella or cartella_opensim()) / "completo"


def modello_completo_pronto(cartella: Path | None = None) -> bool:
    pronta = cartella_completo(cartella)
    return all((pronta / nome).is_file() for nome in (MODELLO_COMPLETO, MARKER_DEL_MODELLO, INFORMAZIONI))


def informazioni(cartella: Path | None = None) -> dict:
    """Quello che `completo.json` dice del modello completo; vuoto se non c'è o non si legge."""
    try:
        return json.loads((cartella_completo(cartella) / INFORMAZIONI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# --------------------------------------------------------------------------- XML


def _vettore(testo: str | None) -> np.ndarray:
    return np.array([float(v) for v in (testo or "").split()])


def _scrivi_vettore(elemento: ET.Element, valori: np.ndarray) -> None:
    elemento.text = " ".join(repr(float(v)) for v in valori)


def _tocca(elemento: ET.Element, corpi: set[str]) -> bool:
    testo = ET.tostring(elemento, encoding="unicode")
    return any(f"/bodyset/{corpo}<" in testo or f"/bodyset/{corpo}/" in testo for corpo in corpi)


def _sposta_funzione(funzione: ET.Element, delta: float) -> None:
    """Aggiunge `delta` ai valori di una funzione di OpenSim: il posto di un punto mobile di un percorso."""
    if funzione.tag in ("PiecewiseLinearFunction", "SimmSpline", "NaturalCubicSpline", "GCVSpline"):
        _scrivi_vettore(funzione.find("y"), _vettore(funzione.findtext("y")) + delta)
    elif funzione.tag == "Constant":
        funzione.find("value").text = repr(float(funzione.findtext("value")) + delta)
    elif funzione.tag == "LinearFunction":
        a, b = _vettore(funzione.findtext("coefficients"))
        _scrivi_vettore(funzione.find("coefficients"), np.array([a, b + delta]))
    else:
        raise ErroreInstallazione(f"un punto mobile con una funzione {funzione.tag}: non so spostarlo")


def _oggetti(modello: ET.Element, insieme: str) -> ET.Element:
    trovato = modello.find(f"{insieme}/objects")
    if trovato is None:
        raise ErroreInstallazione(f"nel modello manca {insieme}")
    return trovato


# --------------------------------------------------------------------------- con OpenSim


def _in_posa(osim, file: Path, riposo: dict[str, float], libero: bool):
    """Il modello nella posa di riferimento. `libero`: il torace di MoBL, che sta sul terreno, va a zero."""
    modello = osim.Model(str(file))
    stato = modello.initSystem()
    coordinate = modello.getCoordinateSet()
    nomi = {coordinate.get(i).getName() for i in range(coordinate.getSize())}
    for nome in ("r_x", "r_y", "r_z", "t_x", "t_y", "t_z") if libero else ():
        coordinate.get(nome).setValue(stato, 0.0, False)
    for radice, valore in riposo.items():
        for lato in LATI:
            if f"{radice}_{lato}" in nomi:
                coordinate.get(f"{radice}_{lato}").setValue(stato, valore, False)
    modello.assemble(stato)
    modello.realizePosition(stato)
    return modello, stato


def _posa(modello, stato, corpo: str, rispetto: str) -> tuple[np.ndarray, np.ndarray]:
    """Rotazione e posto dell'origine di un corpo nel quadro di un altro."""

    def nel_terreno(nome: str) -> tuple[np.ndarray, np.ndarray]:
        quadro = modello.getBodySet().get(nome).getTransformInGround(stato)
        rotazione = np.array([[quadro.R().get(a, b) for b in range(3)] for a in range(3)])
        return rotazione, quadro.p().to_numpy()

    r_c, p_c = nel_terreno(corpo)
    r_r, p_r = nel_terreno(rispetto)
    return r_r.T @ r_c, r_r.T @ (p_c - p_r)


def _spalle(osim, pose2sim: Path, mobl: Path) -> tuple[np.ndarray, dict[str, tuple]]:
    """Lo spostamento del torace di MoBL nel tronco di Pose2Sim, e per lato le pose dei due omeri nella posa
    di riferimento: quello di Pose2Sim nel tronco, quello di MoBL nel suo torace."""
    p2s, s_p = _in_posa(osim, pose2sim, RIPOSO_DI_POSE2SIM, libero=False)
    mob, s_m = _in_posa(osim, mobl, RIPOSO_DI_MOBL, libero=True)
    tronco = p2s.getBodySet().get("torso")
    scarti, pose = [], {}
    for lato in LATI:
        spalla_p = (
            p2s.getJointSet()
            .get(f"acromial_{lato}")
            .getParentFrame()
            .findStationLocationInAnotherFrame(s_p, osim.Vec3(0, 0, 0), tronco)
            .to_numpy()
        )
        omero_m = _posa(mob, s_m, f"humerus_{lato}", "thorax")
        scarti.append(spalla_p - omero_m[1])
        pose[lato] = (_posa(p2s, s_p, f"humerus_{lato}", "torso"), omero_m)
    spostamento = np.mean(scarti, axis=0)
    spostamento[2] = 0.0  # le due spalle sono simmetriche: niente di lato
    return spostamento, pose


# --------------------------------------------------------------------------- l'unione


def _unisci(pose2sim: Path, mobl: Path, spostamento: np.ndarray, pose: dict) -> ET.ElementTree:
    albero = ET.parse(pose2sim)
    modello = albero.getroot().find("Model")
    modello.set("name", NOME_DEL_MODELLO)
    modello_m = ET.parse(mobl).getroot().find("Model")
    corpi, giunti = _oggetti(modello, "BodySet"), _oggetti(modello, "JointSet")
    vincoli, forze = _oggetti(modello, "ConstraintSet"), _oggetti(modello, "ForceSet")

    # Via le braccia di Pose2Sim; il gran dorsale resta, con l'attacco sull'omero nuovo.
    for corpo in [c for c in corpi if c.get("name") in VECCHIE]:
        corpi.remove(corpo)
    for giunto in [g for g in giunti if _tocca(g, VECCHIE)]:
        giunti.remove(giunto)
    for vincolo in [v for v in vincoli if _tocca(v, VECCHIE)]:
        vincoli.remove(vincolo)
    for forza in [f for f in forze if _tocca(f, VECCHIE)]:
        if not forza.get("name", "").startswith("LD_"):
            forze.remove(forza)
            continue
        for punto in forza.iter():
            sotto = (punto.findtext("socket_parent_frame") or "").strip()
            if not sotto.startswith("/bodyset/humerus_"):
                continue
            if punto.tag != "PathPoint":
                raise ErroreInstallazione(
                    f"{forza.get('name')}: un punto {punto.tag} sull'omero, non previsto"
                )
            lato = sotto.rsplit("_", 1)[1]
            (r_p, o_p), (r_m, o_m) = pose[lato]
            nel_tronco = r_p @ _vettore(punto.findtext("location")) + o_p
            _scrivi_vettore(punto.find("location"), r_m.T @ (nel_tronco - (o_m + spostamento)))
    marker = modello.find("MarkerSet/objects")
    for segno in [m for m in (marker if marker is not None else []) if _tocca(m, VECCHIE)]:
        marker.remove(segno)

    # Dentro le braccia di MoBL-ARMS.
    tronco = next(c for c in corpi if c.get("name") == "torso")
    for corpo in _oggetti(modello_m, "BodySet"):
        if corpo.get("name") != "thorax":
            corpi.append(copy.deepcopy(corpo))
            continue
        for oggetto in corpo.findall("WrapObjectSet/objects/*"):
            nuovo = copy.deepcopy(oggetto)
            _scrivi_vettore(nuovo.find("translation"), _vettore(nuovo.findtext("translation")) + spostamento)
            tronco.find("WrapObjectSet/objects").append(nuovo)
    for giunto in _oggetti(modello_m, "JointSet"):
        if giunto.get("name") == "groundthorax":
            continue
        nuovo = copy.deepcopy(giunto)
        for quadro in nuovo.iter("PhysicalOffsetFrame"):
            if (quadro.findtext("socket_parent") or "").strip() == "/bodyset/thorax":
                quadro.find("socket_parent").text = "/bodyset/torso"
                _scrivi_vettore(
                    quadro.find("translation"), _vettore(quadro.findtext("translation")) + spostamento
                )
        for coordinata in nuovo.iter("Coordinate"):
            radice = coordinata.get("name").rpartition("_")[0]
            if radice in FERME:
                coordinata.find("default_value").text = repr(FERME[radice])
                coordinata.find("locked").text = "true"
            elif radice in RIPOSO_DI_MOBL:
                coordinata.find("default_value").text = repr(RIPOSO_DI_MOBL[radice])
        giunti.append(nuovo)
    for vincolo in _oggetti(modello_m, "ConstraintSet"):
        vincoli.append(copy.deepcopy(vincolo))
    for forza in _oggetti(modello_m, "ForceSet"):
        nome = forza.get("name", "")
        if not forza.tag.endswith("Muscle") or nome.rpartition("_")[0] in GRAN_DORSALE_DI_MOBL:
            continue
        nuovo = copy.deepcopy(forza)
        for punto in nuovo.iter():
            if (punto.findtext("socket_parent_frame") or "").strip() != "/bodyset/thorax":
                continue
            punto.find("socket_parent_frame").text = "/bodyset/torso"
            if punto.tag == "MovingPathPoint":  # il posto è una funzione dell'angolo: si sposta la funzione
                for asse, delta in zip(("x_location", "y_location", "z_location"), spostamento, strict=True):
                    _sposta_funzione(punto.find(asse)[0], float(delta))
            else:
                _scrivi_vettore(punto.find("location"), _vettore(punto.findtext("location")) + spostamento)
        forze.append(nuovo)

    # La forma del tronco senza scapole e clavicole.
    for forma in tronco.iter("Mesh"):
        if (forma.findtext("mesh_file") or "").strip() == FORMA_DEL_TRONCO:
            forma.find("mesh_file").text = FORMA_NUOVA_DEL_TRONCO
    return albero


def _centro_dell_articolazione(modello_m: ET.Element, giunto: str) -> np.ndarray:
    trovato = next(g for g in _oggetti(modello_m, "JointSet") if g.get("name") == giunto)
    padre = (trovato.findtext("socket_parent_frame") or "").strip()
    quadro = next(q for q in trovato.iter("PhysicalOffsetFrame") if q.get("name") == padre)
    return _vettore(quadro.findtext("translation"))


def _marker(file: Path, mobl: Path) -> ET.ElementTree:
    """I marker di Pose2Sim, con gomito e polso nel centro delle articolazioni di MoBL-ARMS."""
    modello_m = ET.parse(mobl).getroot().find("Model")
    albero = ET.parse(file)
    for segno in albero.getroot().iter("Marker"):
        nome = segno.get("name", "")
        lato = "r" if nome.startswith("R") else "l"
        if nome[1:] == "Elbow":
            _scrivi_vettore(segno.find("location"), _centro_dell_articolazione(modello_m, f"elbow_{lato}"))
        elif nome[1:] == "Wrist":
            _scrivi_vettore(
                segno.find("location"), _centro_dell_articolazione(modello_m, f"radiocarpal_{lato}")
            )
    return albero


def _scala(file: Path) -> ET.ElementTree:
    """La scala di Pose2Sim: il cinto della spalla va con il tronco, il carpo con l'avambraccio."""
    albero = ET.parse(file)
    aggiunte = {
        "torso": [f"{corpo}_{lato}" for corpo in CINTO for lato in LATI],
        "forearm": [f"proximal_row_{lato}" for lato in LATI],
    }
    for misura in albero.getroot().iter("Measurement"):
        insieme = misura.find("BodyScaleSet/objects")
        for corpo in aggiunte.get(misura.get("name"), []):
            nuovo = copy.deepcopy(insieme[0])
            nuovo.set("name", corpo)
            insieme.append(nuovo)
    return albero


# --------------------------------------------------------------------------- le forme


def tronco_senza_cinto(triangoli: np.ndarray) -> tuple[np.ndarray, int]:
    """La forma del tronco di Pose2Sim senza scapole e clavicole: i pezzi grandi (almeno 400 triangoli)
    fuori dal centro (più di 4 cm di lato). Restituisce i triangoli rimasti e quanti pezzi ha tolto."""
    vertici, indici = np.unique(np.round(triangoli.reshape(-1, 3), 6), axis=0, return_inverse=True)
    facce = indici.reshape(-1, 3)
    padre = np.arange(len(vertici))

    def radice(a: int) -> int:
        while padre[a] != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a

    for a, b, c in facce:
        for x, y in ((a, b), (b, c)):
            rx, ry = radice(x), radice(y)
            if rx != ry:
                padre[rx] = ry
    pezzo = np.array([radice(int(f[0])) for f in facce])
    via = []
    for quale in np.unique(pezzo):
        dentro = pezzo == quale
        centro = vertici[facce[dentro].reshape(-1)].mean(axis=0)
        if dentro.sum() >= 400 and abs(centro[2]) > 0.04:
            via.append(quale)
    return triangoli[~np.isin(pezzo, via)], len(via)


def _forme(geometria_p: Path, geometria_m: Path, usate: set[str], uscita: Path) -> int:
    """Le forme dei due modelli in una cartella: tutte quelle di Pose2Sim, quelle di MoBL che il modello usa
    con il loro gemello `.stl`, e il tronco senza cinto. Restituisce quante ossa di MoBL ha scritto."""
    uscita.mkdir(parents=True, exist_ok=True)
    for file in geometria_p.iterdir():
        if file.is_file():
            shutil.copy2(file, uscita / file.name)
    scritte = 0
    for nome in sorted(usate):
        origine = geometria_m / nome
        if not origine.is_file():
            continue
        if (uscita / nome).exists():
            raise ErroreInstallazione(f"la forma {nome} c'è in tutti e due i modelli")
        shutil.copy2(origine, uscita / nome)
        try:
            triangoli = leggi_vtp(origine)
        except ValueError:
            continue
        scrivi_stl(uscita / Path(nome).with_suffix(".stl").name, triangoli)
        scritte += 1
    tronco, tolti = tronco_senza_cinto(leggi_forma(geometria_p / Path(FORMA_DEL_TRONCO).with_suffix(".stl")))
    if tolti != PEZZI_DEL_CINTO:
        raise ErroreInstallazione(f"nella forma del tronco trovo {tolti} pezzi del cinto invece di 4")
    scrivi_vtp(uscita / FORMA_NUOVA_DEL_TRONCO, tronco)
    scrivi_stl(uscita / Path(FORMA_NUOVA_DEL_TRONCO).with_suffix(".stl").name, tronco)
    return scritte


# --------------------------------------------------------------------------- il controllo


def _controlla(osim, unito: Path, pose2sim: Path, marker: Path) -> dict[str, int]:
    """Il modello unito si carica, le teste degli omeri stanno dove Pose2Sim ha le spalle e i fasci del gran
    dorsale si attaccano nello stesso punto del tronco di prima. Restituisce quanti corpi, coordinate e
    muscoli ha."""
    nuovo, s_n = _in_posa(osim, unito, RIPOSO_DI_MOBL, libero=False)
    nuovo.set_MarkerSet(osim.MarkerSet(str(marker)))
    s_n = nuovo.initSystem()
    for radice, valore in RIPOSO_DI_MOBL.items():
        for lato in LATI:
            nuovo.getCoordinateSet().get(f"{radice}_{lato}").setValue(s_n, valore, False)
    nuovo.assemble(s_n)
    nuovo.realizePosition(s_n)
    vecchio, s_v = _in_posa(osim, pose2sim, RIPOSO_DI_POSE2SIM, libero=False)
    tronco_n, tronco_v = nuovo.getBodySet().get("torso"), vecchio.getBodySet().get("torso")
    for lato in LATI:
        testa = _posa(nuovo, s_n, f"humerus_{lato}", "torso")[1]
        spalla = (
            vecchio.getJointSet()
            .get(f"acromial_{lato}")
            .getParentFrame()
            .findStationLocationInAnotherFrame(s_v, osim.Vec3(0, 0, 0), tronco_v)
            .to_numpy()
        )
        if np.linalg.norm(testa - spalla) > TOLLERANZA_M:
            raise ErroreInstallazione(f"la spalla {lato} non è al suo posto")
    muscoli_n, muscoli_v = nuovo.getMuscles(), vecchio.getMuscles()
    for i in range(muscoli_v.getSize()):
        nome = muscoli_v.get(i).getName()
        if not nome.startswith("LD_"):
            continue
        ultimo_v = muscoli_v.get(i).getGeometryPath().getPathPointSet()
        ultimo_n = muscoli_n.get(nome).getGeometryPath().getPathPointSet()
        punto_v, punto_n = ultimo_v.get(ultimo_v.getSize() - 1), ultimo_n.get(ultimo_n.getSize() - 1)
        dove_v = tronco_v.findStationLocationInGround(s_v, osim.Vec3(0, 0, 0))
        prima = punto_v.getLocationInGround(s_v).to_numpy() - dove_v.to_numpy()
        dopo = (
            punto_n.getLocationInGround(s_n).to_numpy()
            - tronco_n.findStationLocationInGround(s_n, osim.Vec3(0, 0, 0)).to_numpy()
        )
        if np.linalg.norm(prima - dopo) > TOLLERANZA_M:
            raise ErroreInstallazione(f"il fascio {nome} del gran dorsale non si attacca dove prima")
    return {
        "corpi": nuovo.getBodySet().getSize(),
        "coordinate": nuovo.getCoordinateSet().getSize(),
        "muscoli": nuovo.getMuscles().getSize(),
    }


# --------------------------------------------------------------------------- tutto insieme


def costruisci(cartella: Path | None = None) -> Path:
    """Costruisce il modello completo dai file già sul PC: quelli di Pose2Sim e le braccia estratte.

    Mentre lavora i numeri si leggono con il punto: se il processo ha i numeri all'italiana (come fa Qt
    quando parte), OpenSim leggerebbe «0.035» come 0. Alla fine si torna come prima."""
    prima = locale.setlocale(locale.LC_NUMERIC)
    locale.setlocale(locale.LC_NUMERIC, "C")
    try:
        return _costruisci(cartella)
    finally:
        locale.setlocale(locale.LC_NUMERIC, prima)


def _costruisci(cartella: Path | None) -> Path:
    import opensim as osim  # solo qui: chi legge il resto del pacchetto non ne ha bisogno

    osim.Logger.setLevelString("error")
    if not modello_installato(cartella):
        raise ErroreInstallazione("mancano i file del modello di Pose2Sim: prima vanno scaricati")
    if not braccia_estratte(cartella):
        raise ErroreInstallazione("manca il file delle braccia (MoBL-ARMS)")
    pose2sim, braccia = cartella_modello(cartella), cartella_braccia(cartella)
    destinazione = cartella_completo(cartella)
    provvisoria = destinazione.with_name(destinazione.name + ".parte")
    shutil.rmtree(provvisoria, ignore_errors=True)
    provvisoria.mkdir(parents=True)
    try:
        # Su Windows la cartella di lavoro può non cancellarsi subito (l'antivirus guarda i file appena
        # scritti): non è un motivo per buttare il modello appena costruito.
        with tempfile.TemporaryDirectory(prefix="tva-completo-", ignore_cleanup_errors=True) as lavoro:
            avanzamento(0.05, "riscrivo MoBL-ARMS per OpenSim 4")
            mobl = Path(lavoro) / "mobl_4.osim"
            vecchio = osim.Model(str(braccia / MODELLO_DELLE_BRACCIA))
            vecchio.initSystem()
            vecchio.printToXML(str(mobl))
            avanzamento(0.25, "attacco le braccia al tronco")
            spostamento, pose = _spalle(osim, pose2sim / MODELLO, mobl)
            _unisci(pose2sim / MODELLO, mobl, spostamento, pose).write(
                provvisoria / MODELLO_COMPLETO, encoding="UTF-8", xml_declaration=True
            )
            _marker(pose2sim / MARKER_DEL_MODELLO, mobl).write(
                provvisoria / MARKER_DEL_MODELLO, encoding="UTF-8", xml_declaration=True
            )
            _scala(pose2sim / SCALA).write(provvisoria / SCALA, encoding="UTF-8", xml_declaration=True)
            shutil.copy2(pose2sim / CINEMATICA, provvisoria / CINEMATICA)
            avanzamento(0.45, "preparo le forme delle ossa")
            usate = {
                (forma.findtext("mesh_file") or "").strip()
                for corpo in _oggetti(ET.parse(mobl).getroot().find("Model"), "BodySet")
                if corpo.get("name") != "thorax"
                for forma in corpo.iter("Mesh")
            }
            ossa = _forme(pose2sim / OSSA, braccia / OSSA, usate, provvisoria / OSSA)
            avanzamento(0.8, "controllo il modello completo")
            conti = _controlla(
                osim, provvisoria / MODELLO_COMPLETO, pose2sim / MODELLO, provvisoria / MARKER_DEL_MODELLO
            )
        (provvisoria / INFORMAZIONI).write_text(
            json.dumps(
                {
                    "versione": VERSIONE,
                    "modello": NOME_DEL_MODELLO,
                    "quando": datetime.now().isoformat(timespec="seconds"),
                    "opensim": osim.GetVersion(),
                    "fonti": {"pose2sim": ARCHIVIO.sha256, "mobl_arms": BIMANUALE.sha256},
                    "spostamento_del_torace_m": [round(float(v), 6) for v in spostamento],
                    "ossa_delle_braccia": ossa,
                    **conti,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        metti_al_suo_posto(provvisoria, destinazione)
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)
    avanzamento(1.0, "fatto")
    return destinazione


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    if len(argomenti) not in (1, 2):
        print("uso: python -m tva_modello.completo <cartella opensim> [file di MoBL-ARMS]")
        return 2
    cartella = Path(argomenti[0])
    try:
        if len(argomenti) == 2:
            avanzamento(0.0, "controllo e apro il file delle braccia")
            estrai_braccia(Path(argomenti[1]), cartella)
        costruisci(cartella)
    except (ErroreInstallazione, OSError, RuntimeError, ImportError, ValueError) as errore:
        print(f"ERRORE {errore}", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
