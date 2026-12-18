# Novità di Tekna Lab · What's new in Tekna Lab

English below.

Tekna Lab misura dai video i gesti dell'atletica: si segnano i momenti e i punti del corpo, il programma dà tempi,
angoli, distanze e velocità. È libero e gratuito, per Windows e Linux, in italiano e in inglese. Il lavoro è cominciato
il 7 ottobre 2026 e va avanti a piccoli passi: qui ci sono le versioni che si possono scaricare, dalla più recente.
Ogni modifica, giorno per giorno, è nello Storico del manuale (`tekna-lab-manuale.md`).

È una versione di prova. Le verifiche di precisione sono state fatte su video e dati sintetici; quelle sulle riprese
reali sono in corso. Le prossime versioni nascono dalle osservazioni di chi la prova: se un numero non ti torna, fidati
dei tuoi occhi e scrivici dalla pagina Partecipa di k3iron.it.

## 0.1 beta 2 · 18 dicembre 2026

Cinque giorni dopo la prima. Si installa sopra la 0.1 beta 1 e apre le sessioni e le scene salvate con lei.

### Nuovo

- **Riferimenti con il clic destro.** Per passare dai pixel ai metri il programma usa i riferimenti: punti della scena
  di cui si conosce la posizione, per esempio i segni a 0, 1 e 2 m su una palina. Adesso, nel passo Scena, un clic
  destro sul segno nel video apre la scheda «Riferimento qui»: si sceglie il piano, si scrivono il nome e le misure, poi
  «Metti qui». Una lente mostra il video ingrandito quattro volte attorno al clic. Per centrare il segno: un clic nella
  lente porta lì il punto, Alt e una freccia lo spostano di un pixel del video alla volta. Su un riferimento già messo
  la stessa scheda mostra le sue misure: «Salva» le corregge, «Togli» lo toglie.

### Cambiato

- **Una sola terna di assi**, quella della International Society of Biomechanics (ISB): x in avanti, y in alto, z di
  traverso, verso la destra dell'atleta. Vale per il piano della corsa e per il terreno, che si descrive con x e z
  (nella beta 1 con x e y). Se le z sono state misurate dalla parte opposta, il programma lo dice. Le sessioni e le
  scene già salvate non cambiano.
- **Righe dei riferimenti più corte:** i pulsanti sono «Metti», «Sposta» e «+ Metti» (nella beta 1 «Metti sul video»,
  «Metti di nuovo» e «+ Metti sul video»).
- **Logo:** la scritta Lab è ridisegnata, dentro il programma e nell'icona. Nell'icona TEKNA sta sopra Lab da 64 px in
  su.

### Sui portatili

Su un portatile Full HD con le scritte di Windows al 150%, al programma restano 1280 × 720 punti. La beta 2 è fatta per
starci, e va bene anche con le scritte al 125%.

- La prima pagina, «Che analisi fai?», entra nello schermo senza scorrere. Il pulsante per le prove di Tekna-Cam Lab e
  di Tekna Dok si chiama «Apri Tekna-Cam Lab…».
- Il pannello di destra parte stretto, 400 punti, in tutti i passi e in tutte le schede, e il video si vede più grande.
  Il bordo fra video e pannello si trascina; F2 apre e chiude il pannello. Sugli schermi grandi il pannello resta largo
  come prima.
- Il riquadro con i numeri delle misure si mette da solo nell'angolo del video dove l'atleta non c'è, è un po' più
  piccolo e usa nomi corti («ginocchio dx»). Nella scheda Misure, «Riquadro dei numeri» lo fissa in un angolo o lo
  spegne.
- I nomi dei punti del corpo scritti sul video si rimpiccioliscono con il video, fino a due terzi, e non coprono più
  l'atleta.

## 0.1 beta 1 · 13 dicembre 2026

La prima versione di prova, dopo poco più di due mesi di lavoro.

- **Sei passi**, in alto nella finestra: Prova, Scena, Sincronizza, Segna, Analizza, Racconta. Ognuno si apre quando
  serve.
- **Tipi di analisi:** partenza dai blocchi, corsa libera o lanciata, ostacoli, lungo e triplo, analisi libera. Il tipo
  propone gli eventi da segnare e raccoglie le sue misure. Gli altri tipi (staffetta, alto, asta, lanci, bici, postura,
  modello 3D) si vedono già, spenti, con scritto «più avanti».
- **Dai pixel ai metri:** il piano della corsa e il terreno si calibrano con i riferimenti, anche con la correzione
  della prospettiva. Le scene si salvano e si riusano; «Prepara la ripresa» disegna la pista dall'alto e dice dove
  mettere la camera e le paline.
- **Punti del corpo:** a mano, o trovati in tutto il video da una rete già addestrata (RTMPose), con uno scheletro che
  si adatta. Tutto gira sul computer: il video non esce.
