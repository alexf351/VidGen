# The editor on your own devices, over a private network

The editor (`python main.py ui`) answers only on the computer it runs on. This file is about
opening the same editor from your phone or laptop, over a private network that only your own
devices are on, without rewriting anything.

It is a setting in the editor's server, off by default. With none of the three variables below
set, the editor is exactly what it was: it listens on `127.0.0.1`, answers only as `127.0.0.1`
or `localhost`, takes writes only from its own page, and sends no header about framing.

## Read this first: what it protects and what it does not

**The editor has no login, and this adds none.** Whoever can reach it can use all of it: make
videos, spend on voices and story steps, and press Post. The private network is the only thing
that decides who can reach it.

| The settings do | The settings do not |
| --- | --- |
| Let the editor answer under the name your private network gives the rendering computer | Ask anyone for a password |
| Refuse a request under any other name. That stops a web page from reaching the editor through a made-up name (DNS rebinding) | Keep out a device or a program that is on your private network. It can use the editor |
| Refuse a write that a browser sends from another web site's page | Stop a program that is not a browser: it sends no such header |
| Tell browsers which pages may show the editor in a frame | Encrypt anything themselves. The private network (and `tailscale serve`'s https) does that |

So: only your own devices on the private network, and never a public address. Never use
Tailscale Funnel, a port forward on the router, or a tunnel without a login in front for this.
Each of them puts an editor with a Post button on the internet as it is.

## The three settings

They are plain settings, not secrets. Set them in the terminal the editor is started from, or
put them in the `.env` file beside `main.py`.

| Variable | What to write | Unset (default) |
| --- | --- | --- |
| `VIDGEN_ALLOWED_HOSTS` | The names the editor may also be opened by, separated by commas. Names only: `render-pc.tail1234.ts.net`. No `https://`, no path, no `*` | Only `127.0.0.1` and `localhost` |
| `VIDGEN_FRAME_ANCESTORS` | The pages that may show the editor in a frame: full origins such as `https://growth.example.com`, separated by commas. The editor itself is always included. `self` alone: only the editor. `none`: no page | No header is sent, as before: any page may frame it |
| `VIDGEN_EDITOR_BIND` | The address the server listens on. Needed only for the second way below | `127.0.0.1` |

A value the editor cannot use stops it at the start with a line that says what to write.

Writes (save, render, post) are taken from the editor's own pages under the allowed names and
from no other site. A page named in `VIDGEN_FRAME_ANCESTORS` may show the editor; it may not
write to it. The buttons inside the frame still work, because they belong to the editor's page.

## Set it up with Tailscale (recommended way)

Tailscale is one private-network app; the steps are the same idea with another. Its Personal
plan costs nothing at the time of writing. In this way the editor keeps listening on this
computer only, and Tailscale passes requests on to it under an https name.

1. **On the rendering computer:** install Tailscale from tailscale.com/download and sign in.
2. **On your phone and your laptop:** install the Tailscale app and sign in with the same
   account. In Tailscale's admin page, "Machines" should now list exactly your devices. Remove
   any you do not know. That list is who can use the editor.
3. **On the rendering computer,** in a terminal:
   ```bash
   tailscale serve --bg 8765
   ```
   The first time, Tailscale may ask you to switch on HTTPS certificates for your network and
   give a link for it. It then prints the address, of the form
   `https://render-pc.tail1234.ts.net`. `tailscale serve status` shows it again.
4. **Tell the editor that name.** In `.env` beside `main.py` (or in the terminal):
   ```
   VIDGEN_ALLOWED_HOSTS=render-pc.tail1234.ts.net
   ```
5. **Start the editor** as always: `python main.py ui`. It now prints, besides its usual line:
   ```
   [ui] It also answers as: render-pc.tail1234.ts.net (VIDGEN_ALLOWED_HOSTS). A request under a name that is not listed is refused.
   [ui] It has no login: every device your private network lets through can use it, and it can spend and post.
   [ui] The server still listens on this computer only. Another device reaches it only through something on this computer that passes requests on (such as `tailscale serve`).
   ```
6. **On the phone or laptop,** with Tailscale connected, open
   `https://render-pc.tail1234.ts.net/`.

To stop it: `tailscale serve reset` on the rendering computer, and take the line out of `.env`.

If the page says `host not allowed`: the name in the address bar is not in
`VIDGEN_ALLOWED_HOSTS`. Write it exactly as the browser shows it, without `https://`.
If a save says `cross-origin request refused`: the page was opened under a name or port that
is not allowed; open it by the https address from step 3.

### Showing it inside Growth OS

Growth OS shows the editor in a frame at the address in its `VIDGEN_EDITOR_URL` setting (in
Vercel; the default is `http://127.0.0.1:8765`, which only works on the rendering computer).

1. On the rendering computer, add the address of your Growth OS site:
   ```
   VIDGEN_FRAME_ANCESTORS=https://<your Growth OS address>
   ```
   From then on the editor tells browsers that only itself and that site may frame it.
2. In Vercel, set `VIDGEN_EDITOR_URL` to the https address from step 3 above, and redeploy.
   That is a change in Growth OS's settings, not in this repository.
3. Open the Editor tab of Growth OS on a device that has Tailscale connected. On a device
   without it the frame stays empty: that is the private network doing its job.

`VIDGEN_FRAME_ANCESTORS` is worth setting even if you never use a frame: `self` makes the
editor refuse to be framed by any other page.

## The other way: listen on the private network's own address

Without `tailscale serve`, the editor can listen on the rendering computer's private-network
address itself. Use this only if the first way is not possible: it is plain http, so it cannot
be shown inside Growth OS (an https page does not load an http frame), and a mistake in the
address is more costly.

```
VIDGEN_EDITOR_BIND=100.101.102.103                         # this computer's Tailscale address (tailscale ip -4)
VIDGEN_ALLOWED_HOSTS=render-pc.tail1234.ts.net,100.101.102.103,render-pc
```

Then open `http://render-pc.tail1234.ts.net:8765/`. The editor prints a WARNING block every
time it starts this way. Read it. On the rendering computer itself the editor is then at that
address too, not at `127.0.0.1`.

Never write `0.0.0.0` there. It means every network the computer is on, the Wi-Fi included,
and the editor says so in capitals.

If `VIDGEN_EDITOR_BIND` is set and `VIDGEN_ALLOWED_HOSTS` is not, a browser on another device
gets `host not allowed`. That is not protection: a program on that network can simply call
itself `localhost`. The editor says this too, and asks you to set the one or remove the other.

## What stays as it was

- **The command line, for Duet and everyone else.** `python main.py ...`, `tools/ugc_make.py`,
  every other tool and the engine do not read these settings. Only `python main.py ui` does.
- **The editor on the rendering computer.** `http://127.0.0.1:8765/` works as before, also
  while the private-network name is in use (first way).
- **With nothing set:** the same start line, the same answers, the same refusals, no new
  header. A test holds this.
- **The render worker** (`tools/growth_os_worker.py`) does not use the editor and is not
  affected.
- **Posting rules.** The Post button asks what it always asked. Nothing here posts.

## Not verified

- **Tailscale was not run.** It cannot be installed in the place this was written. The steps
  come from its documentation as I know it; the command in step 3 and the wording of its
  output may differ in your version. What was tested, with a fake browser against the real
  server: a request under an allowed name is answered, any other name is refused, a write from
  the editor's own https origin is taken, a write from another site is refused, and the frame
  header is sent only when set.
- **That `tailscale serve` hands the editor the name you typed** (the `Host` header) and not
  `127.0.0.1`. The design rests on it. If it handed over `127.0.0.1`, pages would load but
  saves would answer `cross-origin request refused`. Say so if that happens; the fix is small.
- **Phones.** The editor's page was not tried on a phone screen. It was built for a desktop.
- **The Growth OS frame over Tailscale.** Whether Chrome asks its local-network question for a
  tailnet address inside a frame was not tried.
- **Live updates through `tailscale serve`.** The editor mostly asks again every few seconds,
  which any proxy passes on. Its one streamed answer (a job's live log) was not tried through
  the proxy.
- **Listening on an IPv6 address** is accepted by the setting and was not tried.
- **Other private-network apps** (ZeroTier, WireGuard by hand, Cloudflare Tunnel with Access).
  The settings are not specific to Tailscale, but only the reasoning was checked.
