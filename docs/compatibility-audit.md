# Compatibility audit

Original installer: Kitua2100/script, genz.sh. Inspection identified hardcoded HAProxy PPAs and backports, obsolete python package, incorrect Debian numeric version comparisons, forced distribution upgrades, firewall removal, unverified external installers and overly permissive TLS key permissions. Do not reproduce these behaviors.

Candidate targets: Ubuntu 20.04, 22.04, 24.04, 26.04 and Debian 11, 12, 13; AMD64 and ARM64. Older distributions are not production targets. Verify security maintenance for each host.

Run bash deployment/check-packages.sh for a read-only audit of local package candidates and runtime versions. Missing candidates must be reported rather than silently installing from obsolete repositories.

Known blocker: the VMess service uses LoadCredential, introduced in systemd 247, so Ubuntu 20.04 needs a different restricted service identity and configuration permission strategy.

Acceptance gates per platform: package resolution, isolated installation, configuration validation, service startup, authenticated connectivity, expiry enforcement, reboot persistence and uninstall without damaging existing services. None of these gates has yet been verified across the matrix.