- **Misure:** eventi (contatti e stacchi), tempi, angoli, distanze e velocità, cronometri sul video, confronto fra due
  prove, forze e frecce. Più camere, sensori inerziali (IMU) e fotocellule, allineati nel tempo.
- **Muscoli:** il modello dell'atleta, scheletro e muscoli, calcolato con OpenSim, con la vista 3D.
- **Racconta:** immagini con i disegni, tabelle in CSV, video anche rallentato e montato in più pezzi.
- **Licenza:** GNU GPL versione 3 o successive.

---

Tekna Lab measures athletics movements from video: you mark the moments and the points of the body, the program gives
you times, angles, distances and speeds. It is free and open, for Windows and Linux, in English and Italian. The work
started on October 7, 2026 and moves forward in small steps: here are the versions you can download, newest first.
Every change, day by day, is in the History table of the manual (`tekna-lab-manuale.md`, in Italian).

This is a test version. Accuracy has been checked on synthetic videos and data; checks on real footage are under way.
The next versions grow out of what testers tell us: if a number looks wrong, trust your eyes and write to us from the
Get involved page on k3iron.it.

## 0.1 beta 2 · December 18, 2026

Five days after the first one. It installs over 0.1 beta 1 and opens the sessions and scenes saved with it.

### New

- **Reference points with a right click.** To turn pixels into meters the program uses reference points: points of
  the scene whose position you know, for example the marks at 0, 1 and 2 m on a pole. Now, in the Scene step,
  right-clicking the mark on the video opens the “Reference point here” card: choose the plane, enter the name and the
  measurements, then press “Place here”. A magnifier shows the video four times larger around the click. To center the
  mark, click in the magnifier to move the point there, or press Alt and an arrow key to move it one video pixel at a
  time. On a reference point already placed, the same card shows its measurements: “Save” corrects them, “Remove”
  removes the point.

### Changed

- **One set of axes**, the one of the International Society of Biomechanics (ISB): x forward, y up, z across, toward
  the athlete's right. It applies to the running plane and to the ground, which is described with x and z (x and y in
  beta 1). If the z values were measured from the opposite side, the program says so. Sessions and scenes already
  saved do not change.
- **Shorter reference rows:** the buttons are “Place”, “Move” and “+ Place” (in beta 1 “Place on video”, “Place again”
  and “+ Place on video”).
- **Logo:** the Lab wordmark is redrawn, inside the program and in the icon. In the icon, TEKNA sits above Lab from
  64 px up.

### On laptops

On a Full HD laptop with Windows text at 150%, the program is left with 1280 × 720 points. Beta 2 is made to fit, and
works at 125% too.

- The first page, “What kind of analysis are you doing?”, fits on the screen without scrolling. The button for
  Tekna-Cam Lab and Tekna Dok trials is called “Open Tekna-Cam Lab…”.
- The right-hand panel opens narrow, 400 points, in every step and every tab, and the video is larger. The border
  between video and panel can be dragged; F2 opens and closes the panel. On large screens the panel stays as wide as
  before.
- The box with the numbers of the measures moves by itself to the corner of the video where the athlete is not, is a
  little smaller and uses short names (“knee R”). In the Measures tab, “Numbers box” pins it to a corner or turns it
  off.
- The names of the body points written on the video shrink with the video, down to two thirds, and no longer cover the
  athlete.

## 0.1 beta 1 · December 13, 2026

The first test version, after a little more than two months of work.

- **Six steps**, at the top of the window: Trial, Scene, Sync, Mark, Analyze, Present. Each one opens when you need it.
- **Kinds of analysis:** block start, free or flying run, hurdles, long and triple jump, free analysis. The kind
  suggests the events to mark and gathers its measures. The other kinds (relay, high jump, pole vault, throws, bike
  fitting, posture, 3D model) are already visible, switched off, marked “coming later”.
- **From pixels to meters:** the running plane and the ground are calibrated with reference points, with perspective
  correction too. Scenes are saved and reused; “Prepare the shot” draws the track from above and tells you where to put
  the camera and the poles.
- **Body points:** by hand, or found in the whole video by a pre-trained network (RTMPose), with a skeleton that
  adapts. Everything runs on your computer: the video never leaves it.
- **Measures:** events (touchdowns and toe-offs), times, angles, distances and speeds, stopwatches on the video,
  comparison of two trials, forces and arrows. Several cameras, inertial sensors (IMUs) and timing gates, aligned in
  time.
- **Muscles:** the athlete model, skeleton and muscles, computed with OpenSim, with the 3D view.
- **Present:** images with the drawings, tables in CSV, video also in slow motion and edited in several clips.
- **License:** GNU GPL version 3 or later.
