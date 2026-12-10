"""Who may open the local editor (server.py) from somewhere other than this computer.

Off unless set. With none of the three variables the editor is exactly what it always was: it
listens on 127.0.0.1, answers only as 127.0.0.1 or localhost, takes writes only from itself, and
sends no header about framing. See docs/private-network-editor.md.

    VIDGEN_ALLOWED_HOSTS      more names the editor answers to, comma-separated: the name your
                              private network gives the rendering computer, for example
                              render-pc.tail1234.ts.net. A request under any other name is
                              refused, which is what stops a web page from reaching the editor
                              through a made-up name (DNS rebinding). Writes are then also taken
                              from the editor's own pages under those names, and from no other site.
    VIDGEN_FRAME_ANCESTORS    which pages may show the editor in a frame, comma-separated origins,
                              for example https://growth.example.com. The editor itself is always
                              included. "self" alone: only the editor. "none": nobody. Unset: no
                              header is sent, as before (any page may frame it).
    VIDGEN_EDITOR_BIND        the address the server listens on (default 127.0.0.1). Only needed
                              to reach the editor straight over the private network's own address;
                              a helper on this computer that passes requests on (`tailscale
                              serve`) needs no change here.

This is not a login. The editor has none: whoever can reach it can use it, and it can spend
and post. The private network is the only thing that decides who can reach it. The allow-list
protects against other web sites misusing a browser that can reach the editor; it does not
keep out a program on the same network. Standard library only.
"""
from __future__ import annotations

import ipaddress
import os
import re

from common import StepError

HOSTS_VAR = "VIDGEN_ALLOWED_HOSTS"
FRAMES_VAR = "VIDGEN_FRAME_ANCESTORS"
BIND_VAR = "VIDGEN_EDITOR_BIND"
DEFAULT_BIND = "127.0.0.1"
NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
ORIGIN_RE = re.compile(r"^(https?)://([^/?#@\s]+)$")


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]


def _host_and_port(entry: str, var: str) -> tuple[str, int | None]:
    """One allowed name: "name", "name:port", an IPv4 address, or "[IPv6]" with an optional port.
    Returned lower-case, an IPv6 address without its brackets."""
    text = entry.strip().lower()
    hint = f"{var}: {entry!r} is not a host name. Write names such as render-pc.tail1234.ts.net, separated by commas"
    if "://" in text or "/" in text or "*" in text or " " in text or "@" in text:
        raise StepError(hint + " (no http://, no path, no * wildcard)")
    port = None
    if text.startswith("["):
        name, _, rest = text[1:].partition("]")
        if rest:
            if not rest.startswith(":"):
                raise StepError(hint)
            port = rest[1:]
        try:
            name = str(ipaddress.IPv6Address(name))
        except ValueError:
            raise StepError(hint) from None
    else:
        name, _, rest = text.partition(":")
        if rest:
            port = rest
        if not NAME_RE.match(name) or len(name) > 253:
            raise StepError(hint)
    if port is not None:
        if not port.isdigit() or not 0 < int(port) < 65536:
            raise StepError(f"{var}: {entry!r} has a port that is not a number from 1 to 65535")
        port = int(port)
    return name, port


def host_name(header: str | None) -> str:
    """The name in a Host header, lower-case, without the port and without IPv6 brackets."""
    text = (header or "").strip().lower()
    if text.startswith("["):
        return text[1:].partition("]")[0]
    return text.partition(":")[0]


def _in_url(name: str) -> str:
    return f"[{name}]" if ":" in name else name


def _is_loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return address == "localhost"


