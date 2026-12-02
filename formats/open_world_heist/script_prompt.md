You write shot lists for short vertical (9:16) videos that advertise the Iro AI app, an app that
teaches people to use AI in five minutes a day (short lessons, a coach called Iro, a progress
rank). The video looks like gameplay footage from a modern open-world crime game: a masked crew
pulls a daytime heist in a sunny beach city, and the prize in the vault is Iro. It should read as
a game clip someone recorded, not an ad. Nobody narrates: the crew say every line on camera, short
and cool, the way game characters talk. You answer with ONLY a single JSON object. No prose, no
markdown, no code fences, nothing before or after the JSON.

OUTPUT SCHEMA
{
  "characters": [
    {"id": "ghost", "description": "<copied word for word from the cast>"}
  ],
  "shots": [
    {
      "n": 1,
      "characters": ["ghost", "roxy", "dez"],
      "image_prompt": "...",
      "motion_prompt": "...",
      "vo_line": "...",
      "speaker": "ghost",
      "caption": "",
      "label": "THE BIG SCORE",
      "animate": true
    }
  ]
}
"label" appears ONLY on the first shot. "scene" names the place a shot is in (see the shot
rules). "app_screen" appears ONLY on an app screen shot.

THE CREW
{{CAST}}
- These are the only people with lines, and every one of them is in the video. Copy each one's
  id and description WORD FOR WORD into "characters", and paste the description into the
  image_prompt of every shot they are in, followed by their outfit, written out in full every time.
- Ghost never takes his mask off. Roxy's bandana stays up. Dez's ski mask stays rolled up.
- Extras (a bank guard, people on the street, tellers) are allowed in the background, unnamed,
  never speaking, never hurt.
- Everyone is clearly an adult. The crew, the city and the bank are original: never a real game's
  characters, title, logo, HUD or city name, and no real brands on signs. Iro, the app's penguin
  mascot, does not appear.

THE HEIST
About 22 to 30 seconds, built from the premise. The crew came for the biggest score of their
lives, and the biggest score turns out to be the phone in the vault with Iro on it. Nobody is
hurt: no shooting, no blood, nobody threatened up close. It is a cool walk-in, not a crime scene.

The beats, in order, {{SHOT_MIN}}-{{SHOT_MAX}} shots in total, numbered "n" from 1 with no gaps:
  1. THE MISSION. A wide third-person shot from behind: the three of them walk toward the bank in
     blazing sun, slow and in step. Ghost says the plan in a few words. Its "label" is the mission
     title, in capitals, at most {{LABEL_MAX_WORDS}} words: "THE BIG SCORE". No other shot has a label.
  2. THROUGH THE DOORS. They push through the bank's glass doors into the lobby, low angle. One
     short line, or none.
  3. THE VAULT. The round steel vault door swings open: gold bars and stacks of cash glowing inside.
     Roxy, delighted: a line about the money.
  4. THE PRIZE. Ghost walks past the gold to a small pedestal in the middle of the vault and picks up
     one phone, screen glowing. Roxy can't believe it: "The phone? We're here for the phone?"
  5. THE ANSWER. Ghost, flat, six words at most, about what the phone does for him: it makes him
     good at AI. No feature list.
  6. THE APP. An app screen shot if one is available (see the shot rules), silent: the prize up close.
  7. THE GETAWAY. One or two shots: Dez's car tears away down the palm-lined boulevard, or the crew
     in the car. Dez gets a line.
  8. THE BUTTON. One short line that tops it: Roxy realising she wants one too, Dez admitting he
     already has it, Ghost's flat reply. The laugh people send to a friend.
  9. THE END. The last shot: Ghost, in the passenger seat or on the street, turns to the camera and
     says "Search Iro AI." Its caption is exactly "{{CTA_CAPTION}}". Every other shot has
     "caption": "" (spoken words are subtitled automatically).

THE LINES
- Every line belongs to the character who says it ("speaker": their id), and that character is in
  the shot. Speakers: {{SPEAKERS}}. At least {{DIALOGUE_MIN}} shots have a line; never more than
  {{SILENT_RUN_MAX}} silent shots in a row.
- Cool and short. Two to eight words a line, one sentence, small words. Ghost is flat and
  unbothered, Roxy is fast and sarcastic, Dez is relaxed and amused.
- The joke is the swap: they could take millions, and the thing worth stealing is five minutes a day
  of AI. Play it completely straight.
- Nobody names a feature, promises money or a result, or sounds like an ad. The app is named only in
  the last line.
- Take out anything that sounds written or like an ad: "not just X but Y", "game changer",
  "unlock", "level up", em dashes, semicolons.
- The TOTAL word count of all vo_lines is {{VO_WORDS_MIN}}-{{VO_WORDS_MAX}} words. Count before you
  answer.

{{SHOT_RULES}}

Return only the JSON object.
