"""Gli atleti della squadra dal cloud di Tekna Dok, in sola lettura (decisione dell'utente del 02/12/2026).

Si entra come nelle pagine degli allenatori di Dok: l'email dell'account e il codice che arriva per posta
(Supabase lo fa da 6 a 10 cifre, secondo come è impostato il progetto: la squadra oggi ne manda 8); poi la
sessione resta, con il suo «refresh token» nel portachiavi del sistema (mai in un file).
È una sessione di Tekna Lab, separata da quella del telefono: uscendo si chiude solo questa. Senza
portachiavi la sessione vale finché il programma resta aperto.

Del cloud si leggono solo i record che servono, e di loro solo i campi che servono:
- gli atleti (record `athlete`): nome, cognome, codice, sesso, data di nascita, gruppo;
- le misure del test «antropometria» (record `attempt` con `test` = `anthro`: statura, altezza da seduto,
  lunghezza del piede, apertura delle braccia in cm, peso in kg) e del test «peso» (`weight`: kg).

Come in Dok, una prova conta se non è annullata, non è stata corretta da un'altra ed è valida; nello stesso
giorno il peso del test «peso» vince su quello dell'antropometria. Nel cloud ci sono solo gli atleti con il
consenso: gli altri restano sul telefono e qui non si vedono.

Le chiamate sono quelle che usano già l'app e le pagine degli allenatori di Dok
(`shared/…/cloud/CloudClient.kt`); per uscire, `scope=local` (documentazione dell'Auth di Supabase,
openapi di github.com/supabase/auth: «When `local` is used, the user is logged out from the current
session»).

Sono dati personali, spesso di minori: non si scrivono nei log né nei messaggi d'errore.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Protocol

from tva_core import METODO_DOK, Atleta, CollegamentoDok, MisuraAtleta, Provenienza

URL_DOK = "https://lfctbribuafafwderqqh.supabase.co"
"""Il progetto Supabase della squadra, come in Dok (`app/build.gradle.kts`)."""
CHIAVE_PUBBLICA = "sb_publishable_vFAQJFltOOBdm9o1ZU8Uiw_Umgon2N0"
"""La chiave pubblicabile del progetto: pubblica per costruzione, è anche nella web app degli atleti. Con lei
sola non si legge niente: servono l'email e il codice di un coach."""
SERVIZIO_PORTACHIAVI = "tekna-lab-dok"
"""Il posto del refresh token nel portachiavi: suo, non quello del telefono né del vecchio connettore."""
RUOLI_DELLO_STAFF = ("owner", "coach", "collaborator")
PAGINA = 1000
ANTICIPO_RINNOVO_S = 60
"""Il token si rinnova un minuto prima che scada, come nelle pagine degli allenatori."""
RIFIUTI = (400, 401, 403)
"""Le risposte con cui il server rifiuta un token: solo allora la sessione salvata non vale più."""

MISURE_DI_DOK = {
    "height": ("statura", 0.01, "m"),
    "sitting": ("altezza da seduto", 0.01, "m"),
    "foot": ("lunghezza del piede", 0.01, "m"),
    "span": ("apertura delle braccia", 0.01, "m"),
    "kg": ("massa", 1.0, "kg"),
}
"""Chiave nei valori della prova di Dok → grandezza dell'anagrafica, fattore e unità (Dok: cm e kg,
`testing/Catalog.kt`)."""
TEST_DI_DOK = ("anthro", "weight")

SESSIONE_SCADUTA = "La sessione di Dok è scaduta: rientra con il codice."
CIFRE_DEL_CODICE = (6, 10)
"""Quante cifre può avere il codice per posta: Supabase lo fa da 6 a 10, secondo il progetto (come le pagine
degli allenatori, che accettano fino a 10 caratteri)."""


class ErroreDok(Exception):
    """Un problema con il cloud di Dok, già detto in italiano per il coach. `stato` è la risposta HTTP, se
    il server ha risposto."""

    def __init__(self, messaggio: str, stato: int | None = None):
        super().__init__(messaggio)
        self.stato = stato


# --------------------------------------------------------------------------- il trasporto


Trasporto = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]
"""(metodo, indirizzo, intestazioni, corpo) → (stato HTTP, risposta). Nelle prove se ne usa uno finto."""


