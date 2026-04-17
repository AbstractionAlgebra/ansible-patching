# common_patching

## Purpose

`common_patching` is a small Ansible role for routine package patching on Ubuntu 22.04, Ubuntu 24.04, RHEL 8, and RHEL 9 hosts. It refreshes package metadata once during precheck, applies standard package updates, detects whether a reboot is recommended, and builds per-host summary data for the companion playbook to display. It does not reboot hosts.

## Supported platforms

- Ubuntu 22.04
- Ubuntu 24.04
- RHEL 8
- RHEL 9
- Unsupported and untested: Any other distribution or version
- By design, RHEL-compatible distributions (Rocky Linux, AlmaLinux, CentOS Stream) are out of scope and will be rejected as unsupported

## Assumptions

- Control node is Ubuntu 22.04.
- Ansible compatibility target is 2.10.8.
- Managed hosts already have working repositories.
- SSH access and privilege escalation already work.
- Existing package manager configuration, repository definitions, and GPG trust are managed elsewhere.

## Variables

Defaults are defined in `defaults/main.yml`.

- `common_patching_enabled`: Enable or skip the role. Default: `true`
- `common_patching_reboot_policy`: Reboot handling policy. Only `detect_only` is supported in v1. Default: `detect_only`
- `common_patching_fail_on_unsupported_os`: Fail on unsupported platforms instead of reporting `unsupported` and continuing. Default: `true`
- `common_patching_verbose_summary`: Print the per-host summary. Default: `true`
- `common_patching_host_class`: Optional host classification such as `server`, `workstation`, or `laptop`. It does not change patch behavior in v1.
- `common_patching_root_min_mb`: Minimum free space on `/` in MB required to proceed. Default: `3072`
- `common_patching_var_min_mb`: Minimum free space on `/var` in MB required to proceed. Default: `2048`
- `common_patching_boot_min_mb`: Minimum free space on `/boot` in MB required to proceed. Default: `300`
- `common_patching_exclude_packages`: List of package names to exclude from updates. On Ubuntu, packages are held with `dpkg_selections` before patching and unheld afterward. On RHEL, packages are passed to dnf's `exclude` parameter. Default: `[]`
- `common_patching_log_enabled`: Write a per-host patching log file on the controller. Default: `true`
- `common_patching_log_dir`: Directory on the controller where per-host log files are written. Default: `{{ playbook_dir }}/logs/patching`

## Playbook usage

Run the companion playbook with your inventory:

```bash
ansible-playbook -i inventory patch_linux.yml
```

Override defaults if needed:

```bash
ansible-playbook -i inventory patch_linux.yml -e common_patching_verbose_summary=false
```

The playbook is inventory-agnostic and can be used with groups such as `ubuntu`, `rhel8`, `servers`, `workstations`, `laptops`, or `patch_canary`.

## Inventory-driven configuration

For multi-environment deployments, use `group_vars/` files to customize role behavior per inventory group without editing the playbook or role defaults.

Example files are provided in `group_vars.examples/` at the repository root. Copy and adapt them:

```bash
mkdir -p group_vars
cp group_vars.examples/servers.yml.example group_vars/servers.yml
# Edit group_vars/servers.yml for your environment
```

See `group_vars.examples/README.md` for details on variable precedence and usage.

## Reboot behavior

This role never reboots automatically.

- Ubuntu 22.04 and 24.04: reboot recommendation is detected from `/var/run/reboot-required`
- RHEL 8 and 9: reboot recommendation is detected conservatively with `needs-restarting -r` when available

## Expected outputs

When summary output is enabled in the companion playbook, it prints a concise table with these columns:

- `HOST` — inventory hostname
- `OS` — detected distribution and version
- `CURRENT_KERNEL` — running kernel at time of patching
- `NEXT_BOOT_KERNEL` — kernel that will load on next reboot
- `UPDATED` — whether package updates were applied
- `REBOOT` — whether a reboot is recommended (`recommended` or `not_needed`)
- `STATE` — final patching state
- `ERROR` — brief error note if patching failed (truncated to 30 chars); empty on success. Full message is captured in the per-host log file.

Expected final states:

- `no_updates`
- `updated`
- `updated_reboot_recommended`
- `failed`
- `unsupported`
- `skipped`

## Package holds

The role respects existing dpkg holds on managed hosts. Any package placed on hold by `apt-mark hold`, `dpkg --set-selections`, or another tool is not upgraded by `apt dist-upgrade`, and the role never modifies its selection state. This is the default behavior even with an empty `common_patching_exclude_packages` list.

For additional, transient holds scoped to a single patching run, see [Package exclusions](#package-exclusions) below.

## Package exclusions

Set `common_patching_exclude_packages` to a list of package names to hold back from updates. This is useful for packages that require separate testing or coordinated upgrade windows (e.g., kernel packages, database engines, GPU drivers).

```yaml
common_patching_exclude_packages:
  - linux-image-generic
  - linux-headers-generic
```

**Ubuntu behavior**: Before patching, the role captures each excluded package's current dpkg selection state. It sets `hold` only on packages currently in `install` state, then after patching — including on failure, via the `always` block — restores those packages to `install`. Packages already held outside this role stay held and are not modified. Packages that are not installed (and packages in `deinstall` or `purge` state) are silently skipped; the role does not fail on missing package names.

**RHEL behavior**: packages are passed to the dnf module's `exclude` parameter. Uninstalled package names in the list are silently ignored by dnf. Glob patterns (e.g., `kernel*`) are supported.

## Logging

When `common_patching_log_enabled` is true (default), the role writes a per-host plain-text log on the controller at:

```
{{ common_patching_log_dir }}/<inventory_hostname>-<YYYY-MM-DD>.log
```

Each log captures the final state, reboot recommendation, kernel versions, excluded packages, any error task and message, and the raw package manager output. Re-running on the same day overwrites the prior log for that host.

## Limitations

- Only Ubuntu 22.04, Ubuntu 24.04, RHEL 8, and RHEL 9 are supported.
- No repository management is included.
- No GPG key management is included.
- No release-upgrade logic is included.
- No automatic reboot behavior is included.
- No application-specific restart handling is included.
- Security-only patching and advanced policy logic are not included.

## Troubleshooting basics

- Unsupported OS: confirm the host reports Ubuntu 22.04, Ubuntu 24.04, RHEL 8, or RHEL 9 facts, or set `common_patching_fail_on_unsupported_os=false` to report `unsupported` without failing.
- Insufficient privileges: confirm `become` works and the remote user can run package manager operations.
- Package manager failure: inspect the task result for the `apt` or `dnf` task on the affected host.
- Repo or GPG-related failure: fix repository configuration or trust settings outside this role.
- Package lock condition: clear the package manager lock or wait for the competing process to finish, then re-run the playbook.
- No updates available: this is expected when the host is already current; the final state is `no_updates`.
- Reboot needed after patching: the role reports the condition but does not reboot the host.
