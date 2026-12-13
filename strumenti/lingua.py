"""Le frasi del programma e le loro traduzioni.

    uv run python strumenti/lingua.py mancano                le frasi del codice senza traduzione
    uv run python strumenti/lingua.py registro <file>        i testi visti nelle prove e senza traduzione
    uv run python strumenti/lingua.py aggiungi <file.json>   aggiunge delle traduzioni, in ordine

Le frasi si leggono dal codice senza eseguirlo. Dove c'è un dato la frase ha un posto numerato: f"Scena
«{nome}»" è «Scena «{0}»». Non tutte arrivano a schermo: quelle che non ci arrivano (nomi di chiavi, parole di
altri programmi) stanno in `risorse/lingue/non-a-schermo.json`.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
PACCHETTI = ("core", "io", "vision", "acquisizione", "modello", "app")
LINGUE = RADICE / "pacchetti/app/src/tva_app/risorse/lingue"
TRADUZIONI = LINGUE / "en.json"
NON_A_SCHERMO = LINGUE / "non-a-schermo.json"

_NON_TESTI = {
    "setObjectName", "setStyleSheet", "setProperty", "property", "get", "pop", "setdefault", "startswith",
    "endswith", "removeprefix", "removesuffix", "split", "rsplit", "partition", "rpartition", "strip",
    "lstrip", "rstrip", "replace", "index", "find", "rfind", "encode", "decode", "getattr", "hasattr",
    "setattr", "open", "glob", "rglob", "with_suffix", "with_name", "with_stem", "compile", "sub",
    "search", "match", "fullmatch", "findall", "strftime", "strptime", "fromisoformat", "count",
    "fromtimestamp", "astype", "dtype", "import_module", "environ", "getenv", "QColor", "icona",
    "TypeVar", "contains", "beginGroup", "QUrl", "QKeySequence", "print", "field", "joinpath", "Path",
    "files", "normalize", "addResource", "wheel", "execute",
}  # fmt: skip
"""Le funzioni che prendono nomi, chiavi e percorsi: i loro testi non si traducono."""
_STILE = re.compile(
    r"(background|border|color|padding|margin|font-\w+)\s*:|^#[0-9A-Fa-f]{3,8}$|^<(path|rect|circle|ellipse)\b"
)
_PAROLA = re.compile(r"[^\W\d_]{2,}")
_PAROLA_E_DATO = re.compile(r"[^\W\d_]{3,} \{\d|\d\} [^\W\d_]{3,}")
"""Una parola e un dato, con uno spazio in mezzo: «angolo {0}», «{0} appoggi» (frase anche in minuscolo)."""


def frasi_del_codice() -> dict[str, list[str]]:
    """Le frasi che possono arrivare a schermo, e dove stanno («pacchetto/file.py:riga»)."""
    frasi: dict[str, list[str]] = {}
    for pacchetto in PACCHETTI:
        for file in sorted((RADICE / "pacchetti" / pacchetto / "src").rglob("*.py")):
            # lingua.py: sono i modelli che riconoscono le frasi, non frasi. versione.py: nome e numero.
            if file.name in ("lingua.py", "versione.py"):
                continue
            raccolta = _Raccolta()
            raccolta.visit(ast.parse(file.read_text(encoding="utf-8")))
            for frase, riga in raccolta.trovate:
                frasi.setdefault(frase, []).append(f"{pacchetto}/{file.name}:{riga}")
    return frasi


def e_una_frase(testo: str) -> bool:
    """Da tradurre di sicuro, o quasi: più parole, o una parola scritta come in una finestra. Le parole sole
    in minuscolo sono spesso chiavi: si aggiungono quando il registro delle prove le vede a schermo."""
    nudo = re.sub(r"\{\d+\}|<[^<>]+>", "", testo).strip()
    if not _PAROLA.search(nudo) or _STILE.search(nudo) or testo.startswith(("http", "--", "/", "qt")):
        return False
    if re.fullmatch(r"[\w./\-*\\:#@=+]+", nudo) and not nudo[0].isupper() and not nudo.endswith((".", ":")):
        return False
    return not (nudo.isupper() and "_" in nudo)


class _Raccolta(ast.NodeVisitor):
    def __init__(self) -> None:
        self.trovate: list[tuple[str, int]] = []

    def _prendi(self, testo: str, riga: int) -> None:
        if e_una_frase(testo):
            self.trovate.append((testo, riga))

    def visit_Constant(self, nodo: ast.Constant) -> None:
        if isinstance(nodo.value, str):
            self._prendi(nodo.value.replace("{", "{{").replace("}", "}}"), nodo.lineno)

    def visit_JoinedStr(self, nodo: ast.JoinedStr) -> None:
        modello = modello_di(nodo)
        self._prendi(modello, nodo.lineno)
        if not e_una_frase(modello) and _PAROLA_E_DATO.search(modello) and not _STILE.search(modello):
            self.trovate.append((modello, nodo.lineno))
        for pezzo in nodo.values:
            if isinstance(pezzo, ast.FormattedValue):
                self.visit(pezzo.value)

    def visit_Call(self, nodo: ast.Call) -> None:
        nome = getattr(nodo.func, "attr", getattr(nodo.func, "id", ""))
        if isinstance(nodo.func, ast.Attribute):
            self.visit(nodo.func.value)
        if nome not in _NON_TESTI:
            for argomento in (*nodo.args, *(k.value for k in nodo.keywords)):
                self.visit(argomento)
        else:
            for argomento in nodo.args[1:]:
                if not isinstance(argomento, ast.Constant):
                    self.visit(argomento)
                elif nome == "get":
                    self.visit(argomento)  # il valore quando manca può essere una frase

    def visit_Compare(self, nodo: ast.Compare) -> None:
        for parte in (nodo.left, *nodo.comparators):
            if not isinstance(parte, (ast.Constant, ast.Tuple, ast.List, ast.Set)):
                self.visit(parte)

    def visit_Subscript(self, nodo: ast.Subscript) -> None:
        self.visit(nodo.value)
        if not isinstance(nodo.slice, (ast.Constant, ast.JoinedStr)):
            self.visit(nodo.slice)

    def visit_Expr(self, nodo: ast.Expr) -> None:
        if not isinstance(nodo.value, ast.Constant):  # le descrizioni nel codice
            self.visit(nodo.value)

    def visit_AnnAssign(self, nodo: ast.AnnAssign) -> None:
        if nodo.value is not None:
            self.visit(nodo.value)

    def visit_Assign(self, nodo: ast.Assign) -> None:
        if not any(getattr(a, "id", "") == "__all__" for a in nodo.targets):
            self.visit(nodo.value)

    def visit_arg(self, nodo: ast.arg) -> None: ...


def modello_di(nodo: ast.JoinedStr) -> str:
    """La frase con i posti numerati al posto dei dati."""
    testo, posto = "", 0
    for pezzo in nodo.values:
        if isinstance(pezzo, ast.Constant):
            testo += str(pezzo.value).replace("{", "{{").replace("}", "}}")
        else:
            testo += f"{{{posto}}}"
            posto += 1
    return testo


def leggi(file: Path) -> dict[str, str]:
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def mancano() -> dict[str, list[str]]:
    """Le frasi del codice che non hanno una traduzione e non sono fra quelle che non arrivano a schermo."""
    tradotte, altre = leggi(TRADUZIONI), set(leggi(NON_A_SCHERMO))
    return {f: dove for f, dove in frasi_del_codice().items() if f not in tradotte and f not in altre}


def posti_diversi() -> list[str]:
    """Le traduzioni che hanno perso un dato per strada, o ne hanno uno in più."""
    strane = []
    for italiana, inglese in leggi(TRADUZIONI).items():
        suoi = set(re.findall(r"(?<!\{)\{(\d+)", italiana))
        if suoi != set(re.findall(r"(?<!\{)\{(\d+)", inglese)):
            strane.append(italiana)
    return strane


def aggiungi(file: Path) -> int:
    nuove = {k: v for k, v in leggi(file).items() if v}
    tutte = leggi(TRADUZIONI) | nuove
    LINGUE.mkdir(parents=True, exist_ok=True)
    TRADUZIONI.write_text(
        json.dumps(dict(sorted(tutte.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return len(nuove)


def main(argomenti: list[str]) -> int:
    if argomenti[:1] == ["mancano"]:
        trovate = mancano()
        for frase, dove in sorted(trovate.items(), key=lambda v: v[1][0]):
            print(f"{dove[0]}\t{frase!r}")
        print(f"{len(trovate)} senza traduzione")
        return 1 if trovate else 0
    if argomenti[:1] == ["registro"] and len(argomenti) == 2:
        from tva_app.lingua import Traduttore

        traduttore = Traduttore(leggi(TRADUZIONI))
        ignote = [t for t in json.loads(Path(argomenti[1]).read_text()) if not traduttore.conosce(t)]
        print(*ignote, sep="\n")
        print(f"{len(ignote)} testi visti nelle prove e non tradotti")
        return 0
    if argomenti[:1] == ["aggiungi"] and len(argomenti) == 2:
        print(f"{aggiungi(Path(argomenti[1]))} traduzioni")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
