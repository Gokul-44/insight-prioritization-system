# Likely questions, with short answers

Numbers marked *measured* come from saved runs in `eval/results/`.

## The idea

**Why not just ask a language model to rank the insights?**
It cannot show where a number came from, and its answer can change. Here the model's
part in a score is to rate how bad each message is, and to read numbers written in a summary;
the database and a fixed formula do the rest. A model-only baseline is
saved for comparison, but which one ranks better is *not measured* until a person has written
the correct priorities.

**Why not count complaints?**
Counting cannot see harm, money at stake or growth. The loudest topic is often a minor one.

**What does the score mean?**
0 to 100 on a fixed scale, the same for every industry. 65 and above: act now. 45-64: plan.
30-44: monitor. Below 30: park.

## Trust

**Where did the weights come from?**
They are a judgement: consequence (severity, impact) 60%, spread (frequency, trend) 40%.
They are not learned. *Measured:* changing every weight by up to 25%, 1,000 times, kept the
same top 3 in every trial, on all four data sets.

**What if an insight states a wrong number?**
It is checked against the data. *Measured:* 9 of 10 planted wrong claims were caught, with
no false alarms. The one missed was 15% off, inside the 20% tolerance set before the freeze.

**How do you stop a rare safety problem being buried by volume?**
Three or more customers with a confirmed safety-level message lift it to at least 70.

**Why is an insight with a wrong number still near the top?**
The safety minimum wins over the penalty for a wrong claim: if the records are real and three
or more customers have confirmed safety cases, it stays high, and the screen still says the
claim does not match.

**Are the severity labels right?**
*Not measured.* The sheet of 100 messages is not filled in.

**Would another model give the same ranking?**
No, not reliably. *Measured:* a second open-weight model shared only 1 or 2 of the top 3 on
each data set. The difference comes from how bad each model thinks a message is, and from
which messages it counts as safety cases. This is the weakest part of the system today. The
fixes to try next are labelled examples for the model, checking levels against a person's
labels, and a person confirming every safety case.

**Does it give the same answer every time?**
With saved model answers, yes: a re-run is identical. With fresh answers, no. *Measured* on
one data set, 5 runs: only 60% of 258 messages got the same level every time (the target was
95%), and one score moved by 29.1 points (the target was 2). 5 of 12 insights moved by more
than 2 points and 2 changed their action band. The top 3 changed in one run. Most differences
were one level (93 messages), and 9 were two levels or more.

**Can a safety problem be missed?**
Yes. *Measured:* in one of 5 fresh runs the model marked no message as danger, not even a
child nearly burning a hand on a router. That insight fell from 2nd to 8th. The safety minimum
depends on the model's reading, so a person has to check safety cases.

**Why does the time machine show other scores than Home?**
It does not check claims, because an insight written today cannot be checked against an
earlier date. Without that check there is less trust, so eSIM shows 62 there and 71 on Home.
Places can differ too, even for the latest week.

**What if the lineage filter is wrong?**
If it matches nothing, or every listed record is missing, the insight is held back. If only
some are missing, confidence is lowered. A filter that is wrong but consistent still needs a
person to notice it.

**Did you tune the rules to the data?**
The rules were frozen with the git tag `scoring-v1` before the real estate data was made.
Some rules changed before the freeze, after the first data existed. They are listed in
`docs/limits.md` and `docs/reviews.md`. No weight or anchor changed.

## Working on other data

**Does it work for a new industry?**
You give a database, insights and lineage, and confirm a column mapping. The real estate set
was scored with no change to the scoring code. How good its ranking is stays *not measured*
until its tiers are written.

**Was it tested on real data?**
No. The loader for public complaints is built and tested with invented rows, but no real
complaints were loaded. They must be downloaded by hand, because the official site refuses
automated downloads.

**Data without money, ratings or outcomes?**
Missing factors are left out and confidence is lowered. Nothing is filled in by guessing.

## Engineering

**What if the model is down?**
Saved answers are used, then star ratings, and otherwise the insight is marked "Check before
acting". The screen says which happened.

**Can a customer message trick the model?**
Messages are sent as data with an instruction never to follow them, the reply must match a
fixed shape. A hostile message could still sway severity labels, including others sent in
the same request. It cannot write a score.

**Can a query damage the database?**
Only one read-only SELECT over known tables is accepted, with row and time limits.

**Why read only 25 messages for each insight?**
To stay inside the free model limits. It makes severity less precise and can miss a rare
case; a button reads them all.

**What does it cost?**
Nothing on the free tier. Each run's tokens and list-price cost are on the Run records screen.

**Which models?**
`openai/gpt-oss-120b` (open weights, Apache 2.0). The second opinion in the Trust report is
`qwen/qwen3.8-27b`, also open weights.

## Poor or missing results: what to say

| Result | A short, honest answer |
|---|---|
| 9 of 10 false claims caught | "It missed one claim that was 15% off. I had accepted up to 20% before freezing the rules, and I did not change that afterwards." |
| A second model did not give the same top 3 | "Today the ranking depends on which model reads the messages. That is the weakest part." |
| The safety minimum is fragile | "It needs three confirmed safety cases, and similar messages do not always get the same level. A person has to check safety cases." |
| Ranking quality not measured | "I cannot say the ranking is right. The priority sheets are not filled in." |
| Severity labels not measured | "Nobody has checked the model's labels against a person's." |
| Fresh runs: labels 60% the same (target 95%) | "I missed this. Asked again, the model often gives a message a level one step higher or lower." |
| Fresh runs: a score moved 29.1 points (target 2) | "I missed this badly. In one run of five the model did not treat the router burns as danger, so that insight dropped out of the top 3. Saved answers keep the screen steady, but the real fix is a person checking safety cases." |
| Real complaints not loaded | "It has not been tested on real text." |
| Three priority sheets left blank | "I left telecom, automotive and retail blank on purpose. I built with those sets, so ratings on them would be weak evidence." |
| Only one person rates | "At most it is one person's opinion, not a proven correct answer." |
| Spots growth early | "In the three invented build sets it was earlier than counting, or already had the problem high. That shows behaviour, not accuracy, and about half of the past severity levels come from star ratings. Real estate: not measured." |

## What would you do next?

Label real outcomes and learn the weights from them; add review of lineage filters by a
person; read more messages for each insight on a paid model plan.
