# Changelog

What changed in each wyzcord release, newest first. This file is generated from
`core/changelog.txt` (the list the Updater page shows) by `tools/gen_docs.py`:
edit that file, then run the script.

## [v0.2.8](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.8)

- New: OneAccountOnline, your other accounts look offline until you switch to them. (account switcher)
- MusicRichPresence: also shows songs from apps on your PC (thanks Monari).
- MusicRichPresence: also works with a custom status.
- Mac: wyzcord now loads into Discord (thanks Matt).
- WhoReacted and other plugins work again with two accounts in the account switcher.
- Themes: your gradient now also shows with a Discord Nitro theme on.

## [v0.2.7](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.7)

- Themes: server list, channel list, member list and more can have their own colour (thanks Remi).
- Risky plugins have a big red warning and ask before they get enabled.
- AutoDNDWhilePlaying: no more pings while you play (thanks wdg).
- Windows: plugins load again when the port is taken (thanks Lapius7).
- Fewer requests to Discord, with a limit per hour (makes wyzcord safer).
- Two accounts at once no longer get mixed up.
- MemberCount: online count for servers you haven't opened (thanks wdg).
- PlatformIndicators: devices show without a restart.
- Read All no longer sticks to the Discord button (thanks dyn).
- Buttons in the settings are no longer cut off when zoomed in.

## [v0.2.6](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.6)

- Fixed Discord losing connection randomly.
- Messages load again after your internet was gone.
- wyzcord stays on after Discord updates, even on slow PCs.
- wyzcord is now more optimized!
- New Plugins: ImageZoom, DirectFileDownload, StreamerModeOnStream, NoOnboardingDelay and NoF1.
- FakeNitro: see other people's emoji links as real emojis.
- SpotifyControls: volume slider, right click to copy a link.
- TypingIndicator: now shows the pictures of who is typing.
- PermissionsViewer: now shows every role in a window, and /permissions for channels.
- AutoDNDWhilePlaying: new setting to choose which games and apps count (thanks wdg).
- RoleColorEverywhere: can colour the text of messages too.
- PreviewMessage: can show files you haven't sent yet.
- petpet: use your own files and server pictures.
- Linux: install with a double click, no Python or terminal.
- NoMosaic: every picture opens large again when you click it.
- PlatformIndicators: server tags and badges are level with the name again (thanks wdg).
- New button on the Plugins page: copy your plugins list for bug reports (thanks Monari).
- Fixed double click editing the wrong message.
- a LOT of small fixes :3

## [v0.2.5](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.5)

- wyzcord's tabs now show in every Discord language.
- Added Gradients.
- Fixed themes not applying on sticker menu.
- VoiceMessages: send an mp3 as a voice message.
- Load your own plugins from a folder.
- 1 click update on Linux.
- Works with Discord PTB (canary is in the works).
- Fixed: messages could fail after a long pause, or in rare cases send twice.
- a LOT of small fixes :3

## [v0.2.4](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.4)

- Works with Discord's newest update, and Restart Discord comes back with wyzcord
- New plugins VoiceMessages, in the menu of the chat bar's +, and PreviewMessage, an eye
- New plugin AddAttachments, for messages you already sent. HideMedia hides stickers too
- New plugins ReviewDB, what people wrote about someone, and AccountPanelServerProfile
- New buttons on messages for Translate, QuickMention, HideMedia, DeArrow and more
- Translate shows the translation under the message, and can translate what you send
- AlwaysAnimate can keep avatars, icons and banners moving. BetterFolders has its own bar
- SpotifyControls: drag the progress bar, and click the song, artist or album to open it
- EditUsers, ServerInfo, ViewIcons and FriendInvites open a window of their own
- Profiles show linked accounts, permissions and the group chats you share
- UserVoiceShow marks people in voice in the member list, and names the channel in profiles
- IrcColors colours the member list, and RoleColorEverywhere names in voice and reactions
- SendTimestamps has a button in the chat bar, with a window to pick date, time and format
- JumpToTop has a button at the top of a channel, GameActivityToggle one by the microphone
- StickerPaste shows the sticker above the chat bar. ShowHiddenChannels works on macOS
- Menu entries are where you'd look for them, also for pictures, emojis and marked text
- ServerListIndicators and ReadAllNotifications show under the Home button
- CustomCommands, VcNarrator, IgnoreActivities and BetterSearch have lists to click in
- FakeProfileThemes makes the text for your bio, and BetterSessions names your devices
- MentionAvatars has round pictures and role icons. WhoReacted's are bigger, and clickable
- ShowHiddenThings marks people who are timed out. A click on a role's dot copies its colour
- ImageFilename has a tooltip, and ExpressionManager copies to a server you pick
- The Plugins tab can filter by type, and the Updater shows what's new before you restart
- Fixed: no server icons in the sticker window, and BetterUploadButton's extra file picker

## [v0.2.3](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.3)

