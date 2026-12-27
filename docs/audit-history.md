# Audit history: what is kept, who sees it and for how long

RuneMind records important account, character, build and boss actions in the table `activity_events`.
The code is in `backend/services/activity.py`, and the pages are in `backend/routes/account.py`.

## What one entry holds

The action, who did it, whose account it concerns, the affected account, character or build, the time, and whether it worked.
Passwords, codes, reset links, session values and the text typed into a failed sign-in are never stored.

## What happens if an entry cannot be saved

**The action is not saved either.** An action and its entry are written in the same database transaction, so both are saved or neither is.
The player sees "Your change was not saved. Please try again." and can repeat the action. A sign-in without an entry does not open the account.

The good side is that no saved change is missing from the history. The price is that players cannot change anything, or sign in, while the
history table is broken. That suits this project, because the history is in the same database as everything else and would rarely fail alone.

RuneMind also writes one line to the server log, with the page and the kind of error only. The full error text can hold a player's data, so it is left out.
The test `test_nothing_is_saved_without_its_history_entry` checks five actions and a sign-in.

## Who can see it

| Person | Can see |
|---|---|
| Player | Only entries about their own account, on My Activity |
| Administrator | Every entry, on the Admin Dashboard |

The server checks this on every request. Players see 20 entries on a page, newest first, and can filter them by event and result.

## How long it is kept

**Decision, 23 December 2026: history is kept for as long as the account exists. RuneMind deletes nothing automatically.**

- Players want to look back at old changes, and an entry is one small row.
- RuneMind runs on the owner's computer for a graduation project, so there is no large or public set of users.
- There is no scheduled job that could fail or delete the wrong rows.

The other option was to delete entries after 12 months. It keeps less personal data, but it needs a scheduled command and tests.
Review this decision before any public release, because privacy rules can require a fixed limit.

RuneMind has no page for deleting an account. If an account row is deleted in the database, its entries stay, and
`ON DELETE SET NULL` clears their links to the person. Entries about the account itself still hold its old number in `resource_id`.
