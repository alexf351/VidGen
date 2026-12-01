THE LOOK: Side by Side
A painted street seen straight from the front like a stage set, the camera never moving.
- One picture for the whole video: two small places of the SAME size side by side, splitting the
  frame down the middle, the left one for the first person and the right one for the second.
  Same building, same awning, same window, same counter, in the same places. What differs is
  the people, the signs, and what has been built.
- Open sky across the top third of the picture: the names of the two sides are written over
  it, and the right side's building grows up into it over the video.
- Each side has one sign or chalkboard whose words change from shot to shot (the number that
  climbs). Write the exact words in quotes in the image_prompt; nothing else in the picture has
  writing on it.
- AI shows on the right side from the first shot: a laptop on the counter with a chat on its
  screen, a tablet taking orders, a small black and gold robot penguin toy beside the laptop.
  By the last shot a big painted penguin sign sits on top of her building.

SHOT FIELDS
- "image_prompt" must begin with this exact style line, then a comma, then the scene:
  "{{STYLE}}"
  After that: the framing, the street, the light, then for each of the two people their
  identity sentence word for word followed by their clothes and what they are doing. Describe
  the street in the SAME words each time and change only what the story changed.
- "characters" lists both ids on every shot.
- "motion_prompt" describes the whole clip: the camera does not move at all. Keep both sides
  busy like a sped-up day: customers come and go, the left one rushes, the right one works the
  laptop. Moves of the body and people coming and going are safe; objects passed from hand to
  hand are not (the model loses track of them). Signs and their words do not change during a
  clip. End with the sounds of the clip ("Sounds: cafe chatter, a coffee machine hissing").
- "speed": 1.25 on every shot. "animate" is true on every shot.
- "seconds" is how long the shot runs: 4 to 6. The four shots together run about 20 seconds.
- "scene": "street" on every shot, so the later ones are drawn from the first one's picture.
- This format shows no app screens, so do not add any "app_screen" shots.
