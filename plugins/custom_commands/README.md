<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Custom Commands

Add each command in the settings as `name = message`:

    greet = Hello {{who}}
    bye = See you {{when=tomorrow}}

Discord suggests `/greet` when you type `/`, and asks for the blanks. `ephemeral` shows the result only to you.
The message is sent as typed: other plugins such as TextReplace don't change it.

Typed with a dot they work too: `.greet Ven` sends "Hello Ven", `.bye` sends "See you tomorrow". With more than one blank, name them:
`.greet who=Ven; mood=happy`. `\n` is a line break, and `ephemeral` at the end (or `ephemeral=true`) shows the result only to you.

If a blank is empty, or there is more after the name than the command takes, nothing is sent. Only you then see why, with what
you typed. To send such a text as it is, put a `\` in front: `\.greet`.

Port of Vencord's [customCommands](https://github.com/Vendicated/Vencord/tree/main/src/plugins/customCommands).
