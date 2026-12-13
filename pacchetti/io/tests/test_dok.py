"""Gli atleti dal cloud di Dok: entrare, leggere la squadra, scegliere le misure che contano e copiarle
nell'anagrafica. Un cloud finto, atleti inventati: niente rete e niente portachiavi vero."""

import json
import urllib.parse
from datetime import date

import pytest

from tva_core import METODO_DOK, Atleta, MisuraAtleta, atleta_da_dict, atleta_in_dict, misura_in_dict
from tva_io import dok
from tva_io.dok import (
    AtletaDok,
    ClienteDok,
    ErroreDok,
    MisuraDok,
    PortachiaviInMemoria,
    SquadraDok,
    copia_da_dok,
    misure_nuove,
    misure_valide,
    trova_sul_pc,
)

EMAIL = "coach@esempio.it"


def _prova(id_, atleta, test, giorno, valori, **altro):
    return {"id": id_, "atleta": atleta, "test": test, "data": giorno, "ora": 0, "valori": valori, **altro}


ATLETI = [
    {"id": "a1", "nome": "Luca", "cognome": "Bianchi", "codice": "A03", "sesso": "M", "nascita": "2009-05-02",
     "gruppo": "Velocisti", "attivo": True},
    {"id": "a2", "nome": "Sara", "cognome": "Verdi", "codice": "A12", "sesso": "F", "nascita": "2010-03-14",
     "gruppo": "Velocisti", "attivo": None},
    {"id": "a3", "nome": "Ex", "cognome": "Atleta", "codice": "A99", "sesso": None, "nascita": None,
     "gruppo": None, "attivo": False},
]  # fmt: skip
PROVE = [
    _prova(
        "p1",
        "a1",
        "anthro",
        "2026-11-10",
        {"height": 179, "sitting": 92, "foot": 27.5, "span": 184, "kg": 68.0},
    ),
    _prova("p2", "a1", "weight", "2026-11-10", {"kg": 68.4}),  # quel giorno vince il peso
    _prova("p3", "a1", "weight", "2026-11-25", {"kg": 69.0}, annullata=True),
    _prova("p4", "a1", "weight", "2026-11-26", {"kg": 70.0}),
    _prova("p5", "a1", "weight", "2026-11-26", {"kg": 69.5}, sostituisce="p4"),  # la correzione
    _prova("p6", "a2", "anthro", "2026-11-10", {"height": 164, "tri": 9.0}),  # le pliche no
    _prova("p7", "a2", "weight", "2026-11-28", {"kg": 52.4}, valida=False),
]


class CloudFinto:
    """Risponde come Supabase alle chiamate che fa il cliente, e ricorda che cosa gli è arrivato."""

    def __init__(self):
        self.chiamate = []
        self.rinnovo_valido = "rinnovo-1"
        self.n = 1
        self.atleti, self.prove = list(ATLETI), list(PROVE)

    def _sessione(self):
        self.n += 1
        self.rinnovo_valido = f"rinnovo-{self.n}"
        return {"access_token": f"accesso-{self.n}", "refresh_token": self.rinnovo_valido, "expires_in": 3600,
                "expires_at": 10_000 + 3600 * self.n, "user": {"id": "u1", "email": EMAIL}}  # fmt: skip

    def __call__(self, metodo, indirizzo, intestazioni, corpo):
        assert indirizzo.startswith(dok.URL_DOK) and intestazioni["apikey"] == dok.CHIAVE_PUBBLICA
        percorso = indirizzo[len(dok.URL_DOK) :]
        dati = json.loads(corpo) if corpo else None
        self.chiamate.append((metodo, percorso, dati, intestazioni.get("Authorization")))
        if percorso == "/auth/v1/otp":
            assert dati["create_user"] is False  # solo chi ha già un account
            if dati["email"] != EMAIL:
                return 422, b'{"error_code": "otp_disabled", "msg": "Signups not allowed for otp"}'
            return 200, b"{}"
        if percorso == "/auth/v1/verify":
            assert dati["type"] == "email"
            if dati["token"] not in ("123456", "12345678"):  # il progetto vero manda 8 cifre
                return 403, b'{"error_code": "otp_expired", "msg": "Token has expired or is invalid"}'
            return 200, json.dumps(self._sessione()).encode()
        if percorso == "/auth/v1/token?grant_type=refresh_token":
            if dati["refresh_token"] != self.rinnovo_valido:
                return 400, b'{"error_code": "refresh_token_not_found"}'
            return 200, json.dumps(self._sessione()).encode()
        if percorso == "/auth/v1/logout?scope=local":
            return 204, b""
        assert intestazioni["Authorization"] == f"Bearer accesso-{self.n}"  # sempre il token di adesso
        if percorso.startswith("/rest/v1/team_members?"):
            return 200, json.dumps([
                {"team_id": "t1", "role": "coach", "teams": {"name": "Squadra di prova"}},
                {"team_id": "t2", "role": "athlete", "teams": {"name": "Altra"}},
            ]).encode()  # fmt: skip
        if percorso.startswith("/rest/v1/records?"):
            q = dict(urllib.parse.parse_qsl(percorso.split("?", 1)[1]))
            assert q["team_id"] == "eq.t1" and q["removed"] == "is.false"
            if q["kind"] == "eq.athlete":
                righe = self.atleti
                assert "note" not in q["select"] and "consent" not in q["select"]  # solo i campi che servono
            else:
                assert q["kind"] == "eq.attempt" and q["body->>test"] == "in.(anthro,weight)"
                righe = self.prove
            inizio, quante = int(q["offset"]), int(q["limit"])
            return 200, json.dumps(righe[inizio : inizio + quante]).encode()
        return 404, b"{}"


