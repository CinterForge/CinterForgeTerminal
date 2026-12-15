# 02 - Tutorial

[Back to the User Manual](01%20-%20User%20Manual.md) | [Story Projects](03%20-%20Story%20Projects.md)

The supplied **Let's All Go to the Lobby** Story is the small, complete example used throughout this guide. Start outside a flat-world theater lobby with two spendable Gold Coins and the Gold Coin achievement already credited in the reference session. Enter the Lobby, discover the Arcade, meet Cinter, and purchase Popcorn and a Graphic Novel for one coin each. Six one-point achievements complete the Story. The completion Card has no additional point; full Binder/Collection behavior and the novel reader are later milestones.

Use the migrated Lobby bundled with CraftMaster as the reference input. An older New Project starter may still use the previous format; do not overwrite your authored Lobby.

![Lobby emblem](Images/lobby-logo.svg)

*Figure 02.01 — Lobby emblem. The supplied Story logo. Actual authored asset, not a screenshot.*



## Create the project


![Screenshot placeholder: Open the Lobby in Code](Images/02-open.png)

*Figure 02.02 — Open the Lobby in Code. Capture the project selection and semantic workspace. Screenshot pending.*


Open the shipped Lobby using **Story → Open**. To create a separate project, choose **Story → New Project…** and enter `Lets All Go to the Lobby`. Alternatively, enter `story new "Lets All Go to the Lobby"` in Terminal. The project opens in Code. Use a different name if the tutorial already exists; New Project never overwrites an existing project.

## What the project contains


![Screenshot placeholder: Explore authored inputs](Images/02-tree.png)

*Figure 02.03 — Explore authored inputs. Show Source, portable entity folders, Game and Site. Screenshot pending.*


| Authored inputs | Generated outputs |
|---|---|
| `Source/Code/<story>.inform/Source/story.ni` | `Intermediates/` semantic and validation evidence |
| `Source/Story/people.json`, `places.json`, `things.json`, `world.json` | `Game/` standalone reference |
| `Source/Story/layout.json`, `walkthrough.json`, `validation.json`, `website.json` | `Site/` generated Website |
| `Source/Media/People/`, `Places/`, `Things/`, dialogue, themes, sounds and native packs | Managed native world and pack candidates |

Edit authored files in the Source editor or expand the entity resources. Existing Stories with legacy Data catalogs remain supported. Build regenerates Game, Site and Intermediates; never use them as the authoring source. Open the Inform bundle in Inform or edit the same `story.ni` in Code.

## Inspect people, places and things


![Screenshot placeholder: Entity profiles and Inform inspector](Images/02-inspect.png)

*Figure 02.04 — Entity profiles and Inform inspector. Show a stable-ID link and the underlying source tab. Screenshot pending.*


Open `Source/Code/<story name>.inform/Source/story.ni` and read Volumes 1–4. Each entity has a stable key independent of its displayed name. The Inform source determines initial location, ownership and behavior; the corresponding Data records supply descriptive information and artwork.

| Achievement | Stable key | Award |
|---|---|---|
| Gold Coin | `gold-coin` | 1 at reference start |
| Lobby | `lobby` | +1 on first entry |
| Arcade | `workstation` | +1 on examination |
| Cinter | `cinter` | +1 on conversation |
| Popcorn | `popcorn` | +1 on purchase/possession |
| Graphic Novel | `graphic-novel` | +1 on purchase/possession |

Select People, Places and Things in the semantic workspace to view the Website galleries and profiles. Story opens the nine-tab Inform inspector; the Source tab opens the actual file. Stable keys tie logical entities to their authored records and physical bindings. Missing assets are explicit; live inspection is provisional until Build.

![Cinter](Images/cinter-portrait.svg)

*Figure 02.05 — Cinter. The Lobby character illustration used in Website presentation. Actual authored asset, not a screenshot.*



## Talk to the vendor


![Screenshot placeholder: Conversation preview](Images/02-talk.png)

*Figure 02.06 — Conversation preview. Capture a real RiveScript exchange. Screenshot pending.*


