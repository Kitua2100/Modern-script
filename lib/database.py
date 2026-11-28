"""Shared schema initialization for the local management panel."""
from lib.accounts import initialize
from lib.ssh_ownership import initialize_ownership
from lib.usage import initialize_usage
from lib.admin_views import initialize_resellers

from lib.vmess_accounts import initialize_vmess

def initialize_all(db):
    db.execute('PRAGMA foreign_keys=ON')
    initialize(db)
    with db:
        initialize_ownership(db)
        initialize_usage(db)
        initialize_resellers(db)
        initialize_vmess(db)
