# Iro 4.0 demo library

Approved footage of the released **Iro 4.0** app for UGC hook-and-demo videos.
Every clip is 1080x1920, 30 fps, H.264, no sound: vertical, clean, no overlays, no status bar, no text added, no
music. It is the real app filmed by the Content Capture Lab in the app repo (9:16 mode,
`scripts/capture-lab/takes-vertical.js`), app commit `161f1652`.

**90 clips · 13.1 minutes · 98 MB.**
Lengths: 26 micro (up to 5.5 s), 55 standard (5.5 to 12.5 s),
9 extended (longer; pick a stretch with the UGC editor's start and length).

`catalog.json` holds every clip's metadata (id, title, category, feature, duration, length
class, resolution, fps, theme, app version, file, thumbnail, suggested uses, creator accounts),
plus `flags` (what on screen is not a real learner's real result: fixture AI output, simulated
score, sample names, seeded progress, replayed real AI News) and `text_zone` (a band, as shares
of the height, where text covers none of the app, measured over the clip's frames; null when the
screen has no empty band, then use the UGC editor's framed layout and put the text above the clip).
The UGC editor lists these clips first, grouped by category. The older Iro 3.x screen
recordings in `assets/screens/` are legacy: the editor labels them and keeps them out of the
default list.

Rebuild after filming again: `python tools/iro_demo_library/build.py <capture out> --commit <sha>`
(`--meta-only` refreshes the flags and text bands without re-encoding).

## By category

| Category | Clips | Total |
|---|---|---|
| Learning & gameplay | 40 | 367 s |
| AI tool mastery | 9 | 61 s |
| Training Grounds | 19 | 199 s |
| Operator | 10 | 70 s |
| More features | 12 | 90 s |

## Clips

| id | Title | Feature | Length | Theme | Accounts | Not real (flags) | Clear text band |
|---|---|---|---|---|---|---|---|
| `app-launch-light` | App launch | Launch screen and Learn map | 6.5 s (standard) | light | Official Iro, Alex Learns | - | none (use framed) |
| `learn-map-light` | Learn map | Learn map | 9.5 s (standard) | light | Official Iro, Alex Learns, Smarter with Maya, Mei Learns AI, AI with Ari | - | none (use framed) |
| `learn-map-dark` | Learn map (dark) | Learn map | 9.5 s (standard) | dark | Official Iro, Alex Learns, AI with Ari | - | none (use framed) |
| `world-map-claude-light` | Claude path world | Path worlds | 9.0 s (standard) | light | Official Iro, Mei Learns AI, AI with Ari | - | none (use framed) |
| `paths-browse-light` | Browse the paths | Your Paths | 10.5 s (standard) | light | Official Iro, Alex Learns, Smarter with Maya, Mei Learns AI, AI with Ari | - | none (use framed) |
| `lesson-open-light` | Start a lesson | Lesson start | 6.8 s (standard) | light | Official Iro, Alex Learns, Smarter with Maya, Mei Learns AI, AI with Ari | - | none (use framed) |
| `lesson-brief-light` | Lesson Brief | Lesson Brief | 5.7 s (standard) | light | Official Iro, Mei Learns AI, Alex Learns | - | none (use framed) |
| `lesson-brief-dark` | Lesson Brief (dark) | Lesson Brief | 6.4 s (standard) | dark | Official Iro, Mei Learns AI | - | none (use framed) |
| `brief-figure-light` | Interactive figure | Interactive Brief figure | 7.2 s (standard) | light | Mei Learns AI, AI with Ari, Official Iro | - | none (use framed) |
| `correct-answer-light` | Correct answer | Multiple choice | 4.2 s (micro) | light | Official Iro, Alex Learns, Smarter with Maya, Mei Learns AI, AI with Ari | - | none (use framed) |
| `sort-cards-light` | Sort the cards | Swipe sort | 8.6 s (standard) | light | Mei Learns AI, Alex Learns, Official Iro | - | none (use framed) |
| `match-pairs-light` | Match pairs | Match pairs | 8.9 s (standard) | light | Mei Learns AI, AI with Ari, Official Iro | - | none (use framed) |
| `combo-strike-light` | Combo strike | Combo | 3.9 s (micro) | light | Official Iro, Alex Learns | - | none (use framed) |
| `combo-three-light` | Three in a row | Combo | 2.4 s (micro) | light | Official Iro, Alex Learns | - | 0.24-0.32 |
| `lesson-playthrough-light` | Lesson playthrough | Full lesson | 21.7 s (extended) | light | Official Iro, Alex Learns, Smarter with Maya, Mei Learns AI, AI with Ari | - | none (use framed) |
| `lesson-full-run-light` | Whole lesson to rewards | Full lesson and rewards | 50.2 s (extended) | light | Official Iro, Alex Learns, Mei Learns AI | - | none (use framed) |
| `lesson-complete-xp-light` | Lesson complete: XP | Lesson complete | 10.1 s (standard) | light | Official Iro, Alex Learns | - | none (use framed) |
| `xp-count-up-diamond-dark` | XP count-up (dark) | Lesson complete | 11.0 s (standard) | dark | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `streak-after-lesson-dark` | Streak after a lesson | Streak | 3.9 s (micro) | dark | Alex Learns, Official Iro, Mei Learns AI | seeded progress | none (use framed) |
| `streak-ignition-light` | Streak ignition | Streak | 7.1 s (standard) | light | Official Iro, Alex Learns, Mei Learns AI | - | none (use framed) |
| `streak-ignition-dark` | Streak ignition (dark) | Streak | 7.1 s (standard) | dark | Official Iro, Alex Learns | - | none (use framed) |
| `streak-extension-light` | Streak extended | Streak | 5.2 s (micro) | light | Alex Learns, Mei Learns AI | - | none (use framed) |
| `streak-extension-dark` | Streak extended (dark) | Streak | 5.2 s (micro) | dark | Alex Learns, Official Iro | - | none (use framed) |
| `streak-milestone-30-light` | 30-day streak | Streak milestone | 9.0 s (standard) | light | Alex Learns, Official Iro, Mei Learns AI | seeded progress | none (use framed) |
| `streak-milestone-100-dark` | 100-day streak | Streak milestone | 9.0 s (standard) | dark | Alex Learns, Official Iro | seeded progress | none (use framed) |
| `streak-goal-light` | Streak goal | Streak goal | 9.3 s (standard) | light | Alex Learns, Mei Learns AI | - | none (use framed) |
| `quests-after-lesson-light` | Quest bar fills | Daily quests | 3.6 s (micro) | light | Official Iro, Alex Learns | - | none (use framed) |
| `quest-progress-light` | Daily quests | Daily quests | 6.5 s (standard) | light | Official Iro, Alex Learns | - | none (use framed) |
| `chest-common-light` | Quest chest | Chest | 9.1 s (standard) | light | Official Iro, Alex Learns | - | none (use framed) |
| `chest-epic-light` | Epic chest | Chest | 8.4 s (standard) | light | Official Iro, Alex Learns | - | none (use framed) |
| `chest-rare-dark` | Rare chest (dark) | Chest | 8.5 s (standard) | dark | Official Iro | - | none (use framed) |
| `chest-legendary-dark` | Legendary chest (dark) | Chest | 8.1 s (standard) | dark | Official Iro, Alex Learns | - | none (use framed) |
| `unit-complete-light` | Unit complete | Unit complete | 6.0 s (standard) | light | Official Iro, Alex Learns, Mei Learns AI | - | none (use framed) |
| `progress-finale-light` | After the lesson | Rank and certificate progress | 7.0 s (standard) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `rank-up-silver-to-gold` | Rank up: Gold | Rank up | 8.5 s (standard) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `rank-up-gold-to-platinum` | Rank up: Platinum | Rank up | 8.5 s (standard) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `rank-up-diamond-to-iridescent` | Rank up: Iridescent | Rank up | 8.5 s (standard) | light | Official Iro | seeded progress | none (use framed) |
| `iro-celebrates-silver-light` | Iro celebrates | Lesson celebration | 9.6 s (standard) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `iro-celebrates-iridescent-dark` | Iro celebrates (dark) | Lesson celebration | 9.6 s (standard) | dark | Official Iro | seeded progress | none (use framed) |
| `weekly-recap-dark` | Weekly recap | Weekly recap | 16.8 s (extended) | dark | Alex Learns, Official Iro, Mei Learns AI | sample names, seeded progress | none (use framed) |
| `chatgpt-lesson-light` | ChatGPT lesson | ChatGPT path | 4.9 s (micro) | light | Mei Learns AI, AI with Ari, Alex Learns, Smarter with Maya | - | none (use framed) |
| `claude-lesson-light` | Claude lesson | Claude path | 4.9 s (micro) | light | AI with Ari, Mei Learns AI, Smarter with Maya | - | none (use framed) |
| `world-map-chatgpt-light` | ChatGPT path world | ChatGPT path | 9.0 s (standard) | light | Mei Learns AI, AI with Ari, Official Iro | - | none (use framed) |
| `world-map-gemini-dark` | Gemini path world (dark) | Gemini path | 9.0 s (standard) | dark | AI with Ari, Official Iro | - | none (use framed) |
| `world-map-automation-light` | Automation path world | Automation path | 9.0 s (standard) | light | AI with Ari, Smarter with Maya, Official Iro | - | none (use framed) |
| `automation-sort-light` | Automate or not | Automation | 10.4 s (standard) | light | AI with Ari, Smarter with Maya | - | none (use framed) |
| `productivity-compare-light` | Better work prompt | AI for work | 4.9 s (micro) | light | Smarter with Maya, AI with Ari, Alex Learns | - | none (use framed) |
| `prompting-compare-light` | Specific beats vague | Prompting | 4.9 s (micro) | light | Mei Learns AI, AI with Ari, Smarter with Maya, Alex Learns | - | none (use framed) |
| `compare-prompts-dark` | Clear prompt wins (dark) | Prompting | 4.2 s (micro) | dark | AI with Ari, Mei Learns AI | - | 0.63-0.74 |
| `training-grounds-lab-light` | Training Grounds: Prompt Lab | Training Grounds | 4.6 s (micro) | light | Official Iro, AI with Ari, Mei Learns AI | simulated score | none (use framed) |
| `training-grounds-duel-dark` | Training Grounds: Duel | Training Grounds | 4.6 s (micro) | dark | Official Iro, Alex Learns | simulated score, sample names | none (use framed) |
| `training-grounds-library-light` | Training Grounds: Library | Training Grounds | 4.6 s (micro) | light | Official Iro, AI with Ari | - | none (use framed) |
| `prompt-lab-build-light` | Prompt Lab: build | Prompt Lab | 7.6 s (standard) | light | AI with Ari, Mei Learns AI, Smarter with Maya | fixture AI output | none (use framed) |
| `prompt-lab-score-light` | Prompt Lab: 10 out of 10 | Prompt Lab | 8.1 s (standard) | light | AI with Ari, Mei Learns AI, Official Iro | fixture AI output, simulated score | none (use framed) |
| `prompt-lab-compare-light` | Prompt Lab: before and after | Prompt Lab | 11.2 s (standard) | light | AI with Ari, Smarter with Maya, Mei Learns AI | fixture AI output, simulated score | none (use framed) |
| `prompt-lab-full-light` | Prompt Lab: full run | Prompt Lab | 25.9 s (extended) | light | AI with Ari, Mei Learns AI | fixture AI output, simulated score | none (use framed) |
| `image-lab-light` | Image Lab | Image Lab | 13.3 s (extended) | light | Mei Learns AI, AI with Ari, Official Iro | fixture AI output | none (use framed) |
| `image-lab-dark` | Image Lab (dark) | Image Lab | 13.3 s (extended) | dark | AI with Ari, Official Iro | fixture AI output | none (use framed) |
| `delegate-or-diy-light` | Delegate or DIY | Delegate or DIY | 4.9 s (micro) | light | Smarter with Maya, AI with Ari, Alex Learns | - | none (use framed) |
| `delegate-or-diy-dark` | Delegate or DIY (dark) | Delegate or DIY | 4.9 s (micro) | dark | AI with Ari, Smarter with Maya | - | none (use framed) |
| `duel-matchmaking-dark` | Duel: match found | Duel | 6.4 s (standard) | dark | Official Iro, Alex Learns | simulated score, sample names | none (use framed) |
| `duel-rounds-dark` | Duel rounds | Duel | 6.9 s (standard) | dark | Official Iro, Alex Learns | simulated score, sample names | none (use framed) |
| `duel-win-dark` | Duel victory | Duel victory | 6.5 s (standard) | dark | Official Iro, Alex Learns | simulated score, sample names | none (use framed) |
| `duel-full-match-dark` | A whole duel | Duel | 30.6 s (extended) | dark | Official Iro | simulated score, sample names | none (use framed) |
| `ask-iro-answer-light` | Ask Iro draws the answer | Ask Iro | 8.3 s (standard) | light | Mei Learns AI, AI with Ari, Smarter with Maya, Official Iro | fixture AI output | none (use framed) |
| `ask-iro-answer-dark` | Ask Iro (dark) | Ask Iro | 8.3 s (standard) | dark | AI with Ari, Official Iro | fixture AI output | none (use framed) |
| `ask-iro-visual-light` | Ask Iro: explore a visual | Ask Iro | 9.8 s (standard) | light | Mei Learns AI, AI with Ari | fixture AI output | none (use framed) |
| `ask-iro-quiz-dark` | Ask Iro quizzes you | Ask Iro | 18.7 s (extended) | dark | Mei Learns AI, Alex Learns | fixture AI output | none (use framed) |
| `progress-overview-light` | Operator Build | Profile and six skills | 9.0 s (standard) | light | Official Iro, Alex Learns, AI with Ari | seeded progress | none (use framed) |
| `avatar-light` | Customize your avatar | Avatar customization | 11.5 s (standard) | light | Official Iro, Alex Learns, Mei Learns AI | seeded progress | none (use framed) |
| `gear-unlock-light` | Gear unlocked | Gear unlock and equip | 4.6 s (micro) | light | Official Iro, Alex Learns | seeded progress | 0.12-0.24 |
| `rank-ascension-bronze-light` | Starting rank: Bronze | Rank progression | 5.1 s (micro) | light | Official Iro, Mei Learns AI | seeded progress | none (use framed) |
| `rank-ascension-gold-light` | Rank reveal: Gold | Rank progression | 5.1 s (micro) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `rank-ascension-diamond-dark` | Rank reveal: Diamond | Rank progression | 5.1 s (micro) | dark | Official Iro | seeded progress | none (use framed) |
| `rank-ascension-iridescent-light` | Rank reveal: Iridescent | Rank progression | 5.1 s (micro) | light | Official Iro | seeded progress | none (use framed) |
| `league-light` | Weekly league | Weekly league | 8.5 s (standard) | light | Official Iro, Alex Learns | sample names, seeded progress | none (use framed) |
| `quests-board-light` | Quest board | Quests | 7.5 s (standard) | light | Official Iro, Alex Learns | seeded progress | none (use framed) |
| `awards-light` | Badges and certificates | Awards | 8.5 s (standard) | light | Official Iro, Alex Learns | sample names, seeded progress | none (use framed) |
| `ai-news-light` | AI News this week | AI News | 10.0 s (standard) | light | AI with Ari, Smarter with Maya, Official Iro | real AI News stories (published briefings, replayed) | none (use framed) |
| `ai-news-story-light` | Open an AI News story | AI News | 7.9 s (standard) | light | AI with Ari, Smarter with Maya | real AI News stories (published briefings, replayed) | none (use framed) |
| `prompt-library-light` | Prompt Library | Prompt Library | 8.2 s (standard) | light | Smarter with Maya, AI with Ari, Mei Learns AI | - | none (use framed) |
| `certificate-light` | Certificate | Certificate | 3.6 s (micro) | light | Smarter with Maya, Alex Learns, AI with Ari | sample names | 0.12-0.30 |
| `podcast-player-light` | Lesson podcast | Podcast mode | 3.6 s (micro) | light | Mei Learns AI, Alex Learns | - | none (use framed) |
| `create-conversation-light` | Create Studio: ask for any topic | Create Studio | 9.2 s (standard) | light | Mei Learns AI, Alex Learns, Official Iro | fixture AI output | none (use framed) |
| `create-build-reveal-light` | Create Studio: path built | Create Studio | 14.1 s (extended) | light | Mei Learns AI, Official Iro | fixture AI output | none (use framed) |
| `create-home-dark` | Create Studio home (dark) | Create Studio | 9.0 s (standard) | dark | Official Iro | - | none (use framed) |
| `create-reveal-dark` | Custom path reveal (dark) | Create Studio | 8.8 s (standard) | dark | Official Iro, Mei Learns AI | fixture AI output | none (use framed) |
| `building-path-light` | Building your path | Personal path | 6.2 s (standard) | light | Official Iro, Mei Learns AI | - | none (use framed) |
| `commitment-stamp-light` | Commitment stamp | Onboarding | 5.2 s (micro) | light | Official Iro, Alex Learns | - | none (use framed) |
| `pro-launch-light` | Pro launch | Iro Pro | 3.7 s (micro) | light | Official Iro | - | 0.56-0.74 |

## Limits

- Filmed in a browser (Chromium) from the app's development web build: it shows layout,
  motion and timing, not native rendering, the keyboard or device performance.
- No backend: AI News shows the real Nov 30 to Dec 6 2026 briefing from a fixture; the Image
  Lab result is one of Iro's own AI-generated cover images, served as the generation result;
  Prompt Lab answers from a recorded live run; Ask Iro and Create Studio answer from the app's
  own preview fixtures; the duel opponent is the app's simulated opponent.
- No sound: the app's sound effects are not in the clips.
