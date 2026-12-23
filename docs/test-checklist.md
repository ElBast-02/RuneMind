# Manual test checklist

Start the website with the [test command](../README.md#test-the-full-app-with-private-data). Do each step on a wide window,
then repeat the marked ones (📱) at phone width.

**Account**
- [ ] Register. The code arrives in the Mailpit inbox and the account opens.
- [ ] Sign out, use "Forgot password", open the link in Mailpit and sign in with the new password.
- [ ] Change the email in Account Settings with the code from Mailpit. My Profile shows the new address and the old one gets a notice.
- [ ] Sign in on two browsers, press "Sign out of all devices" in Account Settings on one, and check that both ask you to sign in.

**Character and build**
- [ ] Create a character, set it active, and create a build.
- [ ] Equip a weapon, armor and a talisman. The equipment load changes after each one.
- [ ] Set the weapon's upgrade level and save it.
- [ ] Open the Item Database, search for an item and compare its numbers with the game.

**Pictures** 📱
- [ ] In the Item Database, an axe, a bow and a katana each show a different picture that fits the item.
- [ ] The boss list and boss page show a picture that fits the boss, or the boss icon.

**Boss progress** 📱
- [ ] Open Bosses. Every boss starts as Not Attempted.
- [ ] Record a fight without a win. The boss becomes In Progress.
- [ ] Record a win. It becomes Defeated and the attempts add up.
- [ ] Edit a record, then delete it. The status and totals follow.
- [ ] Try zero attempts or a date in the future. A message explains the problem and nothing is saved.
- [ ] The dashboard totals match the boss list.
- [ ] Set another character active. It has its own progress.

**Readiness** 📱
- [ ] Rate a low-level character against a late boss. Expect Underprepared with a reason for each part.
- [ ] Raise the level, Vigor and weapon upgrade, then rate again. The score rises.
- [ ] The earlier rating is still under Past ratings, unchanged.
- [ ] Remove the weapon and rate again. RuneMind says what is missing or leaves that part out.

**Recommendations** 📱
- [ ] Open a build and choose Get recommendations. The level plan gives a reason for each step.
- [ ] Every suggested weapon has requirements the character meets.
- [ ] Choose a boss that is immune to your weapon's status effect. The weapon advice changes.
- [ ] Give the build heavy armor. The advice shows lighter pieces.
- [ ] Open a suggestion in the catalog and equip it. The build changes only after you press Equip.

**Privacy**
- [ ] Copy a build address, sign in as a second account and open it. A 404 page appears.
- [ ] Stop the website and start it again. Accounts and records are still there.
