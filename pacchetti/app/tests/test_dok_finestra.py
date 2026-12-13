"""«Carica da Dok…» e «Aggiorna da Dok» nell'Anagrafica: entrare, scegliere, copiare. Un cliente di Dok
finto e atleti inventati: niente rete, niente portachiavi vero, l'anagrafica in una cartella di prova."""

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from tva_app import dialoghi
from tva_app import dok as dok_app
from tva_app.dialoghi import DialogoAnagrafica, nome_in_elenco
from tva_app.dok import CHIAVE_EMAIL, DialogoCaricaDaDok
from tva_core import METODO_DOK, Atleta, MisuraAtleta
from tva_io import carica_atleta, elenca_atleti, salva_atleta
from tva_io.dok import AtletaDok, ErroreDok, MisuraDok, SessioneDok, SquadraDok, SquadraLetta

SQUADRA = SquadraDok("t1", "Squadra di prova", "coach")
GIORNO = date(2026, 11, 10)


@pytest.fixture(scope="module")
def applicazione(tmp_path_factory):
    applicazione = QApplication.instance() or QApplication([])
    QApplication.setOrganizationName("tva-test")
    QSettings.setPath(
        QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("qt"))
    )
    QSettings().clear()
    return applicazione


def _squadra():
    atleti = [
        AtletaDok("a1", "Luca", "Bianchi", "A03", "M", date(2009, 5, 2), "Velocisti"),
        AtletaDok("a2", "Pietro", "Galli", "A09", "M", date(2008, 7, 2), "Ostacoli"),
        AtletaDok("a3", "Sara", "Verdi", "A12", "F", date(2010, 3, 14), "Velocisti"),
    ]
    misure = {
        "a1": [
            MisuraDok("a1", "statura", 1.79, "m", GIORNO, "p1"),
            MisuraDok("a1", "massa", 68.4, "kg", GIORNO, "p2"),
        ],
        "a2": [MisuraDok("a2", "lunghezza del piede", 0.275, "m", GIORNO, "p3")],
        "a3": [MisuraDok("a3", "statura", 1.64, "m", GIORNO, "p4")],
    }
    return SquadraLetta(SQUADRA, atleti, misure)


class DokFinto:
    """Al posto di `ClienteDok`: stessi metodi, nessuna rete."""

    def __init__(self, dentro=False):
        self.sessione = SessioneDok("x", "y", 9e9, "u1", "coach@esempio.it") if dentro else None
        self.letta = _squadra()
        self.uscito = False
        self.codici = []
        self.elenco_squadre = [SQUADRA]
        self.senza_portachiavi = False
        self.senza_rete = False

    def riprendi(self):
        if self.senza_rete:
            raise ErroreDok("Il cloud di Dok non risponde: controlla la rete e riprova.")
        return self.sessione

    def manda_codice(self, email):
        if "@" not in email:
            raise ErroreDok("Scrivi l'email con cui entri in Dok.")
        self.codici.append(email)

    def entra(self, email, codice):
        if codice != "12345678":  # come il progetto vero: 8 cifre
            raise ErroreDok("Il codice non va bene o è scaduto: chiedine un altro.")
        self.sessione = SessioneDok("x", "y", 9e9, "u1", email)
        return self.sessione

    def squadre(self):
        return list(self.elenco_squadre)

    def leggi_squadra(self, squadra):
        if squadra.id != SQUADRA.id:
            raise ErroreDok("Il cloud di Dok ha un problema: riprova fra poco.")
        return self.letta

    def esci(self):
        self.uscito, self.sessione = True, None


def _righe(dialogo):
    return {v.text(2): v for v in dialogo._voci()}


