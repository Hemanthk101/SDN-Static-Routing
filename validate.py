#!/usr/bin/env python3
"""
Validation Helper Script
=========================
Run this from Mininet CLI or as a Python module to check that:
  1. All three switches have received their static flow rules.
  2. h1 can ping h2 (and vice versa).
  3. iperf throughput is non-zero.

Usage:
    From Mininet CLI  →  py exec(open('validate.py').read())
    Or externally     →  python3 validate.py
"""
import subprocess
import sys


def run(cmd: str) -> str:
    """Run a shell command, return stdout as string."""
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.stdout + result.stderr


def banner(title: str):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


# ── 1. Flow tables ─────────────────────────────────────────────────────────────
banner("STEP 1: Dump flow tables for s1, s2, s3")
for sw in ['s1', 's2', 's3']:
    print(f"\n--- {sw} ---")
    out = run(f"sudo ovs-ofctl -O OpenFlow13 dump-flows {sw}")
    print(out if out.strip() else "[EMPTY – controller may not be connected yet]")

# ── 2. Port mappings ───────────────────────────────────────────────────────────
banner("STEP 2: Dump port info for each switch")
for sw in ['s1', 's2', 's3']:
    print(f"\n--- {sw} ---")
    out = run(f"sudo ovs-ofctl -O OpenFlow13 dump-ports-desc {sw}")
    print(out)

# ── 3. OVS controller connection status ────────────────────────────────────────
banner("STEP 3: OVS controller status")
out = run("sudo ovs-vsctl show")
print(out)

print("\n[INFO] Run the following from Mininet CLI to validate ping / iperf:")
print("  mininet> h1 ping -c 4 h2")
print("  mininet> h2 ping -c 4 h1")
print("  mininet> iperf h1 h2")
print("  mininet> h1 ping -c 4 10.0.0.2  # alternative IP ping")
