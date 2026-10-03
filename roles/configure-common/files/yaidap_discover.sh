#!/usr/bin/env bash
# YAIDAP portable hardware discovery collector.
# Usage: yaidap_discover.sh <output_dir>
# Writes raw dumps plus notes.json (non-inventory hardware details).
set -u

OUT_DIR="${1:-/tmp/yaidap-discovery}"
mkdir -p "${OUT_DIR}"

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if [ -z "${YAIDAP_NIC_SUPPORT_JSON:-}" ]; then
  for cand in \
    "${SCRIPT_DIR}/http-iso-nic-support.json" \
    "${OUT_DIR}/http-iso-nic-support.json" \
    /tmp/http-iso-nic-support.json
  do
    if [ -f "${cand}" ]; then
      YAIDAP_NIC_SUPPORT_JSON="${cand}"
      break
    fi
  done
fi
export YAIDAP_NIC_SUPPORT_JSON="${YAIDAP_NIC_SUPPORT_JSON:-}"

have() { command -v "$1" >/dev/null 2>&1; }

read_sys() {
  local path="$1"
  if [ -r "${path}" ]; then
    tr -d '\0' < "${path}" | head -n 1 | sed 's/[[:space:]]*$//'
  fi
}

json_escape() {
  # Minimal JSON string escape for shell-collected values.
  printf '%s' "$1" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()), end="")' 2>/dev/null \
    || printf '"%s"' "$(printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g; s/	/\\t/g')"
}

echo "yaidap-discover" > "${OUT_DIR}/collector.txt"
date -u +%Y-%m-%dT%H:%M:%SZ > "${OUT_DIR}/collected_at"
uname -a > "${OUT_DIR}/uname.txt" 2>/dev/null || true
cat /proc/cmdline > "${OUT_DIR}/kernel_cmdline.txt" 2>/dev/null || true
cat /proc/meminfo > "${OUT_DIR}/meminfo.txt" 2>/dev/null || true
cat /proc/cpuinfo > "${OUT_DIR}/cpuinfo.txt" 2>/dev/null || true

if have lscpu; then
  lscpu > "${OUT_DIR}/lscpu.txt" 2>/dev/null || true
  lscpu -J > "${OUT_DIR}/lscpu.json" 2>/dev/null || true
fi

# DMI / SMBIOS
for f in \
  sys_vendor product_name product_version product_serial product_uuid \
  chassis_vendor chassis_type chassis_version chassis_serial \
  board_vendor board_name board_version board_serial board_asset_tag \
  bios_vendor bios_version bios_date
do
  if [ -r "/sys/class/dmi/id/${f}" ]; then
    read_sys "/sys/class/dmi/id/${f}" > "${OUT_DIR}/dmi_${f}.txt"
  fi
done

if have dmidecode; then
  dmidecode > "${OUT_DIR}/dmidecode.txt" 2>/dev/null || true
  dmidecode -t system > "${OUT_DIR}/dmidecode_system.txt" 2>/dev/null || true
  dmidecode -t baseboard > "${OUT_DIR}/dmidecode_baseboard.txt" 2>/dev/null || true
  dmidecode -t processor > "${OUT_DIR}/dmidecode_processor.txt" 2>/dev/null || true
  dmidecode -t memory > "${OUT_DIR}/dmidecode_memory.txt" 2>/dev/null || true
  dmidecode -t bios > "${OUT_DIR}/dmidecode_bios.txt" 2>/dev/null || true
fi

# Network
if have ip; then
  ip -j link > "${OUT_DIR}/ip_link.json" 2>/dev/null || ip link > "${OUT_DIR}/ip_link.txt" 2>/dev/null || true
  ip -j addr > "${OUT_DIR}/ip_addr.json" 2>/dev/null || ip addr > "${OUT_DIR}/ip_addr.txt" 2>/dev/null || true
fi

