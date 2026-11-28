"""Generate a candidate OpenSSH configuration for administrator review."""
def candidate_config():
    return """Match Group msvpn_clients
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding local
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    GatewayPorts no
    PermitTTY no
    MaxSessions 0
Match all
"""
