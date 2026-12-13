import subprocess
import sys


def test_standalone_worker_loads_all_invitation_foreign_keys():
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from app.cli.deliver_owner_invitations import OwnerInvitation; "
                "assert {key.column.table.name for key in OwnerInvitation.__table__.foreign_keys}"
                " == {'users', 'organizations'}"
            ),
        ],
        check=True,
    )
