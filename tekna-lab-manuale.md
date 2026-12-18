# Tekna Lab — Manuale

Descrizione completa del programma: cosa fa, come si usa, come calcola, cosa non sa ancora fare.
È un documento vivo: si aggiorna insieme al codice, e lo *Storico delle modifiche* in fondo dice
fino a quale versione è allineato. Le ragioni delle scelte e le misure di verifica stanno nei
documenti di sessione, che restano nel repository di lavoro; qui si descrive il programma com'è.

Tekna Lab analizza in 2D video e sensori dello sprint. Fino al 4 novembre 2026 si chiamava Tekna
Videoanalisi: i documenti di sessione, i pacchetti `tva_*` e i file `.tva.json` hanno ancora la sigla
di allora.

Stato: **0.1 beta 2**, versione di prova. Le verifiche di precisione sono state
fatte su video e dati sintetici; quelle sulle riprese reali sono in corso (vedi §19).

---

## 1. A cosa serve

Analisi 2D dello sprint da video ad alta frequenza (telefoni a 240-480 fps) e da sensori (IMU,
encoder, fotocellule). Il coach tocca i punti del corpo sui frame, o li fa seguire al programma;
il programma ne ricava angoli, distanze, centro di massa, tempi, passi e forze medie degli appoggi,
anche su più camere lungo la pista.

### Principi

- **Il coach giudica ciò che vede.** Il tap si fa solo sul frame originale a piena risoluzione,
  mai su un'immagine ricompressa.
- **Il tempo viene dai timestamp dei frame (PTS)**, mai dal numero del frame: i telefoni registrano
  a frequenza variabile.
- **Ogni dato dichiara da dove viene** (provenienza, §18) e, quando si può, la sua incertezza.
- **Niente dati inventati.** Nessuna interpolazione non dichiarata: dove un punto manca, la misura
  manca. Un oggetto mostrato fuori dal suo frame è sbiadito e non entra nei calcoli.
- **Si salvano le ricette, non i risultati.** Una misura si ricalcola dai punti: correggere un punto
  aggiorna tutto quello che lo usa.
- **I file originali non si modificano mai.** Si controllano con un'impronta (SHA-256) alla riapertura.
- **Dati personali.** Video, proxy, file di sessione, anagrafica e immagini esportate mostrano o
  identificano atleti, spesso minorenni: restano sul computer, fuori dal repository, e non vanno
  mandati a servizi esterni.
- **Niente dati d'uso a nessuno.** Il programma va in rete solo quando lo chiedi tu: per scaricare la rete dei
  punti del corpo e il modello dei muscoli, e per leggere gli atleti da Dok. ONNX Runtime, la libreria che fa
  girare la rete, manderebbe di suo dei dati d'uso a Microsoft: in Tekna Lab è spento.

---

## 2. Avvio e file

### Installare

Gli installatori si chiamano `Tekna-Lab-` con il numero della versione e il sistema. Dentro c'è tutto: non serve
installare Python, OpenSim o altro. Il codice, per chi vuole vedere com'è fatto, è pubblico su
`github.com/dancov73/tekna-lab`: per usare il programma non serve.

- **Windows** (10 o 11, a 64 bit): doppio clic sul file che finisce in `Windows.exe`. Windows avvisa che non conosce
  il programma, perché l'installatore non ha una firma a pagamento: **Ulteriori informazioni**, poi **Esegui
  comunque**. Si installa solo per te, senza la password dell'amministratore. Tekna Lab va nel menu Start e, per i
  video, in *Apri con*. Si toglie da *Impostazioni → App*.
- **Linux** (Ubuntu 22.04, Mint 21, Debian 12 o più nuovi): doppio clic sul file che finisce in `Linux.deb`, oppure
  `sudo apt install ./` seguito dal nome del file. Tekna Lab va nel menu, in *Audio e video*. Si toglie con
  `sudo apt remove tekna-lab`.

Una versione nuova si installa sopra quella di prima. Installare e togliere il programma non tocca le tue sessioni, i
video, l'anagrafica e le scene salvate.

Non sono nell'installatore, per le loro licenze: la rete dei punti del corpo e il modello dei muscoli, che il
programma scarica quando li chiedi, e le braccia MoBL-ARMS (§8).

### Dalla cartella del progetto

```bash
uv run tva                      # finestra vuota: si sceglie il tipo di analisi, poi si apre
uv run tva percorso/video.mp4   # apre direttamente un video
uv run tva sessione.tva.json    # riapre una sessione salvata
uv run tva prova.json           # apre una prova di Tekna-Cam Lab, video e IMU insieme
```

Così lo usa chi lo scrive. Provato su Linux (Linux Mint con Cinnamon, X11) con
Python 3.12. Su Windows girano le prove automatiche, sulle macchine di GitHub, e l'installatore della 0.1 beta 1
è stato provato su un PC vero (13/12/2026). macOS non è provato.

Per avere la voce nel menu anche senza installarlo:

```bash
strumenti/installa-menu.sh            # crea la voce di menu
strumenti/installa-menu.sh --rimuovi  # la toglie
```

- La voce **Tekna Lab** compare nel menu delle applicazioni, in *Audio e video*, con la
  sua icona; si può aggiungere al pannello o al desktop dal menu stesso.
- Nel gestore dei file, sui video, compare in **Apri con**: il programma parte con quel video.
- Lanciato dal menu il programma non ha un terminale: messaggi ed errori vanno nel **log**
  `~/.cache/tva/tva.log` (tiene le ultime righe). Se il programma si chiude da solo, è lì che si
  legge il perché.
- La voce contiene il percorso del progetto: **se la cartella si sposta, si rilancia
  l'installatore**.

### La lingua

Il programma parla **italiano e inglese**. La prima volta prende la lingua del computer: italiano se è in italiano,
inglese in tutti gli altri casi. Poi vale quella che scegli:

- **nella prima pagina**, in fondo a destra, «Lingua · Language»: cambia subito, perché non c'è ancora un lavoro aperto;
- **con un lavoro aperto**, da ≡ → «Lingua · Language»: vale da quando riapri il programma, e il lavoro resta com'è.

Dal terminale si può provare una lingua solo per una volta, senza cambiare la scelta: `TVA_LINGUA=en uv run tva`.

- **Cambia solo quello che si legge a schermo.** I calcoli sono gli stessi e i file di sessione anche: una sessione
  salvata in inglese si apre in italiano, e al contrario, con gli eventi e i punti nella lingua di chi guarda.
- **Quello che scrivi tu non si traduce**: nomi degli atleti, delle sessioni, delle scene, note, etichette.
- In inglese i numeri hanno il punto al posto della virgola. Le date restano giorno/mese/anno.
- **Restano in italiano**: i CSV esportati, le categorie FIDAL degli ostacoli («Allieve · 100 hs»), il registro degli
  errori e questo manuale. In inglese c'è una guida breve, `tekna-lab-quick-guide.md`.
- Dopo aver cambiato o aggiunto una frase del programma va aggiunta la sua traduzione: `uv run python
  strumenti/lingua.py mancano` dice quali mancano, e una prova automatica si ferma se ne manca una.

### Versione, guida e informazioni

In fondo alla prima pagina c'è una riga sempre in vista, anche quando il resto scorre: la **versione**, «Informazioni»,
«Guida» e la lingua. Con un lavoro aperto «Guida» e «Informazioni…» sono in fondo al menu ≡. La versione si legge anche
nel titolo della finestra.

- **Guida** (anche con **F1**) apre questo manuale in una finestra a parte, che può restare aperta accanto al lavoro: a
  sinistra l'indice, in alto la ricerca (Invio per il posto dopo). In inglese apre la guida breve, con il manuale a un
  clic.
- **Informazioni** dice che versione è, che cosa fare se qualcosa non va e la licenza. «Copia i dettagli» prende la
  versione, il tipo di computer e la lingua, da incollare in un messaggio: niente nomi e niente video. «Apri la cartella
  degli errori» porta al registro (qui sotto). Ci sono anche il testo della licenza, l'elenco delle parti fatte da altri
  con le loro licenze, e dove si trova il codice.

I numeri di versione: 0.1 beta 1, beta 2… fino alla 0.1; poi 0.1.1, 0.1.2 per le correzioni e 0.2 per le funzioni nuove.

### Se qualcosa va storto

- **Un errore imprevisto** non chiude più il programma in silenzio: una finestra dice che cosa è successo e dove
  sono i dettagli, cioè il registro degli errori (la tabella qui sotto). È il file da mandare a chi segue il
  programma. Lo stesso errore si dice una volta sola, e in tutto al massimo tre finestre; nel registro vanno tutti.
- Nel registro possono comparire nomi di cartelle e di file: guardalo prima di mandarlo, se i tuoi file portano i
  nomi degli atleti.

### Dove sono i file

| Cosa | Dove | Note |
|---|---|---|
| Sessione | dove la salvi (`*.tva.json`) | dato personale |
| Log del programma (avvio dal menu) | `~/.cache/tva/tva.log` | messaggi ed errori |
| Registro degli errori | `~/.local/state/tva/log/tva.log` (Windows: `%LOCALAPPDATA%\tva\Logs\tva.log`) | gli errori imprevisti; tiene le ultime righe |
| Voce di menu e icona | `~/.local/share/applications`, `~/.local/share/icons` | create da `strumenti/installa-menu.sh` |
| Proxy dei video | `~/.cache/tva/proxy` | contiene immagini degli atleti; si può cancellare, si rigenera |
| Tabelle dei PTS | `~/.cache/tva/pts` | ricostruibili |
| Anagrafica degli atleti | `~/.local/share/tva/atleti` | un file per atleta, nome del file casuale |
| Libreria dei dispositivi (profili ottici) | `~/.local/share/tva/dispositivi` | niente dati personali |
| Profili d'importazione dei segnali | `~/.config/tva/profili-segnali` | niente dati personali |
| Preferenze dell'interfaccia | configurazione di Qt dell'utente | velocità di riproduzione, interruttori, ultime cartelle |

---

## 3. La finestra

Senza una prova aperta la finestra chiede **«Che analisi fai?»**: si sceglie il tipo di analisi e
poi si apre la prova (vedi *Il tipo di analisi*, più sotto). Con una prova aperta, dall'alto in basso:

- **Barra alta**: il menu ≡ (*File*, *Modifica*, *Vista*, *Atleti*, *Dispositivi*, la libreria delle scene, la
  lingua, la guida e le informazioni), il nome della sessione
  (pallino verde se è salvata, arancione con modifiche da salvare), il **tipo di analisi** (un clic
  per cambiarlo), i **sei passi del lavoro** al
  centro, **Annulla**, **Ripeti**, **Scena a parte**, **Salva** ed **Esporta** a destra. Esporta offre
  il video del montaggio e l'immagine del frame, con o senza disegni. In una finestra stretta, come
  quella di un portatile, *Scena a parte* e *Salva* diventano icone (il nome si legge passandoci sopra) e
  il nome della sessione si accorcia; i nomi dei passi restano interi. Rimpicciolendo ancora la finestra
  anche il tipo di analisi diventa un'icona, e della sessione resta il pallino: il nome è nel titolo.
- A sinistra del video, gli **strumenti**: Seleziona, Mano, Punti del corpo, i disegni a famiglie
  (linee, frecce, figure, testo, misure, riflettore e lente: il pulsante tiene l'ultimo usato, la
  freccietta accanto mostra gli altri, §8), poi momento chiave, ◀ segno, segno ▶, segui ▶, togli
  punto, zoom intero, griglia. Passando sopra un'icona si legge cosa fa e la sua scorciatoia.
- In basso a destra sul video, i **comandi della vista**: Adatta (l'immagine intera), Riempi (senza
  bordi), **− percentuale +** (lo zoom; un clic sulla percentuale mette un pixel del video su un pixel
  dello schermo), **◎ segui l'atleta** (vedi *Zoom*), **ruota di 90°**, **specchia** (destra e sinistra
  scambiate), **schermo intero** (F11: solo il video, gli strumenti e i comandi; F11 di nuovo torna
  com'era). Rotazione e specchio valgono per la camera, si salvano nella sessione, entrano nelle
  immagini e nei video esportati; i punti restano nel frame come è codificato.
- **Il video**, con i disegni sopra: punti, misure, centro di massa, marker, forza, eventi, cronometri.
  In alto a destra **Sul video ▾** li spegne e li riaccende a gruppi (vedi *Spazio al video*). Con più
  camere anche le altre, accanto o sotto, nello stesso istante (§14).
- Fra il video e il pannello, la **striscia dei pannelli**: apre e chiude il pannello del passo, i
  grafici, la linea del tempo, la vista 3D e gli strumenti (vedi *Spazio al video*).
- **Grafici dei segnali**, sotto il video, solo se ci sono sensori (§15).
- A destra, il **pannello del passo** scelto in alto, con le sue schede. Il bordo fra video e pannello
  si trascina. In fondo, "Avanti" porta al passo dopo. Su uno schermo piccolo (un portatile, o le
  scritte di Windows al 125 o al 150%) il pannello parte stretto, 400 punti, e il resto va al video: ci
  sta tutto, e nel passo Analizza le ultime schede si raggiungono con le frecce accanto alle linguette.
  Sugli schermi grandi parte largo quanto serve. In tutti e due i casi il bordo si trascina.
- **Riga dei comandi**, sotto il video: ▶ riproduci, -10 -1 +1 +10 frame, velocità, frame e tempo
  correnti; a destra la camera su cui si lavora, "Camere…" e la disposizione delle viste (solo con più
  video), **Montaggio** (apre il pannello dei pezzi da esportare, §16), ciclo con ⇤ ⇥ ↔.
- **Pannello del montaggio**, quando è aperto: i pezzi da esportare sul tempo della sessione, con le
  corsie delle camere, dei sensori, delle fotocellule e degli eventi (§16).
- **Linea del tempo**, a tutta larghezza (§10), con i nomi delle righe a sinistra; «Cosa vedere ▾» sceglie quali
  righe mostra.
- **Barra di stato**: messaggi, avanzamento del proxy e l'**indicatore**.

### La scena su un'altra finestra

Con due schermi il video può stare grande su uno e i comandi sull'altro. **Scena a parte**, nella barra
alta, stacca dalla finestra il video con gli strumenti accanto (e le altre viste: le altre camere, la
prova a confronto, la vista 3D) e li mette in una finestra sua, la **scena**. La prima volta la scena si
apre su un altro schermo, se c'è; poi ricorda dov'era.

- **Nella scena** si lavora come sempre: si segnano punti ed eventi, si disegna, si ruota il 3D. I
  tasti di sempre (frecce, barra spaziatrice, Ctrl+S, M…) valgono anche con la scena davanti. In fondo
  ci sono riproduzione, fotogramma e **Riporta la scena nella finestra dei comandi**.
- **Nella finestra dei comandi** restano la barra alta con i passi, il pannello di destra, i grafici e
  la linea del tempo. Al posto del video c'è una riga che dice dov'è, e i grafici prendono tutto lo
  spazio che il video lasciava.
- Per **tornare**: di nuovo *Scena a parte*, il pulsante in fondo alla scena, «Riporta qui», o chiudere
  la finestra della scena. Chiudendo il programma si chiude anche lei.
- F11, con la scena staccata, mette a tutto schermo la scena.

È la stessa area del video, spostata: non una copia. Cambiando camera o aprendo un'altra prova la scena
resta dov'è. All'avvio il programma parte sempre con la scena al suo posto.

### Annulla e ripeti

**Annulla** (Ctrl+Z) torna indietro di una modifica, **Ripeti** (Ctrl+Maiusc+Z o Ctrl+Y) la rifà; i
due pulsanti stanno nella barra alta e nel menu *Modifica*, e dicono quanti passi ci sono. Vale per
tutto quello che entra nella sessione: punti, eventi, misure, disegni, calibrazioni,
sincronizzazioni, montaggio, sensori aggiunti, rotazione e specchio, tipo di analisi. Non per i file esportati, le
impostazioni del programma e la prova B a confronto. Si tengono le ultime 100 modifiche; un lavoro
lungo (seguire un punto, riconoscere i marker) conta come un passo solo. Una modifica nuova dopo un
annulla cancella i passi da rifare. Aprire un'altra prova ricomincia da capo. Se si sta scrivendo in un campo
(un numero della ripresa, di un oggetto o di un segno) e si preme Annulla dalla barra o dal menu, quello scritto
conta come una modifica, ed è la prima che si annulla.

### Il tipo di analisi

Un'analisi comincia dicendo di che tipo è. I tipi sono tredici, a gruppi:

| Gruppo | Tipi |
|---|---|
| Corsa | **Partenza dai blocchi**, **Corsa libera o lanciata**, **Ostacoli**, Cambi della staffetta |
| Salti | **Lungo e triplo**, Salto in alto, Salto con l'asta |
| Lanci | Giavellotto; Peso, disco, martello |
| Corpo e posizione | Posizionamento in bici, Misure e modello 3D, Analisi posturale |
| Senza un tipo | **Analisi libera**: tutto il programma, senza proposte |

Per ora si possono scegliere solo quelli in grassetto: gli altri si vedono spenti, con scritto «più
avanti», e si accendono man mano che il programma impara a lavorarci.

- **Scegliere**: nella pagina «Che analisi fai?» un clic sulla tessera del tipo. I gruppi corti stanno
  accanto a quello prima, se c'è posto (*Senza un tipo* accanto a *Corpo e posizione*): così la pagina
  entra senza scorrere anche in un portatile con le scritte di Windows al 150%. A destra compare che
  cosa serve per quel tipo e i pulsanti per aprire: **Apri video** e **Apri Tekna-Cam Lab** (anche per
  le prove di Tekna Dok). All'avvio è già scelto l'ultimo tipo usato; la prima volta
  l'analisi libera. Se nella libreria ci sono scene di quel tipo, sopra i pulsanti c'è anche il riquadro
  **Scena della prova** (§9, «La libreria delle scene»). **Prepara la ripresa…** prepara una scena senza video
  (§9, «Prepara la ripresa, senza video»).
- **Riprendere un lavoro**: **Apri sessione** non chiede il tipo, che è già nella sessione. Le
  sessioni salvate prima che i tipi esistessero sono analisi libere.
- **Leggerlo e cambiarlo**: con una prova aperta il tipo è scritto in alto, accanto al nome della
  sessione. Un clic apre l'elenco dei tipi e lo cambia; il cambio si annulla con Ctrl+Z e si salva con
  la sessione. Il tipo scelto lì diventa anche quello delle prossime sessioni nuove.
- **Aprendo dal menu o dalla riga di comando**, senza passare dalla pagina, la sessione nuova prende
  l'ultimo tipo scelto.

**Che cosa cambia con il tipo.** Per la partenza dai blocchi, per la corsa, per gli ostacoli e per il
lungo e il triplo il programma propone gli eventi da segnare (la *lista del tipo*, nel passo Segna:
§10) e raccoglie le misure già pronte (la *scheda del tipo*, nel passo Analizza: §8). Tolta la corsa,
chiede anche gli *oggetti della scena*: la linea e i due blocchi, gli ostacoli che si vedono, l'asse
di battuta (passo *Scena*, scheda *Oggetti*: §9). Con l'analisi libera non propone niente, come prima. Il tipo non toglie mai niente: tutti gli strumenti restano dove sono. Gli
altri tipi arriveranno uno alla volta.

### I passi del lavoro

| Passo | Nel pannello |
|---|---|
| 1 Prova | atleta e massa, camere, com'è fatta la ripresa, sensori e fotocellule della prova, avvisi dell'import |
| 2 Scena | scheda *Camera e piani*: verso di corsa, profilo ottico, calibrazione del piano della corsa e del terreno con i riferimenti messi sul video, griglia di verifica, camera nello spazio, prospettiva (§9); scheda *Oggetti*, con un tipo di analisi che ha oggetti da mettere (§9); scheda *Dall'alto*: la pista e la scena vista dall'alto, in metri (§9) |
| 3 Sincronizza | camere, ritaglio delle tracce, appoggi dagli IMU e allineamento; i sensori: canali da mostrare, filtro dei grafici, sincronizzazione, sensore sul video |
| 4 Segna | schede *Eventi* e *Punti* |
| 5 Analizza | schede *Misure* (con una riga su com'è la calibrazione), *Disegni*, *Confronto*, *Forze*, *Vettori*, *Muscoli* (se sul PC c'è il motore del modello, §8), *Cronometri* |
| 6 Racconta | immagini, tabella dei passi, tabella delle misure, forze in CSV, montaggio e video |

Si va in ordine, ma ogni passo si apre quando serve; il programma ricorda l'ultimo aperto. Un ✓
segna i passi fatti: *Prova* con il video aperto, *Scena* quando ogni camera ha il piano della corsa
calibrato, *Sincronizza* quando camere e sensori sono tutti sincronizzati, *Segna* dal primo evento.
*Analizza* e *Racconta* non hanno una fine. La scena viene prima della sincronizzazione perché con più
camere lungo la pista la sincronizzazione dalla zona comune vuole le camere già calibrate (§14), e prima
dei punti perché sono i piani a dare i metri. Nel passo *Scena* un clic sul video non mette un punto del
corpo: mette o sposta i riferimenti e gli oggetti della scena.

Il tema è scuro, con i colori K3IRON e il carattere Rubik, che ha la licenza SIL Open Font License
(`risorse/caratteri`).

### Originale e proxy

Quando ci si ferma su un frame compare subito l'immagine del **proxy** (una copia del video facile
da sfogliare), poi quella **originale**, che la sostituisce appena è decodificata (di solito entro
mezzo secondo). L'indicatore in basso a destra dice quale si vede: **ORIGINALE · tap attivo** in
verde, oppure proxy. **Il tap funziona solo sull'originale.**

Il proxy si genera in background all'apertura del video (MJPEG, ogni frame indipendente, stessa
risoluzione e stessi PTS). In memoria restano fino a 256 MB di frame originali: tornare indietro
di pochi frame è immediato. Le altre camere accanto (§14) hanno il loro proxy e 48 MB ciascuna.

**Scorrendo in fretta si vede il proxy.** Trascinando la linea del tempo, con la rotella o tenendo
premute le frecce, il programma mostra il proxy e non comincia nemmeno a leggere l'originale di un
frame che si sta già lasciando: l'originale arriva quando ci si ferma (circa un decimo di secondo
dopo, più il tempo di lettura). Un passo avanti o un salto diretto a un frame lo leggono subito.

### Zoom

- Lo zoom va **a passi piccoli** (un decimo per scatto), fino a 16 volte, attorno al puntatore:
  **Ctrl+rotella**, oppure sul trackpad **due dita che si allargano o si stringono**, o Ctrl e due dita
  che scorrono (lo zoom segue le dita, senza scatti). I tasti **+** (anche **=**) e **−**, e i pulsanti
  − e + accanto alla percentuale, ingrandiscono e riducono attorno al centro della vista, a passi un po'
  più lunghi. **0** o "Zoom intero": torna all'immagine intera.
- La **percentuale** fra − e + dice quanti pixel dello schermo ci sono per cento pixel del video;
  cliccandola si torna a uno a uno (se il video intero è già più grande, resta intero).
- **Spostare l'immagine ingrandita**, per avere l'atleta al centro: tenere giù la **barra
  spaziatrice** e trascinare con il tasto sinistro (finché la barra è giù il clic non mette punti); o
  la **Mano** (H); o trascinare con il tasto destro o centrale. Premuta e lasciata senza trascinare, la
  barra spaziatrice fa partire e fermare il video come sempre; nei campi dove si scrive resta uno
  spazio.
- **◎ segui l'atleta**, nei comandi della vista: con lo zoom, a ogni fotogramma l'atleta torna al
  centro della vista (il centro di massa, o il punto di mezzo dei punti del corpo del fotogramma).
  Spostando l'immagine a mano si spegne: si guarda dove si vuole. Il programma ricorda se era acceso.
- Lo zoom resta cambiando frame, così si segue un piede frame per frame.
- **Nel video esportato** si vede quello che si vede a schermo: con lo zoom il video esce ingrandito, e con
  «segui l'atleta» lo segue (§16).
- Oltre 3 pixel di schermo per pixel del video l'immagine si mostra a pixel nitidi: si vede su quale
  pixel cade il tap.

### Spazio al video

**La striscia dei pannelli**, fra il video e il pannello di destra, ha un interruttore per ogni pezzo
della finestra: acceso (arancione) si vede, spento no. Ognuno ha il suo tasto, e gli stessi comandi
sono nel menu ≡ › *Vista*. I grafici e la vista 3D, quando non hanno niente da mostrare, hanno
l'interruttore spento e grigio.

| Interruttore | Tasto | Che cosa apre e chiude |
|---|---|---|
| pannello | F2 | il pannello del passo, a destra |
| grafici | F3 | i grafici sotto il video (spento se non c'è niente da disegnarci: un sensore, un canale, una freccia, i muscoli) |
| linea del tempo | F4 | la linea del tempo in fondo |
| 3D | F5 | la vista 3D accanto al video (spento finché il modello non è calcolato, scheda Muscoli) |
| strumenti | F6 | gli strumenti a sinistra del video |
| solo il video | F10 | chiude tutto quello che si vede; di nuovo F10, lo riapre com'era |

La striscia resta sempre: è da lì che si riapre. Il programma ricorda che cosa era aperto, anche alla
prossima apertura. Lo schermo intero (F11) chiude il pannello e l'interruttore lo dice; F2 lo apre
anche a schermo intero. Uscendo, il pannello torna com'era prima di F11.

**Sul video ▾**, in alto a destra sul video, spegne e riaccende quello che c'è disegnato sopra, a
gruppi: ognuno ha il suo tasto, e **O** spegne tutto e poi lo riaccende com'era.

| Tasto | Sul video |
|---|---|
| 1 | punti del corpo |
| 2 | scheletro e modello sopra il video |
| 3 | misure e angoli, con il riquadro dei numeri |
| 4 | centro di massa e la sua verticale (la sua proiezione: si vede anche con la griglia spenta) |
| 5 | marker, sensori e forze (frecce degli IMU, freccia sul piede) |
| 6 | oggetti della scena |
| 7 | linee guida, griglia e punti della scena (la griglia sul piano della corsa, i punti fissi che definiscono i piani, i cerchi delle altre camere) |
| 8 | disegni |
| 9 | eventi e cronometri (con la fase e le fotocellule) |
| O | tutto: spento, e di nuovo com'era |

- In fondo al menu, **asse del baricentro (la verticale del centro di massa)**: l'accende e la spegne da sola,
  senza toccare il punto. È la stessa scelta della scheda *Punti* (§7).
- Serve a guardare il video pulito per un momento: **le scelte nelle schede restano come sono** (per
  esempio «mostra i marker», la griglia G, la fase sul video). Uno strato si vede se è acceso sia qui
  sia nella sua scheda.
- Quando qualcosa è spento il pulsante lo dice in arancione («Sul video · 2 spenti»): non si cerca un
  disegno che non c'è.
- Quello che è spento **non si tocca**: con i punti del corpo spenti un clic sul video non mette e non
  sposta punti (la barra di stato dice di riaccenderli, tasto 1); con le linee guida spente vale lo stesso
  per i punti della scena, cioè i riferimenti dei piani (tasto 7); con i disegni spenti non se ne sceglie nessuno, e quello scelto si lascia; con gli oggetti della scena
  spenti non si prendono. Il riquadro di un sensore o del centro di massa si apre solo se si vede.
- La griglia di verifica che compare quando la scena va controllata («la camera si è mossa?») resta
  anche con le linee guida spente.
- Mentre la barra spaziatrice è giù il video non parte se intanto si è cliccato, si è usata la
  rotella, o la si lascia con Ctrl o Maiusc giù.
- Vale per tutte le viste (le altre camere, la prova a confronto) e per le **immagini e i video
  esportati**, che mostrano il video come si vede. Il programma ricorda che cosa era spento.

---

## 4. Aprire un video

File → Apri video (Ctrl+O). Con una sessione già aperta il programma chiede se **aggiungere il
video alla sessione** come un'altra camera (il primo resta, e le viste si affiancano: §14) o aprirlo
da solo in una **sessione nuova** (quella aperta si chiude, dopo aver chiesto se salvarla).

**Video su un telefono collegato con il cavo (Windows).** Windows dà al programma solo una copia provvisoria, che
sparisce alla chiusura: Tekna Lab lo dice e chiede in quale cartella del computer tenere il video. Una prova di
Tekna-Cam Lab o di Dok, che ha anche i file dei sensori, va invece copiata prima sul computer, tutta la cartella.

All'apertura il programma legge la tabella dei tempi dei frame senza
decodificarli, calcola l'impronta del file, legge i metadati da una lista chiusa (mai il GPS) e
controlla la frequenza. Gli **avvisi dell'import** sono nel passo *Prova*:

- **frequenza variabile**: intervalli tra i frame che variano più del 2%: la posizione di ogni
  frame si legge dal suo PTS (normale per i telefoni);
- **cattura dichiarata diversa da quella effettiva** (oltre l'1%), per esempio 480 fps dichiarati
  e 465 misurati: da verificare con il test del LED;
- **frame persi**: un intervallo oltre 1,5 volte quello mediano;
- **tempi stirati** (rallentatore salvato a 30 fps): rapporto oltre 2×;
- marca e modello assenti (servono per il profilo ottico), audio assente.

La rotazione del video (telefono in verticale) si applica solo a schermo: i punti si registrano
sempre nelle coordinate del frame codificato.

### Com'è fatta la ripresa

Nel passo *Prova*, sotto *Camere*, la sezione **Ripresa** tiene nota di come è stata messa la camera
su cui si lavora: **altezza della camera** e **distanza dall'atleta** in metri, **allineata su** (per
esempio «linea di partenza») e una **nota** libera. Con più camere ognuna ha le sue voci: si sceglie
la camera e si scrive.

- Sono cose dette dal coach: il programma non le controlla. **Distanza** e **altezza** servono anche a
  correggere la prospettiva (§9), ma solo se la camera non si ricava dai piani calibrati o dal profilo
  ottico; le altre voci non entrano nei calcoli.
- Servono a confrontare le prove fra loro e a fissare, con il tempo, la ripresa standard di ogni tipo
  di analisi (per la partenza dai blocchi è ancora da definire).
- Zero («non detta») o un campo vuoto tolgono la voce. Restano nella sessione, e Ctrl+Z le annulla.

---

## 5. Navigare e riprodurre

| Azione | Tasti | Pulsanti |
|---|---|---|
| un frame avanti / indietro | → / ←, rotella giù / su | +1 / -1 |
| dieci frame | Maiusc+→ / Maiusc+←, Maiusc+rotella | +10 / -10 |
| cento frame | PagGiù / PagSu | |
| inizio / fine | Home / Fine | |
| al segno successivo / precedente | Ctrl+→ / Ctrl+← | Segno ▶ / ◀ Segno |
| riproduci / pausa | barra spaziatrice | ▶ |

- La **rotella** scorre i frame sul video, sulla linea del tempo e sui grafici dei sensori (giù =
  avanti); sul touchpad i piccoli scatti si sommano. Ctrl+rotella ingrandisce il video e, sui grafici,
  allarga o stringe la finestra di tempo.
- **Velocità**: 1×, ½×, ¼×, ⅛×, 1/16×, 1/32× del tempo reale, calcolata dai tempi veri dei frame.
  A ⅛× un video a 480 fps mostra 60 frame al secondo, tutti; a 1× si mostra il frame del momento
  e si saltano gli altri.
- **Ciclo**: su tutto il video o su un tratto (⇤ inizio qui, ⇥ fine qui, ↔ tutto il video).
- Durante la riproduzione si vede il proxy; l'originale (e il tap) tornano alla pausa. Navigare a
  mano, trascinare la linea del tempo o toccare un punto fermano la riproduzione.
- **Scorrendo i frame** (linea del tempo trascinata, rotella, frecce) si muovono subito il video con
  quello che c'è sopra, le altre camere, i grafici e i cursori. Gli elenchi e i numeri del pannello a
  destra (misure, eventi, forze, cronometri) si rifanno appena ci si ferma, meno di un decimo di
  secondo dopo. Un salto diretto (a un segno, a un evento, Home, Fine) aggiorna tutto subito.
- Accanto ai comandi si leggono frame corrente, totale e tempo dal primo frame; con più camere
  anche il tempo della sessione.

---

## 6. Punti

### Il vocabolario

I punti del corpo hanno nomi fissi (vocabolario `k3iron.manuale.v1`), per il lato destro e
sinistro. Scegliendo un punto, il pannello mostra dove va toccato.

| Punto | Dove si tocca |
|---|---|
| vertice | punto più alto della testa |
| mandibola | angolo della mandibola |
| orecchio | trago |
| spalla | centro della spalla, sotto l'acromion |
| gomito | centro del gomito (epicondilo laterale dell'omero) |
| polso | centro del polso |
| mano | nocca del dito medio |
| anca | grande trocantere |
| ginocchio | centro del ginocchio (epicondilo laterale del femore) |
| caviglia | malleolo laterale |
| tallone | parte posteriore del calcagno |
| metatarso | testa del quinto metatarso |
| punta | punta della scarpa |

### Toccare, scegliere, spostare, togliere

- **Tap**: si sceglie il punto nell'elenco (frecce ↑ ↓) e si clicca sul frame.
- **Clic su un punto già messo**: lo sceglie, senza spostarlo, e apre accanto a lui il riquadro
  delle sue frecce (§8, *Frecce sui punti*); Esc o la × lo chiudono. Sopra un punto il puntatore
  diventa una mano.
- **Trascinare un punto**: lo sposta; vale come un nuovo tap.
- **Canc** (o "Togli punto"): toglie il punto scelto da questo frame.
- **Ctrl+clic**: mette il punto scelto dove si clicca anche se lì c'è un altro punto.
- **Maiusc+clic**: punto **nascosto**, stimato dal coach perché coperto. È *Dedotto* e si disegna
  tratteggiato.
- Nell'elenco un pallino indica i punti presenti nel frame, e tra parentesi quanti frame hanno.

A schermo un punto si riconosce da come è disegnato:

| Disegno | Che cos'è |
|---|---|
| pieno, arancione | l'hai segnato tu (anche sul marker). Tratteggiato se l'hai segnato come nascosto |
| anello azzurro | trovato da un algoritmo: l'inseguimento, un codice ArUco, la rete che riconosce il corpo |
| anello grigio tratteggiato | trovato dalla rete, ma stimato: coperto o incerto |
| anello giallo | sta in un tratto da controllare |
| un anello azzurro in più, attorno | è il punto scelto, quello che il prossimo clic mette |

I punti fissi sono quadrati. I punti della rete sono una ventina per frame e restano senza nome: il
nome si legge passandoci sopra con il mouse, o scegliendo il punto. I nomi scritti sul video sono più
piccoli quando il video è rimpicciolito (fino a due terzi), così non coprono l'atleta.

### Punti liberi

"Nuovo punto libero…" aggiunge punti fuori dal corpo (una linea in pista, un blocco, un cono, una
palina), con una descrizione:

- **mobili**: si toccano frame per frame, come i punti del corpo;
- **fissi**: si toccano una volta e valgono in tutti i frame (con la camera ferma). Un nuovo tap li
  sposta. Servono anche come riferimenti della calibrazione.

### Seguire un punto

Si tocca il punto in un frame, poi **Segui ▶** o **◀ Segui** (scheda *Punti*); **Ferma** lo
interrompe. Il lavoro gira in background.

- Senza marker si segue l'aspetto del punto (Lucas-Kanade, subpixel, con riaggancio all'aspetto
  iniziale a ogni passo, così l'errore non si accumula). Va bene per un punto ben contrastato.
- Si ferma da solo quando il controllo avanti-indietro non torna, quando la zona non somiglia più
  al punto, quando esce dall'immagine, o davanti a un tuo tap.
- **I tuoi tap non vengono mai sovrascritti.** I punti seguiti sono *Misurato-automatico*, con
  l'algoritmo come metodo.

### Marker

"Marker…" definisce i marker da riconoscere, anche di più tipi insieme:

- **adesivo colorato**: uno di sette colori (rosso, arancione, giallo, verde, azzurro, blu,
  fucsia), con saturazione e luminosità minime;
- **catarifrangente o luminoso**: macchia chiara sopra una soglia;
- **ArUco stampato**: il codice dà l'identità; a ogni codice si associa un punto. "Foglio da
  stampare…" salva i fogli A4 da stampare al 100%.

Per adesivi e catarifrangenti contano area minima e massima e rotondità. "Prova sul frame corrente"
conta i marker trovati con le impostazioni ancora da confermare: serve a tararle sulla ripresa.

- I marker trovati nel frame si disegnano come anelli tratteggiati ("mostra i marker" li nasconde).
- **Aggancia il tap** (attivo per default): un tap vicino a un marker prende il suo centro
  subpixel. Il punto è *Misurato-automatico* ma resta un tap del coach.
- **Segui** da un marker segue il marker, cercandolo in ogni frame vicino alla posizione prevista;
  si ferma se non lo trova o se due candidati sono ambigui (meglio un buco che uno scambio).
- **Riconosci ArUco** scorre tutto il video e assegna ogni codice al suo punto.

### Riconoscere i punti del corpo in automatico

In cima alla scheda *Punti*, il riquadro **Riconosci i punti del corpo** fa passare sul video una rete
già addestrata (RTMPose di OpenMMLab) che propone 21 punti del vocabolario in ogni fotogramma: tutti
tranne mandibola e mano, che la rete non ha. Sono proposte: la rete stima i centri delle articolazioni
come li vedrebbe una persona, non i reperi anatomici, e a volte sbaglia. Quello che non torna lo
correggi tu.

**La prima volta** servono due file che non fanno parte del programma: il modello che trova i punti
(52 MB) e quello che trova l'atleta nel fotogramma (19 MB). Il programma dice che cosa scarica, da dove
(download.openmmlab.com) e dove lo mette (la cartella dati dell'utente, `~/.local/share/tva/modelli`),
e scarica solo dopo un sì. Di ogni archivio controlla l'impronta prima di aprirlo. Il video non esce
dal PC: la rete lavora qui, sul processore.

**Che cosa riconoscere**

- **Camera**, con più camere: quella scelta, e con "anche le altre" tutte, una dopo l'altra. Ogni
  camera ha i suoi punti: il 3D da due viste non c'è ancora.
- **Rete**: quale rete trova i punti, per tutte le prove (tavola AS1, scelta del 3/12/2026). Chiusa, la
  riga dice quella in uso e quanto ci mette a fotogramma. Aperta, elenca le quattro reti: RTMPose-m
  256×192, quella di partenza, e le tre che guardano l'atleta più da vicino (RTMPose-m, -l e -x a
  384×288). Per ognuna dice se è in uso, sul PC o da scaricare (con il peso), quanto ci mette a
  fotogramma (misurato su questo PC, o «stima» se qui non ha mai lavorato) e per il tratto scelto. Se hai
  fatto la pagella (sotto, *La pagella della rete*), c'è anche il suo errore medio sui piedi. Una rete da
  scaricare si sceglie lo stesso: «Riconosci» chiede prima di scaricarla. La scelta vale dal prossimo
  «Riconosci»: i punti che ci sono restano della rete di prima finché non riconosci di nuovo. È la stessa
  scelta di «Usa questa rete» nella pagella.
- **Tratto**: tutto il video; fra due fotogrammi ("da qui" e "a qui" prendono il fotogramma corrente;
  per le altre camere valgono gli stessi istanti); solo i pezzi del montaggio.
- **Atleta**: chi seguire, se nel video c'è più di una persona (vedi sotto, *Più persone nel video*).
- **aggancia ai marker, dove ci sono** (se sono definiti dei marker): un punto trovato a meno del 4%
  dell'altezza dell'atleta da un marker prende il centro del marker, che è più preciso.

**Riconosci** parte in sottofondo: intanto si può scorrere, segnare, cambiare camera. Sotto il pulsante
si legge quanto ci vorrà (su questo PC circa 2 minuti per 4 000 fotogrammi; dopo la prima volta la
stima è quella misurata) e poi a che punto è. **Ferma** tiene i fotogrammi già fatti. Alla fine i punti
entrano nella sessione tutti insieme: un solo passo da annullare.

**Che cosa entra nella sessione**

- La rete scrive solo dove non c'è niente, o dove c'era un suo punto di prima. **Mai sopra un tuo tap,
  un punto seguito o un codice ArUco.** Rifare il riconoscimento su un tratto sostituisce i suoi punti
  di prima in quel tratto.
- Ogni punto ha un voto di fiducia da 0 a 1. Da 0,5 in su (o sul centro di un marker) è
  *Misurato-automatico*; sotto è *Dedotto*, con «voto basso» nel metodo: è il punto coperto o incerto,
  per esempio il braccio dietro il busto. Sotto 0,1 non si tiene. Il metodo dice sempre il modello:
  «riconoscimento del corpo: rtmpose-m».
- La rete segue **una persona sola**, l'atleta: la trova nel primo fotogramma del tratto e poi la
  segue da un fotogramma all'altro (vedi sotto, *Più persone nel video*).
- Con il video ruotato a schermo (§3) la rete lo guarda ruotato allo stesso modo: vuole le persone in
  piedi.
- Con tutti i punti arrivano il centro di massa in ogni fotogramma e tutte le misure standard (§8).
  Quelle nuove restano **fuori dal video** («non sul video» nell'elenco delle misure), che altrimenti
  si riempirebbe di archi e numeri: si mostrano con "Visibilità…".
- Dove la rete ha messo i punti li unisce uno **scheletro** sottile: verde il lato destro dell'atleta,
  rosso il sinistro, come gli appoggi. Appena c'è, al suo posto si vede lo scheletro che si adatta al
  video (sotto, *Lo scheletro che si adatta al video*).

**Più persone nel video**

Spesso accanto all'atleta c'è qualcun altro: l'allenatore dietro i blocchi, un compagno nella corsia
accanto. La rete deve sapere chi seguire.

- **Lo chiede il programma.** Premuto «Riconosci», se nel primo fotogramma del tratto vede più di una
  persona si ferma, va su quel fotogramma, **contorna le persone** e sopra il video chiede: «Vedo 2
  persone in questo fotogramma: clicca sull'atleta». Un clic sulla figura giusta e la rete riparte,
  seguendo solo lei. Con una persona sola non chiede niente; non chiede nemmeno se le altre sono
  piccole sullo sfondo (meno di un terzo della più grande): allora vale la più grande. Esc, «Annulla»
  o «Ferma» lasciano perdere, e la rete si ferma.
- **Il riquadro a mano.** Se l'atleta non è fra le figure contornate (la rete che trova le persone a
  volte non vede chi è raccolto sui blocchi), si **trascina un riquadro attorno a lui**: vale come il
  clic. Lo stesso si fa di propria iniziativa con **Indica sul video…**, nel fotogramma che si vuole,
  meglio dove l'atleta si vede bene: «Riconosci» parte da lì e lo segue **in avanti fino alla fine del
  tratto e poi all'indietro fino all'inizio**. Serve anche a correggere: se la rete ha seguito la
  persona sbagliata, si indica l'atleta e si rifà.
- Le indicazioni restano nella sessione: nel loro fotogramma si vede il riquadro tratteggiato «atleta
  indicato», nella scheda si legge in quali fotogrammi sono, e rifacendo il riconoscimento il
  programma non chiede più. Con più indicazioni, da ognuna la rete riparte dal riquadro indicato.
  **Togli** le cancella tutte, per quella camera. Ogni camera ha le sue: con più camere il programma
  chiede una volta per camera.
- Un tuo **tap su un punto dell'atleta** nel primo fotogramma, fatto prima, dice già chi è: allora il
  programma non chiede.
- **Non salta su un'altra figura.** Se l'atleta si perde (è coperto, esce dall'inquadratura, la posa è
  difficile) la rete lo riprova per 30 fotogrammi dove dovrebbe essere, da come si stava muovendo; poi
  lo cerca fra le persone del fotogramma, ma lo riprende solo se sta a meno di una sua altezza da dove
  lo aspettava. Altrimenti quei fotogrammi restano **senza punti**: meglio vuoti che con i punti di un
  altro. Alla fine la barra in basso dice in quanti fotogrammi l'atleta si è perso e da quale: lì si
  può indicarlo di nuovo e rifare quel tratto.

**Da controllare**

Finito il riconoscimento il programma cerca i tratti in cui qualcosa non torna, con due regole sul
moto dei punti:

- **scambio**: da un certo fotogramma i due punti di una coppia (le ginocchia, le caviglie…) stanno
  meglio scambiati. È l'errore tipico della rete: la gamba destra presa per la sinistra;
- **salto**: un punto si allontana da dove era atteso molto più del suo solito.

Sono regole semplici, tarate su corse finte: dicono dove guardare, non che cosa è sbagliato, e
qualche errore non lo vedono (due punti che restano sovrapposti non si distinguono). Di uno scambio
il moto dice dove i lati cambiano, non quale dei due pezzi è quello sbagliato: si segnala il più corto.

I tratti sono gialli sulla linea del tempo e nel riquadro **Da controllare**, con «◀ dubbio» e
«dubbio ▶» per andare dall'uno all'altro. Su un tratto, sopra il video compaiono tre risposte:

| Risposta | Tasto | Che cosa fa |
|---|---|---|
| **Scambia dx e sx** | D | nel tratto i punti della rete di destra passano a sinistra e viceversa. I tuoi tap restano dove sono. Si resta sul fotogramma, a vedere |
| **Va bene così** | Invio | i punti sono giusti: il tratto è controllato, e si passa al prossimo |
| **È nascosto** | N | nel tratto i punti della rete restano, ma come stimati (*Dedotto*) |

Oppure si **trascina il punto** dove dev'essere (o lo si tocca): diventa tuo, come ogni tap, e la rete
non lo tocca più. Tutto si annulla con Ctrl+Z.

Nell'elenco dei punti, accanto al nome: quanti fotogrammi ha il punto, quanti sono tuoi, quanti
stimati, in quanti tratti da controllare sta. Sotto, una striscia lunga come il video: arancione dove
il punto è tuo, azzurra dove è automatico, grigia dove è stimato.

### Lo scheletro che si adatta al video

La rete guarda ogni fotogramma da solo: non sa niente di quello prima e di quello dopo. Così sbaglia il
braccio lontano quando passa dietro il busto, piega le dita sotto il piede, ogni tanto sbaglia un punto con
il voto alto. Lo **scheletro** mette insieme tutta la ripresa (decisione dell'utente del 10/12/2026, al posto
della ricostruzione dal ritmo, dei picchi e della forma del piede di prima, che non funzionavano: è lo stesso
principio di Anipose, lunghezze fisse e moto regolare, per una camera sola).

**Com'è fatto.** L'atleta è fatto di pezzi rigidi, con le lunghezze di quella ripresa (prese dai fotogrammi
in cui la rete è sicura): braccio e avambraccio; coscia e gamba; il piede a due pezzi, il retro (tallone,
caviglia, la cerniera sul metatarso) e le dita (la punta dell'alluce e quella del mignolo, che la rete
chiama «metatarso»). In ogni fotogramma lo scheletro si mette il più vicino possibile ai punti:

- un punto **sicuro** della rete tira; uno **assurdo**, lontano da dove lo vogliono gli altri e il moto, conta
  sempre meno (è il picco di prima: si lascia da solo);
- un punto con il **voto basso** non conta, e nemmeno uno che hai detto «è nascosto»;
- i **tuoi** punti sono vincoli: lo scheletro ci passa; quelli dei tuoi algoritmi (inseguimento, marker)
  tirano più forte di quelli della rete.

Gli angoli dei pezzi cambiano in modo morbido nel tempo: dove un arto è coperto, gomito e polso vanno dal
«prima» al «dopo» seguendo l'arco, con la velocità giusta ai due bordi, come un pendolo (idea dell'utente).
Le dita piegano solo sulla cerniera: mai più di 10° sotto la pianta (una tolleranza, non una misura) né più
di 50° in su (l'escursione delle dita nello sprint scalzi, Smith e Lake, ISBS: 50,0 ± 4,6°; con le chiodate
35,6 ± 3,8°; quattro velocisti). Negli appoggi (dai contatti e dagli stacchi, o dagli IMU) le dita stanno
ferme a terra. La cerniera la rete non la vede: è dove l'hai messa tu nel giro degli appoggi; altrimenti al
73% della lunghezza del piede dal tallone (la prima metatarso-falangea, 179,4 su 246,1 mm in 347 piedi, Karger;
fra il 70 e il 79% nelle scansioni 3D), poi rifinita sulla posa.

**Che cosa usa lo scheletro.** Misure, angoli, centro di massa, velocità, forze, i sensori sul corpo e il
modello lo usano al posto dei punti della rete; i tuoi punti restano tuoi e valgono sempre. Dove lo scheletro
non c'è (l'atleta esce dal video per più di mezzo secondo) si usano i punti della rete. I punti della rete
restano com'erano, in uno strato loro: un nuovo «Riconosci» li riscrive, «Scambia dx e sx» ed «È nascosto»
lavorano su di loro come prima, e lo scheletro li segue.

