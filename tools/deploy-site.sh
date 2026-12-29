#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Uploads site/ to the server. Its name isn't in the repo: set WYZCORD_DEPLOY_HOST or put it in
# ~/.config/wyzcord/deploy-host.
set -euo pipefail
cd "$(dirname "$0")/.."
HOST=${WYZCORD_DEPLOY_HOST:-$(cat "${XDG_CONFIG_HOME:-$HOME/.config}/wyzcord/deploy-host" 2>/dev/null || true)}
[[ -n "$HOST" ]] || { echo "set WYZCORD_DEPLOY_HOST or ~/.config/wyzcord/deploy-host" >&2; exit 1; }
if grep -rn TODO site/; then echo "something in site/ isn't filled in yet" >&2; exit 1; fi
rsync -a --delete --exclude CNAME site/ "$HOST:/var/www/wyzcord.dev/"
echo "deployed to https://wyzcord.dev"
