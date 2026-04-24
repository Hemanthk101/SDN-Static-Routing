#!/usr/bin/env python3
"""
Static Routing Controller - Ryu SDN
=====================================
Installs deterministic (static) flow rules for the 3-switch linear topology:

    h1(10.0.0.1) ─── s1 ─── s2 ─── s3 ─── h2(10.0.0.2)

Port mapping assumed (matches static_topo.py link order):
    s1: port1→h1,  port2→s2
    s2: port1→s1,  port2→s3
    s3: port1→s2,  port2→h2

Two scenarios are supported:
    Scenario A (normal): h1→h2 via s1→s2→s3
    Scenario B (same path, already symmetric): h2→h1 via s3→s2→s1

Usage:
    ryu-manager static_routing_controller.py --ofp-tcp-listen-port 6633
"""

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import (CONFIG_DISPATCHER, MAIN_DISPATCHER,
                                     set_ev_cls)
from ryu.ofproto import ofproto_v1_3
from ryu.lib.packet import packet, ethernet, arp, ipv4, icmp, ether_types
import threading


# ── MAC / IP constants ─────────────────────────────────────────────────────────
H1_MAC = '00:00:00:00:00:01'
H2_MAC = '00:00:00:00:00:02'
H1_IP  = '10.0.0.1'
H2_IP  = '10.0.0.2'

# ── Port mapping ───────────────────────────────────────────────────────────────
#   s1: port1=h1,  port2=s2
#   s2: port1=s1,  port2=s3
#   s3: port1=s2,  port2=h2
PORT_MAP = {
    1: {'host': 1, 'uplink': 2},   # s1
    2: {'left':  1, 'right': 2},   # s2
    3: {'uplink': 1, 'host': 2},   # s3
}


