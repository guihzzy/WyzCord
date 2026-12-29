# SPDX-License-Identifier: GPL-3.0-or-later
"""Hides how many friend requests are waiting, and message requests on the Home button. Their row keeps its number,
because Phoenix hides the row without it."""

from wyzcord_api import define_settings

NAME = "NoPendingCount"
DESCRIPTION = "Removes the badges for waiting friend and message requests"
CATEGORY = "Appearance"
NATIVE = True
RESTART_NEEDED = True

SETTINGS = define_settings(
    NAME,
    {
        "messageRequests": {
            "type": "bool",
            "label": "Message requests",
            "description": "Leaves them out of the Home button's badge too",
            "default": True,
        },
        "nitroOffers": {
            "type": "bool",
            "label": "Nitro offers",
            "description": "Hides the label next to Nitro too, when Discord has an offer for you",
            "default": False,
        },
    },
)
