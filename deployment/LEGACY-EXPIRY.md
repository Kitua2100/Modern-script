# Legacy and Modern-script expiry

The [legacy menu archive](https://github.com/Kitua2100/script/blob/fe312385787a2ebec4d0f807f616faece56a7d8a/ubuntu/menu.zip)
at `fe31238` was inspected as data. The entries `addssh`, `addws`, `xp`,
`tendang`, `cekssh`, and `cekws` were read without executing them.

| Behavior | Legacy script | Modern-script |
| --- | --- | --- |
| SSH expiry | Creates day-based Linux account expiry. The nightly `xp` job scans expiry fields for Linux accounts and force-deletes expired users. | Issued keys carry a UTC expiry. The optional timer verifies ownership, removes inactive keys, and signals the managed account’s OpenSSH workers. |
| VMess expiry | The nightly job edits tagged account sections and restarts the shared Xray service. | Standalone VMess sync filters active subscriptions, validates the new configuration and applies it when changed. A restart can interrupt other clients on that instance. The shared WebSocket bundle still uses static credentials. |
| SSH concurrent sessions | `tendang` estimates counts from SSH logs and processes and can kill collected PIDs or delete users. | Revocation targets verified OpenSSH workers using stable Linux process handles. Per-account concurrency limits still need an enforcement design. |
| VMess sharing and quotas | Counts IPs from recent access logs. Legacy limit routines can remove user configuration and restart Xray. | The usage model stores quota and connection limits. Live services still need reliable admission and accounting integration. An IP count is not a device or person count. |

Premium subscriptions and renewals accept days or a last valid UTC date.
For example, `2027-01-05` expires at `2027-01-06 00:00:00 UTC`. Trials
continue to accept minutes. For SSH cleanup see [the managed SSH guide](SSH.md).
No legacy code, credentials or menu binaries were imported.