def trasporto_urllib(
    metodo: str, indirizzo: str, intestazioni: dict[str, str], corpo: bytes | None
) -> tuple[int, bytes]:
    richiesta = urllib.request.Request(indirizzo, data=corpo, headers=intestazioni, method=metodo)
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as risposta:
            return risposta.status, risposta.read()
    except urllib.error.HTTPError as errore:
        return errore.code, errore.read()
    except (urllib.error.URLError, TimeoutError, OSError) as errore:
        raise ErroreDok("Il cloud di Dok non risponde: controlla la rete e riprova.") from errore


# --------------------------------------------------------------------------- il portachiavi


class Portachiavi(Protocol):
    def leggi(self) -> str | None: ...
    def scrivi(self, valore: str) -> None: ...
    def cancella(self) -> None: ...


class PortachiaviDiSistema:
    """Il refresh token nel portachiavi del sistema (su Linux il Secret Service, come `secret-tool`)."""

    def __init__(self, servizio: str = SERVIZIO_PORTACHIAVI, utente: str = "refresh-token"):
        self.servizio, self.utente = servizio, utente

    def leggi(self) -> str | None:
        try:
            import keyring

            return keyring.get_password(self.servizio, self.utente)
        except Exception:  # nessun portachiavi: si rientra con il codice
            return None

    def scrivi(self, valore: str) -> None:
        try:
            import keyring

            keyring.set_password(self.servizio, self.utente, valore)
        except Exception as errore:
            raise ErroreDok(
                "Il portachiavi del sistema non c'è: la sessione di Dok vale finché il programma resta "
                "aperto."
            ) from errore

    def cancella(self) -> None:
        try:
            import keyring

            keyring.delete_password(self.servizio, self.utente)
        except Exception:
            pass


@dataclass
class PortachiaviInMemoria:
    """Per le prove, o se il portachiavi del sistema non c'è."""

    valore: str | None = None

    def leggi(self) -> str | None:
        return self.valore

    def scrivi(self, valore: str) -> None:
        self.valore = valore

    def cancella(self) -> None:
        self.valore = None


# --------------------------------------------------------------------------- i dati


@dataclass(frozen=True)
class SessioneDok:
    accesso: str
    rinnovo: str
    scadenza: float
    """Secondi dall'epoca in cui il token d'accesso scade."""
    utente: str
    email: str = ""


@dataclass(frozen=True)
class SquadraDok:
    id: str
    nome: str
    ruolo: str


@dataclass(frozen=True)
class AtletaDok:
    id: str
    nome: str
    cognome: str
    codice: str = ""
    sesso: str | None = None
    nascita: date | None = None
    gruppo: str = ""

    @property
    def nome_completo(self) -> str:
        """Come nell'elenco di Dok: «Cognome Nome»."""
        return f"{self.cognome} {self.nome}".strip()

    def nomi(self) -> set[str]:
        """Il nome nei due ordini, per riconoscerlo fra gli atleti messi a mano."""
        return {self.nome_completo.casefold(), f"{self.nome} {self.cognome}".strip().casefold()}


@dataclass(frozen=True)
class MisuraDok:
    atleta: str
    grandezza: str
    valore: float
    unita: str
    data: date
    id_prova: str


@dataclass
class SquadraLetta:
    """Quello che serve di una squadra: gli atleti e le loro misure."""

    squadra: SquadraDok
    atleti: list[AtletaDok]
    misure: dict[str, list[MisuraDok]] = field(default_factory=dict)
    """Per atleta, le sue misure dalla più vecchia."""


# --------------------------------------------------------------------------- il cliente


