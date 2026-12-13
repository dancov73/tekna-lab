"""Le corse a ostacoli: quanti ostacoli, quanto alti e a che distanza, per categoria e per gara.

La fonte è la FIDAL, «Disposizioni Generali 2026», pagina 31, tabella «Distanze ed altezze - corse ad
ostacoli» (letta il 17/11/2026): i numeri sono copiati così come sono scritti lì, in metri. Le altezze sono
al centimetro, come nella tabella. Servono a proporre l'altezza e la posizione degli ostacoli della scena
(`tva_core.oggetti`): si offrono, non si impongono, perché in allenamento altezze e distanze sono spesso
diverse.

Le chiavi delle gare finiscono nei file di sessione: una volta usate non si cambiano. Quando le norme
cambiano si aggiunge una tabella con il suo anno, senza toccare questa.
"""

from __future__ import annotations

from dataclasses import dataclass

FONTE = "FIDAL, Disposizioni Generali 2026, pagina 31"


@dataclass(frozen=True)
class GaraAOstacoli:
    chiave: str
    categoria: str
    """Come è scritta nella tabella: «Allievi», «Jun/Pro/Sen U»…"""
    metri: int
    ostacoli: int
    altezza_m: float
    al_primo_m: float
    """Dalla partenza al primo ostacolo."""
    fra_m: float
    """Da un ostacolo al successivo."""
    all_arrivo_m: float
    """Dall'ultimo ostacolo all'arrivo."""

    @property
    def nome(self) -> str:
        return f"{self.categoria} · {self.metri} hs"

    def dalla_partenza_m(self, numero: int) -> float | None:
        """A quanti metri dalla partenza sta l'ostacolo con quel numero (da 1); None se la gara non ne ha
        così tanti."""
        if not 1 <= numero <= self.ostacoli:
            return None
        return round(self.al_primo_m + (numero - 1) * self.fra_m, 2)


_TABELLA = (
    ("esordienti_a", "Esordienti A m/f", 40, 4, 0.50, 11.00, 6.00, 11.00),
    ("esordienti_a", "Esordienti A m/f", 50, 5, 0.50, 12.00, 7.00, 10.00),
    ("esordienti_a", "Esordienti A m/f", 55, 5, 0.50, 12.00, 7.00, 15.00),
    ("ragazzi", "Ragazzi/e", 50, 5, 0.60, 12.00, 7.50, 8.00),
    ("ragazzi", "Ragazzi/e", 55, 5, 0.60, 12.00, 7.50, 13.00),
    ("ragazzi", "Ragazzi/e", 60, 6, 0.60, 12.00, 7.50, 10.50),
    ("ragazzi", "Ragazzi/e", 200, 5, 0.60, 20.00, 35.00, 40.00),
    ("cadetti", "Cadetti", 50, 4, 0.84, 13.00, 8.50, 11.50),
    ("cadetti", "Cadetti", 55, 5, 0.84, 13.00, 8.50, 8.00),
    ("cadetti", "Cadetti", 60, 5, 0.84, 13.00, 8.50, 13.00),
    ("cadetti", "Cadetti", 100, 10, 0.84, 13.00, 8.50, 10.50),
    ("cadetti", "Cadetti", 300, 7, 0.76, 50.00, 35.00, 40.00),
    ("cadette", "Cadette", 50, 4, 0.76, 13.00, 8.00, 13.00),
    ("cadette", "Cadette", 55, 5, 0.76, 13.00, 8.00, 10.00),
    ("cadette", "Cadette", 60, 5, 0.76, 13.00, 8.00, 15.00),
    ("cadette", "Cadette", 80, 8, 0.76, 13.00, 8.00, 11.00),
    ("cadette", "Cadette", 300, 7, 0.76, 50.00, 35.00, 40.00),
    ("allievi", "Allievi", 50, 4, 0.91, 13.72, 9.14, 8.86),
    ("allievi", "Allievi", 55, 5, 0.91, 13.72, 9.14, 4.72),
    ("allievi", "Allievi", 60, 5, 0.91, 13.72, 9.14, 9.72),
    ("allievi", "Allievi", 110, 10, 0.91, 13.72, 9.14, 14.02),
    ("allievi", "Allievi", 400, 10, 0.84, 45.00, 35.00, 40.00),
    ("allieve", "Allieve", 50, 4, 0.76, 13.00, 8.50, 11.50),
    ("allieve", "Allieve", 55, 5, 0.76, 13.00, 8.50, 8.00),
    ("allieve", "Allieve", 60, 5, 0.76, 13.00, 8.50, 13.00),
    ("allieve", "Allieve", 100, 10, 0.76, 13.00, 8.50, 10.50),
    ("allieve", "Allieve", 400, 10, 0.76, 45.00, 35.00, 40.00),
    ("juniores_u", "Juniores U", 50, 4, 1.00, 13.72, 9.14, 8.86),
    ("juniores_u", "Juniores U", 55, 5, 1.00, 13.72, 9.14, 4.72),
    ("juniores_u", "Juniores U", 60, 5, 1.00, 13.72, 9.14, 9.72),
    ("juniores_u", "Juniores U", 110, 10, 1.00, 13.72, 9.14, 14.02),
    ("jun_pro_sen_u", "Jun/Pro/Sen U", 50, 4, 1.06, 13.72, 9.14, 8.86),
    ("jun_pro_sen_u", "Jun/Pro/Sen U", 55, 5, 1.06, 13.72, 9.14, 4.72),
    ("jun_pro_sen_u", "Jun/Pro/Sen U", 60, 5, 1.06, 13.72, 9.14, 9.72),
    ("jun_pro_sen_u", "Jun/Pro/Sen U", 110, 10, 1.06, 13.72, 9.14, 14.02),
    ("jun_pro_sen_u", "Jun/Pro/Sen U", 400, 10, 0.91, 45.00, 35.00, 40.00),
    ("jun_pro_sen_d", "Jun/Pro/Sen D", 50, 4, 0.84, 13.00, 8.50, 11.50),
    ("jun_pro_sen_d", "Jun/Pro/Sen D", 55, 5, 0.84, 13.00, 8.50, 8.00),
    ("jun_pro_sen_d", "Jun/Pro/Sen D", 60, 5, 0.84, 13.00, 8.50, 13.00),
    ("jun_pro_sen_d", "Jun/Pro/Sen D", 100, 10, 0.84, 13.00, 8.50, 10.50),
    ("jun_pro_sen_d", "Jun/Pro/Sen D", 400, 10, 0.76, 45.00, 35.00, 40.00),
    ("cad_all_jun_pro_sen", "Cad/All/Jun/Pro/Sen U/D", 200, 10, 0.76, 18.29, 18.29, 17.10),
)

GARE_A_OSTACOLI: tuple[GaraAOstacoli, ...] = tuple(
    GaraAOstacoli(f"fidal2026:{categoria}:{metri}", nome, metri, *resto)
    for categoria, nome, metri, *resto in _TABELLA
)
"""Nell'ordine della tabella."""

ALTEZZE_DI_GARA: tuple[float, ...] = tuple(sorted({gara.altezza_m for gara in GARE_A_OSTACOLI}))
"""Le altezze che la tabella usa, dalla più bassa: da offrire quando non si dice la gara."""

_PER_CHIAVE = {gara.chiave: gara for gara in GARE_A_OSTACOLI}


def gara_a_ostacoli(chiave: str | None) -> GaraAOstacoli | None:
    """La gara con quella chiave; None se non c'è (nessuna gara detta, o una tabella più recente)."""
    return _PER_CHIAVE.get(chiave) if chiave else None
