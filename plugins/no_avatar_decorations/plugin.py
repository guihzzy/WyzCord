# SPDX-License-Identifier: GPL-3.0-or-later
"""Empties avatar_decoration_data in every user object, which hides the frames around avatars."""

from wyzcord_api import hide_fields, never_save_emptied

NAME = "NoAvatarDecorations"
DESCRIPTION = "Hides the frames around other people's avatars"
CATEGORY = "Appearance"

on_dispatch, on_response = hide_fields("avatar_decoration_data")
on_resend = on_dispatch
on_save = never_save_emptied