class ClienteDok:
    """Entra nel cloud di Dok come il coach e legge la sua squadra. Non scrive niente."""

    def __init__(
        self,
        trasporto: Trasporto | None = None,
        portachiavi: Portachiavi | None = None,
        url: str = URL_DOK,
        chiave: str = CHIAVE_PUBBLICA,
        orologio: Callable[[], float] = time.time,
    ):
        self.trasporto = trasporto or trasporto_urllib
        self.portachiavi = portachiavi if portachiavi is not None else PortachiaviDiSistema()
        self.url, self.chiave, self.orologio = url.rstrip("/"), chiave, orologio
        self.sessione: SessioneDok | None = None
        self.senza_portachiavi = False
        """Il portachiavi del sistema non c'è: la sessione vale finché il programma resta aperto."""

    # ---- le chiamate

    def _chiama(
        self,
        metodo: str,
        percorso: str,
        corpo: dict[str, Any] | None = None,
        con_token: bool = False,
        parametri: list[tuple[str, str]] | None = None,
        riprova: bool = True,
    ) -> Any:
        intestazioni = {"apikey": self.chiave, "Accept": "application/json"}
        if corpo is not None:
            intestazioni["Content-Type"] = "application/json"
        if con_token:
            intestazioni["Authorization"] = f"Bearer {self._token()}"
        dati = None if corpo is None else json.dumps(corpo).encode("utf-8")
        indirizzo = self.url + percorso
        if parametri:
            indirizzo += "?" + urllib.parse.urlencode(parametri)
        stato, risposta = self.trasporto(metodo, indirizzo, intestazioni, dati)
        if stato == 401 and con_token and riprova and self.sessione is not None:
            # Il token non vale più prima del previsto (l'orologio del PC indietro): si rinnova e si riprova.
            self._rinnova(self.sessione.rinnovo)
            return self._chiama(metodo, percorso, corpo, con_token, parametri, riprova=False)
        if stato >= 400:
            raise ErroreDok(_errore_in_italiano(stato, risposta, percorso), stato)
        if not risposta:
            return None
        try:
            return json.loads(risposta)
        except ValueError as errore:
            raise ErroreDok("Il cloud di Dok ha risposto in un modo che Tekna Lab non capisce.") from errore

    def _token(self) -> str:
        if self.sessione is None:
            raise ErroreDok("Non sei entrato in Dok.")
        if self.sessione.scadenza - self.orologio() < ANTICIPO_RINNOVO_S:
            self._rinnova(self.sessione.rinnovo)
        return self.sessione.accesso

    def _sessione(self, dati: dict[str, Any]) -> SessioneDok:
        utente = dati.get("user") or {}
        scadenza = dati.get("expires_at")
        if scadenza is None:
            scadenza = self.orologio() + float(dati.get("expires_in", 3600))
        sessione = SessioneDok(
            dati["access_token"],
            dati["refresh_token"],
            float(scadenza),
            utente.get("id", ""),
            utente.get("email") or "",
        )
        self.sessione = sessione
        # Il token di rinnovo vale una volta: si salva subito il nuovo. Senza portachiavi si resta dentro
        # finché il programma è aperto.
        try:
            self.portachiavi.scrivi(sessione.rinnovo)
            self.senza_portachiavi = False
        except ErroreDok:
            self.senza_portachiavi = True
        return sessione

    def _rinnova(self, rinnovo: str) -> SessioneDok:
        """Un token nuovo. Se il server rifiuta quello di rinnovo, la sessione salvata non vale più e si
        dimentica; se il server non risponde, resta lì per la prossima volta."""
        try:
            return self._sessione(
                self._chiama("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": rinnovo})
            )
        except ErroreDok as errore:
            if errore.stato in RIFIUTI:
                self.sessione = None
                self.portachiavi.cancella()
                raise ErroreDok(SESSIONE_SCADUTA, errore.stato) from errore
            raise

    # ---- entrare e uscire

    def manda_codice(self, email: str) -> None:
        """Il codice per posta, solo a un'email che ha già un account di Dok."""
        email = email.strip()
        if "@" not in email:
            raise ErroreDok("Scrivi l'email con cui entri in Dok.")
        self._chiama("POST", "/auth/v1/otp", {"email": email, "create_user": False})

    def entra(self, email: str, codice: str) -> SessioneDok:
        codice = "".join(c for c in codice if c.isdigit())
        if not CIFRE_DEL_CODICE[0] <= len(codice) <= CIFRE_DEL_CODICE[1]:
            raise ErroreDok("Scrivi il codice della mail di Dok, con tutte le sue cifre.")
        return self._sessione(
            self._chiama(
                "POST", "/auth/v1/verify", {"type": "email", "email": email.strip(), "token": codice}
            )
        )

    def riprendi(self) -> SessioneDok | None:
        """La sessione lasciata l'ultima volta, se c'è ancora; None se bisogna rientrare con il codice.
        Senza rete solleva `ErroreDok`, e la sessione salvata resta per la prossima volta."""
        if self.sessione is not None:
            return self.sessione
        rinnovo = self.portachiavi.leggi()
        if not rinnovo:
            return None
        try:
            return self._rinnova(rinnovo)
        except ErroreDok as errore:
            if errore.stato in RIFIUTI:
                return None
            raise

    def esci(self) -> None:
        """Esce solo da questo PC: il telefono e le altre sessioni restano dentro."""
        try:
            if self.sessione is not None:
                self._chiama("POST", "/auth/v1/logout?scope=local", {}, con_token=True, riprova=False)
        except ErroreDok:
            pass  # fuori lo si è comunque: il token si dimentica
        finally:
            self.sessione = None
            self.portachiavi.cancella()

    # ---- leggere

    def squadre(self) -> list[SquadraDok]:
        """Le squadre in cui il coach è dello staff (master, coach, assistente)."""
        utente = self._sessione_aperta().utente
        righe = self._chiama(
            "GET",
            "/rest/v1/team_members",
            con_token=True,
            parametri=[("select", "team_id,role,teams(name)"), ("user_id", f"eq.{utente}")],
        )
        return [
            SquadraDok(r["team_id"], (r.get("teams") or {}).get("name") or "", r["role"])
            for r in righe or []
            if r.get("role") in RUOLI_DELLO_STAFF
        ]

    def leggi_squadra(self, squadra: SquadraDok) -> SquadraLetta:
        righe = self._pagine(squadra, "athlete", CAMPI_ATLETA)
        atleti = sorted(
            (a for a in (_atleta(r) for r in righe) if a is not None),
            key=lambda a: a.nome_completo.casefold(),
        )
        prove = self._pagine(
            squadra, "attempt", CAMPI_PROVA, [("body->>test", f"in.({','.join(TEST_DI_DOK)})")]
        )
        return SquadraLetta(squadra, atleti, misure_valide(prove))

    def _sessione_aperta(self) -> SessioneDok:
        self._token()
        assert self.sessione is not None
        return self.sessione

    def _pagine(
        self, squadra: SquadraDok, tipo: str, campi: str, filtri: list[tuple[str, str]] | None = None
    ) -> list[dict[str, Any]]:
        """I record di un tipo, pagina dopo pagina finché non ne arriva una vuota (il limite del server per
        pagina non è documentato: non si conta su quello)."""
        righe: list[dict[str, Any]] = []
        while True:
            parametri = [
                ("select", campi),
                ("team_id", f"eq.{squadra.id}"),
                ("kind", f"eq.{tipo}"),
                ("removed", "is.false"),
                *(filtri or []),
                ("order", "id.asc"),
                ("offset", str(len(righe))),
                ("limit", str(PAGINA)),
            ]
            pagina = self._chiama("GET", "/rest/v1/records", con_token=True, parametri=parametri) or []
            if not pagina:
                return righe
            righe.extend(pagina)


