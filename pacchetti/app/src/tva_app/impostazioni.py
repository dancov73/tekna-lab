"""I numeri con la virgola ricordati fra una volta e l'altra."""

from __future__ import annotations

from PySide6.QtCore import QSettings


def decimale(chiave: str, altrimenti: float) -> float:
    """Il numero ricordato, o `altrimenti`. Con `type=float` Qt rilegge dal file solo sette cifre (0,2 torna
    0,20000000298): qui si legge il testo com'è scritto."""
    valore = QSettings().value(chiave, altrimenti)
    try:
        return float(valore)
    except (TypeError, ValueError):  # il file delle impostazioni è stato scritto a mano
        return altrimenti
