# Privileged helper deployment

The API and privileged helper are separate processes. The helper is a deliberately
small root-owned Unix-socket service; it supports only bounded managed-file
replacement and deletion. It does not accept shell commands, executable paths,
arbitrary arguments, or caller-selected managed roots.

## Provisioning requirements

1. Create a dedicated unprivileged API account and a dedicated group shared with
   the helper socket. Record the API account's numeric UID and shared group's GID.
2. Create the shared group `modern-script-api` and add only the unprivileged API account to it. Create `/var/lib/modern-script/managed` as root:modern-script-api mode 0750. All nested directories must be root:modern-script-api mode 0750; managed files must be root:modern-script-api mode 0640. The helper rejects a root or parent directory with incorrect ownership, missing group read/execute, or group/world write access.
3. Install the helper binary as root:root mode 0755 at
   `/usr/local/libexec/modern-script-helper`.
4. Edit `deployment/modern-script-helper.service`: replace the example API UID
   and GID with the actual numeric values. Ensure the API process belongs to
   that group. Do not run the API as root.
5. Enable the helper service before configuring the API with
   `MODERN_SCRIPT_HELPER_SOCKET=/run/modern-script/helper.sock`.
6. Configure the API's `MODERN_SCRIPT_MANAGED_ROOT` to exactly the same managed
   directory. Keep both values in root-owned service configuration.
7. Start with a disposable managed root and verify replace, stale-hash rejection,
   delete/restore, API authentication, role permissions, and restart recovery.

The helper uses Linux `openat2` resolution with beneath/no-symlink constraints,
checks Unix peer credentials, enforces a single configured root, compares the
reviewed SHA-256 before mutation, fsyncs file and parent directory, and has a
short request deadline. Its systemd unit is a template: UID/GID and filesystem
ownership must be deliberately provisioned before enablement.

Do not grant the helper additional capabilities or expose its socket outside the
local host. Package, service, firewall, user, SSH, and arbitrary system changes
are intentionally unsupported.
