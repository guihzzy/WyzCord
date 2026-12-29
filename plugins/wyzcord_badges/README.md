<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# wyzcord Badges

Every wyzcord downloads the whole list from [wyzcord.dev/badges.json](https://wyzcord.dev/badges.json) at start and every
hour, so nobody's Discord id is sent anywhere. The list and the icons are kept in `~/.local/share/wyzcord/` and work offline.

wyzcord.dev also uses this to count the PCs that run wyzcord, by the IP addresses that load the list. The count only saves
totals, but the server's log, which it's made from, keeps the addresses for about 2 weeks. More is on the
[privacy page](https://wyzcord.dev/privacy/). With the plugin off, you aren't counted.

To give someone a badge, add a line with their Discord user id to `site/badges.json` and deploy the site
(`tools/deploy-site.sh`):

    "123456789012345678": [{"id": "wyzcord-contributor", "description": "wyzcord contributor", "icon": "wyzcord-contributor-8"}]

`icon` is the name of a file in `site/badges/`, without `.png`. `tools/make-images.py` draws the ones for `wyzcord-dev` and
`wyzcord-contributor`. Phoenix keeps badge icons by name, so a changed icon needs a new name, and it shows only the first
frame of an animated one.

Port of Vencord's [BadgeAPI](https://github.com/Vendicated/Vencord/tree/main/src/plugins/_api/badges).
