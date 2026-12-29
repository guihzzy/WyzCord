# SPDX-License-Identifier: GPL-3.0-or-later
# Made by Monari, as part of the plugin Music presence (pull request 9). Changed for wyzcord, December 2026.
"""What the music apps on this computer are playing, from where each system collects it: MPRIS on the session bus
(Linux), the media controls beside the volume (Windows, through PowerShell, as only that comes with a way to call them),
or Music and Spotify themselves (macOS).

A player is a dict. position and duration are in ms, and None means the app didn't say; updated is when the position was
right, if not now. Logs name apps but never songs, as people post their logs."""

import base64
import binascii
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse

from logs import log
from plugin_tools import Recent

_said = {}


def tell_log(subject, text, *args):
    """Log it if it isn't what was said about this last."""
    if _said.get(subject) != (text, args):
        _said[subject] = text, args
        log.info("Music Activity: " + text, *args)


# Matched against the app's id without dots and dashes. Short keys must be a whole word of it.
MUSIC_APPS = {
    "aimp": "AIMP",
    "amarok": "Amarok",
    "amberol": "Amberol",
    "amazonmusic": "Amazon Music",
    "applemusic": "Apple Music",
    "audacious": "Audacious",
    "cider": "Cider",
    "clementine": "Clementine",
    "cmus": "cmus",
    "deadbeef": "DeaDBeeF",
    "deezer": "Deezer",
    "dopamine": "Dopamine",
    "elisa": "Elisa",
    "feishin": "Feishin",
    "finamp": "Finamp",
    "foobar2000": "foobar2000",
    "fooyin": "fooyin",
    "gapless": "Gapless",
    "gnomemusic": "GNOME Music",
    "harmonoid": "Harmonoid",
    "hightide": "High Tide",
    "itunes": "iTunes",
    "kew": "kew",
    "lollypop": "Lollypop",
    "mpd": "MPD",
    "cinhimbnkkaeohfgghh": "YouTube Music",  # its Chrome app
    "musicyoutube": "YouTube Music",
    "musicbee": "MusicBee",
    "ncspot": "ncspot",
    "nuclear": "Nuclear",
    "plexamp": "Plexamp",
    "qobuz": "Qobuz",
    "quodlibet": "Quod Libet",
    "rhythmbox": "Rhythmbox",
    "sayonara": "Sayonara",
    "soundcloud": "SoundCloud",
    "spotify": "Spotify",
    "spotube": "Spotube",
    "strawberry": "Strawberry",
    "supersonic": "Supersonic",
    "tauon": "Tauon",
    "tidal": "TIDAL",
    "wacup": "WACUP",
    "winamp": "Winamp",
    "youtubemusic": "YouTube Music",
    "ytmdesktop": "YouTube Music",
    "zunemusic": "Media Player",
}
# Never shown, as they also play what isn't music.
OTHER_APPS = {
    "brave": "Brave",
    "chrome": "Chrome",
    "chromium": "Chromium",
    "308046b0af4a39cb": "Firefox",  # what Windows calls it
    "firefox": "Firefox",
    "mpv": "mpv",
    "msedge": "Edge",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "vlc": "VLC",
}
APPS = MUSIC_APPS | OTHER_APPS
SHORT = 4

# Song links are shown for these sites only, as another address could be private.
SITES = {
    "open.spotify.com": "Spotify",
    "music.apple.com": "Apple Music",
    "music.youtube.com": "YouTube Music",
    "tidal.com": "TIDAL",
    "listen.tidal.com": "TIDAL",
    "www.deezer.com": "Deezer",
    "play.qobuz.com": "Qobuz",
    "soundcloud.com": "SoundCloud",
    "music.amazon.com": "Amazon Music",
}


def known_app(app_id):
    """The key in APPS for an app's id ("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "vlc.instance7"), or None."""
    words = set(re.findall(r"[a-z0-9]+", app_id.lower()))
    joined = re.sub(r"[^a-z0-9]", "", app_id.lower())
    hits = [key for key in APPS if key in words or (len(key) > SHORT and key in joined)]
    return max(hits, key=len, default=None)


