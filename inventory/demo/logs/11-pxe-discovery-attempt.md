# PXE discovery attempt — 2026-08-12 ~11:37–12:02 UTC

## Commands run

```bash
cp inventory/demo/examples/01-discovery/host_vars/virt0{2,3}.yml inventory/demo/host_vars/

ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags configure_tempxe -i inventory/demo --limit virt02,virt03
# log: 08-configure-tempxe-pxe-discovery.log

ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags tempxe_start -i inventory/demo --limit virt02,virt03 -e tempxe_confirm=true
# log: 09-tempxe-start-pxe-discovery.log

# virt03: next boot = UEFI network (Boot0001)
ssh linux@192.168.1.203 'sudo efibootmgr -n 0001 && sudo reboot'

# virt02: next boot = UEFI IPv4 network (Boot0000)
ssh linux@192.168.1.210 'sudo efibootmgr -n 0000 && sudo reboot'

ansible-playbook -vv playbooks/configure-tempxe.yml --tags tempxe_stop -i inventory/demo
# log: 10-tempxe-stop-pxe-discovery.log
```

## Result: **no discovery tarballs**

`/var/www/html/discovery-data/` stayed empty for 25+ minutes.

Tempxe HTTP access log showed **no client requests** from virt02/virt03 during
the reboot window (only controller curl tests). No ProxyDHCP client activity
observed in container logs.

Both hosts were **unreachable** on mgmt (`192.168.1.210`, `192.168.1.203`) from
~11:38 through 12:02+ UTC after reboot.

**Update 12:03 UTC:** `virt02` recovered — SSH `linux@192.168.1.210` OK, booted
Rocky (`BootCurrent: 0001`). `efibootmgr -n 0001` set for next local boot.

**virt03 still down** — no ping/SSH on `192.168.1.203` / `172.16.10.4`. Needs
physical console / power cycle.

## Likely causes

1. **UEFI GRUB config missing (fixed 2026-08-12):** ProxyDHCP offered `BOOTX64.EFI`
   but did **not** send DHCP option **209** pointing at `grub.cfg-<iphex>`. GRUB
   loaded with no menu → looked like “PXE did nothing”. Fix in
   `roles/configure-tempxe/templates/dnsmasq.conf.j2`:
   `dhcp-option=tag:host_virt02,tag:efi-x86_64,209,/grub.cfg-C0A801D2`
2. UEFI network boot did not complete ProxyDHCP/PXE handshake on mgmt VLAN
3. Hosts stuck at firmware / Anaconda with no mgmt IP (ARP FAILED)
4. Laptop may need **manual F12** boot menu → “UEFI: IPv4 Network” while TempXE runs
5. TempXE was **not running** during some attempts (container stopped after earlier test)

## Recovery (operator)

1. **Physical console** on virt02 and virt03 — power on if off
2. If stuck on PXE: interrupt boot → select **Rocky Linux** / local disk
3. Or from shell once up:
   ```bash
   sudo efibootmgr -n 0001   # virt02 Rocky = Boot0001
   sudo efibootmgr -n 0000   # virt03 Rocky = Boot0000
   sudo reboot
   ```
4. Confirm: `ping 192.168.1.210`, `ping 192.168.1.203`, SSH

## Retry PXE discovery (when hosts are healthy)

```bash
cp inventory/demo/examples/01-discovery/host_vars/virt02.yml inventory/demo/host_vars/virt02.yml
cp inventory/demo/examples/01-discovery/host_vars/virt03.yml inventory/demo/host_vars/virt03.yml

ansible-playbook -vv playbooks/configure-tempxe.yml \
  --tags configure_tempxe,tempxe_start -i inventory/demo --limit virt02,virt03 \
  -e tempxe_confirm=true

# ONE host at a time: F12 → network boot on mgmt NIC
# watch: sudo podman exec pxe-server ls -la /var/www/html/discovery-data/

ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop -i inventory/demo
```

Extract archive:

```bash
sudo podman cp pxe-server:/var/www/html/discovery-data/<archive>.tgz /tmp/
tar -xzf /tmp/<archive>.tgz -C /tmp/pxe-discovery-virt02
jq . /tmp/pxe-discovery-virt02/notes.json
```

## SSH discovery (already done — use these instead)

PXE discovery is optional when hosts have an OS. Notes already collected:

- `inventory/demo/generated/notes/virt02.notes.json`
- `inventory/demo/generated/notes/virt03.notes.json`

---

## Retry #2 — 2026-08-13 ~07:18 UTC

### Root cause found

Previous TempXE container (left running 16h) had **only virt02** in dnsmasq — **no
`dhcp-host` for virt03 MAC `88:d7:f6:2c:17:3b`**. Likely from an earlier run with
`--limit virt02` only, or host_vars not discovery-armed for virt03.

### Fixes applied

1. Copied discovery `host_vars` for **both** virt02 and virt03
2. Added **iPXE chain** for discovery hosts (`discovery-boot.ipxe.j2`) — firmware
   PXE → `ipxe.efi` → `boot-virt03.ipxe` → HTTP kernel/initrd (better on Realtek UEFI)
3. Rebuilt + started TempXE for **both** hosts:
   ```bash
   ansible-playbook playbooks/configure-tempxe.yml \
     --tags configure_tempxe,tempxe_start -i inventory/demo \
     --limit virt02,virt03 -e tempxe_confirm=true
   ```

### Verified live config

Both MACs now in `tempxe-proxy.conf` with iPXE discovery chain. `boot-virt03.ipxe`
points at `discovery-ks/virt03.cfg` and HTTP `rocky-9/initrd.img`.

### Current host status

- **virt02** — offline (`192.168.1.210` no ping) at retry time
- **virt03** — offline (`192.168.1.203`, `172.16.10.4` no ping) — needs console

---

## Retry #3 — 2026-08-13 ~07:44 UTC — **SUCCESS (virt03 PXE discovery)**

### Fix that worked

Switched `tempxe_dhcp_mode` from `proxy` to **`server`** while provider DHCP was off.
ProxyDHCP alone cannot assign IPs; virt03 got ProxyDHCP offers but no lease → instant
return to BIOS after "Start PXE over IPv4".

Full dhcpd mode + per-host `pxe-service` / `option pxelinux.configfile` (209) for discovery.

### Result

- Archive: `inventory/demo/generated/pxe-discovery/20260813T054555Z__virt03__88d7f62c173b.tgz`
- Notes: `inventory/demo/generated/notes/virt03.notes.json`
- Boot disk (post-wipe enumeration): **sdb** = Toshiba 256G (`disk/by-id/ata-TOSHIBA_THNSNJ256G8NU_45KB3082KFJX`)
- virt03 disarmed; TempXE re-armed **virt02 discovery only** for next PXE

### Next

User will PXE **virt02** for discovery (TempXE already armed, `80:e8:2c:9d:ab:99`).


1. Power on virt03 at physical console
2. **F12** (or boot menu) → **UEFI: IPv4 Realtek PCIe GBE** (wired `enp2s0`, not Wi‑Fi)
3. While booting, watch on virt01:
   ```bash
   sudo podman exec pxe-server tail -f /var/log/httpd/access_log
   sudo podman exec pxe-server ls -la /var/www/html/discovery-data/
   ```
4. Success = HTTP requests from client + `.tgz` in `discovery-data/`
5. After ~5 min Anaconda collector finishes, host reboots to local disk
6. `ansible-playbook ... --tags tempxe_stop -i inventory/demo`
