"""La lingua del programma: italiano o inglese.

Nel codice, nei calcoli e nei file i testi sono sempre in italiano: «contatto dx» è anche il nome dell'evento
nella sessione. In inglese si traducono solo nel punto in cui arrivano a schermo (`tva_app.lingua_qt`), così
una sessione è la stessa nelle due lingue, e in italiano questo modulo non fa niente.

Le traduzioni stanno in `risorse/lingue/en.json`: la frase italiana com'è nel codice, e quella inglese. Dove
nel codice c'è un dato la frase ha un posto numerato: f"Scena «{nome}»" è «Scena «{0}»». Nella frase inglese
un posto può dire che cosa scrivere per un certo dato: f"{n} camer{'a' if n == 1 else 'e'}" è «{0} camer{1}»,
e si traduce «{0} camera{1|a:|e:s}». `strumenti/lingua.py` raccoglie le frasi dal codice e dice quelle che
mancano.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from html import escape, unescape
from itertools import count, pairwise
from pathlib import Path

LINGUE = {"it": "Italiano", "en": "English"}
DI_PARTENZA = "it"
CHIAVE_LINGUA = "lingua"
"""La scelta del coach, nelle impostazioni di questo computer."""
TRADUZIONI = Path(__file__).parent / "risorse" / "lingue"

_POSTO = re.compile(r"(?<!\{)\{(\d+)\}")
_DA_FORMATTARE = re.compile(r"\{\{([^{}\n]*)\}\}")
"""Nel codice un testo per `str.format` è scritto intero: «{:.2f} passi/s». I suoi posti non hanno numero."""
_POSTO_TRADOTTO = re.compile(r"(?<!\{)\{(\d+)((?:\|[^{}|:]*:[^{}|]*)*)\}")
_PAROLA = re.compile(r"[^\W\d_]{2,}")
_LETTERE = re.compile(r"[^\W\d_]")
_VIRGOLA = re.compile(r"(?<=\d),(?=\d)")
_BORDO = " \t\n,.;:·–—()"  # noqa: RUF001
_TAGLI = (
    re.compile(r"(\n+|</?(?:br|p|div|table|tr|td|th|ul|li|html|body|h\d)\b[^<>]*>)"),
    re.compile(r"(<[^<>]+>|&nbsp;)"),
    re.compile(r"(^\s*[●■▢▶◀✓✎⚠•!]+\s+|\s+[▾▴▶✓⚠?]+\s*$)"),
    re.compile(r"(\s{2,})"),
    re.compile("(\\s+[·–—|]\\s+)"),  # noqa: RUF001
    re.compile(r"((?<=[.!?…])\s+)"),
    re.compile(r"((?<=;)\s+)"),
    re.compile(r"((?<=:)\s+)"),
    re.compile(r"(\s+→\s+)"),
    re.compile(r"(,\s+|\s*[()]\s*)"),
)
"""Dove una frase composta si può dividere, dal taglio più netto al meno netto."""
_INVOLUCRO = re.compile(r"(<(\w+)\b[^<>]*>)(.*)(</\2>)", re.DOTALL)
"""Un testo tutto dentro un segno di HTML: «<small>…</small>»."""
_CODA = re.compile(r"(.*[^\s(])(\s+\()([^()]*)(\)\s*)", re.DOTALL)
"""Un testo con in fondo una parentesi: «Annulla l'ultima modifica (Ctrl+Z)»."""
_TESTA = re.compile(r"([^:\n]{1,60}:)(\s+)(.*)", re.DOTALL)
"""Un nome e la sua frase: «Angolo: Tre clic: estremo, vertice, estremo»."""
_CON_IL_LATO = re.compile(r"(.*\S)(\s+)([ds]x)", re.DOTALL)
"""Una cosa di destra o di sinistra: «inclinazione coscia dx»."""
_QUANTI = re.compile(r"(#?\d+)(\s+)([^\W\d].*)", re.DOTALL)
"""Quante cose, o quale: «3 pezzi», «1 dubbio», «#4 caviglia dx»."""
_PRIMA_DI_UN_NUMERO = re.compile(r"(?<=\S)\s+(?=[^\w\s]?\d)")
"""Un nome con il suo numero: «corsia 3», «avambraccio 71,0 cm»."""
_SEGNO_HTML = re.compile(r"<[^<>]+>")
_SEGNI_AI_BORDI = re.compile(r"^(?:<[^<>]+>|[\s·])+|(?:<[^<>]+>|[\s·])+$")
_SEGNO_CHE_SI_APRE = re.compile(r"<(?!br\b|img\b|hr\b)\w")
_FRA_VIRGOLETTE = re.compile(r"«([^«»]*)»")
_ENTITA = re.compile(r"&(?:#x27|quot|amp|lt|gt);")
_NUMERO_O_DATA = re.compile(r"[~≈<>±+\-−]?\s?\d[\d.,:]*(?:/\d+)*")
_UNITA = (
    r"(?:min|MB|GB|kB|Hz|fps|px|ppm|rad|deg|kgf|kg|km|cm|mm|ms|µs|ns|kN|mV|mG|mg|µT|BW|[mshgNWJVT°%])[²³]?"
)
_MISURA = re.compile(
    rf"[~≈<>≤≥±+\-−\s]*\d[\d,.:\s±+\-−/×]*(?:{_UNITA}(?:[·/]{_UNITA})*)?(?:\s*[±–-]\s*\d[\d,.]*\s*(?:{_UNITA})?)?\s*"  # noqa: RUF001
)
"""Un numero con la sua unità: «3,42 m», «9,8 m/s²», «−12,5°»."""
_FINE_DI_PAROLA = r"[^\W\d_]*"
_LETTERE_DI_UN_MODELLO_DEBOLE = 3
_PRUDENTI = frozenset(
    (
        "alto {0}", "alto {0}{1}", "angolo {0}", "appoggio {0}", "braccio {0}",
        "contatto {0}", "coscia {0}", "dal {0}", "del {0}", "frame {0}", "frame {0}{1}", "marker {0}",
        "nascosto {0}", "punta {0}", "segno {0}", "solo {0}", "stacco {0}", "{0} {1} del {2}", "{0} frame",
        "{0} min", "{0} punti", "{0} riferimenti", "{0} riferimento",
    )
)  # fmt: skip
"""Frasi di una parola sola e tanto comune che un dato qualunque le farebbe trovare dove non ci sono: «angolo
{0}» non è «angolo tra due rette»."""
_PEZZI_DA_PROVARE = 41
"""Oltre, una frase è un elenco lungo: i suoi pezzi si traducono uno per uno."""
_PEZZI_DI_UNA_FRASE = 13
"""Quanti pezzi può avere, al massimo, una frase del codice (contando quello che li divide)."""


