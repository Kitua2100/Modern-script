# Security policy

## Supported versions

Security fixes are currently applied to the default branch, `main`. This
project is a deployment preview; it is not a supported production VPN
management platform. Do not expose a server or production credentials to
unreviewed code from this repository.

## Reporting a vulnerability

Do not open a public issue or pull request containing credentials, private
keys, personal data, server addresses, or exploit details.

Use GitHub's **Report a vulnerability** feature on this repository to submit
a private security advisory once private vulnerability reporting is enabled
in the repository's security settings. Include the affected commit,
component, impact, and safe reproduction steps. Do not include working
secrets in the report. Until that feature is enabled, do not publish sensitive
details in issues or pull requests; contact the maintainer through the
official project contact route.

## Secret handling

- Never commit passwords, API tokens, private keys, client profiles, CA
  material, database files, or live server configuration.
- Revoke or rotate any credential that may have been exposed. Removing it
  from the latest commit does not remove it from Git history.
- Keep local secrets outside the repository and restrict their file
  permissions.
- Review generated VPN profiles and configuration files before sharing them.
- Do not paste production logs without removing credentials and personal data.

## Ongoing public repository safety

Review every branch, tag, commit history, workflow log, issue, pull request,
release asset, and generated artifact for secrets and private infrastructure
details. Run a full-history secret scan. Confirm that all contact details and
test-environment disclosures are intentionally public.

The project must not be described as production-ready until its documented
lifecycle, revocation, expiry, recovery, monitoring, and isolation tests pass.
