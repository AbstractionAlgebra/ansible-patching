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
test-lab/                                # Docker-based test environment
  docker-compose.yml                     # 8 matrix hosts + 2 broken (profiles: current/stale/matrix/broken/all)
  Dockerfile.ubuntu2204                  # BASE_IMAGE arg controls staleness
  Dockerfile.ubuntu2404                  # BASE_IMAGE arg controls staleness
  Dockerfile.rhel8                       # BASE_IMAGE arg controls staleness
  Dockerfile.rhel9                       # BASE_IMAGE arg controls staleness
  Dockerfile.ubuntu2204.broken           # Unreachable apt repo (rescue-path test)
  Dockerfile.rhel8.broken                # Unreachable dnf repo (rescue-path test)
  inventory.ini                          # 8-host matrix inventory
  inventory.broken.ini                   # Broken-hosts-only inventory
  assert.yml                             # Validates per-host common_patching_summary
  run-test.sh                            # Driver: --matrix/--current/--stale/--broken
                                         #   modifiers: --reset --idempotent --down --prune
  group_vars/all.yml                     # Test overrides (skip disk checks)
  .gitignore                             # Excludes ephemeral test_key{,.pub}
```

## Test Lab

The test-lab is driven by `test-lab/run-test.sh` — almost everything goes through it. Direct `docker compose` and `ansible-playbook` invocations still work but aren't the recommended path.

### Quick reference

```bash
# Standard test: 8-host matrix (current + stale variants), with assertions
./test-lab/run-test.sh --reset --matrix

# Same plus idempotency check (runs the playbook twice, asserts no changes on run 2)
./test-lab/run-test.sh --reset --matrix --idempotent

# Just one slice of the matrix
./test-lab/run-test.sh --reset --current
./test-lab/run-test.sh --reset --stale

# Verify the rescue path on broken-repo containers (expects ansible-playbook to FAIL)
./test-lab/run-test.sh --reset --broken

# Tear everything down + reclaim disk
./test-lab/run-test.sh --down --prune
```

The script generates an ephemeral SSH keypair into `test-lab/test_key{,.pub}` on first run; both files are gitignored. Never commit a real or test private key.

### Container matrix

| Profile | Container | Port | OS | Base image |
|---|---|---|---|---|
| current | patch-ubuntu2204-current | 2201 | Ubuntu 22.04 | `ubuntu:22.04` (latest) |
| current | patch-ubuntu2404-current | 2202 | Ubuntu 24.04 | `ubuntu:24.04` (latest) |
| current | patch-rhel8-current      | 2203 | RHEL 8       | `redhat/ubi8:8.10` |
| current | patch-rhel9-current      | 2204 | RHEL 9       | `redhat/ubi9:9.5` |
| stale   | patch-ubuntu2204-stale   | 2211 | Ubuntu 22.04 | older pinned digest |
| stale   | patch-ubuntu2404-stale   | 2212 | Ubuntu 24.04 | older pinned digest |
| stale   | patch-rhel8-stale        | 2213 | RHEL 8       | `redhat/ubi8:8.6` |
| stale   | patch-rhel9-stale        | 2214 | RHEL 9       | `redhat/ubi9:9.1` |
| broken  | patch-ubuntu2204-broken  | 2221 | Ubuntu 22.04 | apt sources point at unreachable host |
| broken  | patch-rhel8-broken       | 2223 | RHEL 8       | dnf repo points at unreachable host |

- **SSH user:** `ansible` (key-based auth, passwordless sudo)
- **Network:** `patch-lab` bridge
- Rootless Docker (`openclaw` user). No `--privileged`, no host volume mounts.
- Healthchecks defined per service so `docker compose up --wait` blocks until SSH is ready (no manual polling loop).

### Assertions

`test-lab/assert.yml` runs in the same `ansible-playbook` invocation as `patch_linux.yml` so hostvars carry over. It validates:
- every host produced a `common_patching_summary` fact
- every host's `final_state` is in `{no_updates, updated, updated_reboot_recommended}`
- on `test_phase=initial`, every `stale` host actually applied updates
- on `test_phase=idempotent`, every host reports `no_updates`

If a stale host stops finding work, the BASE_IMAGE pin in `docker-compose.yml` has aged past upstream — refresh it and rebuild. The assert message tells you exactly that.

### Refreshing BASE_IMAGE pins

The `stale` profile is only useful while its base images are actually older than upstream. RHEL stays meaningful as long as Red Hat retains the older minor tags (8.x and 9.x are well-retained). For Ubuntu, periodically replace the sha256 digests in `docker-compose.yml` with older ones — `docker manifest inspect ubuntu:22.04` will show current digests.

## Known Quirks / Container Limitations

- **Disk space:** `ansible_mounts` reports 0MB free on overlayfs — always use `-e common_patching_skip_disk_checks=true` for container tests
- **RHEL PAM:** UBI containers need custom PAM configs for SSH + sudo. The Dockerfiles handle this. Don't modify `/etc/pam.d/sshd` in RHEL containers without understanding why.
- **RHEL accounts:** Users must have a password set (even unused) or PAM rejects SSH login as "account locked"
- **Summary table:** The `post_tasks` summary uses `delegate_to: localhost` with `shell` — this fails if localhost has `no new privileges` set. Use `-e common_patching_verbose_summary=false` in restricted environments.
- **`needs-restarting`:** Not installed by default in UBI containers. The role auto-installs `dnf-utils` when the binary is missing so reboot detection works. The test lab exercises this on every RHEL container.
- **No reboot in containers:** Reboot detection works but rebooting a container just restarts it. `reboot_recommended` will typically be `false` in containers.

## Coding Conventions

- **Variable prefix:** All role variables use `common_patching_` prefix
- **Module names:** Use FQCN (`ansible.builtin.apt`, not `apt`)
- **Error handling:** `block/rescue/always` in main.yml — failed tasks get recorded in summary before re-raising
- **Supported platforms:** Ubuntu 22.04, 24.04; RHEL 8, 9. Nothing else.
- **Reboot policy:** Only `detect_only` is implemented (v1). Role never reboots.

## Key Variables (defaults/main.yml)

| Variable | Default | Description |
|---|---|---|
| `common_patching_enabled` | `true` | Enable/disable the role |
| `common_patching_reboot_policy` | `detect_only` | Only value supported in v1 |
| `common_patching_fail_on_unsupported_os` | `true` | Fail vs skip unsupported hosts |
| `common_patching_verbose_summary` | `true` | Print summary table |
| `common_patching_skip_disk_checks` | `false` | Skip disk space prechecks (for containers) |
| `common_patching_host_class` | `""` | Optional label, no behavior change in v1 |

## Git

- **Remote:** AbstractionAlgebra/ansible-patching
- **Branch:** main
- **Commit style:** Conventional commits (`fix:`, `feat:`, `docs:`, `test:`)
- Push directly to main for now (small repo, single contributor + bot)
