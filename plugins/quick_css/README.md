<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# QuickCSS

The easy way is wyzcord's Themes page: take a ready-made set, or click a square and pick a colour. The first pick switches QuickCSS on.
Picked colours are kept in settings.json and never written to the CSS file. Where both set a colour, the picked one wins;
"Reset" brings back the file's. The file in turn wins over themes, and themes over ClientTheme.

## The CSS file

"Edit CSS File" on the same page opens `quickcss.css`. Discord's native app has no CSS, so only the colour variables count. Selectors, fonts, sizes and images are ignored.

    :root {
      --background-primary: #1e1f22;      /* the names Vencord themes use */
      --text-default: rgb(240 240 240);   /* or Phoenix's own */
    }

`quick_css_tokens.txt` lists Phoenix's names. Colours can be hex, `rgb()`, `hsl()`, a CSS colour name, `transparent` or
`var(--name)`. If two lines set the same colour, the later one wins.

What Discord draws over the chat (menus, profiles, the emoji and sticker window, dialogs) goes with the chat's colour unless the
file sets it: `--background-floating`, or Phoenix's `--background-surface-high`, `--background-surface-higher` and `--modal-background`.

## One part of the window

The server and the channel list share a colour, and so do the chat, the member list and threads. Each can have one of its own:
the "Only ..." squares on the Themes page, or these in `quickcss.css` or a theme file:

    :root {
      --wyzcord-server-list: #1e1f22;     /* on the far left, and the bar at the top */
      --wyzcord-channel-list: #2b2d31;    /* also your direct messages */
      --wyzcord-chat: #313338;            /* also a forum's list of posts, and Friends */
      --wyzcord-member-list: #2b2d31;
      --wyzcord-threads: #2f3136;         /* threads and forum posts open beside the chat */
      --wyzcord-account-panel: #232428;   /* the box with your name, bottom left */
      --channeltextarea-background: #383a40;   /* the chat bar */
    }

A part without one keeps the colour it shares. These are never see-through. Text has the same colour in the whole window, so
don't mix very light and very dark parts. What sets a shared colour later (a pick over the file, the file over a theme) also
covers the parts set before it. An older wyzcord ignores these names.

Still shared: a forum's list of posts goes with the chat, the bar at the top with the server list, and a thread's chat bar with
the chat's.

## Gradients

Pick one under Gradient on the Themes page, or put it in `quickcss.css` or a theme file:

    :root {
      --background-primary: #1f2c63;     /* for an wyzcord without gradients */
      --background-secondary: #1b2757;
      --wyzcord-gradient: linear-gradient(135deg, #0b3038, #1f2c63 50%, #43206a);
    }

It lies behind the whole window. Two to six colours, an angle or `to right`, and percentages if you like. The file's colours
for the chat, the lists, the chat bar, single parts and what is drawn over them don't count then. Its other colours do.
Colours that would make text hard to read are drawn darker or lighter. Only you see it.

## With a Nitro theme

Your gradient and background colours are drawn instead of Discord's own Nitro theme. The theme stays saved in your account, and
shows again wherever you have no colour of your own.
