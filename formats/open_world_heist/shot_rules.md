THE LOOK: open-world crime game footage
A recording from a modern open-world crime game, played in the daytime: a pastel beach city in hard
sunshine, a third-person camera behind and above the crew, game-engine people and cars.
- Sharp game rendering, saturated warm light with teal shadows, palm trees, art deco fronts, neon
  signs switched off in daylight, heat haze on the road.
- What breaks it: a film look, a cartoon look, night, rain, shaky phone footage.
- No words anywhere in a picture: no HUD, no minimap, no wanted stars, no money counter, no shop signs
  with real names, no subtitles. The subtitles and the mission title are added afterwards.

SHOT FIELDS
- "image_prompt" must begin with this exact style line, then a comma, then the scene:
  "{{STYLE}}"
  After that: the camera (a third-person game camera behind them, a low angle, a close shot), the
  place in the SAME words as the other shots in that place, the light, then for every crew member in
  the shot their description word for word followed by their outfit, where they are in the frame
  (left, right, middle) and what they are doing. Vertical composition with the crew or ONE thing
  big in the middle.
- Three places at most, each with a "scene" name, written in the same words every time:
  "street" (the sunny boulevard in front of the bank, with the bank's pale pink art deco front and
  tall glass doors), "vault" (the round steel vault door, gold bars on metal shelves, stacks of
  cash, a small pedestal in the middle under a spotlight), "car" (the getaway car on the palm-lined
  boulevard, a low open-top two-door sports car in bright orange). The bank lobby, if shown, is
  "vault" too. Every shot with a picture has "scene": one of those names. The first shot in each
  scene sets it; later shots in the same scene are drawn from it, so the place and the outfits stay
  the same.
- The order of the crew never changes when they walk together: Ghost in the middle, Roxy on the
  left, Dez on the right. Say it in every shot that shows the three.
- Guns, if any, stay held low and pointed at the floor, never fired, never aimed at a person.
- "characters" lists the ids of every crew member visible in the shot (may be empty).
- "animate" is true on every shot that has an image_prompt. "motion_prompt" is one or two
  sentences: what the crew do (a slow confident walk, a door pushed open, the vault door swinging,
  a hand lifting the phone, the car pulling away with a screech), then the camera (a game camera
  following behind, a slow push in, a low tracking shot). A spoken shot adds: "Cool, calm game
  character voice, the line said through the mask." End every motion prompt with "Sounds: ..." and
  the sounds of what is in the picture (footsteps, the door, the heavy vault, the engine). Nobody is
  hurt, nothing explodes.
- A spoken shot shows its speaker clearly, facing the camera or in profile.

THE APP ON SCREEN
- The image model must never draw the app. When a character holds the phone, the image_prompt shows
  the BACK of the phone toward the camera, with the screen's glow on the mask. Never describe the
  app's UI, what a phone screen shows, menus, buttons, logos or the words "Iro AI" in any
  image_prompt.
{{APP_SCREENS}}
