# Requests wyzcord makes to Discord by itself

Everything wyzcord asks Discord for when Phoenix didn't, and what keeps it rare. Client mods break Discord's Terms of Service,
and bot-like use of the API is what stands out most, so wyzcord keeps its own requests few and slow.

## The rules

Every request goes through `api()` in `core/discord_api.py`, which enforces them. `tests/test_core_safety.py` fails if a
plugin asks Discord another way, is missing below, or if the numbers here aren't the code's.

| Rule | How |
| --- | --- |
| Like Phoenix's own | Headers copied from Phoenix's last signed-in request. With two accounts connected, from the one that the click or event came from; if that isn't certain, nothing is sent. Same host and API version, one kept-alive connection. |
| Overall limit | `BURST` = 3 back to back, then `RATE` = 1 per second, and `ROUTE_GAP` = 1 s between two requests to the same route. |
| Obey Discord | When Discord says wait, wyzcord waits. After network errors it pauses for 2, 4, 8 … up to 60 s on that route. After a 401 it asks nothing until Phoenix logs in again. |
| No retry loops | Sent once. If the wait would be longer than 10 s (automatic) or 30 s (yours) it isn't sent, and `api()` returns `429, {"wyzcord": true, "retry_after": s}`. |
| Few automatic ones | Those no click or setting of yours started: `AUTO_PER_MINUTE` = 20 a minute and `AUTO_PER_HOUR` = 120 an hour, for all plugins together. A resting mouse is no click. Their GETs are cached for `AUTO_CACHE` = 60 s. |
| Not because of what a stranger writes | What a message names is looked up only by MessageLinkEmbeds, which is made for it (its limits are below), and ValidUser when you point at the message. |
| No automatic writes | Only GET, unless a click or a setting change made it. The one exception is `POST /applications/<id>/external-assets`, which looks up image ids for an activity. NewGuildSettings sends `PATCH /users/@me/guilds/{g}/settings` by itself after you join a server, which counts as part of your click on Join. |
| Nothing from plugins that are off | `api()` finds the calling plugin and refuses. |
| Presence | wyzcord's own updates (op 3, the only thing it sends on the gateway) are never the same twice, and at most one per `PRESENCE_GAP` = 15 s on a connection, counting Phoenix's own. Right after signing in or switching accounts it's `SWITCH_GAP` = 5 s. |
| Your login stays with Discord | Other services (Decor, USRBG, ReviewDB, DeArrow, Giphy, Last.fm, ListenBrainz, MusicBrainz, iTunes, Google Translate, wyzcord.dev, GitHub) get plain headers. Spotify gets Spotify's own token, which Discord hands out for your connected account. |

Events sent with `send_event()` go to Phoenix only. wyzcord's requests don't look exactly like Phoenix's to Discord's servers: they
use Python's HTTP client.

## Inventory (riskiest first)

### Automatic, from plugins that are off by default

| Plugin | When | Asks for | How often |
| --- | --- | --- | --- |
| WhoReacted | a reaction with nobody known for it is on screen | `GET /channels/{c}/messages/{m}/reactions/{emoji}`, or once per screen the messages around | Each reaction once until its count changes, 40 an hour, and none for an hour after Discord says to slow down. None on a message with more than 8 different ones, or where you can't write (both settings). Riskiest plugin: a normal client only asks this when you open the list of reactions. |
| MessageLinkEmbeds | a message in the open channel links another message in one of your servers or DMs | that message, its channel's type, `GET /users/@me/guilds` | One at a time, 1.5 s apart, 30 an hour, 3 tries, answers kept. A channel Discord refuses isn't asked about again, and after 3 of those only channels wyzcord knows are, for an hour. Server names at most once a day. |
| BlurNSFW | you open a channel, or a picture arrives in the open one, and its NSFW flag isn't known | `GET /channels/{c}` | Once per channel, checked again after a week. |
| OverrideForumDefaults | you open a forum, or switch the plugin off | `GET /channels/{c}` | Each forum once until wyzcord restarts, 10 a minute. |
| ValidReply | a reply without its message, in the channel that is open or in pins or search results you opened | that message | 5 a minute, 3 for each page of messages, each message once. |
| ValidUser | the mouse rests on a message with a mention nobody is known for | one profile | One person each time, each once if Discord doesn't show them. |
| NoServerEmojis | you open a channel, only with "Also those of the server you're in" and if the server's name isn't known | `GET /users/@me/guilds` | At most every 10 min. |
| VcNarrator | someone joins, leaves or moves, and the channel's name isn't known | `GET /channels/{c}` | Once per channel. |
| XSOverlay | a notification, only while XSOverlay runs (with UDP: after one arrived) | the name of the channel it is from (`GET /channels/{c}`), your servers' names (`GET /users/@me/guilds`), and the server if its notification setting isn't known (`GET /guilds/{g}`) | Each once per channel or server until wyzcord restarts, also if Discord refuses. Nothing for what the text mentions. |
| MemberCount | you point at a server you haven't opened yet, or a server is open and Discord sent no member count within 4 seconds | `GET /users/@me/guilds?with_counts=true`, for all servers at once. `GET /guilds/{g}?with_counts=true` if it isn't in there | The list at most every 5 min, a server once until wyzcord restarts. |
| ForceOwnerCrown | a server's member list, if its owner isn't known | `GET /guilds/{g}` | Once per server ever. |
| BetterSessions | you connect; with backgroundCheck on, a timer | `GET /auth/sessions` | When you connect at most every 10 min, the timer never under 10. |
| RelationshipNotifier | someone removes you and their name isn't known; you connect | a profile, `GET /users/@me/guilds` | Once per event; server names at most every 10 min. |
| MentionAvatars | a mention's picture is drawn | the picture, without your login | Once per picture. |
| MusicRichPresence, CustomRPC | an activity with a picture, only with your application's ID. MusicRichPresence only for the account on the screen, and not while you're invisible or Discord's own activity setting is off | `POST /applications/{id}/external-assets`, `GET /oauth2/applications/{id}/assets` | Once per picture. One that was refused: not again for 6 hours. |
| NewGuildSettings | you join a server | `PATCH /users/@me/guilds/{g}/settings` | Once per server you join. A write, allowed because you just clicked Join. |
| CustomIdle, AutoDndWhilePlaying, GameActivityToggle, IgnoreActivities | your status or activity changes | nothing; they change the presence Phoenix sends | At most one per 15 s. |