class Dato(str):
    """Un testo scritto dal coach (una nota, una scritta sul video): non si traduce mai."""

    __slots__ = ()


class Traduttore:
    """Traduce una frase già composta: cerca la frase intera, poi i modelli con i dati dentro, poi la divide.
    Quello che non conosce (un nome, una nota) resta com'è."""

    def __init__(self, frasi: dict[str, str]) -> None:
        self._fisse: dict[str, str] = {}
        self._senza_maiuscole: dict[str, str] = {}
        self._modelli: dict[str, list[_Modello]] = {}
        self._sempre: list[_Modello] = []
        for italiana, tradotta in frasi.items():
            if not tradotta:
                continue
            if _DA_FORMATTARE.search(italiana) and not _POSTO.search(italiana):
                self._aggiungi(_coi_numeri(italiana), _coi_numeri(tradotta))
            self._aggiungi(italiana, tradotta)
            # «Per questo tipo servono:<br>»: la frase composta si divide sui segni di HTML.
            dentro = _SEGNI_AI_BORDI.sub("", italiana)
            if dentro != italiana and _PAROLA.search(dentro):
                self._aggiungi(dentro, _SEGNI_AI_BORDI.sub("", tradotta))
        self._traduci = lru_cache(maxsize=20000)(self._componi)
        self.conosce = lru_cache(maxsize=20000)(self._conosce)

    def _aggiungi(self, italiana: str, tradotta: str) -> None:
        if not _POSTO.search(italiana):
            self._aggiungi_fissa(_senza_graffe(italiana), _senza_graffe(tradotta))
            return
        # Anche senza i segni in cima e in fondo: «, atleta in corsia {0}» si attacca a un'altra frase.
        for coppia in dict.fromkeys(((italiana, tradotta), (italiana.strip(_BORDO), tradotta.strip(_BORDO)))):
            modello = _Modello(*coppia)
            if modello.ancora is None:
                self._sempre.append(modello)
            else:
                self._modelli.setdefault(modello.ancora, []).append(modello)

    def _aggiungi_fissa(self, italiana: str, tradotta: str) -> None:
        self._fisse.setdefault(italiana, tradotta)
        nuda, tradotta_nuda = italiana.strip(_BORDO), tradotta.strip(_BORDO)
        if nuda and tradotta_nuda:
            self._fisse.setdefault(nuda, tradotta_nuda)
            if not nuda.isupper():  # «CM» non è «cm»
                self._senza_maiuscole.setdefault(nuda.casefold(), tradotta_nuda)

    # ---- la traduzione

    def traduci(self, testo: str) -> str:
        return self._traduci(testo) if testo else testo

    def _componi(self, testo: str) -> str:
        if not _LETTERE.search(testo):
            return _VIRGOLA.sub(".", testo)
        testo = testo.replace("&#x27;", "'")  # nei testi passati da `html.escape`
        trovata = self._cerca(testo, sicura=True)
        if trovata is not None:
            return trovata
        if _ENTITA.search(testo) and not _SEGNO_HTML.search(testo):
            return escape(self.traduci(unescape(testo)), quote=False)
        pezzi = self._pezzi(testo)
        raggruppati = None if pezzi is None else self._raggruppa(pezzi)
        if raggruppati is None or not all(taglio or self.conosce(p) for p, taglio in raggruppati):
            trovata = self._cerca(testo)  # dentro c'è un nome, o qualcosa che non si conosce
            if trovata is not None:
                return trovata
        if raggruppati is not None:
            return "".join(p if taglio else self.traduci(p) for p, taglio in raggruppati)
        # Qui resta una parola sola o un nome: si toccano solo i numeri, e solo se è una misura.
        if _MISURA.fullmatch(testo.strip()):
            return _VIRGOLA.sub(".", testo)
        return _FRA_VIRGOLETTE.sub(lambda t: f"“{self._dato(t[1], citato=True)}”", testo)

    def _conosce(self, testo: str) -> bool:
        """La frase, intera o a pezzi, è fra le traduzioni (serve anche a trovare quelle che mancano)."""
        testo = testo.replace("&#x27;", "'")
        if not _PAROLA.search(testo) or self._cerca(testo, sicura=True) is not None:
            return True
        if _ENTITA.search(testo) and not _SEGNO_HTML.search(testo):
            return self.conosce(unescape(testo))
        pezzi = self._pezzi(testo)
        if pezzi is not None:
            return all(taglio or self.conosce(p) for p, taglio in self._raggruppa(pezzi))
        return _MISURA.fullmatch(testo.strip()) is not None

    def _pezzi(self, testo: str) -> list[str] | None:
        """I pezzi di una frase composta, alternati a quello che li divide; None se è un pezzo solo."""
        coda = _CODA.fullmatch(testo)
        if coda is not None and self._cerca(coda[1]) is not None:
            return [*coda.groups(), ""]
        testa = _TESTA.fullmatch(testo)
        if testa is not None and self._cerca(testa[3], sicura=True) is not None:
            return list(testa.groups())
        di_lato = _CON_IL_LATO.fullmatch(testo)
        if di_lato is not None and self._cerca(di_lato[1], sicura=True) is not None:
            return list(di_lato.groups())
        quanti = _QUANTI.fullmatch(testo)
        if quanti is not None and self._cerca(quanti[3], sicura=True) is not None:
            return ["", quanti[1] + quanti[2], quanti[3]]
        pezzi = _a_pezzi(testo)
        if pezzi is None:
            spazio = _PRIMA_DI_UN_NUMERO.search(testo)
            if spazio is not None:
                nome, numero = testo[: spazio.start()], testo[spazio.end() :]
                if _MISURA.fullmatch(numero) and self._cerca(nome, sicura=True) is not None:
                    return [nome, spazio[0], numero]
        return pezzi

    def _raggruppa(self, pezzi: list[str]) -> list[tuple[str, bool]]:
        """I pezzi da tradurre (False) e quello che li divide (True). Più pezzi di fila che insieme sono una
        frase nostra restano uniti: nel codice una frase sola può avere dentro un punto o dei due punti."""
        uniti, da = [], 0
        while da < len(pezzi):
            fino = da + 1
            if da % 2 == 0 and len(pezzi) <= _PEZZI_DA_PROVARE:
                fino = self._fin_dove(pezzi, da, sicura=True)
                if fino == da + 1 and not self.conosce(pezzi[da]) and self._cerca(pezzi[da]) is None:
                    fino = self._fin_dove(pezzi, da, sicura=False)
            uniti.append(("".join(pezzi[da:fino]), da % 2 == 1))
            da = fino
        return [(p, taglio) for p, taglio in uniti if p]

    def _fin_dove(self, pezzi: list[str], da: int, sicura: bool) -> int:
        """Fin dove i pezzi da `da` in poi sono insieme una frase nostra; solo il primo, se non c'è."""
        ultimo = min(len(pezzi), da + _PEZZI_DI_UNA_FRASE)
        ultimo -= (ultimo - da + 1) % 2  # si finisce su un pezzo, non su quello che divide
        for fino in range(ultimo, da + 1, -2):
            testo = "".join(pezzi[da:fino])
            if fino - da == len(pezzi) or not testo.strip(_BORDO) or _spezzato(testo):
                continue  # tutta intera l'ha già guardata chi chiama
            if self._cerca(testo, sicura) is not None:
                return fino
        return da + 1

    def _cerca(self, testo: str, sicura: bool = False) -> str | None:
        """La frase intera o un modello; None se non si conosce. `sicura`: solo se si conoscono anche i dati
        che ha dentro, e non c'è il rischio di prendere un modello per un altro."""
        fissa = self._fissa(testo)
        return self._modello(testo, sicura) if fissa is None else fissa

    def _fissa(self, testo: str) -> str | None:
        if testo in self._fisse:
            return self._fisse[testo]
        nudo = testo.strip(_BORDO)
        if not nudo:
            return None
        tradotto = self._fisse.get(nudo)
        if tradotto is None and len(nudo) == 1:
            return None  # «A» è il nome di una palina, non la parola «a»
        if tradotto is None:
            minuscolo = nudo.casefold()
            tradotto = self._fisse.get(minuscolo, self._senza_maiuscole.get(minuscolo))
            if tradotto is None:
                return None
            tradotto = _come(nudo, tradotto)
        inizio = testo.index(nudo)
        return testo[:inizio] + tradotto + testo[inizio + len(nudo) :]

    def _modello(self, testo: str, sicura: bool) -> str | None:
        """Con un modello: il testo com'è, poi senza i segni e gli spazi ai bordi, poi senza l'iniziale
        maiuscola (una frase nostra messa in cima a un'altra)."""
        tradotto = self._con_un_modello(testo, sicura)
        nudo = testo.strip(_BORDO)
        if tradotto is not None or not nudo:
            return tradotto
        dentro = self._con_un_modello(nudo, sicura) if nudo != testo else None
        if dentro is None and nudo[:1].isupper() and nudo[1:2].islower():
            dentro = self._con_un_modello(nudo[0].lower() + nudo[1:], sicura)
            dentro = None if dentro is None else dentro[:1].upper() + dentro[1:]
        if dentro is None:
            return None
        inizio = testo.index(nudo)
        return testo[:inizio] + dentro + testo[inizio + len(nudo) :]

    def _con_un_modello(self, testo: str, sicura: bool) -> str | None:
        maiuscolo = testo.isupper()
        senza_segni = _SEGNO_HTML.sub(" ", testo).casefold()
        candidati = {id(m): m for p in _PAROLA.findall(senza_segni) for m in self._modelli.get(p, ())}
        for modello in sorted([*candidati.values(), *self._sempre], key=lambda m: m.precedenza):
            dati = modello.legge(testo, maiuscolo)
            if dati is None or any(map(_spezzato, dati)):
                continue
            if modello.debole and not self._bastano(dati):
                continue
            if sicura and not all(c or self.conosce(d) for d, c in zip(dati, modello.citati, strict=True)):
                continue
            pronti = [self._dato(d, c) for d, c in zip(dati, modello.citati, strict=True)]
            tradotto = modello.scrive(pronti, dati)
            return tradotto.upper() if maiuscolo else tradotto
        return None

    def _bastano(self, dati: list[str]) -> bool:
        """I dati di un modello che da solo direbbe troppo: numeri e misure, o uno solo dei nostri nomi («x di
        anca dx»)."""
        if len(dati) == 1 and dati[0] in self._fisse:
            return True
        return all(_NUMERO_O_DATA.fullmatch(dato) or _MISURA.fullmatch(dato) for dato in dati)

    def _dato(self, testo: str, citato: bool) -> str:
        """Un dato dentro una frase. Fra virgolette è un nome: si traduce solo se è uno dei nostri, scelto da
        un elenco («contatto dx») o fatto dal programma («angolo anca dx», «cronometro 1»)."""
        if not citato:
            return self.traduci(testo)
        return self._fisse.get(testo) or self._con_un_modello(testo, sicura=True) or testo


