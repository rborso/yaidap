# iSCSI-root (diskless) nodes

Some nodes have no local disk: spare notebooks, assembled PCs from cheap parts.
They boot their root filesystem from an iSCSI LUN exported by a NAS host
(`nas01` in the lab). This is the supported path for that.

Scope: **non-critical workloads.** A netboot-only node cannot boot when the
storage host or the network is down. For anything authoritative, prefer a local
disk. The lab router (`openwrt01`) stays on a local qcow2 on purpose.

## Using it: the three ways to bring up a diskless node

Pick one per node. All three end with the same boot chain (see "How it boots"),
and all three use the same `host_vars` contract below.

| | How the OS gets onto the LUN | Then boot the node with |
|---|---|---|
| **A. PXE install** | node boots the installer from the network and installs itself | `install_os: false` after the install |
| **B. Bake on the NAS** | installed in a throwaway VM on the NAS, node never runs the installer | `install_os: false` |
| **C. Reinstall an existing node** | same as A, but the node already boots so it is armed remotely | `install_os: false` after |

### D. Discover first, then install diskless

A brand-new node can be **discovered over PXE** and then installed diskless.
This is two phases on the same `host_vars`, using the dedicated playbook:

**Phase 1 - discovery.** `tempxe_discovery.enabled: true` makes the discovery
profile win over the iSCSI branch (otherwise an iSCSI node is always handed the
sanboot script and discovery never runs). The local disk must be
`bootdisk: true` so it is seeded from the base image: the playbook reboots the
node over SSH, which needs a running OS and a `Boot####` IPv4/Network entry.

```bash
ansible-playbook -i inventory/homelab playbooks/discover-pxe.yml \
  --limit <node> --tags discover_pxe -e tempxe_confirm=true
```

It arms TempXE, waits for a **new** archive under
`inventory/<inv>/generated/pxe-discovery/`, collects the drafts into
`generated/host_vars/<node>.yml` + `.notes.json`, and disarms TempXE.

Notes:
- `allow_reboot` defaults to **false**: the play only prints a hint and waits.
  With `-e allow_reboot=true` it needs an `efibootmgr` IPv4/Network entry on
  the node, and it fails loudly instead of rebooting to the local disk.
- When rebooting, the play sets **BootNext only** (a one-shot override). It
  never rewrites `BootOrder`, so the node cannot be left PXE-first: the boot
  after discovery goes back to whatever it booted before. Verified — BootNext
  drove one PXE boot, and the next boot returned to the local disk.
- The wait only accepts an archive that appears **after** arming. Pre-existing
  `<node>*.tgz` are snapshotted and excluded, so a stale archive can no longer
  produce a false success (it now fails the wait).
- Discovery installs nothing: with `reboot_after_discovery: false` it blocks in
  the live image instead of starting a full OS install. That live image has no
  `efibootmgr` and no persistent `/etc`, which is exactly why the reboot path
  must not rely on a later in-image cleanup.

**Phase 2 - diskless install.** Flip the same file and follow path A:

```yaml
tempxe_discovery:
  enabled: false          # iSCSI branch takes over
install_os: true
boot_mode: iscsi          # + the iscsi_boot block
disks:
  - name: localdisk
    disk: vda
    bootdisk: false       # validate rejects bootdisk: true in iscsi mode
```

```bash
ansible-playbook -i inventory/homelab playbooks/configure-tempxe.yml \
  --limit <node> -e tempxe_confirm=true -e cloudinit_password=...
```

The OS is installed onto the LUN; the seeded local disk is left exactly as it
was (verified: all partitions and filesystem UUIDs unchanged after the install).

Everything below assumes the repo defaults:

```bash
export ANSIBLE_CONFIG=ansible.cfg
export ANSIBLE_VAULT_PASSWORD_FILE=$PWD/.vault-pw
```

### Preconditions (all three paths)

1. **A LUN exists and is mapped** on the target. One LUN per node, never shared:

   ```bash
   # nas01, as root
   truncate -s 12G /var/lib/iscsi-lun/<node>.img
   targetcli /backstores/fileio create <node> /var/lib/iscsi-lun/<node>.img 12G
   targetcli /iscsi create iqn.2026-12.lab.local:nas01.<node>
   targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/portals create 172.16.10.7 3260
   targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/luns create \
     /backstores/fileio/<node>
   targetcli saveconfig
   systemctl enable --now target
   ```

