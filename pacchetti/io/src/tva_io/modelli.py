"""I modelli già addestrati che riconoscono i punti del corpo: dove stanno e come arrivano sul PC.

Sono due file ONNX di OpenMMLab (https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose):
RTMPose trova i 26 punti, YOLOX trova l'atleta nel fotogramma. Di RTMPose ci sono più reti: quella di partenza
(m, immagine ridotta a 256×192) e tre che guardano l'atleta più da vicino (m, l, x a 384×288), più lente,
da provare con la pagella della rete prima di usarle. Non fanno parte del programma: stanno
nella cartella dati dell'utente (su Linux ~/.local/share/tva/modelli), una cartella per modello con
dentro `end2end.onnx`, e si scaricano una volta sola dal sito di OpenMMLab, dopo una conferma.

Di ogni archivio scaricato si controlla l'impronta SHA-256 prima di aprirlo, e se ne estrae solo il
modello, scritto con il nostro nome: quello che c'è d'altro nell'archivio non tocca il disco. Le
impronte sono quelle degli archivi scaricati il 12 novembre 2026: OpenMMLab non ne pubblica.

Il codice di RTMPose e YOLOX è Apache 2.0. I pesi sono addestrati su raccolte di immagini che hanno
ognuna la sua licenza: per un uso commerciale va verificato. Le impronte delle tre reti a 384×288 sono
degli archivi scaricati il 3 dicembre 2026.
"""

from __future__ import annotations

import hashlib
import re
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import platformdirs

from tva_io.scrittura import sostituisci

ORIGINE = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk"
NOME_DEL_MODELLO = "end2end.onnx"
BLOCCO = 1 << 20


@dataclass(frozen=True)
class ModelloDaScaricare:
    nome: str
    a_cosa_serve: str
    byte: int
    """Quanto pesa l'archivio da scaricare."""
    sha256: str
    """L'impronta dell'archivio."""
    byte_modello: int
    sha256_modello: str
    """Peso e impronta del file `end2end.onnx` che contiene."""

    @property
    def indirizzo(self) -> str:
        return f"{ORIGINE}/{self.nome}.zip"


MODELLO_PUNTI = ModelloDaScaricare(
    "rtmpose-m_simcc-body7_pt-body7-halpe26_700e-256x192-4d3e73dd_20230605",
    "trova i 26 punti del corpo",
    52_089_522,
    "55b81170e236040b59fc792ad0a8315301ac4c079a3bdb1095d838aad3088d18",
    55_685_444,
    "26f3a19e61304a600dfb82d1001d41d24343b89fc70a33ffc84657e0b0bf2ecf",
)
MODELLO_PUNTI_M384 = ModelloDaScaricare(
    "rtmpose-m_simcc-body7_pt-body7-halpe26_700e-384x288-89e6428b_20230605",
    "trova i 26 punti del corpo, guardando l'atleta più da vicino",
    52_570_979,
    "cfc24220053eae5a654319661bd04acd62d9e4ab960673e0c955f45c40bfaadd",
    56_205_645,
    "f04d739dcebb43cce86e589ca65f0934959bf42b787b89f4abaa7111baf38a70",
)
MODELLO_PUNTI_L384 = ModelloDaScaricare(
    "rtmpose-l_simcc-body7_pt-body7-halpe26_700e-384x288-734182ce_20230605",
    "trova i 26 punti del corpo: rete più grande, più da vicino",
    105_440_684,
    "03a66ae0aba2130723f96ab30542226e2a48782bd121ff1d8948bd50252e14c2",
    112_923_563,
    "8c55b463b44072d68c890e495f670163ced979c4049ed2c599a7f0077670879c",
)
MODELLO_PUNTI_X384 = ModelloDaScaricare(
    "rtmpose-x_simcc-body7_pt-body7-halpe26_700e-384x288-7fb6e239_20230606",
    "trova i 26 punti del corpo: la rete più grande, più da vicino",
    186_431_237,
    "0c33d9ba030e7011686e6a7f48fd85df383378216f2f5765ae389c1828685e68",
    199_918_283,
    "21bdaefd1a9b7934160987e754d8eca191bc44cccbfa3ba2ef71142c6dd05a9a",
)
RETI_DEI_PUNTI = (MODELLO_PUNTI, MODELLO_PUNTI_M384, MODELLO_PUNTI_L384, MODELLO_PUNTI_X384)
"""Le reti che trovano i punti, dalla più leggera: la prima è quella di partenza."""
MODELLO_PERSONE = ModelloDaScaricare(
    "yolox_tiny_8xb8-300e_humanart-6f3252f9",
    "trova l'atleta nel fotogramma",
    18_887_737,
    "36e09ca555916253fa1b5d51bec01e48e98e1f0af966c51ce3e844d8c8fc4cfc",
    20_283_006,
    "ceb11c07298f95c50d7c5abeb906d03340c85f23aa79e3e66966e7fb6c307250",
)
MODELLI_DEL_CORPO = (MODELLO_PUNTI, MODELLO_PERSONE)