def test_si_entra_si_sceglie_e_si_carica(applicazione, tmp_path):
    cartella = tmp_path / "atleti"
    a_mano = Atleta("m1", "Luca Bianchi")  # messo a mano prima che ci fosse Dok
    a_mano.aggiungi(MisuraAtleta("massa", 68.0, "kg", date(2026, 12, 1), metodo="bilancia"))
    salva_atleta(a_mano, cartella)
    cliente = DokFinto()
    dialogo = DialogoCaricaDaDok(cliente, elenca_atleti(cartella), cartella)
    assert dialogo.pagine.currentIndex() == 0  # la prima volta: entrare

    dialogo.email.setText("coach@esempio.it")
    dialogo.manda.click()
    assert cliente.codici == ["coach@esempio.it"] and "posta" in dialogo.messaggio.text()
    assert QSettings().value(CHIAVE_EMAIL) == "coach@esempio.it"  # la prossima volta è già scritta
    dialogo.codice.setText("111111")
    dialogo.pulsante_entra.click()
    assert "scaduto" in dialogo.messaggio.text() and dialogo.pagine.currentIndex() == 0
    dialogo.codice.setText("12345678")
    dialogo.pulsante_entra.click()
    assert dialogo.pagine.currentIndex() == 1 and "Squadra di prova" in dialogo.chi.text()

    righe = _righe(dialogo)
    assert list(righe) == ["Bianchi Luca", "Galli Pietro", "Verdi Sara"]
    assert righe["Bianchi Luca"].text(5) == "c'è · 2 misure nuove"  # trovato per nome, senza le misure di Dok
    assert righe["Galli Pietro"].text(5) == "nuovo" and righe["Galli Pietro"].text(4) == "2008"
    assert not dialogo.carica.isEnabled()

    ostacoli = next(p for p in dialogo.gruppi.buttons() if p.text() == "Ostacoli")
    ostacoli.click()
    assert [r.text(2) for r in dialogo._voci() if not r.isHidden()] == ["Galli Pietro"]
    dialogo.tutti.click()  # tutti quelli in elenco: solo Galli
    dialogo.gruppi.buttons()[0].click()  # di nuovo tutti i gruppi
    dialogo.cerca.setText("a03")
    assert [r.text(2) for r in dialogo._voci() if not r.isHidden()] == ["Bianchi Luca"]
    righe["Bianchi Luca"].setCheckState(0, Qt.CheckState.Checked)
    dialogo.cerca.clear()
    assert dialogo.carica.text() == "Carica 2 atleti" and dialogo.scelti.text() == "2 scelti"

    dialogo.carica.click()
    assert dialogo.result() == DialogoCaricaDaDok.DialogCode.Accepted
    assert dialogo.riassunto == "2 atleti da Dok: 1 nuovo, 1 aggiornato, 3 misure nuove"
    atleti = {a.nome: a for a in elenca_atleti(cartella)}
    assert set(atleti) == {
        "Bianchi Luca",
        "Galli Pietro",
    }  # Luca non si è doppiato: è lo stesso, ora collegato
    luca = atleti["Bianchi Luca"]
    assert luca.id == "m1" and luca.dok.codice == "A03" and luca.data_di_nascita == date(2009, 5, 2)
    assert {(m.grandezza, m.metodo) for m in luca.misure} == {
        ("massa", "bilancia"), ("statura", METODO_DOK), ("massa", METODO_DOK),
    }  # fmt: skip
    assert nome_in_elenco(luca) == "Bianchi Luca   ·  Dok A03"


