#!/usr/bin/env bash
# Crea (o con --rimuovi toglie) la voce di menu di Tekna Lab per l'utente corrente:
# lanciatore .desktop con l'icona, e "Apri con" per i video nel gestore dei file.
# Il file si chiama ancora tekna-videoanalisi.desktop: così la voce già installata si aggiorna.
# I percorsi dipendono da dove sta il progetto: per questo il .desktop si genera qui, non si versiona.
set -eu
CARTELLA="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
DATI="${XDG_DATA_HOME:-$HOME/.local/share}"
NOME="tekna-videoanalisi"
DESKTOP="$DATI/applications/$NOME.desktop"
ICONA="$DATI/icons/hicolor/scalable/apps/$NOME.svg"
RISORSE="$CARTELLA/pacchetti/app/src/tva_app/risorse"
# Sotto i 64 px TEKNA non si legge: lì l'icona è solo Lab.
PICCOLE="16x16 22x22 24x24 32x32 48x48"

aggiorna_cache() {
    command -v update-desktop-database >/dev/null && update-desktop-database "$DATI/applications" || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$DATI/icons/hicolor" || true
}

if [ "${1:-}" = "--rimuovi" ]; then
    rm -f "$DESKTOP" "$ICONA"
    for misura in $PICCOLE; do rm -f "$DATI/icons/hicolor/$misura/apps/$NOME.svg"; done
    aggiorna_cache
    echo "Voce di menu tolta."
    exit 0
fi

chmod +x "$CARTELLA/strumenti/tekna-videoanalisi"
mkdir -p "$(dirname "$DESKTOP")" "$(dirname "$ICONA")"
cp "$RISORSE/$NOME.svg" "$ICONA"
for misura in $PICCOLE; do
    mkdir -p "$DATI/icons/hicolor/$misura/apps"
    cp "$RISORSE/$NOME-piccola.svg" "$DATI/icons/hicolor/$misura/apps/$NOME.svg"
done
cat > "$DESKTOP" <<FINE
[Desktop Entry]
Type=Application
Version=1.0
Name=Tekna Lab
GenericName=Analisi di video e sensori
Comment=Analisi 2D dello sprint da video e sensori
Exec="$CARTELLA/strumenti/tekna-videoanalisi" %f
Icon=$NOME
Terminal=false
Categories=AudioVideo;Video;
MimeType=video/mp4;video/quicktime;video/x-matroska;video/x-msvideo;
Keywords=sprint;video;analisi;atletica;biomeccanica;
StartupNotify=true
StartupWMClass=Tekna Lab
FINE
chmod +x "$DESKTOP"
if command -v desktop-file-validate >/dev/null; then
    desktop-file-validate "$DESKTOP"
fi
aggiorna_cache
echo "Voce di menu creata: $DESKTOP"
echo "Log del programma: ${XDG_CACHE_HOME:-$HOME/.cache}/tva/tva.log"