def host_of(link):
    """The host of an https link, or ""."""
    try:
        u = urllib.parse.urlsplit(link or "")
        return (u.hostname or "") if u.scheme == "https" else ""
    except ValueError:
        return ""


def plain_name(app_id):
    """A name for an app nobody knows: "Some.Player.exe" -> "Some Player"."""
    name = app_id.split("!")[-1] if "!" in app_id else app_id
    name = re.sub(r"\.exe$", "", name.replace("\\", "/").rsplit("/", 1)[-1], flags=re.I)
    return re.sub(r"[._]+", " ", name).strip() or "Music"


def name_app(player):
    """Fill in the player's name, and whether it is a music app."""
    key = known_app(player["id"])
    site = SITES.get(host_of(player.get("url")))
    if site and key not in MUSIC_APPS:
        return dict(player, name=site, music=True)
    return dict(player, name=APPS.get(key) or player.get("name") or plain_name(player["id"]), music=key in MUSIC_APPS)


NOT_SONGS = {"advertisement", "connecting...", "connecting…", "not playing"}


def tidy(player):
    """The player with its song's texts put right, or None if it isn't playing a song."""
    p = dict(player)
    for key in ("title", "artist", "album"):
        p[key] = " ".join(str(p.get(key) or "").split())
    if not p["title"] or p["title"].lower() in NOT_SONGS:
        return None
    if p["name"] == "Spotify" and not p["artist"] and p["title"].lower() == "spotify":  # between two songs, or an ad
        return None
    if p["name"] == "Apple Music":
        if not p["album"] and " — " in p["artist"]:  # on Windows both come as the artist
            p["artist"], p["album"] = p["artist"].rsplit(" — ", 1)
        p["album"] = re.sub(r" - (Single|EP)$", "", p["album"])
    p["artist"] = p["artist"].removesuffix(" - Topic")  # YouTube's own channels for artists
    return p


# Linux: MPRIS, with just enough of the D-Bus protocol to read each player's properties.


