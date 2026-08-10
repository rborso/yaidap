#!/bin/bash
# Run on lab-gpu01 console as root (or linux with sudo) to restore mgmt IP.
set -eux
# Tear down partial bond from interrupted prepare
nmcli -t -f NAME connection show | while IFS= read -r c; do
  case "$c" in
    n0p0|bond-slave-*|bridge-n0p0*|slave-*)
      nmcli connection down "$c" >/dev/null 2>&1 || true
      nmcli connection delete "$c" >/dev/null 2>&1 || true
      ;;
  esac
done
ip link set n0p0 down 2>/dev/null || true
ip link delete n0p0 type bond 2>/dev/null || true
ip link delete n0p0_mgmt_nw type bridge 2>/dev/null || true

# Unplug USB NIC if still attached, or leave it down
nmcli device disconnect enp0s20f0u2 >/dev/null 2>&1 || true

nmcli connection delete enp2s0 >/dev/null 2>&1 || true
nmcli connection add type ethernet ifname enp2s0 con-name enp2s0 \
  ipv4.method manual ipv4.addresses 192.168.1.50/24 \
  ipv4.gateway 192.168.1.1 ipv4.dns 192.168.1.1 \
  ipv6.method ignore connection.autoconnect yes
nmcli connection up enp2s0
ip -br a
ping -c2 192.168.1.225 || true
