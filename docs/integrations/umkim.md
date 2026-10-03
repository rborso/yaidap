# UMKIM integration — implementation plan

> Status: **implemented** (YAIDAP repo, v1 contract). Consumer: [UMKIM fleet-site provisioner connector](https://github.com/rborso/umkim/blob/v0.2/docs/components/yaidap-integration.md).
>
> Goal: give hub orchestrators a **stable, optional contract** without changing
> default YAIDAP-only workflows.

## Summary

UMKIM today drives YAIDAP through tag-level primitives and re-implements composite
flows (bare-metal install, PXE discovery, placement handoff) in
`site-provision-connector.yml` on the hub. This plan adds **opt-in integration
surface** in YAIDAP so standalone operators keep existing playbooks unchanged,
while UMKIM can shrink its connector to: sync inventory → one playbook → parse one
result line.

## Principles

| Rule | Detail |
|------|--------|
| **Additive** | No change to default tags, task order, or success/failure semantics of existing playbooks. |
| **Opt-in** | New behavior gated by explicit extra vars or dedicated integration playbooks/tags. |
| **Role-first** | Implement logic in role `tasks_from` files; composite playbooks are thin wrappers only. |
| **Inventory-neutral** | Do not require UMKIM-specific inventory paths or hub metadata in YAIDAP schema. |
| **Testable offline** | Every phase must pass `validate-all` and integrate with `inventory/demo` soak steps. |

## Non-goals

- Kubernetes, OCM, Harbor, or Fleet CRDs in YAIDAP.
- Merging UMKIM hub inventory store (`_meta/`) into YAIDAP.
- Replacing operator lab scripts under `inventory/demo/logs/` (they remain valid references).
- Breaking `inventory/example/` as the schema contract.

## Contract overview

### Machine-readable result (`YAIDAP_RESULT`)

Single JSON object printed once per integration run (stdout via `debug`, or
`callback_whitelist` later). Parsed by consumers from job logs.

```json
{
  "schema": "yaidap.integration.v1",
  "action": "create_vm",
  "subject": "vm01",
  "phase": "ready",
  "ok": true,
  "message": "VM created and SSH reachable",
  "vm_location": "virt02",
  "handoff": {
    "hostname": "vm01",
    "ansible_host": "172.16.10.21",
    "ansible_user": "linux",
    "os_family": "rocky-10"
  },
  "placement": {
    "assignments": [
      {"guest": "vm01", "hypervisor": "virt02", "memory_mib": 8192, "source": "schedule"}
    ],
    "unplaced": []
  },
  "warnings": [],
  "errors": []
}
```

**Emission gate:** `yaidap_emit_result: true` (default `false`). Integration
playbooks set it to `true`. Existing tag invocations are unchanged unless the
operator passes `-e yaidap_emit_result=true`.

**Log line format (stable prefix for grep):**

```text
YAIDAP_RESULT={"schema":"yaidap.integration.v1",...}
```

**Handoff fields** align with UMKIM `ProvisionHandoffHost`:

| Field | Source in YAIDAP |
|-------|------------------|
| `hostname` | `inventory_hostname` |
| `ansible_host` | `hostvars` / `guests.yml` / post-create fact |
| `ansible_user` | `hostvars[inventory_hostname].ansible_user` (default `linux` for rocky cloud-init, `root` for proxmox) |
| `os_family` | `hostvars` `os` key (e.g. `rocky-10`, `proxmox-9`) |

### Integration extra vars (global)

| Var | Default | Purpose |
|-----|---------|---------|
| `yaidap_emit_result` | `false` | Emit `YAIDAP_RESULT` line at end of run |
| `yaidap_wait_for_ssh` | `false` | After create/install, wait for SSH on `ansible_host` |
| `yaidap_wait_timeout` | `900` | Seconds for install/SSH waits |
| `yaidap_recreate` | `false` | On `create`, destroy existing domain first (concrete `vm_location`) |
| `yaidap_integration_action` | *(set by playbook)* | Action name in result payload |

Existing vars remain authoritative: `tempxe_confirm`, `install_os`, `confirm_destroy`,
`schedule_dry_run`, `schedule_persist`.

---

## Phase 0 — Spec freeze

**Deliverables**

- [x] This document reviewed; `schema: yaidap.integration.v1` frozen for v1.
- [x] List of `action` enum values locked (see table below).
- [ ] UMKIM issue/PR note: consumer will adopt after YAIDAP tags land.

**Action enum (v1)**

| `action` | Trigger |
|----------|---------|
| `validate` | Structured validate run |
| `discover` | `check_host_details` with emit |
| `discover_pxe` | PXE discovery composite |
| `install_bm` | Bare-metal OS install composite |
| `plan_vm` | `plan-vm-placement.yml` with emit |
| `create_vm` | `provision-vms.yml --tags create` with emit |
| `destroy` | `provision-vms.yml --tags destroy` with emit |
| `collect_discovery` | `collect_discovery` tag with emit |

**Acceptance**

- No code changes. Sign-off that standalone users are unaffected when vars unset.

---

## Phase 1 — Result emission helper

**Goal:** shared task path to build and print `YAIDAP_RESULT` from facts.

**Implementation**

| Item | Location |
|------|----------|
| Result builder filter | `roles/configure-common/filter_plugins/yaidap_integration.py` |
| Emit tasks | `roles/configure-common/tasks/integration_emit_result.yml` |
| Defaults | `roles/configure-common/defaults/main.yml` → `yaidap_emit_result: false` |
| Unit tests | `tests/unit/filter_plugins/test_yaidap_integration.py` (pytest) |

**Tasks (`integration_emit_result.yml`)**

1. Assemble dict from caller-provided facts (`yaidap_result_action`, `yaidap_result_subject`, `yaidap_result_phase`, `yaidap_result_handoff`, optional `placement`, `warnings`, `errors`).
2. When `yaidap_emit_result | bool`, `debug` msg `YAIDAP_RESULT={{ result | to_json }}`.
3. Never `fail` based on emit alone.

**Wire into existing playbooks (end of run only, `when: yaidap_emit_result`)**

- `playbooks/provision-vms.yml` — after create/destroy resolve batch
- `playbooks/plan-vm-placement.yml` — include `schedule_assignments` in `placement`
- `playbooks/discover-hosts.yml` — after `check_host_details` export
- `playbooks/configure-tempxe.yml` — after `tempxe_status`, `collect_discovery`

**Acceptance**

- `ansible-playbook … -e yaidap_emit_result=true` prints exactly one `YAIDAP_RESULT=` line on success.
- Same playbook **without** `-e yaidap_emit_result=true` produces byte-identical task outcomes vs today (diff play output except optional debug).
- Filter plugin tests cover handoff extraction from sample host_vars.

---

## Phase 2 — Placement handoff without log scraping

**Goal:** `create_vm` / `plan_vm` return concrete `vm_location` and placement table in
`YAIDAP_RESULT`; UMKIM stops parsing `FLEET_YAIDAP_VM_LOCATION` from connector awk.

**Implementation**

| Item | Location |
|------|----------|
| Capture assignments after schedule | `roles/configure-provisioning/tasks/schedule_resolve_batch.yml` (set `yaidap_result_placement` fact) |
| Handoff from inventory | `roles/configure-provisioning/tasks/integration_handoff_from_inventory.yml` |
| Include emit | `provision-vms.yml`, `plan-vm-placement.yml` play `integration_emit_result.yml` |

**Behavior**

- After `schedule_persist`, set `yaidap_result_vm_location` from persisted hypervisor.
- `plan_vm`: `phase: planned`, `schedule_dry_run: true`, populate `placement.assignments`, do not persist.
- `create_vm`: `phase: ready` (or `provisioned` if `yaidap_wait_for_ssh` false).

**Acceptance**

- `plan-vm-placement.yml --tags plan -e yaidap_emit_result=true --limit guest` → JSON includes assignments, no inventory file changes.
- `provision-vms.yml --tags create …` → JSON includes `vm_location` matching `host_vars/{guest}.yml`.

---

## Phase 3 — Scheduler memory fallback (sync-safe)

**Goal:** `least-utilized` placement works when `host_vars/*.notes.json` is missing
(e.g. after a hub inventory sync that only pushes `.yml` files).

**Problem today**

- `schedule_load_inventory_memory.yml` slurps `host_vars/<hv>.notes.json` only.
- Generated `host_vars` already embed `notes.memory.total_kib` in YAML (see
  `generated_host_vars.yml.j2`) but scheduler ignores it.

**Implementation**

| Item | Location |
|------|----------|
| Memory resolver filter | extend `yaidap_schedule.py` or `yaidap_integration.py` |
| Load task update | `roles/configure-provisioning/tasks/schedule_load_inventory_memory.yml` |

**Resolution order (per hypervisor)**

1. Live fact `schedule_hypervisor_memtotal_mib` from `schedule_gather_hypervisors`
2. `host_vars/<hv>.notes.json` → `memory.total_kib` (existing)
3. Parsed inventory host_vars YAML → `notes.memory.total_kib`
4. Optional future: top-level `hypervisor_memory_mib` in host_vars (document only in v1 if not implemented)

**Acceptance**

- Demo test: remove `virt01.notes.json`, keep `virt01.yml` with `notes.memory.total_kib` → plan still assigns guests.
- When `.notes.json` exists, behavior unchanged (same hypervisor picked as before).

---

## Phase 4 — Composite bare-metal install (`install_bm`)

**Goal:** one playbook replaces UMKIM connector block for TempXE arm → PXE reboot →
wait → disarm.

**New playbook**

`playbooks/install-bare-metal.yml`

```yaml
# Tags: never, install_bm
# Requires: -e tempxe_confirm=true -e install_os=true (or yaidap_confirm=true alias)
# Optional: -e yaidap_wait_for_ssh=true
```

**New task files** (`roles/configure-tempxe/tasks/`)

| File | Steps |
|------|-------|
| `install_bm_validate.yml` | Assert `tempxe_confirm`, `install_os`, subject in inventory, `ansible_host` resolvable |
| `install_bm_capture_boot_id.yml` | SSH pre-install `boot_id` |
| `install_bm_arm_tempxe.yml` | Reuse `configure_tempxe` + `tempxe_start` |
| `install_bm_pxe_reboot.yml` | `efibootmgr` UEFI IPv4 entry selection + reboot (extract from UMKIM connector, parameterize `ansible_user`) |
| `install_bm_wait_complete.yml` | Poll `/root/ks-post.log` + `boot_id` change (timeout `yaidap_wait_timeout`) |
| `install_bm_disarm.yml` | `tempxe_stop` |
| `install_bm_handoff.yml` | Build handoff from host_vars; optional `yaidap_wait_for_ssh` |

**Vars**

| Var | Default | Notes |
|-----|---------|-------|
| `yaidap_pxe_reboot` | `true` | Set `false` when operator reboots manually |
| `yaidap_install_bm_ssh_user` | `hostvars[subject].ansible_user` | Fallback `linux` |

**Acceptance**

- `inventory/demo` fake-BM path from [lab-provisioning.md](../lab-provisioning.md) succeeds with new playbook.
- Legacy path `configure-tempxe.yml --tags configure_tempxe,tempxe_start` still works unchanged.
- With `-e yaidap_emit_result=true`, result includes `phase: ready` and handoff after successful install.

---

## Phase 5 — Composite PXE discovery (`discover_pxe`)

**Goal:** arm TempXE for discovery, optional reboot, wait for tarball, collect, disarm.

**New playbook**

`playbooks/discover-pxe.yml` — tags `never`, `discover_pxe`

**New task files** (`roles/configure-tempxe/tasks/`)

| File | Steps |
|------|-------|
| `discover_pxe_validate.yml` | `tempxe_discovery.enabled`, uplink `mac_address` |
| `discover_pxe_arm.yml` | Arm/start (discovery kickstart; **not** full OS install unless explicitly requested) |
| `discover_pxe_wait_archive.yml` | Poll `generated/pxe-discovery/` for subject/MAC match |
| `discover_pxe_collect.yml` | Reuse `collect_discovery.yml` |
| `discover_pxe_disarm.yml` | `tempxe_stop` |

**Clarify discovery vs install (doc + vars)**

- Document that PXE discovery must **not** require misleading `install_os: true` for menu-only discovery (align with [KNOWN_LIMITATIONS.md](../../KNOWN_LIMITATIONS.md)).
- Add `yaidap_discovery_mode: pxe` vs `install` if needed to disambiguate tempxe templates.

**Result payload**

- `phase: discovered`
- `generated_paths`: list of `generated/host_vars/…`, `generated/hosts/…` relative paths
- Optional inline `discovery_summary` (MACs, memory, `http_iso_nic_check` flags) for UMKIM import preview

**Acceptance**

- Demo virt0N PXE discovery walkthrough achievable with single playbook + `--limit`.
- `tempxe_stop` always runs on success and failure (`block`/`rescue`/`always`).

---

## Phase 6 — Optional SSH / cloud-init readiness

**Goal:** integration consumers can wait for SSH-ready before marking handoff `ready`.

**Implementation**

| Item | Location |
|------|----------|
| Wait tasks | `roles/configure-common/tasks/integration_wait_for_ssh.yml` |
| Hook after create | `roles/configure-provisioning/tasks/create_vm.yml` (tail, `when: yaidap_wait_for_ssh`) |
| Hook after install_bm | `install_bm_handoff.yml` |

**Behavior**

- `wait_for_connection` + optional `cloud-init status --wait` (Rocky cloud-init guests).
- Proxmox: wait SSH on port 22 (and document 8006 separately).
- On timeout: `YAIDAP_RESULT` with `ok: false`, `phase: timeout`; playbook **fails** only when `yaidap_wait_for_ssh` was requested (explicit strict mode).

**Acceptance**

- Default create path unchanged (no wait).
- `-e yaidap_wait_for_ssh=true -e yaidap_emit_result=true` sets `handoff` only after SSH succeeds.

---

## Phase 7 — Structured validate

**Goal:** pre-flight errors/warnings as JSON for hub console before sync/provision.

**Implementation**

| Item | Location |
|------|----------|
| Validate collector | `roles/configure-common/tasks/validate_collect.yml` (aggregate existing validate tasks' messages) |
| Playbook wrapper | `playbooks/validate-integration.yml` — tags `never`, `validate_integration` |
| Result | `action: validate`, `ok: true/false`, `errors[]`, `warnings[]` (include `CHANGE_ME` paths) |

Reuse existing `validate.yml` logic; do not duplicate schema rules.

**Acceptance**

- `validate-all.yml --tags validate` unchanged.
- New playbook with `-e yaidap_emit_result=true` returns JSON listing placeholder fields without mutating remote hosts.

---

## Phase 8 — Optional recreate on create

**Goal:** replace UMKIM connector pre-destroy when guest has concrete `vm_location`.

**Implementation**

- In `provision-vms.yml` pre_tasks (create tag only), when `yaidap_recreate | bool` and domain exists on resolved hypervisor → call `destroy_vm` tasks with `confirm_destroy=true`.
- Default `yaidap_recreate: false`.

**Acceptance**

- Without var: same as today (may fail if stale domain exists).
- With var: idempotent recreate on same hypervisor.

---

## Phase 9 — Documentation and examples

**Deliverables**

- [x] `docs/integrations/umkim.md` (this file) → update status to **implemented** per phase.
- [x] `docs/getting-started.md` — short “Hub integration” pointer (no UMKIM install steps).
- [x] `inventory/demo/examples/05-integration/` — minimal vars for emit + plan + validate JSON.
- [x] `README.md` docs table — link integrations doc.
- [x] `AGENTS.md` — one line under “Read first”.

**Example commands (demo inventory)**

```bash
# Plan with JSON result (dry-run)
ansible-playbook -i inventory/demo playbooks/plan-vm-placement.yml \
  --tags plan --limit lab-single-0 -e yaidap_emit_result=true

# Create with handoff + SSH wait
ansible-playbook -i inventory/demo playbooks/provision-vms.yml \
  --tags create --limit lab-single-0 \
  -e yaidap_emit_result=true -e yaidap_wait_for_ssh=true \
  -e cloudinit_password='CHANGE_ME'

# Structured validate
ansible-playbook -i inventory/demo playbooks/validate-integration.yml \
  --tags validate_integration -e yaidap_emit_result=true
```

---

## Testing matrix

| Phase | Automated | Manual soak |
|-------|-----------|-------------|
| 1 emit | pytest filter plugin | grep `YAIDAP_RESULT` in playbook output |
| 2 placement | unit: assignment dict | demo plan + create |
| 3 memory fallback | unit: memory resolver | delete `.notes.json`, re-plan |
| 4 install_bm | — | demo fake-BM or virt0N reinstall |
| 5 discover_pxe | — | demo PXE discovery step |
| 6 wait SSH | — | create guest, verify result phase |
| 7 validate JSON | pytest snapshot | intentional `CHANGE_ME` inventory |
| 8 recreate | — | create → recreate same guest |

CI minimum: `validate-all` on `inventory/example` + unit tests for new filter plugins.

---

## UMKIM consumer follow-up (separate repo)

Not implemented in YAIDAP; track alongside phases above.

| YAIDAP phase | UMKIM change |
|--------------|--------------|
| 1–2 | Parse `YAIDAP_RESULT` in `siteprovision/sync.go`; drop `FLEET_YAIDAP_VM_LOCATION` awk |
| 4 | Map `install_bm` action → `playbooks/install-bare-metal.yml` |
| 5 | Map `discover_pxe` → `playbooks/discover-pxe.yml` |
| 6 | Pass `-e yaidap_wait_for_ssh=true` for create/install before cluster-apply |
| 7 | Optional pre-action validate call from fleet-site API |
| 8 | Pass `-e yaidap_recreate=true` instead of connector pre-destroy block |

Shrink `site-provision-connector.yml` as each composite lands; keep `sync_inventory` hub-side until hub bundle format is stable.

---

## Suggested implementation order

```text
Phase 0 (spec)
  → Phase 1 (emit helper)
  → Phase 2 (placement JSON)
  → Phase 3 (memory fallback)
  → Phase 7 (validate JSON)     # cheap win for console
  → Phase 6 (wait SSH)
  → Phase 8 (recreate)
  → Phase 4 (install_bm)
  → Phase 5 (discover_pxe)
  → Phase 9 (docs/examples)
```

Phases 4–5 are the largest (PXE safety); phases 1–3 deliver most UMKIM value early.

---

## Risk register

| Risk | Mitigation |
|------|------------|
| Accidentally changing default create/install timing | All waits behind `yaidap_wait_for_ssh`; default `false` |
| PXE disarm skipped on failure | `always` block for `tempxe_stop` in composite playbooks |
| JSON schema drift vs UMKIM | Version field `schema: yaidap.integration.v1`; bump only with consumer coordination |
| `efibootmgr` portability | Document UEFI-only; BMC manual reboot path via `yaidap_pxe_reboot: false` |
| Log parsing fragility | Single prefix `YAIDAP_RESULT=`; no multiline JSON |

---

## Open questions

1. **Default `yaidap_emit_result` in integration playbooks only** vs global opt-in on existing playbooks — recommend integration playbooks default `true`, legacy playbooks default `false`.
2. **Promote discovery task** (`generated/` → `host_vars/`) — defer to v1.1 or add as optional tag `promote_discovery` in phase 5?
3. **Callback plugin** instead of `debug` line — defer; debug is sufficient for Kubernetes job log scraping.