def test_carica_e_aggiorna_dall_anagrafica(applicazione, tmp_path, monkeypatch):
    cartella = tmp_path / "atleti"
    cliente = DokFinto(dentro=True)
    monkeypatch.setattr(dok_app, "cliente_dok", lambda: cliente)

    def scegli_verdi_e_carica(dialogo):
        assert dialogo.pagine.currentIndex() == 1  # già dentro: si va diretti alla squadra
        _righe(dialogo)["Verdi Sara"].setCheckState(0, Qt.CheckState.Checked)
        dialogo.carica.click()
        return dialogo.result()

    monkeypatch.setattr(DialogoCaricaDaDok, "exec", scegli_verdi_e_carica)
    anagrafica = DialogoAnagrafica(cartella, None)
    assert anagrafica.elenco.count() == 0
    anagrafica.da_dok.click()
    assert anagrafica.elenco.count() == 1 and anagrafica.elenco.item(0).text() == "Verdi Sara   ·  Dok A12"
    assert "1 atleta da Dok: 1 nuovo, 1 misura nuova" in anagrafica.esito.text()
    assert not anagrafica.riga_dok.isHidden() and "codice A12 · Velocisti" in anagrafica.testo_dok.text()
    assert anagrafica.misure.item(0, 4).text() == METODO_DOK

    # In Dok arriva una misura nuova: «Aggiorna da Dok» la porta, senza ripetere le altre.
    cliente.letta.misure["a3"].append(MisuraDok("a3", "massa", 52.4, "kg", date(2026, 11, 28), "p9"))
    anagrafica.aggiorna_dok.click()
    sara = carica_atleta(anagrafica.atleti[0].id, cartella)
    assert [m.id_dok for m in sara.misure] == ["p4", "p9"]
    assert anagrafica.esito.text() == "Verdi Sara aggiornato da Dok: 1 misura nuova."
    anagrafica.aggiorna_dok.click()
    assert anagrafica.esito.text() == "Verdi Sara aggiornato da Dok: 0 misure nuove."

    # Non c'è più in Dok: la copia resta com'è, se non si chiede di toglierla.
    detti = []

    def tieni(domanda):
        detti.append(domanda.text())
        next(b for b in domanda.buttons() if b.text() == "Tieni").click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", tieni)
    cliente.letta.atleti = cliente.letta.atleti[:2]
    anagrafica.aggiorna_dok.click()
    assert "non c'è più" in detti[0] and len(carica_atleta(sara.id, cartella).misure) == 2

    # Un atleta messo a mano non ha la riga «Da Dok».
    salva_atleta(Atleta("m9", "Ferri Marco"), cartella)
    anagrafica._ricarica("m9")
    assert anagrafica.riga_dok.isHidden() and anagrafica.elenco.currentItem().text() == "Ferri Marco"


def test_aggiorna_da_dok_chiede_di_entrare_se_la_sessione_non_c_e(applicazione, tmp_path, monkeypatch):
    cartella = tmp_path / "atleti"
    copia = Atleta("x1", "Verdi Sara")
    copia.dok = dialoghi.copia_da_dok(
        _squadra().atleti[2], [], SQUADRA, date(2026, 12, 1), copia, lambda: "x1"
    ).atleta.dok
    salva_atleta(copia, cartella)
    cliente = DokFinto(dentro=False)
    monkeypatch.setattr(dok_app, "cliente_dok", lambda: cliente)
    entrate = []

    def entra(dialogo):
        assert dialogo.solo_entra and dialogo.pagine.currentIndex() == 0
        dialogo.email.setText("coach@esempio.it")
        dialogo.codice.setText("12345678")
        dialogo.pulsante_entra.click()
        entrate.append(dialogo.result())
        return dialogo.result()

    monkeypatch.setattr(DialogoCaricaDaDok, "exec", entra)
    anagrafica = DialogoAnagrafica(cartella, "x1")
    anagrafica.aggiorna_dok.click()
    assert entrate == [DialogoCaricaDaDok.DialogCode.Accepted]
    assert [m.id_dok for m in carica_atleta("x1", cartella).misure] == ["p4"]


def test_si_esce_solo_da_questo_pc(applicazione, tmp_path):
    cliente = DokFinto(dentro=True)
    dialogo = DialogoCaricaDaDok(cliente, [], tmp_path)
    assert dialogo.pagine.currentIndex() == 1
    esci = next(p for p in dialogo.findChildren(dialoghi.QPushButton) if p.text() == "Esci da questo PC")
    esci.click()
    assert cliente.uscito and dialogo.pagine.currentIndex() == 0 and "uscito" in dialogo.messaggio.text()


def test_invio_carica_e_non_esce(applicazione, tmp_path):
    from PySide6.QtTest import QTest

    cliente = DokFinto(dentro=True)
    dialogo = DialogoCaricaDaDok(cliente, [], tmp_path)
    dialogo.show()
    assert dialogo.carica.isDefault() and dialogo.focusWidget() in (None, dialogo.cerca)
    _righe(dialogo)["Galli Pietro"].setCheckState(0, Qt.CheckState.Checked)
    QTest.keyClick(dialogo, Qt.Key.Key_Return)
    assert not cliente.uscito and dialogo.result() == DialogoCaricaDaDok.DialogCode.Accepted
    assert [a.nome for a in dialogo.caricati] == ["Galli Pietro"]


