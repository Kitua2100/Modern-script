# Legacy installer comparison

The source review covers [Kitua2100/script at fe31238](https://github.com/Kitua2100/script/tree/fe312385787a2ebec4d0f807f616faece56a7d8a)
and [Modern-script at b041f65](https://github.com/Kitua2100/Modern-script/tree/b041f65b75a238769d3c497ef19818d0a842d564).
The legacy Ubuntu minimum and AMD64 gates admit the Oracle Ubuntu 24.04.5
AMD64 test host. An end-to-end legacy install on that host is unverified.
Its installer can overwrite SSH and proxy configuration, so the compatibility
review used source inspection without executing it against the working server.

| Area | Legacy implementation | Modern-script decision |
| --- | --- | --- |
| Packages | The Ubuntu branch adds a third-party HAProxy PPA and pins `haproxy=2.0.*`. Ubuntu 24.04 ships HAProxy 2.8. The Debian branch writes older fixed backports sources. | Use distribution package candidates, with a verified Xray binary. A version gate alone does not prove that a package pin can be satisfied. |
| Host changes | The installer runs a distribution upgrade, purges firewall packages, replaces `sshd_config`, and schedules a reboot. | Keep host firewall and SSH under the operator's control. Use explicit, protocol-specific deployment steps. |
| TLS and monitoring | The legacy menu reports certificate expiry. The installer also grants mode 0777 to the Xray TLS key and has an outbound Telegram notification with embedded credentials. | Report certificate expiry using OpenSSL, without reading the private key contents. Keep TLS keys private and status reporting local. |
| Service visibility | The legacy installer starts several services and presents a server menu. | Show the deployed Modern-script Xray units, Certbot timer and UTC clock in the read-only panel. |
| Accounts and other protocols | The legacy installer deploys packaged menus and multiple service components. Their current runtime behavior and packaged binaries were outside this review. | Keep account management as a metadata preview until service provisioning and expiry enforcement are verified. Track protocol support per platform. |

The legacy README and LICENSE state different license terms. This update
ports ideas through existing Modern-script code. It imports no legacy source
files, remote installers, or binaries.

[Ubuntu 24.04 HAProxy package](https://packages.ubuntu.com/noble/net/haproxy)
