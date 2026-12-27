# Screen references

These images record design intent. The file history determines when each reference was added. This index makes no claim about design timing or owner acceptance.

| Reference | Related issues | Purpose |
|---|---|---|
| [Login](01_RuneMind_Crimson_Erdtree_Login.png) | #3, #11, #19 | Sign-in and remembered sessions |
| [Registration](register-design.png) | #3, #9 | Account creation |
| [Dashboard](03_RuneMind_Crimson_Dashboard.png) | #13 | Main navigation |
| [Characters](04_RuneMind_Crimson_Characters.png) | #4, #14, #21 | Roster and selection |
| [Overview](05_RuneMind_UI_Overview.png) | #13, #15 | Navigation and creation |
| [Build](06_RuneMind_Crimson_Samurai_Build.png) | #26, #27 | Saved builds |
| [Equipment](07_RuneMind_Equipment_Builds.png) | #30, #31 | Equipment slots and catalog |
| [Boss list](08_RuneMind_Boss_List.png) | #56, #57 | Progress for each boss and totals |
| [Boss detail](09_RuneMind_Boss_Detail.png) | #56, #58 | Fight records, readiness and boss facts |
| [Boss detail on mobile](10_RuneMind_Boss_Detail_Mobile.png) | #56, #58 | The same page on a phone |
| [Build recommendations](11_RuneMind_Build_Recommendations.png) | #61, #62 | Level plan and equipment changes |
| [Home](12_RuneMind_Crimson_Home.jpg) | #77, #79 | Active character, builds, quick actions and boss progress |
| [Character roster](13_RuneMind_Crimson_Character_Roster.jpg) | #80 | Portrait cards, attributes and equipment summary |
| [Equipment](14_RuneMind_Crimson_Equipment.jpg) | #81 | One row for each saved build |
| [Build page](15_RuneMind_Crimson_Build_Page.jpg) | #82 | Slots, build analysis and actions |
| [Item Database](16_RuneMind_Crimson_Item_Database.jpg) | #83 | Shorter item cards |
| [Bosses](17_RuneMind_Crimson_Bosses.jpg) | #84 | Compact boss rows and the boss page |
| [Sign in](18_RuneMind_Crimson_Sign_In.jpg) | #78 | Centred panel over the full scene |
| [Missing page](19_RuneMind_Crimson_Missing_Page.jpg) | #85 | Shown for a wrong or private address |
| [About](20_RuneMind_Crimson_About.jpg) | #22 | What RuneMind is, in the owner's approved tone |
| [Build insight](21_RuneMind_Build_Insight.jpg) | #89, #90, #91 | Strong and Weak Against, playstyle and grades |
| [Guides](22_RuneMind_Guides.jpg) | #92 | How the rules work |
| [Notices](23_RuneMind_Notices.jpg) | #93 | Open problems behind the bell |
| [Loading](24_RuneMind_Loading.jpg) | #110 | Spinner on the pressed button and a line at the top |
| [Gameplay Analysis tile](25_RuneMind_Home_Gameplay_Tile.jpg) | #13 | Placeholder tile for a planned feature |
| [Add build card](26_RuneMind_Add_Build_Card.jpg) | #26 | Faded "+" card below the saved builds |
| [Save error](27_RuneMind_Save_Error.jpg) | #17 | Shown when the database fails |
| [Self-reported records](28_RuneMind_Self_Reported_Records.jpg) | #130 | Label and data notice for fight records |
| [Readiness history on Home](29_RuneMind_Home_Readiness_History.jpg) | #135 | Latest ratings of the active character |
| [Combat simulator](30_RuneMind_Combat_Simulator.jpg) | #131, #134 | Attack at the saved upgrade level, plain wording and advanced settings |
| [Build advice wording](31_RuneMind_Build_Advice_Wording.jpg) | #137 | Plain notes and one section on how it is calculated |
| [My Profile](32_RuneMind_My_Profile.jpg) | #144 | Plain words for an older account |
| [Item details on hover](33_RuneMind_Item_Details_Hover.jpg) | #146 | Underline for the mouse and the Tab key |
| [Spell power](34_RuneMind_Spell_Power.jpg) | #148 | Staffs and seals compared by spell power |
| [Verified email](35_RuneMind_Verified_Email.jpg) | #150 | Icon next to the email on My Profile and in Account Settings |
| [Sign out of all devices](36_RuneMind_Sign_Out_Everywhere.jpg) | #152 | Panel at the end of Account Settings |
| [Change email](37_RuneMind_Change_Email.jpg) | #154 | New address, current password and the code sent to it |
| [Levels for spell builds](38_RuneMind_Caster_Levels.jpg) | #155 | Level plan and guide for staffs and seals |

