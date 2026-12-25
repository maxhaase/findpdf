#!/usr/bin/env bash
# install.sh — Install findpdf on Fedora, Debian, Ubuntu, openSUSE, Arch.
#
# Works two ways:
#   1) From a git clone:   ./install.sh
#   2) Standalone (piped): curl -fsSL https://raw.githubusercontent.com/maxhaase/findpdf/main/install.sh | bash
#
# In case (2) it installs git, clones the repo to ~/findpdf, then installs.
# It always: installs pdfgrep + python3-reportlab, puts findpdf on PATH,
# and integrates with GNOME Files (F4 shortcut).
#
set -euo pipefail

REPO_URL="https://github.com/maxhaase/findpdf.git"
CLONE_DIR="${HOME}/findpdf"

# ---------- figure out where we are ----------

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" ]] && [[ -f "${BASH_SOURCE[0]}" ]]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
elif [[ -f "./findpdf.py" ]]; then
    SCRIPT_DIR="$(pwd)"
fi

# ---------- package manager detection ----------

detect_pm() {
    for pm in dnf apt zypper pacman; do
        if command -v "$pm" >/dev/null 2>&1; then
            echo "$pm"
            return
        fi
    done
    echo "unknown"
}

PM="$(detect_pm)"
echo "==> Detected package manager: $PM"

if [[ "$PM" == "apt" ]]; then
    echo "    Refreshing apt package cache..."
    sudo apt update -qq
fi

pm_install() {
    local pkg="$1"
    case "$PM" in
        dnf)    sudo dnf install -y "$pkg" ;;
        apt)    sudo apt install -y "$pkg" ;;
        zypper) sudo zypper install -y "$pkg" ;;
        pacman) sudo pacman -S --noconfirm "$pkg" ;;
        *)      return 1 ;;
    esac
}

ensure_cmd() {
    local cmd="$1" pkg="$2"
    if command -v "$cmd" >/dev/null 2>&1; then
        return 0
    fi
    echo "    Installing $pkg..."
    pm_install "$pkg" || {
        echo "    WARNING: failed to install $pkg automatically." >&2
        return 1
    }
}

ensure_reportlab() {
    if python3 -c "import reportlab" 2>/dev/null; then
        return 0
    fi
    local pkg="python3-reportlab"
    [[ "$PM" == "pacman" ]] && pkg="python-reportlab"
    echo "    Installing $pkg..."
    pm_install "$pkg" || {
        echo "    WARNING: failed to install reportlab automatically." >&2
        return 1
    }
}

# ---------- ensure git (needed for bootstrap) ----------

echo "==> Ensuring git is installed..."
ensure_cmd git git

# ---------- bootstrap: clone repo if needed ----------

if [[ -z "$SCRIPT_DIR" ]] || [[ ! -f "$SCRIPT_DIR/findpdf.py" ]]; then
    echo "==> Bootstrapping (not running from a git clone)..."
    if [[ -d "$CLONE_DIR/.git" ]]; then
        echo "    Updating existing clone at $CLONE_DIR"
        git -C "$CLONE_DIR" pull --ff-only
    elif [[ -d "$CLONE_DIR" ]]; then
        echo "ERROR: $CLONE_DIR exists but is not a git repo." >&2
        echo "       Move it away or set CLONE_DIR, then retry." >&2
        exit 1
    else
        echo "    Cloning $REPO_URL → $CLONE_DIR"
        git clone "$REPO_URL" "$CLONE_DIR"
    fi
    SCRIPT_DIR="$CLONE_DIR"
    if [[ ! -f "$SCRIPT_DIR/findpdf.py" ]]; then
        echo "ERROR: findpdf.py still not found after cloning." >&2
        exit 1
    fi
fi

SRC="$SCRIPT_DIR/findpdf.py"

# ---------- runtime dependencies ----------

echo "==> Installing dependencies..."
ensure_cmd pdfgrep pdfgrep
ensure_reportlab

# ---------- main script ----------

echo "==> Installing findpdf..."
mkdir -p "${HOME}/.local/bin"
install -m 0755 "$SRC" "${HOME}/.local/bin/findpdf.py"
ln -sf "${HOME}/.local/bin/findpdf.py" "${HOME}/.local/bin/findpdf"

if [[ ":$PATH:" != *":${HOME}/.local/bin:"* ]]; then
    echo
    echo "NOTE: ${HOME}/.local/bin is not on your PATH."
    echo "      Add this line to your ~/.bashrc and re-open your shell:"
    echo
    echo '      export PATH="$HOME/.local/bin:$PATH"'
    echo
fi

# ---------- GNOME Files (Nautilus) integration ----------

echo "==> Integrating with GNOME Files..."
if command -v nautilus >/dev/null 2>&1; then
    SCRIPTS_DIR="${HOME}/.local/share/nautilus/scripts"
    ACCELS_FILE="${HOME}/.config/nautilus/scripts-accels"
    SCRIPT_NAME="findpdf"

    mkdir -p "$SCRIPTS_DIR" "$(dirname "$ACCELS_FILE")"
    install -m 0755 "$SRC" "${SCRIPTS_DIR}/${SCRIPT_NAME}"

    [[ -f "$ACCELS_FILE" ]] || touch "$ACCELS_FILE"

    if grep -qE '^F4[[:space:]]' "$ACCELS_FILE"; then
        existing="$(grep -E '^F4[[:space:]]' "$ACCELS_FILE" | head -1)"
        echo "    F4 already bound: $existing"
        echo "    Not overwriting. Edit ${ACCELS_FILE} to change."
    else
        echo "F4 ${SCRIPT_NAME}" >> "$ACCELS_FILE"
        echo "    Bound F4 to '${SCRIPT_NAME}'"
    fi

    nautilus -q 2>/dev/null || true
    echo "    Nautilus restarted."
    echo
    echo "    Shortcut: open GNOME Files, press F4, enter the phrase."
    echo "    Alternative: right-click → Scripts → ${SCRIPT_NAME}"
else
    echo "    Nautilus not found; skipping file-manager integration."
fi

# ---------- done ----------

echo
echo "Installed: ${HOME}/.local/bin/findpdf"
echo "Verify:    findpdf --check"
echo "Try:       findpdf \"Modelo 100\""

