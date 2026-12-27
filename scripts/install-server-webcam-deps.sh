#!/bin/bash
# Run on the server (e.g. ssh andrew@192.168.4.100) to install webcam dependencies.
# Usage: bash install-server-webcam-deps.sh

set -e

echo "=== 1. Add user to video group (so the app can open /dev/video0) ==="
sudo usermod -aG video "$USER"
echo "Done. You must log out and back in (or run: newgrp video) for this to take effect."

echo ""
echo "=== 2. Install Python pip if missing ==="
if ! python3 -m pip --version &>/dev/null; then
  # Try apt without full update (avoids broken third-party repos)
  if sudo apt-get install -y python3-pip 2>/dev/null; then
    echo "Installed pip via apt."
  else
    echo "Installing pip via get-pip.py (no apt)..."
    curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
    python3 /tmp/get-pip.py --user
    rm -f /tmp/get-pip.py
  fi
fi

echo ""
echo "=== 3. Install OpenCV in a venv (avoids Ubuntu PEP 668 restriction) ==="
VENV_DIR=~/.local/venv-opencv
if [[ ! -d "$VENV_DIR" ]]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/pip" install -q 'opencv-python-headless>=4.8'
echo "OpenCV installed in $VENV_DIR"

echo ""
echo "=== 4. Quick check (use newgrp video first if you just added yourself to video) ==="
# Use venv python; camera check needs video group (log out/in or newgrp video)
"$VENV_DIR/bin/python3" -c "
import cv2
c = cv2.VideoCapture(0)
print('OpenCV:', cv2.__version__, '| Camera 0 open:', c.isOpened())
c.release()
"

echo ""
echo "All set. Log out and back in (or run: newgrp video) so the video group is in effect."
echo "If the inventory app runs in Docker, add device passthrough (e.g. devices: - /dev/video0:/dev/video0); the container already has OpenCV."
