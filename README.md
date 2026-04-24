# SDN Static Routing with Ryu & Mininet

> **Course project** demonstrating Software-Defined Networking (SDN) concepts using a Ryu controller and a Mininet-emulated 3-switch linear topology.

---

## Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [Prerequisites & Installation](#prerequisites--installation)
3. [Project Structure](#project-structure)
4. [Running the Project](#running-the-project)
5. [Validation](#validation)
6. [Scenarios Explained](#scenarios-explained)
7. [Troubleshooting](#troubleshooting)
8. [GitHub Upload](#github-upload)

---

## Architecture Overview

```
 h1 (10.0.0.1)
   |
  [s1]──────[s2]──────[s3]
                         |
                    h2 (10.0.0.2)
```

| Component | Role |
|-----------|------|
| **Mininet** | Emulates virtual hosts, switches, and links |
| **Open vSwitch (OVS)** | Software OpenFlow switch inside Mininet |
| **Ryu Controller** | Installs static flow rules via OpenFlow 1.3 |

### Port Mapping

| Switch | Port 1 | Port 2 |
|--------|--------|--------|
| s1 (DPID=1) | h1 | s2 |
| s2 (DPID=2) | s1 | s3 |
| s3 (DPID=3) | s2 | h2 |

---

## Prerequisites & Installation

Run on **Ubuntu 20.04 / 22.04** (bare-metal or VM):

```bash
# 1. Update packages
sudo apt update && sudo apt upgrade -y

# 2. Install Mininet
sudo apt install mininet -y

# 3. Install Open vSwitch
sudo apt install openvswitch-switch -y

# 4. Install Python pip
sudo apt install python3-pip -y

# 5. Install Ryu SDN framework
pip3 install ryu

# 6. (Optional) Install Wireshark for packet capture
sudo apt install wireshark -y

# 7. Verify installations
mn --version
ryu-manager --version
ovs-vsctl --version
```

---

## Project Structure

```
SDN-Static-Routing/
├── static_topo.py               # Mininet topology (3-switch linear)
├── static_routing_controller.py # Ryu controller (static flows + ARP proxy)
├── validate.py                  # Flow-table & connection validation helper
├── README.md                    # This file
└── screenshots/                 # Ping, iperf, flow-table screenshots
```

---

## Running the Project

### Terminal 1 – Start the Ryu Controller

```bash
cd SDN-Static-Routing

ryu-manager static_routing_controller.py \
    --ofp-tcp-listen-port 6633 \
    --verbose
```

You should see:
```
...
Switch s1 connected  (DPID=0000000000000001)
Switch s2 connected  (DPID=0000000000000002)
Switch s3 connected  (DPID=0000000000000003)
Installing static flows ...
[Scenario A] Flows installed: s1→s2→s3→h2
[Scenario B] Flows installed: s3→s2→s1→h1
✔  Static routing fully configured.
```

### Terminal 2 – Start Mininet

```bash
sudo mn \
    --custom static_topo.py \
    --topo staticroutetopo \
    --controller remote,ip=127.0.0.1,port=6633 \
    --switch ovsk,protocols=OpenFlow13
```

---

## Validation

### Ping Test (Scenario A & B combined)

```
mininet> h1 ping -c 5 h2
mininet> h2 ping -c 5 h1
```

Expected output: 0% packet loss.

### iperf Throughput Test

```
mininet> iperf h1 h2
```

Expected: non-zero Mbps bandwidth between h1 and h2.

### Flow Table Dump

```bash
# In a separate terminal while Mininet is running
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
sudo ovs-ofctl -O OpenFlow13 dump-flows s2
sudo ovs-ofctl -O OpenFlow13 dump-flows s3
```

You should see two entries per switch (priority=10) plus one table-miss (priority=0).

### Wireshark Capture

```bash
# Capture on s1's interface toward h1
sudo wireshark &
# Select interface: s1-eth1
```

---

## Scenarios Explained

### Scenario A – h1 → h2

| Step | Switch | Action |
|------|--------|--------|
| 1 | s1 | Packet arrives on port1 (h1). dst=H2_MAC → output port2 (s2) |
| 2 | s2 | Packet arrives on port1 (s1). dst=H2_MAC → output port2 (s3) |
| 3 | s3 | Packet arrives on port1 (s2). dst=H2_MAC → output port2 (h2) |

### Scenario B – h2 → h1

| Step | Switch | Action |
|------|--------|--------|
| 1 | s3 | Packet arrives on port2 (h2). dst=H1_MAC → output port1 (s2) |
| 2 | s2 | Packet arrives on port2 (s3). dst=H1_MAC → output port1 (s1) |
| 3 | s1 | Packet arrives on port2 (s2). dst=H1_MAC → output port1 (h1) |

### ARP Handling

The controller acts as an **ARP proxy** – it intercepts ARP broadcasts (which don't match the static unicast rules) and generates synthetic ARP replies on behalf of h1/h2. This ensures ping bootstraps correctly without flooding.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `ryu-manager: command not found` | Add `~/.local/bin` to PATH: `export PATH=$PATH:~/.local/bin` |
| Ping fails (100% loss) | Ensure controller is running **before** Mininet; check `ovs-ofctl dump-flows` |
| `Connection refused` on port 6633 | Make sure `--ofp-tcp-listen-port 6633` is passed to ryu-manager |
| OVS shows no controller | Run `sudo ovs-vsctl set-controller s1 tcp:127.0.0.1:6633` manually |
| Mininet leftover state | Clean up with `sudo mn -c` before re-running |

---

## GitHub Upload

```bash
cd SDN-Static-Routing

git init
git add .
git commit -m "feat: SDN static routing with Ryu controller and Mininet"

# Create repo on GitHub first, then:
git remote add origin https://github.com/<your-username>/SDN-Static-Routing.git
git branch -M main
git push -u origin main
```

---

## References

- [Ryu Documentation](https://ryu.readthedocs.io/)
- [Mininet Walkthrough](http://mininet.org/walkthrough/)
- [OpenFlow 1.3 Specification](https://opennetworking.org/wp-content/uploads/2014/10/openflow-spec-v1.3.0.pdf)
- [Open vSwitch Project](https://www.openvswitch.org/)