@pytest.fixture
def cloud():
    return CloudFinto()


def _cliente(cloud, portachiavi=None, ora=lambda: 10_000.0):
    return ClienteDok(cloud, portachiavi if portachiavi is not None else PortachiaviInMemoria(), orologio=ora)


def test_si_entra_con_l_email_e_il_codice_e_si_legge_la_squadra(cloud, monkeypatch):
    monkeypatch.setattr(dok, "PAGINA", 2)  # tre pagine di atleti e cinque di prove, l'ultima vuota
    portachiavi = PortachiaviInMemoria()
    cliente = _cliente(cloud, portachiavi)
    with pytest.raises(ErroreDok, match="non ha un account"):
        cliente.manda_codice("altro@esempio.it")
    cliente.manda_codice(EMAIL)
    with pytest.raises(ErroreDok, match="scaduto"):
        cliente.entra(EMAIL, "111111")
    for corto_o_lungo in ("12", "12345678901"):  # Supabase lo fa da 6 a 10 cifre
        with pytest.raises(ErroreDok, match="tutte le sue cifre"):
            cliente.entra(EMAIL, corto_o_lungo)
    sessione = cliente.entra(EMAIL, "1234 5678")  # 8 cifre, come le manda la squadra
    # Il token di rinnovo resta nel portachiavi.
    assert sessione.email == EMAIL and portachiavi.valore == sessione.rinnovo

    squadre = cliente.squadre()
    assert squadre == [SquadraDok("t1", "Squadra di prova", "coach")]  # solo dove si è dello staff
    letta = cliente.leggi_squadra(squadre[0])
    nomi = [a.nome_completo for a in letta.atleti]
    assert nomi == ["Bianchi Luca", "Verdi Sara"]  # non quelli non più attivi
    assert letta.atleti[0] == AtletaDok("a1", "Luca", "Bianchi", "A03", "M", date(2009, 5, 2), "Velocisti")

    luca = {(m.grandezza, m.data): (m.valore, m.unita) for m in letta.misure["a1"]}
    assert luca == {
        ("statura", date(2026, 11, 10)): (1.79, "m"),
        ("altezza da seduto", date(2026, 11, 10)): (0.92, "m"),
        ("lunghezza del piede", date(2026, 11, 10)): (0.275, "m"),
        ("apertura delle braccia", date(2026, 11, 10)): (1.84, "m"),
        ("massa", date(2026, 11, 10)): (68.4, "kg"),  # il peso del giorno, non quello dell'antropometria
        ("massa", date(2026, 11, 26)): (69.5, "kg"),  # la correzione, non la prova corretta né l'annullata
    }
    sara = [(m.grandezza, m.valore) for m in letta.misure["a2"]]
    assert sara == [("statura", 1.64)]  # la prova non valida no, le pliche nemmeno
    pagine = [p for _, p, _, _ in cloud.chiamate if p.startswith("/rest/v1/records")]
    assert len(pagine) == 3 + 5