Open `Source/Media/People/cinter/` — open its dialogue resource and use the RiveScript preview to try `how much is popcorn`. The vendor replies `One gold coin.` Shared conversation rules live in `Source/Code/Dialogue/shared.rive`; character-specific additions and authored knowledge live in the Dialogue folder. Edit these files without rebuilding Server. The shared conversation runtime receives structured world context and session state when available. Authored dialogue controls what each character knows and says.

The Inform `talk to Cinter` command is a separate, authored gameplay action; a website Talk conversation is not itself the gold-coin transaction.

## Inspect behavior and the winning goal

The real source defines entry, examination, talking, purchasing and independent possession scoring. Inspect Volumes 5–8 in Story or open the complete current example in [03 – Story Projects](03%20-%20Story%20Projects.md).

```inform7
When play begins:
	now the gold coin is credited;
	increase the score by 1.

After going to the Lobby:
	if the Lobby is uncredited:
		now the Lobby is credited;
		increase the score by 1;
	continue the action.
```

Spending coins never revokes the permanent Gold Coin credit. Each entity can be credited only once; both purchases are required for 6/6. The physical native session uses the same authored gameplay meaning. Do not mistake reference success for acceptance of the new entity migration.

## Build and play the game


![Screenshot placeholder: The complete text-game session](Images/02-play.png)

*Figure 02.07 — The complete text-game session. Capture the five commands and final score 6/6. Screenshot pending.*


Save all authored edits. Choose **Story → Build**, or use `story build`, and inspect the compiler output. Build produces `Intermediates/`, `Game/` and `Site/`. Open the standalone game with **Build and Play** or preview `Game/index.html`. The Glulx reference executes in Glulxe, independently of the native CinterForge engine.

Expected sequence (illustrative scoring, not a new test receipt):

| Step | Command | Score |
|---|---|---:|
| Start | — | 1/6 |
| 1 | `enter lobby` | 2/6 |
| 2 | `examine workstation` | 3/6 |
| 3 | `talk to Cinter` | 4/6 |
| 4 | `buy popcorn` | 5/6 |
| 5 | `buy graphic novel` | 6/6 |

The two purchases consume the two coins. The score stays credited. The winning text is `You win!`.

## Verify the authored walkthrough


![Screenshot placeholder: Walkthrough and Validation on Layout](Images/02-path.png)

*Figure 02.08 — Walkthrough and Validation on Layout. Show numbered action anchors and outcome details. Screenshot pending.*


`Source/Story/walkthrough.json` contains five authored commands:

```json
[
  "enter lobby",
  "examine workstation",
  "talk to Cinter",
  "buy popcorn",
  "buy graphic novel"
]
```

`Source/Story/validation.json` references that sequence and its expectations:

```json
{
  "schema": "cinterforge.if.authored-solution.v1",
  "source": "Source/Story/walkthrough.json",
  "expected_commands": 5,
  "expected_score": 6,
  "random_seed": 1,
  "completion_markers": [
    "You win!"
  ]
}
```

Select Walkthrough or Validation for numbered Layout overlays. The path resolves entity positions using the same Story command resolver and the authored Layout; no live world or Atlas map is required. It is an interaction sequence, not block-by-block routing. Build produces validation evidence; Test executes acceptance checks.

## Explore the generated Site


![Screenshot placeholder: Website Home and navigation](Images/02-website.png)

*Figure 02.09 — Website Home and navigation. Show currency, people, places and things. Screenshot pending.*


Open `Site/index.html` using the Website/HTML preview. Select **Play Game** to play the same standalone Game inside the website. Use the home page's world music player to play or pause the supplied *Let's All Go to the Lobby* MP3; it does not autoplay. Atlas uses the same world soundtrack binding.

Explore People, Places and Things. Open the vendor profile and select **Talk**. Ask `who are you`, `how much is popcorn`, `where is the popcorn` or `how do i win`. Local Talk uses the shared Server runtime through Terminal; a static website needs a configured conversation service for interactive Talk. Live score and player state are available only when a game session is attached. Start or reset a separate Game session to repeat the winning walkthrough.

