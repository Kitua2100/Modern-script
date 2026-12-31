# Release signature verification

Release assets are built on Ubuntu 24.04 for Linux amd64 and arm64. The release
workflow signs `checksums.txt` with Sigstore keyless signing backed by GitHub
Actions OIDC and publishes a GitHub build-provenance attestation.

Install cosign, download the release checksums and its `.sigstore.json` bundle,
then verify before trusting any archive:

```bash
cosign verify-blob \
  --bundle checksums.txt.sigstore.json \
  --certificate-identity-regexp '^https://github.com/Kitua2100/Modern-script/.github/workflows/release.yml@refs/tags/v.*$' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  checksums.txt
sha256sum -c checksums.txt
```

Only after both commands succeed should the archive be extracted or installed.
Use protected version tags and require review of changes to release workflows.
The signed checksum manifest authenticates the archive hashes; the separate
GitHub provenance attestation records the build workflow and source revision.

A release is not approved merely because this workflow exists. It must complete
successfully, its signatures must verify from a clean machine, and the supported
OS test matrix and backup restore drill must pass first.
