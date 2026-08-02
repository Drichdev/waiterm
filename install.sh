#!/usr/bin/env bash
#
# Installation de waiterm en une commande :
#
#   curl -fsSL https://raw.githubusercontent.com/<TON_USER>/<TON_REPO>/main/install.sh | bash
#
# ⚠️  Remplace REPO_URL ci-dessous par l'URL de ton dépôt avant publication.
#
set -euo pipefail

REPO_URL="https://github.com/<TON_USER>/<TON_REPO>.git"
INSTALL_DIR="${WAITERM_INSTALL_DIR:-$HOME/.waiterm}"

log()  { printf "\033[1;36m==>\033[0m %s\n" "$1"; }
warn() { printf "\033[1;33m!!\033[0m %s\n" "$1"; }
die()  { printf "\033[1;31mErreur:\033[0m %s\n" "$1" >&2; exit 1; }

command -v python3 >/dev/null 2>&1 || die "python3 est requis (https://www.python.org/downloads/)."
command -v git     >/dev/null 2>&1 || die "git est requis."

PY_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
log "python3 détecté : $PY_VERSION"

if [ -d "$INSTALL_DIR/.git" ]; then
    log "Installation existante détectée, mise à jour..."
    git -C "$INSTALL_DIR" pull --ff-only
else
    log "Clonage de waiterm dans $INSTALL_DIR"
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

cd "$INSTALL_DIR"

log "Création de l'environnement virtuel"
python3 -m venv venv
# shellcheck disable=SC1091
source venv/bin/activate

log "Installation des dépendances (peut prendre quelques minutes : torch, llama-cpp-python...)"
pip install --upgrade pip --quiet
pip install -e . --quiet

# --- Wrapper exécutable global -------------------------------------------------
BIN_DIR="/usr/local/bin"
if [ ! -w "$BIN_DIR" ] 2>/dev/null; then
    BIN_DIR="$HOME/.local/bin"
    mkdir -p "$BIN_DIR"
fi

WRAPPER="$BIN_DIR/waiterm-desktop"
cat > "$WRAPPER" << EOF
#!/usr/bin/env bash
source "$INSTALL_DIR/venv/bin/activate"
exec python -m waiterm.desktop "\$@"
EOF
chmod +x "$WRAPPER"

WRAPPER_TUI="$BIN_DIR/waiterm"
cat > "$WRAPPER_TUI" << EOF
#!/usr/bin/env bash
source "$INSTALL_DIR/venv/bin/activate"
exec python -m waiterm.app "\$@"
EOF
chmod +x "$WRAPPER_TUI"

log "Installation terminée."
echo ""
echo "  Application desktop (bulles de chat) : waiterm-desktop"
echo "  Terminal classique (TUI)             : waiterm"
echo ""

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        warn "$BIN_DIR n'est pas dans ton PATH."
        echo "  Ajoute cette ligne à ton ~/.zshrc ou ~/.bashrc :"
        echo "    export PATH=\"$BIN_DIR:\$PATH\""
        ;;
esac
