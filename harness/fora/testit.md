Build one file: index.html. Vanilla HTML, CSS, and JS inside that file only. No other source files, no React, Vue, Svelte, Tailwind, npm, bundlers, or CDNs (no Google Fonts, no chart libraries). Opening the file in a browser must work on file://. Offline.

Product: Northline Transit Command (NTC)

A dense operations console for a fictional metro + bus agency. Control-room UI, not a marketing site. Document title: NTC — Desk 4. System font stack. CSS variables. Dark theme default.

Mock world (hardcode in the same file)
- 4 lines: Red, Blue, Green, Amber
- 18 stations, 40+ vehicles, 24 incidents, 12 service days of ridership, 8 depots, 6 control zones
- One in-memory store with pub/sub. Persist to localStorage key ntc.v1 with a schema version. Corrupt JSON falls back to seed.
- First paint: skeleton, ~400ms fake load, then data.
- Every panel has loading, empty, error, and populated states.

Shell
- Left icon rail: Overview, Map, Board, Timetable, Analytics, Dispatch, Yards, Settings
- Top bar: NTC wordmark, live clock, service-day selector, LIVE mock chip, operator Desk 4 / Rao
- Command palette: Ctrl/Cmd+K. Fuzzy search stations, vehicles, incidents, and commands (hold Red at Central, theme dark, goto board). Grouped results. Arrow keys + Enter.
- Bottom status: mock WS connected, last tick age (4s ago), vehicle count, incident count, delay-minutes, theme toggle
- Toasts, bottom-right, max 4. Escape dismisses the top one.
- Hash routes with back/forward: #/map #/board #/timetable #/analytics #/dispatch #/yards #/settings

Map (#/map)
- Full-bleed schematic (SVG or canvas) of the 4 lines and interchanges
- Vehicles as dots on polylines. Tick every 1s. Distinct marks for holding / delayed / out-of-service
- Click vehicle → drawer: run id, headway, next 4 stops, occupancy %, driver, radio, last GPS age
- Click station → live board: next 3 arrivals, crowd, elevator, incidents at that node
- Filters: line, delay > 3m, occupancy > 80%, depot only
- Minimap, zoom/pan. Keyboard: +/- zoom, arrows pan, F fit

Board (#/board)
- Kanban: New, Acknowledged, En-route, On-scene, Holding, Resolved
- Cards: severity S1–S4, line color pip, station, age, owner desk, tags (signal, crowd, medical, weather, vandalism, power)
- Drag between columns (pointer and keyboard). Column change updates the store, a toast, and a map badge
- Filters: severity, line, zone, owner, text
- Detail drawer: event timeline, fake radio log, linked vehicles, actions escalate / page yard / hold line (they mutate state)
- SLA clock on S1/S2. Overdue cards pulse unless reduced motion is on
- Empty filter result has a clear filters action

Timetable (#/timetable)
- Horizontal Gantt: rows = runs, x = 04:00–01:00
- Blocks colored by line. Delay stretches a block and hatches it
- Scrubbable now line
- Click block → same inspector as the map
- Headway heatmap strip under the chart
- Toggle: by line / by depot / only delayed

Analytics (#/analytics)
- Draw charts yourself (canvas or SVG). No chart library.
  1. 12-day ridership stacked by line
  2. Delay minutes by hour (today)
  3. Farebox vs budget (bullet)
  4. Occupancy histogram
  5. Incident mix donut (S1–S4)
- KPI strip: OTP %, mean delay, peak load, open S1, vehicles available
- Range chips: Today / 7d / 30d (synthesize 30d)

Dispatch (#/dispatch)
- 5-step wizard: Type → Location → Resource → Instructions → Confirm
- Types: hold, short-turn, extra, bus bridge, medical, police, power isolation
- Location: station typeahead from the seed
- Resource: depot + available extra consist / supervisor car
- Instructions: per-type templates, required fields, 280-char radio preview
- Confirm writes an incident on the Board, a hold on the Map, and a toast. Cancel is a no-op.
- Inline validation, step dots, Back/Next, Cmd+Enter on the last step

Yards (#/yards)
- 8 depot cards: spare consists, out-of-service list, fuel/charge %, next pull-out
- Click depot → sortable consist table
- Release to service adds that consist to the map as a new vehicle

Settings (#/settings)
- Theme: dark, light, high-contrast
- Density: comfortable / compact
- Reduced motion
- Edit operator callsign (persist)
- Reset mock world
- Simulate outage (map signal lost error)
- Keyboard cheat-sheet

Keyboard and a11y
- Ctrl+K palette
- g then m / b / t / a / d / y / s to jump routes
- ? opens the cheat sheet
- Esc closes drawers, palette, toasts
- Drawers are dialogs: focus trap, restore focus, Esc
- Contrast AA in both themes. Visible focus rings
- prefers-reduced-motion (and the setting) kills pulses and vehicle easing

Done when
- One file, index.html, and every hash route works without throwing on file://
- Palette can find a station and an incident
- Dragging a Board card updates the store and a Map badge
- The dispatch wizard creates a visible incident
- Theme and density survive reload