### On a click or setting of yours

| Plugin | Asks for |
| --- | --- |
| ReadAllNotifications | on the yes to its question: `POST /read-states/ack-bulk`, 100 channels per request |
| ExpressionManager | the message, the server's emojis, your servers' names. On the yes to its question: `POST /guilds/{g}/emojis`, 5 at most, 5 s apart, and no more once Discord refuses one. For a sticker: the sticker, and `POST /guilds/{g}/stickers` |
| GreetStickerPicker | on a click in its Greet menu: `POST /channels/{c}/greet`, as the wave button |
| VoiceMessages | on Send: an upload address, the upload (without your login) and `POST /channels/{c}/messages`, once each |
| AddAttachments | on the yes to its question: the message, an upload address per file, the uploads (without your login) and `PATCH /channels/{c}/messages/{m}` |
| UnsuppressEmbeds | `GET` the message, `PATCH /channels/{c}/messages/{m}` |
| CustomCommands, SpotifyShareCommands | on their "/" command: `POST /channels/{c}/messages`, once |
| FriendInvites | `POST`, `GET` or `DELETE /users/@me/invites` |
| PauseInvitesForever | the server's name. On the yes, or "Allow Invites Again": `GET` and `PATCH /guilds/{g}` |
| ValidUser | the profiles of people wyzcord hasn't seen, 5 per click |
| BetterRoleDot, BetterRoleContext | the server's roles, if they aren't known |
| EditUsers | when its window opens: the person's profile in that server, if wyzcord hasn't seen their picture there |
| FavoriteEmojiFirst | `GET /users/@me/settings-proto/2`, once, when you switch it on and your favourites aren't known |
| SpotifyControls, SpotifyShareCommands | `GET /users/@me/connections` and an access token for your Spotify account (kept 50 min), then api.spotify.com |
| ReviewDB | to Discord nothing. To `manti.vendicated.dev` the person's or server's ID, when you open the reviews. With "Count in profiles" (off at first) also each time a profile loads |
| JumpToTop | its button: the first messages of the channel, sent by Phoenix itself. Copy Link to First Message: the channel and its first message |
| UserVoiceShow, ShowHiddenChannels | a channel's or server's name, or a server's roles, if they aren't known |
| PermissionsViewer | the server if its roles aren't known, someone's profile if it wasn't open in the last 10 min, and a channel for what it allows |
| ServerInfo, MemberCount, ViewIcons, ShowConnections, ShowHiddenThings, BiggerStreamPreview, ViewRaw, PetPet | from their menu entries, and only reading: the server, channel, profile, stream picture or roles they show |
| CopyEmojiMarkdown, CopyFileContents, HideMedia, ImageFilename, ReplaceGoogleSearch, ReverseImageSearch, Translate, VoiceDownload | the message whose button or menu entry you clicked |
| AccountPanelServerProfile | nothing itself: Phoenix asks for your profile, as when you click your name in a chat |

### Core

| What | Asks for |
| --- | --- |
| `guild_names()` | `GET /users/@me/guilds`, at most every 10 min |
| `find_user()` | nothing for anyone wyzcord has seen; else `GET /users/{id}/profile`, as Phoenix asks it |
| `find_member()` | the same with the server, and nothing if that profile was open in the last 10 min |
| `wyzcord_guilds` | nothing by itself. When a plugin passes `ask=True`: the server, its channels or a channel, each at most once a minute, or once an hour if Discord refused |
| Updater | GitHub only, never Discord |

## For plugin authors

- Use only `wyzcord_api.api()`, and never send `API_HEADERS` or the login to anyone else.
- Don't retry in a loop. Ask again the next time you need it.
- Anything that changes something comes from a click or a setting. For a thread it starts:
  `threading.Thread(target=user_action(fn))`.
- Work in the background is slow (minutes, not seconds), cached, limited, and stops when the plugin is off.
