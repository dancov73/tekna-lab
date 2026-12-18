# Tekna Lab

Software desktop per l'analisi 2D di video e sensori dello sprint, modulo di K3IRON. Fino al 4 novembre
2026 si chiamava Tekna Videoanalisi: la sigla `tva` dei pacchetti e dei file di sessione viene da lì.
Il manuale completo del programma è in `tekna-lab-manuale.md`, una guida breve in inglese in
`tekna-lab-quick-guide.md`, le novità di ogni versione in `CHANGELOG.md`.

Il lavoro di tutti i giorni sta in un repository privato; in quello pubblico c'è una copia del codice per ogni
versione uscita.

## Struttura

Workspace `uv` con sei pacchetti in `pacchetti/`. Le dipendenze vanno solo verso `core`
e sono verificate da import-linter; `modello` non dipende da nessuno, perché il suo motore gira con un
altro Python.

| Pacchetto | Contenuto |
|---|---|
| `tva_core` | Modello e calcoli: tempo, provenienza, sorgenti, tracce, agganci, sessione, calibrazione, misure, centro di massa, forze, sincronizzazione delle camere, anagrafica, tipi di analisi, oggetti della scena e i loro numeri da riprendere («Come l'ultima volta»), camera nello spazio, corse a ostacoli (tabella FIDAL). Solo NumPy. |
| `tva_io` | Importatore video, lettore di frame esatti, proxy, salvataggio della sessione, segnali (CSV generico, WitMotion .wplay), anagrafica, dispositivi e scene ricordate su disco, modelli della rete del corpo. |
| `tva_vision` | Algoritmi sulle immagini: inseguimento dei punti, marker, profilo ottico, punti del corpo con una rete già addestrata (RTMPose, con onnxruntime). |
| `tva_acquisizione` | Acquisizione dal vivo (vuoto). |
| `tva_modello` | Il modello dell'atleta, scheletro e muscoli: lo scambio di file con il motore (numeri e scena per il 3D), la preparazione dei punti, i nomi dei muscoli, le forme delle ossa, l'esportazione in glTF per i programmi 3D, lo scaricamento dei file del modello, il modello completo con le braccia di MoBL-ARMS costruito sul PC, e il motore che usa OpenSim in un programma a parte. |
| `tva_app` | Interfaccia PySide6: tipo di analisi scelto all'apertura, passo Scena (calibrazione con i riferimenti messi sul video), più camere, punti, misure, eventi e momenti chiave, oggetti della scena (linea, blocchi, ostacoli, asse di battuta; sagome da trascinare sul video, «Come l'ultima volta»), cronometri, forze e passi, segnali, muscoli del modello e vista 3D, riproduzione. |

## Avvio

```bash
uv run tva                      # finestra vuota: File → Apri video
uv run tva percorso/video.mp4   # apre direttamente un video
uv run tva sessione.tva.json    # riapre una sessione salvata
strumenti/installa-menu.sh      # voce nel menu del desktop (log in ~/.cache/tva/tva.log)
```

## Installatori

`strumenti/pacchetto/costruisci.py` fa il programma da installare, per il sistema su cui gira: PyInstaller
raccoglie Python, le librerie e OpenSim in una cartella, il programma costruito si collauda da solo
(`--collaudo`), poi diventa un installatore: un `.exe` su Windows (con Inno Setup 6), un `.deb` su Linux, per
Ubuntu 22.04, Mint 21, Debian 12 e successivi.

```bash
uv sync --extra opensim --group pacchetto
uv run --no-sync python strumenti/pacchetto/costruisci.py            # in dist/
uv run --no-sync python strumenti/pacchetto/costruisci.py --codice   # il codice, da dare insieme
```

Quelli da dare agli altri si costruiscono su GitHub, uno per sistema: Actions → Installatori → Run workflow.
Nel pacchetto ci sono due programmi, Tekna Lab e il motore dei muscoli, che usa OpenSim per conto suo, e la
cartella `licenze` con i testi delle parti fatte da altri. Non ci sono i pesi della rete, il modello di Pose2Sim
e le braccia MoBL-ARMS: si scaricano dal programma o a mano, come sempre.

