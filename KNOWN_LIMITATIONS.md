# Known limitations

Short list of things YAIDAP does not fully automate, or that bite in the lab.

## Proxmox PXE (`embed_iso_in_initrd: false`)

Stock Proxmox installer initrd has **storage/USB modules only**. NIC drivers live on the ISO. Fetching the ISO over HTTP therefore needs NICs **before** the ISO exists.

TempXE copies all `drivers/net/ethernet` + `drivers/net/usb` plus common NIC firmware (`rtl_nic`, Intel `ice`, Broadcom `bnx2`/`bnx2x`, Mellanox, Chelsio, …) from `pve-installer.squashfs`. That is **not** every chipset. Wireless is out of scope for PXE.

`discover-hosts.yml --tags check_host_details` compares each physical NIC’s PCI/USB ID against `roles/configure-common/files/http-iso-nic-support.json` and records `http_iso_nic_check` in `notes.json`. Unsupported chipsets will PXE-boot with `ip a` showing only `lo` (or no address) until you embed the ISO (`embed_iso_in_initrd: true`, needs plenty of RAM) or extend that catalog.

The installer also configures **one** network (the PXE NIC). Extra NICs (USB mgmt, etc.)
are left unconfigured. YAIDAP `prepare` on `os: proxmox-*` writes the rest of
`/etc/network/interfaces` (`vmbr1`, …) from `vm_network` uplinks. Extra disks
stay unused until a `storages[]` entry sets `type` (`lvmthin`, `lvm`, `dir`,
`zfspool`, or `extend_local_lvm`) with `disk:` pointing at that inventory disk.
Soak extra-disk / extra-NIC `prepare` on a nested PVE VM before the first live
node if the layout is new to you. Demo virt01 (PVE 9) and virt03 (Rocky 9)
already passed that path.

## UEFI GRUB / PXE reinstall

Per-host `grub.cfg-<iphex>` is built from `roles/configure-tempxe/templates/default.j2`.
When **`install_os` is false**, UEFI menus include a **Local disk** entry that
chainloads `/EFI/{rocky|proxmox}/grubx64.efi` on the PXE disk. Reinstalling Rocky
over Proxmox (or vice versa) leaves the wrong EFI path on disk — chainload fails
and firmware often drops into setup (“PXE then BIOS”).

