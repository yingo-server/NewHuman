# Frontend architecture

```
src/
  main.ts              app controller: shell, routing, render scheduling, live loops
  core/
    api.ts             fetch wrapper, edit-password auth, problem+json errors
    state.ts           single mutable UI state + caches + app hooks
    dom.ts             $, esc, formatting, toast, card, dialog
    live.ts            thread polling (pauses while reading/expanded)
    sound.ts           WebAudio terminal SFX (no assets)
    demo.ts            /demo read-only random dataset
  ui/
    outputs.ts         reusable output blocks (models, refresh, diagnostics)
  views/
    overview.ts        runtime dashboard
    chats.ts           session picker, transcript, persona/safety/stats panes
    bots.ts            bot list + edit form
    providers.ts       provider list + add dialog
    settings.ts        prompts, fields, ops, memos
    guide.ts           static documentation
    lock.ts            edit-password gate
  actions/
    index.ts           delegated data-act / data-sub / data-mode handlers
styles/
  index.css            bundle entry
  tokens.css           terminal palette + type + spacing
  base.css             reset, sidebar/topbar dual layout, CRT scene
  layout.css           cards, stats, grids, rows, composer
  components.css       buttons, forms, chat, dialog, toast, outputs
  terminal.css         motion, status strip, desktop reading widths
```

## Layout system

- Desktop (>860px): fixed 232px command sidebar; content max 1180px.
- Mobile (≤860px): sticky two-row header (brand/tools, horizontal nav); content full width.
- Chat: composer precedes persona history; transcript caps at 960px on desktop.
- CSS only switches layout; no JS viewport branching.

## Data flow

```
DOM event -> actions/index.ts -> core/api.ts -> state.ts
                                      |
                                      v
                               appHooks.render()
                                      |
                                      v
                          views/*.ts -> innerHTML
```

Views never attach listeners. Actions never build page HTML (except tiny inline outputs). This keeps render and behavior separable.

## Theme

`styles/tokens.css` is the only place with colors/typography. Terminal green variables:
`--primary #39ff88`, `--text #a8ffc4`, `--bg #010402`. All components consume tokens.

## Sound

`sound.ts` synthesizes short square/triangle blips after the first pointer gesture. It is persisted in `localStorage` and toggled from the shell. No audio files, no network requests.