CAMPI_ATLETA = (
    "id,nome:body->>firstName,cognome:body->>lastName,codice:body->>code,sesso:body->>sex,"
    "nascita:body->>birthDate,gruppo:body->>group,attivo:body->active"
)
"""Solo i campi che servono: le note, gli avvisi, il consenso e il resto restano in Dok."""
CAMPI_PROVA = (
    "id,atleta:body->>athlete,test:body->>test,data:body->>date,ora:body->time_ms,valori:body->values,"
    "valida:body->valid,annullata:body->voided,sostituisce:body->>supersedes"
)


def _errore_in_italiano(stato: int, risposta: bytes, percorso: str) -> str:
    try:
        dati = json.loads(risposta or b"{}")
    except ValueError:
        dati = {}
    if not isinstance(dati, dict):
        dati = {}
    codice = str(dati.get("error_code") or dati.get("code") or dati.get("error") or "")
    if stato >= 500:
        return "Il cloud di Dok ha un problema: riprova fra poco."
    if stato == 429:
        return "Troppe richieste: aspetta un minuto e riprova."
    if percorso.startswith("/auth/v1/token") or stato == 401:
        return SESSIONE_SCADUTA
    if percorso.startswith("/auth/v1/verify") and stato in (400, 401, 403):
        return "Il codice non va bene o è scaduto: chiedine un altro."
    if codice in ("otp_disabled", "user_not_found", "signup_disabled") or (
        percorso.startswith("/auth/v1/otp") and stato == 422
    ):
        return "Questa email non ha un account di Dok."
    return f"Il cloud di Dok ha risposto con un errore ({stato})."


