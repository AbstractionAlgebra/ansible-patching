# CLAUDE.md - Project Context for Coding Agents

## What This Is

Ansible patching role + playbook for routine OS package updates across Ubuntu 22.04/24.04 and RHEL 8/9. Targets different networks with between 10 and 50+ systems across isolated/air-gapped networks.

## Repo Structure

```
patch_linux.yml                          # Main playbook — hosts: all, become: true
roles/common_patching/
  defaults/main.yml                      # Default variables
  meta/main.yml                          # Galaxy metadata
  tasks/
    main.yml                             # Entrypoint — init, precheck, distro routing, postcheck, summary
    precheck.yml                         # Disk space, package locks, repo reachability, DB integrity
    ubuntu.yml                           # apt upgrade
    rhel.yml                             # dnf upgrade + needs-restarting check
    postcheck.yml                        # Reboot detection, kernel comparison, final state
    summary.yml                          # Per-host summary fact for the playbook table
  README.md                             # Role documentation
molecule/                                # Full-VM test scenarios (replaces the old Docker test-lab)
  resources/                             # Shared contract — every scenario points at these
    playbooks/prepare.yml                # cloud-init wait, timer masking, dnf-utils install
    playbooks/converge.yml               # imports ../../../patch_linux.yml
    playbooks/verify.yml                 # Asserts common_patching_summary on every host
    group_vars/all.yml                   # Test-wide role overrides
  libvirt/                               # Local KVM, delegated driver + community.libvirt
  vsphere/                               # vCenter, delegated driver + community.vmware
  proxmox/                               # Proxmox VE, molecule-proxmox driver
  requirements.yml                       # Ansible collections (libvirt, vmware, general, crypto, posix)
  requirements.txt                       # Python deps (molecule, pyvmomi, molecule-proxmox, proxmoxer)
  README.md                              # Scenario overview + run commands
```

## Test Lab (Molecule)

Three scenarios share one contract (`molecule/resources/`) and differ only in how they provision VMs:

| Scenario | Driver | Backend | Use when |
|---|---|---|---|
| `libvirt` | delegated + `community.libvirt` | Local KVM | Day-to-day development on a Linux workstation |
| `vsphere` | delegated + `community.vmware` | vCenter | Pre-prod validation against production-like infra |
| `proxmox` | `molecule-proxmox` | Proxmox VE | Pre-prod validation on the home-lab / edge Proxmox cluster |

All scenarios provision the same four platforms (`ubuntu2204`, `ubuntu2404`, `rhel8`, `rhel9`) into one `patch_targets` group — verify.yml is driver-agnostic.

### Quick reference

```bash
# One-time setup
pip install -r molecule/requirements.txt
ansible-galaxy collection install -r molecule/requirements.yml

# Full lifecycle per scenario (create → prepare → converge → idempotence → verify → destroy)
molecule test -s libvirt
molecule test -s vsphere
molecule test -s proxmox

# Iterate: change role → re-converge → re-verify without tearing down
molecule converge -s libvirt
molecule verify   -s libvirt

# Manual teardown
molecule destroy -s libvirt
```

Idempotence is enforced by Molecule's built-in `idempotence` step — no hand-rolled `--idempotent` flag.

### Assertions

`molecule/resources/playbooks/verify.yml` runs after converge and asserts, for every host:
- `common_patching_summary` fact is present and well-formed
- `final_state ∈ {no_updates, updated, updated_reboot_recommended}`
- `updates_applied` is a boolean

This is the VM-era port of the retired `test-lab/assert.yml`. There's no separate `stale` profile yet — see the "stale simulation" note below.

### Credentials for remote backends

- **vSphere:** copy `molecule/vsphere/vsphere_vars.yml.example` to `vsphere_vars.yml`, fill in, set `MOLECULE_VSPHERE_VARS=$PWD/vsphere_vars.yml`. Real file is gitignored.
- **Proxmox:** copy `molecule/proxmox/proxmox_vars.yml.example` to `proxmox_vars.yml` and fill in, or export the equivalent env vars. Real file is gitignored.

## Known Quirks / VM Limitations

- **RHEL-family distribution list:** The role accepts `RedHat`, `Rocky`, and `AlmaLinux` on `ansible_distribution` (see `roles/common_patching/tasks/main.yml` + `precheck.yml`). Oracle Linux, CentOS Stream, and other derivatives are not included — extend the list if you need them. The libvirt scenario uses Rocky cloud images and exercises the full RHEL path out of the box.
- **vSphere / Proxmox templates:** These scenarios assume you've already built `tmpl-<os>-cloudinit` / `<os>-cloudinit-tmpl` cloud-init templates. See the per-scenario READMEs for Packer / `qm create` pointers.
- **cloud-init timing:** `prepare.yml` waits on `cloud-init status --wait` and disables `apt-daily` / `dnf-automatic` timers. Don't skip it — without the wait, the first converge races the user-creation stage and SSH fails.
- **`community.general` 10.7 split:** `proxmox_kvm` moved to the new `community.proxmox` collection. `molecule/requirements.yml` pins `community.general < 10.7` until `molecule-proxmox` ships a release targeting the new home.
- **`community.vmware` → `vmware.vmware`:** Modules are migrating. The vSphere scenario still uses `community.vmware.vmware_guest`; expect churn and pin `community.vmware` in `requirements.yml` if you need stable behavior over time.
- **Stale simulation:** Not implemented yet. The container lab used pinned digests; the VM-era pattern is snapshot-and-revert per template. Documented as a follow-up, not a blocker.
- **No reboot in test:** The role never reboots in `detect_only` mode. It still correctly *reports* reboot need — VMs flip `reboot_recommended=true` when a kernel upgrade occurs (unlike the old containers, which always returned false).

## Coding Conventions

- **Variable prefix:** All role variables use `common_patching_` prefix
- **Module names:** Use FQCN (`ansible.builtin.apt`, not `apt`)
- **Error handling:** `block/rescue/always` in main.yml — failed tasks get recorded in summary before re-raising
- **Supported platforms:** Ubuntu 22.04, 24.04; RHEL-family 8 and 9 (RedHat, Rocky, AlmaLinux). Nothing else.
- **Reboot policy:** Only `detect_only` is implemented (v1). Role never reboots.

## Key Variables (defaults/main.yml)

| Variable | Default | Description |
|---|---|---|
| `common_patching_enabled` | `true` | Enable/disable the role |
| `common_patching_reboot_policy` | `detect_only` | Only value supported in v1 |
| `common_patching_fail_on_unsupported_os` | `true` | Fail vs skip unsupported hosts |
| `common_patching_verbose_summary` | `true` | Print summary table |
| `common_patching_skip_disk_checks` | `false` | Skip disk space prechecks (legacy, for constrained envs) |
| `common_patching_host_class` | `""` | Optional label, no behavior change in v1 |

## Git

- **Remote:** AbstractionAlgebra/ansible-patching
- **Branch:** main
- **Commit style:** Conventional commits (`fix:`, `feat:`, `docs:`, `test:`)
- Push directly to main for now (small repo, single contributor + bot)
