"""Generate a candidate OpenSSH configuration for administrator review."""
KEY_DIRECTORY = "/etc/modern-script/ssh-keys"

def candidate_config():
    return f"""Match Group msvpn_clients
    AuthorizedKeysFile {KEY_DIRECTORY}/%u
    AuthorizedKeysCommand none
    TrustedUserCAKeys none
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding local
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    GatewayPorts no
    PermitTTY no
    MaxSessions 0
Match all
"""
