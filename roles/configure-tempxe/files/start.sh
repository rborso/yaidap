#!/bin/sh
set -e

# ensure leases dir exists
mkdir -p /var/lib/dhcpd
touch /var/lib/dhcpd/dhcpd.leases
mkdir -p /var/www/html/discovery-data
touch /var/log/dnsmasq-dhcp.log
chmod 644 /var/log/dnsmasq-dhcp.log

# launch TFTP server (tftp-server package provides in.tftpd)
in.tftpd -L -s /var/lib/tftpboot &

# launch HTTP server (httpd package)
/usr/sbin/httpd -DFOREGROUND &

# launch python modifier
/usr/bin/python3 /opt/pxeboot_modifier.py &

dhcp_mode="${TEMPXE_DHCP_MODE:-server}"

if [ "${dhcp_mode}" = "proxy" ]; then
  # ProxyDHCP mode: inject PXE options only, do not lease addresses.
  exec /usr/sbin/dnsmasq --keep-in-foreground --conf-file=/etc/dnsmasq.d/tempxe-proxy.conf
fi

# Full DHCP server mode. Bind to the PXE/lab bridge when set so enslaved
# physical NICs do not steal dhcpd onto fallback-net.
if [ -n "${TEMPXE_DHCP_INTERFACE:-}" ]; then
  exec /usr/sbin/dhcpd -f -4 -cf /etc/dhcp/dhcpd.conf "${TEMPXE_DHCP_INTERFACE}"
fi
exec /usr/sbin/dhcpd -f -4 -cf /etc/dhcp/dhcpd.conf