**Da solo.** Con "adatta lo scheletro da solo, dopo «Riconosci»" (riquadro **Scheletro** nella scheda
*Punti*, acceso all'inizio) lo scheletro si adatta quando la rete ha finito, e di nuovo poco dopo ogni tua
correzione, un annulla, un evento cambiato. Lavora in un altro thread: il programma intanto risponde (su
2400 fotogrammi ci vogliono un paio di secondi). Non è un passo da annullare: Ctrl+Z annulla la tua
correzione, e lo scheletro si rifà sui punti rimessi; annullando «Riconosci» lo scheletro se ne va con la
rete. **Rifai lo scheletro** lo rifà subito. Si salva con la sessione, con l'impronta dei punti da cui è
nato: riaprendo, se i punti non sono più quelli, si rifà. Da solo non rende la sessione «da salvare»: è un
calcolo che si rifà. Al modello (OpenSim) la punta del mignolo arriva dallo scheletro, la cerniera no.

**Sul video** (tavola AT1, scelta del 10/12/2026): nel riquadro, «Sul video» sceglie **scheletro**, **rete**
o **tutti e due**. Lo scheletro è a pezzi, verde il lato destro e rosso il sinistro, con le articolazioni
piccole; tratteggiato dove è dedotto, cioè dove la rete non lo vede. Con «tutti e due» i punti della rete
sono croci, azzurre se sicure, grigie con il voto basso, con un filo puntinato fino allo scheletro quando
stanno lontani. Con «rete» si vede come prima. Un'articolazione si prende e si trascina come un punto: dove
la lasci diventa tua, e lo scheletro si rifà.

**Il riquadro Scheletro** prende il posto di «Ricostruiti dal ritmo»: lo stato («adattato», «sto
adattando…», «da rifare»), le lunghezze dei pezzi dalla ripresa (in centimetri sul piano calibrato, in pixel
senza calibrazione) e, **in questo fotogramma**, quali punti sono dedotti e dove la rete li mette lontano
dallo scheletro.

**Le corsie degli arti** (le corsie della tavola AT3): sotto la linea del tempo, una corsia per arto con
qualcosa da guardare, il nome del colore del lato. Tratteggiata dove lo scheletro è dedotto (almeno tre
fotogrammi di fila), arancione dove un punto sicuro della rete è lontano dallo scheletro (più di 3 cm con una
coscia di 45 cm: un quindicesimo della coscia). Passandoci sopra si legge che cos'è; un clic porta lì.

**Nella pagella della rete** c'è la colonna «scheletro»: dove lo scheletro metterebbe i tuoi punti dei
fotogrammi di prova se lì non li avessi messi (alla cieca: altrimenti ci passerebbe e non sbaglierebbe mai).
Solo gli arti: la riga «in tutto» non c'è. Lo scheletro si usa da solo: non c'è «Usa».

**Le sessioni di prima.** Una sessione salvata con la ricostruzione dal ritmo o con il piede messo dalla
forma: aprendola, i punti della rete tornano com'erano (quelli che avevi toccato tu restano tuoi), e lo
scheletro si adatta.

### Il piede a due pezzi: una correzione per appoggio

La rete sbaglia spesso il piede, e il suo «metatarso» non è il nostro: è la punta del mignolo, qualche
centimetro più avanti della testa del quinto metatarso. Il riquadro **Piede a due pezzi**, nella scheda
*Punti*, serve a correggerlo in fretta (tavole AQ1 e AQ3, scelta del 3/12/2026).

**Il modello.** Nello sprint il piede si piega sull'articolazione fra metatarso e dita: nella spinta le dita
restano a terra e il resto del piede ruota su di loro; con le chiodate si piega meno che scalzi (Smith, Lake
e Lees 2014, *J Appl Biomech* 30(2):206-212: l'escursione cala del 17,9%), ma si piega. Il piede è quindi
fatto di due pezzi rigidi: **il piede** (tallone, caviglia, metatarso) e **le dita** (dal metatarso alla
punta), con la cerniera sul metatarso. Nell'appoggio metatarso e punta stanno fermi a terra: con la camera
ferma, fermi anche nel video.

**Gli appoggi** vengono dai contatti e dagli stacchi segnati (scheda *Eventi*) o, senza, dagli IMU dei
piedi. Il riquadro li elenca con «fatto» o «da fare» (un clic ci porta); un appoggio è fatto quando metatarso
e punta sono tuoi in tutti i suoi fotogrammi.

**Correggere al volo.** Sposti il metatarso o la punta (o lo tocchi) in un fotogramma di un appoggio di quel
piede: sopra il video si chiede «lo metto qui in tutto l'appoggio?». **Sì** (Invio) lo mette fermo a terra
dal contatto allo stacco; **Solo qui**, o andare a un altro fotogramma, lo lascia solo lì (anche un
annulla o un Canc tolgono la domanda). Negli altri fotogrammi il punto è tuo ma stimato (*Dedotto*,
«fermo a terra dalla tua correzione», disegnato tratteggiato): la rete non lo tocca più, e la pagella
della rete non lo conta come segnato a mano. Sì sostituisce anche un tuo punto di prima negli altri
fotogrammi dell'appoggio. Ctrl+Z annulla. Mentre segni i fotogrammi di prova della pagella la domanda
non c'è: lì conta il fotogramma.

Se cambiano gli eventi e un appoggio si accorcia (o sparisce, togliendo il suo stacco), i punti fermi a
terra rimasti fuori dall'appoggio si tolgono da soli, e la barra in basso lo dice: fuori dall'appoggio
non valgono. Per spostare uno stacco senza perderli, Ctrl+Z dopo averlo tolto e rimesso li riporta.

**Un appoggio dopo l'altro.** Il pulsante porta, uno dopo l'altro, a metà di ogni appoggio, con il video
ingrandito sul piede (almeno quattro volte; «segui l'atleta» si spegne, perché seguirebbe il centro di
massa) e sopra la barra «Appoggio 3 di 12 · dx · fotogrammi …».
Si parte dal primo non ancora fatto, con il metatarso pronto da mettere: lo tocchi, vale subito per
tutto l'appoggio, e il programma passa alla punta. Trascinando un punto del piede compare la **lente**,
con il video ingrandito attorno al punto. «Va bene» (Invio) passa al prossimo appoggio; «◀ appoggio»
e «appoggio ▶» si muovono; **Fine** esce e rimette il video com'era, anche «segui l'atleta».

**Le proposte.** Dal terzo appoggio il programma impara la forma del piede dai due che hai fatto: dove sta
il metatarso rispetto al tallone e alla caviglia, quanto sono lunghe le dita, da che parte va il terreno.
Negli appoggi non ancora fatti propone metatarso e punta dal tallone e dalla caviglia della rete (che li
trova meglio delle dita), come due cerchi arancioni tratteggiati: se vanno bene, Invio; se no li metti tu.
Se in quell'appoggio avevi già messo il metatarso o la punta in qualche fotogramma, la proposta parte dal
tuo (e la punta dal tuo metatarso), e Invio non tocca quello che hai messo a mano. Una proposta confermata
resta «proposta del programma, confermata da te»: non insegna la forma, non conta nelle lunghezze e nella
pagella, perché è del programma. La forma del piede si sa girata da un lato solo per tutta la ripresa,
così non si confonde quando il tallone si alza molto.
La forma si misura in lunghezze tallone-caviglia, così vale anche se l'atleta è più vicino o più lontano
dalla camera.

**Le lunghezze.** Nel riquadro, per ogni piede, tallone-metatarso e metatarso-punta dagli appoggi fatti, in
centimetri sul piano calibrato (in pixel senza calibrazione), e la lunghezza del piede dell'anagrafica, se
c'è. Quella è del piede scalzo: la scarpa chiodata è più lunga, per questo le lunghezze vengono dalle tue
correzioni.

### La pagella della rete

Di quanto sbaglia la rete sui tuoi video, punto per punto, e se una rete più grande farebbe meglio
(tavola AP1, con le croci sul video della AP2). Il riquadro **Pagella della rete** è in fondo alla
scheda *Punti*.

**I fotogrammi di prova.** **Fotogrammi di prova** ne sceglie 20 a caso, sparsi su tutta la prova (uno
per ogni ventesimo): se la rete ha già riconosciuto il corpo, dal primo all'ultimo fotogramma in cui c'è
l'atleta, compresi quelli in mezzo dove la rete l'ha perso; nei pezzi del montaggio, se ce ne sono. Poi ti porta al primo, e sopra il video compare la loro barra:
«Fotogramma di prova 3 di 20», con «◀ prova» e «prova ▶» per andare dall'uno all'altro e **Fine** per
smettere. Lì segni a mano i punti che vuoi controllare (i piedi, le braccia), **anche quelli che ti
sembrano giusti**: un punto che non segni non entra nella pagella. Mentre segni (passo Segna, strumento
dei punti), nei fotogrammi di prova i punti della rete **non si vedono** (né si prendono per sbaglio),
perché non ti guidino; con loro spariscono anche le cose fatte dai suoi punti: misure, disegni, centro
di massa, modello, frecce. Con "mostra i punti della rete" tornano. I fotogrammi si ricordano per il
loro istante, non per il numero: restano giusti anche dopo un ritaglio.

Perché fotogrammi a caso e non le correzioni: le correzioni cadono dove la rete ha sbagliato, e misurata
lì sembrerebbe peggio di com'è. Per lo stesso motivo i fotogrammi di prova non si scelgono di nuovo:
nella pagella **Aggiungine 10** ne aggiunge altri, sempre a caso, e quelli di prima restano.

**La finestra.** **Pagella…** la apre; resta aperta mentre si va da un fotogramma all'altro.

- **Reti**: quella in uso e le tre che guardano l'atleta più da vicino (immagine ridotta a 384×288 invece
  di 256×192): RTMPose-m 384×288 (53 MB), RTMPose-l 384×288 (105 MB), RTMPose-x 384×288 (186 MB). Sul
  PC dove sono state provate la m 384×288 è circa 2 volte più lenta di quella di partenza, la l circa 4,
  la x circa 7.
  Quelle che non sono sul PC si scaricano da download.openmmlab.com dopo un sì, come la prima, con il
  controllo dell'impronta.
- **Calcola** fa girare ogni rete spuntata sui fotogrammi di prova **che hai già segnato** e dove lei
  non ha ancora girato, in sottofondo; **Ferma** tiene quelli fatti, e chiudendo la finestra il calcolo
  finisce lo stesso. In ogni fotogramma l'atleta è la persona che contiene i tuoi punti: per questo i
  fotogrammi non ancora segnati aspettano. Quello che le reti trovano resta nella sessione: se sposti un
  tuo punto la pagella si rifà da sola, senza rifar girare niente. Le reti provate non restano in
  memoria: dopo il calcolo resta solo quella in uso.
- Le reti si confrontano **sugli stessi fotogrammi**: quelli in cui hanno girato tutte le reti della
  tabella. Se una non ha ancora girato su qualche fotogramma segnato, sotto le reti si legge su quanti
  fotogrammi è il confronto, e «Calcola» completa.
- **La tabella**: un punto per riga, dal piede alla testa, e una colonna per rete. In ogni casella
  l'**errore medio** fra il punto della rete e il tuo, in centimetri sul piano calibrato (ogni punto sul
  piano del suo lato, se c'è la prospettiva) o in pixel se la camera non è calibrata, con «· 2 non
  trovati» se in qualche fotogramma la rete non l'ha trovato. Sotto, una barretta lunga quanto
  l'errore; in grassetto la rete migliore per quel punto (quella che l'ha perso meno volte, poi quella
  che sbaglia meno). In cima, «in tutto». Con la prospettiva, accanto al lato si legge «vicino» o
  «lontano». **Non ci sono soglie del giusto e dello sbagliato**: la precisione che serve dipende da che
  cosa si misura.
- **Dove sbaglia di più**: per la casella scelta, i tre fotogrammi peggiori, con «in appoggio» o «in
  volo» se gli appoggi sono segnati. Un clic ci porta.
- **Sul video, la rete accanto ai tuoi punti**: con la pagella aperta, nei fotogrammi di prova, accanto
  a ogni tuo punto una **croce azzurra** dove l'ha messo la rete della colonna scelta, unita al tuo da una
  linea tratteggiata, con l'errore. Si vede a occhio dove e come sbaglia. Non mentre segni alla cieca
  (cliccando un fotogramma peggiore la barra dei fotogrammi di prova se ne va) e non nei video esportati.
- **Usa RTMPose-l 384×288** (la rete della colonna scelta): da adesso «Riconosci» usa quella. Vale per
  chi usa il programma su questo PC, non per la sessione; nella riga **Rete** del riquadro «Riconosci»
  si legge quale rete è in uso, e lì la si può cambiare anche senza la pagella. I punti già riconosciuti restano della rete che li ha trovati: il metodo lo dice
  («riconoscimento del corpo: rtmpose-l 384×288»).

### Visibilità

"Visibilità…" decide per quanto un punto, una misura, il centro di massa o gli eventi restano a
schermo dopo il loro frame: solo nel suo frame (predefinito), sempre, per N frame, per N secondi,
fino a un evento, mai. Fuori dal loro frame sono sbiaditi e non entrano nei calcoli.

---

## 7. Centro di massa

Metodo segmentale 2D con due modelli a scelta (scheda *Punti*):

- **Dempster**, nelle tabelle di Winter (predefinito);
- **de Leva (1996)**, con valori per maschi e femmine.

Il pannello elenca i punti che mancano al modello scelto. Nella vista laterale il busto usa la
media di anche e spalle presenti, e gli arti del lato lontano possono partire dall'anca o dalla
spalla del lato vicino. **Ginocchi, caviglie, piedi, gomiti e polsi non si sostituiscono mai**: se
ne manca uno, in quel frame il centro di massa non c'è.

- È un punto calcolato: si salva la ricetta, mai il risultato. Le misure lo possono usare.
- Provenienza: al massimo *Dichiarato* (il modello antropometrico è un'ipotesi), *Dedotto* nei
  frame con un punto nascosto.
- Con il piano di moto calibrato si calcola dai punti già in metri.
- Precisione attesa: posizione assoluta ±2-3 cm; le differenze tra frame sono più precise.
- Interruttori: *mostra il centro di massa sul frame* e *asse del baricentro: la verticale del centro di massa*
  (dove sta il piede rispetto a lui; serve il verso di corsa). Sono due cose separate: l'asse si accende anche
  senza il punto, qui o dal menu «Sul video». Quando si vedono si sceglie sulla loro riga nella linea del tempo
  (§10, *Quando si vede una cosa*): per esempio l'asse solo intorno a ogni contatto.

---

## 8. Misure

### Misure standard

Si creano da sole quando ci sono i punti che servono:

| Misura | Punti | Convenzione |
|---|---|---|
| angolo interno ginocchio | anca, ginocchio, caviglia | 0-180°, 180° = disteso |
| angolo interno gomito | spalla, gomito, polso | 0-180° |
| angolo interno caviglia | ginocchio, caviglia, metatarso | 0-180° |
| flessione anca | busto e coscia | + flessione, − estensione |
| flessione spalla | busto e braccio | con segno, come l'anca |
| inclinazione busto | anca → spalla | dalla verticale, + in avanti |
| inclinazione coscia | anca → ginocchio | + con il ginocchio davanti all'anca |
| inclinazione tibia | caviglia → ginocchio | + con il ginocchio davanti alla caviglia |
| inclinazione braccio | spalla → gomito | + con il gomito davanti alla spalla |
| separazione cosce | le due cosce | 0-180° |
| piede davanti al centro di massa | centro di massa, metatarso | + se il piede è davanti |
| inclinazione piede | tallone → punta | dall'orizzontale, + con la punta in alto |
| angolo tibia-piede | tibia (caviglia → ginocchio) e piede (tallone → punta) | 90° = perpendicolari; sopra 90° la punta va giù (flessione plantare), sotto 90° su (flessione dorsale) |
| inclinazione gamba | anca → caviglia | dalla verticale, + con la caviglia davanti all'anca |
| inclinazione del corpo | metatarso → centro di massa | dalla verticale, + con il centro di massa davanti al piede |

Le ultime quattro sono del 02/12/2026 (`tekna-lab-angoli.md`, con le fonti). L'**angolo tibia-piede** si confronta
con la caviglia dei rapporti di World Athletics e con lo zero dell'ISB (90° in piedi); l'angolo interno della
caviglia di prima resta, ma va verso il «metatarso», che per la rete è il mignolo: in piedi vale circa 115–120°.
L'**inclinazione del corpo** è la retta dal metatarso al centro di massa: al contatto è negativa (il centro di
massa sta dietro il piede), allo stacco positiva. Parte dal metatarso, dove il piede appoggia, come «piede davanti
al centro di massa»; World Athletics e gli studi della partenza misurano dalla punta del piede, qualche
centimetro più avanti: con il centro di massa a circa un metro sono 2–3° di differenza. Misurata dall'orizzontale, come in molti studi della
partenza, è il suo complemento a 90°: un'inclinazione di +50° all'uscita dai blocchi è un angolo di spinta di 40°.
L'inclinazione della schiena è l'**inclinazione busto**: nei «pronti» supera i 90° (le spalle sono più basse delle
anche).

**Verso di corsa** (passo *Scena*, scheda *Camera e piani*: → verso destra / ← verso sinistra): serve agli angoli con
segno e alle inclinazioni finché non c'è la calibrazione. Senza calibrazione la verticale è quella
dello schermo, dichiarando la camera in bolla.

**Gli angoli sul video.** Nella scheda *Misure* l'elenco ha le misure per zona del corpo (busto e braccia, gamba
destra, gamba sinistra, fra le due gambe, le misure tue con ✎), ognuna con il valore nel fotogramma; una zona si
chiude con un clic sulla sua freccia. L'**occhio** accanto a una misura la mette sul video o la toglie. Sul video
un angolo si disegna con i suoi segmenti, l'**arco** fra loro e il **numero** in una pastiglia scura, nel colore
della sua riga (il ginocchio sempre arancione, il busto sempre azzurro, a destra e a sinistra); le inclinazioni
hanno il riferimento tratteggiato, la verticale vera o, per il piede, l'orizzontale; la flessione dell'anca e
della spalla ha la linea del busto prolungata. La misura scelta nell'elenco si disegna più spessa.

- **quelli del tipo** mette sul video le misure che la scheda del tipo legge (nella corsa busto, ginocchio, coscia,
  tibia, piede, inclinazione del corpo; nella partenza busto, ginocchio, anca, tibia, inclinazione del corpo; negli
  ostacoli busto, ginocchio, anca, coscia, inclinazione del corpo; nei salti busto, ginocchio, gamba, coscia,
  inclinazione del corpo), del lato vicino alla camera se si sa qual è (la prospettiva, §9), altrimenti di tutti e
  due; il busto una volta sola. Le altre misure standard si spengono, le tue restano come sono. **nessuna** le
  spegne tutte.
- Il **riquadro dei numeri** ripete, grandi, i numeri delle misure accese: si legge da lontano anche quando gli archi
  si accavallano. Dentro i nomi sono corti: «ginocchio dx» per l'angolo interno del ginocchio destro, «tibia-piede
  dx» per l'angolo fra tibia e piede. Di partenza sta **dove l'atleta non c'è**: il programma guarda i punti del
  corpo nel fotogramma e lo mette nell'angolo del video che ne copre meno, se può non sopra gli eventi, i cronometri
  e le fotocellule. Finché l'angolo dov'è resta libero non si sposta, così non salta mentre il video scorre.
  «Riquadro dei numeri», sotto l'elenco, lo fissa in un angolo del video o lo spegne. Ha al massimo dodici righe,
  prima le misure tue (le altre si contano nell'ultima); in basso sta sopra la fase (appoggio o volo); nelle
  anteprime delle altre camere non c'è.
- Archi, numeri e riquadro vanno anche nelle immagini e nei video esportati (§16), in proporzione all'immagine; la
  misura scelta nell'elenco lì non si accende.
- Con i punti riconosciuti dalla rete (§6) delle misure nuove si accendono solo quelle del tipo: altrimenti il video
  si riempirebbe di archi. Con i punti messi a mano vale la regola di sempre (§11 della sessione 02: si vede nel suo
  fotogramma). "Visibilità…" resta per le regole fini (per N fotogrammi, fino a un evento).
- **Quando si vede**: ogni misura accesa ha la sua riga nella linea del tempo, e lì si sceglie quando si vede:
  sempre, nell'appoggio, intorno a un evento o a un fotogramma, a tratti (§10, *Quando si vede una cosa*). Vale a
  schermo, nel riquadro dei numeri e nei video esportati; la scelta resta nella sessione.

### La scheda del tipo

In cima alla scheda *Misure*, con un tipo di analisi che la prevede (§3), la **scheda del tipo**
raccoglie le misure già pronte. Non ha calcoli suoi: legge le misure standard, i tempi fra gli
eventi, la tabella dei passi, il movimento del centro di massa e, se c'è, il modello dell'atleta, nei
momenti della lista del tipo (§10). Dove un valore non si può avere, al suo posto c'è scritto in giallo che cosa manca: un evento,
dei punti, il verso di corsa, la calibrazione.

**Scheda della partenza** (partenza dai blocchi)

| Gruppo | Voci |
|---|---|
| Linea e blocchi | blocco davanti e blocco dietro dalla linea, distanza fra i due blocchi, inclinazione dei blocchi: dagli oggetti della scena (§9) |
| Nei «pronti» | ginocchio davanti e dietro (angolo interno), anca davanti e dietro (flessione), inclinazione del busto, tibia, coscia e caviglia (tibia-piede) davanti e dietro, bacino sopra le spalle (in centimetri: serve la calibrazione), spalle oltre la linea (in centimetri: servono la linea e la calibrazione) |
| Uscita dai blocchi | dal via al primo movimento, dal via all'uscita, inclinazione del busto all'uscita, velocità del centro di massa all'uscita e proiezione (la direzione della velocità; serve la calibrazione); della gamba di spinta anca, ginocchio, caviglia e inclinazione del corpo; coscia della gamba libera; incidenza busto-tibia di spinta (il busto meno la tibia: 0° paralleli) |
| Primi passi | i primi quattro appoggi dopo l'uscita: appoggio, volo, lunghezza; della gamba d'appoggio, al contatto, piede davanti al centro di massa, tibia, piede, busto; allo stacco tibia, busto e separazione delle cosce con il segno |
| Muscoli, dal modello | bicipite femorale (capo lungo) nei «pronti» e all'uscita: di quanto è più lungo che in piedi, per la gamba davanti e per quella dietro |

**Scheda dell'ostacolo** (ostacoli)

| Gruppo | Voci |
|---|---|
| Passaggio dell'ostacolo | l'ostacolo (numero nella gara, altezza e da dove viene); distanza di stacco; distanza di atterraggio; tempo di volo sull'ostacolo; centro di massa sopra l'ostacolo; inclinazione del busto nel passaggio |
| Allo stacco e all'atterraggio | allo stacco: ginocchio, anca e coscia della gamba d'attacco (il piede più alto), ginocchio e inclinazione del corpo della gamba di spinta (il piede più basso), busto; all'atterraggio: ginocchio e inclinazione del corpo della gamba d'attacco, busto |
| Dopo l'ostacolo | appoggio dopo l'atterraggio; lunghezza dei tre passi; velocità persa nel passaggio |

**Scheda del salto** (lungo e triplo)

| Gruppo | Voci |
|---|---|
| Rincorsa | lunghezza degli ultimi due passi |
| Stacco | punta del piede e linea di stacco; appoggio allo stacco; velocità del centro di massa, in avanti e in alto; angolo di stacco; velocità persa nell'appoggio di stacco |
| Angoli nell'appoggio di stacco | della gamba di stacco: ginocchio al contatto, il più piegato e quanto si piega, gamba (anca-caviglia) e inclinazione del corpo al contatto; busto al contatto e allo stacco; coscia libera e inclinazione del corpo allo stacco |
| I tre balzi | solo nel triplo: le lunghezze dei tre balzi, e quanto pesa ognuno sul totale; per hop, step e jump il ginocchio più piegato, il busto dal contatto allo stacco, la coscia libera e l'angolo di stacco |

**Scheda della corsa** (corsa libera o lanciata)

| Gruppo | Voci |
|---|---|
| Passi | appoggi segnati; appoggio, volo, lunghezza, frequenza e velocità, in media |
| Al contatto, in media | della gamba d'appoggio: piede davanti al centro di massa, ginocchio, inclinazione del busto, coscia, tibia, piede, anca, inclinazione del corpo; coscia libera; separazione delle cosce con il segno (la libera meno quella d'appoggio, negativa se la libera è dietro, come World Athletics) |
| Nell'appoggio, in media | ginocchio: il più piegato, quanto si piega dal contatto, quanto si distende fino allo stacco |
| Allo stacco, in media | flessione dell'anca della gamba d'appoggio (negativa: estensione); ginocchio, coscia d'appoggio, coscia libera, separazione delle cosce, tibia, inclinazione del corpo |
| Destra e sinistra | appoggio medio del piede destro e del sinistro |
| Muscoli, dal modello | bicipite femorale (capo lungo): allungamento massimo, quando cade, destra e sinistra; retto femorale: allungamento massimo e quando cade |

- **Gamba davanti e dietro**: quella con il piede più avanti o più indietro nel frame dei «pronti»;
  accanto alla voce è scritto se è la destra o la sinistra. Servono il verso di corsa (o il piano
  calibrato) e i piedi di tutte e due le gambe.
- **Gamba di spinta e gamba libera**, all'uscita dai blocchi: la gamba di spinta è quella che nei «pronti» sta
  davanti, la libera quella dietro, anche se all'uscita la libera è già passata avanti.
- **Gamba d'attacco e gamba di spinta**, negli ostacoli: allo stacco quella con il piede più alto e quella con il
  piede più basso; all'atterraggio la gamba d'attacco è quella con il piede a terra.
- **Gamba d'appoggio e gamba libera**, nei passi: quella del contatto e l'altra. «Allo stacco» si legge
  nell'ultimo fotogramma a terra, quello prima dello stacco segnato (come nella letteratura: lo stacco è l'ultimo
  istante di contatto); lo stesso per gli eventi segnati nel primo fotogramma in aria: l'uscita e lo stacco dal
  blocco dietro, lo stacco d'attacco, lo stacco del salto. «Nell'appoggio» va dal contatto all'ultimo fotogramma a
  terra. L'appoggio di stacco del salto è quello del contatto prima dello stacco; se quel piede si è già staccato
  prima, o se l'appoggio durerebbe più di 0,35 s (in mezzo c'è un volo), il contatto sull'asse non è segnato e la
  scheda lo dice.
- **Inclinazione del busto**: la media dei due lati, se ci sono tutti e due.
- **Linea e blocchi**: finché nessun oggetto è messo c'è una riga sola, «da mettere», con un
  collegamento al passo *Scena*. Accanto a ogni distanza è scritto da dove viene: **scritto** se il
  numero l'hai scritto tu, **dal video** se è misurato sul video con la calibrazione. L'inclinazione
  c'è solo se l'hai scritta.
- **Spalle oltre la linea**: quanto le spalle (la media dei due lati) stanno più avanti della linea
  nel frame dei «pronti», lungo la corsa; con il segno meno stanno prima della linea.