Designs 08 to 19, 21 to 23 and all from 25 on were drawn before their screens were coded. Images 12 to 19 were then replaced with pictures of the finished pages, and images 20 and 24 show the finished About page and loading state. Their names and numbers are examples, not game data. Designs 12 to 15 and 18 follow references 01 to 07 and leave out ratings and guides, which designs 21 to 23 add, and spells. Each one shows the desktop and phone layout.

Earlier references include [login](login-design.png), [dashboard](dashboard-design.png) and [attributes](character-design.png). AI tools assisted design. The current application persists records in PostgreSQL.

## Design or picture of the finished page

| Images | What they show |
|---|---|
| 01 to 11, `register-design.png`, `login-design.png`, `dashboard-design.png`, `character-design.png` | Designs. The finished pages look different, see below. |
| 12 to 20, 24 | Finished pages. They replaced the first design under the same number. The earlier versions of 12 to 19 are in the Git history. |
| 21 to 23, 25 to 38 | Designs, drawn before the change was coded |

What the Git history shows about the timing:

- The four older designs were added on 15 November 2026, before the first sign-in, registration and character pages.
- Images 01 and 03 to 07 were added on 15 December 2026 (`2a1eb30`), after the first version of most pages they show (`5fc4504`). They are late evidence.
- The simulator page is from 20 December 2026. Its design (30) is from 23 December and shows the later rework.

## Screens without their own design

No separate design is recorded for these screens. They were built in the style of the design in the third column.

| Screen | Issue | Style taken from | Designed later |
|---|---|---|---|
| Verify email | #10 | Sign in (01) | |
| Forgot password and new password | #20 | Sign in (01) | |
| Create and edit character | #15, #24 | Small picture in the overview (05), attributes (`character-design.png`) | |
| Requirements and load on the build page | #32 | Build (06) | Build page (15) |
| Compare a build with a boss, combat simulator | #34 | Build (06) | Combat simulator (30), advice wording (31) |
| My Activity | #36 | Characters (04) | |
| My Profile and Account Settings | #37 | Characters (04) | 32, 35, 36 and 37 |
| Admin Dashboard | #38 | Characters (04) | |

Signing out (#12) and deleting a character (#25) are buttons on other screens, so they have no screen of their own.

## Designs compared with the finished pages

Checked on 27 December 2026 with the pictures that the browser tests take at commit `41f33d2`. The comparison of designs 01 to 07 is in
[UI reconstruction](../ui-reconstruction.md).

| Design | Same in the finished page | Different in the finished page |
|---|---|---|
| Boss list (08) | Totals, search, status filter, one row for each boss | Crimson style of 17, totals in one frame, a picture for each boss |
| Boss page (09, 10) | Score with a reason for every part, fight form, records, boss facts | Boss facts moved under the rating. "Edit" and "Delete" open from one line. A notice says that records are self-reported |
| Recommendations (11) | Boss and level choice, level plan, current and proposed item side by side | More facts for each item, attack power, a link to the simulator, and a section on how it is calculated |
| Build insight (21) | Strengths, Strong and Weak Against, grades from the same four parts | Spread over the build cards and the build page |
| Gameplay tile and add build card (25, 26) | As designed | No visible difference |
| Self-reported records and readiness history (28, 29) | As designed | No visible difference |
| Combat simulator (30) | Setup on the left, results side by side, chart below | No visible difference in the layout |
| Profile and settings (32, 35, 36, 37) | As designed | One image shows a single change, the finished page has all of them |

Guides, notices, the save error page, the item underline and the spell advice (22, 23, 27, 33, 34, 38) are not in the test pictures. They were
checked with their own issues.
