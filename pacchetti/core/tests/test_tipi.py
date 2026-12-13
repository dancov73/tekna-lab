from tva_core import (
    ANALISI_LIBERA,
    GRUPPI_DI_ANALISI,
    TIPI_DI_ANALISI,
    nome_del_tipo,
    tipo_di_analisi,
)


def test_l_elenco_dei_tipi_e_quello_deciso():
    chiavi = [tipo.chiave for tipo in TIPI_DI_ANALISI]
    assert len(chiavi) == len(set(chiavi)) == 13
    assert GRUPPI_DI_ANALISI == ("Corsa", "Salti", "Lanci", "Corpo e posizione", "Senza un tipo")
    assert [t.chiave for t in TIPI_DI_ANALISI if t.gruppo == "Salti"] == ["lungo_triplo", "alto", "asta"]
    assert [t.chiave for t in TIPI_DI_ANALISI if t.gruppo == "Lanci"] == ["giavellotto", "lanci_in_pedana"]


def test_per_ora_si_scelgono_blocchi_corsa_ostacoli_lungo_e_analisi_libera():
    pronti = [tipo for tipo in TIPI_DI_ANALISI if tipo.pronto]
    assert [tipo.chiave for tipo in pronti] == [
        "blocchi",
        "corsa",
        "ostacoli",
        "lungo_triplo",
        ANALISI_LIBERA,
    ]
    assert all(tipo.serve for tipo in pronti)  # di un tipo che si sceglie si dice che cosa serve


def test_un_tipo_si_trova_dalla_chiave_e_uno_sconosciuto_non_rompe_niente():
    assert tipo_di_analisi("blocchi").nome == "Partenza dai blocchi"
    assert nome_del_tipo(ANALISI_LIBERA) == "Analisi libera"
    assert tipo_di_analisi("biathlon") is None
    assert nome_del_tipo("biathlon") == "biathlon"  # di un programma più recente: si mostra la chiave
