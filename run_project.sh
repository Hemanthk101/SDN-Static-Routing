#!/bin/bash
# =============================================================================
# run_project.sh  –  SDN Static Routing (Ryu + Mininet)
# =============================================================================
# Usage (from Ubuntu / WSL):
#   cd /mnt/d/SDN-Static-Routing
#   bash run_project.sh
#
# Requirements already installed:
#   sudo apt install -y mininet openvswitch-switch python3-pip
#   pip3 install ryu
# =============================================================================

set -e   # exit on first error

# ── Configuration ─────────────────────────────────────────────────────────────
SUDO_PASS="1234"
PROJECT_DIR="/mnt/d/SDN-Static-Routing"
RYU_PORT=6633
CONTROLLER_IP="127.0.0.1"

# Make sure ryu-manager is on PATH (installed via pip3 --user)
export PATH="$PATH:$HOME/.local/bin"

# ── Helper: run sudo without interactive password prompt ──────────────────────
sudorun() {
    echo "$SUDO_PASS" | sudo -S "$@"
}

# ── 0) Move to project directory ──────────────────────────────────────────────
cd "$PROJECT_DIR"
echo ""
echo "============================================================"
echo "  SDN Static Routing – Project Runner"
echo "  Dir : $PROJECT_DIR"
echo "  Date: $(date)"
echo "============================================================"

# ── 1) Clean any stale Mininet / OVS state ────────────────────────────────────
echo ""
echo "[1/5] Cleaning up old Mininet state..."
sudorun mn -c > /dev/null 2>&1 || true
echo "      Done."

# ── 2) Start the Ryu controller in the background ─────────────────────────────
echo ""
echo "[2/5] Starting Ryu controller (port $RYU_PORT)..."
rm -f ryu.log
ryu-manager static_routing_controller.py \
    --ofp-tcp-listen-port "$RYU_PORT" \
    --verbose \
    > ryu.log 2>&1 &
RYU_PID=$!
echo "      PID=$RYU_PID  |  Waiting 6 s for controller to come up..."
sleep 6

# Verify the controller actually started
if ! kill -0 "$RYU_PID" 2>/dev/null; then
    echo ""
    echo "[ERROR] Ryu controller failed to start. Tail of ryu.log:"
    tail -20 ryu.log
    exit 1
fi
echo "      Ryu controller is running."

# ── 3) Build a temporary Mininet runner script ────────────────────────────────
echo ""
echo "[3/5] Generating Mininet runner (run_mn.py)..."
cat > run_mn.py << 'PYEOF'
#!/usr/bin/env python3
"""
Temporary Mininet runner used by run_project.sh.
Starts the topology, runs connectivity tests, dumps flows, then stops.
"""
import os
import sys
import time

sys.path.insert(0, '/mnt/d/SDN-Static-Routing')

from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.log import setLogLevel
from static_topo import StaticRouteTopo

setLogLevel('warning')  # keep output clean; change to 'info' for debug

CONTROLLER_IP = '127.0.0.1'
CONTROLLER_PORT = 6633

topo = StaticRouteTopo()
net  = Mininet(
    topo=topo,
    controller=RemoteController('c0', ip=CONTROLLER_IP, port=CONTROLLER_PORT),
    switch=OVSSwitch,
    autoSetMacs=False,
)

print("\n[Mininet] Starting network...")
net.start()

# Give switches a moment to connect and receive static flows
print("[Mininet] Waiting 4 s for static flows to be installed...")
time.sleep(4)

# ── Ping tests ────────────────────────────────────────────────────────────────
print("\n" + "="*60)
print("  PING TEST: h1 → h2 (5 packets)")
print("="*60)
h1 = net.get('h1')
h2 = net.get('h2')
result = h1.cmd('ping -c 5 10.0.0.2')
print(result)

print("="*60)
print("  PING TEST: h2 → h1 (5 packets)")
print("="*60)
result = h2.cmd('ping -c 5 10.0.0.1')
print(result)

# ── iperf throughput test ─────────────────────────────────────────────────────
print("="*60)
print("  IPERF TEST: h1 ↔ h2")
print("="*60)
h2.cmd('iperf -s &')
time.sleep(1)
result = h1.cmd('iperf -c 10.0.0.2 -t 5')
print(result)
h2.cmd('kill %iperf 2>/dev/null; true')

# ── Flow table dump ───────────────────────────────────────────────────────────
print("\n" + "="*60)
print("  FLOW TABLE DUMP")
print("="*60)
for sw in ['s1', 's2', 's3']:
    print(f"\n--- {sw} ---")
    os.system(f"ovs-ofctl -O OpenFlow13 dump-flows {sw}")

# ── Cleanup ───────────────────────────────────────────────────────────────────
print("\n[Mininet] Stopping network...")
net.stop()
PYEOF

echo "      run_mn.py created."

# ── 4) Run the Mininet script as root ─────────────────────────────────────────
echo ""
echo "[4/5] Running Mininet (requires sudo)..."
echo ""
sudorun python3 run_mn.py

# ── 5) Teardown ───────────────────────────────────────────────────────────────
echo ""
echo "[5/5] Stopping Ryu controller and cleaning up..."
kill "$RYU_PID" 2>/dev/null || true
wait "$RYU_PID" 2>/dev/null || true
sudorun mn -c > /dev/null 2>&1 || true
rm -f run_mn.py
echo ""
echo "============================================================"
echo "  Done! Check ryu.log for detailed controller output."
echo "============================================================"
echo ""