class StaticRoutingController(app_manager.RyuApp):
    """
    Ryu application that implements static routing for the 3-switch topology.

    Flow installation strategy
    --------------------------
    • Priority-0  table-miss rule  → send to controller (handles ARP and
                                     any unknown frames).
    • Priority-10 unicast rules    → installed once all 3 switches have
                                     connected (static, permanent).
    """

    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    # ── Scenario names (for logging / viva) ───────────────────────────────────
    SCENARIO_A = "Scenario A: h1 → h2  (s1→s2→s3)"
    SCENARIO_B = "Scenario B: h2 → h1  (s3→s2→s1)"

    def __init__(self, *args, **kwargs):
        super(StaticRoutingController, self).__init__(*args, **kwargs)
        self.datapaths: dict = {}           # dpid → datapath object
        self._install_lock = threading.Lock()
        self._flows_installed = False

    # ──────────────────────────────────────────────────────────────────────────
    # Helper: add_flow
    # ──────────────────────────────────────────────────────────────────────────
    def add_flow(self, datapath, priority, match, actions,
                 idle_timeout=0, hard_timeout=0, buffer_id=None):
        """
        Install a flow-mod entry on *datapath*.

        Parameters
        ----------
        datapath    : Ryu datapath object
        priority    : flow priority (higher wins)
        match       : OFPMatch instance
        actions     : list of OFPAction* objects
        idle_timeout: seconds before entry expires if no packets hit it (0=never)
        hard_timeout: absolute lifetime in seconds (0=never)
        buffer_id   : optional buffer-id from a PacketIn event
        """
        ofproto = datapath.ofproto
        parser  = datapath.ofproto_parser

        inst = [parser.OFPInstructionActions(
            ofproto.OFPIT_APPLY_ACTIONS, actions)]

        kwargs = dict(
            datapath=datapath,
            priority=priority,
            match=match,
            instructions=inst,
            idle_timeout=idle_timeout,
            hard_timeout=hard_timeout,
        )
        if buffer_id is not None:
            kwargs['buffer_id'] = buffer_id

        mod = parser.OFPFlowMod(**kwargs)
        datapath.send_msg(mod)

    # ──────────────────────────────────────────────────────────────────────────
    # Event: switch connects (CONFIG_DISPATCHER)
    # ──────────────────────────────────────────────────────────────────────────
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        dpid     = datapath.id
        ofproto  = datapath.ofproto
        parser   = datapath.ofproto_parser

        self.datapaths[dpid] = datapath
        self.logger.info("✔  Switch s%s connected  (DPID=%016x)", dpid, dpid)

        # ── Table-miss rule: send all unmatched packets to controller ──────────
        match   = parser.OFPMatch()
        actions = [parser.OFPActionOutput(
            ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
        self.add_flow(datapath, priority=0, match=match, actions=actions)

        # ── Try to install static routes (only succeeds when all 3 are ready) ──
        self.install_static_routes()

    # ──────────────────────────────────────────────────────────────────────────
    # Static route installation
    # ──────────────────────────────────────────────────────────────────────────
    def install_static_routes(self):
        """
        Called every time a new switch connects.
        Installs all static flow rules once all 3 switches are present.
        Idempotent – runs only once thanks to _flows_installed flag.
        """
        with self._install_lock:
            if self._flows_installed:
                return
            if not all(dpid in self.datapaths for dpid in [1, 2, 3]):
                missing = [d for d in [1, 2, 3] if d not in self.datapaths]
                self.logger.info(
                    "Waiting for switch(es): %s", ['s%d' % d for d in missing])
                return

            self._flows_installed = True

        s1 = self.datapaths[1]
        s2 = self.datapaths[2]
        s3 = self.datapaths[3]

        p1 = s1.ofproto_parser
        p2 = s2.ofproto_parser
        p3 = s3.ofproto_parser

        self.logger.info("=" * 60)
        self.logger.info("Installing static flows ...")
        self.logger.info(self.SCENARIO_A)
        self.logger.info(self.SCENARIO_B)
        self.logger.info("=" * 60)

        # ── Scenario A: h1 → h2  (dst MAC = H2_MAC) ───────────────────────────
        #   s1: forward out port2 (toward s2)
        self.add_flow(s1, 10,
                      p1.OFPMatch(eth_dst=H2_MAC),
                      [p1.OFPActionOutput(PORT_MAP[1]['uplink'])])
        #   s2: forward out port2 (toward s3)
        self.add_flow(s2, 10,
                      p2.OFPMatch(eth_dst=H2_MAC),
                      [p2.OFPActionOutput(PORT_MAP[2]['right'])])
        #   s3: forward out port2 (toward h2)
        self.add_flow(s3, 10,
                      p3.OFPMatch(eth_dst=H2_MAC),
                      [p3.OFPActionOutput(PORT_MAP[3]['host'])])

        self.logger.info("[Scenario A] Flows installed: s1→s2→s3→h2")

        # ── Scenario B: h2 → h1  (dst MAC = H1_MAC) ───────────────────────────
        #   s3: forward out port1 (toward s2)
        self.add_flow(s3, 10,
                      p3.OFPMatch(eth_dst=H1_MAC),
                      [p3.OFPActionOutput(PORT_MAP[3]['uplink'])])
        #   s2: forward out port1 (toward s1)
        self.add_flow(s2, 10,
                      p2.OFPMatch(eth_dst=H1_MAC),
                      [p2.OFPActionOutput(PORT_MAP[2]['left'])])
        #   s1: forward out port1 (toward h1)
        self.add_flow(s1, 10,
                      p1.OFPMatch(eth_dst=H1_MAC),
                      [p1.OFPActionOutput(PORT_MAP[1]['host'])])

        self.logger.info("[Scenario B] Flows installed: s3→s2→s1→h1")
        self.logger.info("=" * 60)
        self.logger.info("✔  Static routing fully configured.")
        self.logger.info("=" * 60)

    # ──────────────────────────────────────────────────────────────────────────
    # Event: packet_in (MAIN_DISPATCHER)
    # ──────────────────────────────────────────────────────────────────────────
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        """
        Handles packets sent to the controller.

        Primarily used for:
          • ARP packets (reply on behalf of hosts so ping bootstraps correctly)
          • Logging / debugging unexpected frames
        """
        msg      = ev.msg
        datapath = msg.datapath
        dpid     = datapath.id
        ofproto  = datapath.ofproto
        parser   = datapath.ofproto_parser
        in_port  = msg.match['in_port']

        pkt     = packet.Packet(msg.data)
        eth_pkt = pkt.get_protocol(ethernet.ethernet)

        if eth_pkt is None:
            return  # not an Ethernet frame

        dst = eth_pkt.dst
        src = eth_pkt.src

        self.logger.debug(
            "PacketIn  s%s port%s  src=%s  dst=%s", dpid, in_port, src, dst)

        # ── ARP handling ───────────────────────────────────────────────────────
        arp_pkt = pkt.get_protocol(arp.arp)
        if arp_pkt:
            self._handle_arp(datapath, in_port, eth_pkt, arp_pkt)
            return

        # ── IPv4 logging ───────────────────────────────────────────────────────
        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        if ip_pkt:
            self.logger.info(
                "IPv4  s%s  %s → %s", dpid, ip_pkt.src, ip_pkt.dst)

    # ── ARP proxy helper ───────────────────────────────────────────────────────
    def _handle_arp(self, datapath, in_port, eth_pkt, arp_pkt):
        """
        Respond to ARP requests on behalf of h1 / h2.
        This is needed because the static flow rules only match unicast
        Ethernet frames (ARP requests are broadcast and won't match them).
        """
        ofproto = datapath.ofproto
        parser  = datapath.ofproto_parser
        dpid    = datapath.id

        # Build ARP reply map: target_ip → reply_mac
        arp_table = {H1_IP: H1_MAC, H2_IP: H2_MAC}

        if arp_pkt.opcode != arp.ARP_REQUEST:
            return

        target_ip  = arp_pkt.dst_ip
        reply_mac  = arp_table.get(target_ip)

        if reply_mac is None:
            self.logger.warning(
                "ARP request for unknown IP %s at s%s", target_ip, dpid)
            return

        self.logger.info(
            "ARP reply: %s is-at %s  (s%s port%s)",
            target_ip, reply_mac, dpid, in_port)

        # Construct ARP reply packet
        e = ethernet.ethernet(
            dst=eth_pkt.src,
            src=reply_mac,
            ethertype=ether_types.ETH_TYPE_ARP,
        )
        a = arp.arp(
            opcode=arp.ARP_REPLY,
            src_mac=reply_mac,
            src_ip=target_ip,
            dst_mac=arp_pkt.src_mac,
            dst_ip=arp_pkt.src_ip,
        )
        p = packet.Packet()
        p.add_protocol(e)
        p.add_protocol(a)
        p.serialize()

        actions = [parser.OFPActionOutput(in_port)]
        out = parser.OFPPacketOut(
            datapath=datapath,
            buffer_id=ofproto.OFP_NO_BUFFER,
            in_port=ofproto.OFPP_CONTROLLER,
            actions=actions,
            data=p.data,
        )
        datapath.send_msg(out)
