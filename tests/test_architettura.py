"""La regola delle dipendenze del §13 della sessione 01, verificata con import-linter."""

import shutil
import subprocess
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]


def test_dipendenze_solo_verso_core():
    comando = shutil.which("lint-imports")
    assert comando, "import-linter non installato"
    esito = subprocess.run([comando], cwd=RADICE, capture_output=True, text=True)
    assert esito.returncode == 0, esito.stdout + esito.stderr
