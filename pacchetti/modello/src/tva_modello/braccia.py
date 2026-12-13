"""Le braccia con i muscoli: il file di MoBL-ARMS che il coach scarica da SimTK e indica a Tekna Lab.

MoBL-ARMS (Saul e altri 2015, McFarland e altri 2019; https://simtk.org/projects/upexdyn) è il modello del
braccio per OpenSim: clavicola e scapola che seguono il braccio, gomito, avambraccio e mano, 50 muscoli per
lato. Su SimTK si scarica solo con un account, e la licenza («Creative Commons ANC Use Agreement») va
verificata prima di distribuire Tekna Lab con questi file: qui non si distribuiscono, si usano sul PC di
chi li ha scaricati. Il modello completo lo costruisce poi `tva_modello.completo`.

Vanno bene due file: il pacchetto intero dell'ultima versione o il solo modello con le due braccia, che sta
dentro il primo. Prima di aprirlo se ne controlla l'impronta; se ne prendono il modello e le forme delle ossa
(`.vtp`), scritti con il loro nome e basta, nella cartella dati dell'utente (su Linux
`~/.local/share/tva/opensim/braccia`). Il resto dell'archivio (articoli, prove, esempi) non tocca il disco.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from tva_modello.dove import cartella_opensim
from tva_modello.installa import BLOCCO, ErroreInstallazione, metti_al_suo_posto

MODELLO_DELLE_BRACCIA = "MoBL_ARMS_bimanual_6_2_21.osim"
DENTRO = "Bimanual Upper Arm Model/"
"""La cartella dell'archivio con le due braccia da cui si prende, e solo da lì."""
OSSA = "Geometry"
_NOME_DI_FORMA = re.compile(r"^[A-Za-z0-9_.\- ]+\.vtp$")


@dataclass(frozen=True)
class FileDelleBraccia:
    nome: str
    byte: int
    sha256: str


PACCHETTO = FileDelleBraccia(
    "MoBL-ARMSDynamicUpperLimb-latest.zip",
    96_715_095,
    "4da0c2a8197808fc899a0bb59537c405f5ccfe5d30d3f286031d7877b87e600a",
)
"""Il pacchetto dell'ultima versione su SimTK (giugno 2021): dentro, i due archivi qui sotto e altri."""
BIMANUALE = FileDelleBraccia(
    "MobL_ARMS_OpenSim3_bimanual_model.zip",
    33_200_436,
    "1735972e97ebe2973ee9dc2ef6e037c20ec744bb6b02cc8ece681ca277f6d55c",
)
"""Il modello con le due braccia, per OpenSim 3 (14 giugno 2021): quello che serve."""


def cartella_braccia(cartella: Path | None = None) -> Path:
    return (cartella or cartella_opensim()) / "braccia"


def braccia_estratte(cartella: Path | None = None) -> bool:
    return (cartella_braccia(cartella) / MODELLO_DELLE_BRACCIA).is_file()


def _impronta(dati: bytes | Path) -> str:
    conto = hashlib.sha256()
    if isinstance(dati, bytes):
        conto.update(dati)
        return conto.hexdigest()
    with open(dati, "rb") as file:
        while blocco := file.read(BLOCCO):
            conto.update(blocco)
    return conto.hexdigest()


def riconosci(archivio: Path) -> FileDelleBraccia:
    """Quale dei due file è, dall'impronta; un errore se non è nessuno dei due."""
    archivio = Path(archivio)
    if not archivio.is_file():
        raise ErroreInstallazione(f"il file «{archivio.name}» non c'è")
    byte = archivio.stat().st_size
    for atteso in (PACCHETTO, BIMANUALE):
        if byte == atteso.byte and _impronta(archivio) == atteso.sha256:
            return atteso
    raise ErroreInstallazione(
        f"«{archivio.name}» non è il file di MoBL-ARMS atteso: serve {PACCHETTO.nome} "
        f"({PACCHETTO.byte / 1e6:.0f} MB) o {BIMANUALE.nome} ({BIMANUALE.byte / 1e6:.0f} MB), da SimTK"
    )


def _bimanuale(archivio: Path, quale: FileDelleBraccia) -> zipfile.ZipFile:
    """L'archivio con le due braccia: il file stesso, o quello che sta dentro il pacchetto."""
    if quale is BIMANUALE:
        return zipfile.ZipFile(archivio)
    with zipfile.ZipFile(archivio) as pacchetto:
        dati = pacchetto.read(BIMANUALE.nome)
    if _impronta(dati) != BIMANUALE.sha256:
        raise ErroreInstallazione("dentro il pacchetto il modello con le due braccia non è quello atteso")
    return zipfile.ZipFile(io.BytesIO(dati))


def _da_estrarre(nomi: list[str]) -> dict[str, Path]:
    """Per ogni voce che serve, dove scriverla: il modello nella cartella, le forme in `Geometry`. Il nome
    viene solo dall'ultima parte, e deve essere un nome semplice."""
    scelti = {}
    for nome in nomi:
        if not nome.startswith(DENTRO) or nome.endswith("/"):
            continue
        parti = nome.removeprefix(DENTRO).split("/")
        if parti == [MODELLO_DELLE_BRACCIA]:
            scelti[nome] = Path(MODELLO_DELLE_BRACCIA)
        elif len(parti) == 2 and parti[0] == OSSA and _NOME_DI_FORMA.match(parti[1]):
            scelti[nome] = Path(OSSA) / parti[1]
    return scelti


def estrai_braccia(archivio: Path, cartella: Path | None = None) -> Path:
    """Dal file scaricato da SimTK al modello delle braccia e alle sue forme, pronti per essere uniti al
    modello di Pose2Sim. Si scrive in una cartella provvisoria, che prende il suo nome alla fine."""
    quale = riconosci(archivio)
    destinazione = cartella_braccia(cartella)
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    provvisoria = destinazione.with_name(destinazione.name + ".parte")
    shutil.rmtree(provvisoria, ignore_errors=True)
    try:
        with _bimanuale(Path(archivio), quale) as zip_:
            scelti = _da_estrarre(zip_.namelist())
            if Path(MODELLO_DELLE_BRACCIA) not in scelti.values():
                raise ErroreInstallazione("nell'archivio non trovo il modello con le due braccia")
            for voce, dove in scelti.items():
                file = provvisoria / dove
                file.parent.mkdir(parents=True, exist_ok=True)
                with zip_.open(voce) as origine, open(file, "wb") as scritto:
                    shutil.copyfileobj(origine, scritto, BLOCCO)
        metti_al_suo_posto(provvisoria, destinazione)
    except (zipfile.BadZipFile, KeyError) as errore:
        raise ErroreInstallazione("l'archivio di MoBL-ARMS è rovinato") from errore
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)
    return destinazione
