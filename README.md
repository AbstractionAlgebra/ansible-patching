# ansible-patching

Small Ansible repo for routine Linux package patching.

## Contents

- `patch_linux.yml`: companion playbook that targets hosts and runs the role
- `roles/common_patching`: distro-aware patching role for supported Ubuntu and RHEL hosts

## Usage

```bash
ansible-playbook -i inventory patch_linux.yml
```

## Role documentation

See the role README for supported platforms, variables, behavior, and limitations:

- [common_patching role README](roles/common_patching/README.md)