- **Tempi**: la differenza fra i frame dei due eventi, precisa a un frame.
- **Passaggio dell'ostacolo**: tutto si misura sul piano della corsa calibrato, dall'ostacolo messo
  nella scheda *Oggetti* del passo *Scena* (§9) e dai due eventi della lista (§10).
  - **Distanza di stacco** e **di atterraggio**: dal piede a terra all'ostacolo, lungo la corsa. Il
    piede a terra è quello più basso dei due nel frame; di ogni piede si prende il primo punto che c'è
    (metatarso, punta, tallone, caviglia). Lo stacco d'attacco si segna nel primo frame in aria: il
    piede si legge nel frame prima, l'ultimo a terra.
  - **Centro di massa sopra l'ostacolo**: quanto il centro di massa sta sopra la cima dell'ostacolo
    quando gli passa sopra (fra un frame e l'altro, in proporzione). Serve l'altezza dell'ostacolo,
    dalla gara o scritta: se non è detta, il margine non c'è.
  - **Inclinazione del busto nel passaggio**: nel frame più vicino a quel momento.
  - Con più ostacoli nel video vale quello che sta fra lo stacco e l'atterraggio.
- **Rincorsa e stacco del salto**: si leggono dall'asse di battuta messa nel passo *Scena* (§9),
  dallo «stacco del salto» della lista (§10) e dalla tabella dei passi.
  - **Ultimi due passi**: le lunghezze dei due passi che finiscono con l'appoggio di stacco, da dove
    appoggia il piede. Servono i contatti e gli stacchi di quegli appoggi, con i punti del piede.
  - **Punta del piede e linea di stacco**: quanto la punta del piede sta prima della linea di stacco
    (il bordo dell'asse dalla parte della buca), o oltre, nell'ultimo frame a terra. Serve il punto
    «punta» del piede di stacco. Il programma dice la distanza, non se il salto è valido.
  - **Appoggio allo stacco**: dal contatto del piede (dx o sx) prima dello stacco allo stacco del salto.
  - **Velocità del centro di massa** allo stacco, in avanti e in alto, e **angolo di stacco**: quanto
    la velocità punta in alto. Servono i punti del corpo nei frame attorno allo stacco.
  - **Velocità persa nell'appoggio di stacco**: la velocità in avanti del centro di massa al contatto
    meno quella allo stacco; servono i punti del corpo anche al contatto.
  - **I tre balzi** (triplo): il gruppo c'è solo se dopo lo stacco del salto ci sono altri contatti. Il
    primo balzo va dal piede di stacco al contatto dopo, il secondo fino al contatto dopo ancora, il
    terzo fino all'«atterraggio in buca», dove tocca il piede più basso. Accanto, quanto pesa ogni
    balzo sul totale. Non è la misura della gara: quella va dalla linea di stacco al segno nella
    sabbia.
- **Dopo l'ostacolo**. **Appoggio dopo l'atterraggio**: dal contatto dopo l'ostacolo al primo stacco
  di un piede dopo di lui. **Lunghezza dei tre passi**: dalla tabella dei passi; il contatto dopo
  l'ostacolo va segnato anche come «contatto dx» o «contatto sx», perché il primo passo parte da lì,
  e servono i punti del piede agli appoggi. **Velocità persa nel passaggio**: la velocità in avanti
  del centro di massa al contatto prima dello stacco d'attacco meno quella allo stacco dopo
  l'atterraggio; servono quei due eventi e i punti del corpo in quei due appoggi.
- **Muscoli, dal modello**: il gruppo c'è solo dove il modello dell'atleta si può calcolare, o dove è
  già calcolato (più sotto, *Muscoli e scheletro*). Finché manca c'è scritto «serve il modello», con un
  collegamento alla scheda *Muscoli*, dove lo si calcola; se è da rifare i numeri restano, con
  l'avviso. I numeri sono in percento della lunghezza che il muscolo ha con l'atleta in piedi.
  - Nella corsa il **massimo** è il più grande fra i cicli interi del passo (da un contatto al
    successivo dello stesso piede), del lato in cui è più grande; è lo stesso numero della scheda
    *Muscoli*. **Quando** è detto rispetto al contatto o allo stacco più vicino di quel piede («15 ms
    prima del contatto dx»), preciso a mezzo fotogramma; senza due contatti dello stesso piede non si
    dice, perché l'evento più vicino potrebbe essere lontano.
  - Nella partenza le due gambe sono quelle dei «pronti» anche all'uscita: «davanti» resta la gamba
    del blocco davanti.
- La scheda segue la sessione: si rifà quando cambia un punto, un evento o la calibrazione, non
  quando si cambia frame. I valori di ogni appoggio restano nella «Tabella dei passi…».

### Misure libere

"Nuova misura…" (scheda *Misure*): si sceglie il tipo e un punto per ogni ruolo. Qualsiasi punto
può essere un ingrediente, compreso il centro di massa e i punti non ancora toccati.

| Tipo | Convenzione |
|---|---|
| distanza tra due punti | |
| segmento (solo disegno, senza valore) | |
| distanza di un punto da una retta | senza segno |
| distanza orizzontale | + se il secondo punto è davanti |
| distanza verticale | + se il secondo punto è più in alto |
| angolo a tre punti | interno, 0-180° |
| angolo tra due rette | 0-180° |
| angolo con segno tra due rette | + ruotando verso l'avanti |
| inclinazione rispetto alla verticale | + in avanti |
| angolo con l'orizzontale | + verso l'alto |

- Una misura si ricalcola in ogni frame in cui ci sono tutti i suoi punti, e prende la provenienza
  più debole tra i suoi ingredienti.
- Unità: pixel e gradi senza calibrazione; centimetri e gradi sul piano calibrato. Ogni misura
  libera può essere forzata sul terreno o in pixel.
- L'elenco della scheda mostra tutte le misure con il valore nel frame ("—" dove mancano, ✎ per
  quelle libere).

### Frecce sui punti: velocità, accelerazione, forza

Ogni punto può mostrare sul video come si muove, con una freccia. Le frecce si accendono una per una,
solo sui punti che servono:

| Freccia | Colore | Su che cosa | Da dove viene |
|---|---|---|---|
| velocità | bianca | ogni punto, il centro di massa, il posto di un sensore | dal movimento del punto nel video |
| accelerazione | viola | ogni punto, il posto di un sensore | dal movimento del punto nel video |
| accelerazione del sensore | rosa | un sensore | dall'IMU (§15) |
| forza | rossa | il centro di massa | dal suo movimento e dalla massa dell'atleta |

Un sensore allineato (§15, *Il reset dei sensori e l'inclinazione*) ha in più due voci che non sono
frecce: l'**inclinazione** (i gradi accanto alla sua barretta rosa) e la **rotazione** nel piano del
video. Accese, portano la loro curva sotto il video, con accanto quella dello stesso pezzo di corpo
ricavata dal video. Il sensore di un piede che corre ha anche la **frenata** (arancione): quanto il
piede andava ancora in avanti toccando terra (§15, *Appoggi dagli IMU dei piedi*).

**Dove si accendono**

- **sul video**: un clic su un punto, sul centro di massa o sul quadratino di un sensore apre il suo
  riquadro, con una casella per freccia e il valore nel fotogramma. Il riquadro resta accanto al punto
  mentre si scorre; Esc o la × lo chiudono;
- **nella scheda *Vettori*** (passo *Analizza*): l'elenco di quello che ha una freccia, con le stesse
  caselle; «+ aggiungi un punto» mette in elenco un altro punto.

Ogni freccia accesa ha la sua riga nella linea del tempo: anche una freccia può vedersi solo nell'appoggio, o
intorno a un evento (§10, *Quando si vede una cosa*).

Nella scheda si scelgono anche la **lunghezza** di tutte le frecce, se scrivere i **numeri** accanto,
la **lisciatura**, e se mostrare frecce e sensori sul video. Ogni freccia accesa ha la sua **curva**
nei grafici sotto il video (§15).

**Come si calcolano**

- Le posizioni di un punto tremano di qualche millimetro da un fotogramma all'altro, e derivarle
  amplifica il tremolio: poco la velocità, moltissimo l'accelerazione. Prima di derivare il movimento
  si **liscia** con un filtro passa-basso di Butterworth passato avanti e indietro (non ritarda), come
  si fa in biomeccanica. Il taglio dichiarato è quello vero: il programma corregge il fatto che il
  filtro passato due volte taglierebbe più in basso (fattore 0,802).
- **Lisciatura automatica**: il taglio si sceglie sui dati di ogni punto con l'analisi dei residui di
  Winter (quanto il filtro toglie, al variare del taglio: dove resta solo rumore lo scarto scende in
  linea retta, e da quella retta si legge quanto rumore c'è). Sulle corse simulate esce fra 4 e 13 Hz.
  Con meno di 64 fotogrammi di fila il taglio non si stima e il movimento non si liscia. Si può anche
  fissare a mano (6-30 Hz), uguale per tutti i punti.
- Velocità e accelerazione sono le differenze centrate delle posizioni lisciate, sui tempi veri dei
  fotogrammi. Dove mancano fotogrammi le frecce non ci sono: niente si inventa attraverso un buco.
- **Con il piano di moto calibrato** tutto è in metri: la velocità in m/s, l'accelerazione in g, e le
  frecce stanno nel piano. La freccia della velocità è lunga quanto la strada che il punto fa in 50
  millesimi; quella dell'accelerazione 10 cm per g. **Senza calibrazione** le frecce seguono il
  movimento nell'immagine, ma i numeri e le curve non ci sono.
- **Forza sul centro di massa**: massa (atleta più scarpe e abbigliamento) per accelerazione, più il
  peso. È la forza che il terreno fa sull'atleta in quell'istante; in volo fa zero. Lunga 40 cm per
  una forza pari al peso; accanto, i newton e i multipli del peso.

**Quanto fidarsi**

- Sono *Dedotte*. Vanno bene per i movimenti lenti rispetto al taglio: il tronco, il centro di massa,
  l'oscillazione di gambe e braccia.
- **Gli impatti spariscono**: durano pochi millesimi e la lisciatura li cancella. Il picco di forza
  all'appoggio e l'accelerazione del piede al contatto qui risultano molto più bassi del vero: per
  quelli valgono il sensore e la forza media di ogni appoggio (§13), che resta il numero più solido.
- Sulle corse simulate a 240 fps, con 4 mm di tremolio, l'accelerazione ricavata dal video sbaglia di
  circa 2 m/s² su valori fino a 65; senza lisciare sbaglierebbe di decine di g. Sulle riprese vere non
  è ancora misurato.

### Muscoli e scheletro: il modello dell'atleta

Dai punti del corpo Tekna Lab può far muovere un **modello con scheletro e muscoli** (OpenSim) e
leggerne la lunghezza dei muscoli e gli angoli, fotogramma per fotogramma. È una stima, e **solo nel
piano della corsa**: da una camera di fianco la profondità non si vede.

**Che cosa serve sul PC.** Tre cose che non fanno parte del programma:

- il **motore**, OpenSim 4.6 (licenza Apache 2.0, 72 MB): si installa nell'ambiente di Tekna Lab con
  `uv sync --extra opensim`. Senza, la scheda *Muscoli* non c'è, a meno che la sessione abbia già un
  modello calcolato su un altro PC: allora si legge, ma non si rifà;
- i **file del modello** di Pose2Sim (licenza BSD-3-Clause): il modello con 318 muscoli, nelle gambe
  e nel tronco, i suoi marker e le forme delle ossa. Se mancano, la scheda mostra «Scarica i file del
  modello…»: dice che cosa si scarica (un archivio di 51 MB da PyPI), ne controlla l'impronta e ne tiene
  solo quei file (27 MB) in `~/.local/share/tva/opensim/modello`. Si fa una volta, e solo dopo un sì;
- il **file delle braccia**, MoBL-ARMS (Saul e altri, 2015): le due braccia con clavicola e scapola
  e i loro muscoli, cinquanta per lato (deltoide, pettorale, cuffia dei rotatori, bicipite, tricipite,
  avambraccio e mano). Lo scarica il coach da SimTK, con un account
  ([pagina dei download](https://simtk.org/frs/?group_id=657)): va bene il pacchetto
  `MoBL-ARMSDynamicUpperLimb-latest.zip` (97 MB) o il solo `MobL_ARMS_OpenSim3_bimanual_model.zip`
  (33 MB). Nel riquadro del modello, **Scegli il file delle braccia…** lo chiede, dice che cosa
  succede e, dopo un sì, ne controlla l'impronta, ne prende il modello con le due braccia e le forme
  delle ossa e costruisce sul PC il **modello completo** (`~/.local/share/tva/opensim/completo`, meno
  di un minuto, una volta sola). Da lì i calcoli hanno 412 muscoli; quelli fatti prima restano come
  sono, e con **Rifai** hanno anche le braccia. La licenza di MoBL-ARMS (su SimTK «Creative Commons
  ANC Use Agreement») va verificata prima di dare ad altri Tekna Lab con questi file.

Come è fatto il modello completo. Al modello di Pose2Sim si tolgono le braccia, che non hanno muscoli
(solo il gran dorsale ci si attacca), e al loro posto si attaccano al tronco quelle di MoBL-ARMS: il
torace di MoBL ha gli assi del tronco di Pose2Sim, e basta spostarlo perché le teste degli omeri cadano
dove Pose2Sim ha le spalle. Clavicola e scapola seguono l'elevazione del braccio con un ritmo fisso
(MoBL-ARMS non ha i muscoli che le muovono da sole: trapezio, romboidi, dentato anteriore). Del gran
dorsale restano i 28 fasci di Pose2Sim, che partono da vertebre, costole e bacino, con l'attacco spostato
sull'omero nuovo nello stesso punto del corpo. Rotazione dell'avambraccio e polso restano fermi: dei
punti, l'ultimo del braccio è il polso. Dalla forma del tronco si tolgono scapole e clavicole, che ora si
muovono con il braccio. Alla fine il programma controlla che spalle e attacchi siano rimasti al loro posto.

**La scheda Muscoli** (passo Analizza) ha tre riquadri.

*Modello dell'atleta.* Dice che cosa serve al calcolo e che cosa manca: i punti del corpo (spalle,
anche, ginocchia e caviglie in almeno metà dei fotogrammi; gli altri aiutano), il piano della corsa
calibrato, la massa dell'atleta (se non è registrata se ne usa una di 70 kg: angoli e muscoli non
cambiano). **Calcola** lancia il motore in un programma a parte: intanto si lavora, una barra dice a
che punto è, **Ferma** lo interrompe senza lasciare niente a metà. Se il motore non riesce o si chiude
da solo, la scheda dice perché e il lavoro fatto resta. Il motore segue una quindicina di fotogrammi
al secondo. Alla fine si legge quando è stato calcolato, in quanto tempo e di quanto, in media, il
modello dista dai punti. Se poi cambiano i punti, la calibrazione o la massa, lo stato diventa **da
rifare**: il risultato vecchio resta visibile, velato, finché non si preme **Rifai**.

Che cosa fa il motore: adatta il modello all'atleta (ogni segmento è scalato sulla lunghezza vista nel
video; coscia e gamba si misurano con il ginocchio quasi disteso), poi gli fa seguire i punti un
fotogramma alla volta. La profondità che di fianco non si vede è quella del modello in piedi con le
braccia lungo il corpo. Anche quanto l'omero è ruotato su se stesso di fianco non si vede: il modello lo
tiene vicino a zero, con un peso piccolo, e quando il gomito è piegato decidono i punti. Senza questa
guida, partendo dai «pronti» con le braccia tese, il modello poteva girarsi l'omero e restare per tutta
la prova con le braccia dritte e i gomiti lontani dai loro punti (corretto il 23/11/2026: un modello
calcolato prima va rifatto, con **Rifai**). Alla fine il motore toglie dalle lunghezze dei muscoli i
**salti brevi**: un muscolo che di colpo cambia più del 6% della sua lunghezza in piedi, resta lì e
dopo al massimo cinque fotogrammi torna dov'era è un percorso che ha sbagliato ad avvolgersi su un osso
(nella prova del 26/11/2026 il capo lungo del bicipite, per tre fotogrammi, con la spalla al massimo
dell'elevazione). Quei fotogrammi prendono la retta fra quello prima e quello dopo, e fra le note del
risultato c'è scritto quanti sono.

Il riquadro dice anche se le **braccia** hanno i muscoli: «✓ braccia con i muscoli (MoBL-ARMS)», con
l'avviso quando il calcolo è di prima e «Rifai» le aggiunge; oppure «braccia senza muscoli», con il
pulsante **Scegli il file delle braccia…**.

*Muscoli nei grafici.* Si sceglie il lato dell'atleta (**dx**, **sx**, **tutti e due**) e quali muscoli
mostrare sotto il video. In elenco ci sono sempre **i muscoli del tipo di analisi**, con accanto la loro
zona (coscia, anca, polpaccio, tronco, spalla, braccio…); finché non se ne sceglie uno a mano, i primi
sei che il calcolo ha vanno nei grafici. Le liste di partenza:

| Tipo | Nei grafici | In elenco |
|---|---|---|
| Partenza dai blocchi | grande gluteo, bicipite femorale (capo lungo), retto femorale, grande psoas, gastrocnemio mediale, soleo | deltoide anteriore, deltoide posteriore |
| Corsa, Analisi libera | bicipite femorale (capo lungo), semitendinoso, retto femorale, gastrocnemio mediale, grande psoas, grande gluteo | deltoide anteriore, deltoide posteriore |
| Ostacoli | grande psoas, retto femorale, bicipite femorale (capo lungo), adduttore lungo, grande gluteo, gastrocnemio mediale | deltoide anteriore, gran pettorale (capo clavicolare) |
| Lungo e triplo | bicipite femorale (capo lungo), retto femorale, grande gluteo, gastrocnemio mediale, deltoide anteriore, deltoide posteriore | grande psoas, soleo |

I lanci, quando ci saranno, partiranno da gran pettorale (capo sternocostale), deltoide anteriore e
posteriore, gran dorsale, tricipite (capo lungo) e sottoscapolare.

Altri muscoli si aggiungono in due modi. **Altri muscoli…** apre tutti quelli del modello, per zona del
corpo (Spalla, Braccio, Avambraccio e mano comprese): uno scelto lì va nei grafici e nell'elenco di
quell'analisi. **Cambia la lista del tipo…** apre la lista del tipo, per zona: si spuntano e si tolgono i
muscoli, quelli nuovi vanno in fondo e i primi sei (in grassetto) sono quelli dei grafici; **Come
all'inizio** torna alla lista di partenza. Vale su questo PC, per tutte le analisi di quel tipo. Un
muscolo che il calcolo non ha (le braccia in un calcolo fatto senza) resta in elenco spento, e il menu
lo mostra spento: «Rifai» lo calcola.

Nei grafici ne stanno sei alla volta, ognuno con il suo colore, che resta suo finché è scelto. I
muscoli che il modello divide in fasci (grande gluteo, grande adduttore, gran pettorale capo
sternocostale, i muscoli del tronco, i flessori e gli estensori delle dita) sono una voce sola: la media
dei fasci. Accanto a ogni muscolo c'è il suo **allungamento massimo**, in percento della lunghezza che
ha con l'atleta in piedi: un clic porta a quel fotogramma. Se ci sono cicli interi del passo (due
contatti dello stesso piede) è il più grande fra quelli; altrimenti il più grande del tratto.

Di fianco si misura solo quello che sta nel piano della corsa: le lunghezze dei muscoli che lavorano di
lato (adduttori, medio gluteo, deltoide medio) o che ruotano l'omero (cuffia dei rotatori) valgono poco.
I muscoli di avambraccio e mano cambiano lunghezza solo con il gomito, perché il polso è fermo.

I due o tre numeri che contano per il tipo di analisi stanno anche nella **scheda del tipo** (più
sopra), nel gruppo «Muscoli, dal modello».

*Angoli del modello.* Anca, ginocchio, caviglia, spalla e gomito, destra e sinistra, nel fotogramma
su cui ci si ferma: di quanto l'articolazione è piegata, zero con l'atleta in piedi (per la caviglia, in
più quando la punta sale). La **spalla** è di quanto l'omero è avanti rispetto al tronco, nel piano della
corsa: indietro è negativo, zero con il braccio lungo il corpo; il motore la calcola dalle ossa, allo
stesso modo con e senza le braccia di MoBL-ARMS. Il **gomito**: zero disteso. Non sono le misure della
scheda *Misure*, che hanno lo zero che scegli tu. In un calcolo fatto prima del 26/11/2026 la spalla non
c'è: «Rifai».

**Le curve sotto il video.** Una corsia «modello · muscoli» per lato, con una curva per muscolo: lo
zero (tratteggiato) è la lunghezza in piedi, sopra il muscolo è più lungo, sotto più corto. Un pallino
segna il massimo di ogni ciclo del passo, da un contatto del piede di quel lato al successivo, con
accanto quanto vale; senza contatti segnati, il massimo di tutto il tratto. Sullo sfondo ci sono gli
appoggi, come nelle altre corsie.

**La finestra «Muscoli e angoli».** «Ingrandisci…», nel riquadro dei muscoli, apre una finestra che
resta aperta mentre scorri il video: si sposta, si ridimensiona, e su un secondo schermo sta accanto
al video. Chiusa, il calcolo e le scelte restano nella sessione.

- A sinistra le stesse scelte della scheda (lato, muscoli, «Altri muscoli…»): cambiate qui cambiano
  anche là e sotto il video. Sotto, **Angoli nei grafici**: di anca, ginocchio, caviglia, spalla e
  gomito si sceglie quali curve mostrare.
- A destra le **curve grandi**, su tutto il tratto calcolato e non su una finestra di tempo: la
  lunghezza dei muscoli scelti (la stessa corsia che sta sotto il video), la loro **velocità di
  allungamento** e gli angoli del modello, una corsia per lato. La riga bianca è il fotogramma del
  video; un clic su una curva porta il video a quell'istante, la rotella scorre i fotogrammi.
- La **velocità di allungamento** dice quanto in fretta il muscolo si allunga (sopra lo zero) o si
  accorcia (sotto), in percento della lunghezza in piedi al secondo. Prima di ricavarla la lunghezza
  si liscia con una media su 20 millesimi di secondo, che toglie il tremolio da un fotogramma
  all'altro.
- Sotto, la **tabella dei massimi**: per ogni muscolo scelto e ogni lato l'allungamento massimo,
  quando cade rispetto al contatto o allo stacco dello stesso piede (un trattino se mancano due
  contatti di quel piede) e la velocità di allungamento più grande. Doppio clic su una riga: al
  fotogramma del massimo.
- **Esporta CSV…** salva le curve che si vedono, fotogramma per fotogramma, in formato italiano
  (punto e virgola, virgola decimale).

**Il modello sopra il video.** Nella scheda *Muscoli* il riquadro **Vista 3D** ha due caselle. La
prima, «sopra il video», disegna il modello sull'atleta, nel fotogramma: le ossa come linee bianche da
un'articolazione all'altra, la testa come un cerchio, i muscoli scelti con il loro colore. È il
controllo da fare prima di fidarsi dei numeri: **se le ossa non stanno sull'atleta, il modello non lo
sta seguendo**, e conviene guardare i punti del corpo e la calibrazione. Scorrendo e riproducendo il
modello segue il fotogramma; fuori dal tratto calcolato non si disegna. Se il calcolo è da rifare le
linee sono tratteggiate. Quello che si vede finisce anche nelle immagini e nei video esportati, finché
la casella è accesa.

Il modello vive attorno al piano della corsa: di ogni suo punto si prendono avanti e alto, e la
calibrazione li riporta sull'immagine. Se si sa dov'è la camera (la prospettiva, §9) il modello riceve i
punti del corpo già riportati ciascuno sul piano del suo lato, e sul video ogni suo punto va dove la
camera lo vede, dalla sua profondità: il lato vicino un po' più grande del lato lontano, come nel video.
Se non si sa, le due gambe e le due braccia si vedono senza la prospettiva di chi sta più vicino o più
lontano. Un modello calcolato prima che la prospettiva si correggesse è da rifare (Rifai).

**La vista 3D.** La seconda casella è «accanto al video»:
accesa, accanto al video compare lo scheletro dell'atleta con i muscoli, nello stesso fotogramma. È una
vista in più, come una seconda camera: scorrendo o riproducendo, video e modello vanno insieme, e il
bordo fra i due si trascina.

- **Da dove si guarda**: i pulsanti sopra la vista. «Dalla camera» è di fianco, dal lato da cui riprende
  la camera: è il piano in cui il movimento è misurato. Se la camera nello spazio c'è (§9), guarda
  proprio dal punto in cui sta la camera vera, e in basso lo dice: quello che sta più vicino e più
  lontano del piano della corsa si allinea come nel video. L'atleta resta grande come sempre, e la
  vista lo segue. «Di fronte» e «Dall'alto» sono le altre due viste fisse. «Libera» è di tre quarti: da lì, o da qualunque vista, **si trascina per ruotare**. La
  rotella scorre i fotogrammi come sul video, Ctrl+rotella avvicina e allontana, un doppio clic torna
  «dalla camera». La vista segue l'atleta mentre avanza.
- **Che cosa è misurato**: il **piano della corsa** è disegnato, tratteggiato e velato di arancione.
  Solo lì il movimento viene dal video. Appena si esce dalla vista «dalla camera» un avviso in basso
  ricorda che fuori da quel piano si vede il modello, non una misura.
- **Che cosa mostra** (nel riquadro): i **muscoli** scelti nei grafici, spessi e con il loro colore,
  oppure tutti quelli del modello, sottili; il **colore** del muscolo oppure quello di quanto è
  allungato (blu più corto che in piedi, grigio uguale, arancione più lungo; pieno al 15%); le ossa, il
  terreno (un quadretto è un metro), il piano della corsa e gli oggetti della scena si accendono e si
  spengono. Queste scelte sono di chi usa il programma: restano da una sessione all'altra.
- **Gli oggetti della scena** (§9: la linea di partenza, i blocchi) ci sono anche qui, arancioni e
  velati, fermi al loro posto. Lungo la corsa e in altezza stanno dove sono sul video, che è misurato.
  Di lato il video non dice niente: la linea sta a cavallo del piano della corsa, larga come una
  corsia, e ogni blocco sta sotto il piede del modello che gli è più vicino nel fotogramma dei
  «pronti» (o nel primo calcolato, se «pronti» non è segnato). Di lato, quindi, è il modello a
  metterli: non è una misura. Servono la calibrazione e il modello; gli oggetti messi senza
  calibrazione qui non ci sono.
- **Le ossa** sono le forme arrivate con i file del modello, allungate come il modello adattato
  all'atleta: non sono le ossa dell'atleta. Se quei file sul PC non ci sono, le ossa sono linee fra le
  articolazioni.
- Per il 3D il motore scrive, oltre ai numeri, dove sta ogni osso e per dove passa ogni muscolo in ogni
  fotogramma. Un modello calcolato prima che ci fosse la vista 3D non li ha: il riquadro lo dice, e
  «Rifai» li calcola.

**Il video della vista 3D.** Nel riquadro *Vista 3D*, **Esporta il video…** apre il dialogo di
*Esporta il video* (§16) con la vista 3D «da sola»: il modello come si vede nella vista 3D (stesse
scelte di ossa, muscoli, terreno, piano e oggetti; stessa inquadratura, dalla camera, di fronte,
dall'alto o com'è stata ruotata, se la vista 3D è aperta accanto al video, altrimenti quella di tre
quarti da cui parte), sullo stesso tratto e con gli stessi ralenti del montaggio, in un MP4. Dal
dialogo si può anche mettere **accanto al video**. Questa proposta non cambia la scelta che il dialogo
ricorda per le altre esportazioni. Fuori dal tratto calcolato si vede il fotogramma più vicino, con la
scritta che lo dice.

**Esportare per Blender.** Nel riquadro *Vista 3D*, **Esporta per Blender…** scrive la scena in un
file glTF binario (`.glb`): è un formato aperto, che Blender e gli altri programmi 3D aprono da soli
(in Blender: *File › Import › glTF 2.0*). Serve a fare immagini e video più curati di quelli che fa
Tekna Lab, o a mettere il movimento accanto ad altro.

- **Che cosa c'è dentro**: quello che mostra la vista 3D, su tutto il tratto calcolato. Le **ossa**, un
  oggetto per osso con il suo nome, che si spostano e girano fotogramma per fotogramma (se nel
  riquadro le ossa sono spente, o se sul PC mancano le loro forme, non ci sono). I **muscoli** scelti
  nei grafici, per i lati che si guardano, ognuno con il suo colore e il suo nome; con «tutti» anche
  gli altri, più sottili e grigi. Ogni tratto di muscolo è un tubicino che si sposta, gira e si
  allunga. Gli **oggetti della scena**, se nel riquadro sono accesi: la linea e i blocchi, fermi,
  arancioni, ognuno con il suo nome. Il terreno e il piano della corsa non ci sono.
- **Il tempo è quello vero**, in secondi. Blender di suo va a 24 fotogrammi al secondo, e un video a
  240 gli passa davanti in fretta: per avere un fotogramma del video per ogni fotogramma di Blender
  si mette a 240 la cadenza della scena (*Output › Frame Rate*).
- **Gli assi** sono quelli che il formato chiede: in Blender l'alto è z, l'atleta corre verso le y
  che calano, la sua destra sono le x che calano. Le misure sono in metri.
- Un file di un secondo di corsa pesa circa 5 MB con i muscoli scelti e 14 MB con tutti.

Nel file c'è scritto anche quello che vale per la vista 3D: fuori dal piano della corsa è il modello,
non una misura. Chi lo apre in Blender vede uno scheletro che sembra completo: va ricordato a voce.

**Che cosa non è.** La lunghezza è quella di muscolo e tendine insieme, da un capo all'altro: non la
lunghezza delle fibre, non la forza, non quanto il muscolo è attivo. Il lato lontano dalla camera è
meno preciso di quello vicino. I muscoli che lavorano di lato (adduttori, medio e piccolo gluteo) da
una camera sola valgono poco.

Il modello vale per la camera su cui è stato calcolato: su un'altra camera la scheda lo dice, e lì si
può rifare (prende il posto del primo).

### Tabella delle misure

"Tabella…": frame, tempo, valore, unità e provenienza di una misura, frame per frame. Doppio clic:
si va al frame. **Esporta CSV** in formato italiano (punto e virgola, virgola decimale), da aprire
direttamente in Excel o LibreOffice. Con più camere, "tutte le camere, nel tempo della sessione"
unisce misure, posizioni e velocità su tutto il tratto (§14).

### Disegni sul video

Gli strumenti a sinistra del video disegnano sopra il frame, come in Kinovea. Uno solo è attivo; ognuno
ha la sua lettera.

| Strumento | Tasto | Come si traccia |
|---|---|---|
| Seleziona | V | clic su un disegno: si sceglie e si trascina; le maniglie spostano un vertice |
| Mano | H | trascina l'immagine ingrandita |
| Punti del corpo | B | il clic tocca il punto scelto nell'elenco, come sempre |
| Linea, Freccia | L, F | si trascina da un capo all'altro (o due clic) |
| Polilinea, Freccia curva | P | un clic per vertice; doppio clic o Invio per finire; la curva passa da tutti i vertici |
| Matita | | a mano libera, trascinando; i punti superflui si tolgono da soli |
| Cerchio, Rettangolo | C, R | dal centro al bordo; da un angolo all'opposto |
| Etichetta, Numeri | T | un clic: il testo si scrive; i numeri vanno 1, 2, 3… |
| Angolo | A | tre clic: estremo, vertice, estremo |
| Angolo con la verticale | | dal basso verso l'alto |
| Distanza | | da un capo all'altro: metri con il piano di moto calibrato, altrimenti pixel |
| Riflettore | S | dal centro al bordo: fuori dal cerchio l'immagine si scurisce; con il centro su un punto del corpo lo segue |
| Lente | Q | dal centro al bordo: dentro il cerchio l'immagine ingrandita due volte, a pixel nitidi |

Esc annulla il disegno a metà.

- **Agganciati al corpo**: un vertice lasciato su un punto del corpo (si accende un cerchio blu con
  «segue …») segue quel punto in ogni frame in cui c'è, anche nei frame seguiti in automatico. Con
  Alt premuto il vertice resta libero. Dove il punto manca, il disegno non si vede.
- **Angolo e distanza sui punti del corpo diventano misure**: con tutti i vertici agganciati non
  nasce un disegno ma una misura libera («angolo anca dx», «distanza … - …») con la sua tabella e la
  sua provenienza. Se una misura dello stesso tipo sugli stessi punti c'è già, anche fra quelle
  standard (l'angolo interno del ginocchio), il programma lo dice e usa quella. L'angolo con la
  verticale resta un disegno: come misura vorrebbe il verso di corsa.
- **Valori**: angoli e distanze si ricalcolano dai vertici in ogni frame. Con il piano di moto
  calibrato sono veri, nel piano; senza, sono apparenti, nel piano dell'immagine (gradi e pixel), e
  la verticale è quella dello schermo.
- **Accanto al disegno scelto**: colore (arancione, blu, bianco, giallo, verde, rosso), spessore
  (sottile, medio, spesso), tratto (pieno, tratteggiato, a puntini), decimali per i valori, il testo
  delle etichette, il cestino. **Si vede**: solo in questo fotogramma, da qui in poi, fino a qui, in
  questo appoggio (dal contatto allo stacco, se segnati), sempre; «Comincia qui» e «Finisce qui»
  fissano un estremo al fotogramma corrente. Un disegno libero nasce visibile solo nel suo fotogramma,
  uno agganciato sempre. I disegni nuovi riprendono lo stile dell'ultimo cambiato. Anche un disegno ha la sua
  riga nella linea del tempo, dove può vedersi **intorno a un evento** o in più tratti (§10): vale l'ultima
  scelta fatta, qui o là.
- Lo spessore è in pixel del video: l'immagine esportata con i disegni è come a schermo, a qualsiasi
  zoom. Canc toglie il disegno scelto (se nessun disegno è scelto, toglie il punto come prima; subito
  dopo aver scelto un pezzo del montaggio, toglie quello).
- Scheda **Disegni** (passo *Analizza*): l'elenco con quando si vedono e cosa seguono; doppio clic o
  "Vai al disegno" porta al suo fotogramma e lo sceglie.
- I disegni si salvano nella sessione (dal formato 0.11): sono presentazione, non dati di misura.

---

### Due prove a confronto

Scheda **Confronto** (passo *Analizza*): la prova aperta (**A**, arancione) accanto a un'altra
sessione salvata (**B**, blu), per esempio la stessa corsa di tre settimane prima. "Scegli la prova
B…" apre la sessione B solo per guardarla: B non si modifica e non si salva.

- **Allineate su** un istante che hanno tutte e due: l'inizio delle sessioni, il via (dall'evento
  «via» o dalle fotocellule), il primo contatto destro o sinistro, un momento chiave con lo stesso
  nome. Spostandosi in A, B mostra lo stesso momento della sua corsa; dove B non riprende quel
  momento, la sua vista è velata.
- **Vista**: *affiancate* (B accanto ad A, con il bordo blu; la rotella scorre tutte e due),
  *sovrapposte* (il fotogramma di B in trasparenza sopra A, con la percentuale da scegliere: utile con
  la camera nello stesso posto), *solo A*.
- **I numeri**, A, B e la differenza A − B: i tempi delle fotocellule alle porte che hanno tutte e due,
  il contatto medio destro e sinistro, il volo medio e la frequenza dagli appoggi segnati, quanti
  appoggi, e ogni misura che hanno tutte e due nel momento allineato («…, adesso»).
- **Grafico**: una misura che hanno tutte e due, A e B sovrapposte, un secondo prima e uno dopo il
  momento corrente.
- "Chiudi il confronto" toglie B; aprire un'altra prova lo chiude da sé. Il confronto non si salva
  nella sessione: si riapre scegliendo di nuovo B.

---

## 9. Calibrazione di scena e profilo ottico

### Calibrazione di scena

La calibrazione porta le misure in metri. Si fa nel passo **Scena**, scheda **Camera e piani**, per la
camera su cui si lavora (con più camere la si sceglie in cima alla scheda). Due piani, al massimo una
calibrazione ciascuno per camera:

- **piano di moto**: il piano verticale in cui corre l'atleta; x in avanti, y in alto. È quello
  usato per tutte le misure quando c'è;
- **terreno**: x in avanti, z di traverso, in più verso la destra dell'atleta; solo per punti al suolo, da
  scegliere misura per misura.

Gli assi sono gli stessi in tutto il programma, come li usa l'ISB, la società internazionale di
biomeccanica (Wu e Cavanagh 1995): **x** in avanti nel verso di corsa, **y** in alto, **z** di traverso,
verso la destra di chi corre. Il piano della corsa ha x e y, il terreno x e z; anche la pianta, i segni a
terra e la camera di «Prepara la ripresa» usano x e z. Se le z del terreno sono state misurate dall'altra
parte, sotto il riquadro compare «la z va al contrario»: la pianta e la camera nello spazio la girano da sé,
ma conviene riscriverle.

Come si fa, con i **riferimenti**: punti fermi della scena, per esempio due paline sulla linea di corsa
con i segni a 0, 1 e 2 m, o un cono a terra.

1. Si sceglie il piano con i due pulsanti, **piano della corsa** o **terreno**.
2. Nella riga in fondo al riquadro si scrivono il nome del riferimento (vuoto: R1, R2…, quello in
   grigio), le sue misure in metri, **x** e **y** (sul terreno **x** e **z**), e se è di **controllo**. Si
   scrive con il punto o con la virgola; Invio passa dalla prima misura alla seconda e poi parte.
3. **+ Metti**, poi un clic sul segno, sul video. Esc lascia stare. Con più riferimenti
   scritti e non ancora messi, dopo un clic il programma prende in mano il prossimo.
4. Messo, un riferimento si **sposta trascinandolo** sul video: accanto c'è una lente con il video
   ingrandito quattro volte e un mirino, come per le sagome degli oggetti. Spostarlo non cambia il punto
   scelto nell'elenco dei punti.

Oppure, direttamente dal video: un **clic destro sul segno** apre accanto la scheda **Riferimento qui**.
In alto si sceglie il piano; il **Nome** propone il primo riferimento scritto e non ancora messo (o
quello che si aveva in mano), con le sue misure, e si può scegliere un altro dall'elenco o scrivere un
nome nuovo (vuoto: quello in grigio). Poi **x** e **y** (sul terreno **x** e **z**), **di controllo**, e
**Metti qui** o Invio. Sotto il nome la scheda dice che cosa succederà: va qui, si sposta qui, o è un
riferimento nuovo. A sinistra c'è la **lente**, il video ingrandito quattro volte attorno al clic, con il
mirino: il riferimento va al centro. Per **affinare** il punto senza chiudere la scheda, un clic nella
lente lo sposta lì, e **Alt e una freccia** lo spostano di un pixel del video; la lente e l'anello sul
video lo seguono. Un clic destro su un riferimento già messo apre la scheda sulle sue misure: **Salva**
le cambia e il punto resta dov'è (se lo si affina, il pulsante torna **Metti qui** e il punto si sposta),
**Togli** lo toglie dal piano come **×**. Esc, **Annulla** o un clic sul video chiudono la scheda senza
cambiare niente. Trascinare con il tasto destro sposta ancora il video ingrandito: la scheda si apre solo
con un clic fermo, e solo nel passo Scena.

Ogni riga ha il nome, le sue misure, che si correggono lì; la casella del controllo (*contr.*); **Metti**
(o **Sposta**, per un clic nuovo su un riferimento già messo) e **×**, che toglie il riferimento dal
piano. Il punto resta, con
il suo clic: un segno a terra può valere anche per il terreno, con lo stesso nome. In alto a destra nel
riquadro c'è quanti sono sul video, o **CALIBRATO**; sotto, com'è la calibrazione o che cosa manca («da
mettere sul video: B2, C», «servono almeno 4 riferimenti non di controllo»).

Con più camere lungo la pista, x è la distanza dalla partenza in tutte le camere. I riferimenti sono
punti fissi dei punti liberi, come prima: nelle sessioni di prima ci sono tutti, con i loro nomi.

- Con 6 riferimenti, oppure 4 più almeno un punto di controllo, l'errore è quantificato in
  centimetri. Con meno la calibrazione vale, ma il margine è "non quantificato". I punti di
  controllo non entrano nel calcolo e danno l'errore vero.
- **Griglia di verifica** (casella nella scheda): linee ogni 0,5 m sul piano calibrato, disegnate in
  prospettiva sul video, per controllarla a occhio. Senza calibrazione la griglia è regolare
  sull'immagine, per allineare a occhio. Si accende anche con G.
- Nella scheda *Misure* del passo *Analizza* resta una riga: com'è il piano della corsa, con il pulsante
  **Passo Scena** per tornare qui.
- Le misure in metri sono *Dichiarato* (le coordinate le misura il coach), con il margine d'errore
  della calibrazione.

### La camera nello spazio

La calibrazione di scena dice dove cade sul video un punto del piano della corsa. Di quello che sta
fuori dal piano non dice niente: un ostacolo è largo quanto la corsia, e i suoi due montanti stanno
60 cm di qua e di là dal piano. Con il **profilo ottico** (più sotto) dalla stessa calibrazione il
programma ricava anche dove sta la camera e come è girata, e allora sa dove cade sul video qualunque
punto dello spazio.

- Non c'è niente da fare: se il video ha il piano della corsa calibrato **e** il profilo ottico, la
  camera nello spazio c'è. Lo dice la scheda *Camera e piani* in fondo, con dove sta la camera («a 7,0 m
  dalla corsa, alta 1,10 m, dal profilo ottico», e accanto quello che hai detto della ripresa), e si vede
  perché gli oggetti larghi (la linea, gli ostacoli) sono disegnati con la loro larghezza, in prospettiva.
- **Come controllarla**: l'ostacolo disegnato deve cadere su quello vero, da un montante all'altro, e
  la linea disegnata sulla linea vera. Se non combaciano, la calibrazione o il profilo ottico non
  tornano.
- **Quanto è precisa** (provato su dati inventati): con 6 riferimenti ben distanti, per esempio due
  paline a 5 m con i segni a 0, 1 e 2 m, e i clic precisi a un pixel, un punto a 60 cm dal piano cade
  entro un centimetro o due. Con 4 riferimenti l'errore è due o tre volte più grande.
- **Quanto sbaglia la tua**: lo dice il programma, in fondo alla scheda *Camera e piani* («c'è · al
  bordo della corsia sbaglia di circa 1,2 cm») e in fondo alla scheda *Oggetti*. È di quanto si sposta sul video un punto al bordo della corsia, a 60 cm dal piano, se i clic
  sui riferimenti sono imprecisi quanto dice l'errore della calibrazione. Se la calibrazione non
  quantifica il suo errore (meno di 6 riferimenti, senza punti di controllo) il programma suppone
  clic precisi a un pixel, e lo scrive. **Conta solo i clic**: un profilo ottico sbagliato (di un
  altro zoom, di un altro telefono) non lo vede.
- Senza il profilo ottico la camera nello spazio non c'è, e gli oggetti larghi si disegnano solo di
  fianco, sul piano della corsa.
- Serve a disegnare gli oggetti larghi sul video e a guardare il 3D dal punto in cui sta la camera
  (§8). Le misure restano quelle del piano della corsa, con la prospettiva corretta (qui sotto).

### La prospettiva fra lato vicino e lato lontano

Il piano della corsa calibrato è un foglio verticale in mezzo all'atleta. I punti del lato vicino alla
camera stanno una decina di centimetri più in qua, quelli del lato lontano più in là: la camera li vede
spostati, e sul piano escono sbagliati di qualche centimetro (il piede vicino più basso di quello
lontano, la gamba vicina più lunga). Quando il programma sa dove sta la camera, ogni punto del corpo
torna da solo sul suo piano. Non c'è niente da fare: sul video non cambia niente, cambiano i numeri.

- **Da dove viene la camera**, in quest'ordine: dai **due piani** calibrati, la corsa e il terreno, con
  almeno due segni del terreno di traverso alla corsa (il profilo ottico non serve: la focale si stima);
  dal **profilo ottico** con il piano della corsa (la camera nello spazio, qui sopra); dalla **distanza**
  e dall'**altezza** della camera scritte nella ripresa del passo *Prova* (§4). Senza nessuna delle tre,
  niente correzione.
- **Quanto sta fuori dal piano ogni punto**: le distanze del modello generico di Pose2Sim in piedi, non
  misure dell'atleta: anche 10,5 cm, ginocchia 8,4, caviglie 9,7, punte 7,7, metatarsi 12, talloni 8,8;
  spalle, gomiti, polsi e mani 20,2. La testa e il collo restano sul piano. Quale lato è vicino lo
  dicono la camera e il verso di corsa, preso dalle anche.
- **Che cosa si corregge**: le misure, il centro di massa, velocità e frecce, la scheda del tipo (piede
  a terra, piede davanti, altezze, distanza dalla linea), i disegni di misura agganciati ai punti del
  corpo, l'inclinazione dal video dei sensori sul corpo, il modello con i muscoli e i punti passati da
  una camera all'altra. **Non si corregge** quello che sta davvero sui piani: i riferimenti della
  calibrazione, i punti liberi, gli oggetti della scena. E niente si corregge nelle analisi in cui
  l'atleta non corre di fianco (*Misure e modello 3D*, *Analisi posturale*).
- **Dove si vede**: in fondo alla scheda *Camera e piani*, la riga **Prospettiva**: «✓ corretta», con
  il lato vicino alla camera; oppure «! non corretta», con che cosa fare e due pulsanti, **Calibra il
  terreno** (passa al terreno, nella stessa scheda) e **Scrivi nella ripresa…** (apre il passo *Prova*
  sulla distanza della camera). Sopra, la riga *Camera nello spazio* dice dove sta la camera e da dove
  lo sa («a 6,5 m dalla corsa, alta 1,15 m, dai due piani»).
- **Quanto è precisa** (provato su scene inventate): con i due piani e i clic precisi a un pixel la
  camera esce entro qualche centimetro in altezza e in avanti, entro 15–30 cm in distanza; ai punti del
  corpo questo aggiunge al massimo 3 mm. L'altezza dei punti si corregge bene; la loro posizione in
  avanti dipende da quanto è giusta la distanza della camera. Se i due piani non vanno d'accordo sullo
  zero delle altezze (più di 5 cm), la camera non si prende da lì e la riga lo dice.
- **I modelli già calcolati**: con la prospettiva corretta i punti che riceve il modello cambiano, e la
  scheda *Muscoli* lo dà da rifare.

### Oggetti della scena: la linea, i blocchi, gli ostacoli, l'asse di battuta

Un oggetto della scena è una cosa ferma con un nome, una forma e delle dimensioni. Quali servono lo
dice il tipo di analisi: per la **partenza dai blocchi** la linea di partenza, il blocco davanti e il
blocco dietro; per gli **ostacoli** gli ostacoli che si vedono nel video, quanti sono; per il **lungo
e il triplo** l'asse di battuta. Gli altri tipi per ora non ne hanno. Una volta messi, gli oggetti si vedono sul video e danno le loro misure alla
scheda del tipo (§8).

Si mettono nel passo *Scena*, scheda **Oggetti** (c'è solo con un tipo che ha oggetti). La lista li
elenca: **✓** messo, **→** il prossimo, **○** manca.

- **Metti sul video**, poi un clic sul video nel punto che la barra in basso dice. **Esc** lascia
  stare. Mentre si mette, l'oggetto segue il puntatore con la sua forma.
- **Dove va il clic**. La linea: a terra, sul bordo della linea dalla parte dei blocchi, nella corsia
  dell'atleta. Un blocco: dove la sua pedana tocca terra, dalla parte della linea. Un ostacolo: a
  terra, al suo piede, sotto la sbarra, in mezzo alla corsia. L'asse di battuta: a terra, sul bordo
  dell'asse dalla parte della buca (la linea di stacco), in mezzo alla pedana.
- **Un clic sul nome** apre il riquadro dell'oggetto, con i suoi numeri; un altro clic lo chiude.
  Sul video l'oggetto scelto è più chiaro, con il nome. Un campo vuoto vuol dire «non detto»; si
  scrive con il punto o con la virgola.
- **Metti di nuovo** sposta l'oggetto con un altro clic; **Togli** cancella tutto quello che se ne è
  detto.
- **Le dimensioni non si suppongono mai.** Cambiano con l'attrezzo, la categoria, la gara e l'atleta.
  Finché una dimensione non è detta né misurata l'oggetto si disegna tratteggiato, con una misura
  qualunque, e quella dimensione fra le misure non c'è.
- **Con la calibrazione o senza.** Con il piano della corsa calibrato gli oggetti si disegnano con
  la loro forma, in prospettiva, e le distanze si misurano sul video. Con la camera nello spazio
  (qui sopra) quelli larghi anche con la loro larghezza. Senza calibrazione sono un segno sul video
  (un rombo; della linea, se il verso di corsa è dichiarato, anche la verticale).
- **mostra gli oggetti sul video** li accende e li spegne, anche nelle immagini e nei video
  esportati e nelle altre camere accanto.
- **Nella vista 3D e nel file per Blender** (§8) gli oggetti ci sono dove c'è il modello dell'atleta:
  nella vista si accendono e si spengono con la casella «oggetti» del riquadro *Vista 3D*.
- Tutto si annulla con Ctrl+Z e si salva con la sessione. Con più camere il clic è di una camera
  sola (ogni oggetto va messo in ognuna); i numeri scritti e la gara valgono per tutte.

**Prendere e trascinare le sagome sul video**

Con la scheda *Oggetti* davanti, gli oggetti messi si prendono con il mouse, con lo strumento dei punti
o con *Seleziona*. Sopra un oggetto il puntatore diventa una mano.

- **Un clic sull'oggetto** lo sceglie, come un clic sul suo nome nella lista: si apre il suo riquadro
  e compaiono le sue maniglie.
- **Trascinato, si sposta.** Lo si prende dal quadratino sul suo punto di riferimento o da una
  qualunque delle sue linee. Con il piano della corsa calibrato resta all'altezza a cui stava e
  scorre lungo la corsa, anche se il puntatore sale o scende. Tenendo premuto **Alt** va dove lo si
  porta, anche in alto e in basso. Senza calibrazione va sempre dove lo si porta. Vale come «Metti di
  nuovo», che resta.
- **La maniglia tonda** dell'oggetto scelto regola la sua dimensione: in cima all'ostacolo, su e giù,
  l'altezza; in cima alla pedana del blocco, girando, l'inclinazione. Serve il piano della corsa
  calibrato. La si porta sull'attrezzo vero e il numero che ne esce è **misurato sul video**: al
  centimetro per l'altezza, al grado per l'inclinazione. Nel campo si legge in grigio («0.76 dal
  video»), nella lista e nella scheda del tipo c'è scritto «dal video».
- **Che cosa vale di più.** Una dimensione scritta da te vale più di quella misurata; quella
  misurata vale più di quella della gara, che parla di tutti gli ostacoli e non di questo. Se
  cancelli quella scritta torna quella misurata. Una dimensione misurata conta come detta: la forma
  non è più tratteggiata e le misure che ne dipendono ci sono.
- **Quello che sta dove dice un numero non si trascina**: un blocco con la distanza scritta, un
  ostacolo messo dalla gara. Il suo quadratino è grigio, e in basso c'è scritto perché; per spostarlo
  a occhio si cancella il numero. Lo stesso per la maniglia di una dimensione scritta.
- **La lente.** Mentre si trascina, accanto al punto che si porta c'è una lente rotonda con il video
  ingrandito quattro volte, la forma dell'oggetto e un mirino: il centro del mirino è il punto di
  riferimento, o la maniglia. È lì che si guarda per mettere il punto giusto sull'attrezzo vero.
- **Alt e una freccia**, con un oggetto scelto: **Alt+←** e **Alt+→** lo spostano di un centimetro
  verso sinistra o verso destra sullo schermo; **Alt+↑** e **Alt+↓** cambiano la sua dimensione di
  un passo (un centimetro, un grado). Serve il piano della corsa calibrato. Le frecce da sole restano
  quelle di sempre: un frame, un punto dell'elenco.
- **Esc** mentre si trascina lascia tutto com'era. Ogni trascinamento è un passo che si annulla con
  Ctrl+Z.
- Le dimensioni misurate sul video si salvano con la sessione, ma «Come l'ultima volta» non le
  porta: sono di quel video, come i clic.

**Come l'ultima volta**

- Ogni volta che salvi una sessione il programma mette da parte i **numeri** che hai detto della
  scena: le distanze scritte, le dimensioni (l'inclinazione dei blocchi, l'altezza degli ostacoli),
  il numero degli ostacoli nella gara, la gara e lo zero della calibrazione. I clic sul video non si
  ricordano: sono di quel video.
- In un'altra analisi **dello stesso tipo**, in cima alla scheda *Oggetti* compare **Come l'ultima
  volta**, con sotto la data e i numeri che porterebbe. Un clic li scrive: dove quella volta si era
  detto un numero vale quello, dove non si era detto niente resta quello che c'è adesso. I clic
  restano quelli di adesso. Si annulla con Ctrl+Z.
- **Di chi.** Si ricorda una scena per tipo di analisi e per atleta, perché i blocchi sono regolati
  sull'atleta. Con un atleta scelto (§12) vale la sua ultima volta; se non ce n'è una, o se la
  sessione non ha un atleta, vale l'ultima di quel tipo, e sotto il pulsante si legge «con un altro
  atleta» quando è così.
- **Gli ostacoli** si riprendono solo se nella scena non ce n'è ancora nessuno: se ne hai già messi
  restano i tuoi, e vengono solo la gara e lo zero. Quelli che avevano il numero nella gara tornano
  al loro posto senza clic, con il piano della corsa calibrato; gli altri sono da mettere, con la
  loro altezza già detta.
- **Lo zero della calibrazione** vale se i riferimenti sono messi come l'altra volta: se gli ostacoli
  disegnati non cadono su quelli veri, va corretto.
- Il pulsante non c'è quando non c'è niente da riprendere: nessuna analisi di quel tipo salvata con
  dei numeri, o numeri già uguali a quelli di adesso.
- I numeri ricordati stanno in un file della cartella dati dell'utente
  (`~/.local/share/tva/scene/ultime.json`), mai nel repository: solo numeri e chiavi, e dell'atleta
  l'identificativo casuale dell'anagrafica, mai il nome. Cancellare il file fa dimenticare tutto.

**La linea e i blocchi** (partenza dai blocchi)

- Messa la linea, il programma prende in mano da solo il blocco davanti e poi quello dietro: tre
  clic di fila.
- **dalla linea**: i metri dalla linea, fra il bordo della linea e il punto in cui la pedana tocca
  terra. Si può lasciare vuoto: allora la distanza si misura sul video, dal clic, e nel campo si legge
  in grigio («0.52 dal video»). Se la scrivi, vale il tuo numero.
- **Un numero scritto vale più del clic.** Con il piano della corsa calibrato e la linea messa, il
  blocco con la distanza scritta si disegna dove dice il numero, all'altezza della linea: se sul
  video non cade sul blocco vero, il numero o la calibrazione non tornano. Il riquadro mette accanto
  quello che dice il clic («Sul video, dal clic: 0.49 m»). Per rimetterlo a occhio si cancella il
  numero.
- **inclinazione**: i gradi della pedana da terra, fra 10 e 90. Si scrive, o si misura sul video
  con la maniglia in cima alla pedana (qui sopra): la linea della pedana disegnata va portata sulla
  faccia della pedana vera. La pedana disegnata è lunga 20 cm: è un disegno, non una misura.
- Sul video la linea è la verticale sopra di lei (tratteggiata, alta un metro e mezzo); con la camera
  nello spazio anche la striscia a terra, da un bordo all'altro della corsia.

**Gli ostacoli**

- **Quanti se ne vuole**: in fondo alla lista c'è «un ostacolo» (poi «un altro ostacolo») con
  «Metti sul video». Se ne mette uno per ognuno che si vede nel video; quelli fuori dall'immagine non
  servono.
- **Gara**, in cima alla scheda: è facoltativa. Scelta la gara (categoria e distanza, per esempio
  «Allievi · 110 hs»), l'altezza degli ostacoli viene da lei, e sotto si leggono quanti sono, quanto
  sono alti, a quanti metri sta il primo e ogni quanto stanno gli altri. Le gare sono quelle della
  tabella ufficiale: FIDAL, «Disposizioni Generali 2026», pagina 31, dagli Esordienti ai Seniores. Le
  altezze sono al centimetro, come in quella tabella (1.06, 1.00, 0.91, 0.84, 0.76, 0.60, 0.50).
- **altezza**: quella della gara, in grigio nel campo («0.91 dalla gara»), finché non ne scrivi una
  tua; cancellandola torna quella della gara. Sotto il campo ci sono le altezze delle gare, da
  scegliere con un tocco: servono soprattutto senza gara. In allenamento, con ostacoli più bassi, si
  scrive l'altezza vera, fra 0,20 e 1,30 m. Se non la sai, si misura sul video con la maniglia in
  cima all'ostacolo (qui sopra): allora vale quella, anche con una gara scelta.
- **numero nella gara** (solo con una gara): quale ostacolo è, contando da 1 dalla partenza. Con il
  numero il programma dice a quanti metri dalla partenza sta («Dalla partenza: 32.00 m, dalla gara»)
  e lo chiama «ostacolo n° 3». A un secondo ostacolo il numero viene proposto da quello del primo e
  da quanti intervalli di gara li separano sul video.
- **Dall'ostacolo prima**: con due ostacoli nel video e la calibrazione, nel riquadro del secondo si
  legge quanto dista dal primo, misurato sul video. In gara dovrebbe essere l'intervallo della gara.
- **Senza clic, dalla partenza**. Se il piano della corsa è calibrato con i metri contati dalla
  partenza (come con più camere lungo la pista, §14), il programma sa già dove stanno gli ostacoli
  della gara. Scelta la gara, sotto compare «Lo zero della calibrazione sta a … m dalla partenza»: si
  scrive **0** se la calibrazione conta dalla partenza, o i metri a cui sta il suo zero (per esempio
  30, se la prima palina è a 30 m). Da quel momento:
  - **Metti gli ostacoli che si vedono** mette, senza clic, tutti gli ostacoli della gara che cadono
    dentro il video, ognuno con il suo numero;
  - un ostacolo che ha il suo numero sta dove dice la gara, non dove si è fatto clic. Se sul video
    non cade sull'ostacolo vero, lo zero o la calibrazione non tornano; il riquadro mette accanto
    quello che dice il clic («Dal clic: 31.94 m dalla partenza»). Per metterlo a occhio si cancella
    il suo numero;
  - a un ostacolo messo con un clic il programma dà il numero di quello della gara più vicino, se è
    vicino davvero (entro un quarto dell'intervallo); altrimenti dice solo a quanti metri dalla
    partenza sta, più o meno;
  - vale per tutte le camere della sessione che hanno la stessa calibrazione.
- Sul video l'ostacolo si disegna di fianco: il piede, che va all'indietro verso chi arriva, e il
  montante fino alla cima. Con la camera nello spazio si disegna intero: i due piedi, i due montanti e
  la sbarra, da un bordo all'altro della corsia. La larghezza (1,20 m), i piedi (70 cm) e la sbarra
  sono misure di disegno, non lette sul regolamento: quella che conta, l'altezza, si dice.

**L'asse di battuta** (lungo e triplo)

- Un oggetto solo, senza numeri da scrivere: si mette con un clic sulla linea di stacco.
- Sul video si disegna di fianco: l'asse a terra, che finisce sulla linea di stacco, e un segno
  sopra la linea. Con la camera nello spazio anche da un bordo all'altro della pedana. La larghezza
  (20 cm) e la lunghezza (1,22 m) sono misure di disegno.
- Da lei viene, nella scheda del salto, quanto la punta del piede sta prima della linea di stacco.

Gli oggetti stanno nel piano della corsa: di un blocco si vede il fianco, e i due blocchi, che nella
realtà sono uno a destra e uno a sinistra della linea di corsa, qui stanno sulla stessa linea.

### La scena vista dall'alto

Nel passo **Scena** la terza scheda, **Dall'alto**, disegna com'è stata la ripresa vista dall'alto, in scala: la pista
con le sue corsie, l'asse di corsa (in arancione: il piano della corsa calibrato visto dall'alto, in mezzo alla corsia
dell'atleta, con la punta nel verso di corsa), gli oggetti messi, le paline della calibrazione, la camera e il tratto
di pista che vede. Si corre da sinistra a destra; la destra dell'atleta è in basso.

- **I metri** si contano dalla linea di partenza, se c'è ed è sul video; altrimenti dalla partenza, se nella scheda
  *Oggetti* è detto a quanti metri sta lo zero della calibrazione; altrimenti dallo zero della calibrazione. La riga in
  cima alla scheda dice quale.
- **La pista** si sceglie: **All'aperto** e **Indoor, rettilineo** hanno le corsie di 1,22 m della regola (World
  Athletics, *Competition and Technical Rules* 2022, TR14: compresa la linea di destra, con linee di 5 cm); **Indoor,
  anello** ha corsie larghe a scelta fra 0,90 e 1,10 m, e la larghezza va scritta; **Su misura** per una pista non
  standard, con la larghezza misurata con il metro. Poi quante corsie (di partenza 8, sull'anello 6) e quella
  dell'atleta: le corsie si contano da sinistra a destra guardando nel verso di corsa, quindi la corsia dopo quella
  dell'atleta è alla sua destra. **Senza corsie** (un corridoio, un prato, una palestra) restano l'asse e la larghezza
  del campo. **Campo da … a …** dice da dove a dove guardare la scena; vuoto, la scena lo decide da quello che c'è, e
  la pianta mostra comunque tutta la pista che ci sta. Un campo detto è segnato in arancione sotto il righello.
- **La camera** è quella della prospettiva (dai due piani, dal profilo ottico o dalla ripresa: la riga
  *Prospettiva* di *Camera e piani*): a quanti metri dall'asse, quanto è alta, e da dove lo si sa; accanto, quello
  che dice la ripresa se la camera non viene da lì. **Quello che vede**: il tratto dell'asse fra i due bordi
  dell'immagine, a terra, che viene dalla sola calibrazione del piano della corsa, e quanti millimetri vale un pixel
  sul piano della corsa a un metro d'altezza.
- **Gli oggetti** sono gli stessi della scheda *Oggetti*: quelli messi sul video con un clic hanno «✓ sul video»,
  quelli di cui si è scritta solo la distanza «solo in metri» (tratteggiati nella pianta). Se la distanza è
  dalla linea e la linea non è sul video di questa camera (o è dalla partenza e la partenza non è detta), non si
  sa dove disegnarlo: sta solo nell'elenco, «fuori pianta». Le **fotocellule** importate nella prova (§15)
  compaiono da sole, una per porta, ai loro metri dalla partenza: sulla pianta quando i metri si contano dalla linea di
  partenza o dalla partenza, altrimenti nell'elenco, «fuori pianta»; il via non è una porta e non si disegna. Le
  **paline** sono i
  riferimenti del piano della corsa, una per ogni x, con i loro segni; i **segni del terreno** compaiono di traverso
  quando la camera viene dai due piani, che dicono da che parte stanno.
- **I segni** sono quello che il coach mette a terra per la prova: un nastro, un cono, un segno di gesso.
  **+ Aggiungi un segno** ne mette uno, «segno 1» (o il primo numero libero), a metà del campo, sull'asse; sotto
  l'elenco si scrive il nome, **avanti, x** (i metri lungo la corsa) e **di traverso, z** (dall'asse di corsa: in
  più a destra dell'atleta, in meno a sinistra). Si sposta anche trascinandolo sulla pianta, piccola o grande, a passi di
  5 cm (la manina chiusa mentre si trascina): si lascia dentro quello che la pianta mostra, e la pianta si allarga
  per mostrare i segni anche fuori dalla pista. Toccarlo senza spostarlo lo sceglie. **Togli** toglie il segno
  scelto e non ne sceglie un altro. Nella pianta è una crocetta arancione chiaro con il suo nome; nell'elenco ha
  «solo in metri», perché non si mette sul video. Nell'anteprima della libreria i segni si guardano soltanto. Un
  segno conta i metri da dove li contava la pianta quando è stato messo: se poi la pianta li conta da un'altra parte
  (per esempio la linea non è più sul video) il segno sta solo nell'elenco, «fuori pianta», con detto da dove era
  contato.
- Una riga scelta nell'elenco si accende nella pianta. La pista e i segni stanno nella sessione, con la scena: Ctrl+Z
  li annulla, e «Come l'ultima volta» li lascia come sono.
- **Grande, al posto del video**: nel passo *Scena*, sotto il video, accanto alla scelta della disposizione,
  l'interruttore **Video · Dall'alto**. Con «Dall'alto» la stessa pianta prende il posto del video (e delle camere
  accanto), grande e in scala, e nel pannello si apre la scheda *Dall'alto* con la pista e le misure; la riga scelta
  si accende anche lì. «Video» torna al video; uscendo dal passo *Scena* il video torna da solo.

**Come farla: preparare la prossima ripresa.** In cima alla scheda *Dall'alto*, e sopra la pianta grande,
l'interruttore **Com'è stata · Come farla**. Con «Come farla» la scheda e la pianta lavorano su una copia della
scena: la prova aperta non cambia. All'inizio la copia è com'è stata la ripresa; tratteggiata resta la camera di
com'è stata, con i bordi di quello che vedeva.

- **La camera** si trascina sulla pianta, piccola o grande, oppure se ne scrivono i numeri nel riquadro *Camera*:
  **Avanti** (dove sta lungo la corsa), **Dall'asse** (in più a destra dell'atleta, in meno a sinistra), **Alta** e
  **Girata** (in pianta, in più verso il verso di corsa; zero quando guarda dritta verso l'asse). Mentre la si
  trascina il cono la segue. **Ottica** dice quanto vede la camera: «dalla ripresa di questa prova» (dal profilo
  ottico della prova o, senza, da quanto la camera vedeva dell'asse), un dispositivo della libreria con il suo
  profilo ottico, o «nessuna»: senza un'ottica il cono non c'è, e la pianta lo dice. Il conto è quello della camera
  a foro stenopeico, in bolla; la distorsione dell'obiettivo non si conta, quindi conviene un po' di margine ai
  bordi.
- **Le paline** si trascinano lungo l'asse (restano sull'asse); **i segni** si aggiungono, si correggono e si
  tolgono come in com'è stata, ma nella copia. La pista si può cambiare anche lei, nella copia. La linea, gli
  ostacoli, l'asse di battuta e le fotocellule restano dove sono nella prova; i blocchi sono dell'atleta.
- **Che cosa cambia da com'è stata** elenca le differenze («Camera: avanti 3,0 → 3,6 m, dall'asse 6,0 → 7,0 m»);
  **Rimetti com'era** riporta la copia com'è stata la ripresa. **Quello che vedrai** dice dove sta la camera (fuori
  dalla pista e di quanto, o in quale corsia), che cosa entra nell'inquadratura e che cosa resta fuori (i blocchi
  con il loro margine, la linea, le paline, gli ostacoli, l'asse di battuta, le fotocellule, i segni), da dove a
  dove si vede l'asse e quanti millimetri vale un pixel, con accanto i numeri di com'è stata.
- La copia sta nella sessione: si salva con la prova, Ctrl+Z vale anche lì, «Come l'ultima volta» la lascia com'è.
  **Salva nella libreria come scena da fare…** la mette nella libreria delle scene con un nome: la camera da
  piazzare (dove, quanto alta, quanto girata, con quale profilo ottico), i riferimenti in metri con le paline
  spostate e nessun clic, perché la camera sarà un'altra, la pista, gli oggetti in metri e i segni. **Foglio per il
  campo…** fa il foglio da portare in pista (qui sotto).

**Prepara la ripresa, senza video.** Dalla pagina iniziale **Prepara la ripresa…** (per il tipo scelto), e nella
libreria **+ Prepara una scena nuova…**, aprono una finestra sua: a sinistra la pianta grande, a destra la scena da
fare. Senza video i metri si contano dalla linea di partenza, che sta a 0.

- **Parti da** la pista vuota (la linea, l'asse nella corsia dell'atleta, la camera appena fuori dalla pista, da
  piazzare) o da una scena della libreria del tipo: la sua pista, i segni, le paline con le loro altezze e la
  camera; quella di partenza resta com'è. Una scena da fare si riapre dalla libreria con **Modifica…** e si risalva
  al suo posto, con quante volte è stata usata.
- **Nome** della scena: la prova e il posto, senza nomi di atleti. **Pista** come nella scheda *Dall'alto*.
- **Camera** come in «Come farla»: si trascina o se ne scrivono avanti, distanza dall'asse, altezza e girata;
  **Ottica** è un dispositivo della libreria con il suo profilo ottico, o «nessuna» (senza, il cono non c'è).
- **Paline**: **+ Palina** ne aggiunge una due metri dopo l'ultima, con i segni della precedente; si sposta
  trascinandola sull'asse o scrivendo dove sta, e in **Segni a** si scrivono le altezze dei suoi segni da terra,
  separate da punto e virgola («0; 1; 2»). Per calibrare il piano della corsa servono almeno quattro segni: la
  pianta lo dice finché mancano. **Segni a terra**: nastri e coni, come nella scheda *Dall'alto*.
- **Che cosa cambia** (partendo da una scena) e **Quello che vedrai** come in «Come farla»; tratteggiata, la camera
  della scena da cui si è partiti («com'era»). **Salva nella libreria** la mette fra le scene, da fare: le paline
  diventano i riferimenti del piano della corsa (R1, R2… dalla prima palina), in metri dalla linea, senza clic.
  **Foglio per il campo…** come in «Come farla». Chiudere senza salvare si chiede.

**La scena da fare diventa vera.** Usata per la prima prova (dalla pagina iniziale o dalla libreria), la scena da
fare scrive la pista, gli oggetti, la camera e i riferimenti da mettere sul video, uno dopo l'altro nel passo Scena;
non c'è la striscia «la camera si è mossa?», perché i clic non ci sono ancora. Quando il passo Scena ha il ✓, una
striscia sul video chiede **Aggiorna la scena** o **No**: con «Aggiorna la scena» la scena della libreria prende i
clic di questa prova (lo stesso nome, lo stesso posto, quante volte è stata usata, e dove andava piazzata la
camera), e per i ragazzi dopo si parte calibrati, se la camera resta dov'è. La domanda si fa una volta sola.

**Il foglio per il campo.** **Foglio per il campo…**, in «Come farla» e nella finestra «Prepara la ripresa», apre
un menu: **Salva PDF…** (un A4) e **Stampa…** (la finestra della stampante). Il foglio si prepara con quello che è
scritto in quel momento, anche nei campi non ancora confermati, e la prova non cambia.

- In alto il nome della scena (per una prova aperta «Prossima ripresa», mai il nome del file), il tipo, la pista e
  da dove si contano i metri, e in arancione quello che la scena non dice e conta per le misure (una larghezza delle
  corsie non scritta, una palina senza segni, paline che non bastano per calibrare); poi la pianta in scala, con i
  colori da carta e solo quello che va messo in pista: le corsie, la linea, le paline con la loro lettera, i segni,
  la camera e quello che vede. La pianta mostra tutto, anche fuori dal campo di analisi.
- **Da mettere in pista**: una riga per cosa, con la casella da spuntare a penna. La linea di partenza; le paline,
  con una lettera dalla linea in avanti (A, B…, le stesse della pianta) e le altezze dei loro segni; gli oggetti che
  restano dove sono (blocchi, ostacoli con l'altezza, asse di battuta, fotocellule con un palo per parte appena
  fuori dalle righe della corsia, riferimenti a terra della calibrazione); i segni del coach; la camera, con
  l'altezza da terra al centro dell'obiettivo e come va girata. Una cosa che non sta sulla pianta (si sa solo la sua
  distanza dalla partenza, o un segno contato da un'altra parte) va nella tabella lo stesso, con la sua distanza.
- Ogni cosa ha due misure da righe che in pista ci sono. **Lungo la corsa** dalla linea di partenza («4,00 m dopo la
  linea», «sulla linea»; se la scena non ha la linea, da dove la pianta conta i metri, ed è scritto). **Di
  traverso** dalla riga della corsia più vicina, dal bordo della riga dalla parte della cosa, dove si aggancia il
  metro: «a metà della corsia 4: 0,59 m dalla riga fra corsia 3 e 4», «nella corsia 5, 0,21 m dalla riga fra corsia
  5 e 6», «sulla riga fra corsia 4 e 5», «1,49 m fuori dalla riga esterna della corsia 8». Le righe sono larghe 5 cm
  e la corsia 1,22 m compresa la riga di destra (World Athletics, TR14): l'asse di corsa sta a metà dello spazio fra
  le due righe. Senza corsie si misura dall'asse di corsa, da segnare prima a terra.
- **Controllo della camera**: la diagonale con la rotella, da terra sotto l'obiettivo fino a ogni palina (senza
  paline, fino a dove la linea incrocia l'asse di corsa): se torna, la camera è al suo posto anche se una delle due
  misure era un po' storta; e che cosa si vede al centro dello schermo.
- **Telefono**: il dispositivo della libreria con il suo obiettivo, risoluzione e fps, o «lo stesso della prova».
  **Quello che vedrai**: che cosa entra nell'inquadratura (le paline con la loro lettera), da dove a dove si vede
  l'asse e quanto vale un pixel, senza confronti. In fondo le regole delle misure. Sul foglio non c'è nessun dato
  dell'atleta.
- Di solito sta tutto su un foglio; con tante cose (una scena di ostacoli, tanti segni) la tabella continua sul
  foglio dopo, e una riga non si spezza mai fra due fogli. Un PDF che c'era si sostituisce solo a foglio scritto.

Provata solo su scene inventate; il foglio non è ancora stato portato in pista.

### La libreria delle scene

Un test su dieci ragazzi: la pista, le camere, la calibrazione sono sempre le stesse, cambia solo chi corre. La scena
si salva una volta con un nome e si riprende per il ragazzo dopo, senza ricalibrare.

- **Che cosa tiene una scena**: il tipo di analisi, la pista, gli oggetti della scena (la linea, gli ostacoli,
  l'asse di battuta) con i loro clic, i segni a terra, la gara e lo zero dalla partenza; e per ogni camera,
  nell'ordine (la prima, la seconda…), la grandezza del video, il profilo ottico, il verso di corsa, distanza,
  altezza e allineamento della ripresa, e la calibrazione dei due piani **con i clic dei riferimenti**. Non tiene i
  blocchi, che sono dell'atleta («Come l'ultima volta» li riporta per lui), la nota della ripresa, i nomi dei file
  dei video, né niente dell'atleta. Nel nome della scena la prova e il posto, mai il nome di un atleta.
- **Dove si gestiscono**: menu ≡ → **Libreria delle scene…**. A sinistra le scene, a destra la pianta di quella
  scelta (com'era quando si è salvata) e che cosa contiene. **Salva la scena di questa prova…** mette nella libreria
  la scena della prova aperta (serve il piano della corsa calibrato); poi **Rinomina…**, **Duplica**, **Elimina…**
  (chiede conferma: non si recupera; le sessioni che l'hanno usata restano come sono). **Usa per questa prova** la
  mette nella prova aperta, se è dello stesso tipo di analisi; Ctrl+Z la toglie. Le scene stanno nella cartella dati
  dell'utente (su Linux ~/.local/share/tva/scene/libreria), un file per scena.
- **Le scene da fare** (preparate con «Come farla» o con «Prepara la ripresa») hanno «da fare» nell'elenco e, nei
  dettagli, dove piazzare la camera. **+ Prepara una scena nuova…** ne prepara una senza video, **Modifica…** riapre
  quella scelta. Usate per una prova, scrivono la pista, gli oggetti in metri, la distanza e l'altezza della camera
  e i riferimenti da mettere sul video uno dopo l'altro; calibrata la prova, la scena si può aggiornare con i suoi
  clic (sopra, «La scena da fare diventa vera»).
- **Nel passo *Scena***, sopra le schede, una riga dice da dove viene la scena della prova («Campo di casa», «presa da
  un altro lavoro», «calibrata · non salvata», «da calibrare») e ha due pulsanti.
  - **Salva…** mette la scena della prova nella libreria: chiede solo il nome (serve il piano della corsa calibrato).
    Se la prova viene già da una scena della libreria chiede se aggiornare quella o farne una nuova; le prove già
    fatte restano come sono. Una prova con meno camere della scena non la può aggiornare: ne salva una nuova.
  - **Carica ▾** apre un riquadro con le ultime scene salvate di quel tipo di analisi (un clic e la scena è nella
    prova), **Da un altro lavoro…** e **Libreria delle scene…**.
- **Da un altro lavoro…** apre la finestra **Carica una scena**, con due elenchi: **Altri lavori** (le sessioni salvate
  o aperte di recente su questo computer e quelle nella cartella della prova aperta; **Sfoglia…** per un file che sta
  altrove) e **Scene salvate**, tutta la libreria. Di quella scelta si vedono la pianta e che cosa contiene; sotto, **Che
  cosa prendere**: **camera e calibrazione**, **pista e segni a terra**, **oggetti della scena**. Così da una prova con
  la camera in un altro posto si prende solo la pista. **Carica in questa prova** la scrive; Ctrl+Z la toglie.
  - Dell'altro lavoro si legge solo la scena: dell'atleta non si prende niente, e il nome del file non resta scritto
    in questa prova. Il video dell'altro lavoro può anche non esserci più.
  - Senza «camera e calibrazione» i clic degli oggetti non valgono (sono di quell'inquadratura): restano i metri, e
    il programma dice quali oggetti mettere sul video.
  - Da una prova di un altro tipo di analisi si prendono la camera e la pista, non gli oggetti.
- **Dove si sceglie all'inizio**: nella pagina iniziale, scelto il tipo, il riquadro **Scena della prova** propone le
  scene di quel tipo, con già scelta quella usata l'ultima volta, oppure **Nessuna: la calibri tu**. «Apri video…» (o
  la registrazione di Tekna-Cam Lab) apre la prova con la scena già messa: si parte calibrati.
- **Il controllo**: subito dopo, sul video si accende la griglia di verifica e in alto a sinistra una striscia dice
  «la camera si è mossa?». Se la griglia cade sulle righe della pista e sulle paline, **Va bene** (la griglia torna
  com'era); se no, **Ricalibra**: i clic di quella camera si tolgono, quelli dei riferimenti e quelli degli oggetti
  della scena (i metri e le distanze scritte restano; i blocchi no, sono dell'atleta), e il passo Scena fa rimettere
  sul video i riferimenti uno dopo l'altro, prima quelli del piano della corsa e poi quelli del terreno; alla fine
  dice quali oggetti rimettere nella scheda «Oggetti». La griglia è l'unico controllo: i conti della calibrazione
  con gli stessi clic tornano uguali anche se la camera si è mossa. La striscia è della prova che viene dalla
  scena: aprendo un'altra prova, o togliendo la scena con Ctrl+Z, se ne va.
- **Una prova con più camere di quelle della scena**: la scena mette le sue camere, nell'ordine; i clic degli oggetti
  sulle altre camere restano.
- **Se il video è di un'altra grandezza** (un altro telefono, un'altra risoluzione) i clic non valgono: restano i
  riferimenti in metri, da rimettere sul video, e il programma lo dice. Lo stesso per il profilo ottico.
- **Con più camere** la scena le abbina ai video nello stesso ordine; quando si aggiunge il video della seconda
  camera, prende la seconda camera della scena. Aprire tanti video insieme, uno per ragazzo, verrà più avanti.
- Provata solo su scene inventate.

### Profilo ottico

L'obiettivo deforma l'immagine, soprattutto ai bordi: cambia la scala da un punto all'altro e crea
accelerazioni finte. Il profilo ottico la corregge sui punti (mai sul video).

1. "Bersaglio da stampare…": una scacchiera o un pannello ChArUco, da stampare al 100% e incollare
   su un piano rigido.
2. Si riprende il bersaglio con **lo stesso telefono e la stessa modalità** delle analisi
   (risoluzione, fps, obiettivo, zoom; stabilizzazione spenta), muovendolo piano su tutta
   l'immagine, anche ai bordi, e inclinandolo.
3. Menu *Dispositivi* → Profili ottici → "Nuovo dalla ripresa del bersaglio…" → "Analizza la
   ripresa" → "Salva nella libreria".
4. Passo *Scena*, scheda *Camera e piani* → accanto a «Profilo ottico», **Cambia…** → "Usa per questo
   video" (solo se la risoluzione coincide).

Il risultato dichiara errore di riproiezione, viste usate e **copertura** (quota dell'immagine
toccata dal bersaglio); avvisa con meno di 10 viste, copertura sotto il 60% o riproiezione sopra
1 px. Il profilo vale per tutte le misure, la calibrazione e le forze.

---

## 10. Eventi, momenti chiave e linea del tempo

### Eventi

Scheda *Eventi*:

- **contatto dx / sx**: nel **primo frame con il piede a terra**;
- **stacco dx / sx**: nel **primo frame con il piede in aria**;
- **momento chiave… (M)**: un evento con l'etichetta che vuoi (sparo, 10 m, massima flessione…);
  le etichette già usate vengono riproposte;
- **togli eventi del frame**.

Gli eventi del frame compaiono in alto a sinistra sul video. L'elenco della scheda li mostra tutti,
con frame e tempo. Contatti e stacchi servono a forze, passi, appoggi, IMU e cronometri; le
etichette libere a cronometri e navigazione.

**Momenti chiave che sono contatti o stacchi.** Un momento chiave che nel nome dice tipo e piede vale
come contatto o stacco, anche con un numero o un ordinale: "contatto sx 2", "primo appoggio sx",
"Primo stacco sx", "2° contatto dx", "stacco destro". *Appoggio* vale come contatto; *destro/destra*
e *sinistro/sinistra* come dx e sx. Il nome scritto resta com'è. Un nome con altre parole resta un
momento chiave ("massima flessione in appoggio sx"). Un cronometro su "contatto sx" conta anche
questi; uno sul nome esatto ("contatto sx 2") solo quello.

### La lista del tipo

Con un tipo di analisi che la prevede (§3), in cima alla scheda *Eventi* c'è la lista degli eventi che
quel tipo chiede, in ordine:

| Tipo | Eventi della lista |
|---|---|
| Partenza dai blocchi | «pronti», via, primo movimento, stacco dal blocco dietro, uscita (stacco dal blocco davanti), primi passi (contatti e stacchi) |
| Corsa libera o lanciata | contatti e stacchi |
| Ostacoli | stacco d'attacco, contatto dopo l'ostacolo, contatti e stacchi fra gli ostacoli |
| Lungo e triplo | stacco del salto, atterraggio in buca (solo per il triplo), contatti e stacchi degli ultimi passi |

- **✓** l'evento c'è, con il tempo dal via (o il frame, finché il via non è segnato); **→** è il
  prossimo da segnare; **○** manca.
- **Segna qui**, o il tasto **Invio**, segna il prossimo evento nel frame in cui sei e accende quello
  dopo. Passando sopra il nome si legge in quale frame va segnato.
- Un clic sul nome di un evento segnato porta a quel frame.
- Un evento **facoltativo** (l'atterraggio in buca, che serve solo ai tre balzi del triplo) ha il suo
  «Segna qui», ma la lista non lo aspetta: non è mai il prossimo, Invio non lo segna, e finché manca
  non si conta.
- L'ordine non è obbligato. Gli eventi della lista sono momenti chiave con un nome fisso (`pronti`,
  `via`, `primo movimento`, `stacco dal blocco dietro`, `uscita dai blocchi`): si possono segnare anche
  con «momento chiave…», scrivendo quel nome. Il via di una prova di Tekna Dok c'è già.
- I passi si segnano con i pulsanti dei contatti e degli stacchi, o dai sensori dei piedi: la riga è
  fatta quando c'è almeno un contatto e uno stacco.
- Per togliere o spostare un evento: «togli eventi del frame», poi lo si segna di nuovo.
- Lo stacco dal blocco non dice quale piede: è un momento, non entra negli appoggi né nella tabella
  dei passi. Lo stesso per lo «stacco d'attacco» e il «contatto dopo l'ostacolo»: sono momenti, con i
  nomi fissi `stacco d'attacco` e `contatto dopo l'ostacolo`; e per lo «stacco del salto» e
  l'«atterraggio in buca» (`stacco del salto`, `atterraggio in buca`). Per avere anche i passi (e la lunghezza
  dei tre passi nella scheda) lo stesso frame si segna anche con i pulsanti dei contatti e degli
  stacchi.

### Appoggi e voli

Nella scheda *Eventi*, **Appoggi e voli** sceglie da dove prendere gli appoggi da mostrare: non
mostrarli, dagli eventi segnati (contatto e stacco di ogni appoggio), dagli IMU dei piedi (le proposte
di *Appoggi dagli IMU*, con la soglia e il verso scelti lì), oppure tutti e due a confronto. Il colore
è lo stesso ovunque: **destro verde, sinistro rosso**, il volo vuoto (grigio); le proposte dell'IMU sono
tratteggiate, più chiare se incerte.

- **Sotto la linea del tempo** due strisce, piede destro e sinistro (quattro con il confronto: eventi
  sopra, IMU sotto). Passando sopra una fascia: durata dell'appoggio e del volo che segue; un clic porta
  al suo contatto. Contatti e stacchi non sono più segni sulla linea: sono gli estremi delle fasce.
  **Se a un contatto manca il suo stacco** (o a uno stacco il suo contatto) non c'è un appoggio e non c'è una
  fascia: il suo segno resta sulla linea, e nell'elenco degli eventi c'è scritto in arancione quale manca.
  Basta segnare l'altro. Fa eccezione l'ultimo contatto, se il video finisce durante l'appoggio.
- **Nei grafici dei sensori** lo sfondo è colorato durante ogni appoggio, con la durata scritta in alto;
  nella corsia più bassa anche la durata dei voli (in grigio), se c'è spazio. La corsia dell'IMU di un
  piede mostra solo i suoi appoggi: si vede subito se il picco d'impatto cade all'inizio della fascia.
- **Fase sul video** (interruttore): in basso al centro «appoggio dx · 46/112 ms» o «volo · 72/128 ms»,
  da quanto dura e per quanto. Con il confronto vale la fase dagli eventi; dall'IMU è segnata "(IMU)".
  Entra nelle immagini salvate.
- Il volo va dallo stacco di un piede al contatto dell'altro, nella stessa fonte.

### Linea del tempo

Sotto il video, a tutta larghezza:

- il cursore azzurro è il frame corrente; si trascina o si clicca;
- ogni evento è un segno: **contatti in verde, stacchi in arancione, momenti chiave e altre
  etichette in giallo**, più alti;
- un clic vicino a un segno porta esattamente al suo frame; passando sopra si legge l'etichetta;
- **Ctrl+→ / Ctrl+←** (o Segno ▶ / ◀ Segno) vanno da un segno all'altro;
- dove la rete ha riconosciuto i punti del corpo (§6) c'è una **striscia dei punti**: azzurra dove i
  punti ci sono, grigia dove almeno uno su quattro è stimato, **gialla nei tratti da controllare**, con
  un rombo arancione dove un punto l'hai segnato tu. Un clic sul giallo porta all'inizio del tratto;
- con i sensori allineati, una **fascia verde** segna il fermo in piedi da cui si contano dritti (§15,
  *Il reset dei sensori e l'inclinazione*);
- con più camere, sotto c'è **una traccia per camera** (§14);
- con degli eventi, la corsia delle **immagini chiave**: un quadratino per ogni fotogramma con eventi, pieno
  (arancione) se va nella **fascia delle immagini chiave** del video esportato (§16). Un clic lo mette o lo toglie;
  il tasto destro sceglie insieme tutti i contatti, i contatti e gli stacchi, i momenti chiave, o nessuno, della
  camera su cui si lavora (le scelte fatte sulle altre camere restano). Cambiato un evento, la sua scelta non vale
  più;
- per ogni cosa sul video la sua **riga**, nel gruppo **«sul video»**: le misure, il centro di massa, il suo asse,
  le frecce, la forza dell'appoggio sul piede, i disegni. A destra le barre di quando si vede.

A sinistra c'è la **colonna dei nomi**; accanto al nome di ogni cosa sul video il bottone con la sua regola
(«nell'appoggio destro ▾»), che apre il riquadro per cambiarla. Il gruppo «sul video» parte chiuso: si vedono
solo le righe delle cose con una regola (con i punti messi a mano sono accese tutte le misure, e le righe
sarebbero tante); un clic sulla sua riga («▸ sul video · 12 cose») le apre tutte, anche quelle «sempre» e i disegni
che hanno soltanto i loro fotogrammi. Se ne vedono fino a otto insieme, così il video non si rimpicciolisce: le
altre scorrono con la barretta a destra o con la rotella sui nomi.

**Cosa vedere ▾**, in alto nella colonna, sceglie le righe della linea del tempo (tavola AU1): appoggi e voli,
immagini chiave, punti riconosciuti, arti coperti, fermo dei sensori, altre camere, fotocellule, le cose sul video
e, fra queste, anche quelle «sempre» e i disegni. Quello che non c'è è grigio, e la nota a destra dice perché. Le righe spente
spariscono e la linea del tempo si abbassa: il video guadagna posto. «Solo gli appoggi» le toglie tutte meno
quella, «Tutte» le rimette, «Com'era» torna a com'erano prima di questi pulsanti (cambiata una riga a mano, la
scelta nuova è quella). Spegnere una riga non cambia il video né i grafici. Il programma si ricorda la scelta.

### Quando si vede una cosa

Il bottone accanto al nome (o il tasto destro sulla riga) apre il riquadro **quando si vede**. Vale per una cosa
alla volta, subito, e si annulla con Ctrl+Z:

- **sempre**;
- **nell'appoggio** destro o sinistro, secondo il lato della cosa; quelle senza lato (il centro di massa, il suo
  asse, l'inclinazione del busto, un disegno) negli appoggi di tutti e due i piedi. Dal contatto all'ultimo
  fotogramma prima dello stacco: per esempio la retta dal metatarso al centro di massa del piede d'appoggio
  compare al contatto, sparisce allo stacco e al contatto dell'altro piede compare quella dell'altro. Gli appoggi
  vengono dai contatti e dagli stacchi segnati o, senza, dagli IMU dei piedi; un contatto senza lo stacco dopo
  (il video finisce nell'appoggio) vale fino alla fine, in tutte le camere che lo riprendono;
- **intorno a** un evento o a un fotogramma: si sceglie quale («contatto dx», «ogni contatto», un momento chiave,
  «questo fotogramma»), **quanti fotogrammi prima comincia** e **quanti ne dura** in tutto. Un evento vale ogni
  volta che torna nella prova, e anche per quelli segnati dopo. Il riquadro dice quanti millisecondi sono e quante
  volte succede. Con più camere i fotogrammi sono quelli della camera in cui si è scritta la regola; nelle altre
  vale lo stesso tempo, se sono sincronizzate, anche per gli eventi ripresi solo da loro: se qualcuno non è nel
  video che si guarda, il riquadro lo dice. I due numeri si ripropongono per la cosa dopo;
- **a tratti**, disegnati sulla riga: si parte da quello che si vede adesso.

In fondo, **Lo stesso per tutte le misure** dà questa regola a tutte le misure accese, e **Togli dal video** spegne
la cosa (un disegno lo cancella). Spenta una cosa e riaccesa, la sua regola è ancora quella.

**Sulla riga** si lavora anche con il mouse. Con «intorno a» si trascina una barra o i suoi bordi: i fotogrammi
cambiano per tutte le volte insieme. Nelle altre trascinando si fa un tratto nuovo; trascinando un tratto lo si
sposta, dai suoi bordi lo si allunga o accorcia: una riga «nell'appoggio» passa da sola «a tratti» partendo dai suoi
appoggi, una «sempre» con il tratto appena fatto. Un clic senza trascinare porta lì, come sul resto della linea; il
tasto destro su un tratto lo toglie. Di una barra molto stretta si prende il bordo verso cui si tira. I tratti sono
sul tempo della sessione: quelli fatti su un'altra camera non si vedono qui, ma restano.

---

## 11. Cronometri

Uno o più cronometri sovrapposti al video (scheda *Cronometri*: "Cronometro da qui", "Nuovo…",
"Modifica…", "Togli").

- **Partenza**: da un fotogramma, dal primo evento con una certa etichetta, oppure da ogni evento
  (riparte a ogni occorrenza).
- **Arrivo**: non si ferma, a un fotogramma, oppure al primo evento con una certa etichetta dopo la
  partenza.
- Esempio: da ogni "contatto dx" al successivo "stacco dx" mostra il tempo di contatto di ogni
  appoggio.
- **Prima della partenza**: nascosto, fermo a zero o tempo negativo. **Dopo l'arrivo**: fermo sul
  tempo finale o nascosto.
- Tempo in millesimi, oppure in centesimi per eccesso come in pista; a richiesta anche i frame.
- Angolo del video e colore a scelta. A schermo: ▶ in corsa, ■ fermo, … prima della partenza.
- Partenza e arrivo cadono su frame interi: ogni estremo può essere in ritardo fino a un frame
  (a 240 fps, 4,2 ms).
- Con più camere si leggono nel tempo della sessione: un cronometro partito nella camera 1 si
  legge anche nella 3.
- Sono solo visualizzazione: non creano dati.

---

## 12. Anagrafica degli atleti

Menu *Atleti* → Anagrafica (Ctrl+Maiusc+A), o "Anagrafica…" nel passo *Prova*.

- Un file per atleta, nella cartella dati dell'utente; il nome del file è casuale, il nome
  dell'atleta sta solo dentro.
- Nome, data di nascita e sesso facoltativi, note.
- **Misure di ogni genere**, ognuna datata, con unità, metodo e nota; si aggiungono, non si
  sovrascrivono. Alcune grandezze hanno l'unità fissata (massa kg, statura m, altezza da seduto,
  apertura delle braccia, lunghezza del piede, lunghezza dell'arto inferiore, circonferenza della
  coscia); le altre sono libere.
- Ogni modifica si salva subito; eliminare un atleta chiede conferma.
- **Nella sessione**: scegliendo l'atleta, massa e statura valide alla data della ripresa vengono
  copiate nella sessione, così l'analisi resta riproducibile. Se l'anagrafica cambia, il passo
  *Prova* lo segnala e "Aggiorna dall'anagrafica" rifà la copia.

### Atleti da Tekna Dok

Gli atleti della squadra e le loro misure stanno nel cloud di Tekna Dok, il database condiviso. Tekna Lab
li **copia** nell'anagrafica del PC, in sola lettura: non scrive niente in Dok.

- **Carica da Dok…**, sotto l'elenco degli atleti. La prima volta si entra con l'email dell'account di
  Dok: «Mandami il codice», poi il codice che arriva per posta (oggi di 8 cifre) e «Entra», come nelle pagine
  degli allenatori. Poi il PC resta dentro: la sessione sta nel portachiavi del sistema, non in un file,
  ed è separata da quella del telefono.
- Si vede la squadra: codice, atleta (cognome e nome), gruppo, anno di nascita e che cosa c'è sul PC:
  «nuovo», «c'è · aggiornato» o «c'è · 2 misure nuove». Si cerca per nome o codice, si filtra per
  gruppo, «tutti» spunta quelli in elenco. **Carica** copia gli atleti spuntati e dice quanti sono nuovi,
  quanti aggiornati e quante misure sono arrivate.
- Si copiano nome, cognome, codice, sesso, data di nascita e gruppo, e le misure del test
  «antropometria» e del test «peso» di Dok: statura, altezza da seduto, lunghezza del piede, apertura
  delle braccia (da cm a m) e massa. Contano le prove valide, non annullate e non corrette da un'altra,
  come in Dok; nello stesso giorno vale il peso del test «peso». Le pliche no.
- Le misure di Dok si aggiungono con la loro data e «da Dok» nella colonna «come»: quelle messe a mano
  restano, e copiando di nuovo nessuna si ripete. Una misura copiata che poi in Dok è stata annullata o
  corretta si toglie alla copia successiva (l'elenco lo segna «da togliere»).
- Un atleta messo a mano prima, con lo stesso nome, diventa la copia di quello di Dok invece di doppiarsi,
  ma solo se il nome non si ripete: con due omonimi (sul PC o in Dok) Tekna Lab crea atleti nuovi. Un
  atleta rifatto in Dok, con lo stesso codice e lo stesso nome, ritrova la sua copia.
- Nell'elenco un atleta copiato ha accanto «Dok» e il suo codice; sulla sua scheda la riga **Da Dok**
  (codice, gruppo, giorno della copia) con **Aggiorna da Dok**, che lo riscarica (se non si è dentro,
  prima chiede il codice). Se in Dok non c'è più (non più attivo, cancellato o senza consenso), chiede se
  togliere la sua copia da questo PC: di base la tiene; togliendola non si può annullare.
- **Esci da questo PC** chiude solo la sessione di Tekna Lab: il telefono resta dentro. Invio fa «Entra» o
  «Carica», mai «Esci».
- **Senza rete** lo dice, e la sessione resta per quando la rete torna; si rientra con il codice solo se Dok
  rifiuta la sessione. Senza portachiavi del sistema lo dice, e si resta dentro finché il programma è
  aperto. Un account che non è nello staff di nessuna squadra esce subito.
- In Dok ci sono **solo gli atleti con il consenso**: gli altri restano sul telefono e qui non si vedono.
- Le sessioni già fatte non cambiano: tengono massa e statura del giorno della ripresa.

---

## 13. Forze e passi

### Forza media di ogni appoggio

Scheda *Forze*. Servono:

1. l'atleta con la **massa** in anagrafica (la statura serve per la resistenza dell'aria);
2. il **piano di moto calibrato**;
3. un **modello del centro di massa** e il corpo intero toccato (o seguito) in almeno 3 frame per
   ogni volo (2 al minimo);
4. gli eventi di **contatto e stacco** di ogni appoggio. Per il primo appoggio serve anche lo
   stacco prima (il volo che lo precede), per l'ultimo il contatto dopo.

Si aggiungono alla massa scarpe e abbigliamento (campo nel passo *Prova*).

**Come si calcola** (metodo dell'impulso): in volo il centro di massa segue una parabola nota
(g, più l'aria). Dalla parabola si ricava la velocità allo stacco e al contatto; la variazione di
velocità attraverso l'appoggio è l'impulso, che diviso per il tempo di contatto dà la forza media
orizzontale e verticale. Ne vengono risultante, pesi corporei, angolo dalla verticale e quota
orizzontale della forza (RF di Morin).

- **Incertezza** di ogni forza: dal rumore dei punti (scarti dei voli dalla parabola) e dal tempo
  di contatto (ogni estremo cade dentro un frame: a 240 fps circa il 2%).
- **Controllo di g**: nei voli con almeno 4 frame si stima g; se si scosta da 9,81 m/s² oltre 2σ e
  il 3%, un avviso segnala calibrazione o punti da controllare.
- **Aria**: 0,5·ρ·Cd·A·v², con A da statura e massa, Cd 0,9, ρ 1,2 kg/m³ (circa 25 N a 10 m/s). Il
  vento non è noto.
- Provenienza *Dedotto*, sempre con incertezza.
- **Tabella**: lato, camera, tempo di contatto, forza in avanti e verticale con ±, pesi corporei,
  angolo, RF. Doppio clic: al contatto. **Esporta CSV**.
- **Freccia sul piede** (interruttore): durante l'appoggio, dal piede (metatarso, poi punta,
  tallone, caviglia), lunga 0,4 m per peso corporeo. Il punto d'applicazione vero non si conosce:
  la freccia è un disegno.

La **forza istante per istante** sul centro di massa si può vedere come freccia (§8, *Frecce sui
punti*): viene dal movimento lisciato e all'appoggio è più bassa del vero. Il numero da usare resta
la media per appoggio di questa scheda.

Precisione attesa (simulazione a 240 fps, velocità massima): ±6 N con 1 mm di rumore sul centro di
massa (marker), ±17-30 N con 3-5 mm (tap a mano); in accelerazione circa una volta e mezza tanto. La curva forza-tempo istantanea non si stima: solo la media per
appoggio.

### Tabella dei passi

"Tabella dei passi…" (schede *Forze* ed *Eventi*, passo *Racconta*): per ogni appoggio lato, camera, istante,
tempo di contatto e di volo, lunghezza, frequenza, velocità e forze.

- **Lunghezza**: tra i contatti di due appoggi consecutivi, dallo stesso punto del piede (il primo
  seguito tra metatarso, punta, tallone e caviglia; mediana dei campioni a terra). Con punti
  diversi tra un passo e l'altro non si calcola.
- **Frequenza**: inverso del tempo tra due contatti; **velocità**: lunghezza per frequenza.
- Doppio clic: si va alla camera e al frame del contatto. Esportazione CSV.

---

## 14. Più camere lungo la pista

Per analizzare un tratto più lungo di quello che riprende una camera, per esempio 30 m con tre
telefoni che si sovrappongono.

### Preparare

1. File → **Aggiungi video alla sessione** (Ctrl+Maiusc+V), per ogni camera, oppure **Apri video**
   rispondendo "Aggiungi alla sessione". La prima è il riferimento dei tempi. Con la seconda camera
   le viste si affiancano (si cambia con la scelta della disposizione).
2. **Calibra ogni camera** con le coordinate della pista: x = distanza dalla partenza, y = altezza
   (passo *Scena*, scheda *Camera e piani*, scegliendo la camera in cima). Le paline nella zona comune
   (per esempio a 10 m) sono viste da due camere.
3. **Sincronizza** ogni camera, nella finestra "Camere…" (resta aperta mentre si naviga):
   - **dalla zona comune**: con le due camere calibrate e gli stessi punti seguiti in tutte e due
     dove si sovrappongono (meglio un piede o una caviglia, che accelerano e frenano). Il programma
     cerca il ritardo che fa coincidere le traiettorie e lo dichiara con la sua incertezza, insieme
     a quanti centimetri differiscono le camere per ogni punto;
   - **da un evento comune** (impatto, lampo): "Segna qui l'evento" nella prima camera, poi nella
     seconda allo stesso istante "Aggancia la camera corrente all'evento segnato";
   - **a mano, a vista**: con le viste affiancate, si va su un istante riconoscibile (un contatto,
     un lampo) nella camera su cui si lavora, e si fa scorrere l'altra con i pulsanti ◀◀ ◀ ▶ ▶▶ in
     basso nella sua vista (dieci o uno dei suoi frame) finché mostra lo stesso istante. Per spostamenti
     grandi si trascina la sua **traccia** sotto la linea del tempo (mentre si trascina dice di quanti
     ms). Diventa la coppia **"a mano"** della camera (*Misurata-manuale*, con l'incertezza dei frame
     delle due camere) e prende il posto delle sue altre coppie. La camera di riferimento non si
     sposta: dalla sua vista accanto, i pulsanti fanno scorrere al contrario la camera su cui si lavora.

   Finché non è sincronizzata, una camera ha tempi provvisori ed è segnata con ⚠.
4. **Nel montaggio**, sempre nella finestra "Camere…": in fila lungo la pista o stessa scena da un
   altro angolo. Il programma lo propone da solo (§16, Montaggio).

### Vedere più camere insieme

La scelta della **disposizione**, accanto a "Camere…": **una vista** (una camera alla volta),
**viste affiancate** o **una sopra l'altra**. Tutte le camere mostrano lo **stesso istante**, ognuna
con il suo frame, e si muovono insieme (frecce, rotella, riproduzione).

- Una sola è la **camera su cui si lavora**, con il bordo azzurro: lì si tocca, si segnano gli
  eventi, si spostano i punti. Le altre si guardano, con i loro punti, eventi e misure.
- **Un clic su un'altra vista** la rende la camera su cui lavorare (le viste restano al loro posto).
- In alto a destra di ogni vista: camera, frame e ⚠ se non è sincronizzata. Se l'istante è prima o
  dopo il video di una camera, la sua vista è velata e lo dice.
- Ctrl+rotella e tasto destro: zoom e spostamento in ogni vista, indipendenti.

**Tracce delle camere**: sotto la linea del tempo, una per camera, sul tempo della camera su cui si
lavora. Ognuna mostra il tratto che la camera copre (◂ ▸ se continua prima o dopo), i suoi eventi e
⚠ se non è sincronizzata; quella su cui si lavora ha il bordo azzurro. Un clic su una traccia passa a
quella camera allo stesso istante; trascinarla la fa scorrere (sopra).

### Usare

- La **scelta della camera** accanto ai comandi passa all'altra **allo stesso istante**.
- **Punti delle altre camere** (cerchi viola tratteggiati): dove le altre camere vedono i punti in
  questo istante. Guida al tap e controllo a occhio di sincronizzazione e calibrazione.
- **Riprendi dalle altre camere** (scheda *Punti*): i punti seguiti nelle altre camere e non in
  questa si riprendono nella zona comune e si seguono, in avanti e verso l'ingresso nella camera.
  Con i marker si aggancia l'adesivo attorno alla posizione riportata, e due adesivi uguali non si
  scambiano; senza marker si parte dalla posizione riportata (*Dedotto*), da controllare.
- **Dati uniti**: traiettorie, misure e velocità su tutto il tratto (tabella delle misure, "tutte
  le camere"). Nella zona comune vale la camera che vede il punto più al centro.
- **Forze, passi e cronometri** usano gli eventi di tutte le camere sincronizzate: un contatto
  segnato da due camere conta una volta, e vale la camera con più fps.
- **Camere in disaccordo**: se due camere segnano lo stesso evento in istanti diversi, o un piede
  diverso, la scheda *Eventi* lo segnala con camera e frame di tutti e due; intanto vale la camera
  più veloce.

---

## 15. Sensori

File → **Aggiungi segnale…** (Ctrl+Maiusc+G).

### File di testo (CSV, TXT)

Un importatore generico per qualsiasi sensore: riconosce codifica, separatore, righe di preambolo e
virgola decimale, e propone una **mappa delle colonne** da confermare:

- colonna del tempo e suo formato (secondi, ms, µs, ns, ora del giorno, data e ora, oppure nessuna
  colonna con la frequenza nominale);
- **origine del tempo**: del dispositivo (il caso migliore), di ricezione (via Bluetooth, con
  ritardi variabili) o ricostruito;
- canali, unità (convertite nel Sistema Internazionale: g, °/s, µT, mm, km/h, kgf…) e assi.

La mappa si salva come **profilo** del dispositivo ("Salva come profilo…") e si riusa per i suoi
file. All'import gli avvisi segnalano righe saltate, campioni con lo stesso tempo, buchi, frequenza
diversa da quella dichiarata, valori mancanti.

### WitMotion

Si importa il file **`.wplay`** che l'app WitMotion salva in `WitMotionRecord/<data>/<ora>/`,
senza mappa da confermare: è la registrazione grezza del Bluetooth (verificata su un WT901BLE67).

- Canali: accelerazione, velocità angolare e angoli sui tre assi, a piena risoluzione, con il tempo
  di ricezione del telefono per ogni pacchetto.
- Modello, indirizzo, firmware e temperatura vanno nei dati della sorgente.
- **Il `.txt` dell'app non va usato**: in ogni riga mescola due pacchetti (il primo campo è del
  pacchetto più recente, gli altri di quello prima) e ripete magnetometro e quaternione tra una
  lettura e l'altra. Importandolo, un avviso lo ricorda.
- Se il sensore è impostato su un'altra uscita (per esempio spostamento e velocità invece di
  accelerazione e velocità angolare), l'import si rifiuta e dice cosa reimpostare.
- Sotto i 100 Hz un avviso ricorda che contatti e stacchi non si vedono nel segnale.

### Registrazioni di Tekna-Cam Lab

L'app Tekna-Cam Lab registra in una prova il video ad alta frequenza e gli IMU WitMotion, con i
tempi dei campioni sullo **stesso orologio** dei frame. Per ogni prova salva il video (`.mp4`), un
`.json` con i tempi della camera e dei sensori, e un CSV per ogni IMU
(`<prova>_imu_<posizione>.csv`).

- **Come si apre**: File → **Apri registrazione Tekna-Cam Lab…** (Ctrl+Maiusc+L) e si sceglie il
  `.json`; oppure si apre il video (anche da "Apri con"): se accanto c'è il suo `.json`, il
  programma propone di caricare gli IMU insieme.
- **Agganciati sullo stesso orologio**: ogni IMU è agganciato al video con una coppia *Dichiarata*,
  senza eventi comuni; resta il ritardo del Bluetooth (sotto), e un avviso all'apertura lo ricorda. Lo zero del video è la **prima richiesta della camera**: sulle prove reali il
  file comincia lì, 33-35 ms prima del "primo frame" scritto nel `.json`.
- **In ritardo fino a 0,2 s: va allineato.** I tempi sono quelli di **ricezione** via Bluetooth. Sulla
  prova del 9 ottobre 2026 con contatti e stacchi segnati sul video, gli IMU dei piedi seguivano il
  video di **44 ms il sinistro e 176 ms il destro** (picco d'impatto meno contatto, con l'orologio
  corretto il 13 ottobre), **diversi da un sensore all'altro**: il destro perdeva il 44% dei campioni e
  aveva la coda del Bluetooth piena. Dai tempi di arrivo non si vede: con la coda piena anche i
  campioni arrivati per primi hanno quel ritardo. La coppia dichiarata ha quindi un'incertezza di
  **±200 ms** (più, se i tempi del file e della camera non tornano: un avviso lo dice).
- **Allineare ogni sensore**: per gli IMU dei piedi, si segnano contatto e stacco di un appoggio e si
  usa **Allinea** nella finestra *Appoggi dagli IMU* (vedi sotto); per gli altri, una coppia da un
  evento visto nel video e nel segnale o la traccia fatta scorrere a mano (*Sincronizzazione*).
  Pesano molto più della coppia dichiarata, che si può anche togliere dal passo *Sincronizza*.
- **Lo zero del video** è la prima richiesta della camera: dal 12 ottobre 2026 l'app scrive "primo
  frame" e "prima richiesta" uguali, e lo conferma (quei frame sono nel file).
- **Ritardo calibrato nell'app** (dal 13 ottobre 2026): se nell'app si è fatta la calibrazione
  (ogni sensore battuto contro il telefono, il cui accelerometro non passa dal Bluetooth), il
  programma allinea ogni IMU con quel ritardo invece dei ±200 ms. La calibrazione è misurata sui tempi
  di **arrivo**, i tempi del segnale sono quelli dell'orologio ricostruito: il programma toglie la
  differenza fra i due, misurata sulla prova (35-82 ms in mediana sulle prove del 9 ottobre, diversa
  per ogni sensore: senza questa correzione si sbaglierebbe di altrettanto). Resta un'incertezza di 30-40 ms
  (la coda del Bluetooth non è la stessa della calibrazione): l'allineamento sugli appoggi resta il
  controllo. Un avviso all'apertura dice i ritardi usati.
- **Il via dall'app** (configurazione D): l'istante in cui il suono del via esce davvero, sull'orologio
  dei frame, diventa l'evento **«via»** al primo frame dopo (*Misurato-automatico*; manca ancora la
  latenza dell'altoparlante USB, da tarare). Le fasi ("ai vostri posti", "pronti") restano nella
  sessione, per il tempo di reazione.
- **Il layout delle fotocellule** scelto nell'app (nome, distanze) resta nella sessione. L'app non
  registra ancora i passaggi (non è collegata alle Queling): si aggiungono dall'esportazione Excel
  (§15, *Fotocellule*), e se le porte non sono quelle del layout un avviso lo dice.
- **Sacro e dorso a 50 Hz**, i piedi a 200 Hz (dal 12 ottobre): ogni IMU ha il suo periodo; se uno
  perde troppi campioni per misurarlo, si usa il suo nominale corretto come gli altri della prova
  (l'oscillatore dei WitMotion è circa l'1% più lento: 5,04-5,06 ms invece di 5).
- **Avvisi all'apertura**: sensori che non trasmettevano (il loro CSV contiene dati vecchi: si
  scartano), campioni persi nella trasmissione, buchi, valori a fondo scala, segnale che non copre
  tutto il video.
- I CSV si cercano accanto al `.json`, dalla prova e dalla posizione, anche se il `.json` riporta
  nomi di file diversi (file rinominati). Il nome dell'atleta scritto nel `.json` non si usa.
- Gli IMU prendono il nome dalla posizione (`imu-piedesx`, `imu-sacro`…), mai da quello del file.

### Appoggi dagli IMU dei piedi

Scheda *Eventi* → **Appoggi dagli IMU…** (resta aperta mentre si naviga): contatti e stacchi trovati
nell'IMU di un piede. Ci sono due modi, e il programma sceglie da solo:

**Con il sensore allineato (il reset, vedi sotto): l'appoggio è il tratto quieto**

Visto dal sensore sulla scarpa, un passo doppio di corsa ha due lunghe gobbe di accelerazione forte
(10-13 g), **tutte e due in aria**: la gamba che frena la sua corsa in avanti prima dell'appoggio, e la
frustata dopo lo stacco. In mezzo, col piede a terra, il sensore è **quieto**: 1,5-2,5 g per 80-100
millesimi, mentre il piede ruota in avanti. L'impatto è una punta breve all'inizio del tratto quieto.

- **I passi** si contano sulla rotazione del piede attorno all'asse di lato, che è molto regolare: ogni
  passo doppio comincia quando la gamba si distende in avanti (il picco di rotazione all'indietro).
- **L'appoggio** è, dentro ogni passo, la finestra di 40 millesimi più quieta mentre il piede ruota in
  avanti, allargata finché resta quieta.
- **Il contatto** è la punta dell'impatto nei 40 millesimi prima; **lo stacco** è la fine del tratto
  quieto, più la correzione della taratura.
- **Stimato**: dove nell'appoggio mancano campioni, o il sensore vibra troppo, l'appoggio si mette dove
  cadono gli altri della stessa corsa, lungo come loro, e la tabella lo dice. Se manca solo la fine, il
  contatto è misurato e la durata è quella degli altri. Gli stimati non diventano eventi e non entrano
  nella taratura.
- **Ritardo del sensore**: si misura sugli appoggi, non sui picchi. Basta **un contatto segnato** a
  mano vicino a un appoggio del sensore (entro mezzo secondo); per convenzione il contatto del sensore
  coincide con quello segnato, e la differenza di durata resta sullo stacco.

**La taratura si fa da sola**

- Ogni volta che **segni a mano contatto e stacco dello stesso appoggio** e il sensore quell'appoggio
  lo ha misurato, c'è un confronto in più: la durata segnata sul video e quella vista dal sensore.
  **Salvando la sessione** i confronti di quella prova entrano nella taratura.
- I confronti si mettono insieme **da prove diverse**: con i video ripresi da vicino basta segnare
  l'appoggio o i due che si vedono interi. Da **5 confronti** in su la correzione (la mediana delle
  differenze) si applica allo stacco di tutti gli appoggi, in tutte le prove, anche quelle già fatte.
  Prima, la durata è quella vista dal sensore e la finestra avvisa.
- Si tara la **durata**, non l'istante: quando comincia l'appoggio sul video si mescola con il ritardo
  Bluetooth del sensore, che si ricava dagli stessi eventi segnati.
- La riga verde in cima alla finestra dice quanti confronti ci sono, in quante prove, la correzione e
  la precisione (± ms). **Dettagli…** li elenca uno per riga e permette di ricominciare da capo.
- Il file sta nella cartella dati dell'utente (`~/.local/share/tva/taratura/appoggi.json`), mai nel
  repository: contiene **solo numeri** (di ogni prova l'impronta del file del sensore, non un nome).

**La frenata del piede**

- È la **velocità in avanti che il piede ha ancora quando tocca terra** (m/s): nel tratto quieto il
  piede è fermo, quindi sommando all'indietro la sua accelerazione orizzontale fino all'impatto si ha
  la velocità che aveva lì. Più è alta, più l'appoggio frena prima di spingere. Negativa o quasi zero:
  «non frena».
- Nella tabella anche l'**impatto** (il picco in g). Nel CSV c'è anche la decelerazione orizzontale
  più forte dell'impatto.
- Si può accendere come **freccia** sul sensore del piede (riquadro del sensore o scheda *Vettori*):
  durante ogni appoggio una freccia arancione all'indietro, lunga 40 cm per ogni m/s sul piano
  calibrato; e sotto il video la curva dell'accelerazione in avanti del piede, con gli appoggi di quel
  piede sullo sfondo e la punta dell'impatto colorata di arancione. La gobba all'indietro che viene
  prima è la gamba che frena in aria: non è frenata a terra.
- **Vale per confrontare appoggi e prove, non come numero assoluto** (± 0,4 m/s): il sensore sulla
  scarpa non è davvero fermo durante l'appoggio (gira attorno alla punta) e l'orientamento
  nell'impatto è incerto.

**Senza reset: i picchi, come prima**

- **Contatto**: il picco d'impatto (sopra la soglia, 8 g di solito), uno per passo doppio, sul
  **modulo** dei tre assi. **Stacco**: il picco della rotazione di spinta sull'asse su cui il piede
  ruota di più; il verso si deduce dai dati o si dichiara. È meno sicuro: il picco più forte è spesso
  una delle due gobbe in aria (sulle prove di campo il 30-38% dei passi risultava irregolare).
- **Ritardo del sensore**: lo spostamento che mette l'impatto sul contatto e la frustata sullo stacco;
  serve **almeno un appoggio con contatto e stacco** segnati.

**Per tutti e due**

- **Eventi segnati a mano**: sono quelli dei pulsanti **contatto dx/sx** e **stacco dx/sx** della
  scheda *Eventi*. I momenti chiave con un nome libero ("primo appoggio sx") non contano.
- La tabella dà per ogni appoggio frame del contatto e dello stacco, durata, volo che segue (fino al
  contatto dell'altro piede visto dal suo sensore), frenata, impatto, come è stato trovato e, se c'è
  l'evento segnato a mano corrispondente, la differenza **Δ = sensore meno video**. Il riepilogo dà le
  mediane. Doppio clic: si va al contatto. **Esporta CSV…** salva la tabella.
- **Incerti**: c'è un buco nel segnale vicino all'evento (campioni persi).
- **Allinea il sensore sugli eventi segnati**: fa scorrere la traccia del ritardo misurato. Diventa la
  coppia "a mano".
- **Aggiungi come eventi**: contatti e stacchi dell'IMU dove non c'è un evento segnato a mano (gli
  incerti e gli stimati no), *Misurati-automatici*. Non contano come segnati a mano nei confronti
  successivi. Con il sensore in ritardo di più di 20 ms sugli eventi segnati il pulsante è spento.

Con le registrazioni di Tekna-Cam Lab i tempi dei campioni sono ricostruiti con l'**orologio del
sensore**: gli angoli che il sensore integra a bordo dicono quali campioni sono contigui anche
quando il Bluetooth li consegna in ritardo, gli arrivi danno il periodo vero (circa 5,04 ms, 198 Hz)
e la collocazione. Un sensore che perde troppi campioni per misurare il proprio periodo usa quello
degli altri sensori della prova (lo stesso modello), o il nominale se nessuno lo permette.
**Corretto il 13 ottobre 2026**: ogni tratto continuo sta al tempo più tardo possibile (un campione non
arriva prima di essere misurato); se si sovrappone al successivo si tira indietro lui. Prima si spingeva
avanti il successivo: nel 39-93% dei gruppi delle prove del 9 ottobre i campioni finivano dopo il loro
arrivo, e la traccia era sfasata fino a 150-180 ms, in modo diverso lungo la corsa (i picchi non
tornavano con i passi anche dopo l'allineamento su un appoggio). Le sessioni già salvate si rileggono con
l'orologio corretto: un allineamento fatto prima va rifatto. Dentro un tratto continuo i tempi sono esatti al campione; tra i tratti (dove si
sono persi campioni) resta l'incertezza del ritardo di ricezione.

### Allineare i piedi sul bacino

Il bacino (l'IMU del sacro) torna a terra a ogni appoggio, destro e sinistro: è un riferimento per tutta
la corsa. Nella finestra *Appoggi dagli IMU*, riga **Bacino**:

1. **Allinea il bacino sui contatti segnati**: i suoi contatti cadono su quelli segnati sul video (di tutti
   e due i piedi, con i pulsanti o con nomi tuoi). Servono almeno **due contatti con un volo prima**.
2. **Allinea i piedi sul bacino**: ogni tratto continuo dell'orologio di ciascun piede si sposta perché i
   suoi impatti cadano sui contatti del bacino **dello stesso piede**. Dentro un tratto i campioni restano
   a passo esatto (niente dilatazioni); i tratti senza impatti prendono lo spostamento del più vicino.
   Le correzioni restano nella sessione e si riapplicano alla riapertura.

- **Il contatto nel bacino** è la fine di un volo: in volo il bacino è quasi in caduta libera (|a| sotto
  1 g), al contatto risale. Sulla prova del 9 ottobre (sacro a 200 Hz) cade a −3,8 e −1,3 ms dai contatti
  segnati. Il **primo appoggio dalla partenza** non ha volo prima: non c'è, e un contatto del bacino in
  conflitto con uno segnato (entro 150 ms ma non entro 15) si toglie.
- **Il lato** di ogni contatto del bacino: alternano destro e sinistro dentro un gruppo di contatti vicini
  (uno perso si conta); il gruppo prende il lato da un suo contatto segnato. Oltre un buco lungo contare i
  passi sbaglia: un gruppo senza contatti segnati non si usa. Così un piede si accoppia solo ai contatti
  del suo lato e regge un ritardo fino a mezzo passo doppio (240 ms): accoppiato ai contatti di tutti e due,
  un piede in ritardo di 176 ms come il destro del 9 ottobre andrebbe su quelli dell'altro.
- **Gli impatti** sono i picchi di |a| seguiti dall'appoggio (non la frustata dello stacco), uno per
  appoggio.
- **Sulla prova del 9 ottobre** il ritardo sugli appoggi segnati passa da 47 e 41 ms (sinistro) e 176 ms
  (destro) a 8, 1 e −1 ms. La copertura però è poca: il sacro a 200 Hz ha buchi fino a 1,5 s, e si è
  usato un impatto per piede. **Con il sacro a 50 Hz** (dal 12 ottobre) dovrebbe perdere molto meno: da
  verificare su una prova nuova, con appoggi segnati lungo la corsa. A 50 Hz il contatto del bacino ha
  un'incertezza di circa ±10 ms.

### Il sensore sul corpo

Ogni IMU ha un posto sull'atleta, nel video: lì il programma disegna un quadratino rosa e, se è
accesa, la freccia della sua accelerazione.

**Mettere un sensore**

- Sul video, a sinistra, c'è il riquadro **Sensori** con un gettone per ogni IMU (nei passi
  *Sincronizza*, *Segna* e *Analizza*, con lo strumento dei punti). Un clic sul gettone prende in mano
  il sensore; il clic dopo, sul video dove si vede, lo mette. Oppure si trascina il gettone fin lì.
  Lo stesso da «Metti sul video» nella scheda *Vettori*, e da «Sposta» nel riquadro del sensore.
- Mentre lo si ha in mano il programma evidenzia in giallo il **segmento del corpo più vicino** e dice
  quale («fra caviglia e metatarso dx»). Il sensore si lega a quel segmento, nel punto esatto del
  clic, e da lì **lo segue da solo** in tutti i fotogrammi e in tutte le camere: gira e si sposta con
  il segmento. Esc lo lascia dov'era.
- Servono i punti del corpo in quel fotogramma (riconosciuti o segnati). Se c'è un punto solo, o i
  punti sono sovrapposti, il sensore va sul punto più vicino.
- **Finché non lo si mette**, un sensore con un nome che lo dice sta dove sta di solito, tratteggiato:
  il piede fra caviglia e metatarso, il sacro fra le due anche, il dorso fra le due spalle. È una
  proposta: si sposta con un clic.
- Resta possibile dare al sensore un punto tutto suo (un marker sul sensore, seguito): nelle sessioni
  fatte così non cambia niente.

**Il riquadro del sensore** (un clic sul quadratino): dove sta, come sta il suo reset (vedi sotto),
«Sposta», «Azzera qui», «Inverti», l'asse che punta **in avanti**, e le sue frecce:

- **accelerazione del sensore** (rosa, con il modulo in g): l'accelerazione misurata, senza gravità,
  nel piano verticale di corsa: in avanti e in alto. La verticale viene da rollio e beccheggio dati
  dal filtro del sensore (convenzione verificata sulle registrazioni reali: a riposo resta 0,01 g di
  orizzontale); l'imbardata non serve. **In avanti** è la direzione trovata dal reset, e resta giusta
  anche con il piede girato di 90°; senza reset è l'asse del sensore scelto a mano, riportato in
  orizzontale. Lunga 10 cm per g sul piano calibrato, altrimenti 30 pixel per g con il verso di corsa
  dichiarato;
- **accelerazione dal video** (viola) e **velocità** (bianca) di quel posto, dal movimento nel video
  (§8, *Frecce sui punti*). Le due accelerazioni partono dallo stesso posto e stanno nella stessa
  corsia dei grafici: è il confronto fra sensore e video.

- L'accelerazione del sensore è *Dedotta*: dipende dall'orientamento calcolato dal sensore. **Sul
  sacro è affidabile, sui piedi indicativa**: durante gli impatti l'orientamento del filtro sbaglia
  (su una prova intera la verticale media dei piedi risulta 0,45-0,77 g invece di 1).
- Si mostra il campione più vicino al frame, secondo la sincronizzazione; nei buchi del segnale non
  c'è freccia.
- Frecce e sensori entrano anche nelle immagini salvate con i disegni; «mostra frecce e sensori sul
  video» (scheda *Vettori*) li nasconde tutti.

### Il reset dei sensori e l'inclinazione

Un sensore si attacca come capita: i suoi tre assi non sono «in avanti», «di lato» e «in alto»
dell'atleta. Il **reset** capisce com'è montato, e da lì il programma sa di quanto il sensore è
**inclinato** e scompone la sua accelerazione nel verso giusto. Serve un IMU con il giroscopio.

**La regola per le registrazioni: un secondo fermo in piedi, prima di mettersi in posizione.** È da lì
che il programma parte. Senza, il reset si può dare a mano («Azzera qui»), ma solo se nel video c'è
un momento in cui l'atleta sta fermo e dritto.

**Che cosa fa da solo**, appena la prova è aperta:

1. cerca **il fermo**: il primo momento in cui tutti i sensori stanno fermi insieme (meno di 5 °/s per
   almeno 0,7 s). Il primo, non il più fermo: in posizione di partenza si sta più fermi che in piedi.
   Lì legge dov'è **l'alto** per ogni sensore e lo zero del suo giroscopio;
2. cerca **il lato**: l'asse attorno a cui il sensore gira di più, nel primo movimento dopo il fermo
   (chinarsi per partire) o nella corsa; ne tiene la parte orizzontale. Sceglie quello dei due attorno
   a cui la rotazione è più netta;
3. decide **da che parte è avanti** dalla corsa: l'atleta va in avanti, quindi la velocità che il
   sensore guadagna nei primi tre secondi di corsa deve essere in avanti.

**Che cosa si vede**

- sul video, sopra il quadratino di ogni sensore allineato, una **barretta rosa** girata come il
  sensore: se il reset è buono **resta parallela al pezzo di corpo** su cui il sensore sta. Parte da
  com'era quel pezzo di corpo nel fermo, se lì i punti del video ci sono. Gialla e tratteggiata se il
  reset è da controllare;
- nel vassoio dei sensori un **✓** accanto al nome (o un **?**), e il pulsante «Azzera qui»;
- nel riquadro del sensore lo stato del reset, l'**inclinazione** in avanti in gradi, quella dello
  stesso pezzo di corpo **dal video**, l'inclinazione di lato e la **rotazione** (°/s);
- nella scheda *Vettori*, sotto ogni sensore, «✓ allineato» oppure la riga di controllo con quello che
  non torna; sotto, quando è il fermo, con «Vai» (porta il video lì: **controlla che l'atleta sia in
  piedi**), «Azzera qui» e «Da solo»;
- sulla linea del tempo una **fascia verde** sul fermo; nelle corsie dell'inclinazione lo stesso
  tratto è velato di verde: lì l'inclinazione vale zero.

**Gli stati**

| Stato | Vuol dire |
|---|---|
| ✓ allineato | fermo trovato, lato netto (almeno il 65% della rotazione attorno a un asse), verso deciso dalla corsa |
| ? da controllare | allineato, ma qualcosa non torna (vedi sotto): i numeri ci sono, vanno guardati |
| a mano | l'asse in avanti l'hai scelto tu: vale quello |
| senza reset | manca il giroscopio, o un fermo, o dopo il fermo il sensore non si muove: resta il modo di prima, con l'asse scelto a mano, e l'inclinazione non c'è |

Che cosa fa diventare un reset «da controllare»: il lato non è netto; non c'è una corsa da cui capire
il verso; mancano più di 20 campioni su 100; da fermo il sensore non misura 1 g; non c'è un momento in
cui i sensori stanno fermi tutti insieme; un sensore del tronco che **in corsa risulta piegato
all'indietro di oltre 15°** (nel fermo l'atleta non era in piedi: per esempio era già sui blocchi);
il video che dice il contrario del sensore (avanti e dietro scambiati).

**Correggere**

- **Azzera qui** (nel vassoio, nel riquadro del sensore, nella scheda *Vettori*): porta il video dove
  l'atleta è fermo in piedi e premi. Il fermo diventa quel momento, mezzo secondo prima e mezzo dopo.
  Un sensore che lì si muove non prende il reset, e la finestra lo dice. «Da solo» torna al fermo
  trovato dal programma;
- **Inverti**: scambia avanti e dietro di un sensore;
- **in avanti**: di solito «lo trova il reset»; scegliendo un asse del sensore vale quello.

Tutto si annulla con Ctrl+Z e si salva nella sessione.

**L'inclinazione**

- È di quanto il sensore è girato rispetto al fermo in piedi: **in avanti** (il tronco che si china,
  il tallone che sale; va da −180° a 180°, un piede in recupero passa i 90°) e **di lato**.
- La verticale istante per istante viene da rollio e beccheggio calcolati dal sensore: lui integra
  tutti i suoi campioni, mentre via Bluetooth qualcuno si perde. Bussola e imbardata non servono.
- **Dal video** si confronta lo stesso pezzo di corpo: per un sensore sul piede la linea
  caviglia-metatarso, per uno sulla gamba ginocchio-caviglia, e così via. Un sensore fra le due anche
  o fra le due spalle si confronta con il **tronco** (dalle anche alle spalle): di fianco il bacino da
  solo non si vede. **Bacino e tronco non sono la stessa cosa**: qualche grado di differenza è vero.
- La **rotazione** è la velocità angolare attorno all'asse di lato, cioè nel piano di una camera di
  fianco: una misura diretta del giroscopio. Accanto, quella del pezzo di corpo dal video, lisciata
  come le frecce.

**Quanto fidarsi**

- È *Dedotta*. Sulle prove di campo del 14 ottobre 2026 (12 corse, piedi e sacro): il fermo c'è sempre;
  il lato è netto (76-100% della rotazione attorno a un asse, orizzontale entro 18°); il verso dalla
  corsa dà 5-14 m/s sul sacro e 10-26 m/s sui piedi (il piede in volo va al doppio dell'atleta), e sui
  piedi coincide in 20 prove su 22 con un secondo indizio (dopo ogni impatto il piede ruota in avanti).
- **Quelle prove partivano dai blocchi, senza il fermo in piedi**: il fermo trovato era «ai vostri
  posti», e il programma lo segnala (il sacro in corsa risulta a −40°). Con la regola nuova non
  succede.
- **Sui piedi l'inclinazione durante gli impatti è incerta**: l'orientamento del sensore lì sbaglia e
  l'accelerometro satura a 16 g (la verticale media in corsa risulta 0,64-0,74 g invece di 1). Sul
  sacro torna (1,00 g). Il confronto con il video serve a questo, ma **su riprese vere con video e
  sensori insieme non è ancora stato fatto**.
- Il dorso non era nelle prove: per lui vale lo stesso metodo del sacro, non provato.

### Grafici

Sotto le corsie dei sensori c'è una corsia per ogni freccia accesa (§8, *Frecce sui punti*): il modulo
della velocità (m/s), dell'accelerazione (g) o della forza (N) nel tempo, da zero in su, con i colori
delle frecce. Sul posto di un sensore l'accelerazione dal video e quella del sensore stanno nella
stessa corsia. Servono i numeri: senza il piano di moto calibrato ci sono solo le curve dei sensori.
L'**inclinazione** e la **rotazione** di un sensore allineato hanno ognuna la sua corsia, sopra e sotto
lo zero: la curva del sensore e, bianca, quella dello stesso pezzo di corpo dal video; il fermo in
piedi è velato di verde. La **frenata** di un piede ha la corsia della sua accelerazione in avanti, con
i suoi appoggi sullo sfondo e la punta di ogni impatto colorata di arancione, con accanto i m/s.
I **muscoli del modello** (§8, *Muscoli e scheletro*) hanno una corsia per lato, con una curva per
muscolo scelto e un pallino al massimo di ogni ciclo del passo. Quando compaiono per la prima volta, i
grafici prendono un terzo dell'altezza: il bordo con il video si trascina.

Sotto il video, una corsia per sensore e grandezza:

- cursore sul frame corrente, eventi come linee sottili;
- finestra di ±1 s attorno al frame, che **Ctrl+rotella** allarga o stringe, da ±0,1 a ±60 s (dal
  touchpad un passo per ogni scatto intero); la **rotella** scorre i frame, come sul video. In fondo a
  destra c'è scritto quanto tempo si vede e che scala si usa;
- **scala verticale fissa** su tutta la registrazione: le curve non cambiano altezza mentre si scorre o
  si cambia la finestra. Dal menu del tasto destro si può adattare a quello che si vede (utile per
  guardare un tratto tranquillo da vicino) e scegliere la finestra. Finestra e scala si ricordano;
- clic: sceglie un istante nel segnale; doppio clic: porta il video lì; trascinare in orizzontale:
  fa scorrere la traccia (sincronizzazione a mano);
- le curve sono linee sottili, di un pixel: si ridisegnano a ogni frame senza rallentare lo
  scorrimento, anche con finestre larghe;
- nella passo *Sincronizza* si scelgono i canali da mostrare.

**Dati persi.** Dove il Bluetooth ha perso campioni la curva si interrompe e il tratto è velato in
grigio ("dati persi", se c'è posto): una linea dritta sopra il buco sembrerebbe un segnale senza
picchi. Lì un picco non può esserci; nelle prove del 9 ottobre, durante la corsa, il piede destro era
senza dati per il 40% del tempo.

**Togliere le oscillazioni.** Passo *Sincronizza*, sotto i canali: **togli le oscillazioni: passa-basso a
… Hz** (20 Hz proposti). È un filtro a fase zero (avanti e indietro): non ritarda, un picco resta dov'è,
ma più basso e più largo; vicino a un salto brusco la curva può andare un po' oltre (anche sotto zero
per |a|). Si applica tratto per tratto, i buchi restano buchi. **Vale solo per i grafici**: rilevamento
degli appoggi, picchi, allineamenti e "Picco vicino" usano sempre i dati grezzi. La corsia filtrata lo
scrive nel titolo; un segnale troppo lento per quel taglio (oltre il 40% della sua frequenza, per
esempio 30 Hz sul bacino a 50 Hz) resta grezzo. La scelta resta nella sessione.

**|a|, il modulo dell'accelerazione.** Per un sensore con accelerazione sui tre assi c'è anche il
canale **|a|** (in fondo alla lista, "modulo dei tre assi, calcolato"), ed è quello mostrato
all'aggiunta del sensore. Non dipende da come è montato il sensore: è la grandezza su cui il
programma cerca l'impatto. I singoli assi invece sì. Sulle prove di Tekna-Cam Lab (9 ottobre 2026)
la verticale a riposo cade quasi tutta sull'asse **y** del sensore (0,86-0,97 g); l'asse z è
inclinato di 55-88° dalla verticale, e il suo picco può venire fino a 30-40 ms prima o dopo quello
dell'impatto. Per vedere il contatto si guarda |a|, non az.

**I segni del rilevamento.** Sulle corsie dell'IMU di un piede (dx o sx nel nome o nella posizione)
ci sono i picchi che il programma ha scelto (vedi *Appoggi dagli IMU dei piedi*):

- **triangolo pieno**: il contatto, cioè il picco d'impatto su |a|;
- **triangolo vuoto**: lo stacco, cioè il picco della rotazione di spinta;
- una linea punteggiata scende dal triangolo fino in fondo alla corsia;
- il colore è quello del lato (verde dx, rosso sx), più chiaro se l'evento è incerto.

Seguono i parametri scelti nella finestra *Appoggi dagli IMU…* (soglia, verso della spinta):
cambiandoli, i segni si spostano subito. Con gli eventi segnati a mano si vede a colpo d'occhio di
quanto il picco scelto dista dal contatto vero.

### Sincronizzazione

**A mano**: si fa scorrere la traccia del sensore rispetto al video, fino a far coincidere un
riferimento (per esempio il picco d'impatto con il cursore del frame dell'appoggio, o con la linea di
un evento).

- **Trascinando in orizzontale** nel grafico: mentre si trascina la corsia dice di quanto è spostata
  (per esempio "spostata di +40,0 ms"); lasciando, lo spostamento si applica. Con la finestra di
  tempo stretta (Ctrl+rotella sul grafico) si arriva a meno di un millisecondo per pixel.
- **Pulsanti** ◀ 10 ms, ◀ 1 ms, 1 ms ▶, 10 ms ▶ (passo *Sincronizza*), sul sensore scelto.
- Diventa la coppia **"a mano"** (*Misurata-manuale*, con l'incertezza di frame e campione): una
  sola per sensore, che si aggiorna a ogni spostamento. Si combina con le altre coppie secondo le
  incertezze: su quella dichiarata dallo stesso orologio (±200 ms) prevale quasi del tutto; per
  avere solo lo spostamento a mano, le altre coppie si tolgono ("Togli coppia").

**Da un evento comune**: passo *Sincronizza*, con un evento visto sia dal video sia dal sensore (lampo del LED, impatto,
battito di mani): si va al frame dell'evento, si clicca lo stesso istante nel segnale ("Picco
vicino" cerca il campione di massima variazione entro 50 ms) e "Aggancia: frame corrente ↔ punto
scelto". Con più coppie si stima anche la deriva dell'orologio. Finché non c'è una coppia, il
segnale è allineato in modo provvisorio (primo campione sul primo frame) e lo dice.

### Ritaglio delle tracce

Una registrazione comincia spesso prima di quello che serve: i sensori partono due minuti prima del
video, il video un minuto prima della partenza. Nel passo *Sincronizza*, **Ritaglia le tracce…** apre
sotto il video il pannello **Ritaglia**, con tutta la registrazione sull'orologio della sessione: una
corsia per camera e una per sensore, per intero. Prima si sincronizza, poi si ritaglia.

Quello che si taglia **esce dal lavoro**: non si vede sulla linea del tempo e nei grafici, non entra
nei calcoli (appoggi, reset dei sensori, misure, punti automatici), non va nel video esportato. **I
file non si toccano** e niente si cancella: il ritaglio si allarga o si toglie quando si vuole.

- **Che cosa**: *tutte le tracce*, *video* (tutte le camere) o *sensori*. Vale per i due pulsanti
  accanto.
- **Comincia qui** e **Finisci qui**: il lavoro comincia, o finisce, all'istante corrente. Si porta il
  video sul fotogramma giusto (anche un fotogramma alla volta) e si preme: è preciso al fotogramma.
- **Maniglie arancioni** all'inizio e alla fine di ogni corsia: si trascinano, una traccia alla volta,
  e mentre si trascina un cartello dice l'istante e quanto resta. Si possono portare anche più in
  fuori, per riprendere una parte tagliata; lasciando, il video va sul nuovo bordo.
- **Un clic sulle corsie** porta lì il video. Dove il video non arriva (una parte tagliata, i sensori
  prima del video) resta scelto l'istante cliccato, e «Comincia qui» o «Finisci qui» usano quello.
- Le parti tagliate sono **velate**, con scritto quanto manca. **Solo la parte tenuta** ingrandisce
  il tratto su cui si lavora; **Rimetti tutto** toglie i ritagli; **Chiudi** chiude il pannello, i
  ritagli restano. Nel passo si legge sempre su che cosa si lavora («Lavori su 10.0 s di video e
  18.0 s di sensori»).

Da sapere:

- **I tempi ripartono da zero** dal primo fotogramma tenuto della camera di riferimento: sulla linea
  del tempo, nei grafici, nelle tabelle. Durate e differenze non cambiano.
- **Punti ed eventi** già segnati nei fotogrammi tagliati restano da parte (la barra in basso dice
  quanti) e tornano quando il ritaglio si allarga. Nel file della sessione ci sono sempre tutti. I
  punti fissi (paline, linee) valgono in tutti i fotogrammi e restano.
- **Il fermo in piedi** per il reset dei sensori deve restare nella parte tenuta dei sensori: per
  questo i sensori si possono far cominciare prima del video. Se un ritaglio lo toglie, il programma
  lo dice subito.
- **Le fotocellule non si ritagliano**: una loro prova è già una corsa sola. Nel pannello si vedono
  il via e le porte, per orientarsi.
- **Il montaggio** segue il ritaglio: gli stessi istanti contati dal nuovo zero, e solo i pezzi che ci
  sono ancora. Anche i **disegni** e le cose che si vedono **a tratti** (§10) restano sui loro fotogrammi; quelli
  nella parte tagliata tornano quando il ritaglio si allarga.
- **Dal montaggio**: tolti dal montaggio i tempi morti prima e dopo, «Lavora solo su questo» fa lo
  stesso ritaglio senza passare da qui (§16, *Montaggio*).
- Con **più camere** ognuna ha il suo inizio e la sua fine. «Comincia qui» dopo la fine di una camera
  non la tocca (di lei non resterebbe nulla) e lo dice.
- Il ritaglio si **annulla** come ogni altra modifica (Ctrl+Z) e si salva nella sessione (formato
  0.14); un programma più vecchio apre la sessione con le registrazioni intere.
- Non si ritaglia mentre il programma segue un punto o riconosce il corpo: prima si aspetta che
  finisca.

### Fotocellule

File → **Aggiungi fotocellule…** (Ctrl+Maiusc+F) e si sceglie l'esportazione Excel delle fotocellule:
una riga per prova con ora (al minuto), nome, tempo e distanza totali e, per ogni tratto, tempo,
lunghezza e velocità (le colonne «T», «L», «V»).

- **La prova**: il programma propone quella con l'ora più vicina all'ora della ripresa del video
  (dai metadati del video, in ora locale); si conferma o se ne sceglie un'altra. Nella sessione
  restano solo il file e la riga, come per gli IMU: il nome non si salva.
- **Il via e le porte**: lo 0 è il **segnale di partenza**, non un passaggio dell'atleta; le porte
  sono alla fine di ogni tratto (nelle prove del 9 ottobre a 3, 5, 10 e 20 m, il primo raggio a 90 cm
  da terra, gli altri a 110 cm). Il programma controlla che i tratti sommino al tempo totale.
- **Niente grafico**: le fotocellule si vedono come **traccia** sotto la linea del tempo (il via e
  le porte, ⚠ finché non sono agganciate) e **sul video**, in basso a sinistra: il tempo dal via e,
  nel primo frame dopo il passaggio a una porta, la porta con il suo tempo (bordo rosa). Un clic su
  una porta nella traccia porta a quel frame.

**Sincronizzare**: finché non si aggancia una porta, il via sta sul primo frame (provvisorio). Passo
*Sincronizza* → **Fotocellule…** (resta aperta mentre si naviga):

1. si va al **primo frame in cui l'atleta ha superato il raggio** di una porta che si vede nel video:
   l'anca o il busto, all'altezza del raggio;
2. si sceglie la porta nella tabella e **Aggancia la porta scelta al frame corrente**.

- Il passaggio cade tra quel frame e il precedente, come per gli eventi; l'incertezza è di mezzo
  frame più il millesimo delle fotocellule.
- **Una porta basta.** Con più porte gli agganci si combinano, e la colonna **scarto** dice di
  quanto ogni porta non torna con le altre (frame meno porta, in ms): una porta interrotta prima
  da un braccio, o dopo da una gamba, si riconosce. La stessa porta agganciata di nuovo prende il
  posto della precedente.
- Gli agganci stanno sull'orologio della camera di riferimento: si possono prendere porte diverse
  da camere diverse, **dopo** aver sincronizzato le camere.
- Il **via** si aggancia solo se il segnale di partenza si vede nel video.
- In alternativa si **trascina la traccia** delle fotocellule: lo spostamento prende il posto delle
  porte agganciate. "Togli gli agganci" torna al provvisorio.

---

## 16. Salvare ed esportare

### Sessione

File → **Salva sessione** (Ctrl+S) o **Salva sessione con nome…**. Il file `.tva.json` contiene:
riferimenti ai video e ai segnali (percorso e impronta, mai le immagini né i valori), punti, eventi,
ricette di misure e calibrazioni, agganci tra camere e sensori, ritagli delle tracce, tipo di analisi
(dal formato 0.15; un file che non lo dice è un'analisi libera), com'è fatta la ripresa, gli oggetti
della scena (i clic, le distanze e le dimensioni scritte o misurate sul video, la gara), atleta e dati
copiati dall'anagrafica,
profili ottici in uso, cronometri, visibilità, marker e disegni.

- **Alla riapertura** ogni file si ricontrolla. Un file spostato va **ricollegato**; un file con
  un'impronta diversa viene rifiutato. Se il video sta nella stessa cartella della sessione si ritrova da solo:
  si può spostare o copiare su un altro computer tutta la cartella. Un video mancante con la tabella dei PTS in
  cache si apre lo stesso, e il programma avvisa che si vedono i punti e le misure, non le immagini.
- Un file che non è una sessione, o è di una versione più nuova, non si apre e si dice perché.
- Il salvataggio è atomico: un'interruzione non rovina il file. Se non riesce (disco pieno, cartella protetta, file
  tenuto occupato da un altro programma) si dice, le modifiche restano nel programma, e chiudendo la finestra non si
  perdono: resta aperta.
- Le finestre di salvataggio partono dalla cartella della sessione; se non è ancora salvata, da quella del video.
- Salvando, i numeri detti della scena si mettono da parte per «Come l'ultima volta» (§9): in un file
  a parte nella cartella dati dell'utente, non nella sessione.
- Il **modello dell'atleta** calcolato (§8) si salva accanto, in un file con lo stesso nome
  (`prova.tva.json` → `prova.tva.modello.npz`): solo numeri, angoli e lunghezze dei muscoli. Va
  spostato insieme alla sessione; se manca o è rovinato la sessione si apre lo stesso, senza modello.
  Quali muscoli e quale lato si guardano stanno nella sessione. Accanto c'è anche la **scena per la
  vista 3D** (`prova.tva.scena.npz`, circa 6 MB ogni mille fotogrammi): se manca, il resto funziona e
  manca solo il 3D.
- È un **dato personale**: tienilo fuori dal repository e trattalo come i video.

### CSV

Tabella delle misure, forze, passi: punto e virgola come separatore e virgola decimale. Si aprono in Excel con un
doppio clic, lettere accentate comprese. Se il file è già aperto in Excel non si può riscrivere: il programma lo
dice, basta chiuderlo e riprovare.

### Immagini

File → **Salva immagine del frame…** (Ctrl+E), o **Esporta** in alto, o il passo *Racconta*: il frame a piena risoluzione con i disegni come a
schermo (il punto scelto non è evidenziato). **Salva immagine senza disegni…** (Ctrl+Maiusc+E):
solo il frame. PNG o JPEG; serve l'originale a schermo (indicatore ORIGINALE). Le immagini mostrano
l'atleta: vanno trattate come i video.

### Montaggio

Il pulsante **Montaggio**, sotto il video, apre il pannello del montaggio sopra la linea del tempo.
Serve a fare il **video da esportare**: per togliere dal lavoro l'inizio o la fine di una
registrazione c'è il ritaglio delle tracce (§15, passo *Sincronizza*), e il montaggio lavora su
quello che il ritaglio ha tenuto.
Lavora sul **tempo della sessione**: dopo la sincronizzazione video, sensori, fotocellule ed eventi
stanno sullo stesso orologio, e un taglio li taglia tutti insieme. Prima si sincronizza (passo
*Sincronizza*), poi si taglia: le camere ancora da sincronizzare stanno al loro posto provvisorio.
Senza montaggio il video da esportare è tutta la sessione, al tempo vero.

Le corsie, dall'alto: i **pezzi**, una corsia per **camera** (chiara dove riprende, piena dove si vede
nel montaggio), i **sensori** scelti per i grafici, le **fotocellule**, gli **eventi**. I tagli sono
linee rosse che attraversano tutte le corsie; le parti tolte sono velate. **Restringi al montaggio**
chiude le parti tolte; la testina bianca è l'istante corrente. In fondo la corsia **nel video**, che è su un altro
tempo, quello del video finito: quanto posto prende ogni pezzo con la sua velocità, e quanto dura. Anche lì un clic
sceglie il pezzo e porta il video a quell'istante, e il tasto destro apre il menu del pezzo.

- **Anteprima** (Maiusc+Spazio): il montaggio come uscirà, con ralenti, fermi e cambi di camera,
  dall'istante corrente se è nel montaggio, altrimenti dall'inizio. Si vede la prima camera della
  vista; lo spazio, un clic o un tasto per muoversi la fermano.
- **Tagliare**: X taglia il pezzo nell'istante corrente; con **Lama** attiva, un clic taglia lì.
- **Scegliere un pezzo**: un clic, su qualsiasi corsia (il video va a quell'istante). Il pezzo scelto
  si illumina dall'alto in basso, su tutte le corsie.
- **Togliere un pezzo**: scelto il pezzo, **Canc** (o il pulsante **Togli**, o Maiusc+Canc): sparisce
  dal video e resta velato sulle corsie. L'ultimo pezzo di video non si toglie. Canc toglie il pezzo
  solo se è l'ultima cosa scelta: dopo un clic sul video torna a togliere disegni e punti.
- **Tasto destro** su un pezzo, anche con la Lama accesa: il menu del pezzo, con *Togli*, *Tieni solo
  questo* (tutto il resto esce dal video), *Taglia alla testina* e *Fermo immagine alla testina*
  (attivi se la testina è dentro quel pezzo), *Velocità* e *Vista*. Su un fermo immagine: *Togli il
  fermo immagine*. Su una parte tolta: **Rimetti**, e il tratto torna un pezzo al tempo vero.
- **Accorciare e allungare**: si trascinano i bordi arancioni del pezzo scelto, fino ai pezzi vicini.
- **Lavora solo su questo**: compare nella riga dei comandi (e in fondo al menu del tasto destro)
  quando il montaggio comincia dopo l'inizio della sessione o finisce prima della sua fine, cioè
  quando si sono tolti i tempi morti in testa o in coda. Toglie quelle parti anche **dal lavoro**: è
  un ritaglio delle tracce (§15) dal primo all'ultimo pezzo, e la linea del tempo in basso, i grafici
  e la riproduzione si accorciano. I pezzi tolti in mezzo restano solo del video. Se il fermo in
  piedi del reset sta nella parte tolta in testa, i sensori cominciano mezzo secondo prima di lui,
  così il reset resta. I file non si toccano: Ctrl+Z annulla, e «Rimetti tutto» nel pannello
  Ritaglia (passo *Sincronizza*) riporta le registrazioni intere.
- **Velocità del pezzo scelto** (tavola AV2), nella seconda riga dei comandi: i pulsanti 1×, ½×, ¼×, ⅛×; il
  cursore o il numero, **dal 2 al 100%** del tempo vero; oppure **quanto deve durare** nel video, e la velocità si
  calcola da sola. Trascinando il cursore la corsia «nel video» si muove subito; la rotella sul cursore lo sposta
  di un punto per cento. Un numero scritto vale con Invio, e anche senza, appena si usa un pulsante o si clicca sulle
  corsie; si scrive con la virgola o con il punto. **A tutti i pezzi** dà a tutti la stessa velocità; i fermi
  immagine restano com'erano. Cambiata mentre gira l'anteprima, l'anteprima continua da lì con la velocità nuova.
- **Fermo immagine** (K): l'istante corrente resta fermo per qualche secondo (2 di partenza; la durata
  si cambia scegliendo il fermo, il segno arancione sulla corsia dei pezzi). È il posto giusto per i
  disegni di un solo fotogramma.
- **Vista** del pezzo scelto: automatica, affiancate, griglia, solo una camera, una camera grande e le
  altre piccole nell'angolo.
- **Aggancia agli eventi**: tagli, bordi e cambi vicini a un evento segnato ci cadono sopra. La lama guarda solo gli
  eventi dentro il pezzo cliccato.
- **Tutta la sessione** ricomincia da capo.
- Un clic su una corsia porta il video a quell'istante; sulla corsia di una camera, a quella camera.

**Più camere.** Nella finestra «Camere…» ogni camera ha il suo ruolo nel montaggio (*Nel montaggio*):

- **in fila lungo la pista**: ognuna riprende un tratto. Si vede una camera alla volta; nella zona
  comune si passa alla successiva nel **cambio di camera**, il segno «⇄» sulla sua corsia. Il cambio
  automatico cade dove un punto seguito in tutte e due le camere sta più al centro nella camera dopo
  (la stessa regola dei dati uniti); senza punti seguiti, a metà della zona comune. Si trascina per
  spostarlo; doppio clic per tornare a quello automatico.
- **stessa scena, altro angolo**: riprende lo stesso momento e si vede insieme alla camera in fila.

Il ruolo automatico: in fila se la camera è calibrata su un tratto della pista lontano più di 2 m da
quello delle altre camere calibrate; senza calibrazione, in fila se riprende per lo più un tempo
diverso dalle altre. Con la vista automatica: una camera a tutto schermo, due affiancate, da tre in
su in griglia (al massimo quattro).

Il montaggio è presentazione: il video originale non cambia, misure ed eventi restano sul tempo
vero. Si salva nella sessione (formato 0.13; i montaggi del formato 0.12, a fotogrammi di una camera,
si convertono da soli).

### Video

**Esporta il video…** (Ctrl+Maiusc+R, nel pulsante **Esporta** in alto, nel pannello del montaggio e
nel passo *Racconta*): il montaggio in un file **MP4 H.264**.

- **Velocità** (tavola AV1): tutto il video più lento, a piacere, **dal 2 al 100%** del tempo vero, con i pulsanti
  (1×, ½×, ¼×, ⅛×, 1/16×), il cursore o il numero. Sotto c'è scritto quanto durerà il video e da che velocità in
  giù si vedono tutti i fotogrammi ripresi (a 240 al secondo, in un video a 30, dal 12,5%); più piano ancora ognuno
  resta più a lungo. Non serve aprire il montaggio. Se un pezzo ha già la sua velocità le due si moltiplicano: un
  pezzo a ¼×, con tutto a ½×, va a ⅛×. I fermi immagine durano quanto prima.
- Si scelgono la frequenza (30 o 60 fotogrammi al secondo), le dimensioni (come l'originale, 1080 o
  720 righe), i **sensori**, la **vista 3D**, se mettere disegni, punti, misure, eventi e cronometri
  come a schermo (gli strati spenti in *Sul video* restano spenti, §3), e se scrivere la velocità
  nell'angolo in alto a destra dei pezzi rallentati e dei fermi («¼×», «20%», «fermo»).
- **Immagini chiave** (tavola AO4): con «in una fascia sotto il video» le immagini chiave scelte nella linea del
  tempo (§10) che cadono nel montaggio vanno, una dopo l'altra, in una fascia sotto il video, mentre il video
  continua senza fermarsi. Ogni casella è il fotogramma di quell'evento, ingrandito sull'atleta (i suoi punti più
  un quarto per parte), con i disegni che si vedevano in quel fotogramma, tranne il riquadro dei numeri, gli
  eventi e i cronometri; sotto c'è che cos'è e quando («1 · contatto dx · 0,18 s»), arancione per il destro,
  azzurro per il sinistro. Una casella si riempie quando il video arriva al suo istante; l'ultima arrivata ha il
  bordo arancione; le altre aspettano, tratteggiate. Per uno stacco l'immagine è l'ultimo fotogramma a terra (lo
  stacco è segnato nel primo in aria), come nelle schede del tipo: lì si vede l'angolo del piede d'appoggio. Fino
  a 8 immagini la fascia è una riga; da 9 a 16, due righe; oltre, due righe di caselle più piccole. Con i video in
  verticale l'atleta resta intero, con le bande ai lati della casella. Il fotogramma esportato diventa più alto; con la banda dei sensori sotto, la fascia sta
  sopra la banda. La scelta si ricorda; senza immagini chiave scelte la riga è spenta.
- **Inquadratura**: il video esce come lo si vede. Se la vista è ingrandita, ogni camera esce con lo zoom
  della sua vista, con le proporzioni del video e sempre dentro l'immagine; con «segui l'atleta» l'inquadratura
  lo segue fotogramma per fotogramma, ammorbidita su 0,2 s perché non tremi, e dove i punti mancano resta
  ferma sull'ultimo posto noto. Disegni, punti e scritte hanno la misura che hanno a schermo, non si
  ingrandiscono con l'immagine. Il dialogo lo dice («come a schermo: zoom 2,3×, segue l'atleta»); **tutto il
  fotogramma** esporta il video intero senza cambiare lo schermo. Il dettaglio non aumenta: si allargano i
  pixel ripresi dalla camera, ma il soggetto riempie il video. Una camera che non è a schermo esce intera.
- **Vista 3D** (solo con il modello calcolato, scheda Muscoli): **niente**; **accanto al video**, a
  destra di tutto, alta quanto il fotogramma esportato (con la banda dei sensori sotto, anche lei) e
  larga quanto il lato più corto del video (il fotogramma diventa più largo); **da sola**, al posto del
  video. È il modello come si vede nella vista 3D, con la stessa
  inquadratura, istante per istante sul tempo della sessione: nel ralenti si muove con il video. Fuori
  dal tratto calcolato c'è il fotogramma più vicino, con la scritta che lo dice.
- **Sensori**: i canali scelti per i grafici, un secondo prima e uno dopo l'istante, con la testina
  fissa al centro, le fasce degli appoggi dietro, il nome e il valore di adesso. Dove: in una **banda
  sotto il video** (il video resta intero, il fotogramma diventa più alto di un terzo), in un
  **riquadro velato sopra il video** (formato 16:9, copre la parte alta), **accanto al video con i
  numeri di adesso** (il video scende al 75%; a destra il tempo, la fase, l'ultima porta delle
  fotocellule passata con il suo tempo dal via, e un grafico per canale; sotto gli appoggi di tutto il
  montaggio), o no. La banda segue il tempo della sessione: con le camere in
  fila scorre senza salti al cambio di camera, con più angoli è una sola per tutte.
- Ogni camera dà il suo fotogramma di quell'istante, dall'originale a piena risoluzione, ruotato come
  a schermo, con il suo nome quando ce n'è più d'una. Nel ralenti ogni fotogramma vero si ripete
  finché non arriva il successivo: **nessun fotogramma inventato**.
- Le scelte si ricordano. L'esportazione si può annullare: il file a metà si toglie da solo.
- Se il file da riscrivere è aperto in un altro programma, l'esportazione non comincia e si dice. Se lo diventa
  mentre si esporta, il video nuovo va accanto con un altro nome («video (2).mp4»): il lavoro non si perde.
- Il video mostra l'atleta: va trattato come i video da cui viene.

---

## 17. Scorciatoie da tastiera

| Tasti | Azione |
|---|---|
| F1 | la guida |
| ← → | un frame |
| Maiusc+← Maiusc+→ | dieci frame |
| PagSu PagGiù | cento frame |
| Home Fine | inizio, fine |
| Ctrl+← Ctrl+→ | segno precedente, successivo sulla linea del tempo |
| barra spaziatrice | riproduci, pausa |
| barra spaziatrice tenuta giù, trascinando | sposta l'immagine ingrandita |
| ↑ ↓ | punto precedente, successivo nell'elenco |
| Canc, Backspace | togli il pezzo del montaggio appena scelto; altrimenti il disegno scelto; senza, il punto scelto dal frame |
| V H B | Seleziona, Mano, Punti del corpo |
| L P F C R T A | linea, polilinea, freccia, cerchio, rettangolo, etichetta, angolo |
| S Q G | riflettore, lente, griglia |
| D, Invio, N | su un tratto da controllare dei punti del corpo: scambia dx e sx, va bene così, è nascosto |
| Invio | nel passo Segna, scheda Eventi: segna il prossimo evento della lista del tipo nel frame in cui sei |
| F11 | schermo intero, e ritorno (con la scena su un'altra finestra: la scena a tutto schermo) |
| Esc, Invio | annulla il disegno a metà; finisci polilinea e freccia curva |
| Esc | lascia il sensore, il riferimento o l'oggetto della scena che si ha in mano, o quello che si sta trascinando; chiude il riquadro aperto su un punto |
| Alt+← Alt+→ | passo Scena, scheda Oggetti: l'oggetto scelto di un centimetro lungo la corsa, a sinistra o a destra sullo schermo |
| Alt+↑ Alt+↓ | passo Scena, scheda Oggetti: la dimensione dell'oggetto scelto di un passo in più o in meno (un centimetro, un grado) |
| X, K, Maiusc+Canc | montaggio: taglia alla testina, fermo immagine, togli il pezzo scelto (anche Canc, o il tasto destro sul pezzo) |
| Maiusc+Spazio | anteprima del montaggio, avvia e ferma |
| M | momento chiave nel frame |
| 0 | zoom intero |
| + (o =), − | ingrandisci, riduci attorno al centro della vista |
| F2 F3 F4 F5 F6 | apri o chiudi pannello del passo, grafici, linea del tempo, vista 3D, strumenti |
| F10 | solo il video, e di nuovo com'era |
| 1 … 9 | sul video: punti del corpo, scheletro, misure e angoli, centro di massa, marker e sensori, oggetti della scena, linee guida e griglia, disegni, eventi e cronometri |
| O | sul video: spegni tutto, e riaccendi com'era |
| Ctrl+Z, Ctrl+Maiusc+Z (o Ctrl+Y) | annulla l'ultima modifica, rifalla |
| Ctrl+O | apri video |
| Ctrl+Maiusc+O | apri sessione |
| Ctrl+Maiusc+L | apri registrazione Tekna-Cam Lab |
| Ctrl+Maiusc+V | aggiungi video alla sessione |
| Ctrl+Maiusc+G | aggiungi segnale |
| Ctrl+Maiusc+F | aggiungi fotocellule |
| Ctrl+S, Ctrl+Maiusc+S | salva sessione, con nome |
| Ctrl+E, Ctrl+Maiusc+E | salva immagine, senza disegni |
| Ctrl+Maiusc+R | esporta il video |
| Ctrl+Maiusc+A | anagrafica atleti |
| Ctrl+Q | esci (chiede se salvare) |

| Mouse sul video | Azione |
|---|---|
| clic | tap del punto scelto (sull'originale); non nel passo Scena |
| clic, nel passo Scena | mette il riferimento che si ha in mano; i punti del corpo lì non si toccano |
| trascinare un riferimento (passo Scena) | lo sposta; accanto c'è la lente |
| clic su un punto | lo sceglie e apre il riquadro delle sue frecce |
| clic sul centro di massa o su un sensore | apre il riquadro delle sue frecce |
| trascinare un punto | lo sposta |
| clic su un oggetto della scena (passo Scena, scheda Oggetti davanti) | lo sceglie |
| trascinare un oggetto della scena, o la sua maniglia tonda | lo sposta lungo la corsa, o ne misura la dimensione; accanto c'è la lente |
| Alt trascinando un oggetto della scena | va dove lo si porta, anche in alto e in basso |
| Ctrl+clic | tap anche sopra un altro punto |
| Maiusc+clic | punto nascosto (*Dedotto*) |
| rotella | un frame avanti (giù) o indietro (su) |
| Maiusc+rotella | dieci frame |
| Ctrl+rotella, due dita sul trackpad | zoom a passi piccoli |
| tasto destro o centrale, trascinando | sposta l'immagine ingrandita |
| clic destro, nel passo Scena | la scheda «Riferimento qui»: un riferimento del piano messo lì, con le sue misure |
| nella scheda «Riferimento qui»: clic nella lente, Alt+frecce | affina il punto: dove si clicca, o di un pixel del video |
| barra spaziatrice giù e tasto sinistro, trascinando | sposta l'immagine ingrandita |
| Alt mentre si disegna | il vertice non si aggancia al punto del corpo vicino |

---

## 18. Provenienza e incertezza

Ogni dato dichiara da dove viene. Dalla più forte alla più debole:

| Provenienza | Significato | Esempi |
|---|---|---|
| **Misurato-automatico** | misurato da un algoritmo | punti seguiti, centro di un marker, punti del corpo riconosciuti dalla rete con il voto alto, frequenza misurata |
| **Misurato-manuale** | misurato dal coach | tap sui punti, eventi |
| **Dichiarato** | dichiarato o ipotizzato | camera in bolla, coordinate delle paline, modello antropometrico, centro di massa |
| **Dedotto** | ricavato da un modello o stimato | punti nascosti, punti del corpo riconosciuti dalla rete con il voto basso, forze, velocità e accelerazioni ricavate dal video, accelerazione e inclinazione dei sensori, punto ripreso da un'altra camera senza marker |

Una misura prende la provenienza **più debole** tra i suoi ingredienti. L'incertezza si dichiara
dove si sa calcolare: calibrazione (cm), forze (±N), sincronizzazione delle camere (ms), aggancio
dei sensori.

---

## 19. Limiti noti e verifiche da fare

- **Atleti da Dok** (§12): provato con un cloud finto e atleti inventati, non ancora sul cloud vero della squadra.
  Le chiamate sono le stesse dell'app e delle pagine degli allenatori di Dok; il tipo «email» del codice e il «non
  creare account nuovi» sono quelli della libreria JavaScript di Supabase, ma la descrizione dell'interfaccia REST
  (openapi del server Auth) non li elenca. Se in Dok
  cambiano i campi degli atleti o le chiavi del test «antropometria», Tekna Lab va aggiornato. Se il portachiavi
  del sistema non c'è, la sessione vale fino alla chiusura del programma.
- **Scheletro che si adatta al video** (§6): provato solo su corse inventate (una che accelera, con il
  braccio lontano messo dalla rete su quello vicino, picchi e dita piegate sotto la pianta: lì sbaglia di 1-2
  pixel dove la rete sbaglia di 15-30), mai su una ripresa vera. I pesi (quanto tira un punto sicuro, quanto
  costa un'accelerazione, quando un punto è assurdo) sono scelte tarate su quelle corse. Se un arto resta
  coperto a lungo (più di mezza falcata) prima e dopo non bastano a dire che cosa ha fatto in mezzo. La
  cerniera del piede dai punti della rete non si ricava (caviglia e tallone sono troppo vicini): senza le tue
  correzioni è al 73% del piede. Gli angoli sono nell'immagine: la camera deve essere di fianco e ferma. Il
  voto della rete si conosce solo come «sicuro» o «basso».
- **Piede a due pezzi** (§6): provato su piedi e appoggi inventati. «Fermo a terra» vale con la camera ferma: con
  una camera che si muove i punti messi fermi nell'immagine sarebbero sbagliati. Alla fine della spinta il
  metatarso si alza prima della punta: negli ultimi fotogrammi dell'appoggio il metatarso fermo a terra è un poco
  basso. Le proposte usano il tallone e la caviglia della rete: se la rete sbaglia anche quelli in tanti
  fotogrammi dell'appoggio, la proposta sbaglia con loro. I controlli delle lunghezze («il tallone accorcia il
  piede», tavola AQ1) non ci sono ancora.
- **Pagella della rete** (§6): provata con reti finte e fotogrammi inventati. Le tre reti a 384×288 si
  caricano e rispondono (provate su un'immagine inventata il 3/12/2026), ma non sono mai state confrontate su
  una ripresa vera; la licenza dei loro pesi non è dichiarata, come per la rete di partenza. L'errore misura la
  distanza dal punto segnato a mano, che a sua volta ha il suo errore: sotto il centimetro le reti non si
  distinguono più dal coach.
- **Angoli del corpo** (`tekna-lab-angoli.md` §5.1): con i punti della rete il ginocchio è l'angolo più affidabile;
  anca e busto hanno uno scarto sistematico (il punto «anca» della rete non è il centro dell'articolazione), caviglia
  e piede sono i meno precisi; il lato lontano dalla camera si copre o si scambia più spesso. I fotogrammi al secondo
  contano quanto i punti: a 60 fps fra un fotogramma e l'altro il ginocchio dello stacco cambia di circa 9°. Le voci
  nuove delle schede sono provate solo su figure inventate, non su una ripresa vera.
- **Tipo di analisi**: si scelgono partenza dai blocchi, corsa, ostacoli, lungo e triplo e analisi
  libera. Lista e scheda del tipo sono provate su dati sintetici; gli eventi e le misure proposti
  sono una prima scelta, da correggere con l'uso. La ripresa standard della partenza non è ancora
  definita: il programma non
  controlla come è messa la camera. Nella scheda della corsa mancano l'oscillazione verticale del
  centro di massa e le posizioni passo per passo. Dalle prove di Tekna Dok il tipo non si legge: si
  sceglie a mano (§3).
- **Passo Scena**: provato su scene inventate, mai su una ripresa vera. Un riferimento nuovo prende
  il primo nome libero della sessione (R1, R2…, contando i punti di tutte le camere) o quello che si
  scrive; poi il nome non si cambia: si toglie il riferimento e se ne aggiunge un altro. Tolto dalla
  tabella, il riferimento resta fra i punti fissi, con il suo clic. Il ✓ del passo dice solo che ogni
  camera ha il piano della corsa calibrato: il terreno non conta, e quanto è buona la calibrazione lo
  dice l'errore sotto la tabella, non il ✓. Le calibrazioni fatte prima, con la finestra «Calibrazione»
  che non c'è più, si aprono nella tabella così come sono.
- **Oggetti della scena**: ci sono la linea e i blocchi della partenza, gli ostacoli e l'asse di
  battuta; la zona di cambio e gli altri vengono dopo. Sono provati su scene inventate, mai su una
  ripresa vera: resta da vedere se il clic sul bordo della linea, sul piede della pedana e al piede
  dell'ostacolo è abbastanza preciso (a 250 pixel per metro un pixel è 4 mm; con l'atleta piccolo
  nell'immagine molto di più). Stanno nel piano della corsa: lo scarto di lato dei due blocchi non
  c'è. Del blocco si dice solo l'inclinazione, dell'ostacolo solo l'altezza: il resto della forma è
  un disegno (larghezza dell'ostacolo 1,20 m, piedi 70 cm: non letti sul regolamento). Con più camere
  ogni oggetto va messo in ognuna, anche se le camere hanno la stessa calibrazione. Nella vista 3D e
  nel file per Blender i blocchi stanno di lato dove li mette il modello (sotto il piede più vicino),
  e la loro larghezza (12 cm) è un disegno: visti di fronte o dall'alto non sono una misura. Lì gli
  oggetti sono stati visti solo con un atleta inventato che corre; il file è provato aprendolo con
  Blender 4.0 su questo PC.
- **Sagome da trascinare**: provate su scene inventate, con un attrezzo disegnato; mai su una
  ripresa vera. La dimensione misurata con la maniglia vale quanto la mano che la porta e quanto la
  calibrazione: il programma non dice di quanto può sbagliare. L'altezza si misura sul piano della
  corsa, in mezzo alla corsia: la maniglia va portata al centro della sbarra, non a un suo capo.
  L'inclinazione del blocco si misura nel piano della corsa, e i blocchi veri stanno di lato: con la
  camera vicina c'è un errore di prospettiva. Il righello a terra e la calamita sui segni di gara
  (terza proposta delle tavole) non ci sono. Con Alt e una freccia serve la calibrazione. Con lo
  schermo del portatile le maniglie sono piccole: aiuta lo zoom (Ctrl+rotella).
- **Come l'ultima volta**: si ricorda una scena sola per tipo di analisi e per atleta, quella
  dell'ultimo salvataggio con dei numeri: riaprire una sessione vecchia, cambiarle i numeri e
  salvarla la fa diventare «l'ultima». Sono numeri che stanno solo su questo PC: non vanno
  nell'anagrafica e non si scambiano con Tekna Dok. Provato su scene inventate.
- **Lungo e triplo**: il tipo è nuovo, e gli eventi e le misure sono una prima scelta, provata solo
  su una corsa inventata (mai su un salto). Lo stacco del salto si segna a parte dallo stacco del
  piede. La punta rispetto alla linea di stacco vale quanto il clic sull'asse e il punto «punta»: a
  250 pixel per metro un pixel è 4 mm. Velocità e angolo di stacco vengono dal centro di massa
  lisciato, in un momento in cui cambia in fretta: sono da prendere con cautela finché non si
  confrontano con un salto vero. I tre balzi del triplo vogliono una ripresa che li veda tutti, di
  solito più camere in fila, e l'atterraggio è «dove tocca il piede più basso», non il segno nella
  sabbia. Per i più piccoli, che staccano da una zona e non da un'asse, non c'è ancora niente. Le
  misure dell'asse (20 cm per 1,22 m) non sono lette sul regolamento.
- **Ostacoli**: il tipo è nuovo, e gli eventi e le misure sono una prima scelta. Le misure di gara
  sono quelle della FIDAL per il 2026, con le altezze al centimetro: quelle al millimetro di World
  Athletics non sono nel programma, e vanno scritte a mano se servono. Gli ostacoli messi dalla
  distanza dalla partenza stanno all'altezza zero della calibrazione: se lo zero in altezza non è la
  pista, sono disegnati più in alto o più in basso. Lo zero della calibrazione è uno solo per tutta
  la sessione. Le misure del
  passaggio valgono per un ostacolo alla volta. Il piede a terra è «il più basso dei due»: con un
  piede segnato alla caviglia e l'altro al metatarso può sbagliare. Lo stacco d'attacco e il contatto
  dopo l'ostacolo si segnano a parte dai contatti e dagli stacchi dei piedi: per la lunghezza dei tre
  passi lo stesso frame va segnato due volte. La velocità persa vuole i punti del corpo anche negli
  appoggi prima e dopo. Tutto è provato su una corsa inventata, senza un ostacolo vero.
- **Camera nello spazio**: è ricavata dal piano della corsa e dal profilo ottico; serve a disegnare
  gli oggetti larghi e a guardare il 3D dal punto in cui sta la camera. Provata su camere inventate:
  lì torna esatta senza errori nei clic, e regge con i clic imprecisi se i riferimenti sono 6 e ben
  distanti. Quanto sbaglia è una stima: rifà il conto 24 volte
  con i riferimenti spostati a caso, e conta solo i clic. Con una focale sbagliata (un profilo ottico
  di un altro zoom) sbaglia di molto senza accorgersene: si controlla a occhio, guardando se
  l'ostacolo disegnato cade su quello vero. Con riferimenti toccati quasi senza errore la stima può
  dire «0.0 cm»: vuol dire che i clic vanno d'accordo fra loro, non che la camera è perfetta.
- **Più persone nel video**: la scelta dell'atleta è provata con una rete finta. Sulle riprese vere
  resta da vedere quanto spesso la rete che trova le persone non vede l'atleta raccolto sui blocchi
  (allora non chiede e prende chi vede: serve il riquadro a mano) e se le soglie (un terzo della
  taglia per chiedere, una taglia per ritrovarlo) vanno ritoccate.
- **Ritaglio delle tracce**: provato solo su registrazioni sintetiche. Dove il video è tagliato non
  si vede il fotogramma prima di riprenderlo: si porta la maniglia più in fuori e si guarda dove è
  arrivata. Le corsie del montaggio e la linea del tempo mostrano solo la parte tenuta.
- **Verifiche su riprese reali in corso.** Profilo ottico su un telefono reale, marker, forze (senza
  una pedana di confronto) e più camere sono stati verificati su dati sintetici.
- **Frequenza del telefono**: il campione reale dichiara 480 fps e ne misura 465. Tutti i tempi
  vengono dai PTS; il test del LED dirà se sono giusti.
- **Parallasse**: un punto fuori dal piano calibrato (l'arto del lato lontano) ha un errore di
  scala; ai bordi delle camere si sposta di centimetri. Per i punti del corpo lo corregge la prospettiva
  (§9), se si sa dove sta la camera, con le distanze dal piano di un modello generico e non dell'atleta:
  mai provata su una ripresa vera.
- **Rolling shutter** tra telefoni diversi: da misurare nella prova reale con più camere.
- **IMU**: il WitMotion via Bluetooth arriva con il tempo di ricezione, a gruppi di 8 campioni, e
  **in ritardo fino a 0,2 s** sul video (44 e 176 ms nella prova misurata, diverso per ogni sensore): va allineato
  sugli eventi segnati. Con la calibrazione dell'app l'allineamento di partenza è entro 30-40 ms: da
  verificare su una prova vera che abbia insieme calibrazione e appoggi segnati. Con tre sensori su un telefono se ne perde dal 5 al 45%, con buchi fino a
  1,3 s (prove del 9 ottobre 2026).
- **Allineamento sul bacino**: verificato su dati sintetici e su una prova vera con il sacro a 200 Hz e
  pochi dati (un impatto per piede); da verificare con il sacro a 50 Hz lungo tutta la corsa.
- **Appoggi dal sensore allineato** (il tratto quieto): provati su sensori finti e sulle 12 corse di
  campo del 14 ottobre 2026 (appoggio trovato in 4 passi su 5, gli altri stimati; passi irregolari scesi
  dal 35-39% al 12-14%). **Non sono ancora stati confrontati con un video**: dove cadono di preciso
  contatto e stacco veri lo dirà la taratura, che parte vuota. Finché non ha 5 confronti la durata
  dell'appoggio è quella vista dal sensore (109-111 ms in mediana su quelle prove), probabilmente un
  po' diversa dal vero. La correzione è una sola per tutti: se dipende dalla velocità o dall'atleta si
  vedrà dalla precisione che non scende. Le soglie (3,5 e 4,5 g, 40 ms, 300 °/s) sono scelte su quelle
  prove, con sensori a 200 Hz sulle scarpe.
- **Frenata del piede**: è una stima con ± 0,4 m/s di incertezza, buona per confrontare, non
  verificata contro una pedana o un video. Il sensore del bacino direbbe quanto frena il corpo, non
  il piede: non è ancora usato per questo.
- **Appoggi dai picchi** (sensore senza reset): la frustata dello stacco e la gamba che frena in aria
  sono forti quanto l'impatto, e la regola "un picco per passo doppio, il più forte" spesso le
  sceglie come contatto.
- **Punti del corpo in automatico**: la precisione sulle riprese vere non è ancora misurata (serve
  una ventina di fotogrammi segnati a mano da confrontare). Negli studi pubblicati la stessa rete sbaglia
  gli angoli di 5-8 gradi in media, di più sul lato lontano. I punti della rete non sono i reperi del
  vocabolario: l'anca è il centro dell'articolazione e non il grande trocantere, la punta è l'alluce,
  il metatarso è il mignolo. Le soglie dei voti (0,5 e 0,1) e le regole dei tratti da controllare sono
  tarate su dati finti. La licenza dei pesi della rete per un uso commerciale è da verificare: il
  codice è Apache 2.0, i pesi vengono da raccolte di immagini con licenze proprie.
- **Frecce sui punti**: velocità, accelerazione e forza istantanea vengono dal movimento lisciato:
  gli impatti spariscono, e la precisione sulle riprese vere non è misurata. La scelta automatica del
  taglio è provata su corse simulate. Il posto di un sensore è legato a un segmento nell'immagine, non
  nello spazio: se il segmento gira fuori dal piano il sensore si sposta con la sua proiezione.
- **Reset dei sensori e inclinazione**: provati su sensori finti e, per la parte che i sensori dicono
  da soli (fermo, lato, verso), sulle 12 corse di campo del 14 ottobre 2026, che però partivano dai
  blocchi senza il fermo in piedi. **Il confronto con il video su una ripresa vera non è ancora stato
  fatto.** Il programma non può sapere da solo se nel fermo l'atleta è in piedi: lo segnala solo per i
  sensori del tronco, e solo se c'è una corsa. Sui piedi l'inclinazione durante gli impatti è incerta.
  Le soglie (5 °/s e 0,7 s per il fermo, 65% per il lato, 2 m/s per il verso) sono scelte su quelle
  prove. Migliorare contatti e stacchi con queste informazioni è il passo dopo.
- **Modello dell'atleta**: provato solo su un atleta inventato (un omino a segmenti che corre), mai
  su una ripresa vera. Su quell'omino, con l'errore che ci si aspetta dalla rete, anca e ginocchio del
  lato vicino sbagliano di 1–3°, la caviglia di 2–3,5°, la lunghezza dei muscoli dietro la coscia di
  2–4 mm su 80–95 mm di escursione: sono numeri ottimistici, perché l'omino è fatto come il modello.
  Tutto è nel piano della corsa; la larghezza del bacino di fianco non si vede e resta quella del
  modello. I nomi italiani dei muscoli sono letti dalle sigle del modello (Rajagopal e altri 2016 per
  le gambe, Christophy e altri 2012 per il tronco), non ricontrollati sugli articoli. Le licenze dei
  modelli da cui deriva quello di Pose2Sim e delle forme delle ossa sono da verificare prima di
  distribuire il programma insieme a quei file. Quali muscoli mostrare nella scheda del tipo (bicipite
  femorale e retto femorale per la corsa, bicipite femorale nei «pronti» e all'uscita per la partenza)
  è una prima scelta, da correggere con l'uso; sull'atleta inventato i «quando» non dicono niente,
  perché non corre come una persona. La velocità di allungamento è la pendenza di una curva che viene
  da punti stimati: su una ripresa vera può tremare più che sull'atleta inventato, e i 20 millesimi di
  lisciatura sono una prima scelta. La **vista 3D** è stata vista solo sull'atleta inventato; fuori dal
  piano della corsa mostra il modello, non una misura, e la profondità misurata (sensori, seconda
  camera) non c'è ancora. Il **modello sopra il video** è stato visto solo sull'atleta inventato, dove
  le articolazioni del modello stanno a 1–2 cm dai punti. Sulla prima prova vera (una partenza dai
  blocchi, 23/11/2026, controllata solo con i numeri) il modello sbagliava i gomiti: braccia dritte,
  gomiti a 5–6 cm dai punti, fino a 40. Corretto, i gomiti stanno a 3–4 cm (mediana), i polsi a 2–4,
  le ginocchia a 2–4. Il centro del gomito del modello sta comunque un paio di centimetri più in là del
  punto del gomito, perché il marker del modello è lì; la rotazione dell'omero è tenuta vicino a zero,
  quindi non è una misura. L'**esportazione per Blender** è provata aprendo il file con
  Blender 4.0 su questo PC, senza finestra: le ossa e i muscoli sono al loro posto e si muovono. Non è
  stata provata con altri programmi 3D, né controllata con il verificatore ufficiale del formato. Le
  ossa sono quelle del modello, non un corpo con la pelle. Mancano ancora gli oggetti della scena
  (blocchi, ostacoli). «Apri in OpenSim Creator» non c'è.
- **Modello completo, con le braccia**: provato solo su un atleta inventato che corre (e parte dai
  «pronti»), mai su una ripresa vera, né su un lancio o un salto. Su quell'atleta i gomiti del modello
  stanno a 1 cm dai loro punti (prima 2), i polsi a meno di 1 cm; il calcolo dura circa due volte e
  mezzo. Di fianco le rotazioni della spalla non si vedono: nei lanci, dove la spalla ruota molto fuori
  dal piano della camera, i muscoli delle braccia saranno credibili solo con più camere o con i sensori.
  La scapola segue il braccio con il ritmo di MoBL-ARMS, uguale per tutti; trapezio, romboidi e dentato
  anteriore non ci sono. Quando il braccio passa per la verticale l'angolo «piano di elevazione» di
  MoBL cambia di colpo: le lunghezze dei muscoli restano lisce, e la spalla della scheda è calcolata a
  parte, ma va guardato su riprese vere. Il filtro dei salti brevi è tarato su un caso solo (il
  bicipite). L'unione dei due modelli è nostra, non pubblicata da nessuno: il controllo dice che spalle
  e attacchi del gran dorsale sono al loro posto, non che il modello sia validato. I nomi italiani dei
  muscoli delle braccia vengono dalle sigle di MoBL-ARMS. Le liste dei muscoli dei tipi sono una prima
  scelta, da correggere con l'uso. La licenza di MoBL-ARMS è da verificare prima di distribuire.
- **Scena su un'altra finestra**: provata senza schermo, mai con due schermi veri. Da vedere lì: su
  quale schermo si apre la prima volta, se la finestra dei comandi resta comoda senza il video, se
  spostare l'elenco dei punti lontano dal video dà fastidio nel passo Segna.
- **Distribuzione**: dal 13/12/2026 c'è la ricetta degli installatori (`strumenti/pacchetto`, §2); quello di
  Windows è stato provato su un PC vero, con i punti del corpo e i muscoli. L'installatore non è firmato: Windows avvisa
  che non lo conosce. La prima beta va a due o tre allenatori di fiducia, su Windows e Linux. **Licenza**: GNU GPL
  versione 3 o successive (decisione del 12/12/2026; il motore del modello, `tva_modello`, Apache 2.0); il
  testo è nel file `LICENSE`, il resto nel `README.md`. Con la GPL la libreria dei video (PyAV, che porta con
  sé x264 e x265) va bene com'è. Su Windows le prove
  automatiche girano sulle macchine di GitHub (936 su 946 al primo giro; le dieci sono state sistemate, tra
  cui i messaggi del motore dei muscoli con le lettere accentate rovinate). I pesi della rete (RTMPose) non
  hanno una licenza dichiarata e nascono da raccolte in parte solo non commerciali; le braccia MoBL-ARMS sono
  solo per uso non commerciale: per una beta gratuita va bene, prima di un uso a pagamento no.
- I nodi aperti con il dettaglio sono nei documenti di sessione, che restano nel repository di lavoro.

---

## Storico delle modifiche

Ogni aggiornamento del manuale aggiunge una riga: data, ultimo commit descritto, cosa è cambiato.

| Data | Commit | Modifiche |
|---|---|---|
| 7 ottobre 2026 | `cfd2aca` | Prima versione: descrive il programma a questo commit (punti trascinabili, linea del tempo con i momenti chiave, immagini, barra dei comandi, più camere, sensori e WitMotion). |
| 10 ottobre 2026 | voce di menu | Avvio dal menu del desktop (§2): installatore, icona, "Apri con" per i video, log degli errori. |
| 10 ottobre 2026 | Tekna-Cam Lab | Registrazioni di Tekna-Cam Lab (§15): video e IMU insieme, già allineati sullo stesso orologio; limiti dei tempi Bluetooth (§19). |
| 10 ottobre 2026 | rotella | La rotella scorre i frame (Maiusc: dieci), lo zoom passa a Ctrl+rotella (§3, §5, §17). |
| 10 ottobre 2026 | sensore sul video | Sincronizzazione a mano facendo scorrere la traccia; IMU associato al suo punto nel video, con il vettore dell'accelerazione (§15). |
| 10 ottobre 2026 | appoggi dagli IMU | Contatti e stacchi dagli IMU dei piedi, confronto con quelli segnati, allineamento sui contatti; orologio del sensore ricostruito per Tekna-Cam Lab (§15). |
| 11 ottobre 2026 | appoggi e voli | Fasce di appoggio e volo sotto la linea del tempo, sullo sfondo dei grafici e come fase sul video, dagli eventi o dagli IMU (§10). |
| 12 ottobre 2026 | modulo e segni | Canale \|a\| (modulo dei tre assi) mostrato di default per gli IMU; triangoli sui picchi scelti come contatto e stacco nelle corsie dei piedi; perché i singoli assi ingannano (§15). |
| 12 ottobre 2026 | ritardo degli IMU | Gli IMU di Tekna-Cam Lab seguono il video di 175-200 ms: incertezza dichiarata ±200 ms; ritardo misurato su contatto e stacco segnati di un appoggio, allineamento con un appoggio intero, aggiunta degli eventi solo a sensore allineato; limite del rilevamento (frustata dello stacco) (§15, §19). |
| 12 ottobre 2026 | più camere insieme | Apri video con una sessione aperta chiede se aggiungere il video come camera; viste affiancate o una sopra l'altra, nello stesso istante, un clic per cambiare la camera su cui si lavora; una traccia per camera sotto la linea del tempo; sincronizzazione a mano facendo scorrere la camera; momenti chiave che sono contatti o stacchi riconosciuti dal nome (§3, §4, §10, §14). |
| 12 ottobre 2026 | fotocellule | Esportazione Excel delle fotocellule: prova proposta dall'ora della ripresa, via e porte come traccia e sul video, aggancio di una o più porte al frame del passaggio con lo scarto di ciascuna, scorrimento a mano (§15, §17). |
| 13 ottobre 2026 | Tekna-Cam Lab del 13/10 | Dal file della prova: il via dall'app come evento «via», il layout delle fotocellule (con il controllo delle porte dell'Excel), il ritardo degli IMU calibrato nell'app corretto per l'orologio ricostruito; IMU a 50 e 200 Hz nella stessa prova; zero del video confermato (§15, §19). |
| 13 ottobre 2026 | orologio degli IMU | Corretto l'orologio ricostruito degli IMU: i tratti che si sovrappongono si tirano indietro invece di spingere avanti i successivi (sfasamenti fino a 150-180 ms lungo la corsa); ritardi misurati di nuovo: 44 ms il piede sinistro, 176 il destro (§15, §19). |
| 13 ottobre 2026 | piedi sul bacino | Allineamento del bacino sui contatti segnati e dei piedi sul bacino, tratto per tratto e per lato: un riferimento per tutta la corsa (§15, §19). |
| 15 ottobre 2026 | grafici | Dati persi visibili nei grafici (curva interrotta, tratto velato); filtro a fase zero per togliere le oscillazioni, solo per guardare (§15). |
| 4 novembre 2026 | aspetto | Nuova disposizione: tema scuro K3IRON con Rubik; barra alta con menu ≡, sessione, cinque passi del lavoro, Salva ed Esporta; strumenti a sinistra del video; pannello del passo al posto delle sei schede; riga dei comandi sotto il video; pagina d'inizio con tre pulsanti (§3, e i rimandi alle schede in §4, §12, §13, §15, §16). |
| 4 novembre 2026 | nome | Il programma si chiama Tekna Lab nella finestra, nella voce di menu e nel manuale (ora `tekna-lab-manuale.md`); le impostazioni salvate col nome vecchio si riprendono da sole. Restano con la sigla di prima i pacchetti `tva_*` e i file `.tva.json` (§2). |
| 4 novembre 2026 | disegni | Strumenti di disegno a sinistra del video: linea, polilinea, matita, freccia, freccia curva, cerchio, rettangolo, etichetta, numeri, angolo, angolo con la verticale, distanza; Seleziona e Mano; vertici agganciati ai punti del corpo; angolo e distanza sui punti diventano misure libere; colore, spessore, tratto e quando si vedono accanto al disegno; scheda Disegni; salvati nella sessione, formato 0.11 (§3, §8, §17). |
| 4 novembre 2026 | montaggio e video | Pannello del montaggio sotto il video: pezzi tagliati con la lama o alla testina (X), bordi trascinabili, pezzi spostati, ralenti 1×–⅛×, fermo immagine (K), togli e chiudi il buco (Maiusc+Canc), aggancio agli eventi, registrazione intera con usato e tolto; esportazione in MP4 H.264 con i disegni e la velocità scritta, senza fotogrammi inventati; montaggio nella sessione, formato 0.12 (§3, §16, §17). |
| 4 novembre 2026 | montaggio sulla sessione | Il montaggio lavora sul tempo della sessione: un taglio taglia insieme camere, sensori, fotocellule ed eventi; corsie per pezzi, camere, sensori, fotocellule ed eventi, parti tolte velate, «Restringi al montaggio». Ruolo delle camere nella finestra Camere (in fila, altro angolo) con proposta automatica; cambio di camera automatico dove l'atleta è più al centro, spostabile; vista del pezzo. Video con le camere composte e i sensori in una banda sotto, in un riquadro sopra o accanto con i numeri; formato 0.13 (§3, §16). |
| 4 novembre 2026 | anteprima | Anteprima del montaggio (Maiusc+Spazio) con ralenti, fermi e cambi di camera; nella scheda dei sensori accanto al video, l'ultima porta delle fotocellule con il tempo dal via (§16, §17). |
| 4 novembre 2026 | confronto | Scheda Confronto nel passo Analizza: una seconda sessione (B) accanto o in trasparenza sulla prova aperta, allineate sul via, sul primo contatto o su un momento chiave comune; numeri A, B e differenza (fotocellule, contatti, voli, frequenza, misure nel momento allineato); grafico di una misura con le due curve (§8). |
| 4 novembre 2026 | guardare meglio | Comandi della vista sul video: Adatta, Riempi, 100%, 200%, ruota di 90°, specchia (per camera, salvati, anche nelle esportazioni), schermo intero (F11). Riflettore (S) e lente (Q) fra i disegni, anche agganciati ai punti del corpo; griglia (G), regolare senza calibrazione (§3, §8, §17). |
| 10 novembre 2026 | annulla e grafici | Annulla e Ripeti (Ctrl+Z, Ctrl+Maiusc+Z) nella barra alta e nel menu, su tutto quello che entra nella sessione, fino a 100 passi. Grafici dei sensori: la rotella scorre i frame come sul video, Ctrl+rotella cambia la finestra (da ±0,1 a ±60 s, dal touchpad un passo per scatto), scala verticale fissa su tutta la registrazione o adattata dal menu del tasto destro (§3, §5, §15, §17). |
| 11 novembre 2026 | scorrevolezza | Scorrere i frame e modificare la sessione non rifà più ogni volta tutti i calcoli e tutti i disegni. Scorrendo (linea del tempo, rotella, frecce) si muovono subito video, grafici e cursori, il pannello a destra si aggiorna quando ci si ferma, e l'originale si legge solo allora. Le curve dei grafici sono linee di un pixel. Annullare una modifica a punti, eventi, misure, disegni o montaggio non ricostruisce la finestra (§3, §5, §15). |
| 12 novembre 2026 | punti del corpo in automatico | Riconoscere i punti del corpo con una rete già addestrata (RTMPose, 21 punti del vocabolario), su una o più camere, in sottofondo; modelli scaricati la prima volta dopo una conferma; i tap del coach mai sovrascritti; tratti da controllare (scambi di lato, salti) con le risposte «Scambia dx e sx», «Va bene così», «È nascosto» sopra il video; nuovo disegno dei punti (pieno arancione i tuoi, anello azzurro gli automatici, grigio tratteggiato gli stimati, giallo i dubbi), scheletro, striscia dei punti sulla linea del tempo, misure nuove fuori dal video (§6, §8, §10, §17, §18, §19). |
| 12 novembre 2026 | frecce e sensori sul corpo | Frecce di velocità, accelerazione e forza sui punti che si accendono (riquadro sul punto con un clic, scheda Vettori nel passo Analizza, curve sotto il video), dal movimento lisciato con il taglio scelto sui dati; forza istantanea sul centro di massa. I sensori si mettono sul corpo con un clic o trascinandoli dal riquadro Sensori sul video: si legano al segmento più vicino e lo seguono; posto proposto dal nome. Sparisce la finestra «Sensore sul video…»; l'interruttore dei vettori degli IMU passa nella scheda Vettori (§6, §8, §13, §15, §17, §18, §19). |
| 12 novembre 2026 | reset dei sensori | Reset dei sensori (§15): dal fermo in piedi e dal movimento il programma capisce com'è montato ogni IMU con il giroscopio, senza più scegliere a mano l'asse in avanti. Barretta dell'inclinazione su ogni sensore allineato, parallela al suo pezzo di corpo; inclinazione e rotazione nel riquadro, con accanto quelle dello stesso pezzo di corpo dal video, e come curve sotto il video; stato del reset nel vassoio e nella scheda Vettori, con la riga di controllo quando qualcosa non torna; «Azzera qui», «Da solo», «Inverti»; fascia verde del fermo sulla linea del tempo. Regola per le registrazioni: un secondo fermo in piedi prima di mettersi in posizione (§8, §10, §15, §18, §19). |
| 12 novembre 2026 | appoggi, taratura, frenata | Con il sensore allineato gli appoggi di un piede si trovano dal tratto quieto (passi contati sulla rotazione, contatto sull'impatto, stacco alla fine del tratto quieto), con gli appoggi stimati dove mancano campioni; il ritardo del sensore si misura sugli appoggi e basta un contatto segnato. Taratura che si fa da sola: salvando, gli appoggi segnati a mano per intero entrano in un file della cartella dati (solo numeri), messi insieme da prove diverse; da 5 in su correggono la durata. Frenata del piede a ogni appoggio (m/s): in tabella, come freccia sul video e come curva. Finestra «Appoggi dagli IMU» con appoggio, volo, frenata, impatto, come è stato trovato, taratura, dettagli ed esportazione CSV (§8, §15, §19). |
| 13 novembre 2026 | ritaglio delle tracce | Nel passo Sincronizza il pannello «Ritaglia» mostra tutta la registrazione, una corsia per camera e per sensore: «Comincia qui» e «Finisci qui» per tutte le tracce, il video o i sensori, maniglie da trascinare su ogni corsia, «Rimetti tutto». Quello che si taglia esce dal lavoro (linea del tempo, grafici, calcoli, punti automatici, video esportato); i file restano interi, punti ed eventi dei fotogrammi tagliati restano da parte e tornano, i tempi ripartono da zero, il montaggio segue. Avviso se il ritaglio toglie il fermo in piedi dei sensori. Formato della sessione 0.14 (§15, §16). |
| 13 novembre 2026 | montaggio più semplice | Nel montaggio un clic su qualsiasi corsia sceglie il pezzo, che si illumina su tutte le corsie; Canc lo toglie (se è l'ultima cosa scelta). Tasto destro, anche con la Lama accesa: menu del pezzo con Togli, Tieni solo questo, Taglia e Fermo immagine alla testina, Velocità, Vista; su una parte tolta «Rimetti». Il pulsante «Togli e chiudi il buco» si chiama «Togli»; l'ultimo pezzo di video non si toglie. Il montaggio resta solo per il video da esportare (§16, §17). |
| 15 novembre 2026 | più persone nel video | Riconoscendo i punti del corpo, se nel primo fotogramma le persone sono più di una il programma si ferma, le contorna e chiede di cliccare sull'atleta; se non è fra quelle si trascina un riquadro attorno a lui. «Indica sul video…» lo fa in un fotogramma qualsiasi: la rete parte da lì, in avanti e all'indietro. Le indicazioni restano nella sessione («Togli» le cancella). Perso l'atleta, la rete lo riprova dove dovrebbe essere e non passa più a un'altra figura: i fotogrammi restano vuoti e alla fine si dice quanti e da dove (§6, §19). |
| 16 novembre 2026 | lavora solo sul montaggio | Nel montaggio, tolti i tempi morti in testa o in coda, compare «Lavora solo su questo» (nella riga dei comandi e nel menu del tasto destro): ritaglia le tracce dal primo all'ultimo pezzo, così la linea del tempo in basso, i grafici e la riproduzione si accorciano. I sensori tengono il fermo in piedi del reset; i pezzi tolti in mezzo restano solo del video (§15, §16). |
| 16 novembre 2026 | tipo di analisi | Senza una prova aperta la finestra chiede «Che analisi fai?»: tredici tipi a gruppi (corsa, salti, lanci, corpo e posizione, analisi libera), a destra che cosa serve e che cosa aprire. Per ora si scelgono partenza dai blocchi, corsa e analisi libera; gli altri sono spenti, con «più avanti». Il tipo resta nella sessione (formato 0.15), si legge in alto accanto al nome della sessione e da lì si cambia; l'ultimo scelto vale per le sessioni nuove. Non cambia ancora quello che il programma propone nei passi (§3, §16, §19). |
| 16 novembre 2026 | com'è fatta la ripresa | Nel passo Prova la sezione «Ripresa»: altezza della camera, distanza dall'atleta, su che cosa è allineata e una nota, per ogni camera. Sono cose dette dal coach, restano nella sessione e non entrano nei calcoli: servono a confrontare le prove e a fissare la ripresa standard. Nella pagina «Che analisi fai?» la partenza dai blocchi chiede una camera da vicino, allineata in modo standard; la corsa una ripresa libera, sempre di fianco (§3, §4). |
| 16 novembre 2026 | lista e scheda del tipo | Con la partenza dai blocchi o la corsa: nel passo Segna, in cima alla scheda Eventi, la lista degli eventi del tipo in ordine (fatti, il prossimo, mancanti), con «Segna qui» e il tasto Invio, e un clic sul nome per andare al frame; nel passo Analizza, in cima alla scheda Misure, la scheda del tipo con le misure già pronte lette nei momenti della lista, e in giallo che cosa manca dove un valore non si può avere. Sono le misure di sempre: niente calcoli nuovi (§3, §8, §10, §17). |
| 17 novembre 2026 | modello dell'atleta: muscoli | Nuova scheda *Muscoli* nel passo Analizza (c'è se sul PC è installato il motore OpenSim, o se la sessione ha già un modello): dice che cosa serve al calcolo, lo lancia in un programma a parte («Calcola», «Rifai», «Ferma», con la barra), dice com'è andato e quando è da rifare; scarica i file del modello di Pose2Sim dopo una conferma. Si scelgono il lato e i muscoli da mostrare, fino a sei, con «Altri muscoli…» per tutti quelli del modello; accanto a ognuno l'allungamento massimo rispetto alla lunghezza in piedi, con un clic si va a quel fotogramma. Angoli del modello nel fotogramma. Sotto il video una corsia «modello · muscoli» per lato, con un pallino al massimo di ogni ciclo del passo. Il risultato si salva accanto alla sessione (`.tva.modello.npz`). I grafici, quando compaiono, prendono un terzo dell'altezza. Con la scheda il pannello di destra è un po' più largo. §3, §8, §15, §16, §19. |
| 17 novembre 2026 | muscoli nella scheda del tipo | La scheda del tipo ha un gruppo in più, «Muscoli, dal modello», dove il modello si può calcolare o c'è già. Corsa: bicipite femorale (allungamento massimo, quando cade rispetto al contatto o allo stacco dello stesso piede, destra e sinistra) e retto femorale. Partenza dai blocchi: bicipite femorale nei «pronti» e all'uscita, gamba davanti e dietro. Se il modello manca lo dice, con un collegamento alla scheda Muscoli. Nella scheda Muscoli il massimo accanto a ogni muscolo è ora quello dei cicli interi del passo, quando ce ne sono: lo stesso numero della scheda del tipo. §8, §19. |
| 17 novembre 2026 | finestra «Muscoli e angoli» | Nella scheda Muscoli, «Ingrandisci…» apre una finestra che resta aperta mentre si scorre il video: a sinistra le stesse scelte (lato, muscoli) e quali angoli mostrare; a destra le curve grandi su tutto il tratto calcolato (lunghezza dei muscoli, velocità di allungamento, angoli del modello), con un clic che porta il video a quell'istante; sotto la tabella dei massimi (allungamento, quando, velocità più grande) e «Esporta CSV…». §8, §19. |
| 17 novembre 2026 | vista 3D | Nella scheda Muscoli il riquadro «Vista 3D»: con «accanto al video» lo scheletro con i muscoli compare accanto al video e ne segue il fotogramma. Viste «Dalla camera», «Di fronte», «Dall'alto», «Libera»; si trascina per ruotare, Ctrl+rotella avvicina. Il piano della corsa è disegnato, e fuori dalla vista dalla camera un avviso dice che lì si vede il modello, non una misura. Muscoli scelti o tutti, colorati con il loro colore o per quanto sono allungati; ossa, terreno e piano si accendono e si spengono. Il motore scrive la scena per il 3D in un file accanto alla sessione (`.tva.scena.npz`): i modelli calcolati prima vanno rifatti. §8, §16, §19. |
| 17 novembre 2026 | modello sopra il video | Nel riquadro «Vista 3D» della scheda Muscoli la casella «sopra il video»: le ossa del modello (linee bianche), la testa e i muscoli scelti disegnati sull'atleta, fotogramma per fotogramma, per vedere se il modello combacia prima di fidarsi dei numeri. Tratteggiato se il calcolo è da rifare; entra anche nelle immagini e nei video esportati. §8, §19. |
| 17 novembre 2026 | scena su un'altra finestra | «Scena a parte», nella barra alta: il video con gli strumenti (e le altre viste, 3D compreso) si stacca in una finestra sua, da mettere su un secondo schermo; nella finestra dei comandi restano passi, pannello, grafici e linea del tempo, con i grafici al posto del video. I tasti di sempre valgono anche nella scena; in fondo ha riproduzione, fotogramma e il pulsante per tornare. Si riporta anche chiudendola. F11 mette a tutto schermo la scena. §3, §17, §19. |
| 17 novembre 2026 | esportare per Blender | Nel riquadro «Vista 3D» della scheda Muscoli, «Esporta per Blender…»: la scena 3D in un file glTF binario (`.glb`), con le ossa che si muovono e i muscoli scelti (o tutti) con il loro colore, su tutto il tratto calcolato e con il tempo vero. Lo aprono Blender e gli altri programmi 3D. §8, §19. |
| 17 novembre 2026 | oggetti della scena | Con la partenza dai blocchi, nel passo Segna c'è la scheda «Scena»: la linea di partenza, il blocco davanti e il blocco dietro si mettono sul video con «Metti sul video» e un clic ciascuno, tre di fila. Nel riquadro dell'oggetto si scrivono la distanza dalla linea e l'inclinazione del blocco; un numero scritto vale più del clic. Con il piano della corsa calibrato gli oggetti si disegnano con la loro forma e le distanze si misurano sul video; senza, sono un segno. La scheda della partenza ha il gruppo «Linea e blocchi» (blocchi dalla linea, fra loro, inclinazione) e, nei «pronti», «spalle oltre la linea». Il formato della sessione non cambia. §3, §8, §9, §16, §17, §19. |
| 17 novembre 2026 | oggetti della scena in 3D | La linea e i blocchi ci sono anche nella vista 3D (casella «oggetti» del riquadro «Vista 3D») e nel file per Blender, fermi e arancioni. Lungo la corsa e in altezza stanno dove sono sul video; di lato ogni blocco sta sotto il piede del modello più vicino: è il modello, non una misura. §8, §9, §19. |
| 17 novembre 2026 | ostacoli | Si può scegliere il tipo «Ostacoli». Nella scheda «Scena» gli ostacoli si mettono uno per ognuno che si vede, con un clic al piede; in cima si può dire la gara (tabella FIDAL 2026), da cui vengono l'altezza e la distanza dalla partenza; l'altezza di ogni ostacolo si può scrivere o scegliere con un tocco. Lista del tipo: stacco d'attacco, contatto dopo l'ostacolo, contatti e stacchi. Scheda dell'ostacolo: distanza di stacco e di atterraggio, tempo di volo, centro di massa sopra l'ostacolo, inclinazione del busto, appoggio dopo l'atterraggio, lunghezza dei tre passi, velocità persa. Gli ostacoli ci sono anche nella vista 3D e nel file per Blender. §3, §8, §9, §10, §16, §19. |
| 17 novembre 2026 | camera nello spazio | Con il piano della corsa calibrato e il profilo ottico il programma ricava dove sta la camera e come è girata: gli oggetti larghi (la linea, gli ostacoli) si disegnano sul video con la loro larghezza, in prospettiva. Per ora serve solo a disegnare. §9, §19. |
| 17 novembre 2026 | ostacoli dalla partenza | Nella scheda «Scena», con una gara scelta: «Lo zero della calibrazione sta a … m dalla partenza» (0 se la calibrazione conta dalla partenza). Allora «Metti gli ostacoli che si vedono» li mette senza clic, e un ostacolo con il suo numero sta dove dice la gara; il riquadro mette accanto quello che dice il clic. §9, §19. |
| 17 novembre 2026 | camera nello spazio: errore e vista 3D | Il programma dice quanto può sbagliare la camera nello spazio al bordo della corsia (scheda Misure, sotto la calibrazione, e scheda Scena). Nella vista 3D «Dalla camera» guarda dal punto in cui sta la camera vera, quando si sa. §8, §9, §19. |
| 17 novembre 2026 | lungo e triplo | Si può scegliere il tipo «Lungo e triplo». Nella scheda «Scena» si mette l'asse di battuta, con un clic sulla linea di stacco. Lista del tipo: stacco del salto, atterraggio in buca (facoltativo, per il triplo), contatti e stacchi. Scheda del salto: ultimi due passi, punta del piede e linea di stacco, appoggio allo stacco, velocità del centro di massa in avanti e in alto, angolo di stacco, velocità persa; nel triplo i tre balzi e quanto pesano. La lista del tipo ora ha gli eventi facoltativi. §3, §8, §9, §10, §19. |
| 17 novembre 2026 | come l'ultima volta | Salvando una sessione i numeri detti della scena (distanze, dimensioni, gara, zero della calibrazione: mai i clic) si mettono da parte, per tipo di analisi e per atleta. In un'altra analisi dello stesso tipo, in cima alla scheda «Scena», «Come l'ultima volta» li riscrive; gli ostacoli si riprendono solo se non ce n'è ancora nessuno. I numeri stanno in un file della cartella dati dell'utente, senza nomi. §9, §16, §19. |
| 17 novembre 2026 | sagome da trascinare | Con la scheda «Scena» davanti gli oggetti si prendono sul video: un clic li sceglie, trascinati si spostano lungo la corsa (con Alt, dove si vuole). Quello scelto ha una maniglia tonda che misura sul video la sua dimensione, l'altezza dell'ostacolo o l'inclinazione del blocco: vale meno di quella scritta e più di quella della gara, e si legge «dal video». Mentre si trascina c'è una lente che ingrandisce il punto che si porta. Alt+← → sposta di un centimetro, Alt+↑ ↓ cambia la dimensione di un passo. Quello che sta dove dice un numero non si trascina. §9, §16, §17, §19. |
| 23 novembre 2026 | gomiti del modello | Il modello con i muscoli teneva le braccia dritte e i gomiti lontani dai loro punti quando la prova partiva dai «pronti»: con il braccio teso si girava l'omero su se stesso e ci restava. Ora la rotazione dell'omero, che di fianco non si vede, è tenuta vicino a zero, e il gomito segue il suo punto. I modelli calcolati prima vanno rifatti (Rifai). §8, §19. |
| 26 novembre 2026 | passo Scena | La calibrazione si fa prima: c'è un passo nuovo, **Scena**, fra Prova e Sincronizza, con due schede. «Camera e piani»: verso di corsa, profilo ottico, calibrazione del piano della corsa e del terreno, griglia di verifica e camera nello spazio. Ogni riferimento si aggiunge scrivendo x e y in metri e si mette con un clic sul video; si va avanti da soli al prossimo da mettere; messo, si sposta trascinandolo, con la lente. Nel passo Scena i clic non mettono punti del corpo. «Oggetti» è la scheda «Scena» di prima, spostata qui dal passo Segna. La finestra «Calibrazione…» non c'è più; nella scheda Misure resta una riga che dice com'è il piano della corsa. Il passo ha il ✓ quando ogni camera ha il piano della corsa calibrato. §3, §8, §9, §14, §17, §19. |
| 26 novembre 2026 | modello completo, con le braccia | Il modello dell'atleta può avere le braccia con i loro muscoli: nel riquadro del modello «Scegli il file delle braccia…» prende il file di MoBL-ARMS scaricato da SimTK e costruisce sul PC il modello completo (412 muscoli: deltoide, pettorale, cuffia dei rotatori, bicipite, tricipite, avambraccio e mano; i 28 fasci del gran dorsale restano quelli di prima). Gli angoli del modello hanno anche spalla e gomito. Nella scheda Muscoli l'elenco parte dai muscoli del tipo di analisi, con la zona accanto; i primi sei vanno nei grafici; «Cambia la lista del tipo…» li cambia su questo PC. Il motore toglie i salti brevi delle lunghezze. Nella vista 3D e nel file per Blender le ossa delle braccia, e il tronco senza scapole doppie. §8, §19. |
| 28 novembre 2026 | prospettiva | Quando si sa dove sta la camera i punti del corpo del lato vicino e del lato lontano tornano ciascuno sul suo piano, invece di stare tutti sul piano della corsa: il piede vicino non esce più basso, la gamba vicina non esce più lunga. La camera viene dai due piani calibrati (corsa e terreno, anche senza profilo ottico), dal profilo ottico o dalla distanza e dall'altezza scritte nella ripresa, che ora entrano nei calcoli. Vale per misure, centro di massa, frecce, scheda del tipo, disegni agganciati, sensori sul corpo, modello con i muscoli (che va rifatto) e passaggio fra camere; non per riferimenti, punti liberi e oggetti della scena, né per le analisi 3D e posturale. Nella scheda *Camera e piani* la riga «Prospettiva», con «Calibra il terreno» e «Scrivi nella ripresa…» quando manca qualcosa; la riga della camera dice da dove la sa. §3, §4, §8, §9, §19. |
| 28 novembre 2026 | scena vista dall'alto | Nel passo Scena una terza scheda, «Dall'alto»: la scena in scala vista dall'alto, con la pista (all'aperto, indoor sul rettilineo o sull'anello, su misura, senza corsie; quante corsie, quanto larghe, quella dell'atleta; il campo di analisi), l'asse di corsa, la linea, i blocchi, gli ostacoli, l'asse di battuta, le paline e i segni della calibrazione, la camera della prospettiva e il tratto di pista che vede, con quanto vale un pixel. Un elenco dà le misure di ogni cosa e se è sul video o solo in metri. La pista si salva nella scena della sessione; il formato non cambia. §3, §9. |
| 28 novembre 2026 | pianta grande | Nel passo Scena, sotto il video, l'interruttore «Video · Dall'alto»: la scena vista dall'alto prende il posto del video, grande e in scala, e nel pannello si apre la scheda «Dall'alto»; la riga scelta nell'elenco si accende anche lì. Uscendo dal passo Scena torna il video. §9. |
| 28 novembre 2026 | fotocellule sulla pianta | Nella scheda «Dall'alto» le porte delle fotocellule importate compaiono da sole ai loro metri dalla partenza, con i due pali e il raggio tratteggiato; se i metri della pianta non si contano dalla partenza stanno nell'elenco, «fuori pianta». §9. |
| 1 dicembre 2026 | libreria delle scene | La scena di una prova (pista, oggetti, e per ogni camera profilo ottico, verso, ripresa e calibrazione con i clic dei riferimenti) si salva con un nome e si riusa per il ragazzo dopo. Menu ≡ → «Libreria delle scene…»: elenco, pianta della scena, salva, rinomina, duplica, elimina con conferma, usa per la prova aperta. Nella pagina iniziale il riquadro «Scena della prova» con l'ultima usata già scelta; all'apertura del video la scena è già messa, con la griglia di verifica e la striscia «la camera si è mossa?» («Va bene», «Ricalibra»). I blocchi restano dell'atleta; un video di un'altra grandezza tiene solo i metri; una seconda camera aggiunta dopo prende la sua. §3, §9. |
| 2 dicembre 2026 | segni a terra | Nella scheda «Dall'alto» il coach mette i suoi segni a terra (nastri, coni): «+ Aggiungi un segno», il nome, i metri avanti e di traverso, oppure trascinandolo sulla pianta (anche su quella grande), a passi di 5 cm; toccarlo lo sceglie, «Togli» lo toglie. Stanno nella scena della sessione (Ctrl+Z li annulla, «Come l'ultima volta» li lascia) e nella libreria delle scene. Annulla dalla barra o dal menu, mentre si scrive in un campo, annulla prima quello scritto. §3, §9. |
| 2 dicembre 2026 | come farla | Nella scheda «Dall'alto», e sopra la pianta grande, l'interruttore «Com'è stata · Come farla»: con «Come farla» si prepara la prossima ripresa su una copia della scena, senza cambiare la prova. Si trascinano la camera (o se ne scrivono avanti, distanza dall'asse, altezza, girata e ottica), le paline e i segni; tratteggiata resta la camera di com'è stata. Il pannello dice che cosa cambia e quello che vedrai (che cosa entra nell'inquadratura, fin dove, quanti mm vale un pixel); «Salva nella libreria come scena da fare…» la mette nella libreria delle scene, dove ha «da fare». §9. |
| 2 dicembre 2026 | prepara la ripresa | Una scena si prepara anche senza video: «Prepara la ripresa…» nella pagina iniziale e «+ Prepara una scena nuova…» nella libreria aprono una finestra con la pianta grande e la scena da fare (pista, camera con la sua ottica, paline con le altezze dei segni, segni a terra, che cosa cambia, quello che vedrai), dalla pista vuota o da una scena della libreria; «Modifica…» riapre una scena da fare. Usata la scena da fare per la prima prova e calibrato il passo Scena, una striscia propone «Aggiorna la scena» con i clic di quella prova, per partire calibrati con i ragazzi dopo. §3, §9. |
| 2 dicembre 2026 | foglio per il campo | «Foglio per il campo…», in «Come farla» e in «Prepara la ripresa», salva un PDF A4 o stampa la scena da fare: la pianta in scala con i colori da carta e le paline con la loro lettera, la tabella «Da mettere in pista» con le caselle da spuntare, ogni cosa misurata dalle righe che in pista ci sono (lungo la corsa dalla linea, di traverso dal bordo della riga della corsia più vicina), la camera con altezza, girata e la diagonale fino a ogni palina per controllare, il telefono e quello che vedrai. Nessun dato dell'atleta sul foglio. §9. |
| 2 dicembre 2026 | angoli sul video | Quattro misure standard nuove, dopo una ricerca sulle fonti (`tekna-lab-angoli.md`): inclinazione del piede, angolo tibia-piede (la caviglia come World Athletics e ISB), inclinazione della gamba (anca-caviglia), inclinazione del corpo (metatarso-centro di massa, come il piede davanti al centro di massa). Nella scheda Misure le misure per zona del corpo con un occhio che le mette sul video, «quelli del tipo» e «nessuna»; sul video segmenti, arco e numero nel colore della misura, e un riquadro con i numeri grandi (spostabile o spento). Le schede dei quattro tipi leggono gli angoli nuovi: nella corsa cosce, tibia, piede, anca, inclinazione del corpo, separazione delle cosce con il segno e il ginocchio nell'appoggio; nella partenza tibie, cosce e caviglie nei «pronti», la gamba di spinta e la proiezione all'uscita, quattro primi passi più ricchi; negli ostacoli gli angoli allo stacco e all'atterraggio; nel salto gli angoli dell'appoggio di stacco e, nel triplo, di ogni balzo. §8. |
| 2 dicembre 2026 | spazio al video | Lo zoom va a passi piccoli (Ctrl+rotella, due dita sul trackpad, + e −), con la percentuale fra − e + nei comandi della vista e «◎ segui l'atleta», che con lo zoom lo tiene al centro; la barra spaziatrice tenuta giù fa trascinare l'immagine. La striscia fra video e pannello apre e chiude pannello (F2), grafici (F3), linea del tempo (F4), vista 3D (F5), strumenti (F6), e F10 lascia solo il video; menu Vista. «Sul video ▾» spegne e riaccende quello che c'è sopra il video, a gruppi (1–9, O tutto), anche nelle esportazioni. La vista 3D si esporta in video, da sola («Esporta il video…» nel riquadro Vista 3D) o accanto al video (dialogo Esporta il video). §3, §8, §16, §17. |
| 2 dicembre 2026 | verticale del centro di massa | In «Sul video» la linea verticale del centro di massa va con il centro di massa (tasto 4), non più con la griglia e le linee guida (tasto 7): spegnendo il disegno del piano della corsa la proiezione del centro di massa resta. §3. |
| 2 dicembre 2026 | atleti da Dok | Nell'Anagrafica «Carica da Dok…» (tavola AN1): si entra in Tekna Dok con email e codice per posta, si vede la squadra con chi è nuovo e chi ha misure nuove, si spuntano gli atleti e si copiano con nome, cognome, codice, sesso, data di nascita, gruppo e le misure (statura, altezza da seduto, piede, apertura delle braccia, massa) «da Dok». «Aggiorna da Dok» sulla scheda, «Esci da questo PC». Sola lettura: Tekna Lab non scrive in Dok. Grandezza nuova «lunghezza del piede». §12. |
| 3 dicembre 2026 | video ingrandito | Il video esportato esce come lo si vede: con la vista ingrandita esce ingrandito (proporzioni del video, sempre dentro l'immagine) e con «segui l'atleta» lo segue, con l'inquadratura ammorbidita su 0,2 s; disegni e scritte della misura di schermo. Nel dialogo la riga «Inquadratura» e «tutto il fotogramma». §3, §16. |
| 3 dicembre 2026 | quando si vede, immagini chiave | Ogni misura sul video ha la sua corsia sotto la linea del tempo (tavola AO2): si vede sempre, nell'appoggio del suo piede (dagli eventi o dagli IMU) o a tratti fatti trascinando sulla corsia; vale a schermo e nei video esportati. Corsia delle «immagini chiave»: gli eventi scelti vanno in una fascia sotto il video esportato, uno accanto all'altro mentre il video continua (tavola AO4), ingranditi sull'atleta con i loro disegni; nel dialogo «Esporta il video» la riga «Immagini chiave». §8, §10, §16. |
| 3 dicembre 2026 | pagella della rete | La pagella della rete (tavola AP1 con le croci della AP2): fotogrammi di prova scelti a caso, con la loro barra sopra il video e i punti della rete nascosti mentre li segni; finestra «Pagella della rete» con le reti a confronto punto per punto (errore medio in cm o px, punti non trovati, fotogrammi peggiori), le croci della rete accanto ai tuoi punti sul video e «Usa questa rete»; tre reti nuove da scaricare (RTMPose m, l, x a 384×288). §6, §19. |
| 3 dicembre 2026 | piede a due pezzi | Il piede a due pezzi (tavole AQ1 e AQ3): piede e dita con la cerniera sul metatarso; nell'appoggio metatarso e punta fermi a terra, quindi una correzione vale per tutto l'appoggio («lo metto qui in tutto l'appoggio?»); il giro «Un appoggio dopo l'altro» con il video ingrandito sul piede, la lente trascinando i punti del piede e, dal terzo appoggio, metatarso e punta proposti dalla forma imparata; nella scheda Punti il riquadro con gli appoggi e le lunghezze del piede. §6, §19. |
| 3 dicembre 2026 | ricostruiti dal ritmo | Braccia, gambe e piedi coperti ricostruiti dal ritmo della corsa (tavole AR2 e AR3, idea dell'utente): da soli dopo «Riconosci», dalle falcate vicine e dall'arto dell'altro lato mezza falcata dopo, raccordati ai punti visti; cerchi viola tratteggiati sul video, corsie degli arti sotto la linea del tempo, il grafico «Il ritmo» al posto dei grafici, «Rifai», «Togli questo tratto», «Togli tutto»; di quanto sbaglia, nascondendo apposta, e la colonna «dal ritmo» nella pagella. §6, §19. |
| 3 dicembre 2026 | picchi corretti dal ritmo | Dopo una prova dell'utente: anche i punti che la rete dà con un voto alto ma fuori dal ritmo (picchi brevi dell'angolo o della lunghezza di un pezzo dell'arto) si correggono da soli, assegnati al punto giusto; segno bianco nelle corsie e cerchietto bianco nel grafico del ritmo; il calcolo del ritmo è dieci volte più veloce. §6. |
| 3 dicembre 2026 | forma del piede da sola | Dopo una prova dell'utente (dita piegate sotto il metatarso): con due appoggi corretti, in ogni fotogramma il metatarso va dove lo vuole la forma del piede e la punta della rete resta solo se torna (non più di 10° in giù, non più di 50° in su, lunga come le dita), altrimenti si rimette dentro i limiti; negli appoggi non fatti metatarso e punta fermi a terra; si rifà da solo quando la forma cambia, dopo «Riconosci» e con «Rifai». §6, §19. |
| 3 dicembre 2026 | riga «Rete» | Nel riquadro «Riconosci i punti del corpo» la riga **Rete** (tavola AS1): la tendina con le quattro reti, se sono in uso, sul PC o da scaricare, quanto ci mettono a fotogramma e per il tratto scelto, e l'errore sui piedi della pagella; la rete si sceglie lì, oltre che con «Usa questa rete». §6. |
| 10 dicembre 2026 | scheletro che si adatta al video | Al posto della ricostruzione dal ritmo, dei picchi e della forma del piede (dopo una prova dell'utente: non funzionavano), lo scheletro a pezzi rigidi con le lunghezze della ripresa, adattato a tutta la ripresa: segue i punti sicuri della rete, ignora quelli con il voto basso e quelli assurdi, passa per i tuoi; dove un arto è coperto va dal prima al dopo; dita entro i limiti e ferme negli appoggi. Si rifà da solo, in un altro thread, dopo «Riconosci» e dopo ogni correzione; misure, angoli e modello lo usano. «Sul video»: scheletro, rete, tutti e due (tavola AT1); riquadro «Scheletro»; corsie degli arti dedotti e lontani (AT3); colonna «scheletro» nella pagella. Tolti il grafico «Il ritmo», «Togli tutto» e la casella «mostra lo scheletro». Le sessioni di prima tornano ai punti della rete. §6, §19. |
| 12 dicembre 2026 | licenza e Windows | Tekna Lab ha una licenza: GNU GPL versione 3 o successive (il motore del modello Apache 2.0), con il file `LICENSE` e la sezione «Licenza» del README. Prime prove su Windows, sulle macchine di GitHub: i messaggi del motore dei muscoli non arrivano più con le lettere accentate rovinate né con un «a capo» in coda. §19. |
| 13 dicembre 2026 | prima della beta | **Scheletro**: la copia per l'annulla toglieva dalla sessione la voce dello scheletro, che risultava «da rifare» e si ricalcolava di continuo, anche alla riapertura: corretto. **Appoggi**: gli eventi segnati non si perdevano, ma un contatto senza il suo stacco spariva dalla linea del tempo con gli appoggi accesi; ora il segno resta e l'elenco dice quale manca. **Punti della scena**: i riferimenti dei piani si spengono con le linee guida (tasto 7), non con i punti del corpo. **Windows e file**: registro degli errori con una finestra che lo dice, salvataggi che riprovano e avvisano, sessione che ritrova il video nella sua cartella, video preso dal telefono con il cavo, CSV che si aprono bene in Excel, finestre che entrano negli schermi piccoli, Ctrl+Q per uscire. §2, §3, §4, §10, §16, §17. |
| 13 dicembre 2026 | cosa si vede e quando | La linea del tempo ha la colonna dei nomi e «Cosa vedere ▾», che sceglie le sue righe (tavola AU1). Ogni cosa sul video ha la sua riga, non più solo le misure: centro di massa, il suo asse, frecce, forza sul piede, disegni. Regola nuova «intorno a»: a un evento, ogni volta che torna, o a un fotogramma, da quanti fotogrammi prima e per quanti, anche trascinando i bordi della barra. «Nell'appoggio» anche per le cose senza lato: appoggi di tutti e due i piedi. «Lo stesso per tutte le misure». L'asse del baricentro si accende e si spegne da solo, anche senza il punto, pure dal menu «Sul video». §3, §7, §8, §10. |
| 13 dicembre 2026 | video rallentato a piacere | «Esporta il video» ha la riga «Velocità», dal 2 al 100% (tavola AV1): dice quanto durerà il video e da che velocità si vedono tutti i fotogrammi ripresi. Nel montaggio ogni pezzo prende la velocità che si vuole, o la durata che deve avere, «A tutti i pezzi» la ripete, e la corsia «nel video» fa vedere come verrà il video finito (tavola AV2). §16. |
| 13 dicembre 2026 | salvare e caricare la scena | In cima al passo Scena una riga dice da dove viene la scena e ha «Carica ▾» e «Salva…» (tavole AW1 e AW2). La scena si prende dalla libreria o **da un altro lavoro già fatto**, tutta o solo la camera, la pista o gli oggetti; salvando, si può aggiornare la scena da cui la prova viene. Provato solo su scene inventate. §9. |
| 13 dicembre 2026 | italiano e inglese | Tekna Lab parla anche inglese: menu, pulsanti, messaggi, misure, eventi, linea del tempo, finestre. Cambia solo quello che si legge: calcoli e file di sessione restano gli stessi, i nomi scritti dal coach non si traducono, i CSV e il manuale restano in italiano. Guida breve in inglese, `tekna-lab-quick-guide.md`. §2. |
| 13 dicembre 2026 | correzioni trovate traducendo | La finestra grande «Muscoli e angoli» si chiudeva con un errore da quando il modello ha anche spalla e gomito (26 novembre): mancavano i loro due colori. Nella finestra del cronometro l'ultima riga della nota non si leggeva. La prima pagina entra in larghezza in uno schermo da 1366 punti. §2, §8, §11. |
| 13 dicembre 2026 | impostazioni con la virgola | Nei grafici la finestra da 0,1 s si ricorda anche riaprendo il programma: prima tornava a 1 s. |
| 13 dicembre 2026 | versione, informazioni, lingua e logo | Il programma ha un numero di versione, **0.1 beta 1**: si legge nel titolo, in fondo alla prima pagina e in «Informazioni». La riga in fondo alla prima pagina resta ferma e ha anche la guida e la lingua, che lì cambia subito (tavola AX2); con un lavoro aperto si passa dal menu ≡. Finestra «Informazioni» (tavola AX1) con «Copia i dettagli», la cartella degli errori, la licenza, le parti fatte da altri, il codice. La guida si legge dentro il programma, con indice e ricerca (F1). Logo nuovo: dentro il programma la scritta Lab, nell'icona TEKNA sopra Lab (solo Lab nelle misure fino a 24 punti, dove TEKNA non si legge). §2, §3, §17. |
| 13 dicembre 2026 | barra alta sui portatili | Su uno schermo da portatile (1366 punti) i nomi dei passi e dei comandi si tagliavano. Adesso, quando la finestra è stretta, «Scena a parte» e «Salva» diventano icone e il nome della sessione si accorcia, mentre i passi si leggono sempre per intero; sugli schermi larghi non cambia niente. §3. |
| 13 dicembre 2026 | installatori | La ricetta per costruire gli installatori, per Windows e per Linux: dentro c'è tutto, anche OpenSim con il motore dei muscoli, che nel programma installato è un secondo eseguibile. §2 «Installare». |
| 13 dicembre 2026 | dati d'uso spenti | ONNX Runtime, la libreria della rete dei punti del corpo, mandava di suo a Microsoft dei dati d'uso con un identificativo del computer: adesso è spento. §1. |
| 13 dicembre 2026 | logo | La scritta Lab ha un disegno nuovo: la b è un'asta con un cerchio. Cambia dentro il programma e nell'icona, con le stesse regole: TEKNA sopra Lab, solo Lab nelle misure fino a 24 punti. §3. |
| 15 dicembre 2026 | logo | Ritocco della scritta Lab: la L è quadrata, con l'asta alta quanto è lungo il piede, e il cerchio della b poggia sulla base come le altre lettere. Cambia dentro il programma e nell'icona. §3. |
| 15 dicembre 2026 | riquadro dei numeri | Su un portatile con le scritte di Windows al 150% il video è piccolo e il riquadro dei numeri, fisso in basso a sinistra, copriva l'atleta. Adesso di partenza va da solo nell'angolo del video dove l'atleta non c'è, è un decimo più piccolo e i nomi sono corti («ginocchio dx», «tibia-piede dx»). Il menu «Riquadro dei numeri» lo fissa ancora in un angolo o lo spegne. §8. |
| 15 dicembre 2026 | nomi dei punti | Con il video rimpicciolito (per esempio con le scritte di Windows al 150%) i nomi dei punti scritti sul video si rimpiccioliscono con lui, fino a due terzi: prima restavano grandi e coprivano l'atleta. §6. |
| 15 dicembre 2026 | assi x, y, z | Una terna sola, come l'ISB: x in avanti, y in alto, z di traverso verso la destra dell'atleta. Il terreno ha x e z (prima x e y): lo dicono le colonne, i suggerimenti e l'aiuto della calibrazione; i campi della pianta e di «Prepara la ripresa» hanno accanto la loro lettera. Se le z del terreno sono misurate dall'altra parte, il programma lo dice. I file delle sessioni e delle scene non cambiano. §9. |
| 15 dicembre 2026 | logo v5 | La scritta Lab è alta come Dok e ha le sue stesse aste: L, triangolo e cerchio sono un po' più grandi (linee guida dei loghi v2). Cambia dentro il programma e nell'icona, che è un quadrato nero con TEKNA sopra Lab da 64 px in su e solo Lab sotto (prima la soglia era 24 punti): così anche la voce di menu di Linux e l'icona di Windows. §3. |
| 18 dicembre 2026 | riferimenti con il clic destro | Nel passo Scena un clic destro sul video apre accanto la scheda «Riferimento qui»: il piano, il riferimento (uno scritto e non ancora messo, o uno nuovo), le misure, di controllo e «Metti qui». Ha una lente con il video ingrandito quattro volte; un clic nella lente o Alt e le frecce affinano il punto. Su un riferimento già messo la scheda mostra le sue misure, con «Salva» e «Togli». Trascinare con il tasto destro sposta ancora il video. §9, §17. |
| 18 dicembre 2026 | layout a 1280 × 720 | Su un portatile con le scritte di Windows al 150% (1280 × 720 punti) la prima pagina scorreva e il pannello di destra lasciava al video poco spazio. Adesso nella pagina «Che analisi fai?» i gruppi corti stanno accanto a quello prima, la colonna di destra è più stretta e il pulsante si chiama «Apri Tekna-Cam Lab…»: tutto entra senza scorrere. Su uno schermo piccolo il pannello di destra parte a 400 punti in ogni passo, e il video va dal 63 all'81%; tutte le schede ci stanno. Le righe dei riferimenti sono più corte: «Metti», «Sposta» e «+ Metti» (prima «Metti sul video», «Metti di nuovo» e «+ Metti sul video»). Con la scheda Muscoli il pannello non si allarga più. Sugli schermi grandi non cambia niente. §3, §9. |
| 18 dicembre 2026 | 0.1 beta 2 | La seconda versione di prova. Rispetto alla 0.1 beta 1 (13 dicembre) ha: il logo v5, gli assi x, y, z come l'ISB (il terreno è x, z), il riquadro dei numeri nell'angolo dove l'atleta non c'è, i nomi dei punti che si rimpiccioliscono con il video, i riferimenti con il clic destro e la lente, la prima pagina e il pannello di destra fatti per un portatile con le scritte di Windows al 150% (le righe sopra, dal 15 dicembre). Le sessioni della beta 1 si aprono come prima. §3. |