def test_la_sessione_si_riprende_dal_portachiavi_e_si_rinnova(cloud):
    portachiavi = PortachiaviInMemoria()
    _cliente(cloud, portachiavi).entra(EMAIL, "123456")
    ora = [10_000.0]
    cliente = _cliente(cloud, portachiavi, lambda: ora[0])  # un'altra volta che si apre il programma
    sessione = cliente.riprendi()
    assert sessione is not None and portachiavi.valore == sessione.rinnovo == cloud.rinnovo_valido
    ora[0] = sessione.scadenza - 10  # quasi scaduto: si rinnova prima di chiedere
    cliente.squadre()
    assert cloud.chiamate[-2][1] == "/auth/v1/token?grant_type=refresh_token"
    assert portachiavi.valore == cloud.rinnovo_valido  # il nuovo, subito: quello vecchio non vale più

    # Senza rete, o con il server in difficoltà, la sessione salvata resta per la prossima volta.
    def giu(*_):
        raise ErroreDok("Il cloud di Dok non risponde: controlla la rete e riprova.")

    salvato = portachiavi.valore
    with pytest.raises(ErroreDok, match="non risponde"):
        ClienteDok(giu, portachiavi).riprendi()
    with pytest.raises(ErroreDok, match="problema"):
        ClienteDok(lambda *_: (503, b"{}"), portachiavi).riprendi()
    assert portachiavi.valore == salvato

    cloud.rinnovo_valido = "chiuso altrove"  # il server rifiuta il token: si rientra con il codice
    altro = _cliente(cloud, portachiavi)
    assert altro.riprendi() is None and portachiavi.valore is None


def test_un_token_rifiutato_prima_del_previsto_si_rinnova_e_si_riprova(cloud):
    cliente = _cliente(cloud)
    cliente.entra(EMAIL, "123456")
    risposte = []
    originale = cloud.__call__

    def una_volta_401(metodo, indirizzo, intestazioni, corpo):
        if "/rest/v1/team_members" in indirizzo and not risposte:
            risposte.append(401)  # l'orologio del PC è indietro: il token è già scaduto
            return 401, b'{"message": "JWT expired"}'
        return originale(metodo, indirizzo, intestazioni, corpo)

    cliente.trasporto = una_volta_401
    assert cliente.squadre() == [SquadraDok("t1", "Squadra di prova", "coach")]
    assert [p for _, p, _, _ in cloud.chiamate][-2] == "/auth/v1/token?grant_type=refresh_token"

    cloud.rinnovo_valido = "chiuso altrove"
    risposte.clear()
    with pytest.raises(ErroreDok, match="scaduta: rientra"):
        cliente.squadre()
    assert cliente.sessione is None


def test_uscendo_si_chiude_solo_la_sessione_di_questo_pc(cloud):
    portachiavi = PortachiaviInMemoria()
    cliente = _cliente(cloud, portachiavi)
    cliente.entra(EMAIL, "123456")
    cliente.esci()
    assert cloud.chiamate[-1][1] == "/auth/v1/logout?scope=local"
    assert cliente.sessione is None and portachiavi.valore is None
    with pytest.raises(ErroreDok, match="Non sei entrato"):
        cliente.squadre()


def test_senza_rete_si_dice_in_italiano():
    def senza_rete(*_):
        raise ErroreDok("Il cloud di Dok non risponde: controlla la rete e riprova.")

    with pytest.raises(ErroreDok, match="non risponde"):
        ClienteDok(senza_rete, PortachiaviInMemoria()).manda_codice(EMAIL)


def test_le_misure_che_contano_come_in_dok():
    prove = [
        _prova("x1", "a", "anthro", "2026-01-01", {"height": 150, "kg": 40.0}),
        _prova("x2", "a", "anthro", "2026-02-01", {"height": 152, "kg": -1, "foot": "no"}),
    ]
    misure = misure_valide(prove)["a"]
    assert [(m.grandezza, m.valore) for m in misure] == [("statura", 1.5), ("massa", 40.0), ("statura", 1.52)]
    # Un test «peso» senza un peso buono non toglie quello dell'antropometria (come in Dok).
    vuoto = _prova("x3", "a", "weight", "2026-01-01", {"kg": 0})
    assert ("massa", 40.0) in [(m.grandezza, m.valore) for m in misure_valide([*prove, vuoto])["a"]]


def _misure_di_luca():
    giorno = date(2026, 11, 10)
    return [
        MisuraDok("a1", "statura", 1.79, "m", giorno, "p1"),
        MisuraDok("a1", "massa", 68.4, "kg", giorno, "p2"),
    ]


