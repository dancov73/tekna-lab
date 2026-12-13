"""Il motore: adatta all'atleta un modello OpenSim con scheletro e muscoli e gli fa seguire i punti.

È un programma a parte. Tekna Lab lo lancia con un Python che ha OpenSim e aspetta la risposta:

    PYTHONPATH=<cartella che contiene tva_modello> <python con opensim> -m tva_modello.motore \\
        richiesta.npz risposta.npz <cartella OpenSim_Setup di Pose2Sim> [scena.npz]

A parte per due ragioni: i calcoli durano minuti, e un errore dentro OpenSim chiude il programma che lo
usa. Così Tekna Lab non si ferma e non perde il lavoro.

Che cosa fa (le scelte vengono dalla prova del 16/11/2026, `spike/opensim_passo_di_fianco.py`):
1. mette in ordine i punti (`tva_modello.punti`);
2. dà a ogni punto una profondità, che di fianco non si vede: quella che ha nel modello in piedi con le
   braccia lungo il corpo (a riposo il modello le ha aperte a croce, e le braccia verrebbero lunghe);
3. scala i segmenti come Pose2Sim: lunghezza vista (media senza gli estremi) diviso quella del modello;
   coscia e gamba solo con il ginocchio quasi disteso;
4. fa seguire i punti al modello, un fotogramma alla volta, con i pesi di Pose2Sim e tutte le
   articolazioni libere; solo la rotazione dell'omero su se stesso è tenuta vicino a zero con un peso
   piccolo (`ROTAZIONE_DELL_OMERO`);
5. in ogni fotogramma legge angoli, lunghezza di tutti i muscoli e quanto il modello dista dai punti;
6. se gli si chiede anche la scena, in ogni fotogramma legge dove sta ogni osso e per dove passa ogni
   muscolo: serve a disegnare il modello in 3D.

Usa il modello con i muscoli, i marker di Halpe26 e le impostazioni di Pose2Sim (BSD-3-Clause), che non
stanno in questo repository: si indicano con la cartella `OpenSim_Setup`. Se nella cartella c'è il modello
completo (`tva_modello.completo`: quello di Pose2Sim con le braccia di MoBL-ARMS e i loro muscoli), usa lui.
A ogni fotogramma aggiunge alle coordinate l'angolo della spalla nel piano della corsa (`SPALLA`), e alla fine
toglie dalle lunghezze dei muscoli i salti di un fotogramma solo (`SALTO`).

Mentre lavora scrive righe `AVANZAMENTO <da 0 a 1> <che cosa sta facendo>`; se non riesce, una riga
`ERRORE <perché>` ed esce con 2.
"""

from __future__ import annotations

import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import numpy as np

from tva_modello.punti import Preparati, prepara
from tva_modello.scambio import ErroreScambio, Forma, Richiesta, Risposta, Scena

MODELLO = "Model_Pose2Sim_muscles_flex.osim"
MODELLO_COMPLETO = "Model_TeknaLab_completo.osim"
"""Il modello di Pose2Sim con le braccia di MoBL-ARMS e i loro muscoli (`tva_modello.completo`)."""
MODELLI = (MODELLO_COMPLETO, MODELLO)
"""I modelli che il motore sa usare, nell'ordine in cui li cerca nella sua cartella."""
MARKER_DEL_MODELLO = "Markers_Halpe26.xml"
SCALA = "Scaling_Setup_Pose2Sim_Halpe26.xml"
CINEMATICA = "IK_Setup_Pose2Sim_Halpe26.xml"
BRACCIA_GIU = {"arm_add_r": 0.0, "arm_add_l": 0.0}
"""Il modello di Pose2Sim a riposo ha le braccia aperte a croce: la posa di riferimento le ha lungo il corpo.
Quello completo le ha già lungo il corpo."""
ROTAZIONE_DELL_OMERO = {"arm_rot_r": 0.01, "arm_rot_l": 0.01, "shoulder_rot_r": 0.01, "shoulder_rot_l": 0.01}
"""Le coordinate tenute vicino al loro valore di riposo (zero), con il loro peso, oltre a quelle di Pose2Sim:
la rotazione dell'omero, con il nome che ha nel modello di Pose2Sim e in quello completo (vale quella che
c'è).
Di fianco quanto l'omero è ruotato su se stesso non si vede, e con il braccio teso (i «pronti» della
partenza) non cambia quasi niente: il modello ne sceglieva una a caso. Con l'omero girato fra 100 e 150° il
gomito, che si piega in un verso solo, non poteva più seguire il suo punto, e il modello ci restava per
tutta la prova: braccia dritte, gomiti lontani dai punti (prova vera del 21/11/2026; su una partenza
inventata in `tests/test_motore.py`). Il peso è piccolo: quando il gomito è piegato, sono i punti a
decidere."""
SPALLA = "spalla_avanti"
"""L'angolo della spalla che il motore aggiunge alle coordinate (con `_r` e `_l`): di quanto l'omero è avanti
rispetto al tronco, nel piano della corsa; indietro è negativo, zero con il braccio lungo il corpo. Lo stesso
nei due modelli, che descrivono la spalla in modi diversi."""
SALTO = 0.06
SALTO_LUNGO = 5
"""Un muscolo che di colpo si allunga o si accorcia più del 6% della sua lunghezza in piedi, resta lì e
dopo al massimo cinque fotogrammi torna dov'era, è un percorso che ha sbagliato ad avvolgersi su un osso
(nella prova del 26/11/2026 il capo lungo del bicipite: 21 punti per tre fotogrammi, con la spalla al massimo
dell'elevazione): quei fotogrammi prendono la retta fra quello prima e quello dopo (`togli_salti`)."""
GINOCCHIO_DISTESO = np.radians(140)
"""Coscia e gamba si misurano con il ginocchio quasi disteso: piegato, il punto del ginocchio si sposta
rispetto alla tibia."""
PRECISIONE = 1e-5