When **`install_os` is armed** (`-e install_os=true`), TempXE omits that Local
disk entry, sets `default=0`, and uses a longer timeout so the install menuentry
runs first. Still arm **one host at a time** (`--limit`) and prep UEFI boot order
(`efibootmgr`) so the box actually PXEs. See
[docs/lab-provisioning.md](docs/lab-provisioning.md#appendix--pxe-troubleshooting).

## iSCSI-root (diskless) install

- **GRUB has no iSCSI driver.** iPXE must expose the LUN as a bootable device
  first: `sanboot --drive 0x80` (BIOS, iBFT/INT13) or `sanboot --filename
  \\EFI\\BOOT\\BOOTX64.EFI` (UEFI, EFI block device). A node cannot boot its
  LUN directly from firmware.
- **`inst.nonibftiscsiboot` is mandatory** on the installer cmdline. Without it
  Anaconda excludes a non-iBFT software-iSCSI disk from bootable disks and
  reports "Installation Destination insufficient".
- **`bootloader --location=none` for iSCSI.** Anaconda's own bootloader step
  fails silently on a software-iSCSI disk and aborts every later step (no
  users, no hostname, no `%post`). GRUB is installed in `%post` instead, where
  a failure stops the install.
- **BIOS needs an explicit BIOS Boot Partition.** `reqpart` does not create one
  on this layout, and `grub2-install` then refuses ("will not proceed with
  blocklists"). The kickstart adds `part biosboot --size=1`.
- **`%post` payloads are fetched over HTTP, not inlined as heredocs.** Anaconda's
  `%post` parser wrote 0-byte files for inline heredocs; the dracut module and
  hook are `curl`-ed from `/discovery-helper/`.
- **iPXE install profiles need the `#INSTALL_START`/`#INSTALL_END` markers and
  a `%post` webhook call** (`path=boot-<host>.ipxe`), or the node reinstalls on
  every reboot.
- **UEFI guests must use `q35` + Secure Boot off.** Rocky 10 OVMF descriptors
  target only `pc-q35-*`; `grub2-install --target=x86_64-efi` needs `--force`
  and `--removable --no-nvram` so iPXE finds `\EFI\BOOT\BOOTX64.EFI` with no
  Boot#### variable.
- **LUN must be addressed by `by-path`, never `sda`.** A node may keep local
  disks (e.g. Ceph OSD). If the LUN enumerates as `sdb`, a hardcoded `sda` would
  install onto and wipe the local disk. The kickstart uses
  `ignoredisk --only-use=<by-path>`, `clearpart --drives=<by-path>` and
  `part --ondisk=<by-path>`; `%pre` resolves the link before wiping.
- **The dracut hook is rendered per host.** It embeds the target IQN,
  initiator and node IP. Rendering it once (`run_once`) gives every node the
  first node's target, and two diskless nodes both mount the same LUN.
- **Bake mode needs its own NIC/driver guarantees.** A LUN baked on the NAS
  boots on different hardware. dracut's `hostonly="yes"` and even
  `hostonly="no"` do not include common client NICs, so the bake `%post`
  forces an explicit `force_drivers` NIC list and verifies the initramfs
  contains `iscsistart`/`iscsid`, the iSCSI hook and the physical NIC drivers
  before it reports success.
- **Bake must use the node's MAC.** The lab DHCP is `deny-unknown-clients`;
  a random bake-VM MAC gets no lease and the installer stalls before fetching
  the kickstart. `bake-diskless.yml` uses the node's inventory MAC.
- **TempXE prunes DHCP snippets for hosts outside `--limit`.** With `deny
  unknown-clients` an unseen host gets no lease. Always render with all iSCSI
  hosts in the limit (e.g. `--limit diskless-vm,diskless-vm-uefi`).
- **Storage host is a single point of failure.** A diskless node cannot boot
  when `nas01` or the network is down; keep only non-critical workloads there.
  There is no multipath.

## Other

- **16 GiB hosts:** do not embed the ~1.7 GiB ISO in initrd (`ramdisk_size=16G` OOMs). Use HTTP ISO fetch.
- **SSH host keys:** OS reinstall rotates keys; remove stale entries with `ssh-keygen -R <ansible_host>` on the controller.
- **`prepare` + firewalld** on the live SSH NIC can strand you — see [docs/prepare-safety.md](docs/prepare-safety.md).
- **OpenWrt LAN DHCP** must stay off while TempXE is the DHCP server on `lab_nw`.
- **OpenWrt ACME:** production Let's Encrypt HTTP-01 needs a public A record and WAN :80. The demo uses Pebble on the controller (`openwrt_lab_acme`) and overlays `demo-ddns.example.test` / `*.homelab.example.test` on that lab DNS. Wildcard certificates need DNS-01 (not in this role).
- **USB NIC names after Proxmox:** Rocky discovery often reports `enp0s20f0u1`; Debian/PVE uses `enx` + MAC. Inventory must key the NIC by `mac_address`. `prepare` resolves the live ifname; do not copy discovery `interface:` as if it were stable.
- **Laptop lid:** `prepare` (and kickstart/%post, PVE first-boot) set systemd-logind to ignore lid close, including Proxmox. The installer live environment can still suspend; WOL or a physical wake may be required until the OS is installed.
- **Rocky cloud GPU guests:** GenericCloud images often lack `kernel-modules` (only `kernel-modules-core`). Nouveau will not bind until you install that package and reboot. That is the GPU PT pass bar used in [docs/gpu-passthrough.md](docs/gpu-passthrough.md); `nvidia-smi` is optional.
- **Proxmox cloud-init SSH keys:** `create` writes `qm --sshkeys` from `ssh_pubkey` only. Extra keys in `ssh_pubkeys` are used for kickstart/%post and PVE `answer.toml`, not for PVE cloud-init guests. Add keys with `qm set --sshkeys` + `qm cloudinit update` (instance-id changes) or inject them another way.
- **One GPU guest:** VFIO bind is exclusive. Destroy the libvirt GPU VM before reinstalling the HV as Proxmox or creating a second `hostpci` guest.
- **Single-node k3s dies on a heavy image build/import.** YAIDAP does not install or manage k3s (the umkim-thin installer does), so this is not fixed by this repo. On a single-node cluster, k3s treats a lost controller-manager leader lease as fatal; a large containerd burst in the guest (Kaniko build, `ctr images import`) can stall etcd past the 5 s renewal deadline and the whole cluster exits (`leaderelection lost/stopped`, `Main process exited, code=exited, status=1/FAILURE`). Two things prevent it on the guest, both set by hand because the installer owns k3s:
  1. **Guest disk cache** — the default is now `cache: none` (`vm_default_disk_cache`), i.e. O_DIRECT with flushes honoured, so guest writes really reach the disk. That costs roughly a third of sequential write throughput (measured 151 vs 230 MB/s on the lab SATA SSD) but is power-cut durable. Per-disk override with `disks[].cache: writeback` (buffered in host page cache, ~6% more fsync throughput, loses unflushed writes on a hard cut), or set `vm_default_disk_cache: ''` globally. Never use `cache: unsafe`: it drops flushes and can corrupt.
  2. **Disable leader election** (meaningless with one node) in `/etc/rancher/k3s/config.yaml` on the guest, then restart k3s:
     ```yaml
     kube-controller-manager-arg: ["leader-elect=false"]
     kube-cloud-controller-manager-arg: ["leader-elect=false"]
     kube-scheduler-arg: ["leader-elect=false"]
     ```
  The umkim-thin servarr stack also needs **≥12 GiB** RAM (its bootstrap image build alone peaks well above 8 GiB), so size the guest accordingly.