def test_la_copia_nell_anagrafica_aggiunge_senza_ripetere_e_senza_togliere():
    squadra = SquadraDok("t1", "Squadra di prova", "coach")
    luca = AtletaDok("a1", "Luca", "Bianchi", "A03", "M", date(2009, 5, 2), "Velocisti")
    prima = copia_da_dok(luca, _misure_di_luca(), squadra, date(2026, 12, 2), None, lambda: "abc123")
    copia = prima.atleta
    assert (copia.id, copia.nome, copia.sesso, copia.data_di_nascita, prima.nuove, prima.era_sul_pc) == (
        "abc123", "Bianchi Luca", "M", date(2009, 5, 2), 2, False,
    )  # fmt: skip
    assert (
        copia.dok.codice == "A03"
        and copia.dok.gruppo == "Velocisti"
        and copia.dok.copiato == date(2026, 12, 2)
    )
    assert all(m.metodo == METODO_DOK and m.id_dok for m in copia.misure)

    # Una misura messa a mano resta; ricopiando, solo quella nuova di Dok.
    copia.aggiungi(MisuraAtleta("massa", 68.0, "kg", date(2026, 12, 1), metodo="bilancia"))
    dopo = [*_misure_di_luca(), MisuraDok("a1", "massa", 69.5, "kg", date(2026, 11, 26), "p5")]
    assert [m.id_prova for m in misure_nuove(copia, dopo)] == ["p5"]
    seconda = copia_da_dok(luca, dopo, squadra, date(2026, 12, 3), copia, lambda: "mai")
    rifatta = seconda.atleta
    assert seconda.nuove == 1 and seconda.tolte == 0 and len(rifatta.misure) == 4 and rifatta.id == "abc123"
    assert len(copia.misure) == 3  # la copia di prima non cambia
    assert rifatta.valida("massa").valore == 68.0  # la più recente resta quella del 1° dicembre

    # Il file dell'atleta tiene il collegamento e il record di ogni misura.
    riletto = atleta_da_dict(json.loads(json.dumps(atleta_in_dict(rifatta))))
    assert riletto.dok == rifatta.dok and riletto.misure == rifatta.misure

    # In Dok la statura p1 si annulla (era sbagliata): ricopiando sparisce anche qui; la massa a mano resta.
    terza = copia_da_dok(luca, dopo[1:], squadra, date(2026, 12, 4), rifatta, lambda: "mai")
    assert terza.tolte == 1 and terza.nuove == 0
    assert {(m.grandezza, m.id_dok) for m in terza.atleta.misure} == {
        ("massa", "p2"), ("massa", "p5"), ("massa", ""),
    }  # fmt: skip

    # Un file riscritto da una versione vecchia ha perso il record: le misure «da Dok» non si ripetono.
    vecchio = atleta_da_dict({**atleta_in_dict(rifatta), "misure": [
        {k: v for k, v in misura_in_dict(m).items() if k != "id_dok"} for m in rifatta.misure
    ]})  # fmt: skip
    assert misure_nuove(vecchio, dopo) == []


def test_un_collegamento_rovinato_non_fa_sparire_l_atleta():
    base = atleta_in_dict(Atleta("m1", "Bianchi Luca"))
    assert atleta_da_dict({**base, "dok": {}}).dok is None
    assert atleta_da_dict({**base, "dok": "A03"}).dok is None


def test_un_atleta_messo_a_mano_con_lo_stesso_nome_diventa_la_copia():
    luca = AtletaDok("a1", "Luca", "Bianchi", "A03")
    a_mano = Atleta("m1", "Luca Bianchi")
    altro = Atleta("m2", "Verdi Sara")
    assert trova_sul_pc([a_mano, altro], luca) is a_mano
    assert trova_sul_pc([a_mano, Atleta("m3", "bianchi luca")], luca) is None  # due possibili: nessuno
    collegato = atleta_da_dict(atleta_in_dict(Atleta("m4", "Altro nome")) | {"dok": {"id": "a1"}})
    assert trova_sul_pc([a_mano, collegato], luca) is collegato

    # Due atleti di Dok con lo stesso nome: il nome non basta, nessuno dei due prende quello a mano.
    omonimo = AtletaDok("a7", "Luca", "Bianchi", "A07")
    assert trova_sul_pc([a_mano], luca, [luca, omonimo]) is None

    # Rifatto in Dok (un identificativo nuovo): stesso codice e stesso nome di uno che in Dok non c'è più.
    vecchio = atleta_da_dict(
        atleta_in_dict(Atleta("m5", "Bianchi Luca")) | {"dok": {"id": "vecchio", "codice": "A03"}}
    )
    assert trova_sul_pc([vecchio], luca, [luca]) is vecchio
    assert trova_sul_pc([vecchio], luca, [luca, AtletaDok("vecchio", "Luca", "Bianchi", "A03")]) is None