# Block devices (include vendor/manufacturer fields when lsblk supports them)
if have lsblk; then
  lsblk -OJ > "${OUT_DIR}/lsblk.json" 2>/dev/null \
    || lsblk -J -b -o NAME,PATH,TYPE,SIZE,MODEL,SERIAL,WWN,ROTA,TRAN,VENDOR,REV > "${OUT_DIR}/lsblk.json" 2>/dev/null \
    || lsblk > "${OUT_DIR}/lsblk.txt" 2>/dev/null || true
  lsblk -J -b -o NAME,PATH,TYPE,SIZE,MODEL,SERIAL,WWN,ROTA,TRAN,VENDOR,REV > "${OUT_DIR}/lsblk_disks.json" 2>/dev/null || true
fi
ls -l /dev/disk/by-id > "${OUT_DIR}/disk_by_id.txt" 2>/dev/null || true
ls -l /dev/disk/by-path > "${OUT_DIR}/disk_by_path.txt" 2>/dev/null || true

# Per-disk sysfs vendor/model/serial enrichment
: > "${OUT_DIR}/disk_sysfs.txt"
for disk in /sys/block/*; do
  [ -e "${disk}" ] || continue
  name="$(basename "${disk}")"
  case "${name}" in
    loop*|ram*|fd*|sr*|dm-*|md*|zram*) continue ;;
  esac
  vendor="$(read_sys "${disk}/device/vendor" 2>/dev/null || true)"
  model="$(read_sys "${disk}/device/model" 2>/dev/null || true)"
  serial="$(read_sys "${disk}/device/serial" 2>/dev/null || true)"
  rev="$(read_sys "${disk}/device/rev" 2>/dev/null || true)"
  size="$(read_sys "${disk}/size" 2>/dev/null || true)"
  printf 'name=%s vendor=%s model=%s serial=%s rev=%s sectors=%s\n' \
    "${name}" "${vendor:-}" "${model:-}" "${serial:-}" "${rev:-}" "${size:-}" >> "${OUT_DIR}/disk_sysfs.txt"
done

# PCI / GPU
if have lspci; then
  lspci -Dnn > "${OUT_DIR}/lspci.txt" 2>/dev/null || true
  lspci -Dnnk > "${OUT_DIR}/lspci_nnk.txt" 2>/dev/null || true
  lspci -Dnnmm > "${OUT_DIR}/lspci_mm.txt" 2>/dev/null || true
  lspci -Dnn | grep -Ei 'VGA compatible controller|3D controller|Display controller' \
    > "${OUT_DIR}/gpu_pci_overview.txt" 2>/dev/null || true
else
  echo "lspci-not-found" > "${OUT_DIR}/lspci.txt"
fi

lsmod > "${OUT_DIR}/lsmod.txt" 2>/dev/null || true
lsmod 2>/dev/null | grep -Ei '^(nvidia|nouveau|amdgpu|radeon|i915|vfio|vfio_pci|vfio_iommu_type1)' \
  > "${OUT_DIR}/gpu_related_modules.txt" 2>/dev/null || true

if have nvidia-smi; then
  nvidia-smi -L > "${OUT_DIR}/nvidia_smi_list.txt" 2>/dev/null || true
  nvidia-smi --query-gpu=name,pci.bus_id,uuid,driver_version,memory.total --format=csv,noheader \
    > "${OUT_DIR}/nvidia_smi_query.csv" 2>/dev/null || true
fi

# IOMMU groups
if [ -d /sys/kernel/iommu_groups ]; then
  find /sys/kernel/iommu_groups -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sort > "${OUT_DIR}/iommu_groups.txt" || true
  : > "${OUT_DIR}/iommu_group_members.txt"
  if [ -s "${OUT_DIR}/iommu_groups.txt" ]; then
    while IFS= read -r grp; do
      grp_name="$(basename "${grp}")"
      for dev_link in "${grp}"/devices/*; do
        [ -e "${dev_link}" ] || continue
        dev="$(basename "${dev_link}")"
        desc=""
        if have lspci; then
          desc="$(lspci -Dnn -s "${dev}" 2>/dev/null || true)"
        fi
        printf 'group=%s device=%s desc=%s\n' "${grp_name}" "${dev}" "${desc}" >> "${OUT_DIR}/iommu_group_members.txt"
      done
    done < "${OUT_DIR}/iommu_groups.txt"
  fi
fi

: > "${OUT_DIR}/pci_driver_state.txt"
for dev_path in /sys/bus/pci/devices/*; do
  [ -e "${dev_path}" ] || continue
  dev="$(basename "${dev_path}")"
  vendor="$(read_sys "${dev_path}/vendor" || true)"
  device="$(read_sys "${dev_path}/device" || true)"
  class="$(read_sys "${dev_path}/class" || true)"
  driver="none"
  if [ -L "${dev_path}/driver" ]; then
    driver="$(basename "$(readlink -f "${dev_path}/driver")")"
  fi
  iommu_group="missing"
  if [ -L "${dev_path}/iommu_group" ]; then
    iommu_group="$(basename "$(readlink -f "${dev_path}/iommu_group")")"
  fi
  desc=""
  if have lspci; then
    desc="$(lspci -Dnn -s "${dev}" 2>/dev/null || true)"
  fi
  printf 'device=%s vendor=%s device_id=%s class=%s driver=%s iommu_group=%s desc=%s\n' \
    "${dev}" "${vendor}" "${device}" "${class}" "${driver}" "${iommu_group}" "${desc}" >> "${OUT_DIR}/pci_driver_state.txt"
done

# Build notes.json with Python when available (preferred), else minimal shell JSON.
if have python3; then
  python3 - <<'PY' "${OUT_DIR}"
import json, os, re, sys
from pathlib import Path

out = Path(sys.argv[1])

def read_text(name, default=""):
    p = out / name
    if not p.exists():
        return default
    try:
        return p.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return default

def read_one(name):
    return read_text(name).splitlines()[0].strip() if read_text(name) else ""

notes = {
    "collector": "yaidap_discover",
    "collected_at": read_one("collected_at"),
    "system": {
        "vendor": read_one("dmi_sys_vendor"),
        "product_name": read_one("dmi_product_name"),
        "product_version": read_one("dmi_product_version"),
        "serial": read_one("dmi_product_serial"),
        "uuid": read_one("dmi_product_uuid"),
        "chassis_vendor": read_one("dmi_chassis_vendor"),
        "chassis_type": read_one("dmi_chassis_type"),
    },
    "motherboard": {
        "vendor": read_one("dmi_board_vendor"),
        "name": read_one("dmi_board_name"),
        "version": read_one("dmi_board_version"),
        "serial": read_one("dmi_board_serial"),
        "asset_tag": read_one("dmi_board_asset_tag"),
    },
    "bios": {
        "vendor": read_one("dmi_bios_vendor"),
        "version": read_one("dmi_bios_version"),
        "date": read_one("dmi_bios_date"),
    },
    "cpu": {},
    "memory": {"total_kib": None, "modules": []},
    "disks": [],
    "gpus": [],
    "nics": [],
    "uname": read_one("uname.txt"),
}

# CPU from lscpu text
cpu = {}
for line in read_text("lscpu.txt").splitlines():
    if ":" not in line:
        continue
    k, v = [x.strip() for x in line.split(":", 1)]
    key = k.lower()
    if key in ("model name", "bios model name"):
        cpu["model"] = v
    elif key in ("vendor id", "bios vendor"):
        cpu["vendor"] = v
    elif key == "socket(s)":
        cpu["sockets"] = v
    elif key == "core(s) per socket":
        cpu["cores_per_socket"] = v
    elif key == "thread(s) per core":
        cpu["threads_per_core"] = v
    elif key == "cpu(s)":
        cpu["logical_cpus"] = v
    elif key == "architecture":
        cpu["architecture"] = v
    elif key == "cpu max mhz":
        cpu["max_mhz"] = v
    elif key == "hypervisor vendor":
        cpu["hypervisor"] = v
notes["cpu"] = cpu

# Prefer dmidecode for system/board/bios when sysfs DMI nodes are empty
# (common on some VMs / locked-down hosts).
def dmi_kv(text):
    data = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        data[k.lower()] = v
    return data

sys_dmi = dmi_kv(read_text("dmidecode_system.txt"))
board_dmi = dmi_kv(read_text("dmidecode_baseboard.txt"))
bios_dmi = dmi_kv(read_text("dmidecode_bios.txt"))

def fill(dst, key, *candidates):
    if dst.get(key):
        return
    for cand in candidates:
        if cand and cand.lower() not in ("not specified", "none", "default string", "to be filled by o.e.m."):
            dst[key] = cand
            return

fill(notes["system"], "vendor", sys_dmi.get("manufacturer"), sys_dmi.get("vendor"))
fill(notes["system"], "product_name", sys_dmi.get("product name"))
fill(notes["system"], "product_version", sys_dmi.get("version"))
fill(notes["system"], "serial", sys_dmi.get("serial number"))
fill(notes["system"], "uuid", sys_dmi.get("uuid"))
fill(notes["motherboard"], "vendor", board_dmi.get("manufacturer"))
fill(notes["motherboard"], "name", board_dmi.get("product name"))
fill(notes["motherboard"], "version", board_dmi.get("version"))
fill(notes["motherboard"], "serial", board_dmi.get("serial number"))
fill(notes["motherboard"], "asset_tag", board_dmi.get("asset tag"))
fill(notes["bios"], "vendor", bios_dmi.get("vendor"))
fill(notes["bios"], "version", bios_dmi.get("version"), bios_dmi.get("bios revision"))
fill(notes["bios"], "date", bios_dmi.get("release date"))

# Memory total
for line in read_text("meminfo.txt").splitlines():
    if line.startswith("MemTotal:"):
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            notes["memory"]["total_kib"] = int(parts[1])
        break

# Memory modules from dmidecode -t memory
modules = []
block = {}
for line in read_text("dmidecode_memory.txt").splitlines():
    if line.startswith("Memory Device"):
        if block.get("size") and block.get("size").lower() not in ("no module installed", "not provided"):
            modules.append(block)
        block = {}
        continue
    if ":" not in line:
        continue
    k, v = [x.strip() for x in line.split(":", 1)]
    kl = k.lower()
    if kl == "size":
        block["size"] = v
    elif kl == "manufacturer":
        block["manufacturer"] = v
    elif kl == "serial number":
        block["serial"] = v
    elif kl == "part number":
        block["part_number"] = v
    elif kl == "type":
        block["type"] = v
    elif kl == "speed":
        block["speed"] = v
    elif kl == "locator":
        block["locator"] = v
if block.get("size") and block.get("size").lower() not in ("no module installed", "not provided"):
    modules.append(block)
notes["memory"]["modules"] = modules

# Disks from lsblk json + sysfs
disk_sysfs = {}
for line in read_text("disk_sysfs.txt").splitlines():
    fields = dict(re.findall(r"(\w+)=([^\s]*)", line))
    if fields.get("name"):
        disk_sysfs[fields["name"]] = fields

lsblk_raw = read_text("lsblk_disks.json") or read_text("lsblk.json")
disks = []


def is_inventory_disk(name: str) -> bool:
    """Physical/block storage candidates only — skip zram, loop, optical, dm, md."""
    n = (name or "").strip().lower()
    if not n:
        return False
    skip_prefixes = ("zram", "loop", "ram", "fd", "dm-", "md", "sr")
    return not n.startswith(skip_prefixes)


try:
    payload = json.loads(lsblk_raw) if lsblk_raw else {}
    for dev in payload.get("blockdevices", []):
        if (dev.get("type") or "").lower() != "disk":
            continue
        name = dev.get("name") or ""
        if not is_inventory_disk(name):
            continue
        extra = disk_sysfs.get(name, {})
        size_raw = dev.get("size")
        if isinstance(size_raw, int):
            size_bytes = size_raw
        elif str(size_raw or "").isdigit():
            size_bytes = int(size_raw)
        else:
            size_bytes = None
        disks.append({
            "name": name,
            "path": dev.get("path") or f"/dev/{name}",
            "size_bytes": size_bytes,
            "model": (dev.get("model") or extra.get("model") or "").strip(),
            "serial": (dev.get("serial") or extra.get("serial") or "").strip(),
            "vendor": (dev.get("vendor") or extra.get("vendor") or "").strip(),
            "wwn": (dev.get("wwn") or "").strip() if isinstance(dev.get("wwn"), str) else (dev.get("wwn") or ""),
            "tran": dev.get("tran") or "",
            "rota": dev.get("rota"),
            "rev": (dev.get("rev") or extra.get("rev") or "").strip(),
        })
except Exception:
    for name, extra in disk_sysfs.items():
        if not is_inventory_disk(name):
            continue
        disks.append({
            "name": name,
            "path": f"/dev/{name}",
            "size_bytes": None,
            "model": extra.get("model", ""),
            "serial": extra.get("serial", ""),
            "vendor": extra.get("vendor", ""),
            "wwn": "",
            "tran": "",
            "rota": None,
            "rev": extra.get("rev", ""),
        })
notes["disks"] = disks

# Map kernel block names to stable /dev/disk/by-id identifiers.
by_id_for_kernel: dict[str, list[str]] = {}
for line in read_text("disk_by_id.txt").splitlines():
    m = re.search(r" (\S+) -> \.\./\.\./(\S+)$", line)
    if not m:
        continue
    id_name, kernel = m.group(1), m.group(2)
    if "-part" in id_name:
        continue
    by_id_for_kernel.setdefault(kernel, []).append(id_name)


def pick_disk_by_id(kernel: str) -> str:
    ids = by_id_for_kernel.get(kernel, [])
    if not ids:
        return ""
    for prefix in ("ata-", "nvme-", "scsi-", "wwn-"):
        for ident in sorted(ids):
            if ident.startswith(prefix):
                return f"disk/by-id/{ident}"
    return f"disk/by-id/{sorted(ids)[0]}"


for disk in notes["disks"]:
    disk["by_id"] = pick_disk_by_id(disk.get("name") or "")
    if disk["by_id"]:
        disk["inventory_disk"] = disk["by_id"]
    else:
        disk["inventory_disk"] = disk.get("name") or ""

# GPUs from lspci overview + driver state
gpus = []
gpu_lines = read_text("gpu_pci_overview.txt").splitlines()
driver_map = {}
for line in read_text("pci_driver_state.txt").splitlines():
    fields = dict(re.findall(r"(\w+)=([^\s]*)", line))
    # desc may contain spaces; recover from original line
    m = re.match(r"device=(\S+).*?driver=(\S+).*?desc=(.*)$", line)
    if m:
        driver_map[m.group(1)] = {"driver": m.group(2), "desc": m.group(3).strip()}

for line in gpu_lines:
    # 0000:01:00.0 VGA compatible controller [0300]: NVIDIA Corporation ... [10de:1b80]
    m = re.match(r"^(\S+)\s+(.*?)\s+\[([0-9a-f]{4}):([0-9a-f]{4})\]", line, re.I)
    pci = ""
    vendor_id = ""
    device_id = ""
    desc = line
    if m:
        pci, desc, vendor_id, device_id = m.group(1), m.group(2), m.group(3).lower(), m.group(4).lower()
    vendor_name = "unknown"
    desc_l = desc.lower()
    vendor_map = {
        "10de": "NVIDIA",
        "1002": "AMD",
        "8086": "Intel",
        "1234": "Bochs/QEMU",
        "1af4": "Red Hat (virtio)",
        "15ad": "VMware",
        "1414": "Microsoft",
    }
    if vendor_id in vendor_map:
        vendor_name = vendor_map[vendor_id]
    elif "nvidia" in desc_l:
        vendor_name = "NVIDIA"
    elif "amd" in desc_l or "ati" in desc_l:
        vendor_name = "AMD"
    elif "intel" in desc_l:
        vendor_name = "Intel"
    elif "bochs" in desc_l or "qemu" in desc_l or "virtio" in desc_l:
        vendor_name = "Bochs/QEMU"
    st = driver_map.get(pci, {})
    gpus.append({
        "pci": pci,
        "vendor_id": vendor_id,
        "device_id": device_id,
        "vendor_name": vendor_name,
        "description": desc.strip(),
        "driver": st.get("driver", ""),
        "lspci": line,
    })
notes["gpus"] = gpus

# NICs from ip -j link (physical only — skip bridges/bonds/vnet/dummy/etc.)
nics = []
try:
    links = json.loads(read_text("ip_link.json") or "[]")
    for link in links:
        ifname = link.get("ifname") or ""
        if ifname in ("", "lo"):
            continue
        sys_path = f"/sys/class/net/{ifname}"
        try:
            target = os.readlink(sys_path)
        except OSError:
            continue
        if "virtual" in target:
            continue
        addr = link.get("address") or ""
        if not addr or addr == "00:00:00:00:00:00":
            continue

        nic = {
            "ifname": ifname,
            "mac_address": addr.upper(),
            "operstate": link.get("operstate") or "",
            "mtu": link.get("mtu"),
            "driver": "",
            "bus": "unknown",
            "pci": "",
            "vendor_id": "",
            "device_id": "",
            "chipset": "",
        }
        dev = Path(sys_path) / "device"
        driver_link = dev / "driver"
        if driver_link.is_symlink() or driver_link.exists():
            try:
                nic["driver"] = Path(os.readlink(str(driver_link))).name
            except OSError:
                try:
                    nic["driver"] = Path(os.path.realpath(str(driver_link))).name
                except OSError:
                    pass

        vendor = ""
        device = ""
        modalias = ""
        malias_path = dev / "modalias"
        if malias_path.is_file():
            try:
                modalias = malias_path.read_text(errors="replace").strip()
            except OSError:
                modalias = ""
        pci_m = re.match(r"pci:v0000([0-9A-Fa-f]{4})d0000([0-9A-Fa-f]{4})", modalias)
        usb_m = re.match(r"usb:v([0-9A-Fa-f]{4})p([0-9A-Fa-f]{4})", modalias) or \
            re.match(r"usb:v([0-9A-Fa-f]{4})d([0-9A-Fa-f]{4})", modalias)
        if pci_m:
            vendor, device = pci_m.group(1).lower(), pci_m.group(2).lower()
            nic["bus"] = "pci"
            try:
                nic["pci"] = Path(os.path.realpath(str(dev))).name
            except OSError:
                nic["pci"] = ""
        elif usb_m:
            vendor, device = usb_m.group(1).lower(), usb_m.group(2).lower()
            nic["bus"] = "usb"
        else:
            pci_vendor = dev / "vendor"
            pci_device = dev / "device"
            usb_vendor = dev / "idVendor"
            usb_device = dev / "idProduct"
            parent = dev.parent
            if not usb_vendor.is_file() and (parent / "idVendor").is_file():
                usb_vendor = parent / "idVendor"
                usb_device = parent / "idProduct"
            if pci_vendor.is_file() and pci_device.is_file():
                vendor = (pci_vendor.read_text(errors="replace").strip().lower().replace("0x", ""))
                device = (pci_device.read_text(errors="replace").strip().lower().replace("0x", ""))
                nic["bus"] = "pci"
                try:
                    nic["pci"] = Path(os.path.realpath(str(dev))).name
                except OSError:
                    nic["pci"] = ""
            elif usb_vendor.is_file() and usb_device.is_file():
                vendor = usb_vendor.read_text(errors="replace").strip().lower()
                device = usb_device.read_text(errors="replace").strip().lower()
                nic["bus"] = "usb"
        if vendor and device:
            nic["vendor_id"] = vendor
            nic["device_id"] = device
            nic["chipset"] = f"{vendor}:{device}"
        nics.append(nic)
except Exception:
    pass
notes["nics"] = nics

catalog = {}
cat_path = os.environ.get("YAIDAP_NIC_SUPPORT_JSON") or ""
if cat_path and Path(cat_path).is_file():
    try:
        catalog = json.loads(Path(cat_path).read_text(encoding="utf-8"))
    except Exception:
        catalog = {}

pci_ids = {k.lower(): v for k, v in (catalog.get("pci_ids") or {}).items()}
usb_ids = {k.lower(): v for k, v in (catalog.get("usb_ids") or {}).items()}
modules = set(catalog.get("modules") or [])
builtin = set(catalog.get("builtin_modules") or [])
fw_by_mod = catalog.get("firmware_by_module") or {}

def annotate_nic(nic):
    chipset = (nic.get("chipset") or "").lower()
    driver = nic.get("driver") or ""
    bus = nic.get("bus") or ""
    module = ""
    reason = "not in HTTP-ISO initrd catalog"
    if driver in modules or driver in builtin:
        module = driver
        reason = "bound_driver"
    elif bus == "usb" and chipset in usb_ids:
        module = usb_ids[chipset]
        reason = "usb_id"
    elif chipset in pci_ids:
        module = pci_ids[chipset]
        reason = "pci_id"
    supported = bool(module) and (module in modules or module in builtin or module in fw_by_mod)
    if driver.lower().startswith("iwlwifi") or driver.lower().startswith("ath") or driver.lower().startswith("rtw"):
        supported = False
        module = driver
        reason = "wireless_not_used_for_pxe"
    nic["http_iso_initrd"] = {
        "supported": supported,
        "module": module,
        "firmware_dir": fw_by_mod.get(module, ""),
        "reason": reason if module else "chipset not in HTTP-ISO initrd catalog",
    }
    return nic

if catalog:
    notes["nics"] = [annotate_nic(n) for n in notes["nics"]]
    unsupported = [n for n in notes["nics"] if not ((n.get("http_iso_initrd") or {}).get("supported"))]
    notes["http_iso_nic_check"] = {
        "catalog_version": catalog.get("version"),
        "catalog_kernel": catalog.get("source_kernel"),
        "ok": len(unsupported) == 0,
        "supported": [
            {
                "ifname": n.get("ifname"),
                "chipset": n.get("chipset"),
                "driver": n.get("driver"),
                "module": (n.get("http_iso_initrd") or {}).get("module"),
            }
            for n in notes["nics"] if (n.get("http_iso_initrd") or {}).get("supported")
        ],
        "unsupported": [
            {
                "ifname": n.get("ifname"),
                "chipset": n.get("chipset"),
                "driver": n.get("driver"),
                "reason": (n.get("http_iso_initrd") or {}).get("reason"),
            }
            for n in unsupported
        ],
    }
else:
    notes["http_iso_nic_check"] = {
        "ok": None,
        "error": "catalog-not-found",
        "supported": [],
        "unsupported": [],
    }

(out / "notes.json").write_text(json.dumps(notes, indent=2, sort_keys=False) + "\n", encoding="utf-8")
print(f"wrote {out / 'notes.json'}")
PY
else
  echo '{"collector":"yaidap_discover","error":"python3-not-found"}' > "${OUT_DIR}/notes.json"
fi

exit 0
