# Example inventory — network setups

Sanitized starter hosts. Copy this tree and replace MACs/IPs/keys.

**End-to-end demo:** [lab-provisioning.md](../../docs/lab-provisioning.md) walks
from empty inventory through discovery, OS install, prepare, demo guests,
lab-gpu01 GPU soak, and cleanup (`inventory/demo/`, controller **bck**). Phase YAML:
[`inventory/demo/examples/`](../demo/examples/). This `example/` tree is the
sanitized schema contract (`hv01`, dual-L1, bond).

| Host | Role | Network pattern |
|---|---|---|
| `hv01` | Hypervisor | **Classic trunk** — one NIC, untagged `mgmt_nw` + tagged `lab_nw` |
| `hv-dual-l1` | Hypervisor | **Same L3, different L1** — trunk (tagged `lab_nw`) + access NIC (untagged `lab_nw`) |
| `hv-bond` | Hypervisor | **Bond** — mgmt on `n0p0`; `lab_nw` on active-backup bond `n0p1` |
| `vm01` | Guest → `hv01` | Mgmt-only guest (getting-started path) |
| `vm-lab-trunk` | Guest → `hv-dual-l1` | `lab_nw` pinned to trunk uplink `n0p0` |
| `vm-lab-access` | Guest → `hv-dual-l1` | `lab_nw` pinned to access uplink `n0p1` |
| `vm-bond` | Guest → `hv-bond` | `lab_nw` on the bonded HV uplink |

Shared L3 objects live in `group_vars/all/all.yml` (`mgmt_nw`, `lab_nw`).
Attachment-level `tag` / `physical_network` overrides are shown on `hv-dual-l1`.
