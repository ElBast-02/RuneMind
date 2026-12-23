# Account settings: what works and what is only proposed

## Working now

Profile page, username change, password change with the current password, password reset by email, My Activity, email change, and sign out of all devices.

### How the email change works

1. The player enters the new address and the current password. RuneMind sends a six-digit code to the new address.
2. The player enters the code. Only then does the email change, and the account is marked as verified.

- The code lasts five minutes and locks after five wrong attempts. It works only for the address it was sent to.
- Open password reset links stop working, and other devices are signed out. The device used for the change stays signed in.
- The old address gets a short notice without the new address.
- An older, unverified account can enter the address it already has to become verified.
- No table was added. The code uses `verification_challenges`, which registration also uses. An unverified new account cannot sign in, so the two uses never meet.

## Proposed for later

**None of these exist in RuneMind.** They are ideas, and the website does not show them. Each one needs its own issue, design and tests first.

| Setting | What it would do | What it would need |
|---|---|---|
| Notification preferences | Choose which emails or notices to receive | A preferences table. Today RuneMind emails only codes and reset links, and the bell shows only open problems |
| Display and accessibility preferences | Larger text, stronger contrast or less motion | A saved choice for each player. RuneMind already follows the reduced motion setting of the device |
| Device list | See signed-in devices and sign out one of them | A page over `login_sessions`, with a device name and last use, which are not stored today |
| Privacy controls | Download or delete the account and its data | A confirmed delete, and a decision about [audit history](audit-history.md) |
