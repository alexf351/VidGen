"""VidGen's side of Growth OS (the hosted marketing dashboard).

Everything in here is additive and optional: VidGen renders exactly as it always has whether or
not this package is used. Nothing here renders, posts or uploads a video.

    creative_meta.py   the creative metadata record (growth-os.creative/v1) written next to a
                       finished video as <output>.growthos.json
    client.py          the optional HTTP calls to Growth OS, off unless GROWTH_OS_URL and
                       GROWTH_OS_TOKEN are both set

See docs/growth-os-integration.md.
"""
