WORKFLOW  /  01

# New Project — Let's All Go to the Lobby

[Back to the User Manual](CinterForge%20Terminal%20User%20Manual.md) | [Story Project Format](CinterForge%20Story%20Project%20Format.md)

Create a miniature story on a three-by-three wooden platform in an empty flat grass world. The five one-point achievements are the Lobby, Workstation, Popcorn Vendor, Gold Coin and Popcorn. You start with the spendable coin and its permanent achievement; collect the other four to win the sixth, zero-point Story Card. The reference text game uses explicit discovery, examination and conversation commands. The Minecraft target uses physical discovery and interaction.

## Create the project

In CinterForge Code, choose **Story → New Project…** and enter `Lets All Go to the Lobby`. Alternatively, enter `story new "Lets All Go to the Lobby"` in Terminal. The project opens in Code. Use a different name if the tutorial already exists; New Project never overwrites an existing project.

## What the project contains

| Author-owned inputs | Build-owned outputs |
| --- | --- |
| `Source/<story name>.inform/Source/story.ni` — logical world and behavior | `Source/Intermediates/` — resolved semantics and validation evidence |
| `Data/people.json`, `places.json`, `things.json`, `world.json` | `Game/` — standalone interactive fiction |
| `Data/map.json`, `layout.json`, `walkthrough.json`, `validation.json` | `Site/` — generated website and embedded Game |
| `Data/Dialogue/`, `WebsiteTheme/`, `GameTheme/`, `Sounds/` | Managed world and pack candidates when prepared |

New Project supplies the authored inputs, including example illustrations, character dialogue, styles and soundtrack. Build regenerates the output folders; do not edit them as source. Keep your personal edits in Data and the authored Inform source. Open the `.inform` bundle directly in the standard Inform desktop editor; CinterForge Code edits the same file. Desktop Inform build and index products are generated, not additional authored sources.

WORKFLOW  /  02

# Inspect people, places and things

Open `Source/<story name>.inform/Source/story.ni` and read Volumes 1–4. Each entity has a stable key independent of its displayed name. The Inform source determines initial location, ownership and behavior; the corresponding Data records supply descriptive information and artwork.

| Entity | Stable key | Initial state |
| --- | --- | --- |
| Lobby | `lobby` | Logical starting place; discover its platform |
| Workstation | `workstation` | Discover the vendor’s workstation |
| Popcorn Vendor | `popcorn-vendor` | In Lobby, carrying popcorn |
| Gold Coin | `gold-coin` | Carried by player |
| Popcorn | `popcorn` | Carried by vendor; price one gold coin |

Choose **CinterForge: Preview File** on `story.ni`. Inspect People, Places, Things, Actions, Rules, Scenes, Scoring, Walkthrough and World. Select a declaration or linked record to navigate to its source or JSON. Missing physical bindings and placeholder artwork are valid authoring states. A live outline is provisional; a fresh Build reconciles the source with compiler indexes. Neither requires inspecting compiled game bytes.

## Talk to the vendor

Open `Data/Dialogue/Characters/popcorn-vendor.rive` and use the RiveScript preview to try `how much is popcorn`. The vendor replies `One gold coin.` Shared conversation rules live in `Data/Dialogue/shared.rive`; character-specific additions and authored knowledge live in the Dialogue folder. Edit these files without rebuilding Server. The shared conversation runtime receives structured world context and session state when available. Authored dialogue controls what each character knows and says.

The Inform `talk to vendor` command is a separate, authored gameplay action; a website Talk conversation is not itself the gold-coin transaction.

WORKFLOW  /  03

# Inspect behavior and the winning goal

The source defines a discovery action, talking action, separate giving rule, per-entity credit flags, and the five-point winning condition. Look at Volumes 5–8:

```inform7
Volume 5 - Actions

Discovering is an action applying to nothing.
Understand "discover lobby" as discovering.
Carry out discovering:
	say "You discover the Lobby.".

Talking is an action applying to one visible thing.
Understand "talk to [someone]" as talking.
Carry out talking the vendor:
	say "Fresh popcorn! Just one gold coin!".

Volume 6 - Rules

When play begins:
	now the gold coin is credited;
	increase the score by 1.

After discovering:
	if the Lobby is uncredited:
		now the Lobby is credited;
		increase the score by 1;
	continue the action.

After examining the workstation:
	if the workstation is uncredited:
		now the workstation is credited;
		increase the score by 1;
	continue the action.

After talking the vendor:
	if the vendor is uncredited:
		now the vendor is credited;
		increase the score by 1;
	continue the action.

Instead of giving the gold coin to the vendor:
	if the vendor carries the popcorn:
		now the vendor carries the gold coin;
		now the player carries the popcorn;
		say "The vendor takes your coin and hands you a box of popcorn.";
	otherwise:
		say "The vendor has no more popcorn.".

Every turn:
	if the player carries the popcorn and the popcorn is uncredited:
		now the popcorn is credited;
		increase the score by 1;
	if the score is the maximum score:
		end the story finally saying "You win!".

Volume 7 - Scenes

Intermission is a scene.
Intermission begins when play begins.
Intermission ends when the score is the maximum score.

Volume 8 - Tests

Test lobby with "discover lobby / examine workstation / talk to vendor / give coin to vendor".
```

The starting Gold Coin is already credited. Discovery, examination and talking each credit their corresponding entity once. Giving the coin transfers ownership only; an independent possession rule credits Popcorn. The score remains after spending or moving an item. Win at 5/5. The physical Story Card, Binder and personal Collection Box are the intended Minecraft manifestation; do not confuse native reference-profile success with installed Minecraft acceptance.

WORKFLOW  /  04

# Build and play the game

Save all authored edits. Choose **Story → Build**, or use `story build`, and inspect the compiler output. Build produces `Source/Intermediates/`, `Game/` and `Site/`. Open the standalone game with **Build and Play** or preview `Game/index.html`. The Glulx reference executes in Glulxe, independently of the native CinterForge engine.

Expected reference walkthrough (illustrative, not a compiler test receipt):

```text
Initial score: 1/5
> discover lobby
You discover the Lobby.
> examine workstation
The vendor's popcorn concession stand.
> talk to vendor
Fresh popcorn! Just one gold coin!
> give coin to vendor
The vendor takes your coin and hands you a box of popcorn.
You win!
```

The final score is 5/5. The vendor has the coin; the player has popcorn. The Gold Coin achievement stays credited. Repeat discovery, examination or conversation without duplicating points; buying popcorn alone is not sufficient to win if other achievements remain missing.

## Verify the authored walkthrough

`Data/walkthrough.json` contains these four commands:

```json
[
  "discover lobby",
  "examine workstation",
  "talk to vendor",
  "give coin to vendor"
]
```

`Data/validation.json` specifies the expected result:

```json
{
  "schema": "cinterforge.if.authored-solution.v1",
  "source": "Data/walkthrough.json",
  "expected_commands": 4,
  "expected_score": 5,
  "random_seed": 1,
  "completion_markers": [
    "You win!"
  ]
}
```

Build checks the authored validation configuration; the Server Test workflow replays the walkthrough against the compiled reference and records evidence under `Source/Intermediates/Validation/`. Check the observed score, completion marker and command responses. Independently verify native coverage and behavior before treating this story as playable in Minecraft.

WORKFLOW  /  05

# Explore the generated Site

Open `Site/index.html` using the Website/HTML preview. Select **Play Game** to play the same standalone Game inside the website. Use the home page's world music player to play or pause the supplied *Let's All Go to the Lobby* MP3; it does not autoplay. Atlas uses the same world soundtrack binding.

Explore People, Places and Things. Open the vendor profile and select **Talk**. Ask `who are you`, `how much is popcorn`, `where is the popcorn` or `how do i win`. Local Talk uses the shared Server runtime through Terminal; a static website needs a configured conversation service for interactive Talk. Live score and player state are available only when a game session is attached. Start or reset a separate Game session to repeat the winning walkthrough.

Check all five entity profiles and the completion reward Card on Home. They reuse the Terminal Card frame slots and the four temporary colored frames. These Site previews show the collectible designs, not a logged-in player’s actual inventory. Map shows one logical room and the physical anchors. The physical resource packs remain a separate binding requirement.