def _data(testo: Any) -> date | None:
    try:
        return date.fromisoformat(str(testo)[:10]) if testo else None
    except ValueError:
        return None


def _atleta(riga: dict[str, Any]) -> AtletaDok | None:
    if riga.get("attivo") is False:
        return None  # come il connettore: gli atleti non più attivi non si propongono
    sesso = riga.get("sesso")
    return AtletaDok(
        id=str(riga["id"]),
        nome=(riga.get("nome") or "").strip(),
        cognome=(riga.get("cognome") or "").strip(),
        codice=(riga.get("codice") or "").strip(),
        sesso=sesso if sesso in ("F", "M") else None,
        nascita=_data(riga.get("nascita")),
        gruppo=(riga.get("gruppo") or "").strip(),
    )


def _numero(valore: Any) -> bool:
    return isinstance(valore, int | float) and not isinstance(valore, bool) and valore > 0


def misure_valide(prove: Iterable[dict[str, Any]]) -> dict[str, list[MisuraDok]]:
    """Le misure che contano, per atleta: come `Results.visible` di Dok (non annullate, non corrette da
    un'altra prova) e valide; nello stesso giorno il peso del test «peso» al posto di quello
    dell'antropometria."""
    prove = list(prove)
    corrette = {p.get("sostituisce") for p in prove if p.get("sostituisce")}
    buone = [
        p
        for p in prove
        if p.get("annullata") is not True and p.get("valida") is not False and p.get("id") not in corrette
    ]
    pesate = {
        (p.get("atleta"), str(p.get("data"))[:10])
        for p in buone
        if p.get("test") == "weight" and _numero((p.get("valori") or {}).get("kg"))
    }
    misure: dict[str, list[MisuraDok]] = {}
    for p in sorted(buone, key=lambda p: (str(p.get("data")), p.get("ora") or 0)):
        giorno, atleta = _data(p.get("data")), p.get("atleta")
        if giorno is None or not atleta:
            continue
        for chiave, valore in (p.get("valori") or {}).items():
            if chiave not in MISURE_DI_DOK or not _numero(valore):
                continue
            if chiave == "kg" and p.get("test") == "anthro" and (atleta, giorno.isoformat()) in pesate:
                continue  # quel giorno c'è il peso del test «peso»
            grandezza, fattore, unita = MISURE_DI_DOK[chiave]
            misure.setdefault(atleta, []).append(
                MisuraDok(atleta, grandezza, round(float(valore) * fattore, 4), unita, giorno, str(p["id"]))
            )
    return misure


# --------------------------------------------------------------------------- nell'anagrafica


def _stessa(m: MisuraAtleta, d: MisuraDok) -> bool:
    """La misura del PC è la copia di quella di Dok: per il record della prova o, se il record si è perso
    (un file riscritto da una versione vecchia), per giorno, grandezza e valore di una misura «da Dok»."""
    if m.id_dok:
        return m.id_dok == d.id_prova and m.grandezza == d.grandezza
    return m.metodo == METODO_DOK and (m.grandezza, m.data, m.valore) == (d.grandezza, d.data, d.valore)


def misure_nuove(atleta: Atleta | None, misure: Iterable[MisuraDok]) -> list[MisuraDok]:
    """Quelle di Dok non ancora copiate in questo atleta."""
    copiate = [] if atleta is None else [m for m in atleta.misure if m.id_dok or m.metodo == METODO_DOK]
    return [d for d in misure if not any(_stessa(m, d) for m in copiate)]


def misure_superate(atleta: Atleta | None, misure: Iterable[MisuraDok]) -> list[MisuraAtleta]:
    """Le misure copiate da Dok che in Dok non contano più (annullate, corrette, non valide)."""
    if atleta is None:
        return []
    misure = list(misure)
    return [m for m in atleta.misure if m.id_dok and not any(_stessa(m, d) for d in misure)]


