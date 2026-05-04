# Molecule scenario: `vsphere`

Runs the `common_patching` role against real VMware vSphere VMs cloned from
cloud-init templates on a vCenter you control. Uses Molecule's delegated
driver + `community.vmware` / `vmware.vmware`.

## Prerequisites

1. **Python deps on the control host:**
   ```bash
   pip install pyvmomi molecule molecule-plugins ansible-core
   ```
2. **Collections:**
   ```bash
   ansible-galaxy collection install community.vmware community.crypto vmware.vmware
   ```
   `vmware.vmware` is the forward-looking replacement for several
   `community.vmware` modules — pin versions in your own `requirements.yml`
   (see Known issues).
3. **vCenter account** with permissions to clone, customize, and delete
   VMs in the target folder/datastore/cluster.
4. **Cloud-init templates** — one per OS, named:
   - `tmpl-ubuntu-2204-cloudinit`
   - `tmpl-ubuntu-2404-cloudinit`
   - `tmpl-rhel-8-cloudinit`
   - `tmpl-rhel-9-cloudinit`

   Build these separately with Packer (HashiCorp's `vsphere-iso` builder is
   the standard path). One template per OS, cloud-init installed with
   `datasource_list: [VMware, NoCloud]` so the `guestinfo.userdata`
   injection in `create.yml` lands. Rocky/Alma work for the RHEL slots
   **only** if you're okay with the role marking them unsupported — see
   the role compatibility note below.

   **Required template hardware (all four templates):**
   - **Firmware:** EFI. In Packer's `vsphere-iso`, set `firmware = "efi"`
     (or `"efi-secure"` if you want Secure Boot enabled).
   - **Machine type / chipset:** the `vmware_guest` clone targets ESXi's
     native virtualization, so this maps to a recent VM hardware version
     with EFI support — **vmx-19 or later** is the minimum that's clean
     with the `q35`-equivalent chipset and modern UEFI. Set
     `vm_version = 19` (or higher) on the Packer builder.
   - **CPU type:** **host-mode CPU** — leave Packer's CPU options at the
     defaults (no EVC mode, no manually-set CPU vendor/model). The cluster
     should be EVC-disabled for the templated VMs, or all hosts should
     present the same CPU family so guests see the host CPU unchanged.
   - **Memory:** at least **6144 MiB**. Molecule sets `memory_mb: 6144`
     at clone time, so the template's memory is overridden, but build
     templates with this floor in mind so you don't surprise yourself if
     you ever boot the bare template.

## Credentials

Copy the example vars file and fill in real values:
```bash
cp molecule/vsphere/vsphere_vars.yml.example /secure/path/vsphere_vars.yml
$EDITOR /secure/path/vsphere_vars.yml
export MOLECULE_VSPHERE_VARS=/secure/path/vsphere_vars.yml
```

`vsphere_vars.yml` (without `.example`) is gitignored at the repo root. Do
not commit it.

The env var is read by `molecule.yml`'s `provisioner.env` and passed
through to `create.yml` / `destroy.yml`, which load it via `vars_files`.

## Running

```bash
# Full cycle: create -> prepare -> converge -> idempotence -> verify -> destroy
molecule test -s vsphere

# Iterate on just the role:
molecule converge -s vsphere
molecule verify -s vsphere
molecule destroy -s vsphere
```

## Role compatibility with RHEL-ish templates

`roles/common_patching/tasks/main.yml` gates the RHEL path strictly on
`ansible_distribution == 'RedHat'` and
`ansible_distribution_major_version in ['8', '9']`. Rocky Linux reports
`ansible_distribution == 'Rocky'` and Alma reports `AlmaLinux`, so neither
will match. The role's rescue path in `main.yml` does not set the RHEL
branch — it simply skips the distro task include, runs postcheck with
`common_patching_supported_os` gating those too, and summary records the
host as `unsupported` (or `skipped` depending on earlier state).

**Net effect:** Rocky/Alma templates will not exercise the RHEL patching
code. Use actual RHEL templates for this scenario, or accept that those
platforms will be marked unsupported.

## Known issues

- `community.vmware` modules are progressively migrating to
  `vmware.vmware`. Some modules (e.g. info modules, guest customization
  shapes) have already moved. Pin collection versions in your own
  `requirements.yml` to avoid a surprise break; this scaffold uses
  `community.vmware.vmware_guest` which is still the stable path as of
  early 2026 but is on the deprecation shortlist.
- The `guestinfo.userdata` injection requires the template's cloud-init
  to list `VMware` (or `VMwareGuestInfo`) in its `datasource_list`.
