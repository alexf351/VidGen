THE LOOK: an adult animated sci-fi sitcom
A frame from a late-night adult cartoon: flat colours, thin wobbly black outlines, simple hard
shadows, big round eyes with tiny dot pupils, a grimy garage lab lit by toxic green.
- 2D, flat, the backgrounds a little dirty and muted so the characters and the green glow pop.
- What breaks it: 3D, realistic skin, soft painterly light, anime eyes, a children's-show look.
- No words anywhere in a picture: no signs, no labels on the tubes, no subtitles.

SHOT FIELDS
- "image_prompt" must begin with this exact style line, then a comma, then the scene:
  "{{STYLE}}"
  After that: the framing, the place in the SAME words as the other shots in that place, then for
  every character in the shot their description word for word followed by their outfit, where they
  are in the frame (left, right, middle) and what their face and hands are doing. Vertical
  composition with ONE face or ONE thing big in the middle.
- Every shot with a picture has "scene": "lab" (the garage lab: a workbench along the back wall
  covered in beakers and tools, a big swirling green portal on the left wall, a rusty robot arm and
  coiled cables on the floor, a single bulb hanging from the ceiling, a closed garage door on the
  right), unless the premise sends them through the portal: then "other" (the other dimension,
  described once and in the same words after). Later shots in a scene are drawn from its first shot,
  so the place and the outfits stay the same.
- Who stands where never changes in the lab: Doc on the left by the portal and the workbench, Gus on
  the right by the garage door. Say it in every shot that shows both.
- Framing like the show: tight two-shots, a face filling the frame for a reaction, a low angle on
  Doc being smug, one wide shot of the lab at most.
- "characters" lists the ids of everyone visible in the shot (may be empty).
- "animate" is true on every shot that has an image_prompt. "motion_prompt" is one or two
  sentences: what the speaker's face and hands do while the line is said (cartoon-snappy: eyes
  widening, a finger jabbed, arms flailing, a slump), what else moves (the portal swirling, sparks,
  smoke), then one camera move. A spoken shot adds: "Classic adult cartoon voice acting, the
  mouth moving with the line." End every motion prompt with "Sounds: ..." and the sounds of what is in
  the picture (the portal humming, sparks, a zap, a squelch). Cartoon mishaps only, nobody really hurt.
- A spoken shot shows its speaker's face clearly, mouth visible.

THE APP ON SCREEN
- The image model must never draw the app. When a character holds the phone, the image_prompt shows
  the BACK of the phone toward the camera, with the screen's glow on their face. Never describe the
  app's UI, what a phone screen shows, menus, buttons, logos or the words "Iro AI" in any
  image_prompt.
{{APP_SCREENS}}
