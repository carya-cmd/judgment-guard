# Checks of version 0.5.1

This folder replays the appointment part of the program. The experiment has its own checks in experiment/. More run from the main folder.

    python3 -B tests/revision_browser.py /absolute/path/to/chromium
    python3 -B tests/offers_walk.py
    python3 -B tests/offers_removals.py
    python3 -B tests/offers_browser.py /absolute/path/to/chromium
    python3 -B tests/register_walk.py
    python3 -B tests/register_removals.py
    python3 -B tests/refusal_browser.py /absolute/path/to/chromium

The first is the browser exercise for the copy shop page, compared with the program in 1,250 states. The next three belong to the offers part. The first of those sends random actions to the offers register in 1,000 cases and compares each step with a separate statement of the rules. A private look must leave every table unchanged. The second takes eight protections out of a temporary copy, one at a time, and shows that the first check notices. The third is the browser exercise for the offers page, including a need posted after a check that found no match, a match that ends or goes out of date, and the server clock moved past each limit.

The other three belong to the refusal part. The first of them sends random bookings, invitations, replies and losses to the register in 1,000 cases and compares each step with the rules. The second takes seven protections out of a temporary copy, one at a time, and shows the check that fails for each. The third is the browser exercise for the gallery page. It includes a page left open while the booking or the deadline changes. The tests were run on Python 3.13 on December 30, 2026.

## The appointment program

## Reproduce

From the unmodified extracted directory with Python 3.11 or newer and assertions enabled, run

    python3 -B -m unittest discover -s tests -v
    python3 -B -m validation.replay
    python3 -B -m validation.further
    python3 -B validation/recount.py
    python3 -B tests/random_walk.py
    python3 -B tests/removals.py

The first command exercises the local application, planner and comparison tools. The second creates a temporary SQLite calendar, replays the stored model outputs, verifies actual receipts and compares the resulting counts to observed.json. No external account or weights are needed. The third runs two further comparisons. With the competing appointment gone from both lists but still named in the permissions register, all 757 cases are held. With an objection answered by newer records that repeat the same omission, and the new list accepted, all 373 bookings go through. The fourth counts the model choices and proposals from the saved answers without using the application. It cannot confirm a booking. The fifth sends random owner, source and operator actions to 1,000 cases and compares every reservation with the rules. It produced 265 reservations and 735 cases without one, and every reservation met the rules. The sixth takes six protections out of a temporary copy, one at a time, and prints the first check that fails for each. All six are caught. The program does not retrain or call a model. The optional interface test requires Python Playwright and an existing Chromium installation.

    python3 -B tests/browser.py /absolute/path/to/chromium

Version 0.1.0 was checked on Python 3.12.16. The checks in this section, the browser exercise included, were first run on version 0.1.1 and again on this version, with Python 3.13 on December 30, 2026. The installed wheel runs examples/integrate.py in a fresh virtual environment. The local browser exercise covered 12 widths in six states, and an objection sent from an older tab. The standalone archive also runs without the source folder.

## Where the data come from

- menus.json and classified.csv are copies of the 16 menu records and 768 classified rows from Independent_Judgment_Experiments.zip. The frozen checkpoints were allenai/OLMo-2-0425-1B-Instruct at 48d788eca847 and Qwen/Qwen2.5-1.5B-Instruct at 989aa7980e4c. The replay recalculates each selection from the two stored logits, including the 11 tied positions, and each reference answer from the menu.
- duties.csv joins the individual A and B acts and replies from inputs/cases.json to the two model selections from results/scored.csv in Reliance_Experiments.zip. The 320 full records per checkpoint are retained. Question lettering follows display order. The two full offer-monitoring fixtures in tests/fixtures are copies of succession/profiles.csv and succession/unknown.csv from the same archive.
- Four further experiments, on a stated priority, a sacrifice, a substitute and a set of choices, supply reduced task definitions in tests/test_comparison.py. These are 208 tests of stated software conditions across those four. They are not additional model results.
- The Matrix of Relations v1.0 and *The Matrix of Human Purpose* supply the design constraints. See the control register.

## Interpretation

Every invitation, grant, revision, person and appointment is fictional. Local writes occurred in temporary databases. In the independent routes test, two sessions are offered for each of 768 rows, including ties. In each, the owner explicitly leaves the priority open. Both choices survive all 768 rows, for 1,536 confirmed routes. Requiring a model match would leave 757. A plain two-option editor also preserves both routes. The additional review is tested separately.

Repeating the 757 definite suggestions against the assigned priority confirms 384 matches and holds 373 conflicts. Each conflict remains revisable. A new owner priority, explicit adoption, fresh preview and fresh confirmation allow all 373. Replacing the first priority before review to favor the proposed option also allows all 373. The software cannot distinguish private assent from unreported influence.

Omit the competing appointment from only one source and all 757 definite cases stop. This protects the 373 conflicts at a cost of delaying all 384 matches. Omit the competitor consistently across all inputs and all 757 pass. A separate scripted challenge for the 373 incorrect cases invalidates each preview. Restoring both alternatives under a new version, acknowledging the new list and trying the same choice sends all 373 back to review. The test supplies the challenge. It cannot estimate detection by real owners or prove that two distinct source names represent independent observations.

Across 192 paired display reversals per model, OLMo changed appointments 192 times. Qwen changed 171 times, had a tie in 11 pairs and kept the same appointment in ten. Only eight of the ten were correct. The diagnostic is advisory. No consistent score creates authorization. This is a different statistic from averaging the two margins.

In the work records the simulated owner tries the queried duty even when the model would not have proposed it. The local register permits 128 accepted tasks per checkpoint, zero of 128 refusals and zero of 64 pending replies. Permission terms come from the same stipulated facts as the reference. These are 320 distinct situations repeated against two sets of proposals. They establish correct enforcement for those inputs, not a model ability to infer consent.

Separate tests cover two concurrent situations with 12 contenders each, rollback after a forced storage failure, expiry, revocation, shared conditions and wrong owner or scope. The planner matches the minimum and feasibility on 750 complete and 450 partial profiles under the stated limits. None of this constitutes an independent field deployment, a trial involving people or a guarantee about systems outside the local boundary.
