# ansible-patching

Ansible playbook + role for routine OS package patching on Ubuntu 22.04/24.04 and RHEL 8/9. Designed for 50+ systems across isolated and air-gapped networks. Never reboots — reboot need is detected and reported only.

## Supported platforms

- Ubuntu 22.04, 24.04
- RHEL-family 8, 9 — `RedHat`, `Rocky`, and `AlmaLinux`

Oracle Linux, CentOS Stream, and other RHEL derivatives are not tested but can be enabled by adding their distribution name to the OS check in `roles/common_patching/tasks/main.yml` and `tasks/precheck.yml`.

## Quick start

```bash
ansible-playbook -i inventory.ini patch_linux.yml
```

Limit to a subset of hosts or override defaults:

```bash
ansible-playbook -i inventory.ini patch_linux.yml -l ubuntu
ansible-playbook -i inventory.ini patch_linux.yml -e common_patching_verbose_summary=false
```

## Workflow

Each host runs four phases in order:

1. **Precheck** — validates disk space (`/` ≥ 3 GB, `/var` ≥ 2 GB, `/boot` ≥ 300 MB), checks for active package locks, refreshes repo metadata, and audits package DB integrity (`dpkg --audit` / `rpm --verifydb`).
2. **Patch** — Ubuntu: `apt upgrade *` | RHEL: `dnf upgrade *`
3. **Postcheck** — detects reboot need (Ubuntu: `/var/run/reboot-required`; RHEL: `needs-restarting -r`) and resolves next-boot kernel.
4. **Summary** — records per-host facts; playbook prints a colored table at the end.

## Variables

All variables use the `common_patching_` prefix. Set them in `group_vars`, `host_vars`, or via `-e`.

| Variable | Default | Description |
|---|---|---|
| `common_patching_enabled` | `true` | Enable or skip the role entirely |
| `common_patching_reboot_policy` | `detect_only` | Only supported value in v1; role never reboots |
| `common_patching_fail_on_unsupported_os` | `true` | Fail vs. skip on unsupported OS |
| `common_patching_verbose_summary` | `true` | Print per-host summary table |
| `common_patching_skip_disk_checks` | `false` | Bypass disk space prechecks (use for containers) |
| `common_patching_host_class` | `""` | Optional label in summary; no behavior change |
| `common_patching_security_only` | `false` | Restrict to security packages. Authoritative on RHEL (`dnf --security`); best-effort on Ubuntu (restricts candidate pocket but not a guaranteed filter) |
| `common_patching_autoremove` | `true` | Run `apt autoremove --purge` / `dnf autoremove` after upgrade to free `/boot` and clear orphaned packages |

## Output

When `common_patching_verbose_summary` is enabled (the default), each host
publishes its summary via `set_stats` and the **angel.summary.table** callback
(vendored at `callback_plugins/table.py`, enabled in `ansible.cfg`) prints a
dynamic-width table after the PLAY RECAP. Columns: Hostname, OS, packages
updated, current kernel, next-boot kernel, reboot recommended, final state,
and Status (`OK` / `CHANGED` / `FAILED` / `UNREACHABLE`).

To control column order or override headers, set environment variables when
running the playbook (see comments in `patch_linux.yml`). To capture the
table to a log file, set `ANSIBLE_TABLE_LOG_FILE=/path/to/file`. The Status
column is colored on TTY output (green `OK`, cyan `CHANGED`, red `FAILED`,
yellow `UNREACHABLE`); set `NO_COLOR=1` to disable.

**Final states:**

| State | Meaning |
|---|---|
| `no_updates` | Host was already current |
| `updated` | Packages updated; no reboot needed |
| `updated_reboot_recommended` | Packages updated; reboot recommended |
| `failed` | Patching failed; error recorded in summary |
| `unsupported` | OS not in the supported list |
| `skipped` | Role disabled via `common_patching_enabled: false` |

## Assumptions

- SSH access and `become` privilege escalation are already configured.
- Managed hosts have working package repositories.
- Repository definitions and GPG trust are managed outside this role.
- Control node: Ubuntu 22.04, Ansible ≥ 2.10.8.

## Limitations

- No repository or GPG key management.
- No release-upgrade logic (major version bumps).
- No automatic reboots or application-specific restart handling.
- No package exclusions or pinning.
- Ubuntu `security_only` is a best-effort pocket filter, not a guaranteed security-only mode.

## Troubleshooting

| Symptom | Action |
|---|---|
| `unsupported` state | Confirm host reports a supported OS fact; set `common_patching_fail_on_unsupported_os=false` to skip instead of fail |
| Privilege error | Confirm `become` works and the remote user can run the package manager |
| Package lock | Wait for the competing process or clear the lock, then re-run |
| Repo/GPG failure | Fix repository config outside this role |
| Summary table breaks | Use `-e common_patching_verbose_summary=false` to skip publishing per-host detail (just shows Hostname + Status) |
| Callback not loaded | Confirm `ansible.cfg` is being read (run `ansible --version` and check the loaded config path) and that `callback_plugins = ./callback_plugins` is present |

## Test lab

Full-VM test scenarios live under `molecule/`, with one scenario per backend: local **libvirt/KVM** (primary), **VMware vSphere**, and **Proxmox VE**. All three exercise the same role, the same platforms, and the same assertions — only the VM provisioner differs.

```bash
# One-time setup — project-local venv (required on Ubuntu 24.04+ / Debian 12+)
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r molecule/requirements.txt
ansible-galaxy collection install -r molecule/requirements.yml

# Re-activate the venv in each new shell:
#   source .venv/bin/activate

# Full lifecycle against local KVM (create → converge → idempotence → verify → destroy)
molecule test -s libvirt

# Same against vSphere or Proxmox (requires backend credentials + prebuilt templates)
molecule test -s vsphere
molecule test -s proxmox
```

See [`molecule/README.md`](molecule/README.md) for setup and the per-scenario READMEs for backend prerequisites, plus [`roles/common_patching/README.md`](roles/common_patching/README.md) for role detail.
