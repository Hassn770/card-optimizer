# Design skills

Claude Code loads these when it works on this repository. The site does not use them.

| Folder | Source | Commit | Licence |
| --- | --- | --- | --- |
| `frontend-design` | [anthropics/skills](https://github.com/anthropics/skills) | `719bc4d` | Apache 2.0 |
| `hallmark` | [Nutlope/hallmark](https://github.com/Nutlope/hallmark) | `04977e1` | MIT |
| `impeccable` | [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | `3c761b6` | Apache 2.0 |
| every other folder | [emilkowalski/skills](https://github.com/emilkowalski/skills) | `82d613b` | MIT |

Each folder keeps its licence file.

## Left out on purpose

- **impeccable**: the `scripts` folder and the edit hooks. The launcher downloads a program and runs it with full access to the machine. The written guidance works without it: where it calls `scripts/impeccable`, follow its "Launcher unavailable" step.
- **hallmark**: theme pictures, tests, the hook installers and the image generator, which needs a paid key.
- **emilkowalski/skills**: `animate-expo`, `write-swift` and `ask-sonner`, because this site has no React Native, Swift or Sonner.

## Updating

Clone the source, read what changed, copy the folder again with the same parts left out, and change the commit in the table.
