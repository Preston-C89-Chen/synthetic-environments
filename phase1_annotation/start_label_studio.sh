#!/bin/bash
# Start Label Studio for annotation
# First run will prompt for account creation at http://localhost:8080

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.ls_venv"

if [ ! -f "$VENV_DIR/bin/label-studio" ]; then
    echo "Label Studio not found. Installing..."
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install label-studio
fi

export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$SCRIPT_DIR/data"

echo "Starting Label Studio..."
echo "  Tiles directory: $SCRIPT_DIR/data/tiles/annotate/"
echo "  Open: http://localhost:8080"
echo ""
echo "After creating account, run:"
echo "  cd scripts && python setup_label_studio.py --token YOUR_TOKEN"

"$VENV_DIR/bin/label-studio" start --port 8080
