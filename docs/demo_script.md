# 10-minute demo

> Write your tier sheets (`eval/truth/how_to_label.md`) **before** reading this: it says
> what the screens show.

## The day before

1. `uv run ips data telecom`, then `uv run ips demo`.
2. Open every screen once for `telecom` and `realestate`, so nothing loads for the first
   time while people watch.
3. Run `uv run python eval/run.py estimate`. The last line shows how many model requests
   are available. Keep at least 20.
4. Record the backup video (steps at the end).

## Just before

- `uv run ips data telecom` puts the demo data back to its starting state.
- `uv run ips demo`, then choose `telecom` in the sidebar.
- Open a second PowerShell window in the project folder.

## Script

| Time | Screen | Do | Say |
|---|---|---|---|
| 0:00 | Home | Nothing yet | "An insight engine finds more than anyone can act on. Counting complaints picks the loudest, not the most important." |
| 1:00 | Home | Point at the first two cards | "eSIM failures are rising among higher-paying customers. Overheating routers affect a handful, but it is a safety matter, so it is near the top." |
| 2:00 | Home | Open "3 more" to show the app colours card, then scroll to "Check before acting" | "The most complaints is not the highest priority. This other one claims a doubling the data does not show, so it is held back." |
| 3:00 | Why this score | Open eSIM. Show stated against found, the four factors, the messages, the query, the picture | "Every number comes from a database query you can copy. The model only rates how bad each message is." |
| 5:00 | PowerShell, then Home | `uv run ips add telecom TEL-06 --count 60`, then reload the page | "One customer had reported roaming packs failing. I added sixty more from outside the app. It moved from Monitor to Plan and into the top five." |
| 6:30 | Live lab | "What if: weights", move "How bad it is", press "Try these weights" | "The weights are a business judgement. You can see what changes if you disagree." |
| 7:00 | Time machine | Pick "eSIM activation is failing" | "This re-scores past weeks using only what was known then, against simple counting." |
| 8:00 | Sidebar: `realestate` | Home, then "New data", choose `realestate`, "Propose a mapping" (uses one model request) | "A new industry: the columns are proposed, checked and confirmed. The scoring code did not change." |
| 9:00 | Trust report | Read two met and two not-measured rows | "Here is what is proven, what failed and what is not measured yet." |

Afterwards: `uv run ips data telecom`.

## If something goes wrong

| Problem | Do this |
|---|---|
| Internet is down, or a screen waits on the model | Press Ctrl+C in the app window. Run `Rename-Item .env .env.off`, then `uv run ips demo`. The screens use saved model answers. New messages get a star-rating estimate, and the screen says so. Rename the file back afterwards. |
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
