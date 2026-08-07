#!/bin/sh
set -e

# ensure leases dir exists
mkdir -p /var/lib/dhcpd
touch /var/lib/dhcpd/dhcpd.leases
mkdir -p /var/www/html/discovery-data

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

# Full DHCP server mode (legacy behavior)
exec /usr/sbin/dhcpd -f -4 -cf /etc/dhcp/dhcpd.conf
