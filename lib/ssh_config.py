"""Generate a candidate OpenSSH policy for password-authenticated SSH accounts."""
def candidate_config():
    return """PasswordAuthentication no
Match Group msvpn_clients
    AuthenticationMethods password
    PasswordAuthentication yes
    KbdInteractiveAuthentication no
    PubkeyAuthentication no
    PermitEmptyPasswords no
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
