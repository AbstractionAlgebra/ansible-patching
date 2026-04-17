# ansible-patching

Small Ansible repo for routine Linux package patching.

## Contents

- `patch_linux.yml`: companion playbook that targets hosts and runs the role
- `roles/common_patching`: distro-aware patching role for supported Ubuntu and RHEL hosts

## Usage

```bash
ansible-playbook -i inventory patch_linux.yml
```

## Per-environment configuration

Example `group_vars` files are provided in `group_vars.examples/`. Copy them to `group_vars/` and customize for your inventory groups. See [group_vars.examples/README.md](group_vars.examples/README.md) for details.

## Role documentation

See the role README for supported platforms, variables, behavior, and limitations:

- [common_patching role README](roles/common_patching/README.md)
