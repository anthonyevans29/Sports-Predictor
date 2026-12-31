## 2026-12-31 (#1435: the backup pull's own door on the host, shut as shipped)
- **deploy/hosting/sp_pull_offer.py** (new): offers the newest three dailies and their sums, as second names, in the one folder the pull's own login can see (ARCHITECT 2026-12-31 09:53 ET, addendum 845 items 2(a) and 3).
- **deploy/hosting/systemd/sp-pull-ssh.socket, sp-pull-ssh@.service, sp-pull-offer.service, deploy/hosting/etc/sp-pull-sshd_config** (new): a second ssh listener tied to the tailnet's interface, for file transfer alone, read-only, held in that folder. As shipped it names no port and denies every address, so it cannot start.
- **deploy/hosting/install.sh:** installs the socket and the settings file; enables nothing.
- **docs/specs/hosting-h1.md** (T12a), **docs/specs/inferred-layer.md:** the runbook's reference for the architect's blocks; the offer among the carriers.
- **The architect's read (addendum 859 item 1):** the door answers the eight requests of the pull's three steps and no others; T12a holds the order, each step's read-back and the whole undo; a copy that goes while the offer step runs is passed over; five more walls on the offer's unit.
- **tests/test_pull_door.py** (new). No timer, present-way, model, export or Desk change. Refs #1053.
