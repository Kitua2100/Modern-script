# Signed release and one-command bootstrap

ModernScript release archives are built for Linux AMD64 and ARM64. GitHub
Actions signs both the SHA-256 checksum manifest and the bootstrap script
with Sigstore keyless signing backed by GitHub Actions OIDC. The workflow also
publishes a GitHub build-provenance attestation for the checksum manifest.

## Verify and run the bootstrap

Install the Sigstore cosign CLI first. The following command downloads the
bootstrap and its signature bundle, verifies the GitHub Actions workflow
identity before executing it, then downloads and verifies the selected
architecture archive before extracting anything:

\`\`\`bash
tmp="$(mktemp -d)" && \
curl -fsSL https://github.com/Kitua2100/Modern-script/releases/latest/download/bootstrap.sh -o "$tmp/bootstrap.sh" && \
curl -fsSL https://github.com/Kitua2100/Modern-script/releases/latest/download/bootstrap.sh.sigstore.json -o "$tmp/bootstrap.sh.sigstore.json" && \
cosign verify-blob --bundle "$tmp/bootstrap.sh.sigstore.json" \
  --certificate-identity-regexp '^https://github.com/Kitua2100/Modern-script/.github/workflows/release.yml@refs/tags/v.*$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com "$tmp/bootstrap.sh" && \
sudo bash "$tmp/bootstrap.sh" && rm -rf "$tmp"
\`\`\`

The bootstrap verifies the signed checksums.txt bundle and the SHA-256 digest
of the selected AMD64 or ARM64 release archive. It rejects unsupported OS
versions, unsafe archive paths, links and special files, refuses to overwrite
an existing /opt/modern-script installation, extracts as root-owned files and
then invokes the actual service installer.

By default it installs SSH. Set MODERN_PROTOCOLS to a comma-separated list
from ssh,wireguard,shadowsocks,xray,openvpn to select additional adapters.
Their required endpoint/domain settings must be supplied as environment
variables. For example, Xray requires MODERN_XRAY_VERSION,
MODERN_XRAY_DOMAIN and MODERN_XRAY_EMAIL.

The release workflow also publishes provenance for checksums.txt. The
bootstrap currently verifies the Sigstore identity and checksum manifest;
the provenance attestation remains separately inspectable with GitHub CLI:

\`\`\`bash
gh attestation verify checksums.txt --repo Kitua2100/Modern-script
\`\`\`

Do not run a release on a production server until the clean-VM installation,
client lifecycle, reboot and encrypted restore acceptance gates pass.
