"""L'avvio di Tekna Lab installato: quello che diventa l'eseguibile. Con `--collaudo <cartella>` controlla
che nel pacchetto ci sia tutto e scrive il risultato in quella cartella (`collaudo.py`)."""

import os
import sys


def ambiente_di_prima() -> None:
    """Su Linux il pacchetto parte con `LD_LIBRARY_PATH` sulle sue librerie. I programmi del computer aperti
    da qui (il gestore dei file, il browser) non devono prenderle: si rimette com'era."""
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        prima = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if prima is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = prima


if __name__ == "__main__":
    ambiente_di_prima()
    if sys.argv[1:2] == ["--collaudo"]:
        from collaudo import collauda

        sys.exit(collauda(sys.argv[2]))
    from tva_app.__main__ import main

    sys.exit(main())