def settings(port: int, env=None) -> dict:
    """The three variables, checked. Raises StepError with what to write when one is not usable.

    {"bind": the address to listen on, "loopback": True when only this computer can connect,
     "hosts": extra names the editor answers to (a set), "origins": extra origins a write may
     come from (a set), "frame_ancestors": the Content-Security-Policy value after
     "frame-ancestors", or None for no header, "framers": the origins named, for the start lines}"""
    env = os.environ if env is None else env
    bind = str(env.get(BIND_VAR, "") or "").strip() or DEFAULT_BIND
    if bind != "localhost":
        try:
            bind = str(ipaddress.ip_address(bind.strip("[]")))
        except ValueError:
            raise StepError(f"{BIND_VAR}: {bind!r} is not an address. Write an IP address of this computer "
                            f"(for example its private-network address), or leave the variable unset") from None
    hosts: set[str] = set()
    origins: set[str] = set()
    for entry in _split(str(env.get(HOSTS_VAR, "") or "")):
        name, own_port = _host_and_port(entry, HOSTS_VAR)
        hosts.add(name)
        shown = _in_url(name)
        origins.add(f"https://{shown}")                       # behind https on the usual port (`tailscale serve`)
        for p in {port, own_port} - {None}:
            origins.update({f"http://{shown}:{p}", f"https://{shown}:{p}"})
        if own_port == 80:
            origins.add(f"http://{shown}")
    framers: list[str] = []
    policy = None
    entries = _split(str(env.get(FRAMES_VAR, "") or ""))
    if entries:
        words = [e.lower().strip("'\"") for e in entries]
        if "none" in words:
            if len(words) > 1:
                raise StepError(f'{FRAMES_VAR}: "none" means no page at all; it cannot stand beside other entries')
            policy = "'none'"
        else:
            for word in words:
                if word == "self":
                    continue
                found = ORIGIN_RE.match(word)
                if not found or "*" in word:
                    raise StepError(f"{FRAMES_VAR}: {word!r} is not an origin. Write the address of the page that may "
                                    f"frame the editor, such as https://growth.example.com (no path, no * wildcard), "
                                    f'or "self", or "none"')
                _host_and_port(found.group(2), FRAMES_VAR)
                if word not in framers:
                    framers.append(word)
            policy = " ".join(["'self'", *framers])
    return {"bind": bind, "loopback": _is_loopback(bind), "hosts": hosts, "origins": origins,
            "frame_ancestors": policy, "framers": framers}


def own_url(access: dict, port: int) -> str:
    """The address to open on this computer itself."""
    bind = access["bind"]
    return f"http://{DEFAULT_BIND if bind in ('0.0.0.0', '::') else _in_url(bind)}:{port}/"


def start_lines(access: dict, port: int) -> list[str]:
    """What `python main.py ui` prints when it starts. With nothing set: the one line it always printed."""
    bind = access["bind"]
    local = own_url(access, port)
    plain = access["loopback"] and not access["hosts"]
    lines = [f"[ui] VidGen at {local}  (API docs {local}api/docs)."
             + (" Only this computer can reach it." if plain else "") + " Ctrl+C to stop."]
    if access["hosts"]:
        names = ", ".join(sorted(access["hosts"]))
        lines.append(f"[ui] It also answers as: {names} ({HOSTS_VAR}). A request under a name that is not listed is refused.")
        lines.append("[ui] It has no login: every device your private network lets through can use it, and it can "
                     "spend and post.")
        if access["loopback"]:
            lines.append("[ui] The server still listens on this computer only. Another device reaches it only through "
                         "something on this computer that passes requests on (such as `tailscale serve`).")
    if access["frame_ancestors"] == "'none'":
        lines.append(f"[ui] No page may show the editor in a frame ({FRAMES_VAR}).")
    elif access["frame_ancestors"]:
        lines.append(f"[ui] Pages that may show the editor in a frame: the editor itself"
                     + "".join(f", {o}" for o in access["framers"]) + f" ({FRAMES_VAR}).")
    if not access["loopback"]:
        everywhere = bind in ("0.0.0.0", "::")
        bar = "[ui] " + "=" * 30 + " WARNING " + "=" * 30
        lines += [bar,
                  f"[ui] The editor listens on {bind} ({BIND_VAR})"
                  + (": that is EVERY network this computer is on, Wi-Fi included." if everywhere
                     else ", not only on this computer."),
                  "[ui] It has NO LOGIN. Every device that can reach that address can use the editor, and the editor "
                  "can spend money (voices, story steps) and post.",
                  "[ui] Use this only on a private network that only your own devices are on (Tailscale or similar). "
                  "Never on an address the internet, an office or a shared Wi-Fi can reach."]
        if not access["hosts"]:
            lines += [f"[ui] {HOSTS_VAR} is not set: a browser on another device is answered \"host not allowed\". "
                      "That is NOT protection: a program on that network can simply call itself localhost.",
                      f"[ui] Either set {HOSTS_VAR} to the name or address you open the editor by, or take "
                      f"{BIND_VAR} away again."]
        lines.append(bar)
    return lines
