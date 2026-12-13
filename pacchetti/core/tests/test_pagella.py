"""La pagella della rete: la scelta dei fotogrammi di prova e i conti, con punti inventati."""

import numpy as np
import pytest

from tva_core.corpo import DA_HALPE26
from tva_core.pagella import (
    PEGGIORI,
    calcola_pagella,
    parte_del_corpo,
    punti_in_ordine,
    scegli_fotogrammi,
)


def test_i_punti_della_pagella_sono_quelli_della_rete_dal_piede_alla_testa():
    ordine = punti_in_ordine()
    assert set(ordine) == set(DA_HALPE26.values())  # né uno di più né uno di meno
    assert ordine[:4] == ["punta dx", "punta sx", "metatarso dx", "metatarso sx"]
    assert ordine[-1] == "vertice"
    assert parte_del_corpo("metatarso sx") == "piede" and parte_del_corpo("polso dx") == "braccio"
    assert parte_del_corpo("vertice") == "testa" and parte_del_corpo("naso") == ""


def test_i_fotogrammi_di_prova_sono_a_caso_ma_sparsi_su_tutta_la_prova():
    candidati = list(range(100, 500))
    scelti = scegli_fotogrammi(candidati, 20, generatore=np.random.default_rng(3))
    assert len(scelti) == 20 and scelti == sorted(set(scelti))
    # Uno per ogni ventesimo della prova: mai due nello stesso tratto, mai un tratto vuoto.
    assert [(f - 100) // 20 for f in scelti] == list(range(20))
    # A caso: con un altro seme escono altri fotogrammi.
    assert scegli_fotogrammi(candidati, 20, generatore=np.random.default_rng(4)) != scelti
    # Aggiungendone, quelli già scelti non tornano.
    altri = scegli_fotogrammi(candidati, 10, scelti, np.random.default_rng(5))
    assert len(altri) == 10 and not set(altri) & set(scelti)
    # Se i candidati sono pochi, si prendono tutti.
    assert scegli_fotogrammi([4, 2, 9], 20) == [2, 4, 9]
    assert scegli_fotogrammi([4, 2, 9], 20, gia=[2, 4, 9]) == []


_TUOI = {
    10: {"punta dx": (100.0, 200.0), "polso sx": (50.0, 80.0)},
    20: {"punta dx": (110.0, 200.0), "polso sx": (60.0, 80.0)},
    30: {"punta dx": (120.0, 200.0)},
    40: {"naso": (1.0, 1.0)},  # non è un punto della pagella: il fotogramma non conta
}
_RETI = {
    "piccola": {
        10: {"punta dx": (103.0, 204.0, 0.9), "polso sx": (50.0, 70.0, 0.4)},  # 5 px, 10 px
        20: {"punta dx": (110.0, 201.0, 0.9)},  # 1 px; il polso non l'ha trovato
        30: {"punta dx": (120.0, 202.0, 0.9)},  # 2 px
    },
    "grande": {
        10: {"punta dx": (100.0, 201.0, 0.9), "polso sx": (50.0, 78.0, 0.8)},  # 1 px, 2 px
        20: {"punta dx": (110.0, 200.0, 0.9), "polso sx": (60.0, 81.0, 0.8)},  # 0 px, 1 px
        # nel fotogramma 30 non ha ancora girato
    },
}


def _pagella(distanze=None):
    return calcola_pagella(_TUOI, _RETI, distanze)


def test_l_errore_di_ogni_punto_per_ogni_rete_sugli_stessi_fotogrammi():
    pagella = _pagella()
    assert pagella.unita == "px" and pagella.reti == ("piccola", "grande")
    assert pagella.punti == ("punta dx", "polso sx")
    # La grande non ha ancora girato nel fotogramma 30: si confrontano solo il 10 e il 20.
    assert pagella.fotogrammi == 3 and pagella.confrontati == 2
    punta = pagella.voce("punta dx", "piccola")
    assert punta.media == pytest.approx((5 + 1) / 2) and (punta.misurati, punta.mancati) == (2, 0)
    assert [s.frame for s in punta.peggiori] == [10, 20] and len(punta.peggiori) <= PEGGIORI
    polso = pagella.voce("polso sx", "piccola")
    assert polso.media == pytest.approx(10) and (polso.misurati, polso.mancati) == (1, 1)
    grande = pagella.voce("punta dx", "grande")
    assert grande.media == pytest.approx(0.5) and (grande.misurati, grande.mancati) == (2, 0)
    assert pagella.segnati("punta dx") == 2 and pagella.segnati("polso sx") == 2
    assert pagella.in_tutto("piccola") == pytest.approx((5 + 1 + 10) / 3)
    assert pagella.mancati("piccola") == 1 and pagella.mancati("grande") == 0
    # Con la piccola sola, entra anche il fotogramma 30.
    sola = calcola_pagella({f: p for f, p in _TUOI.items()}, {"piccola": _RETI["piccola"]})
    assert sola.confrontati == 3 and sola.voce("punta dx", "piccola").media == pytest.approx((5 + 1 + 2) / 3)
    assert sola.segnati("punta dx") == 3 and sola.segnati("polso sx") == 2


def test_vince_la_rete_che_perde_il_punto_meno_volte_poi_quella_che_sbaglia_meno():
    pagella = _pagella()
    assert pagella.migliore("punta dx") == "grande"  # nessuna delle due l'ha perso: sbaglia meno la grande
    # Sul polso la piccola l'ha perso una volta: vince la grande, anche se la piccola…
    assert pagella.migliore("polso sx") == "grande"
    # …e la grande vince anche se dove la piccola l'ha trovato era più precisa.
    precisa = calcola_pagella(
        {1: {"polso sx": (0.0, 0.0)}, 2: {"polso sx": (0.0, 0.0)}},
        {
            "piccola": {1: {"polso sx": (0.0, 0.5, 1)}, 2: {}},
            "grande": {1: {"polso sx": (0.0, 3.0, 1)}, 2: {"polso sx": (0.0, 3.0, 1)}},
        },
    )
    assert precisa.migliore("polso sx") == "grande"
    assert (
        calcola_pagella({1: {"polso sx": (0.0, 0.0)}}, {"sola": {1: {"polso sx": (0, 1, 1)}}}).migliore(
            "polso sx"
        )
        is None
    )  # con una rete sola non c'è una migliore


def test_in_metri_con_la_distanza_sul_piano():
    in_metri = _pagella(lambda punto, a, b: np.hypot(*(a - b).T) / 100)  # 100 px al metro
    assert in_metri.unita == "m"
    assert in_metri.voce("polso sx", "piccola").media == pytest.approx(0.10)


def test_senza_niente_da_confrontare():
    vuota = calcola_pagella({}, {})
    assert vuota.punti == () and vuota.fotogrammi == 0 and vuota.in_tutto("rete") is None
    solo_tuoi = calcola_pagella({5: {"punta dx": (1.0, 2.0)}}, {"rete": {}})
    voce = solo_tuoi.voce("punta dx", "rete")
    assert voce.media is None and (voce.misurati, voce.mancati) == (0, 0)  # non ha ancora girato lì
    assert solo_tuoi.fotogrammi == 1 and solo_tuoi.confrontati == 0 and solo_tuoi.segnati("punta dx") == 0