2. **Two ACLs**, one per login (they must be different IQNs — see "How it boots"):

   ```bash
   targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/acls create \
     iqn.2026-12.lab.local:<node>-kernel.initiator
   targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/acls create \
     iqn.2026-12.lab.local:<node>-ipxe.initiator
   targetcli saveconfig
   ```

3. **A `host_vars/<node>.yml`** with the `iscsi_boot` block (see "Inventory
   contract"), including `target`, `initiator`, `iosxe_initiator`, `node_ip`,
   and `legacy` (`true` BIOS / `false` UEFI).

4. **Validated** before doing anything:

   ```bash
   ansible-playbook -i inventory/homelab playbooks/validate-all.yml
   ```

   It rejects a missing portal/target/initiator, a `bootdisk: true` disk, and a
   `disk_ref` that is not an iSCSI by-path link.

### A. PXE install (first boot of a brand-new node)

This is the normal path and the one that was verified most. The node boots the
installer from the network, installs onto its own LUN, then boots it.

```bash
# 1. arm the install for this node and rebuild the boot artifacts
ansible-playbook -i inventory/homelab playbooks/configure-tempxe.yml \
  --limit diskless-vm,diskless-vm-uefi \
  --tags configure_tempxe,tempxe_stop,tempxe_start \
  -e tempxe_confirm=true \
  -e cloudinit_password='<initial password>'
```

Important details:

* `install_os` must be `true` for the node being installed. Either set it in
  `host_vars/<node>.yml`, or pass it for this run only:

  ```bash
  -e install_os=true
  ```

  `configure_tempxe` then renders `boot-<node>.ipxe` **with** the install
  block.
* **Always include every diskless host in `--limit`.** TempXE removes the
  DHCP snippet of any host missing from the limit, and the lab DHCP runs
  `deny-unknown-clients` — an omitted host then gets no lease at all.
* Do **not** use `--tags configure_tempxe` alone if the container is not
  running; `tempxe_stop,tempxe_start` recreates it from the fresh image. (If
  you only re-render, the container keeps serving the *baked* copy from the
  image.)

```bash
# 2. power on the node (or reboot it) and let it PXE
#    BIOS: vendor PXE ROM -> undionly.kpxe -> boot-<node>.ipxe -> sanboot 0x80
#    UEFI: OVMF -> ipxe.efi -> boot-<node>.ipxe -> sanboot \EFI\BOOT\BOOTX64.EFI
```

Watch it: console at the node, or `virsh console`/screenshot for the lab VMs.
A good run logs `Registered SAN device 0x80` in iPXE and the installer's
`Installation complete` / `Rebooting.`

```bash
# 3. after it reboots, disarm so it never reinstalls
#    (the kickstart %post already calls the webhook to strip the install
#     block; disarming the host var keeps them in sync)
sed -i 's/^install_os: true/install_os: false/' inventory/homelab/host_vars/<node>.yml

ansible-playbook -i inventory/homelab playbooks/configure-tempxe.yml \
  --limit diskless-vm,diskless-vm-uefi \
  --tags configure_tempxe,tempxe_stop,tempxe_start \
  -e tempxe_confirm=true -e cloudinit_password='<initial password>'
```

Verify: the node reaches `login:` **with no installer prompt**, and
`install_os: false` is committed.

### B. Bake on the NAS (node never runs the installer)

Installs the LUN ahead of time in a throwaway VM on the NAS. Useful when the
node cannot easily be sat in front of, or when you want a known-good image
before racking it. Requires `/dev/kvm` + `libvirt` + `qemu-kvm` +
`virt-install` on the bake host (nas01 has all four).

```bash
ansible-playbook -i inventory/homelab playbooks/bake-diskless.yml \
  --limit diskless-vm-uefi --tags bake \
  -e bake_confirm=true -e cloudinit_password='<initial password>'
```

What it does (and what you can override):

| Step | Detail |
|---|---|
| bake host | `-e bake_host=<host>`, default `tempxe_server_ip` (nas01) |
| LUN device | logs in as the node's **kernel** IQN, resolves the by-path link |
| bake VM disk name | `-e bake_target_disk=/dev/vda` (the virtio disk inside the VM) |
| bake VM NIC | uses the **node's MAC** (`-e bake_bridge=` to change the bridge) |
| install source | `--location http://<tempxe>/<os>/` + `inst.ks=http://<tempxe>/bake/<node>-bake.cfg` |
| finish | Anaconda `poweroff`s; the play waits, then checks the LUN root fs |

It prints `baked <node> via <bake host>`, the LUN device, and the root
filesystem, and removes the bake VM definition (the LUN is kept).

Then bring the node up with `install_os: false` — it goes straight to
`sanboot`, there is no install step:

```bash
ansible-playbook -i inventory/homelab playbooks/configure-tempxe.yml \
  --limit diskless-vm,diskless-vm-uefi \
  --tags configure_tempxe,tempxe_stop,tempxe_start \
  -e tempxe_confirm=true
```

The bake `%post` **fails the bake** rather than shipping a disk that cannot
boot: it installs `iscsi-initiator-utils` (nothing else pulls it in), builds a
generic initramfs with an explicit NIC driver list, rewrites the NetworkManager
profile to match the node's MAC, and then verifies the initramfs actually
contains `iscsistart`, `iscsid`, the iSCSI hook and the physical NIC drivers.

### C. Reinstall an already-booted node

Same as A, but the node is up, so arm first, then reboot it. The composite
playbook does arm → optional remote reboot → wait → disarm:

```bash
ansible-playbook -i inventory/homelab playbooks/install-bare-metal.yml \
  --limit <node> -e tempxe_confirm=true -e install_os=true
```

Use the plain A steps instead when the node is not reachable over SSH (fresh
hardware, dead OS).

### Day-2 operations

```bash
# what is a node actually booting from? (on the node)
findmnt -no SOURCE /            # /dev/sdX3 on an iSCSI LUN
lsblk -dnro NAME,TRAN           # the row with TRAN=iscsi is the LUN
iscsiadm -m session             # target, portal, and the kernel initiator

# is the target still exporting the LUN? (nas01)
targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/luns ls
targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/acls ls

# did the node boot from the LUN and not a local disk?
#   either firmware: iPXE printed "Booting from SAN device 0x80" /
#   "Registered SAN device 0x80" right before GRUB started
#   on the node: `lsblk -dnro NAME,TRAN` shows the root disk with TRAN=iscsi
```

To **resize** a LUN: grow the backstore image on nas01, then on the node
`growpart` + `xfs_growfs /`. Do it while the node is up if the target allows
online resize, otherwise boot the installer once more (path A).

To **decommission**: set `install_os: false`, stop booting the node from the
network (fix the firmware boot order), then on nas01 remove the ACLs and
lun/backstore.

### Backup and restore

There is no backup role in YAIDAP: the LUN is a plain file on the NAS, so you
back it up like any file. What matters is **consistency** (a quiesced filesystem)
and **never writing the file while the target is serving it**.

The lab filesystem is XFS with `reflink=1`, so a snapshot of a 12 GiB LUN costs
**a few KB** (verified: ~24 KB for a 12 G reflink copy; each later write costs
only the bytes written). Use reflink copies rather than `cp` or `dd`.

**Take a snapshot (safe while the node runs):**

```bash
# nas01, as root. Name it per node: a mixed-up restore is easy to do.
mkdir -p /var/lib/iscsi-lun/backups
cp --reflink=always /var/lib/iscsi-lun/diskless0.img \
   /var/lib/iscsi-lun/backups/diskless0-$(date -u +%Y%m%dT%H%MZ).img
```

This is a **crash-consistent** snapshot, which is fine for a mostly-idle
non-critical node. If the node is doing writes you care about, quiesce first:

```bash
# on the node: flush and freeze the filesystem
sync; fsfreeze --freeze /          # ... take the snapshot ... then:
fsfreeze --unfreeze /
```

**Restore (must take the LUN away from the target first):**

```bash
# 1. stop serving the LUN; this CLOSES the backing file
targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/luns delete 0
targetcli /backstores/fileio delete <node>

# 2. swap the file (atomic rename, same directory)
mv /var/lib/iscsi-lun/<node>.img /var/lib/iscsi-lun/<node>.img.broken
mv /var/lib/iscsi-lun/backups/<node>-YYYYMMDDTHHMMZ.img /var/lib/iscsi-lun/<node>.img

# 3. re-create the backstore + LUN and persist
targetcli /backstores/fileio create <node> /var/lib/iscsi-lun/<node>.img 12G
targetcli /iscsi/iqn.2026-12.lab.local:nas01.<node>/tpg1/luns create \
  /backstores/fileio/<node>
targetcli saveconfig
```

Then reboot the node; it boots the restored LUN with no installer.

**Three ways this goes wrong** (all seen in testing):

1. **Copying over a live LUN.** `cp backup.img live.img` while the target is
   serving that file writes underneath a running filesystem. The node may
   survive a read-only glance and then corrupt on the next write, and
   `xfs_repair -n` can still report clean because only *metadata* is checked.
   Always delete the LUN + backstore first (step 1 above), which closes the file.
2. **Restoring the wrong node's backup.** The BIOS and UEFI LUNs have different
   layouts (biosboot vs ESP). A UEFI image restored onto a BIOS node leaves a
   zeroed MBR and the node loops at `Booting from SAN device 0x80`. Name backups
   per node and confirm before the `mv`:

   ```bash
   # firmware + hostname sanity check before restoring
   blkid -s TYPE -p /dev/... # or mount and read /etc/hostname
   ```

3. **Stopping the node while the target still has it open.** Do the `luns
   delete` first; the backstore delete will not free the file otherwise.

To verify a backup before trusting it, mount it read-only on nas01 and check
the OS is really there:

```bash
L=$(losetup -f --show -P backup.img)
mount -o ro,norecovery "$L"3 /mnt        # part 3 = /
cat /mnt/etc/hostname; ls /mnt/etc       # proof it is a real OS root
mount -o ro "$L"2 /mnt/boot              # part 2 = /boot (kernel + grub2)
ls /mnt/boot
umount /mnt/boot /mnt; losetup -d "$L"
```

(BIOS layout: part 1 = biosboot, 2 = /boot, 3 = /. UEFI layout: part 1 = ESP,
2 = /boot, 3 = /. So the numbers above hold for both.)

### Failure triage (what the boot logs tell you)

| Symptom | Where | Cause / next step |
|---|---|---|
| `No more network devices` then iPXE exits | iPXE | no DHCP lease — check `deny-unknown-clients` and that the host's **MAC** is in the snippet; also that `--limit` included it |
| `sanboot ... Error 0x7f22208e` | iPXE | log-in/session failed — ACL for the **iPXE** IQN, portal bound to the lab IP, LUN mapped |
| `Unable to locate Target IQN` | iPXE | the IQN has `[iqn]` brackets or is not the last URI field |
| boot hangs with no root | dracut | the kernel IQN has no ACL, or the portal is unreachable from the node |
| `Job dev-disk-by-uuid-...device/start running (7min / no limit)` | dracut | the hook did not get the LUN up; check it logged `iscsistart rc=0` and `YAIDAP: iscsi disk=` |
| installer reboots into the installer again | iPXE | the `%post` webhook did not strip the install block, or `install_os` is still `true` |
| `grub2-install: ... no BIOS Boot Partition` | installer `%post` | the LUN layout lost the `biosboot` partition (path A/B both add it) |
| `Input/output error` then `sanboot failed` loops, LUN looks fine | iPXE | a **stale session on the same IQN** (usually left by a bake or a previous boot). The target NOPIN-kills one of the two logins. Fix below. |
| loops at `Booting from SAN device 0x80`, MBR is all zeros | iPXE/GRUB | wrong image restored (e.g. a UEFI backup onto a BIOS node), or the file was overwritten while the target served it. See "Backup and restore". |

### Clearing a stale iSCSI session (NOPIN kill)

`Input/output error` in a sanboot loop even though the LUN is intact and the
ACLs are right almost always means **two logins are using the same initiator
IQN**: the real one and a stale one from a bake host, a previous boot, or an
earlier install. The target drops one of them with
`Did not receive response to NOPIN`.

Symptom in the target's kernel log (`dmesg` on nas01):

```
Did not receive response to NOPIN on CID: 0, failing connection for
I_T Nexus iqn.2026-12.lab.local:<node>-kernel.initiator,...
```

Clear it wherever the stale login lives — check **the node and the bake host**:

```bash
# on the machine that owns the stale login (nas01 for a bake, else the node)
iscsiadm -m session                       # what is logged in
iscsiadm -m node -u -T <target>           # log out
iscsiadm -m node -o delete -T <target>    # forget the node DB entry
```

On nas01 in particular, a bake leaves `/etc/iscsi/initiatorname.iscsi` set to
the **node's** kernel IQN and a node-DB entry. `bake-diskless.yml` logs out
when it finishes, but if a bake is interrupted, log out by hand:

```bash
iscsiadm -m node -u -T iqn.2026-12.lab.local:nas01.<node>
iscsiadm -m node -o delete -T iqn.2026-12.lab.local:nas01.<node>
```

Then reboot the node. It comes back on its own.

## How it boots

Both firmware types work, but the chain differs because GRUB has no iSCSI
driver — iPXE must expose the LUN as something the firmware can boot from.

```text
BIOS:  PXE ROM -> undionly.kpxe (iPXE) -> sanboot --drive 0x80
          -> iBFT + INT13 drive 0x80 -> GRUB (MBR, BIOS Boot Partition)
UEFI:  OVMF -> ipxe.efi -> sanboot --filename \EFI\BOOT\BOOTX64.EFI
          -> EFI block device + ACPI iBFT -> GRUB (ESP, --removable)
          -> kernel + initramfs
          -> YAIDAP dracut hook: static NIC address, iscsistart login,
             wait for the LUN, mount root
          -> multi-user
```

The guest firmware is selected by `legacy`:

* `legacy: true`  — BIOS (SeaBIOS): `pxe-e1000.rom`, `undionly.kpxe`,
  `sanboot --drive 0x80`, a 1 MiB BIOS Boot Partition, `grub2-install
  --target=i386-pc` (MBR).
* `legacy: false` — UEFI (OVMF): `efi-e1000.rom`, `ipxe.efi`,
  `sanboot --filename \EFI\BOOT\BOOTX64.EFI`, an EFI System Partition,
  `grub2-install --target=x86_64-efi --removable --no-nvram`.

Two independent logins are involved and that is intentional:

* **iPXE** logs in to fetch the bootloader (its own initiator IQN).
* **The kernel hook** logs in again to mount root (a different initiator IQN).

They must use **different IQNs**. If they share one, the target sees a second
session for the same I_T nexus, NOPIN-kills the first, and the boot hangs.

## Inventory contract

```yaml
# host_vars/<node>.yml
boot_mode: iscsi            # default is local-disk
iscsi_boot:
  enabled: true
  portal: 172.16.10.7
  port: 3260
  target: iqn.2026-12.lab.local:nas01.diskless
  lun: 0
  tpgt: 1
  initiator: iqn.2026-12.lab.local:<node>-kernel.initiator
  iosxe_initiator: iqn.2026-12.lab.local:<node>-ipxe.initiator
  node_ip: 172.16.10.8      # static; no DHCP dependency at boot
  gateway: 172.16.10.1
  prefix: 24
  root_part: 3    # BIOS: biosboot(1), /boot(2), /(3). UEFI: ESP(1), /boot(2), /(3)
  # Canonical LUN identity, used for ignoredisk/clearpart/part --ondisk.
  # Defaults to ip-<portal>:<port>-iscsi-<target>-lun-<n>; override only if
  # your target is reached over a different path.
  disk_ref: ip-172.16.10.7:3260-iscsi-iqn.2026-12.lab.local:nas01.diskless-lun-0
```

`legacy` picks the firmware: `true` for BIOS, `false` for UEFI (see "How it
boots"). Keep one `legacy` value per host; the kickstart partitions, `%post`
GRUB install, iPXE script and NIC ROM all branch on it.

Do **not** declare a `disks[]` entry with `bootdisk: true` when
`boot_mode: iscsi`. `validate-all.yml` rejects that combination, along with a
missing `portal`, `target` or `initiator`.

### A node with a local disk (e.g. a Ceph OSD)

An iSCSI-root node can **still have local disks**. Only the LUN is the OS
disk; any other disk is passed through untouched for the workload to claim
(Ceph OSD, scratch, monitoring data). Declare it without `bootdisk`:

```yaml
boot_mode: iscsi
disks:
  - name: osd1
    disk: disk/by-id/ata-TOSHIBA_HDWG11A_12345
    bootdisk: false        # NOT the OS disk; YAIDAP never formats it
    size: 1024
```

YAIDAP guarantees three things here, and they are why the LUN is addressed by
**`by-path`, never `sda`**:

1. **`ignoredisk --only-use=<by-path>`** — Anaconda cannot select the local
   disk as an install target, even if it enumerates first.
2. **`%pre` wipes the LUN only** — it resolves the by-path link (falling back
   to `TRAN=iscsi`), so a local disk can never be the wipe target.
3. **`clearpart`/`part --ondisk` use the by-path link** — the OS lands on the
   LUN regardless of whether it comes up as `sda` or `sdb`.

**Do not** let a workload slap a filesystem on a bare `/dev/sdX`. Use the
stable path so the OSD stays bound to the same disk across reboots:

```bash
ceph-volume lvm create --bluestore \
  --data /dev/disk/by-id/ata-TOSHIBA_HDWG11A_12345
```

If the local disk previously held another OS, YAIDAP leaves it alone; wipe it
yourself once the node boots (e.g. `wipefs -a` + `sgdisk --zap-all` on the
by-id path) before handing it to Ceph.

## Target side notes

Command recipes are in "Preconditions" above. Two rules matter:

* The portal must be bound to the **lab IP only** (`172.16.10.7:3260`), never
  the provider/mgmt address.
* `target.service` must be enabled, or the LUN does not come back after a NAS
  reboot and every diskless node fails to boot.

## Why not dracut's built-in iSCSI support

Each of these is a real failure observed on Rocky/RHEL 10, not theory:

| Problem | Symptom |
|---|---|
| `40network` depends on `network-legacy`, which is not packaged | `dracut: Module 'iscsi' cannot be installed` |
| `network-manager` is the only backend; its initrd unit never settles | boot hangs at `nm-wait-online-initrd`, `rd.break` never fires |
| `95iscsi` needs a writable `/var/lib/iscsi` node DB | `iSCSI database failure`, rc=6 |
| `instmods iscsi_tcp` silently drops the module | `can not create NETLINK_ISCSI socket [Protocol not supported]` |
| `nm` renames the NIC (`eth0` -> `ens1`) | static `ip=` never matches |

So YAIDAP ships its own dracut module (`91yaidap-iscsiboot`) that owns the boot:
it brings the NIC up statically, loads the iSCSI netlink transport by path,
starts `iscsid` directly, logs in with `iscsistart` (no node DB), waits for the
LUN, and mounts root.

## Gotchas worth knowing

* **BLS entries, not `grub.cfg`.** GRUB boots `/boot/loader/entries/*.conf`
  via `blscfg`. Editing `/etc/default/grub` and running `grub2-mkconfig` does
  **not** change what boots. The `%post` block edits the BLS entry directly.
* **fstab must not have swap on the LUN**, and root needs `_netdev`, or boot
  waits forever on a device that appears late.
* **`iscsistart -g` is the TPGT (usually `1`), not the LUN.** `-d` is debug
  level, not a device number.
* **iPXE does not strip `[iqn]` brackets** — they arrive inside the IQN and the
  target answers "Unable to locate Target IQN". Pass the IQN as the *last*
  positional field of the URI instead.
* **Rocky 10's QEMU has no `iscsi` block driver** and `libiscsi` is not
  packaged. libvirt cannot attach an iSCSI LUN with
  `<disk type='network' protocol='iscsi'>`. Boot it with iPXE (`sanboot`) or
  pass the host's `/dev/sdX` through. This does not affect real notebooks.
* **The dracut hook must create `/dev/disk/by-uuid/<root>` itself.** The
  iscsi device appears *after* udev has already processed its uevents, so
  systemd's `dev-disk-by-uuid-<root>.device` unit (which `sysroot.mount`
  Requires) never activates and the boot blocks on it forever. The hook runs
  `udevadm trigger --action=add --settle` and then symlinks the LUN partition
  itself. Symptom: `Job dev-disk-by-uuid-...device/start running (7min / no
  limit)` even though the hook logged `mounted /dev/sdaN`.
* **UEFI needs `grub2-install --force`** on Rocky 10 whether or not Secure Boot
  is used; without it grub2-install refuses ("should not be used for EFI
  platforms"). Secure Boot must also be off (`<firmware><feature
  enabled='no' name='secure-boot'/></firmware>`), because iPXE chainloads the
  unsigned GRUB from the LUN.
* **UEFI libvirt guests must be `q35`.** The OVMF firmware descriptors on
  Rocky 10 only target `pc-q35-*`; an i440fx guest fails with "Unable to find
  'efi' firmware". The q35 machine also rejects the i440fx PCI topology, so
  the domain XML skips the explicit USB/PCI controllers for UEFI.
* **iPXE install scripts need `#INSTALL_START`/`#INSTALL_END`.** Like PXELinux
  and GRUB profiles, the `%post` webhook strips that block after a successful
  install. Without the markers (or without the kickstart calling the webhook
  with `path=boot-<host>.ipxe`) the node reinstalls on every reboot.
* **The dracut hook is rendered per host, never `run_once`.** It embeds that
  host's target IQN, initiator and node IP. A single shared file rendered from
  the first host in the play gives every other iSCSI node the first node's
  target — with two diskless nodes they both log into the same LUN and the
  second boots the first one's root filesystem. The helper files are
  `yaidap-iscsi-root-<host>.sh` / `yaidap-module-setup-<host>.sh`.

## How bake mode works internally

The usage is in "B. Bake on the NAS" above. This section is only the mechanics,
for when something goes wrong.

1. Logs the bake host into the target as the node's **kernel IQN** and resolves
   the LUN by-path link. Rocky 10's QEMU has no iSCSI block driver, so the host
   `/dev/sdX` is passed through to the throwaway VM.
2. Boots the VM with `--location http://<tempxe>/<os>/` and the LUN as a virtio
   disk, using a kickstart rendered with `bake_mode: true`.
3. Waits for Anaconda to power off, then checks the LUN root partition.

Baking is **additive**: `bake_mode` defaults to `false` and every bake-only
branch is gated on it. With it off the rendered kickstart is byte-identical to
the normal one (only the salted password hashes differ).

Three things differ from a normal install, all handled automatically:

| Problem when baking | Handling |
|---|---|
| The LUN is a virtio disk, not an iSCSI by-path device | `bake_target_disk` (default `/dev/vda`) replaces the by-path selector in `ignoredisk`/`clearpart`/`part` |
| dracut's `hostonly="yes"` would pack only the builder's NIC | `hostonly="no"` **plus** an explicit `force_drivers` NIC list (`r8169`, `e1000e`, `igb`, `virtio_net`, …) |
| Anaconda keys the NM profile to the builder's interface name | profile rewritten to match the node's **MAC** |

The `%post` **fails the bake** rather than shipping an unbootable disk: it
installs `iscsi-initiator-utils` (nothing else pulls it in during a bake), and
then verifies the initramfs contains `iscsistart`, `iscsid`, the iSCSI hook and
the physical NIC drivers.

Verified end to end: a baked LUN cold-boots unattended to `login:` twice with
its network configured from the MAC-matched profile.

## Lab reference implementation

Two working examples live on `virt03`, each with its own target/LUN on `nas01`
so they never share a writable disk:

* `inventory/homelab/host_vars/diskless-vm.yml` — **BIOS** (`legacy: true`).
* `inventory/homelab/host_vars/diskless-vm-uefi.yml` — **UEFI** (`legacy:
  false`), target `iqn.2026-12.lab.local:nas01.diskless-uefi`.

Both are libvirt guests with an emulated e1000 and no firmware iSCSI option
ROM, which is the *worst* case (real notebooks usually have a better NIC ROM),
so real hardware is easier. Both have been verified to cold-boot unattended to
`login:` twice in a row.

To create/reinstall one:

```bash
# one-time per host: create the domain, then arm the install
ansible-playbook playbooks/provision-vms.yml --limit diskless-vm-uefi \
  --tags create -e yaidap_recreate=true
ansible-playbook playbooks/configure-tempxe.yml --limit diskless-vm,diskless-vm-uefi \
  --tags configure_tempxe,tempxe_stop,tempxe_start -e tempxe_confirm=true \
  -e cloudinit_password=... -e install_os=true
```

`install_os` is a per-host variable; the arming above re-renders
`boot-<host>.ipxe`. Use `--limit diskless-vm,diskless-vm-uefi` together so
TempXE does not prune the other host's DHCP snippet (the lab uses
`deny unknown-clients`).

Measured over 1 GbE: ~77-95 MB/s write, ~50 MB/s first-touch read. Fine for a
few nodes; not for I/O-heavy workloads, and there is no multipath.
