# CLAUDE.md - Project Context for Coding Agents

## What This Is

Ansible patching role + playbook for routine OS package updates across Ubuntu 22.04/24.04 and RHEL 8/9. Targets 50+ systems across isolated/air-gapped networks.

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
  docker-compose.yml                     # 4 containers: Ubuntu 22.04/24.04, RHEL 8/9
  Dockerfile.ubuntu2204
  Dockerfile.ubuntu2404
  Dockerfile.rhel8
  Dockerfile.rhel9
  inventory.ini                          # Ansible inventory for test containers
  test_key / test_key.pub               # SSH keypair for test lab (not production!)
  run-test.sh                           # Helper: --reset to rebuild, --down to tear down
  group_vars/all.yml                    # Test overrides (skip disk checks)
```

## Test Lab

### Starting Containers

```bash
# Build and start all 4 containers
docker compose -f test-lab/docker-compose.yml up -d --build

# Full reset (fresh containers with stale packages)
docker compose -f test-lab/docker-compose.yml up -d --build --force-recreate

# Tear down
docker compose -f test-lab/docker-compose.yml down
```

### Container Details

| Container | Port | OS | Image |
|---|---|---|---|
| patch-ubuntu2204 | 2201 | Ubuntu 22.04.4 | ubuntu:22.04 (pinned digest) |
| patch-ubuntu2404 | 2202 | Ubuntu 24.04.2 | ubuntu:24.04 (pinned digest) |
| patch-rhel8 | 2203 | RHEL 8.10 | redhat/ubi8:8.10 |
| patch-rhel9 | 2204 | RHEL 9.4 | redhat/ubi9:9.4 |

- **SSH user:** `ansible` (key-based auth, passwordless sudo)
- **SSH key:** `test-lab/test_key`
- **Network:** `patch-lab` bridge network
- Containers use rootless Docker

### Running the Playbook Against Test Lab

```bash
cd ~/projects/ansible-patching

# Standard test run (skip disk checks — containers report 0MB via overlayfs)
ansible-playbook -i test-lab/inventory.ini patch_linux.yml \
  -e common_patching_skip_disk_checks=true \
  -e common_patching_verbose_summary=false

# Target specific group
ansible-playbook -i test-lab/inventory.ini patch_linux.yml \
  -e common_patching_skip_disk_checks=true \
  -l ubuntu

# Verify SSH connectivity
ansible -i test-lab/inventory.ini all -m ping
```

### After Making Changes

1. Reset containers to get stale packages again:
   ```bash
   docker compose -f test-lab/docker-compose.yml up -d --build --force-recreate
   ```
2. Wait 3 seconds for SSH to be ready
3. Run the playbook
4. Check the play recap for failures

## Known Quirks / Container Limitations

- **Disk space:** `ansible_mounts` reports 0MB free on overlayfs — always use `-e common_patching_skip_disk_checks=true` for container tests
- **RHEL PAM:** UBI containers need custom PAM configs for SSH + sudo. The Dockerfiles handle this. Don't modify `/etc/pam.d/sshd` in RHEL containers without understanding why.
- **RHEL accounts:** Users must have a password set (even unused) or PAM rejects SSH login as "account locked"
- **Summary table:** The `post_tasks` summary uses `delegate_to: localhost` with `shell` — this fails if localhost has `no new privileges` set. Use `-e common_patching_verbose_summary=false` in restricted environments.
- **`needs-restarting`:** Not installed by default in UBI containers. The role handles this gracefully (skips if binary missing).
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
