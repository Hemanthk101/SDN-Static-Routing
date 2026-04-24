#!/usr/bin/env python3
"""
Static Routing Topology - Mininet
===================================
Topology:
    h1 --- s1 --- s2 --- s3 --- h2

Hosts:
    h1: IP=10.0.0.1/24, MAC=00:00:00:00:00:01
    h2: IP=10.0.0.2/24, MAC=00:00:00:00:00:02

Switches:
    s1 (DPID=1): port1→h1,  port2→s2
    s2 (DPID=2): port1→s1,  port2→s3
    s3 (DPID=3): port1→s2,  port2→h2

Usage:
    sudo mn --custom static_topo.py --topo staticroutetopo \
            --controller remote,ip=127.0.0.1,port=6633 \
            --switch ovsk,protocols=OpenFlow13
"""

from mininet.topo import Topo
from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.cli import CLI
from mininet.log import setLogLevel


class StaticRouteTopo(Topo):
    """
    Linear 3-switch topology with two hosts.
    Port assignments (deterministic order):
        s1: port1 = h1,  port2 = s2
        s2: port1 = s1,  port2 = s3
        s3: port1 = s2,  port2 = h2
    """

    def build(self):
        # ── Switches ───────────────────────────────────────────────────────────
        s1 = self.addSwitch('s1', dpid='0000000000000001')
        s2 = self.addSwitch('s2', dpid='0000000000000002')
        s3 = self.addSwitch('s3', dpid='0000000000000003')

        # ── Hosts ──────────────────────────────────────────────────────────────
        h1 = self.addHost('h1', ip='10.0.0.1/24', mac='00:00:00:00:00:01')
        h2 = self.addHost('h2', ip='10.0.0.2/24', mac='00:00:00:00:00:02')

        # ── Link assignments (Deterministic port numbering) ────────────────────
        # s1: port1=h1, port2=s2
        self.addLink(h1, s1)
        self.addLink(s1, s2)

        # s2: port1=s1, port2=s3
        # (s2-port1 is already assigned by link above)
        self.addLink(s2, s3)

        # s3: port1=s2, port2=h2
        # (s3-port1 is already assigned by link above)
        self.addLink(h2, s3)


# Required by `mn --custom` flag
topos = {'staticroutetopo': lambda: StaticRouteTopo()}


# ── Stand-alone runner (optional) ─────────────────────────────────────────────
def run():
    """Start the topology with a remote Ryu controller."""
    setLogLevel('info')
    topo = StaticRouteTopo()
    net = Mininet(
        topo=topo,
        controller=RemoteController('c0', ip='127.0.0.1', port=6633),
        switch=OVSSwitch,
        autoSetMacs=False,
    )
    net.start()
    print("\n[INFO] Topology started. Type 'exit' to stop.\n")
    CLI(net)
    net.stop()


if __name__ == '__main__':
    run()
