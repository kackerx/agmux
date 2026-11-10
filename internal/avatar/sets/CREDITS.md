# Built-in image sets: sources and licenses

The pictures of the first group are MIT-licensed, and each was checked in its source repository. The other groups were made for this project and come under the project's own terms (see their notes).

## aza_choi, cipher, default, forge, moss, nova, oana, quill, red, sprocket

- Source: https://github.com/testy-cool/pi-agent-portrait (`emotes/<name>/`)
- Author: testy-cool, based on pi-emote by Eiji Onchi (cgxeiji)
- License: MIT, Copyright (c) 2026 Eiji Onchi and testy-cool (`LICENSE-pi-agent-portrait`)
- `aza_choi` comes from pi-emote, https://github.com/shennguyenrs/pi-emote (MIT, Copyright (c) 2026 Eiji Onchi, `LICENSE-pi-emote`), as shipped in pi-agent-portrait.
- Used: the idle, think, read, write, tool, hi and success directories, without the alternate takes (`*_v2.png` and so on); the other states pi-agent-portrait has (talk, failure, compact, bash, search, heard, error, sleep, wait, interrupted) are not used. `aza_choi_nobg`, the `ascii*` sets, `test` and `_unused` are not included.
- Changes: scaled from 128 × 128 to 64 × 64 (2 × 2 averaging).

## developer, researcher, operator, tester, designer

- Source: made for this project with GPT in the pi-agent-portrait format (one directory per state), by the project owner.
- License: the project's own. The project has no LICENSE file yet, so until it has one all rights in these pictures are reserved.
- Used: the idle, think, read, write, tool, hi and success directories, without the alternate takes.
- Changes: each frame cut to its centered 3:2 part (126 × 84 from 128 × 128) by `tools/embedsets`; re-run it to rebuild these from the originals.

## naruto, sasuke, sakura, kakashi, itachi

- Source: made for this project with GPT in the pi-agent-portrait format, by the project owner.
- The characters belong to Masashi Kishimoto and Shueisha (the anime to Pierrot and TV Tokyo). These pictures are unofficial fan art: they have nothing to do with the rights holders and are not endorsed by them, and the project's terms give no rights in these characters to anyone.
- Used and changed: as above.

## rpg-sister, rpg-swordsman, rpg-paladin, rpg-ranger, rpg-cleric, rpg-arcanist, rpg-scholar, rpg-alchemist, rpg-merchant, rpg-rogue, rpg-bard

- Source: made for this project by the project owner, in the pi-agent-portrait format (one 6 × 5 sheet of 30 frames per character, cut into one directory per state; the source's README notes the per-frame fixes). The sheets come from an image model (`google/gemini-3.1-flash-image` through OpenRouter, per the source's `source-manifest.json`), with four CC0 1.0 class portraits of https://github.com/mangow314/party-hud as visual reference. The pictures are new; the upstream art is only the reference, and its author did not make or endorse them.
- License: the project's own, as for developer and the others of that group.
- Used: the idle, think, read, write, tool, hi and success directories, two frames each, without the alternate takes; the other states the source has are not used. The gold-framed versions, the GIFs and the 512 × 512 originals are not used.
- Changes: each frame cut to its centered 3:2 part (126 × 84 from 128 × 128) by `tools/embedsets`.
