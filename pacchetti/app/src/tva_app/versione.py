"""Il nome e il numero di versione del programma: scritti qui e in nessun altro posto.

Si leggono nel titolo della finestra, in fondo alla prima pagina e in «Informazioni»; l'installatore li
prende da qui per il nome del suo file.
"""

NOME = "Tekna Lab"
VERSIONE = "0.1 beta 2"
"""0.1 beta 1, beta 2… fino a 0.1; poi 0.1.1, 0.1.2 per le correzioni e 0.2 per le funzioni nuove."""
NOME_E_VERSIONE = f"{NOME} {VERSIONE}"
DI_PROVA = "beta" in VERSIONE
