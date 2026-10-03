# Ansible task flow

Tag-gated roles (`never` + explicit `--tags`). Only matching tasks run.

## Playbooks → roles

| Playbook | Hosts | Roles (order) |
|---|---|---|
| `validate-all.yml` | `localhost` | Each role's `validate.yml` only |
| `discover-hosts.yml` | `all` | `configure-common` |
| `check-host-details.yml` | `hypervisors` | `configure-common` (thin alias of discover; prefer `discover-hosts.yml`) |
| `configure-hosts.yml` | `all` | `configure-common` |
| `configure-hypervisors.yml` | `hypervisors` | `configure-provisioning` → `configure-common` → `configure-hypervisor` |
| `provision-vms.yml` | `guests` | `configure-provisioning` (create/destroy); create also gathers hypervisors + resolves placement on `localhost` |
| `plan-vm-placement.yml` | `hypervisors`, `localhost` | Dry-run VM placement (`plan` tag) |
| `configure-tempxe.yml` | tempxe targets | `configure-tempxe` |
| `configure-routers.yml` | `routers` | `configure-router` |
| `validate-integration.yml` | `localhost` | `configure-common` validate collector + optional `YAIDAP_RESULT` emit |
| `install-bare-metal.yml` | install target | `configure-tempxe` composite (`install_bm` tag) |
| `discover-pxe.yml` | discovery target | `configure-tempxe` composite (`discover_pxe` tag) |

`configure-hypervisors.yml` loads `configure-provisioning` first so shared
normalization exists on hypervisors, but provisioning tasks only run on
`create` / `destroy` tags — not on `prepare`.

## configure-common (`main.yml`)

Runs on hypervisors, guests (when role is included), and discovery targets.

```text
validate                          [validate]
wait for ssh                      [prepare, configure, firewalld, lid, check_host_details, configure_hosts, packages, destroy]
gather facts                      [prepare, configure, firewalld, check_host_details, destroy]
normalize uplinks → interfaces    [prepare, configure, firewalld, check_host_details, destroy]
validate_inventory                [validate, prepare, configure, firewalld, destroy, check_host_details]
list physical NICs + MAC map      [prepare, configure, firewalld]
build interfaces_dynamic          [prepare, configure, firewalld]
  (ifname from live MAC, not inventory interface:)
require live NIC for each MAC     [prepare, configure, firewalld]
configure_hosts (hostname, /etc/hosts)     [prepare]
configure_lid_switch              [prepare, configure]  (systemd, including Proxmox)
configure_ntp                     [prepare, configure]  (if enabled)
configure_firewalld               [prepare, configure_firewalld]  (if enabled)
configure_packages                [prepare, configure]
check_host_details                [check_host_details]
```

`configure_firewalld.yml` order: install → zones → assign interfaces/bridges →
NM zone sync → strip parent NICs from wrong zones → open ports → DROP targets → reload.

## configure-hypervisor (`main.yaml`)

```text
validate                    [validate]
prepare_hypervisor          [prepare]
  → os startswith proxmox:
      ifupdown vmbr* from vm_network uplinks
      storages[] → pvesm (nfs, dir, lvmthin, …; unused/builtin skipped)
  → else (libvirt / Rocky):
      bond uplinks (NM)
      protect management NIC (allow_management_nic_rewire)
      bridge scripts (untagged / VLAN)
      libvirt packages + storages[] dirs/NFS + cloud images
      NM zone on vm bridges (when firewalld off or as NM metadata)
prepare_gpu_passthrough     [prepare_gpu_passthrough]
```

## configure-provisioning (`main.yml`)

```text
validate                    [validate]
normalize uplinks             [create, destroy]
select provider (libvirt|proxmox)
require concrete vm_location  [create]
ensure guest workspace dir    [create]  (under disks[0].storage path on HV)
destroy_vm / destroy_vm_proxmox   [destroy]
configure_cloudinit           [create]  (libvirt + cloudinit NICs; skipped for OpenWrt ZTP)
create_vm / create_vm_proxmox [create]
```

Placement (`schedule_*` tasks) runs from `provision-vms.yml` and
`plan-vm-placement.yml` before the guest create play — not from this role's
`main.yml` when invoked alone on guests.

`create_vm.yml` (libvirt): GPU prep → resolve HV bridges → disk/image → render
XML → `virsh define` → `virsh start` → `virsh autostart`. OpenWrt ZTP then
either nbd-injects LAN/WAN (unreachable) or applies the same config over SSH
(reachable; no disk destroy).

## configure-tempxe (`main.yml`)

```text
validate                    [validate]
configure_tempxe            [configure_tempxe]
  → render boot files, ISO download/mount, container build context
tempxe_mode_summary         [tempxe_mode_summary]
tempxe_status               [tempxe_status]
tempxe_start                [tempxe_start]   (needs tempxe_confirm when armed)
tempxe_stop                 [tempxe_stop]    (collects PXE drafts, then removes container)
collect_discovery           [collect_discovery]  (PXE tarball → generated/host_vars/)
```

## configure-router (`main.yml`)

```text
validate                    [validate]
lab_acme                    [prepare, configure, lab_acme]
  → Pebble + HTTP DynDNS on controller; HTTP backend VM
prepare_openwrt_ansible     [prepare, configure]
grow_rootfs                 [prepare, configure]
prepare_router              [prepare, configure]  WAN 80/443, masquerade
configure_openwrt           [configure]
  → packages, DynDNS, nginx reverse proxy, ACME HTTP-01
```

## Common tag recipes

```bash
# Hypervisor bring-up
--tags prepare
--tags prepare_gpu_passthrough,prepare
--tags configure_firewalld

# Guest lifecycle
--tags create -e cloudinit_password=...
--tags destroy

# Discovery draft (SSH)
--tags check_host_details

# Discovery draft (PXE tarball → generated/host_vars)
--tags collect_discovery

# TempXE
--tags configure_tempxe → tempxe_start -e tempxe_confirm=true → tempxe_stop

# OpenWrt DynDNS + reverse proxy + ACME
--tags prepare,configure   (playbooks/configure-routers.yml --limit openwrt01)
```

## Related

- [getting-started.md](getting-started.md)
- [discovery-to-create.md](discovery-to-create.md)
- [prepare-safety.md](prepare-safety.md)
