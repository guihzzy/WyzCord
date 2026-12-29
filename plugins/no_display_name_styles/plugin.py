# SPDX-License-Identifier: GPL-3.0-or-later
"""Replaces display_name_styles, which holds Nitro's fonts, gradients and effects for names."""

from wyzcord_api import hide_fields, never_save_emptied

NAME = "NoDisplayNameStyles"
DESCRIPTION = "Shows other people's names in plain text"
CATEGORY = "Appearance"

# gg sans in the usual colour. For None Phoenix can keep the style it cached
PLAIN = {"font_id": 11, "effect_id": 1, "colors": []}

on_dispatch, on_response = hide_fields("display_name_styles", empty=PLAIN)
on_resend = on_dispatch
on_save = never_save_emptied