To publish the built website, choose **Story → Publish → Beta** (or Internal / Release) (`story publish beta` (or `internal` / `release`)) after verifying the game and Site. The complete generated Site, including its embedded Game and soundtrack, replaces the public Site at the channel’s Site URL (`interactive-fiction/sites/beta/<STORY-id>/index.html` for Beta). Open the reported URL. No authored inputs or separate Game are uploaded; hosted Talk requires a connected conversation service.

## Customize the site and audio

Edit `Data/website.json` to change the title, home text, category labels, logo, icon and soundtrack reference. The starter uses `WebsiteTheme/media/logo.svg` for logo and icon, and `Sounds/Atlas.mp3` for audio (paths relative to Data). Replace the example media or edit `Data/WebsiteTheme/style.css`; `Data/GameTheme/TerminalPlay.css` customizes the game. Build to regenerate the Site and its social preview. Generated HTML, CSS, JavaScript and JSON are intended to be readable, but edit the authored inputs instead.

WORKFLOW  /  06

# Position the world and bind assets

The starter has one logical map node in `Data/map.json`. Its `Data/layout.json` specifies a three-by-three oak plank fill above finished grass grade, one workstation, one native villager, an oak sign reading Lobby and a Collection Box. `world.json` specifies the intended flat, creative, always-day, clear, peaceful and no-natural-spawn settings. The world creation and pack installation must consume these settings; authored data alone does not configure a running server. Logical map positions are not construction instructions.

Open the Layout Viewer to inspect the world plan and isolated selected-object elevation. Use stable IDs to connect physical placements to the logical story. Do not move physical coordinates into Inform or infer identities from compiled object numbers.

| Story identity | Java representation to bind | Bedrock representation to bind |
| --- | --- | --- |
| `popcorn-vendor` | Native villager | Native villager; equivalent named merchant |
| `gold-coin`, `popcorn` | Item or collectable representation | Corresponding item/collectable binding |
| `lobby` | Native oak plank fill | Native converted blocks |
| `workstation` | Existing Workstation representation | Equivalent Workstation |
| Native blocks | Java block states | Existing block conversion |

Reuse the vendor portrait in website profiles, Talk, Minecraft conversation/trading and Companion. The supplied SVGs are replaceable website illustrations, not verified Minecraft models. Use the inspector to distinguish missing, placeholder and unverified bindings from matched assets. Missing physical assets need not prevent the traditional text game from building or playing.

WORKFLOW  /  07

# Test the physical world in Java

When physical bindings and personal collection access are ready, prepare the story and assets using the established Server and CraftMaster lifecycle. Construct the flat world explicitly in Java. The player starts outside the platform with the coin and its credited achievement. The Story Binder belongs to that player, not to the placed box. The native engine must enforce authored ownership, achievements and scoring rather than duplicate them in construction functions.

| Physical action | Required result |
| --- | --- |
| Enter Lobby platform | Lobby Card +1 once |
| Discover Workstation | Workstation Card +1 once |
| Meet vendor | Vendor Card +1 once |
| Buy popcorn for one coin | Popcorn possession credits its Card +1 once; spent Coin Card remains |
| Reach 5/5 | Award Story Card to the same personal Binder, no extra point |
| Open same Collection Box as another player | Different player-owned contents; never a shared shulker inventory |
| Repeat or reload | No duplicated reward or score |

Compare native outcomes against the Glulxe reference and test rejection paths, save/reload and session isolation. Successful text gameplay alone does not establish native parity or physical asset readiness.

WORKFLOW  /  08

# Deploy to Bedrock and publish

Convert the accepted Java world using the existing workflow, bind the Bedrock assets and repeat the winning and rejection tests. Verify dialogue, orientation, inventory, scoring, persistence and Atlas music. Publish accepted world and Site artifacts using the configured Services and verify that the published Game, music, navigation and configured Talk service work.

The result is one authored story with a portable text game, interactive website and, once physical bindings and native behavior are accepted, a Minecraft world. Use the same workflow for larger stories such as Dracula and CraftMaster University.


## Shared SDK and REST reference

Open the installed read-only `RuntimeSDK/README.md` reference in Code for the shared SDK manual and REST examples. Edit Story callbacks in `Source/JavaScript/`, not the managed SDK copy. The current construction-triggered initial grant, native object UIs, and Python extension loading remain acceptance items; the existing reference game is not yet updated to that contract.