def _spezzato(testo: str) -> bool:
    """Ha dentro solo metà di un segno di HTML: è un pezzo di due frasi diverse."""
    return len(_SEGNO_CHE_SI_APRE.findall(testo)) != testo.count("</")


def _a_pezzi(testo: str) -> list[str] | None:
    """I pezzi di una frase composta, alternati a quello che li divide; None se è un pezzo solo."""
    avvolto = _INVOLUCRO.fullmatch(testo)
    if avvolto is not None and f"<{avvolto[2]}" not in avvolto[3]:
        return ["", avvolto[1], avvolto[3], avvolto[4], ""]
    for taglio in _TAGLI:
        pezzi = taglio.split(testo)
        if len(pezzi) > 1:
            return pezzi
    return None


class _Modello:
    """Una frase con i dati dentro: riconosce quella composta e la riscrive nell'altra lingua."""

    def __init__(self, italiana: str, tradotta: str) -> None:
        pezzi = _POSTO.split(italiana)
        fissi = [_senza_graffe(p) for p in pezzi[::2]]
        self.posti = [int(p) for p in pezzi[1::2]]
        self.lettere = sum(len(p) for p in _PAROLA.findall(_SEGNO_HTML.sub(" ", italiana)))
        # Fra virgolette: il pezzo prima del posto finisce con « e quello dopo comincia con ».
        self.citati = [prima.endswith("«") and dopo.startswith("»") for prima, dopo in pairwise(fissi)]
        # Prima il modello più preciso: più lettere, poi più segni fissi («{0} e {1}» prima di «{0}»).
        self.precedenza = (-self.lettere, -sum(map(len, fissi)))
        self.ancora = _ancora([_SEGNO_HTML.sub(" ", f) for f in fissi])
        # «a {0} m» da solo direbbe troppo: i suoi dati devono essere numeri, o cose nostre («x di anca dx»).
        self.debole = self.lettere < _LETTERE_DI_UN_MODELLO_DEBOLE or italiana in _PRUDENTI
        self._fissi = fissi
        self._forme = [self._forma(fissi, scelte) for scelte in dict.fromkeys((_scelte(tradotta), ()))]
        self._tradotta = tradotta

    def _forma(self, fissi: list[str], scelte: tuple) -> tuple[re.Pattern, re.Pattern]:
        """Prima con i dati che la traduzione si aspetta («salta» o «saltano»), poi con qualunque dato."""
        attesi = dict(scelte)
        forma = re.escape(fissi[0])
        for posto, (prima, dopo) in zip(self.posti, pairwise(fissi), strict=True):
            # Attaccato a una parola è la sua fine («camer{1}»), o comincia con un segno («mediana{3}»).
            dato = ".*?"
            if prima[-1:].isalpha() or dopo[:1].isalpha():
                dato = rf"{_FINE_DI_PAROLA}|\W.*?" if not dopo[:1].isalpha() else _FINE_DI_PAROLA
            if prima.endswith("«") and dopo.startswith("»"):
                dato = "[^«»]*"
            if posto in attesi:
                dato = "|".join(map(re.escape, attesi[posto]))
            forma += f"({dato}){re.escape(dopo)}"
        return re.compile(forma, re.DOTALL), re.compile(forma, re.DOTALL | re.IGNORECASE)

    def _ci_sta(self, testo: str) -> bool:
        """I pezzi fissi ci sono tutti, in fila: un controllo svelto, prima di cercare i dati."""
        if not testo.startswith(self._fissi[0]) or not testo.endswith(self._fissi[-1]):
            return False
        da = 0
        for fisso in self._fissi:
            trovato = testo.find(fisso, da)
            if trovato < 0:
                return False
            da = trovato + len(fisso)
        return True

    def legge(self, testo: str, maiuscolo: bool = False) -> list[str] | None:
        if not maiuscolo and not self._ci_sta(testo):
            return None
        for forma in self._forme:
            trovata = forma[maiuscolo].fullmatch(testo)
            if trovata is not None:
                return list(trovata.groups())
        return None

    def scrive(self, tradotti: list[str], dati: list[str]) -> str:
        per_posto = dict(zip(self.posti, zip(tradotti, dati, strict=True), strict=True))

        def metti(trovato: re.Match) -> str:
            tradotto, dato = per_posto.get(int(trovato[1]), ("", ""))
            for scelta in filter(None, trovato[2].split("|")):
                valore, _, scritto = scelta.partition(":")
                if valore == dato:
                    return scritto
            return tradotto

        return _senza_graffe(_POSTO_TRADOTTO.sub(metti, self._tradotta))


