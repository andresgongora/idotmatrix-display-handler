#!/usr/bin/env bash
#
# Capture multi-GIF rotation scenario on Android device with iDotMatrix app.
# Prerequisites: USB debugging + file transfer enabled. HCI snoop logging enabled.
#
# Usage: ./capture_multi_gif_scenario.sh [output_dir]
#

set -e

OUTPUT_DIR="${1:-.}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
CAPTURE_FILE="$OUTPUT_DIR/multi_gif_capture_$TIMESTAMP.log"

echo "=== Multi-GIF Capture Scenario ==="
echo "Output: $CAPTURE_FILE"
echo ""
echo "Steps to perform on your Android device:"
echo "1. Open iDotMatrix app"
echo "2. Select first test GIF (e.g., doomguy_walk or similar)"
echo "3. Tap 'Send to Device' / 'Save' (wait for completion)"
echo "4. WITHOUT disconnecting, select second test GIF"
echo "5. Tap 'Send to Device' / 'Save' (wait for completion)"
echo "6. (Optional) repeat step 4-5 for third GIF"
echo "7. Close app, power-cycle LED display"
echo "8. Verify all GIFs visible or rotating on device"
echo ""
echo "Press ENTER when ready to start recording..."
read -r

echo "Recording started. Perform the steps above. Press ENTER when done..."
read -r

echo ""
echo "Pulling HCI snoop log from device..."
nix-shell -p android-tools --run "adb pull /data/misc/bluetooth/logs/$(adb shell ls -t /data/misc/bluetooth/logs/ 2>/dev/null | head -1 | tr -d '\r') '$CAPTURE_FILE' 2>/dev/null" || {
    # Fallback: try alternate path
    nix-shell -p android-tools --run "adb shell find /data -name '*snoop*' -o -name '*hci*.log' 2>/dev/null | head -1 | xargs -I {} adb pull {} '$CAPTURE_FILE'" || {
        echo "ERROR: Could not find or pull HCI snoop log. Check if logging is enabled:"
        echo "  adb shell settings get secure bluetooth_hci_log"
        echo ""
        echo "If not enabled, run:"
        echo "  nix-shell -p android-tools --run 'adb shell settings put secure bluetooth_hci_log 1'"
        exit 1
    }
}

echo "✓ Capture saved: $CAPTURE_FILE"
echo ""
echo "File info:"
file "$CAPTURE_FILE" || true
ls -lh "$CAPTURE_FILE"
echo ""
echo "Next: parse with analyze_capture_saves.py"