## Lingua e versione

Il programma parla italiano e inglese: la prima volta secondo la lingua del computer, poi come si sceglie in
fondo alla prima pagina o dal menu ≡; `TVA_LINGUA=en uv run tva` lo apre in inglese per una volta. Il numero di
versione sta solo in `pacchetti/app/src/tva_app/versione.py`. Le traduzioni sono in `pacchetti/app/src/tva_app/risorse/lingue/en.json`, e `strumenti/lingua.py mancano`
dice quelle che mancano.

Comandi: ← → un frame, Maiusc+← → dieci frame, PagSu/PagGiù cento, Home/Fine, ↑ ↓ punto da
toccare, clic sul frame per il tap (solo quando l'indicatore dice ORIGINALE), Canc per togliere
il punto nel frame. Rotella per scorrere i frame (Maiusc+rotella: dieci), Ctrl+rotella (o due dita
sul trackpad, o + e −) per lo zoom a passi piccoli, barra spaziatrice tenuta giù, tasto destro o
centrale per trascinare l'immagine, «segui l'atleta» per tenerlo al centro,
0 per tornare all'immagine intera; lo zoom resta cambiando frame. La striscia fra video e pannello
apre e chiude i pezzi della finestra (F2–F6, F10 solo il video); «Sul video» spegne a gruppi quello
che c'è disegnato sopra (1–9, O tutto).
Un clic su un punto già messo lo sceglie, trascinandolo lo si sposta (è un nuovo tap), Canc lo
toglie dal frame; Ctrl+clic tocca il punto corrente anche sopra un altro punto.
Maiusc+clic per un punto nascosto (stimato, *Dedotto*). Nel pannello si sceglie il modello del
centro di massa e si può mostrare o nascondere il centro di massa e la sua linea verticale.
Nella scheda *Misure* si definiscono misure libere (distanze, distanza punto-retta, angoli tra
rette, inclinazioni) che si ricalcolano in ogni frame; "Tabella…" le mostra frame per frame e le
esporta in CSV. Nella scheda *Punti*, "Nuovo punto libero…" aggiunge punti fuori dal corpo, mobili
o fissi (toccati una volta, validi in tutti i frame con la camera ferma).
Con "Visibilità…" si decide per quanto un punto, una misura, il centro di massa o gli eventi
restano visibili dopo il loro frame: sempre, per N frame, per N secondi, fino a un evento, mai.
Fuori dal loro frame sono disegnati sbiaditi e non entrano nei calcoli.
Nel passo *Scena*, scheda *Camera e piani*, si fa la calibrazione di scena (piano della corsa o
terreno), prima di sincronizzare e di segnare: per ogni riferimento si scrivono x e y in metri (sul
terreno x e z: gli assi sono quelli dell'ISB, x avanti, y in alto, z verso la destra dell'atleta) e lo
si mette con un clic sul video. Le misure passano in centimetri e la "griglia di verifica" mostra
il piano calibrato sul video. Nella stessa scheda stanno verso di corsa, profilo ottico e camera
nello spazio; nella scheda *Oggetti* gli oggetti della scena.
Per seguire un punto (un marker o un punto ben contrastato): toccalo in un frame, poi "Segui ▶" o
"◀ Segui" nella scheda *Punti*. Si ferma quando lo perde o davanti a un tuo tap, che non viene mai
sovrascritto.
Con "Marker…" (scheda *Punti*) si definiscono i marker da riconoscere: adesivi colorati,
catarifrangenti, ArUco stampati (con il foglio da stampare). Un tap vicino a un marker si aggancia
al suo centro, "Segui" da un marker segue il marker, "Riconosci ArUco" assegna ai punti i codici
associati in tutto il video.
In cima alla scheda *Punti*, "Riconosci i punti del corpo" fa proporre 21 punti per fotogramma a una
rete già addestrata (RTMPose), in sottofondo e su una o più camere. I modelli (71 MB) non stanno nel
repository: si scaricano la prima volta, dopo una conferma, in `~/.local/share/tva/modelli`. I tuoi
tap non vengono mai sovrascritti; i tratti che non tornano si controllano uno per uno. Se nel video
c'è più di una persona il programma le contorna e chiede di cliccare sull'atleta (o di trascinare un
riquadro attorno a lui, anche con "Indica sul video…"): la rete segue solo lui, e se lo perde non
passa a un'altra figura.
Un clic su un punto del video apre il riquadro delle sue frecce: velocità e accelerazione dal suo
movimento (lisciato), forza sul centro di massa. I sensori si mettono sul corpo con un clic, dal
riquadro «Sensori» sul video: si legano al segmento più vicino e lo seguono. Il riepilogo è nella
scheda *Vettori* del passo Analizza, le curve sotto il video.
Gli IMU con il giroscopio si allineano da soli («reset»): da un secondo in cui l'atleta sta fermo in
piedi e dal movimento che segue il programma capisce com'è montato ogni sensore, ne mostra
l'inclinazione con una barretta sul video e la confronta con quella dello stesso pezzo di corpo
ricavata dai punti. Nelle registrazioni serve quel secondo fermo in piedi, prima di mettersi in posizione.
Con il sensore di un piede allineato, contatti e stacchi si trovano dal tratto quieto del piede a terra,
con la frenata a ogni appoggio. La durata si tara da sola: ogni appoggio di cui si segnano a mano
contatto e stacco, salvando, entra in un file di soli numeri nella cartella dati dell'utente
(`~/.local/share/tva/taratura`), mai nel repository.
Con il motore OpenSim installato (`uv sync --extra opensim`) nel passo Analizza c'è la scheda *Muscoli*:
dai punti del corpo, sul piano di moto calibrato, un programma a parte adatta all'atleta un modello con
scheletro e muscoli e gli fa seguire il movimento. L'elenco parte dai muscoli del tipo di analisi (i primi
sei nei grafici; «Cambia la lista del tipo…» li cambia su questo PC), e si scelgono gli altri e il lato da
mostrare: le curve
(di quanto ogni muscolo è più lungo che in piedi) compaiono sotto il video, con il massimo di ogni ciclo
del passo. I numeri che contano per il tipo di analisi stanno anche nella scheda del tipo, e «Ingrandisci…»
apre la finestra «Muscoli e angoli»: curve grandi, velocità di allungamento, angoli del modello, tabella dei
massimi, CSV. Con «Vista 3D · accanto al video» lo scheletro con i muscoli compare accanto al video, si
ruota e segue il fotogramma: fuori dal piano della corsa mostra il modello, non una misura. «Sopra il
video» lo disegna sull'atleta, per vedere se combacia; «Esporta per Blender…» scrive la scena in un file
glTF (`.glb`) con le ossa e i muscoli che si muovono. I file del modello (di Pose2Sim, 27 MB) non stanno nel repository: si scaricano la prima
volta, dopo una conferma, in `~/.local/share/tva/opensim/modello`. Le braccia con i loro muscoli vengono da
MoBL-ARMS, che il coach scarica da SimTK con un account: «Scegli il file delle braccia…» costruisce sul PC
il modello completo (412 muscoli, in `~/.local/share/tva/opensim/completo`). Il risultato si salva accanto alla
sessione (`.tva.modello.npz`). Vale solo nel piano della corsa, ed è provato solo su dati inventati.
Nel menu *Atleti* c'è l'anagrafica: dati biometrici e misure di ogni genere, datate, in un file
per atleta nella cartella dati dell'utente (`~/.local/share/tva/atleti`), mai nel repository.
Nella scheda *Forze*, con la massa dell'atleta, la calibrazione del piano di moto e gli eventi di
contatto e stacco, si ottiene la forza media di ogni appoggio (dedotta, con incertezza), il
controllo di g nei voli e una freccia sul piede.
Con File → Aggiungi segnale… si importa un sensore (IMU, encoder, cella di carico…) da CSV o TXT:
la finestra propone la mappa delle colonne (tempo, unità, assi), che si conferma e si salva come
profilo del dispositivo. Le curve compaiono sotto il video; nel passo *Sincronizza* si scelgono i
canali e si sincronizza il sensore con un evento comune (lampo, impatto): frame corrente ↔ istante
cliccato nel segnale. Le registrazioni dell'app WitMotion si importano dal file .wplay della
cartella WitMotionRecord, senza mappa: è la registrazione grezza del Bluetooth, più affidabile del .txt.
Nel menu *Dispositivi* c'è la libreria dei profili ottici: si riprende una scacchiera o un
pannello ChArUco stampato (anche da "Bersaglio da stampare…") con lo stesso telefono e la stessa
modalità delle analisi, e il programma stima la distorsione dell'obiettivo. "Usa per questo video"
la applica ai punti: calibrazione, misure e forze.
Ritaglio delle tracce: se una registrazione comincia troppo presto o finisce troppo tardi (i sensori
partiti prima del video, il video partito prima della corsa), nel passo *Sincronizza* "Ritaglia le
tracce…" mostra tutta la registrazione e la taglia via, per il video, i sensori o tutte le tracce
("Comincia qui", "Finisci qui", o le maniglie delle corsie). Da lì in poi si lavora solo su quello che
resta: linea del tempo, grafici, calcoli, video esportato. I file non si toccano e il ritaglio si
toglie quando si vuole. Dal montaggio, tolti i tempi morti prima e dopo, "Lavora solo su questo" fa lo
stesso ritaglio in un colpo.
Riproduzione: ▶ (o barra spaziatrice) con velocità da 1× a 1/32× del tempo reale, calcolata dai
tempi veri dei frame; ciclo su tutto il video o su un tratto (⇤ ⇥ ↔).
Più camere lungo la pista: File → Aggiungi video alla sessione, poi "Camere…" accanto al cursore.
Calibra ogni camera nel passo *Scena* con le coordinate della pista (x dalla partenza) e sincronizzale dalla zona in cui
si sovrappongono (punti seguiti in tutte e due) o da un evento comune. La tabella delle misure, con
"tutte le camere", unisce misure, posizioni e velocità su tutto il tratto. Forze, cronometri e la
tabella dei passi (scheda *Forze* → "Tabella dei passi…") usano gli eventi di tutte le camere
sincronizzate: un contatto segnato da due camere nella zona comune conta una volta, e se le camere
non sono d'accordo lo si segnala. Nella scheda *Punti*, "Riprendi dalle altre camere" riprende nella
camera corrente i punti seguiti nelle altre (sul marker, se c'è) e li segue.
Nella scheda *Cronometri* si mettono sul video uno o più cronometri: partono da un fotogramma o da
un evento (anche a ogni sua occorrenza, per esempio da ogni contatto allo stacco) e si fermano a un
fotogramma, a un evento o mai. "Cronometro da qui" ne crea uno che parte dal frame corrente; con
"momento chiave…" (tasto M, scheda *Eventi*) si segnano eventi con etichetta libera, come "sparo".

Con due schermi, *Scena a parte* (barra alta) stacca il video con gli strumenti e le altre viste in una
finestra sua: su uno schermo si guarda e si segna, sull'altro restano passi, pannello, grafici e linea del
tempo. Chiuderla la riporta al suo posto.

I comandi più usati hanno anche un pulsante, nella barra sotto il menu (Apri video, Salva sessione,
Momento chiave, ◀ Segno e Segno ▶, Salva immagine, Togli punto, Zoom intero) e nel menu *Modifica*;
accanto a ▶ ci sono -10, -1, +1, +10 frame. Passando sopra un pulsante si legge la sua scorciatoia.
Sotto il video la linea del tempo mostra gli eventi: contatti in verde, stacchi in arancione,
momenti chiave in giallo (tasto M per segnarne uno nel frame corrente). Un clic vicino a un segno
porta al suo frame, Ctrl+→ e Ctrl+← passano da un segno all'altro.
"Cosa vedere" sceglie le sue righe. Ogni cosa sul video (misure, centro di massa, frecce, disegni) ha la sua riga, e
lì si sceglie quando si vede: sempre, nell'appoggio, intorno a un evento o a un fotogramma per quanti fotogrammi si
vuole, o a tratti.
"Esporta il video…" (Ctrl+Maiusc+R) fa un MP4, anche rallentato a piacere, dal 2 al 100% del tempo vero; dal
"Montaggio" ogni pezzo può avere la sua velocità.
File → "Salva immagine del frame…" (Ctrl+E) salva il frame a piena risoluzione con i disegni come
a schermo; "Salva immagine senza disegni…" (Ctrl+Maiusc+E) solo il frame. Le immagini mostrano
l'atleta: vanno trattate come i video.

Il proxy per la navigazione viene generato in background nella cache dell'utente
(`~/.cache/tva/proxy`): contiene immagini degli atleti e va trattato come i video.

## Sviluppo

```bash
uv sync                     # con il motore dei muscoli: uv sync --extra opensim
uv run pytest
uv run ruff check .
uv run lint-imports
```

`uv sync` senza `--extra opensim` toglie OpenSim dall'ambiente: la scheda *Muscoli* sparisce e le prove
del motore vero vengono saltate.

## Campioni reali

I video reali ritraggono atleti, spesso minorenni: **non entrano mai nel repository**
(`.gitignore` esclude i file video). Stanno in una cartella privata indicata dalla variabile
`TEKNA_CAMPIONI`; senza, i test che li usano vengono saltati.

```bash
TEKNA_CAMPIONI="percorso/della/cartella" uv run pytest
```

## Licenza

Tekna Lab — Copyright © 2026 Daniele Covino (K3IRON).

Tekna Lab è software libero: chiunque può usarlo, studiarlo, modificarlo e passarlo ad altri secondo la
GNU General Public License, versione 3 o, a scelta, una versione successiva (decisione del 12/12/2026). Chi
distribuisce una versione modificata deve pubblicarne il codice con la stessa licenza. Il testo completo è
nel file `LICENSE`. La nota in inglese, come la vuole la licenza:

```
Tekna Lab is free software: you can redistribute it and/or modify it under the terms of the GNU General
Public License as published by the Free Software Foundation, either version 3 of the License, or (at your
option) any later version.

Tekna Lab is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the
implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License
for more details.
```

Il pacchetto `tva_modello` (il motore del modello dell'atleta, che gira come programma a parte con OpenSim e
non usa gli altri pacchetti) ha la licenza Apache 2.0, in `pacchetti/modello/LICENSE`: OpenSim porta con sé
librerie (Ipopt, EPL 2.0) che con la GPL non vanno d'accordo.

Quello che Tekna Lab usa e non è suo, con le sue licenze: Qt e PySide6 (LGPL 3), FFmpeg con x264 e x265
dentro PyAV (GPL), OpenCV (Apache 2.0, con FFmpeg LGPL), ONNX Runtime (MIT), NumPy (BSD), OpenSim e Simbody
(Apache 2.0), il carattere Rubik (SIL OFL 1.1, in `pacchetti/app/src/tva_app/risorse/caratteri`). Non fanno
parte del programma e ognuno li scarica da sé: i pesi della rete RTMPose (OpenMMLab non ne dichiara la
licenza; alcune raccolte di immagini da cui nascono vietano l'uso commerciale), il modello di Pose2Sim (BSD 3)
e le braccia MoBL-ARMS (solo uso non commerciale; vanno citati Saul e altri 2015 e McFarland e altri 2019).

