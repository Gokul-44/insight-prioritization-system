# 10-minute demo

> If you still mean to fill in the real estate sheet (`eval/truth/how_to_label.md`), do it
> **before** reading this or opening the app.

## The day before

1. `uv run ips data telecom`, then `uv run ips demo`.
2. Open every screen once for `telecom` and `realestate`, so nothing loads for the first
   time while people watch.
3. Confirm each column mapping yourself: "New data", choose the database, check every line,
   tick the box, type your name, "Confirm and save". Until then the screen says the mapping
   was not checked by a person.
4. Run `uv run python eval/run.py estimate`. The last line shows how many model requests
   are available. Keep at least 20.
5. Run `uv run python eval/run.py report`, so the Trust report shows every saved run. Then
   read its "Consistent?" row, because you will be asked about it.
6. Record the backup video (steps at the end).

## Just before

- `uv run ips data telecom` puts the demo data back to its starting state.
- `uv run ips demo`, then choose `telecom` in the sidebar. If the browser does not open, go
  to http://localhost:8501.
- Open a second PowerShell window in the project folder.

## Script

| Time | Screen | Do | Say |
|---|---|---|---|
| 0:00 | Home | Nothing yet | "An insight engine finds more than anyone can act on. Counting complaints picks the loudest, not the most important." |
| 1:00 | Home | Point at the first two cards | "eSIM failures are rising among higher-paying customers. Overheating routers affect a handful, but it is a safety matter, so it is near the top." |
| 2:00 | Home | Open "3 more" to show the app colours card, then scroll to "Check before acting" | "The most complaints is not the highest priority. This other one claims a doubling the data does not show, so it is held back." |
| 3:00 | Why this score | Open eSIM. Show stated against found, the four factors, the messages, the query, the picture | "The counts come from database queries. This one picks the records, and you can copy it. The model rates how bad each message is, and a fixed formula makes the score." |
| 5:00 | PowerShell, then Home | `uv run ips add telecom TEL-06 --count 60`, then click "Home" in the sidebar | "One customer had reported roaming packs failing. I added sixty more from outside the app. It moved from Monitor to Plan and into the top five." |
| 6:30 | Live lab | "What if: weights", move "How bad it is", press "Try these weights" | "The weights are a business judgement. You can see what changes if you disagree." |
| 7:00 | Time machine | Pick "eSIM activation is failing" | "This re-scores past weeks from the messages dated up to each week, against simple counting. It cannot check claims for past weeks, so its numbers differ from Home. Older weeks lean on star ratings." |
| 8:00 | Sidebar: `realestate` | Home, then "New data", choose `realestate`, "Propose a mapping" (uses one model request) | "A new industry: the columns are proposed and checked, and a person confirms them. The scoring code did not change." |
| 9:00 | Trust report | Read the notes at the top, then the one "met" row and the three "not met" rows | "One test passed: changing the weights did not change the top three. Three failed: a second model gave a different top three, one false claim got through, and fresh AI answers are not consistent enough. Ranking quality is not measured yet." |

Afterwards: `uv run ips data telecom`.

## If something goes wrong

| Problem | Do this |
|---|---|
| Internet is down, or a screen waits on the model | Press Ctrl+C in the app window. Run `Rename-Item .env .env.off`, then `uv run ips demo`. The screens use saved model answers. New messages get a star-rating estimate, and the screen says so. "Propose a mapping" uses rules about column names, and says so. Rename the file back afterwards. |
| The daily model limit is reached | Carry on. Saved answers are used. |
| The app does not start | `uv run ips score telecom` prints the ranking in the terminal. |
| The laptop or screen fails | Play the backup video. |

## Recording the backup video (Windows 11)

1. Start the app and make the browser full screen (F11).
2. Press **Win + Shift + R**, drag over the whole screen, switch the microphone on and press
   **Start**.
3. Follow the script above once, without stopping.
4. Press **Stop**, then **Save**. Keep the file outside the project folder, and copy it to
   your phone or a USB stick as well.
