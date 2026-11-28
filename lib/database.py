"""Shared schema initialization for the local management panel."""
from lib.accounts import initialize
from lib.ssh_ownership import initialize_ownership
from lib.usage import initialize_usage
from lib.admin_views import initialize_resellers

def initialize_all(db):
    initialize(db)
    with db:
        initialize_ownership(db)
        initialize_usage(db)
        initialize_resellers(db)
