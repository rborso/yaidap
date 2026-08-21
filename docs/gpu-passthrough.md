# GPU passthrough — lab-gpu01 soak

> **Canonical walkthrough:** [lab-provisioning.md](lab-provisioning.md) — Steps
> 9–10 cover lab-gpu01 discovery and both GPU soak orders (Rocky→PVE tested path
> and PVE→Rocky alternate). This file summarizes lab-gpu01 only.

Optional extra after the virt01–03 walkthrough
([lab-provisioning.md](lab-provisioning.md)). Do **not** `prepare` bck. Do **not**
reinstall virt01–03 for this soak.

Hardware: **lab-gpu01** `172.16.10.7` — ASRock H310CM-HDV, i5-8400, 32 GiB,
GTX 1650 `10de:1f82` + audio `10de:10fa` at `0000:01:00.0` / `0000:01:00.1`
(IOMMU group 1), Example SSD 120GB 120 GB
`disk/by-id/ata-Samsung_SSD_850_EVO_120GB_E000000000000002`, single NIC
`52:54:00:10:07:01` (`enp2s0` on Rocky, same MAC on PVE `vmbr0`). BIOS
(`legacy: true`). Lab IP only (no USB).

Phase YAML: [`inventory/demo/examples/04-gpu-pt/`](../inventory/demo/examples/04-gpu-pt/).
Schema: [inventory-model.md](inventory-model.md#gpu-passthrough).

```bash
cd /home/linux/yaidap
INV="-i inventory/demo"
```

The GPU can be in **one** guest at a time. Destroy the libvirt guest before the
Proxmox reinstall.

---

## Inventory (once)

Add to `hypervisors.yml` (keep virt01–03):

```yaml
    lab-gpu01:
      ansible_host: 172.16.10.7
```

Merge guests from `examples/04-gpu-pt/guests.yml` into `inventory/demo/guests.yml`.
Copy HV + guest `host_vars` as the steps say.

Host GPU bind (`gpu_passthrough_host` on the HV):

```yaml
gpu_passthrough_host:
  enabled: true
  reboot_allowed: true
  disable_nvidia_host_driver: true
  auto_detect: false
  include_audio_function: true
  kernel_args: [intel_iommu=on, iommu=pt]
  pci_devices: ["0000:01:00.0", "0000:01:00.1"]
  vfio_device_ids: ["10de:1f82", "10de:10fa"]
```

Guest attach (`gpu_passthrough` on the VM): same PCI pair, `auto_detect: false`.

`prepare` + `prepare_gpu_passthrough` with `-e configure_firewalld=false`.
First soak SSH stays on the single lab NIC you are bridging
([prepare-safety.md](prepare-safety.md)).

---

## A — Rocky 10 + libvirt

```bash
cp inventory/demo/examples/04-gpu-pt/host_vars/lab-gpu01-rocky10.yml \
   inventory/demo/host_vars/lab-gpu01.yml
```

TempXE: `--limit lab-gpu01 --connection local`, `tempxe_confirm=true`, only this
MAC armed. This box is BIOS: `legacy: true` (iPXE `undionly.kpxe`). After an MBR
wipe the firmware may stop at “no bootable device”; first PXE needed **F12**
network boot. Later cycles often PXE without it.

```bash
sudo firewall-cmd --zone=FedoraServer --add-port=67/udp --add-port=69/udp --add-port=18080/tcp

ansible-playbook playbooks/configure-tempxe.yml --tags configure_tempxe \
  $INV --limit lab-gpu01 --connection local
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_start \
  $INV --limit lab-gpu01 --connection local -e tempxe_confirm=true
# PXE-boot onboard, wait for SSH
ssh linux@172.16.10.7 'cat /etc/os-release'   # Rocky Linux 10.x
ansible-playbook playbooks/configure-tempxe.yml --tags tempxe_stop \
  $INV --limit lab-gpu01 --connection local
# set install_os: false on lab-gpu01
sudo firewall-cmd --zone=FedoraServer --remove-port=67/udp --remove-port=69/udp --remove-port=18080/tcp

ansible-playbook playbooks/configure-hypervisors.yml \
  --tags prepare,prepare_gpu_passthrough \
  $INV --limit lab-gpu01 -e configure_firewalld=false
```

Host check: both GPU functions on `vfio-pci`; cmdline has `intel_iommu=on iommu=pt`;
nouveau/nvidia blacklisted.

```bash
cp inventory/demo/examples/04-gpu-pt/host_vars/gpu-pt-vm01.yml \
   inventory/demo/host_vars/
ansible-playbook playbooks/provision-vms.yml --tags create $INV --limit gpu-pt-vm01
```

Guest `gpu-pt-vm01` @ `172.16.10.178`. QEMU `hostdev` = `10de:1f82` / `10de:10fa`.
Rocky cloud images ship `kernel-modules-core` only; install `kernel-modules` and
reboot so **nouveau** binds VGA and **snd_hda_intel** binds audio. That is the
pass bar for this soak (`nvidia-smi` is optional).

```bash
ssh linux@172.16.10.178 'sudo dnf install -y kernel-modules pciutils && sudo reboot'
# after SSH returns:
ssh linux@172.16.10.178 'lspci -nnk -s 01:00.0; lspci -nnk -s 02:00.0'
```

Destroy the guest (and only that guest) before switching the HV to Proxmox —
the GPU must be free:

```bash
ansible-playbook playbooks/provision-vms.yml --tags destroy $INV --limit gpu-pt-vm01
```

---

## B — Proxmox 9 + `hostpci`

```bash
cp inventory/demo/examples/04-gpu-pt/host_vars/lab-gpu01-proxmox9.yml \
   inventory/demo/host_vars/lab-gpu01.yml
```

Same TempXE lifecycle, **this MAC only**. HTTP initrd + HTTP ISO
([KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md)). After SSH:

```bash
ssh root@172.16.10.7 pveversion   # Proxmox VE 9.x
```

`ansible_user: root`. Then:

```bash
ansible-playbook playbooks/configure-hypervisors.yml \
  --tags prepare,prepare_gpu_passthrough \
  $INV --limit lab-gpu01 -e configure_firewalld=false

cp inventory/demo/examples/04-gpu-pt/host_vars/gpu-pt-pve01.yml \
   inventory/demo/host_vars/
ansible-playbook playbooks/provision-vms.yml --tags create $INV --limit gpu-pt-pve01
```

Guest `gpu-pt-pve01` VMID **100** @ `172.16.10.179`, q35,
`hostpci0: 01:00.0,pcie=1,x-vga=1`, `hostpci1: 01:00.1,pcie=1`. Same in-guest
bar: `kernel-modules` + reboot → nouveau / snd_hda_intel.

PVE cloud-init `qm --sshkeys` uses inventory `ssh_pubkey` only (not
`ssh_pubkeys`). If the controller has no matching RSA private key, add the
ed25519 key and reboot so cloud-init reapplies (`qm set --sshkeys` then
`qm cloudinit update`; instance-id changes):

```bash
# on lab-gpu01, both keys in one file, then:
qm set 100 --sshkeys /tmp/keys
qm cloudinit update 100
qm reboot 100
```

Rocky qemu-guest-agent often disables `guest-exec`; do not rely on
`qm guest exec` for `lspci`.

---

## 2026-08-18 results (`inventory/demo/`)

| Step | Result | Log |
|---|---|---|
| TempXE Rocky 10 kickstart (`legacy: true`) | **PASS** (first PXE needed F12) | `80`–`83` |
| `prepare` + `prepare_gpu_passthrough` | **PASS** — vfio-pci + IOMMU args | `84-prepare-gpu-pt-lab-gpu01-rocky10.log` |
| Create `gpu-pt-vm01` | **PASS** (`failed=0`) | `85` / `87` |
| In-guest nouveau + snd_hda_intel | **PASS** (after `kernel-modules`) | — |
| Destroy libvirt GPU guest | **PASS** | `86-destroy-gpu-pt-vm01.log` |
| TempXE PVE 9 (`legacy: true`, HTTP ISO) | **PASS** — PVE 9.2.2, installed OS UEFI | `90`–`92` |
| PVE prepare + VFIO | **PASS** | `93-prepare-gpu-pt-lab-gpu01-pve9.log` |
| Create `gpu-pt-pve01` VMID 100 | **PASS** (`failed=0`) | `94-create-gpu-pt-pve01.log` |
| In-guest nouveau + snd_hda_intel | **PASS** (after `kernel-modules` + sshkeys) | — |

Do not treat this host as part of the virt01–03 walkthrough destroy step.

---

## Related

- [discovery-to-create.md](discovery-to-create.md) — `prepare_gpu_passthrough`
- [prepare-safety.md](prepare-safety.md) — SSH on the NIC you bridge
- [KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) — HTTP-ISO, cloud-init keys