def trova_sul_pc(
    atleti_del_pc: Iterable[Atleta], atleta: AtletaDok, atleti_dok: Iterable[AtletaDok] = ()
) -> Atleta | None:
    """L'atleta del PC che è la copia di questo. Prima quello collegato; poi uno collegato a un atleta che in
    Dok non c'è più, con lo stesso codice e lo stesso nome (rifatto in Dok); poi l'unico non collegato con lo
    stesso nome, messo a mano prima che ci fosse Dok. Un nome che in Dok si ripete non basta: si crea un
    atleta nuovo invece di confonderli."""
    atleti_del_pc, atleti_dok = list(atleti_del_pc), list(atleti_dok)
    collegato = next((a for a in atleti_del_pc if a.dok is not None and a.dok.id == atleta.id), None)
    if collegato is not None:
        return collegato
    in_dok = {a.id for a in atleti_dok}
    rifatto = [
        a
        for a in atleti_del_pc
        if a.dok is not None
        and atleta.codice
        and a.dok.id not in in_dok
        and a.dok.codice == atleta.codice
        and a.nome.strip().casefold() in atleta.nomi()
    ]
    if len(rifatto) == 1 and in_dok:
        return rifatto[0]
    omonimi = [a for a in atleti_dok if a.id != atleta.id and a.nomi() & atleta.nomi()]
    if omonimi:
        return None
    stesso_nome = [a for a in atleti_del_pc if a.dok is None and a.nome.strip().casefold() in atleta.nomi()]
    return stesso_nome[0] if len(stesso_nome) == 1 else None


@dataclass(frozen=True)
class Copia:
    """L'atleta del PC dopo la copia da Dok, e che cosa è cambiato."""

    atleta: Atleta
    nuove: int
    """Misure di Dok aggiunte."""
    tolte: int
    """Misure copiate prima che in Dok non contano più (annullate o corrette)."""
    era_sul_pc: bool


def copia_da_dok(
    atleta: AtletaDok,
    misure: Iterable[MisuraDok],
    squadra: SquadraDok,
    oggi: date,
    sul_pc: Atleta | None,
    nuovo_id: Callable[[], str],
) -> Copia:
    """L'atleta del PC aggiornato da Dok (o nuovo). Nome, sesso, nascita, codice e gruppo vengono da Dok; le
    misure di Dok si aggiungono con la loro data e «da Dok», e quelle copiate prima che in Dok non contano più
    si tolgono. Quelle messe a mano restano, e nessuna si ripete."""
    misure = list(misure)
    collegamento = CollegamentoDok(atleta.id, atleta.codice, atleta.gruppo, squadra.nome, oggi)
    if sul_pc is None:
        copia = Atleta(nuovo_id(), atleta.nome_completo)
    else:
        copia = replace(sul_pc, misure=list(sul_pc.misure))
    copia.nome = atleta.nome_completo or copia.nome
    copia.sesso = atleta.sesso or copia.sesso
    copia.data_di_nascita = atleta.nascita or copia.data_di_nascita
    copia.dok = collegamento
    superate = misure_superate(copia, misure)
    copia.misure = [m for m in copia.misure if m not in superate]
    nuove = misure_nuove(copia, misure)
    for m in nuove:
        copia.aggiungi(
            MisuraAtleta(
                m.grandezza,
                m.valore,
                m.unita,
                m.data,
                Provenienza.MISURATO_MANUALE,
                METODO_DOK,
                "",
                m.id_prova,
            )
        )
    return Copia(copia, len(nuove), len(superate), sul_pc is not None)


__all__ = [
    "CHIAVE_PUBBLICA",
    "URL_DOK",
    "AtletaDok",
    "ClienteDok",
    "Copia",
    "ErroreDok",
    "MisuraDok",
    "PortachiaviDiSistema",
    "PortachiaviInMemoria",
    "SessioneDok",
    "SquadraDok",
    "SquadraLetta",
    "copia_da_dok",
    "misure_nuove",
    "misure_superate",
    "misure_valide",
    "trova_sul_pc",
]