class ErroreModello(Exception):
    """Il modello non si è potuto scaricare o installare: il messaggio dice perché."""


def cartella_modelli() -> Path:
    return platformdirs.user_data_path("tva", appauthor=False) / "modelli"


def percorso_modello(modello: ModelloDaScaricare, cartella: Path | None = None) -> Path:
    return (cartella or cartella_modelli()) / modello.nome / NOME_DEL_MODELLO


def rete_del_modello(modello: ModelloDaScaricare) -> str:
    """Il nome con cui la rete firma i suoi punti, lo stesso di `tva_vision.StimatorePosa.nome`: «rtmpose-m»
    per quella di partenza, con la misura dell'immagine per le altre («rtmpose-l 384×288»)."""
    base = modello.nome.split("_")[0]
    misura = re.search(r"-(\d+)x(\d+)-", modello.nome)
    if misura is None or misura.groups() == ("256", "192"):
        return base
    return f"{base} {misura.group(1)}×{misura.group(2)}"


def modello_della_rete(rete: str) -> ModelloDaScaricare | None:
    """Dal nome della rete («rtmpose-l 384×288») al modello da scaricare; None se non è fra le nostre."""
    return next((m for m in RETI_DEI_PUNTI if rete_del_modello(m) == rete), None)


def installato(modello: ModelloDaScaricare, cartella: Path | None = None) -> bool:
    """Il modello è sul PC, intero (conta il peso del file: uno rimasto a metà non vale)."""
    percorso = percorso_modello(modello, cartella)
    return percorso.is_file() and percorso.stat().st_size == modello.byte_modello


def modelli_mancanti(
    cartella: Path | None = None, modelli: tuple[ModelloDaScaricare, ...] = MODELLI_DEL_CORPO
) -> list[ModelloDaScaricare]:
    """I modelli (per default quelli di partenza del corpo) non ancora installati, o rimasti a metà."""
    mancanti = []
    for modello in modelli:
        if not installato(modello, cartella):
            mancanti.append(modello)
    return mancanti


def _impronta(percorso: Path) -> str:
    conto = hashlib.sha256()
    with open(percorso, "rb") as file:
        while blocco := file.read(BLOCCO):
            conto.update(blocco)
    return conto.hexdigest()


def installa_archivio(modello: ModelloDaScaricare, archivio: Path, cartella: Path | None = None) -> Path:
    """Dall'archivio scaricato al modello pronto all'uso. L'archivio non si apre se l'impronta non è
    quella attesa; il modello si scrive accanto con un nome provvisorio e prende il suo solo alla fine."""
    if _impronta(archivio) != modello.sha256:
        raise ErroreModello(f"l'archivio di «{modello.nome}» non è quello atteso: non lo apro")
    destinazione = percorso_modello(modello, cartella)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = destinazione.with_suffix(".parte")
    try:
        with zipfile.ZipFile(archivio) as zip_:
            dentro = [n for n in zip_.namelist() if n.rsplit("/", 1)[-1] == NOME_DEL_MODELLO]
            if len(dentro) != 1:
                raise ErroreModello(f"nell'archivio di «{modello.nome}» non trovo il modello")
            with zip_.open(dentro[0]) as origine, open(provvisorio, "wb") as file:
                while blocco := origine.read(BLOCCO):
                    file.write(blocco)
        if _impronta(provvisorio) != modello.sha256_modello:
            raise ErroreModello(f"il modello «{modello.nome}» non è quello atteso")
        sostituisci(provvisorio, destinazione)
    except zipfile.BadZipFile as errore:
        raise ErroreModello(f"l'archivio di «{modello.nome}» è rovinato") from errore
    finally:
        provvisorio.unlink(missing_ok=True)
    return destinazione


def scarica_modello(
    modello: ModelloDaScaricare,
    cartella: Path | None = None,
    avanzamento: Callable[[int, int], None] | None = None,
    annulla: Callable[[], bool] | None = None,
) -> Path | None:
    """Scarica l'archivio dal sito di OpenMMLab e installa il modello. `avanzamento`: byte arrivati e
    byte in tutto. None se è stato fermato."""
    destinazione = percorso_modello(modello, cartella)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    archivio = destinazione.with_suffix(".zip.parte")
    try:
        with urllib.request.urlopen(modello.indirizzo, timeout=30) as risposta, open(archivio, "wb") as file:
            arrivati = 0
            while blocco := risposta.read(BLOCCO):
                if annulla is not None and annulla():
                    return None
                file.write(blocco)
                arrivati += len(blocco)
                if avanzamento is not None:
                    avanzamento(arrivati, modello.byte)
        return installa_archivio(modello, archivio, cartella)
    except OSError as errore:  # rete assente, sito che non risponde, disco pieno
        raise ErroreModello(f"non riesco a scaricare «{modello.nome}»: {errore}") from errore
    finally:
        archivio.unlink(missing_ok=True)
