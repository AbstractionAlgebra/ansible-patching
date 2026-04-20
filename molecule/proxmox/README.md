# Molecule scenario: Proxmox VE

Exercises the `common_patching` role on real Proxmox VE VMs cloned from
cloud-init templates. Uses the [`molecule-proxmox`](https://github.com/meffie/molecule-proxmox)
driver (v1.1.0 targeted) — not the `default`/`delegated` driver — so
create/destroy are handled natively by the plugin.

## Prerequisites

### Python + Ansible

Install into the project-local venv described in [`molecule/README.md`](../README.md#one-time-setup):

```bash
# From the repo root
source .venv/bin/activate
pip install -r molecule/requirements.txt
```

`molecule/requirements.txt` already pins `molecule-proxmox`, `proxmoxer`, and `requests` at the versions this scenario expects.

### Ansible collections

`molecule-proxmox` drives `community.general.proxmox_kvm` under the hood.
**Version 1.x of the driver is not compatible with `community.general` >= 10.7.0**
because `proxmox_kvm` was split out into `community.proxmox` in that release.

Pick one of:

```bash
# Option A — pin community.general below the split:
ansible-galaxy collection install 'community.general:<10.7.0'

# Option B — install both (driver still references community.general.*,
# but having community.proxmox present avoids other warnings on new setups):
ansible-galaxy collection install community.general community.proxmox
```

## Cloud-init templates

The scenario expects four templates to exist on the target Proxmox node:

| Platform         | `template_name`                |
| ---              | ---                            |
| patch-ubuntu2204 | `ubuntu-2204-cloudinit-tmpl`   |
| patch-ubuntu2404 | `ubuntu-2404-cloudinit-tmpl`   |
| patch-rhel8      | `rhel-8-cloudinit-tmpl`        |
| patch-rhel9      | `rhel-9-cloudinit-tmpl`        |

**Important — RHEL vs Rocky:** `roles/common_patching/tasks/main.yml` gates
the RHEL task branch on `ansible_distribution == 'RedHat'`. Rocky and Alma
report as `Rocky` / `AlmaLinux` and fall through to the unsupported branch.
Use true RHEL templates (or adjust the role) if you want to exercise the
RHEL code path.

Build a template once per OS (abbreviated — see
<https://pve.proxmox.com/wiki/Cloud-Init_Support>):

```bash
# On the Proxmox node, as root:
wget https://cloud-images.ubuntu.com/jammy/current/jammy-server-cloudimg-amd64.img
qm create 9000 --name ubuntu-2204-cloudinit-tmpl --memory 2048 --cores 2 --net0 virtio,bridge=vmbr0
qm importdisk 9000 jammy-server-cloudimg-amd64.img local-lvm
qm set 9000 --scsihw virtio-scsi-pci --scsi0 local-lvm:vm-9000-disk-0
qm set 9000 --ide2 local-lvm:cloudinit
qm set 9000 --boot c --bootdisk scsi0
qm set 9000 --serial0 socket --vga serial0
qm set 9000 --agent enabled=1
qm set 9000 --ciuser ansible --sshkey /root/.ssh/molecule_ansible.pub
qm template 9000
```

Each template must have: qemu-guest-agent installed, an `ansible` user with
passwordless sudo, and the molecule SSH pubkey in `authorized_keys`.

## Credentials

Create an API token in Proxmox: **Datacenter -> Permissions -> API Tokens**.
Give the token's user the `PVEVMAdmin` role on the relevant node or pool
(plus `Datastore.AllocateSpace` on the storage).

Either export env vars:

```bash
export PROXMOX_API_HOST=pve01.example.lan
export PROXMOX_API_USER=molecule@pve
export PROXMOX_API_TOKEN_ID=molecule-ci
export PROXMOX_API_TOKEN_SECRET=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
export PROXMOX_NODE=pve01
export PROXMOX_SSH_IDENTITY_FILE=~/.ssh/molecule_ansible
```

...or copy `proxmox_vars.yml.example` to `proxmox_vars.yml` (gitignored at
the repo root) and source it into your shell before running molecule.

## Running

```bash
molecule test -s proxmox          # full create -> prepare -> converge -> idempotence -> verify -> destroy
molecule converge -s proxmox      # keep VMs up for inspection
molecule destroy -s proxmox       # tear down
```
