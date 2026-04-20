# Molecule test scenarios

Full-VM testing for the `common_patching` role across three backends: local **libvirt/KVM**, **VMware vSphere**, and **Proxmox VE**. Replaces the retired Docker-based `test-lab/`.

## Layout

```
molecule/
  resources/                # shared — the contract every scenario honors
    playbooks/
      prepare.yml           # cloud-init wait, timer masking, dnf-utils install
      converge.yml          # imports ../../../patch_linux.yml
      verify.yml            # asserts common_patching_summary on every host
    group_vars/all.yml      # test-wide role overrides
  libvirt/                  # local KVM via community.libvirt (delegated driver)
  vsphere/                  # vCenter via community.vmware (delegated driver)
  proxmox/                  # Proxmox VE via molecule-proxmox driver
  requirements.yml          # Ansible collections
  requirements.txt          # Python packages
```

All scenarios provision four platforms — `ubuntu2204`, `ubuntu2404`, `rhel8`, `rhel9` — into a single `patch_targets` group, so the verify playbook is driver-agnostic.

## One-time setup

Molecule and its drivers are installed into a project-local Python virtual environment. On PEP 668 systems (Ubuntu 24.04+, Debian 12+) a venv is required; on older systems it's still the recommended path so `molecule`, `ansible`, and `molecule-proxmox` all resolve against the same Python.

```bash
# From the repo root
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r molecule/requirements.txt
ansible-galaxy collection install -r molecule/requirements.yml
```

Re-activate the venv in each new shell before running molecule:

```bash
source .venv/bin/activate
```

On Ubuntu/Debian, `python3-venv` (or `python3-full`) must be installed first: `sudo apt install python3-venv`.

Then follow the per-scenario README for backend-specific prerequisites (libvirt packages, vCenter credentials, Proxmox API tokens, VM templates).

## Running

```bash
# Full lifecycle: create → prepare → converge → idempotence → verify → destroy
molecule test -s libvirt
molecule test -s vsphere
molecule test -s proxmox

# Iterate on changes without tearing down
molecule converge -s libvirt
molecule verify   -s libvirt

# Manual teardown
molecule destroy -s libvirt
```

`molecule test` runs Molecule's built-in idempotence step — a second `converge` pass that must report zero changed tasks. This replaces the retired `--idempotent` flag of the Docker lab.

## Distribution support

The role accepts `RedHat`, `Rocky`, and `AlmaLinux` on `ansible_distribution` for RHEL-family hosts. All three distros route to the RHEL patch path.

- The **libvirt** scenario ships with Rocky 8/9 cloud images (no subscription required) and exercises the full RHEL code path out of the box.
- The **vSphere** and **Proxmox** scenarios reference `tmpl-rhel-*` / `rhel-*-cloudinit-tmpl` templates that you build yourself — real RHEL, Rocky, or AlmaLinux all work.
- Oracle Linux, CentOS Stream, and other RHEL derivatives are not tested; extend the distribution list in `roles/common_patching/tasks/main.yml` and `tasks/precheck.yml` to enable them.

## Adding scenarios

To test another OS family or backend, add a sibling directory under `molecule/` with its own `molecule.yml` pointing `provisioner.playbooks.*` at `../resources/playbooks/*.yml`. The verify contract is fixed — any scenario that gets the role to run will be assertable the same way.