Explore all entity profiles and the completion reward design on Home. They reuse the Terminal Card frame slots and the four temporary colored frames. These Site previews show the collectible designs, not a logged-in player’s actual inventory. Map represents the authored logical rooms and the physical anchors. The physical resource packs remain a separate binding requirement.

To publish the built website, choose **Story → Publish → Beta** (or Internal / Release) (`story publish beta` (or `internal` / `release`)) after verifying the game and Site. The complete generated Site, including its embedded Game and soundtrack, replaces the public Site at the channel’s Site URL (`interactive-fiction/sites/beta/<STORY-id>/index.html` for Beta). Open the reported URL. No authored inputs or separate Game are uploaded; hosted Talk requires a connected conversation service.

## Customize the site and audio

Edit `Source/Story/website.json` to change the title, home text, category labels, logo, icon and soundtrack reference. The starter uses `WebsiteTheme/media/logo.svg` for logo and icon, and `Sounds/Atlas.mp3` for audio (paths relative to Source). Replace the example media or edit `Source/UI/WebsiteTheme/style.css`; `Source/UI/GameTheme/TerminalPlay.css` customizes the game. Build to regenerate the Site and its social preview. Generated HTML, CSS, JavaScript and JSON are intended to be readable, but edit the authored inputs instead.

## Position the world and bind assets


![Screenshot placeholder: Physical Layout](Images/02-layout.png)

*Figure 02.10 — Physical Layout. Capture top view, selection and elevation. Screenshot pending.*


Open Layout to inspect the actual authored flatland construction: the platform, back wall, Arcade, Map, Cinter and other placed entities. The project has Outside and Lobby logical rooms. The plan and selected-object elevation are driven by `Source/Story/layout.json`; construction anchors remain separate from Inform semantics.

| Story identity | Native representation |
|---|---|
| `cinter` | Named merchant, Talk and Trade |
| `gold-coin`, `popcorn` | Entity-local Java and Bedrock item assets |
| `lobby` | Authored blocks and room volume |
| `workstation` | Arcade |
| `graphic-novel` | PDF-backed item; purchase works, reader deferred |

Inspect physical bindings before deployment. Asset placeholders are not verified Minecraft models.

## Test the physical world in Java


![Screenshot placeholder: Java Lobby gameplay](Images/02-java.png)

*Figure 02.11 — Java Lobby gameplay. Capture live Lobby entry, Cinter and scoreboard. Screenshot pending.*


Construct the Lobby in the bound Java world using the existing CraftMaster workflow. Use the native player's session, not a separate game state.

| Physical action | Expected score |
|---|---:|
| Fresh session / initial coin grant | 1 |
| Step onto Lobby platform | 2 |
| Interact with Arcade | 3 |
| Meet Cinter | 4 |
| Buy Popcorn | 5 |
| Buy Graphic Novel | 6 |

Compare native outcomes against the reference and verify rejected or repeated actions do not duplicate rewards. The prior Lobby gameplay was accepted on Java and Bedrock; repeat this on the migrated project before claiming acceptance. Reader, Card, Binder and Collection Box functionality is not part of this milestone.

## Deploy to Bedrock and publish


![Screenshot placeholder: Bedrock Lobby gameplay](Images/02-bedrock.png)

*Figure 02.12 — Bedrock Lobby gameplay. Capture the same winning sequence on Bedrock. Screenshot pending.*


Convert the accepted Java world using the existing workflow, bind the Bedrock assets and repeat the winning and rejection tests. Verify dialogue, orientation, inventory, scoring, persistence and Atlas music. Publish accepted world and Site artifacts using the configured Services and verify that the published Game, music, navigation and configured Talk service work.

The result is one authored story with a portable text game, interactive website and, once physical bindings and native behavior are accepted, a Minecraft world. Use the same workflow for larger stories such as Dracula and CraftMaster University.


## Shared SDK and REST reference

Open the installed read-only `RuntimeSDK/README.md` reference in Code for the shared SDK manual and REST examples. Edit Story callbacks in `Source/Code/JavaScript/`, not the managed SDK copy. The latest migration requires installed Code and live native regression acceptance; follow the current SDK documentation for native bindings.
