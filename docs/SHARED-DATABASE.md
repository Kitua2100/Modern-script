# Shared administrator database

The premium subscription panel, SSH management utility, and VMess synchronizer
must use the same administrator-owned SQLite database:

`/root/.modern-script/accounts.db`

The path is resolved from the effective administrator account's home directory.
The database directory must be owned by that account and have mode 0700. The
database file must be a regular file owned by that account with no group or
other permissions. Symlinks are rejected.

## Running the premium panel

The panel must run with administrator privileges. The menu elevates it only
from a root-owned checkout whose files and parent directories are not writable
by group or other users. Install the trusted checkout under a location such as
`/opt/modern-script` with `root:root` ownership. The panel repeats the
checkout validation before importing project modules, so direct invocation
from a user-writable clone is also rejected.

## Existing installations and migration

Older panel runs made as a normal user may have created
`~/.modern-script/accounts.db` in that user's home directory. These records
are not automatically copied into the administrator database. Back up the
old database and arrange a reviewed migration before switching an existing
server. Do not delete the old database until migrated records have been
checked. The current change intentionally does not overwrite, move, or merge
any existing database.

## Verification

The database-path tests cover effective-user path selection, private directory
creation, and symlink rejection. The CI panel check exercises both refusal of
a user-writable workspace and startup from a trusted root-owned checkout.
A successful CI run is still required before merging.
