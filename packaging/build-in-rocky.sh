#!/usr/bin/env bash
# Runs inside the Rocky Linux 8 container started by build.sh
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

dnf -y install python3.12 python3.12-pip binutils file-libs
python3.12 -m pip install --only-binary :all: pyinstaller -r requirements.txt
# The libmagic of Rocky cannot read the database of newer systems, so ship its own
python3.12 -m PyInstaller --noconfirm --onefile --name pymorg \
    --add-data /usr/share/misc/magic.mgc:. \
    --runtime-hook "$PWD/packaging/magic_hook.py" \
    --workpath /tmp/build --specpath /tmp/build --distpath dist main.py
