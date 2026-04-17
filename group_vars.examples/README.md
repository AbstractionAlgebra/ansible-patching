# Group Vars Examples

These files are **examples only**. Ansible does not load them automatically.

## How to use

1. Identify your inventory group name (e.g., `servers`, `desktops`, `fileserver`).
2. Create a `group_vars/` directory at the playbook level if it does not exist.
3. Copy the relevant example file:
   ```bash
   mkdir -p group_vars
   cp group_vars.examples/servers.yml.example group_vars/servers.yml
   ```
4. Edit `group_vars/servers.yml` to match your environment.
5. Run the playbook with an inventory that defines matching groups:
   ```bash
   ansible-playbook -i inventory patch_linux.yml
   ```

## Variable precedence

Ansible variable precedence (simplified, most relevant layers):

- Role defaults (lowest) — `roles/common_patching/defaults/main.yml`
- Group vars — `group_vars/<group>.yml`
- Host vars — `host_vars/<host>.yml`
- Extra vars (highest) — `-e key=value` on the command line

Group vars override role defaults. Host vars override group vars. Extra vars override everything.

## Available variables

See the role README for the full variable reference:
[common_patching role README](../roles/common_patching/README.md)