class Bus:
    """The session bus. Only calls whose arguments are one string or none."""

    TIMEOUT = 3  # seconds for an answer; a player that hangs is passed over
    MAX_MESSAGE = 8 * 1024 * 1024  # bytes; some players put the whole cover in there

    def __init__(self):
        self.sock = self._connect()
        self.serial = 0
        try:
            uid = str(os.getuid()).encode().hex().encode()
            self.sock.sendall(b"\0AUTH EXTERNAL " + uid + b"\r\n")
            if not self._line().startswith(b"OK"):
                raise ConnectionError("the session bus refused the login")
            self.sock.sendall(b"BEGIN\r\n")
            self.ask("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "Hello")
        except BaseException:
            self.close()
            raise

    def _connect(self):
        addresses = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path=/run/user/{os.getuid()}/bus"
        for address in addresses.split(";"):
            kind, _, rest = address.partition(":")
            parts = dict(p.split("=", 1) for p in rest.split(",") if "=" in p)
            path = urllib.parse.unquote(parts.get("path", ""))
            if "abstract" in parts:
                path = "\0" + urllib.parse.unquote(parts["abstract"])
            if kind != "unix" or not path:
                continue
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(self.TIMEOUT)
            try:
                sock.connect(path)
                return sock
            except OSError:
                sock.close()
        raise ConnectionError("no session bus")

    def close(self):
        self.sock.close()

    def _line(self):
        line = b""
        while not line.endswith(b"\r\n"):
            line += self._take(1)
            if len(line) > 4096:
                raise ConnectionError("not a bus")
        return line

    def _take(self, size):
        out = bytearray()
        while len(out) < size:
            part = self.sock.recv(min(size - len(out), 65536))
            if not part:
                raise ConnectionError("the session bus closed")
            out += part
        return bytes(out)

    def ask(self, to, path, interface, method, text=None):
        """The answer's values, or None if it was an error or none came in time."""
        self.serial += 1
        body = b"" if text is None else struct.pack("<I", len(text.encode())) + text.encode() + b"\0"
        fields = [(1, "o", path), (2, "s", interface), (3, "s", method), (6, "s", to)]
        if text is not None:
            fields.append((8, "g", "s"))
        head = b""
        for code, kind, value in fields:
            head += b"\0" * (-len(head) % 8)
            raw = value.encode()
            size = bytes([len(raw)]) if kind == "g" else struct.pack("<I", len(raw))
            head += bytes([code, 1]) + kind.encode() + b"\0" + size + raw + b"\0"
        start = struct.pack("<cBBBII", b"l", 1, 0, 1, len(body), self.serial) + struct.pack("<I", len(head))
        self.sock.sendall(start + head + b"\0" * (-len(head) % 8) + body)
        end = time.monotonic() + self.TIMEOUT
        while time.monotonic() < end:
            try:
                kind, serial, values = self._message()
            except TimeoutError:
                if self.half:  # the rest of a message would be read as the start of the next
                    raise
                return None
            if serial == self.serial and kind in (2, 3):
                return values if kind == 2 else None
        return None

    def _message(self):
        """(type, the serial it answers, its values). Signals and late answers come through here too."""
        self.half = False
        first = self._take(1)
        self.half = True
        order = {b"l": "<", b"B": ">"}.get(first)
        if not order:
            raise ConnectionError("not a D-Bus message")
        head = first + self._take(15)
        kind = head[1]
        size, _serial, fields = struct.unpack(order + "III", head[4:])
        if size + fields > self.MAX_MESSAGE:
            raise ConnectionError("a message too long to read")
        head += self._take(fields + -fields % 8)
        body = self._take(size)
        self.half = False
        known = dict(Values(head, order, 12).read("a(yv)"))
        if kind != 2:
            return kind, known.get(5), []
        return kind, known.get(5), Values(body, order).all(known.get(8, ""))


class Values:
    """Reads D-Bus values. https://dbus.freedesktop.org/doc/dbus-specification.html#message-protocol-marshaling"""

    FIXED = {"y": "B", "n": "h", "q": "H", "i": "i", "u": "I", "x": "q", "t": "Q", "d": "d", "b": "I", "h": "I"}
    DEEPEST = 64

    def __init__(self, data, order, at=0):
        self.data, self.order, self.at = data, order, at

    def all(self, signature):
        out = []
        while signature:
            one, signature = self.split(signature)
            out.append(self.read(one))
        return out

    @classmethod
    def split(cls, signature):
        """The first whole type, and the rest."""
        if signature[0] == "a":
            one, rest = cls.split(signature[1:])
            return "a" + one, rest
        if signature[0] not in "({":
            return signature[0], signature[1:]
        depth = 0
        for i, c in enumerate(signature):
            depth += (c in "({") - (c in ")}")
            if not depth:
                return signature[: i + 1], signature[i + 1 :]
        raise ValueError("a signature that doesn't end")

    def _align(self, size):
        self.at += -self.at % size

    def _number(self, code):
        size = struct.calcsize(code)
        self._align(size)
        value = struct.unpack_from(self.order + code, self.data, self.at)[0]
        self.at += size
        return value

    def _text(self, size):
        raw = self.data[self.at : self.at + size]
        self.at += size + 1
        return raw.decode("utf-8", "replace")

    def read(self, kind, depth=0):
        if depth > self.DEEPEST:
            raise ValueError("nested too deeply")
        c = kind[0]
        if c in self.FIXED:
            value = self._number(self.FIXED[c])
            return bool(value) if c == "b" else value
        if c in "so":
            return self._text(self._number("I"))
        if c == "g":
            return self._text(self._number("B"))
        if c == "v":
            return self.read(self._text(self._number("B")), depth + 1)
        if c == "a":
            size, inner = self._number("I"), kind[1:]
            self._align(8 if inner[0] in "({xtd" else {"y": 1, "g": 1, "v": 1, "n": 2, "q": 2}.get(inner[0], 4))
            end, out = self.at + size, []
            if inner == "y":
                self.at = end
                return self.data[end - size : end]
            while self.at < end:
                out.append(self.read(inner, depth + 1))
            return dict(out) if inner[0] == "{" else out
        if c in "({":
            self._align(8)
            out, rest = [], kind[1:-1]
            while rest:
                one, rest = self.split(rest)
                out.append(self.read(one, depth + 1))
            return tuple(out)
        raise ValueError("an unknown type")


MPRIS = "org.mpris.MediaPlayer2."


def text_of(value):
    """MPRIS has lists of artists; some players send a plain text."""
    return ", ".join(str(v) for v in value if v) if isinstance(value, list) else str(value or "")


def number_of(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def from_mpris(app_id, name, props):
    """A player from its MPRIS properties, or None while it's stopped."""
    song = props.get("Metadata")
    status = props.get("PlaybackStatus")
    if not isinstance(song, dict) or status not in ("Playing", "Paused"):
        return None
    if ":ad:" in str(song.get("mpris:trackid") or "").replace("/", ":"):  # Spotify's advertisements
        return None
    position, duration = number_of(props.get("Position")), number_of(song.get("mpris:length"))
    return {
        "id": app_id,
        "name": name,
        "playing": status == "Playing",
        "title": text_of(song.get("xesam:title")),
        "artist": text_of(song.get("xesam:artist")),
        "album": text_of(song.get("xesam:album")),
        "position": None if position is None else int(position // 1000),
        "duration": int(duration // 1000) if duration and duration > 0 else None,
        "updated": None,
        "cover": text_of(song.get("mpris:artUrl")),
        "url": text_of(song.get("xesam:url")),
    }


class Linux:
    PAUSE = 2  # seconds between two reads

    def __init__(self):
        self.bus = Bus()
        self.names = Recent(50)  # bus name -> Identity

    def read(self):
        answer = self.bus.ask("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames")
        found = []
        for name in answer[0] if answer else []:
            # playerctld repeats the other players
            if not name.startswith(MPRIS) or name == MPRIS + "playerctld":
                continue
            props = self._all(name, "org.mpris.MediaPlayer2.Player")
            if not props:
                continue
            if name not in self.names:
                self.names[name] = text_of(self._all(name, "org.mpris.MediaPlayer2").get("Identity"))
            found.append(from_mpris(name.removeprefix(MPRIS), self.names[name], props))
        return [p for p in found if p]

    def _all(self, name, interface):
        answer = self.bus.ask(name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll", interface)
        return answer[0] if answer and isinstance(answer[0], dict) else {}

    def close(self):
        self.bus.close()


# Windows: PowerShell reads the media controls and writes one base64 line per read, so no code page can break names.
# The script watches for wyzcord's process, as .NET doesn't mind writing to a closed pipe. No double quotes in it:
# they would have to survive the command line.
WINDOWS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$songType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Wait-For($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    if (-not $task.Wait(3000)) { throw 'no answer' }
    $task.Result
}
function Send-Line($text) {
    [Console]::Out.WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
    [Console]::Out.Flush()
}
function Get-Error($record) {
    $problem = $record.Exception
    while ($problem.InnerException) { $problem = $problem.InnerException }
    ConvertTo-Json -Compress -InputObject @{
        error = $problem.GetType().Name + ' in line ' + $record.InvocationInfo.ScriptLineNumber
    }
}
trap { Send-Line ('[' + (Get-Error $_) + ']'); exit 1 }
$manager = Wait-For ($managerType::RequestAsync()) $managerType
$wyzcord = Get-Process -Id $env:WYZCORD_PID
while (-not $wyzcord.HasExited) {
    $rows = @()
    $sessions = @($manager.GetSessions() | Where-Object { $_.SourceAppUserModelId })
    if ($sessions.Count -eq 0) { $sessions = @($manager.GetCurrentSession() | Where-Object { $_ }) }
    foreach ($session in $sessions) {
        try {
            $info = $session.GetPlaybackInfo()
            $status = [int]$info.PlaybackStatus
            if ($status -ne 4 -and $status -ne 5) { continue }
            $song = Wait-For ($session.TryGetMediaPropertiesAsync()) $songType
            $line = $session.GetTimelineProperties()
            $rows += ConvertTo-Json -Compress -InputObject @{
                id = [string]$session.SourceAppUserModelId
                playing = $status -eq 4
                kind = [string]$info.PlaybackType
                title = [string]$song.Title
                artist = [string]$song.Artist
                album = [string]$song.AlbumTitle
                position = [long]($line.Position - $line.StartTime).TotalMilliseconds
                duration = [long]($line.EndTime - $line.StartTime).TotalMilliseconds
                updated = $line.LastUpdatedTime.ToUnixTimeMilliseconds()
            }
        } catch { $rows += Get-Error $_ }
    }
    Send-Line ('[' + ($rows -join ',') + ']')
    Start-Sleep -Seconds 2
}
"""


def from_windows(line):
    """The players in one line of the script."""
    out = []
    for p in json.loads(base64.b64decode(line, validate=True)):
        if "error" in p:
            tell_log("error", "Windows didn't say what an app plays: %s", p["error"])
            continue
        if known_app(p["id"]) == "zunemusic" and p.get("kind") != "Music":  # Media Player also plays your videos
            continue
        said = p["duration"] > 0  # without a length the app doesn't report its position either
        out.append(
            dict(
                p,
                name="",
                position=p["position"] if said else None,
                duration=p["duration"] if said else None,
                updated=p["updated"] if p["updated"] > 0 else None,  # the year 1601: never
                cover="",
                url="",
            )
        )
    return out


class Windows:
    PAUSE = 0  # the script waits
    LONGEST = 30  # seconds; starting PowerShell takes a few

    def __init__(self):
        root = os.environ.get("SystemRoot", r"C:\Windows")
        shell = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        if not os.path.exists(shell):
            shell = shutil.which("powershell") or shell
        self.process = subprocess.Popen(
            [shell, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SCRIPT],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=dict(os.environ, WYZCORD_PID=str(os.getpid())),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.lines = queue.SimpleQueue()
        threading.Thread(target=self._listen, daemon=True, name="wyzcord-music-windows").start()

    def _listen(self):
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(b"")

    def read(self):
        try:
            line = self.lines.get(timeout=self.LONGEST)
        except queue.Empty:
            raise ConnectionError("the script that reads Windows' media controls doesn't answer") from None
        if not line:
            raise ConnectionError("the script that reads Windows' media controls ended")
        try:
            return from_windows(line.strip())
        except (binascii.Error, ValueError, KeyError, TypeError) as e:
            raise ConnectionError("the script that reads Windows' media controls wrote something else") from e

    def close(self):
        self.process.kill()
        self.process.wait()


# macOS blocks reading its media controls, so Music and Spotify are asked directly, without opening them.
MAC_SCRIPT = """
function run() {
    const found = [];
    for (const id of ['com.apple.Music', 'com.spotify.client']) {
        try {
            const app = Application(id);
            if (!app.running()) continue;
            const state = app.playerState();
            if (state !== 'playing' && state !== 'paused') continue;
            const song = app.currentTrack, spotify = id === 'com.spotify.client';
            found.push({
                id: id, playing: state === 'playing',
                title: song.name(), artist: song.artist(), album: song.album(),
                position: Math.round(app.playerPosition() * 1000),
                duration: Math.round(song.duration() * (spotify ? 1 : 1000)),
                cover: spotify ? song.artworkUrl() : '', track: spotify ? song.id() : '',
            });
        } catch (e) { found.push({error: String(e.errorNumber || e)}); }
    }
    return JSON.stringify(found);
}
"""


def from_mac(text):
    out = []
    for p in json.loads(text or "[]"):
        if "error" in p:  # -1743: not allowed in System Settings > Privacy & Security > Automation
            tell_log("error", "macOS didn't say what an app plays: %s", p["error"])
            continue
        track = re.fullmatch(r"spotify:track:(\w+)", p.pop("track", "") or "", re.A)
        url = "https://open.spotify.com/track/" + track.group(1) if track else ""
        out.append(dict(p, name="", updated=None, duration=p.get("duration") or None, url=url))
    return out


class Mac:
    PAUSE = 5  # each read starts a program

    def read(self):
        try:
            done = subprocess.run(
                ["osascript", "-l", "JavaScript", "-e", MAC_SCRIPT],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,  # the first time, macOS' question is open
            )
            return from_mac(done.stdout.decode("utf-8", "replace").strip())
        except (subprocess.TimeoutExpired, ValueError, AttributeError) as e:
            raise ConnectionError("Music and Spotify couldn't be asked") from e

    def close(self):
        pass


def open_reader():  # tests swap this
    return {"win32": Windows, "darwin": Mac}.get(sys.platform, Linux)()