def _scelte(tradotta: str) -> tuple[tuple[int, tuple[str, ...]], ...]:
    """I dati che una traduzione si aspetta, posto per posto: «{1|salta:jumps|saltano:jump}»."""
    return tuple(
        (int(posto), tuple(scelta.partition(":")[0] for scelta in scelte.split("|")[1:]))
        for posto, scelte in _POSTO_TRADOTTO.findall(tradotta)
        if scelte
    )


def _coi_numeri(testo: str) -> str:
    """I posti di `str.format` contati da sinistra: nelle due lingue stanno nello stesso ordine."""
    numeri = count()
    return _DA_FORMATTARE.sub(lambda _: f"{{{next(numeri)}}}", testo)


def _senza_graffe(testo: str) -> str:
    return testo.replace("{{", "{").replace("}}", "}")


def _ancora(fissi: list[str]) -> str | None:
    """La parola più lunga che nella frase composta c'è di sicuro intera: non quelle attaccate a un posto
    («event{0}»)."""
    parole = []
    for numero, fisso in enumerate(fissi):
        for trovata in _PAROLA.finditer(fisso):
            attaccata_prima = trovata.start() == 0 and numero > 0
            attaccata_dopo = trovata.end() == len(fisso) and numero < len(fissi) - 1
            if not attaccata_prima and not attaccata_dopo:
                parole.append(trovata[0].casefold())
    return max(parole, key=len, default=None)


def _come(modello: str, testo: str) -> str:
    """Il testo con le maiuscole messe come nel modello: tutto maiuscolo, o solo l'iniziale."""
    if modello.isupper() and len(_LETTERE.findall(modello)) > 1:
        return testo.upper()
    if modello[:1].isupper():
        return testo[:1].upper() + testo[1:]
    if modello[:1].islower() and testo.split()[0][1:].islower():
        return testo[:1].lower() + testo[1:]
    return testo


def carica_traduzioni(lingua: str) -> dict[str, str]:
    """Le frasi di quella lingua; nessuna per l'italiano."""
    if lingua == DI_PARTENZA:
        return {}
    return json.loads((TRADUZIONI / f"{lingua}.json").read_text(encoding="utf-8"))


def lingua_da_usare(scelta: str | None, del_sistema: str) -> str:
    """Quella scelta dal coach; senza una scelta, quella del computer se c'è, altrimenti l'inglese."""
    if scelta in LINGUE:
        return scelta
    corta = del_sistema.replace("-", "_").split("_")[0].lower()
    return corta if corta in LINGUE else "en"
