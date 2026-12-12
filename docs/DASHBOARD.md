# Modern Script Dashboard

The dashboard is a React + TypeScript + Vite single-page application in web/. It talks to the Go API using same-origin /api/v1 routes.

## Local development

Terminal 1:
```sh
go run ./cmd/modern-script-api
```

Terminal 2:
```sh
cd web
npm install
npm run dev
```

Open the Vite development URL printed in the terminal. The Vite proxy forwards /api and /healthz to 127.0.0.1:8788. For local HTTP development only, set MODERN_SCRIPT_COOKIE_SECURE=false before starting the API if your browser does not accept secure localhost cookies. Never disable secure cookies in a deployed environment.

## Build

```sh
cd web
npm install
npm run build
```

The production assets are written to web/dist. The example unprivileged systemd unit is deployment/modern-script-api.service; install the API binary at /opt/modern-script/bin/modern-script-api and run it as a dedicated modern-script service account. The unit confines writable state to /var/lib/modern-script and drops Linux capabilities. The example Nginx site in deployment/nginx-modern-script.conf serves those assets and reverse-proxies /api/ to the loopback-only API. Configure a real domain and valid TLS certificate before enabling the site. Keep the API bound to 127.0.0.1:8788; do not expose it directly to the Internet.

## Browser security

- Session tokens are held only in a Secure, HttpOnly, SameSite=Strict cookie; they are never placed in localStorage or returned in JSON.
- A separate readable CSRF cookie is paired with the X-CSRF-Token header. Mutating requests require both a matching token and a same-origin Origin header.
- The API does not enable cross-origin resource sharing.
- The API requires MFA enrollment before host inventory, operations, audit or administrator management are available. Each account can enroll a TOTP authenticator before proceeding.
- The UI is not an authorization boundary. Every protected endpoint enforces role permissions server-side.
- The API has request size limits, security headers and bounded per-client login/MFA throttling.
- The dashboard supports password rotation, one-time MFA recovery-code generation, and global sign-out. Recovery codes are shown once; store them offline.

## Recovery and key custody

The local mfa.key file encrypts authenticator secrets in SQLite. It is created with mode 0600 alongside the database. Back up the database and this key together, and restrict both to the service account. If the key is lost, stored authenticator secrets cannot be decrypted.

For a locked-out administrator, use trusted local console access and run:
```sh
modern-script admin reset-password
```
This resets that administrator's password, clears their MFA enrollment and revokes all of their active sessions. The account must enroll MFA again before using management functions. This command is not exposed through the web API.

## Current operation scope

The dashboard currently supports host detection and the allow-listed managed-file.replace operation. Set MODERN_SCRIPT_MANAGED_ROOT to an existing dedicated directory that contains only files Modern Script is allowed to manage. Do not point it at /, /etc, a home directory, or a directory containing administrator-managed system files. The operation engine does not execute shell commands.

This remains a pre-release control plane. Review the security model and test restore/recovery procedures before using it on a production VPS.

## Manual installation outline (review before using on a host)

This is a deployment template, not an automated installer. First build the Go API binary and dashboard assets in a disposable Ubuntu/Debian build environment. Copy the binary to /opt/modern-script/bin/modern-script-api and the contents of web/dist to /opt/modern-script/web/dist. Create a dedicated unprivileged service account and install the sample systemd unit:

```sh
sudo useradd --system --home-dir /var/lib/modern-script --shell /usr/sbin/nologin modern-script
sudo install -d -o modern-script -g modern-script -m 0700 /var/lib/modern-script
sudo install -d -o root -g root -m 0755 /opt/modern-script/bin /opt/modern-script/web/dist
sudo install -m 0644 deployment/modern-script-api.service /etc/systemd/system/modern-script-api.service
sudo systemctl daemon-reload
sudo systemctl enable --now modern-script-api
```

Bootstrap the first administrator as the service account so the CLI uses the same database and MFA key as the API:

```sh
sudo -u modern-script env MODERN_SCRIPT_DB=/var/lib/modern-script/modern-script.db /opt/modern-script/bin/modern-script admin bootstrap
```

Configure DNS and valid TLS certificates, review deployment/nginx-modern-script.conf, then enable the Nginx site. Do not open port 8788 publicly. Confirm the API is listening only on 127.0.0.1 and verify the HTTPS dashboard before granting any administrator accounts. These steps do not grant the API root privileges; the managed-file operation remains confined to /var/lib/modern-script/managed.
