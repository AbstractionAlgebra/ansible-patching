# Molecule scenario: `libvirt`

Spins up real local KVM VMs via libvirt and runs `patch_linux.yml` against them.
Uses Molecule's delegated (`default`) driver plus the `community.libvirt`
collection; `create.yml` and `destroy.yml` own the full VM lifecycle.

## Host prerequisites

The host must support KVM hardware virtualization — `/dev/kvm` must exist
and the CPU must expose `vmx` (Intel) or `svm` (AMD). Run
`virt-host-validate qemu` to confirm before installing anything else.
Bare-metal Linux is the easy path; a VM-as-host works only with nested
virtualization enabled and exposed (e.g. on VMware ESXi: enable
"Hardware-assisted virtualization" on the guest; on Proxmox: pass
`--cpu host,+vmx` or set `cpu: host` on a Proxmox-hosted L1).

Install on the workstation that runs `molecule`:

- `libvirt-daemon-system`, `libvirt-clients`, `qemu-kvm`, `qemu-utils`
  (Debian/Ubuntu) or `libvirt`, `qemu-kvm` (Fedora/RHEL)
- `cloud-image-utils` (Debian/Ubuntu — provides `cloud-localds`) or the
  equivalent package on your distro. `genisoimage` / `xorriso` alone is
  not enough: `create.yml` calls `cloud-localds` directly.
- `qemu-img` (usually bundled with qemu-utils)
- `ovmf` (Debian/Ubuntu) or `edk2-ovmf` (Fedora/RHEL) — every domain boots
  UEFI from `OVMF_CODE_4M.fd` + `OVMF_VARS_4M.fd` (paths are pinned in
  `create.yml`; we don't use libvirt's `firmware='efi'` auto-resolver
  because libvirt 10.x on Ubuntu 24.04 fails to fall through to the
  non-secboot descriptor).
- `libvirt-dev` (Debian/Ubuntu) or `libvirt-devel` (Fedora/RHEL) — needed
  by `pip install libvirt-python`, which is in `molecule/requirements.txt`
  because `community.libvirt.virt` imports it at runtime.
- Your user added to the `libvirt` group, logged out + back in, so
  `qemu:///system` works without sudo.
- Ansible collections: `community.libvirt` and `ansible.posix`.
  (A consolidated `requirements.yml` is being added separately.)

Verify libvirt is healthy before running:

```
virsh -c qemu:///system list --all
virsh -c qemu:///system net-list --all
```

## Running

```
molecule test -s libvirt       # full create -> prepare -> converge -> idempotence -> verify -> destroy
molecule converge -s libvirt   # iterate on the role against existing VMs
molecule verify -s libvirt     # rerun assertions only
molecule destroy -s libvirt    # tear down
```

## Platforms

| Name                | OS base                    | Memory (MiB) | vCPU |
| ------------------- | -------------------------- | ------------ | ---- |
| patch-ubuntu2204    | Ubuntu 22.04 cloud qcow2   | 6144         | 2    |
| patch-ubuntu2404    | Ubuntu 24.04 cloud qcow2   | 6144         | 2    |
| patch-rocky8        | Rocky Linux 8 cloud qcow2  | 6144         | 2    |
| patch-rocky9        | Rocky Linux 9 cloud qcow2  | 6144         | 2    |

Every domain boots with the same hardware contract, set in `create.yml`:

- **Machine type:** `q35`
- **Firmware:** UEFI without Secure Boot — explicit `<loader>` pointing at
  `/usr/share/OVMF/OVMF_CODE_4M.fd` plus a per-domain nvram from
  `/usr/share/OVMF/OVMF_VARS_4M.fd`
- **CPU model:** `host-passthrough` (the host CPU is exposed unchanged)

A full scenario run therefore wants ~24 GiB of free RAM on the host
(4 VMs × 6 GiB) plus the upstream qcow2 cache.

## Image cache

Upstream qcow2s are downloaded once into `~/.cache/molecule-libvirt/images/`.
Per-instance overlay disks and cloud-init seed ISOs live in the scenario's
Molecule ephemeral directory (`~/.cache/molecule/<project>/libvirt/libvirt-state/`)
and are removed on `destroy`.

Wipe the whole cache to force a fresh image pull:

```
rm -rf ~/.cache/molecule-libvirt
```

The per-scenario SSH keypair also lives at `~/.cache/molecule-libvirt/id_ed25519{,.pub}`
— delete it to rotate.

## Known issues

- **libvirt >= 10.4 networking**: if DHCP leases never appear, check
  `virsh net-list --all`. If `default` is inactive, `virsh net-start default`
  (and `virsh net-autostart default` to persist).
- **Rocky counts as RHEL-family.** The role accepts `RedHat`, `Rocky`, and
  `AlmaLinux` on `ansible_distribution`. Rocky cloud images therefore
  exercise the full RHEL patch path — no subscription needed for local
  testing. True RHEL (`ansible_distribution: RedHat`) still works if you
  swap in a RHEL qcow2, but it isn't required.
- **Disk space**: cloud-init qcow2s are thin-provisioned but the overlay +
  cache will still consume a few GB per platform on first run.

## Collections used by this scenario

The consolidated `requirements.yml` must include:

- `community.libvirt`
- `ansible.posix` (pulled in transitively by several modules)
