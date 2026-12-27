# fs-dev USB & Webcam Passthrough (udev + Dynamic Compose Override)

To give `cyber-lab-web` reliable access to USB boards (ESP32, Teensy, Flipper Zero, nRF52 DFU) and the overhead 4K webcam on **fs-dev**:

## 1. Install udev rules (one-time on fs-dev)

```bash
sudo cp ~/cyber-lab/docker/udev/99-cyber-lab.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG dialout,video "$USER"
```

## 2. Regenerate compose device override

Whenever you attach new USB boards or cameras on `fs-dev`, run:

```bash
./scripts/generate-fs-dev-override.sh
docker compose -f docker/cyber-lab-compose.yml -f docker/cyber-lab-fs-dev.override.yml up -d
```

`scripts/deploy-cyber-lab-to-fs-dev.sh` runs `generate-fs-dev-override.sh` automatically during deploy so all currently connected USB serial ports and webcams are mapped into the container.
