# Account settings: what works and what is only proposed

## Working now

Profile page, username change, password change with the current password, password reset by email, My Activity, and sign out of all devices.

## Proposed for later

**None of these exist in RuneMind.** They are ideas, and the website does not show them. Each one needs its own issue, design and tests first.

| Setting | What it would do | What it would need |
|---|---|---|
| Notification preferences | Choose which emails or notices to receive | A preferences table. Today RuneMind emails only codes and reset links, and the bell shows only open problems |
| Display and accessibility preferences | Larger text, stronger contrast or less motion | A saved choice for each player. RuneMind already follows the reduced motion setting of the device |
| Device list | See signed-in devices and sign out one of them | A page over `login_sessions`, with a device name and last use, which are not stored today |
| Privacy controls | Download or delete the account and its data | A confirmed delete, and a decision about [audit history](audit-history.md) |
| Email change | Move the account to another address | The current password, a code sent to the new address, and a notice to the old one. The old address stays until the code is confirmed |