def test_senza_rete_lo_dice_e_un_account_senza_squadra_esce(applicazione, tmp_path):
    cliente = DokFinto(dentro=True)
    cliente.senza_rete = True
    dialogo = DialogoCaricaDaDok(cliente, [], tmp_path)
    assert dialogo.pagine.currentIndex() == 0 and "non risponde" in dialogo.messaggio.text()

    cliente = DokFinto(dentro=True)
    cliente.elenco_squadre = []
    dialogo = DialogoCaricaDaDok(cliente, [], tmp_path)
    assert cliente.uscito and dialogo.pagine.currentIndex() == 0
    assert "nessuna squadra" in dialogo.messaggio.text()


def test_una_squadra_che_non_si_legge_lascia_la_tendina_dov_era(applicazione, tmp_path):
    cliente = DokFinto(dentro=True)
    cliente.elenco_squadre = [SQUADRA, SquadraDok("t2", "Seconda", "coach")]
    dialogo = DialogoCaricaDaDok(cliente, [], tmp_path)
    assert dialogo.scelta_squadra.count() == 2
    dialogo.scelta_squadra.setCurrentIndex(1)
    assert dialogo.scelta_squadra.currentIndex() == 0 and "problema" in dialogo.stato.text()
    assert "Squadra di prova" in dialogo.chi.text()


def test_due_omonimi_in_dok_non_si_confondono(applicazione, tmp_path):
    cartella = tmp_path / "atleti"
    salva_atleta(Atleta("m1", "Rossi Marco"), cartella)
    cliente = DokFinto(dentro=True)
    cliente.letta = SquadraLetta(
        SQUADRA,
        [AtletaDok("d1", "Marco", "Rossi", "A01"), AtletaDok("d2", "Marco", "Rossi", "A02")],
        {"d1": [MisuraDok("d1", "statura", 1.70, "m", GIORNO, "q1")],
         "d2": [MisuraDok("d2", "statura", 1.80, "m", GIORNO, "q2")]},
    )  # fmt: skip
    dialogo = DialogoCaricaDaDok(cliente, elenca_atleti(cartella), cartella)
    assert {v.text(5) for v in dialogo._voci()} == {"nuovo"}  # il nome non basta: nessuno dei due «c'è»
    dialogo.tutti.click()
    dialogo.carica.click()
    atleti = elenca_atleti(cartella)
    assert len(atleti) == 3  # quello a mano e i due di Dok, ognuno con la sua misura
    assert sorted(a.dok.codice for a in atleti if a.dok) == ["A01", "A02"]


def test_chi_non_c_e_piu_in_dok_si_toglie_solo_se_lo_si_chiede(applicazione, tmp_path, monkeypatch):
    cartella = tmp_path / "atleti"
    cliente = DokFinto(dentro=True)
    monkeypatch.setattr(dok_app, "cliente_dok", lambda: cliente)
    copia = dialoghi.copia_da_dok(_squadra().atleti[2], [], SQUADRA, GIORNO, None, lambda: "x1").atleta
    salva_atleta(copia, cartella)
    cliente.letta.atleti = cliente.letta.atleti[:2]  # in Dok Sara non c'è più
    scelte = []

    def rispondi(testo):
        def exec_(domanda):
            scelte.append(domanda.text())
            next(b for b in domanda.buttons() if b.text() == testo).click()
            return 0

        return exec_

    monkeypatch.setattr(dialoghi.QMessageBox, "exec", rispondi("Tieni"))
    anagrafica = DialogoAnagrafica(cartella, "x1")
    anagrafica.aggiorna_dok.click()
    assert "non c'è più" in scelte[0] and carica_atleta("x1", cartella).nome == "Verdi Sara"
    assert "resta com'è" in anagrafica.esito.text()

    monkeypatch.setattr(dialoghi.QMessageBox, "exec", rispondi("Togli da questo PC"))
    anagrafica.aggiorna_dok.click()
    assert elenca_atleti(cartella) == [] and "tolta" in anagrafica.esito.text()
