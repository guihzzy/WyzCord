#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Is the native code the same as before, function by function? How to use it: same_code.py.
here=$(dirname "$0")
py=$here/../../.venv/bin/python
[ -x "$py" ] || py=python3
exec "$py" "$here/same_code.py" "$@"
