# common_patching

## Purpose

`common_patching` is a small Ansible role for routine package patching on Ubuntu 22.04, Ubuntu 24.04, and RHEL-family 8/9 hosts (RedHat, Rocky Linux, AlmaLinux). It refreshes package metadata once during precheck, applies standard package updates, detects whether a reboot is recommended, and builds per-host summary data for the companion playbook to display. It does not reboot hosts.

## Supported platforms

- Ubuntu 22.04
- Ubuntu 24.04
- RHEL-family 8 and 9 — covers `RedHat`, `Rocky`, and `AlmaLinux` (matched explicitly on `ansible_distribution`).
- Unsupported and untested: any other distribution or version. Oracle Linux, CentOS Stream, and other RHEL derivatives can be added by extending the distribution list in `tasks/main.yml` and `tasks/precheck.yml`.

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
- `common_patching_autoremove`: After a successful upgrade, run `apt autoremove --purge` (Ubuntu) or `dnf autoremove` (RHEL) to free `/boot` and clear orphaned dependency packages. Default: `true`. Set to `false` on hosts where you manage package retention manually or have hand-installed packages that orphan-detection might sweep.
- `common_patching_security_only`: Restrict updates to security packages. Default: `false`. **Best-effort only.** On RHEL this maps to `dnf --security`, which is authoritative. On Ubuntu it sets the apt `default_release` to `<codename>-security`, which restricts the candidate pocket but is **not** a true security-only filter — some security fixes are republished to `-updates` and may be missed, and some non-security updates can still be selected. Treat the Ubuntu behavior as a coarse approximation, not a guarantee.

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

## Reboot behavior

This role never reboots automatically.

- Ubuntu 22.04 and 24.04: reboot recommendation is detected from `/var/run/reboot-required`
- RHEL 8 and 9: reboot recommendation is detected conservatively with `needs-restarting -r` when available

## Expected outputs

When summary output is enabled in the companion playbook, it prints a concise table with:

- inventory hostname
- detected OS and version
- whether metadata refresh was attempted
- whether updates were applied
- whether reboot is recommended
- final state

Expected final states:

- `no_updates`
- `updated`
- `updated_reboot_recommended`
- `failed`
- `unsupported`
- `skipped`

## Limitations

- Only Ubuntu 22.04, Ubuntu 24.04, RHEL 8, and RHEL 9 are supported.
- No repository management is included.
- No GPG key management is included.
- No release-upgrade logic is included.
- No automatic reboot behavior is included.
- No application-specific restart handling is included.
- No package exclusions, security-only patching, or advanced policy logic are included.

## Troubleshooting basics

- Unsupported OS: confirm the host reports Ubuntu 22.04, Ubuntu 24.04, RHEL 8, or RHEL 9 facts, or set `common_patching_fail_on_unsupported_os=false` to report `unsupported` without failing.
- Insufficient privileges: confirm `become` works and the remote user can run package manager operations.
- Package manager failure: inspect the task result for the `apt` or `dnf` task on the affected host.
- Repo or GPG-related failure: fix repository configuration or trust settings outside this role.
- Package lock condition: clear the package manager lock or wait for the competing process to finish, then re-run the playbook.
- No updates available: this is expected when the host is already current; the final state is `no_updates`.
- Reboot needed after patching: the role reports the condition but does not reboot the host.