- New look for wyzcord's settings, every tab with its own colour. The bunny can stand still
- New plugin ShowHiddenChannels: lists the channels you can't open
- MemberCount shows above the member list, and when you point at a server
- SilentMessages, SilentTyping and AnonymiseFileNames have buttons in the chat bar
- Fixed FavoriteEmojiFirst, and removed NoHangStatus, which did nothing on Phoenix
- Discord updates don't break wyzcord: it tells you what is off until its next update
- Get beta versions brings every change early. Switch it off for the normal version again
- Pick Discord's colours on the Themes page, with a colour picker and ready-made sets
- Fixed the Updater getting stuck, and Restore a Backup opening behind Discord
- CustomIdle has Exit Idle in your own right-click menu, and leaves phone alerts to Discord
- VcNarrator uses Windows' and macOS' own voice, and goes quiet when you leave
- BlurNSFW covers pictures before you can see them, not a moment later
- VolumeBooster keeps volumes above 200% on your PC: Discord is told 200%
- SpotifyControls says when it needs Spotify Premium, and GifProviderSwitcher uses Giphy
- Fixed ColorSighted leaving marks on avatars, and the colours of InAppNotices and PinDMs
- Fixed ClientTheme, QuickCSS and Themes on Discord's own themes, and the parts they colour
- Fixed Decor, NoProfileThemes and NoNameplates hiding or showing the wrong parts
- Fixed TypingIndicator, TypingTweaks and UnlockedAvatarZoom doing little or nothing
- Fixed ImageLink not showing links, and MessageLogger leaving deleted messages white
- WhoReacted, MessageLinkEmbeds, DeArrow and ForceOwnerCrown only look up what you have open
- ValidUser looks up names when you click a mention, or from the message's menu
- ReadAllNotifications, ExpressionManager and PauseInvitesForever ask you first
- NoReplyMention sets the reply bar, and SilentMessages turns off after one message
- Fixed ValidReply missing new replies, and QuickReply stopping after one step

## [v0.2.2](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.2)

- New logo and banner, with a bunny that moves, and a new look for the installer
- New plugin FakeNitro: emojis and stickers you can't use are sent as pictures
- PinDMs works with group chats too, and makes new groups from a right-click
- Discord Phoenix opens for accounts that don't have access to it yet
- The installer can get Discord Phoenix for you, with the new Get Phoenix button
- Fixed VolumeBooster: people and streams really get louder past 200%, up to 400%
- NoTrack is on from the start
- AlwaysTrust still warns you before a risky file
- Fixed API keys showing up in wyzcord's log
- Fixed the installer saying "Offline" with Install greyed out. Refresh also works now
- Opening the installer no longer closes Discord, and uninstalling keeps your petpet GIFs
- A failed install puts your old version back
- Fixed updates failing for people who share an internet address, such as on a VPN
- Fixed Discord not opening once when Windows blocked an wyzcord update (Smart App Control)
- Fixed memory leaks and a few possible crashes
- Thanks to amarsira for the ideas and for reporting the blocked update

## [v0.2.1](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.1)

- New plugin PinDMs: DMs in named groups at the top of the list, from a right-click
- wyzcord is near the top of right-click menus now, so you don't have to scroll for it
- SpotifyControls has a new player: album cover, progress bar, shuffle, repeat
- Its arrow folds it into one slim line
- New switch on the Updater page: Get test versions, to try updates before everyone else
- Fixed SpotifyControls' buttons not fitting in the panel
- Thanks to amarsira for reporting the SpotifyControls buttons bug

## [v0.2.0](https://github.com/guihzzy/WyzCord/releases/tag/v0.2.0)

- 92 new plugins (91 on Windows and macOS), sorted into groups on the Plugins page
- Settings pages redesigned: plugin cards, filters and a Quick CSS button
- New Themes page: switch on .css themes (only their colours apply)
- New Backup & Restore page: your settings, Quick CSS and themes in one file
- New right-click options: Translate, Show Connections, Server Info, Copy Raw Data and more
- wyzcord's notices show as banners inside Discord
- MessageLogger shows deleted messages in red, can fold them away, and keeps edit history
- WhoReacted is faster, and works on Linux and macOS too
- New: Windows and Linux on ARM64, without the Settings pages or anything drawn in Discord
- Fixed: plugins missed some of your servers after Discord started
- Fixed: settings could get lost when two changes came at once

## [v0.1.6](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.6)

- New plugin WhoReacted: avatars of who reacted, inside the reaction (Windows)
- New plugin Dearrow: less clickbait YouTube titles and thumbnails in embeds
- New plugin OnePingPerDM: only the first unread message in a DM pings you
- New plugin ViewRaw: see the raw data of a message, channel, server or user
- New plugin ServerInfo: owner, members, boosts and more for any server
- New plugin PauseInvitesForever: pause a server's invites with no time limit
- Discord opens faster after an update on Windows

## [v0.1.5](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.5)

- Plugins no longer show up in Discord's Connections page
- Spotify and your other connections show in Connections again
- The Releases page only has the installer to download

## [v0.1.4](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.4)

- Search box on the Plugins tab

## [v0.1.3](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.3)

- wyzcord Settings redesigned: a banner, quick actions, plugin cards and a new Updater
- "Look for an update" button that shows when it last looked
- Switches in wyzcord Settings flip right away
- Apply Update button: installs the new version and restarts Discord on it
- Ctrl+R no longer drops wyzcord on Windows

## [v0.1.2](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.2)

- wyzcord Settings on Windows and Mac, not just Linux
- Fixed an empty black window that opened with Discord on Windows
- If Discord opens at sign-in, it opens with wyzcord too
- Device icons next to names on Windows and Mac

## [v0.1.1](https://github.com/guihzzy/WyzCord/releases/tag/v0.1.1)

- Discord's own shortcuts open Discord with wyzcord
- An installer app with Install, Repair and Uninstall
- wyzcord Settings sits above Billing, like Vencord