def avanzamento(quanto: float, cosa: str) -> None:
    print(f"AVANZAMENTO {quanto:.3f} {cosa}", flush=True)


class Motore:
    def __init__(self, setup: Path) -> None:
        import opensim  # solo qui: chi legge il resto del pacchetto non ne ha bisogno

        self.osim = opensim
        self.setup = Path(setup)
        self.file_modello = next((f for f in MODELLI if (self.setup / f).exists()), MODELLO)
        mancano = [
            f
            for f in (self.file_modello, MARKER_DEL_MODELLO, SCALA, CINEMATICA)
            if not (self.setup / f).exists()
        ]
        if mancano:
            raise ErroreScambio(f"in {self.setup} mancano: {', '.join(mancano)}")
        opensim.Logger.setLevelString("error")
        opensim.ModelVisualizer.addDirToGeometrySearchPaths(str(self.setup / "Geometry"))
        self.nomi_delle_coordinate = {
            c.get("name") for c in ET.parse(self.setup / self.file_modello).getroot().iter("Coordinate")
        }
        self.misure = self._misure_di_scala()
        self.pesi, self.coordinate_guidate = self._compiti()

    # ------------------------------------------------------------------- le impostazioni di Pose2Sim

    def _misure_di_scala(self) -> dict[str, tuple[list[tuple[str, str]], list[str]]]:
        """Per segmento: le coppie di marker che ne danno la lunghezza, e i corpi che scala."""
        radice = ET.parse(self.setup / SCALA).getroot()
        misure = {}
        for misura in radice[0].find("ModelScaler").find("MeasurementSet").find("objects"):
            coppie = [
                tuple(c.find("markers").text.split()) for c in misura.find("MarkerPairSet").find("objects")
            ]
            corpi = [c.get("name") for c in misura.find("BodyScaleSet").find("objects")]
            misure[misura.get("name")] = (coppie, corpi)
        return misure

    def _compiti(self) -> tuple[dict[str, float], dict[str, float]]:
        """I pesi dei marker, e le coordinate tenute vicino al loro valore di riposo con il loro peso: quelle
        di Pose2Sim, e la rotazione dell'omero."""
        oggetti = ET.parse(self.setup / CINEMATICA).getroot()[0].find("IKTaskSet").find("objects")
        pesi, coordinate = {}, {}
        for compito in oggetti:
            if compito.find("apply").text.strip() != "true":
                continue
            peso = float(compito.find("weight").text)
            (pesi if compito.tag == "IKMarkerTask" else coordinate)[compito.get("name")] = peso
        guidate = {**coordinate, **ROTAZIONE_DELL_OMERO}
        return pesi, {nome: peso for nome, peso in guidate.items() if nome in self.nomi_delle_coordinate}

    # ------------------------------------------------------------------- il modello

    def generico(self):
        modello = self.osim.Model(str(self.setup / self.file_modello))
        modello.set_MarkerSet(self.osim.MarkerSet(str(self.setup / MARKER_DEL_MODELLO)))
        for nome, valore in BRACCIA_GIU.items():
            if nome in self.nomi_delle_coordinate:
                modello.getCoordinateSet().get(nome).setDefaultValue(valore)
        modello.initSystem()
        return modello

    @staticmethod
    def marker_nel_mondo(modello, stato, nomi: tuple[str, ...]) -> np.ndarray:
        insieme = modello.getMarkerSet()
        return np.array([insieme.get(nome).getLocationInGround(stato).to_numpy() for nome in nomi])

    def in_piedi(self, modello, nomi: tuple[str, ...]) -> np.ndarray:
        """Dove stanno i marker con il modello in piedi, braccia lungo il corpo."""
        stato = modello.initSystem()
        modello.assemble(stato)
        modello.realizePosition(stato)
        return self.marker_nel_mondo(modello, stato, nomi)

    def fattori(self, punti: Preparati, fermo: np.ndarray) -> dict[str, float]:
        """Di quanto scalare ogni segmento, dai punti visti (già con la profondità del modello fermo)."""
        nomi = punti.marker
        fattori = {}
        for segmento, (coppie, _corpi) in self.misure.items():
            rapporti = []
            for a, b in coppie:
                if a not in nomi or b not in nomi:
                    continue
                ia, ib = nomi.index(a), nomi.index(b)
                viste = np.linalg.norm(
                    self._in_3d(punti, fermo)[:, ia] - self._in_3d(punti, fermo)[:, ib], axis=1
                )
                if segmento in ("thigh", "shank"):
                    distesi = _ginocchio_disteso(punti, a[0])
                    viste = viste[distesi] if distesi.sum() >= max(len(viste) // 10, 3) else viste
                rapporti.append(_media_senza_estremi(viste) / np.linalg.norm(fermo[ia] - fermo[ib]))
            fattori[segmento] = float(np.mean(rapporti)) if rapporti else 1.0
        return fattori

    @staticmethod
    def _in_3d(punti: Preparati, fermo: np.ndarray) -> np.ndarray:
        """I punti con la profondità che hanno nel modello fermo: fotogrammi × marker × 3."""
        con_profondita = np.empty((*punti.punti_m.shape[:2], 3))
        con_profondita[:, :, :2] = punti.punti_m
        con_profondita[:, :, 2] = fermo[:, 2]
        return con_profondita

    def scalato(self, fattori: dict[str, float], massa_kg: float):
        modello = self.generico()
        stato = modello.initSystem()
        insieme = self.osim.ScaleSet()
        for segmento, fattore in fattori.items():
            for corpo in self.misure[segmento][1]:
                scala = self.osim.Scale()
                scala.setSegmentName(corpo)
                scala.setScaleFactors(self.osim.Vec3(fattore, fattore, fattore))
                scala.setApply(True)
                insieme.cloneAndAppend(scala)
        modello.scale(stato, insieme, True, massa_kg)
        modello.initSystem()
        return modello

    # ------------------------------------------------------------------- il movimento

    def _tabella(self, punti: Preparati, fermo: np.ndarray, file: Path) -> None:
        """Scrive i punti nel formato che OpenSim legge (.trc), in metri."""
        osim = self.osim
        tabella = osim.TimeSeriesTableVec3()
        tabella.setColumnLabels(list(punti.marker))
        for t, riga in zip(punti.tempi_s, self._in_3d(punti, fermo), strict=True):
            vettore = osim.RowVectorVec3(len(punti.marker), osim.Vec3(0, 0, 0))
            for i, (x, y, z) in enumerate(riga):
                vettore[i] = osim.Vec3(float(x), float(y), float(z))
            tabella.appendRow(float(t), vettore)
        passo = float(np.median(np.diff(punti.tempi_s)))
        tabella.addTableMetaDataString("DataRate", f"{1 / passo:.6f}")
        tabella.addTableMetaDataString("Units", "m")
        osim.TRCFileAdapter().write(tabella, str(file))

    def segui(self, modello, punti: Preparati, fermo: np.ndarray, lavoro: Path) -> dict[str, np.ndarray]:
        """Fa seguire i punti al modello e legge, a ogni fotogramma, coordinate, muscoli ed errore."""
        osim = self.osim
        file = lavoro / "punti.trc"
        self._tabella(punti, fermo, file)
        pesi = osim.SetMarkerWeights()
        for nome in punti.marker:
            pesi.cloneAndAppend(osim.MarkerWeight(nome, self.pesi.get(nome, 1.0)))
        riferimento = osim.MarkersReference(str(file), pesi)
        guide = osim.SimTKArrayCoordinateReference()
        coordinate = modello.getCoordinateSet()
        for nome, peso in self.coordinate_guidate.items():
            guida = osim.CoordinateReference(nome, osim.Constant(coordinate.get(nome).getDefaultValue()))
            guida.setWeight(peso)
            guide.push_back(guida)
        risolutore = osim.InverseKinematicsSolver(modello, riferimento, guide, float("inf"))
        risolutore.setAccuracy(PRECISIONE)

        stato = modello.initSystem()
        nomi_coordinate = [coordinate.get(i).getName() for i in range(coordinate.getSize())]
        muscoli = modello.getMuscles()
        corpi = modello.getBodySet()
        giunti = modello.getJointSet()
        tronco = corpi.get("torso") if corpi.contains("torso") else None
        spalle = [
            (lato, corpi.get(f"humerus_{lato}"), giunti.get(f"elbow_{lato}").getParentFrame())
            for lato in ("r", "l")
            if tronco is not None and corpi.contains(f"humerus_{lato}") and giunti.contains(f"elbow_{lato}")
        ]
        valori, lunghezze, errori = [], [], []
        posizioni, rotazioni, percorsi = [], [], []
        visti = punti.punti_m
        for n, t in enumerate(punti.tempi_s):
            stato.setTime(float(t))
            if n == 0:
                risolutore.assemble(stato)
            else:
                risolutore.track(stato)
            modello.realizePosition(stato)
            riga = [coordinate.get(i).getValue(stato) for i in range(coordinate.getSize())]
            if spalle:  # l'omero nel tronco: avanti, nel piano della corsa
                giro = tronco.getTransformInGround(stato).R()
                nel_tronco = np.array([[giro.get(a, b) for b in range(3)] for a in range(3)]).T
                for _lato, omero, gomito in spalle:
                    verso = nel_tronco @ (
                        gomito.getPositionInGround(stato).to_numpy()
                        - omero.getPositionInGround(stato).to_numpy()
                    )
                    riga.append(float(np.arctan2(verso[0], -verso[1])))
            valori.append(riga)
            lunghezze.append([muscoli.get(i).getLength(stato) for i in range(muscoli.getSize())])
            del_modello = self.marker_nel_mondo(modello, stato, punti.marker)[:, :2]
            errori.append(float(np.sqrt(np.mean(np.sum((del_modello - visti[n]) ** 2, axis=1)))))
            # Per il 3D: dove sta ogni osso e per dove passa ogni muscolo.
            dove = [corpi.get(i).getTransformInGround(stato) for i in range(corpi.getSize())]
            posizioni.append([[t_.p().get(k) for k in range(3)] for t_ in dove])
            rotazioni.append([[[t_.R().get(a, b) for b in range(3)] for a in range(3)] for t_ in dove])
            del_fotogramma = []
            for i in range(muscoli.getSize()):
                percorso = muscoli.get(i).getGeometryPath().getCurrentPath(stato)
                posti = [percorso.get(j).getLocationInGround(stato) for j in range(percorso.getSize())]
                del_fotogramma.append([[posto.get(k) for k in range(3)] for posto in posti])
            percorsi.append(del_fotogramma)
            if n % 10 == 0:
                avanzamento(
                    0.1 + 0.88 * (n + 1) / len(punti.tempi_s), f"fotogramma {n + 1} di {len(punti.tempi_s)}"
                )
        return {
            "coordinate": [*nomi_coordinate, *(f"{SPALLA}_{lato}" for lato, *_ in spalle)],
            "valori": np.array(valori),
            "angoli": np.array(
                [
                    *(
                        coordinate.get(i).getMotionType() == osim.Coordinate.Rotational
                        for i in range(coordinate.getSize())
                    ),
                    *(True for _ in spalle),
                ]
            ),
            "lunghezze": np.array(lunghezze),
            "errori": np.array(errori),
            "posizioni": np.array(posizioni, dtype=np.float32),
            "rotazioni": np.array(rotazioni, dtype=np.float32),
            "percorsi": percorsi,
        }

    def forme(self, modello) -> tuple[Forma, ...]:
        """Le forme delle ossa che il modello porta, ognuna con il suo corpo, la sua scala (il modello
        è già adattato all'atleta) e il suo posto rispetto al corpo."""
        corpi = modello.getBodySet()
        posti = {corpi.get(i).getName(): i for i in range(corpi.getSize())}
        forme = []
        for componente in modello.getComponentsList():
            forma = self.osim.Mesh.safeDownCast(componente)
            if forma is None:
                continue
            quadro = forma.getFrame()
            corpo = posti.get(quadro.findBaseFrame().getName())
            if corpo is None:  # attaccata al terreno, non a un osso
                continue
            rispetto = quadro.findTransformInBaseFrame()
            posto = np.array(
                [[rispetto.R().get(a, b) for b in range(3)] + [rispetto.p().get(a)] for a in range(3)]
            )
            scala = forma.get_scale_factors()
            forme.append(Forma(forma.get_mesh_file(), corpo, tuple(scala.get(k) for k in range(3)), posto))
        return tuple(forme)

    @staticmethod
    def _percorsi(per_fotogramma: list) -> tuple[np.ndarray, np.ndarray]:
        """I percorsi dei muscoli in una tabella sola. Un muscolo può avere più o meno punti da un
        fotogramma all'altro (gira attorno a un osso, o no): prende il numero più grande, e dove ne ha
        meno ripete l'ultimo."""
        quanti = [
            max(len(fotogramma[i]) for fotogramma in per_fotogramma) for i in range(len(per_fotogramma[0]))
        ]
        inizi = np.concatenate([[0], np.cumsum(quanti)]).astype(np.int64)
        tabella = np.zeros((len(per_fotogramma), int(inizi[-1]), 3), dtype=np.float32)
        for n, fotogramma in enumerate(per_fotogramma):
            for i, punti in enumerate(fotogramma):
                punti = punti + [punti[-1]] * (quanti[i] - len(punti))
                tabella[n, inizi[i] : inizi[i + 1]] = punti
        return inizi, tabella

    # ------------------------------------------------------------------- tutto insieme

    def calcola(self, richiesta: Richiesta, lavoro: Path) -> tuple[Risposta, Scena]:
        inizio = time.monotonic()
        avanzamento(0.0, "metto in ordine i punti")
        punti = prepara(richiesta)
        generico = self.generico()
        fermo = self.in_piedi(generico, punti.marker)
        avanzamento(0.03, "adatto il modello all'atleta")
        fattori = self.fattori(punti, fermo)
        modello = self.scalato(fattori, richiesta.massa_kg)
        muscoli = modello.getMuscles()
        nomi_muscoli = tuple(muscoli.get(i).getName() for i in range(muscoli.getSize()))
        stato = modello.initSystem()
        modello.assemble(stato)
        modello.realizePosition(stato)
        in_piedi = np.array([muscoli.get(i).getLength(stato) for i in range(muscoli.getSize())])
        avanzamento(0.1, "faccio seguire i punti al modello")
        seguito = self.segui(modello, punti, fermo, lavoro)
        lunghezze, ripuliti = togli_salti(seguito["lunghezze"], in_piedi)
        for fotogramma, muscolo in ripuliti:  # nel 3D, il percorso del fotogramma prima
            seguito["percorsi"][fotogramma][muscolo] = seguito["percorsi"][fotogramma - 1][muscolo]
        note = punti.note
        if ripuliti:
            quanti = len({muscolo for _f, muscolo in ripuliti})
            note = (
                *note,
                f"lunghezze ripulite in {len(ripuliti)} fotogrammi di {quanti} muscoli: per pochi "
                "fotogrammi il loro percorso sbagliava ad avvolgersi su un osso",
            )
        corpi = modello.getBodySet()
        inizi, percorsi = self._percorsi(seguito["percorsi"])
        scena = Scena(
            fotogrammi=punti.fotogrammi,
            tempi_s=punti.tempi_s,
            corpi=tuple(corpi.get(i).getName() for i in range(corpi.getSize())),
            posizioni=seguito["posizioni"],
            rotazioni=seguito["rotazioni"],
            forme=self.forme(modello),
            muscoli=nomi_muscoli,
            inizi=inizi,
            percorsi=percorsi,
            impronta=richiesta.impronta(),
        )
        avanzamento(1.0, "fatto")
        risposta = Risposta(
            fotogrammi=punti.fotogrammi,
            tempi_s=punti.tempi_s,
            fattori=fattori,
            coordinate=tuple(seguito["coordinate"]),
            valori=seguito["valori"],
            angoli=seguito["angoli"],
            muscoli=nomi_muscoli,
            lunghezze_m=lunghezze,
            in_piedi_m=in_piedi,
            errore_m=seguito["errori"],
            note=note,
            motore=f"OpenSim {self.osim.GetVersion()} · {modello.getName()}",
            impronta=richiesta.impronta(),
            quando=datetime.now().isoformat(timespec="seconds"),
            durata_s=time.monotonic() - inizio,
        )
        return risposta, scena


def togli_salti(lunghezze: np.ndarray, in_piedi: np.ndarray) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Le lunghezze dei muscoli (fotogrammi × muscoli) senza i salti brevi (`SALTO`, `SALTO_LUNGO`): il
    muscolo salta di colpo di più del 6% della lunghezza in piedi, resta quasi fermo (ogni passo dentro è
    meno di un quarto del salto) e in un altro salto, entro cinque fotogrammi, torna dov'era (a meno di un
    quarto del salto). Un movimento vero non ha questa forma: sale e scende per gradi. I fotogrammi del salto
    prendono la retta fra quello prima e quello dopo. Restituisce anche quali (fotogramma, muscolo) ha
    toccato, in ordine."""
    puliti = np.array(lunghezze, dtype=float)
    toccati: list[tuple[int, int]] = []
    soglie = SALTO * np.abs(np.asarray(in_piedi, dtype=float))
    for muscolo in range(puliti.shape[1] if puliti.ndim == 2 else 0):
        serie = puliti[:, muscolo]
        passi = np.diff(serie)
        grandi = np.nonzero(np.abs(passi) > soglie[muscolo])[0]
        fine_dell_ultimo = -1
        for inizio in grandi:
            if inizio <= fine_dell_ultimo:
                continue
            salto = passi[inizio]
            for ritorno in grandi[(grandi > inizio) & (grandi <= inizio + SALTO_LUNGO)]:
                dentro = passi[inizio + 1 : ritorno]
                if (
                    np.sign(passi[ritorno]) != np.sign(salto)
                    and abs(serie[ritorno + 1] - serie[inizio]) <= abs(salto) / 4
                    and (not len(dentro) or np.abs(dentro).max() <= abs(salto) / 4)
                ):
                    quanti = ritorno - inizio
                    serie[inizio + 1 : ritorno + 1] = np.linspace(
                        serie[inizio], serie[ritorno + 1], quanti + 2
                    )[1:-1]
                    toccati += [(int(f), muscolo) for f in range(inizio + 1, ritorno + 1)]
                    fine_dell_ultimo = ritorno
                    break
    return puliti, toccati


def _media_senza_estremi(valori: np.ndarray, togli: float = 0.5) -> float:
    ordinati = np.sort(valori)
    fuori = int(len(ordinati) * togli / 2)
    return float(np.mean(ordinati[fuori : len(ordinati) - fuori]))


def _ginocchio_disteso(punti: Preparati, lato: str) -> np.ndarray:
    """I fotogrammi in cui il ginocchio di quel lato (L o R) è quasi disteso, dai punti visti di fianco."""
    anca, ginocchio, caviglia = (
        punti.punti_m[:, punti.marker.index(f"{lato}{n}")] for n in ("Hip", "Knee", "Ankle")
    )
    a, b = anca - ginocchio, caviglia - ginocchio
    coseno = np.sum(a * b, axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
    return np.arccos(np.clip(coseno, -1, 1)) >= GINOCCHIO_DISTESO


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    if len(argomenti) not in (3, 4):
        print("uso: python -m tva_modello.motore richiesta.npz risposta.npz <OpenSim_Setup> [scena.npz]")
        return 2
    richiesta, risposta, setup = (Path(a) for a in argomenti[:3])
    try:
        # Su Windows la cartella di lavoro può non cancellarsi subito (l'antivirus guarda i file appena
        # scritti): non è un motivo per buttare un calcolo finito.
        with tempfile.TemporaryDirectory(prefix="tva-modello-", ignore_cleanup_errors=True) as lavoro:
            calcolata, scena = Motore(setup).calcola(Richiesta.leggi(richiesta), Path(lavoro))
            if len(argomenti) == 4:
                scena.scrivi(Path(argomenti[3]))
            calcolata.scrivi(risposta)  # per ultima: quando c'è, c'è tutto
    except (ErroreScambio, OSError, RuntimeError, ImportError) as errore:
        print(f"ERRORE {errore}", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
