# 03 - Story Projects

**Plan checkpoint: December 16, 2026 (Drop 83 delivered; Drop 84 unfinished).** The target contracts below supersede conflicting older design text. They are not release certification. Current native evidence: Terminal compiled on macOS; Stories published; Plugins built, staged and tested before R2 publication failed; Assets sync conflict, UCReg separation, end-to-end Plugins publication and installed Terminal launch remain open. Do not publish or expose unfinished features as available.

### Current project authority

Editable Projects live in the native CinterForge root, or explicit `CINTERFORGE_PROJECTS_ROOT`. The personal Card belongs beside Projects. No installed app writes to Builds. Private Stories sync follows newest-file-wins after Drop 84 acceptance; existing Drop 83 conflicts still require resolution.

[Back to the User Manual](01%20-%20User%20Manual.md)

**Illustrated guide and format reference | Companion to 02 – Tutorial**

A CinterForge Story Project is the complete authored definition of an interactive world. Inform 7 supplies the logical world and executable game behavior. Editable JSON overlays supply physical geometry, spatial positions, catalogs, asset bindings and presentation. The project builds into a traditional interactive-fiction game, a native CinterForge game, a companion website and a physical Minecraft world.

This document defines the Story format and validation contract. CraftMaster University supplies the detailed physical-layout examples; Let’s All Go to the Lobby, the movie-theater starter in the companion authoring guide, supplies the small gameplay examples. Dracula follows the same semantic contract with its own content and presentation.

## 1. Project directory and ownership



| Story Explorer | Visualizer | Source |
|---|---|---|
| Story | Inform inspector | `story.ni` |
| World | Website Home | `world.json` |
| Layout | Existing spatial visualizer | `layout.json` |
| People / Places / Things | Website galleries and entity pages | Catalog and entity resources |
| Walkthrough / Validation | Layout path overlays | Authored JSON |
| Website | `Site/` file browser | Actual Site files; edit authored inputs to regenerate |

World never switches to Atlas on binding; View Atlas is separate. The migration is implemented; installed acceptance is pending.

![Screenshot placeholder: Story workspace and source files](Images/03-workspace.png)

*Figure 03.01 — Story workspace and source files. Show all semantic nodes, entity folders and the conventional file explorer. Screenshot pending.*


The shipped migrated Lobby contains 12 catalog entities and six scoring achievements. New Stories can use the portable format; legacy inline catalogs remain readable.

```text
STORY-Lets-All-Go-to-the-Lobby/
    Source/
        Code/
            Lets All Go to the Lobby.inform/Source/story.ni
            JavaScript/Lobby.js
            JavaScript/LobbyHUD.js
            Dialogue/
        Media/
            People/cinter/entity.json
            Places/lobby/entity.json
            Things/gold-coin/entity.json
            Things/gold-coin/Java/
            Things/gold-coin/Bedrock/
            Things/graphic-novel/entity.json
            Things/graphic-novel/Lets-All-Go-to-the-Lobby.pdf
            Images/, Animations/, PDFs/, Sounds/, Videos/
        Minecraft/
            Java Data/, Java Resources/
            Bedrock Data/, Bedrock Resources/
        Story/
            world.json, people.json, places.json, things.json
            layout.json, walkthrough.json, validation.json, website.json
        UI/
            Dialogs/, WebsiteTheme/, GameTheme/
    Intermediates/         (generated)
    Game/                  (generated)
    Site/                  (generated)
```

Authored files in `Source/` are inputs. The `Source/Story/` directory identifies the organized format; flat `Source/` and legacy `Data/` catalogs remain readable, but mixed flat and organized catalogs are rejected. Keep `world.source` and `validation.source` relative to the project; catalog asset paths relative to `Source/`; and entity-local media paths relative to `entity.json`. Native pack outputs retain their existing runtime names. A clean input-only Story omits generated outputs. The Inform bundle retains its settings and UUID. Desktop Inform Build and Index products are not authored inputs. The future `Cards/` output and general media conversion are not implemented by this migration.

The tree specifies the generic output and theme organization. Project-specific asset folder names are resolved through project configuration; the format does not require authors to duplicate existing packs or artwork. The generated semantic products have a common contract regardless of the input project's catalog filenames. The complete native Minecraft world and distribution bundles are built under the managed Builds roots, not in the repository.

| **File or directory** | **Authority and purpose** |
| --- | --- |
| `Source/Code/<story name>.inform/Source/story.ni` (legacy loose source is also supported) | Authoritative logical entities, state, behavior, scoring, scenes and ending conditions. |
| `Source/Story/validation.json` | Authored expectations for solution validation. |
| `Source/Story/world.json` | Project identity, source, coordinate convention and world configuration. Logical score/start metadata must agree with Inform. |
| `Source/Story/places.json`, `people.json`, `things.json` | Editable descriptive catalogs, asset metadata and stable references; shared logical facts must reconcile with Inform. External-only content is allowed. |
| `Source/Story/map.json` | Editable logical-map coordinates and group offsets. |
| `Source/Story/layout.json` | Authoritative Minecraft placement, construction order, fills and grids. |
| `Source/Story/walkthrough.json` | Authored command sequence for verification. |
| `Source/Story/website.json`, `Source/UI/WebsiteTheme/` | Site configuration, templates, artwork, media and portfolio. |
| `Source/Code/Dialogue/`, `Source/Media/Sounds/Welcome.mp3` | Authored shared and individual RiveScript, knowledge data and world soundtrack. |
| `Source/Minecraft/Java Data/`, `Java Resources/`, `Bedrock Data/`, `Bedrock Resources/` | Authored Java functions, resource definitions and Bedrock representations. |
| `Intermediates/`, `Game/`, `Site/` | Generated semantic data, executable game, standalone IF, website and validation outputs. Never edit as authoring sources. |

The normal authoring root is `~/Library/Application Support/CinterForge/Projects/`. Shared assets are under `~/Source/Builds/Assets/`. Generated caches and shared assets stay outside source repositories. `CINTER_WORLD_PROJECT` selects a project explicitly; automatic discovery is permitted when there is a single eligible project. `CINTER_CRAFTU_PROJECT` is an accepted selection alias and `CINTER_CRAFTU_MODELS` overrides the Mosaicary root. Projects use the native CinterForge application-data root on all platforms, or an explicitly configured Projects collection. Shared generated tooling stays in Builds.

## 2. Common conventions and semantic authority

Use UTF-8 JSON, double quotes, no comments and no trailing commas. Keep records compact: one placement per line where practical. IDs in descriptive records are unique within their collection and match `[a-z0-9][a-z0-9_-]*`. Use stable IDs, not display names, for references. The descriptive files are arrays; layout collections are objects keyed by those IDs. JSON field spelling matters, including hyphenated metadata names and camel-case grid increments.

The split is intentional: descriptive definitions answer *what it is*, layout answers *where and how it is constructed*. Do not reintroduce coordinate fields into the descriptive files. A native block or schematic-only decoration can have a layout entry without a corresponding descriptive record. A spawned person must have a matching people record; workstations and authored containers use their corresponding thing records. An inventory or sale item need not have a physical placement.

The Inform stable keys (`location-key`, `character-key`, `thing-key`) identify logical entities across all artifacts. Every semantic entity that participates in the physical world uses the same identifier in JSON catalogs, map nodes, layout records, asset bindings and native game events. Display names may change without invalidating bindings. Compiler-assigned object numbers are never identity keys.

An authored value is maintained in its authoritative source. Inform controls logical start, initial containment, exits, rules and score; JSON controls coordinates, assets and external metadata. Where JSON repeats a logical fact for an existing consumer, the authoring system reconciles the value and Build requires agreement. Neither moving a schematic nor renaming a website label changes the game rules. Physical-only decorations and catalog-only things need not have Inform declarations.

## 3. Inform 7 source — executable story contract


![Screenshot placeholder: Inform inspector](Images/03-inform.png)

*Figure 03.02 — Inform inspector. Capture People, Actions, Rules, Scenes and Scoring tabs. Screenshot pending.*


The structured `.ni` remains a valid Inform 7 program. Organize it using ordinary Volume/Book headings and explicit declarations, stable keys and typed properties. No proprietary story language, compiled-object-number conventions or binary inspection are required.

| **Authoring section** | **Semantic content** |
| --- | --- |
| Definitions | Kinds, properties, state variables, defaults, initial score and objective configuration. |
| People | Characters, descriptions, initial location and attributes. |
| Places | Rooms, regions, exits, doors and conditional navigation. |
| Things | Objects, containment, inventory, ownership and initial properties. |
| Actions | Named actions, command grammar, typed operands and aliases. |
| Rules | Triggers, rulebook phase/order, applicability, conditions, effects and outcomes. |
| Scenes | Begin/end conditions, recurrence, active-state behavior and transition effects. |
| Scoring and endings | Score awards/penalties, maximum score, achievement conditions, winning and losing states. |
| Tests | Inform test commands and expected semantic outcomes. |

## Let's All Go to the Lobby example

This is the actual migrated Lobby Inform source; the reference starts Outside with two Gold Coins and one credit. Six distinct one-point achievements win the Story.

```inform7
"Lets All Go to the Lobby" by CinterForge

Volume 1 - Definitions

Use scoring.
The maximum score is 6.
A room has a text called location-key.
A person has a text called character-key.
A thing has a text called thing-key.
A thing has a number called stack-count.
An object can be credited or uncredited. An object is usually uncredited.

Volume 2 - Places

Flatland is a room.
The location-key of Flatland is "outside".
The description of Flatland is "An endless green plane stretches to the horizon. A sign welcomes you to CinterForge Lobby. Type ENTER LOBBY to step inside. Your two gold coins are already burning a hole in your pocket.".
The Lobby is a room.
The Lobby is inside from Flatland.
The location-key of the Lobby is "lobby".
The description of the Lobby is "Welcome to CinterForge. Please keep your hands, feet and unspent gold coins inside the Lobby.".
The player is in Flatland.

Volume 3 - People

Cinter is a person in the Lobby.
The character-key of Cinter is "cinter".
Understand "vendor" as Cinter.

Volume 4 - Things

The gold coin is a thing carried by the player.
The thing-key of the gold coin is "gold-coin".
The stack-count of the gold coin is 2.
Understand "coin" as the gold coin.
The popcorn is a thing carried by Cinter.
The thing-key of the popcorn is "popcorn".
The graphic novel is a thing carried by Cinter.
The thing-key of the graphic novel is "graphic-novel".
Understand "novel" as the graphic novel.
The workstation is a thing in the Lobby.
The thing-key of the workstation is "workstation".
The workstation is fixed in place.
The description of the workstation is "An Arcade. The only machine here that doesn't complain about popcorn crumbs.".
Understand "arcade" as the workstation.

Volume 5 - Actions

Lobby-entering is an action applying to nothing.
Understand "enter lobby" or "lobby" as lobby-entering.
Carry out lobby-entering:
	try going inside.

Talking is an action applying to one visible thing.
Understand "talk to [someone]" as talking.
Carry out talking Cinter:
	say "Welcome! Popcorn and graphic novels, one gold coin each. The map is free. What a business model!".

Purchasing is an action applying to one visible thing.
Understand the command "buy" as something new.
Understand "buy [something]" as purchasing.
Check purchasing:
	say "Cinter sells popcorn and graphic novels." instead.

Volume 6 - Rules

When play begins:
	now the gold coin is credited;
	increase the score by 1.

After going to the Lobby:
	if the Lobby is uncredited:
		now the Lobby is credited;
		increase the score by 1;
	continue the action.

After examining the workstation:
	if the workstation is uncredited:
		now the workstation is credited;
		increase the score by 1;
	continue the action.

After talking Cinter:
	if Cinter is uncredited:
		now Cinter is credited;
		increase the score by 1;
	continue the action.

Instead of purchasing the popcorn:
	if Cinter carries the popcorn and the player carries the gold coin and the stack-count of the gold coin is greater than 0:
		decrease the stack-count of the gold coin by 1;
		now the player carries the popcorn;
		if the stack-count of the gold coin is 0:
			now Cinter carries the gold coin;
		say "One coin, one popcorn. Butter not included in the score.";
	otherwise:
		say "No popcorn sale: check your coins and the stock.".

Instead of purchasing the graphic novel:
	if Cinter carries the graphic novel and the player carries the gold coin and the stack-count of the gold coin is greater than 0:
		decrease the stack-count of the gold coin by 1;
		now the player carries the graphic novel;
		if the stack-count of the gold coin is 0:
			now Cinter carries the gold coin;
		say "One coin, one graphic novel. No late fees.";
	otherwise:
		say "No novel sale: check your coins and the stock.".

Every turn:
	if the player carries the popcorn and the popcorn is uncredited:
		now the popcorn is credited;
		increase the score by 1;
	if the player carries the graphic novel and the graphic novel is uncredited:
		now the graphic novel is credited;
		increase the score by 1;
	if the score is the maximum score:
		end the story finally saying "You win!".

Volume 7 - Scenes

Intermission is a scene.
Intermission begins when play begins.
Intermission ends when the score is the maximum score.

Volume 8 - Tests

Test lobby with "enter lobby / examine workstation / talk to Cinter / buy popcorn / buy graphic novel".
```

Credit flags identify permanent achievements, independent of spending currency. The intended Binder and Collection are future functionality; a successful native replay is not proof of their implementation.

## Live authoring and Build

The read-only Inform preview presents People, Places, Things, Actions, Rules, Scenes, Scoring, Walkthrough and World. Each row exposes stable-ID links, source spans, matching overlay entries, spatial/asset references or generated semantic evidence. Select a declaration or file-linked status to navigate. Actions, Rules, Scenes and Scoring show the bounded native profile and matching generated files, not native parity. Walkthrough matches authored tests and statically recognizes command references. World shows starting room, score, currency/configuration and Build evidence. The preview reports invalid or unresolved declarations without inventing IDs; it updates as the source changes, without invoking compilation or solving on every keystroke. The Layout Viewer separately edits spatial JSON.

Build invokes a fresh Inform translation and uses compiler-resolved semantic indexes together with the source to produce the authoritative semantic model. No compiled game binary is opened or modified to extract game meaning. A valid Inform compilation alone does not prove the native model is complete or the game is solvable. Unsupported gameplay constructs, ambiguous semantics, missing identities or mismatched overlays are explicit errors that prevent acceptance.

## 4. Generated executable model and native state

The Server compiles source-level semantics into a common, machine-readable model that is consumed by the native engine, Agatha, visualization, website and Minecraft bindings. It is not a second authoring language. Rules are represented as executable conditions and effects, not simply descriptive strings. The following table defines required semantic fields and behavior; concrete serialization may include additional provenance and implementation fields.

| **Semantic record** | **Required meaning** |
| --- | --- |
| Entity | Stable key, category, kind, name, description, source span, properties, initial holder/state and applicable relationships. |
| Exit / portal | From and to place keys, direction, optional door key, conditions and accessibility. |
| Action | Stable action identity, grammar/aliases, operand kinds, target selection and applicable rulebooks. |
| Rule | Stable identity, source span, trigger, phase and precedence, target matching, typed conditions, ordered effects, stop/continue outcome and first-time tracking. |
| Scene | Identity, beginning/ending conditions, recurrence, active-state guards and transition rules. |
| Score / objective | Initial/maximum score, source-linked awards or penalties, achievement predicates, repeatability and ending conditions. |
| Test | Command sequence, setup/seed, expected state transitions and terminal outcome. |
| Coverage | Every executable construct is represented, or explicitly excluded as non-gameplay authoring/debug behavior with a reason. Unsupported gameplay fails acceptance. |

A native session owns player location, inventory and containment, character and object flags, typed variables, portal state, active/completed scenes, turn and rule history, score, achievements, random state and ending status. The engine applies actions in defined order: resolve operands, enforce applicability and conditions, run ordered rulebooks, apply allowed effects, advance scene transitions and scoring, then produce a committed result. A rejected action cannot bypass the rules by directly mutating a Minecraft inventory or block. Rule phases, order, failure and turn advancement must match the authored semantics, including Inform's standard behaviors relied upon by the story.

| **Example event** | **Required native effect in the Lobby** |
| --- | --- |
| Start session | Location Outside, player has two gold coins, its achievement is credited, score 1, Intermission active. |
| Talk to Cinter | Explain price and credit the character achievement once. |
| Enter Lobby | Credit the Lobby achievement once. |
| Examine Workstation | Credit the Workstation achievement once. |
| Buy Popcorn / Graphic Novel | Each costs one coin; independent possession credits each item once. Win at 6/6. |
| Invalid or repeated exchange | No duplicate reward or score. |

The same state and action contract drives Minecraft and any native game interface; the native engine does not load a Z-machine or Glulxe interpreter. Snapshot/restore captures the complete native game state, including random state, rule history and scenes. Agatha branches from these snapshots to discover solutions without using authored walkthroughs as its search algorithm, then replays a winning route from the initial state. Record search bounds and distinguish a found solution from an exhaustive proof of impossibility.

Traditional IF is a separate independently executable reference: Inform compiles the same source to Glulx, and the pinned Glulxe prebuilt executes it in the lightweight Terminal Game package. The independent interpreter is not a dependency of the native engine. Compare semantic outcomes across the reference and native game; exact text rendering, visual assets and interaction methods can differ.

## 5. `Source/Story/world.json`


![Screenshot placeholder: World and Website Home](Images/03-home.png)

*Figure 03.03 — World and Website Home. Show the same index page with currency and authored properties. Screenshot pending.*


A single JSON object. CraftMaster University example:

{  
  "schema": "cinterforge.craftu.entity-data.v1",  
  "story_id": "STORY-CraftMaster-University",  
  "source": "Source/Code/CraftMaster University.inform/Source/story.ni",  
  "maximum_score": 30,  
  "start_location_id": "front-gate",  
  "initial_emerald_balance": 32,  
  "coordinate_convention": "X east, Y north, Z up. One unit per Minecraft block. Minecraft/glTF = [IF X, IF Z, -IF Y], plus placement origin."  
}

| **Field** | **Meaning** |
| --- | --- |
| `schema` | Descriptive data format identifier; independent of layout v2. |
| `story_id` | Stable story/project identifier. |
| `source` | Project-relative Inform source under `Source/`; must resolve to a real file. |
| `maximum_score` | IF story score metadata. |
| `start_location_id` | ID in `places.json`. |
| `initial_emerald_balance` | Authored initial currency metadata. |
| `coordinate_convention` | Logical IF coordinate frame; distinct from Minecraft layout coordinates. |

The Inform source is authoritative for game start, maximum score, initial score and game-state initialization. Shared metadata must reconcile before acceptance. Currency is a separate authored state/configuration value; an initial balance must be applied by the appropriate runtime binding, not inferred from scoring. For a New Project, `start_location_id` is `lobby` and the maximum score agrees with the Inform declaration.

## 6. `Source/Story/places.json`

Array of logical location definitions. CraftMaster University example (building and room kinds):

[  
  {"name": "Architecture Building", "id": "architecture-building", "kind": "building", "connections": {"south": "north-court", "up": "architecture-building-floor-2"}},  
  {"name": "Architecture Building Floor 2", "id": "architecture-building-floor-2", "inform_name": "Architecture Second", "kind": "room", "connections": {"down": "architecture-building", "up": "architecture-building-floor-3"}}  
]

| **Field** | **Meaning** |
| --- | --- |
| `id`, `name`, `kind` | Stable identity, display label, logical category. |
| `inform_name` | Optional Inform-specific name. |
| `connections` | Direction-to-place-ID mapping; targets must exist. |

Connections are logical navigation, not construction operations. Add the physical anchor to `layout.places`, not here. A named room does not need its own schematic. Removing a building from the layout does not remove its logical story location. Moving a building does not automatically move its rooms, people or furniture; update their anchors deliberately.

## 7. `Source/Story/people.json`

Array of character definitions; for example, a University faculty member (abbreviated record):

[  
  {  
    "id": "alan-turing", "name": "Alan Turing", "kind": "faculty member",  
    "description": "Mathematician and computer scientist.",  
    "reference_url": "https://en.wikipedia.org/wiki/Alan_Turing",  
    "initial_relation": "in",  
    "initial_holder": {"category": "Locations", "id": "computer-science-and-ai-building"},  
    "initial_location_id": "computer-science-and-ai-building",  
    "workstation_id": "station-alan-turing",  
    "merchandise_list_id": "alan-turing-merchandise-list",  
    "merchandise_ids": ["alan-turing-supply"],  
    "profession-name": "Mathematician and computer scientist",  
    "biography-text": "Contributed to the foundations of computing.",  
    "merchandise-summary": "1 product type"  
  }  
]

| **Fields** | **Meaning** |
| --- | --- |
| `id`, `name`, `kind`, `description` | Character identity and narrative. |
| Portrait reference / character asset | Required image for each person; use the shared asset or an explicit project-owned portrait. |
| `reference_url`, `profession-name`, `biography-text` | Biography, attribution and display metadata. |
| `character-asset` | Optional character artwork/asset reference (used by Cinter). |
| `initial_relation`, `initial_holder`, `initial_location_id` | Logical initial relationship and location. |
| `workstation_id` | Thing ID for the associated workstation. |
| `merchandise_list_id`, `merchandise_ids` | Thing ID for the list and its offered items. |
| `merchandise-summary` | Display summary; keep consistent with offered items. |

`layout.people[id]` supplies the actual feet position and facing. The Java entity binding spawns a persistent named character with the appropriate physical representation, trades and explicitly placed workstation where present. It does not infer a nearby floor or relocate characters. The character asset metadata resolves to the required Java data/resource-pack representation and Bedrock Blockify representation via the asset registry; an artwork reference alone does not define either model.

## 8. `Source/Story/things.json`

Array of authored object and merchandise definitions. CraftMaster University illustrates a large external merchandise catalog alongside logical workstations and merchandise lists. Inventory-only or external-only entries are not necessarily physical entities.

[  
  {"id": "station-alan-turing", "name": "Alan Turing workstation", "kind": "workstation", "initial_relation": "in", "initial_holder": {"category": "Locations", "id": "computer-science-and-ai-building"}, "initial_location_id": "computer-science-and-ai-building", "assigned_worker_id": "alan-turing", "runtime_representation": "native"},  
  {"id": "alan-turing-merchandise-list", "name": "Alan Turing merchandise list", "kind": "merchandise list", "list_owner_id": "alan-turing", "merchandise_ids": ["alan-turing-supply"], "runtime_representation": "external-only"}  
]

## Record fields

| **Fields** | **Meaning** |
| --- | --- |
| `id`, `name`, `kind` | Identity, display name and logical type. |
| `inform_name`, `aliases`, `description` | IF naming and description. |
| `initial_relation`, `initial_holder`, `initial_location_id` | Logical placement/containment, not physical coordinates. |
| `seller_id`, `emerald-price` | Character selling an item and its price. |
| `minecraft_id`, `minecraft_variant` | Proposed or native item mapping and variant. |
| `minecraft_id_status`, `runtime_representation`, `native-item-hint` | Mapping and implementation status; not a guarantee of native functionality. |
| `runtime_id`, `short_id` | Existing runtime/catalog identifiers; preserve stable values. |
| `product-key`, `content-class`, `conversion-role` | Catalog identity and representation metadata. |
| `contents_ids`, `logical-capacity`, `storage-role` | Container contents and storage metadata. |
| `emerald-reserve` | Emerald quantity for an authored reserve chest. |
| `assigned_worker_id` | Workstation-to-character link. |
| `list_owner_id`, `merchandise_ids` | Merchandise-list owner and items. |
| `screen-width`, `screen-height` | Screen variant dimensions. |
| `atomic-number`, `element-symbol` | Chemistry catalog metadata. |
| `catalog-alias-key`, `deferred` | Catalog alias and deferred functionality flags. |

For a sale record, link `seller_id` to a person, retain the correct `minecraft_id`, set `emerald-price`, and keep both the seller and merchandise-list references consistent. Trades resolve to supported item mappings and authoritative action rules; required unsupported representations block acceptance. Do not confuse a catalog `minecraft_id` with a physical placement `object` in layout. A placeable item must have a registered physical representation. Equipment chests can reference `contents_ids` and `emerald-reserve`; construction builds native chest contents from those definitions. Reserve counts are item quantities, not coordinates.

## Cross-file references

`initial_holder` is `{ "category": "Locations", "id": "..." }`, with category `Locations`, `Characters` or `Items` referencing places, people or things respectively. `initial_location_id` and every connection target must resolve to a place. Seller, assigned worker and list owner IDs resolve to people. Workstation, merchandise-list, merchandise and contents IDs resolve to things. These data-integrity checks remain fatal when references are invalid; the unrestricted placement rule does not disable logical reference validation.

## 9. `Source/Story/layout.json` — v2


![Screenshot placeholder: Layout and selected object](Images/03-layout.png)

*Figure 03.04 — Layout and selected object. Show top and elevation views with physical anchors. Screenshot pending.*


One object, with no authored `positions` or `placements` wrapper. The University example includes building schematics, named people and explicitly placed things.

{  
  "schema": "cinterforge.world.layout.v2",  
  "coordinate_convention": "Minecraft X east, Y up, Z south",  
  "overall_xz": [-212, -212, 211, 211],  
  "land_xz": [-204, -204, 203, 203],  
  "construction": {"steps": ["places", "things", "people"], "fills": {}, "grids": {}},  
  "places": {},  
  "people": {},  
  "things": {}  
}

`overall_xz` and `land_xz` are inclusive `[minX, minZ, maxX, maxZ]` bounds; overall defines the bounded cleanup area and land describes the site. They are not collision boundaries for v2 individual geometry. Preserve both in a project. Minecraft XYZ anchors are integer offsets from the construction origin. At origin `[0,64,0]`, an anchor `[-140,1,-112]` means world block `[-140,65,-112]`. For villagers the summon uses the center of the X/Z block cell and the exact feet Y. For schematics the X/Z anchor is the center of the rotated/scaled source footprint; Y aligns to a source-local grade. Do not use the historical IF coordinate convention in layout.

## Places, people and things

"places": {  
  "architecture-building": {"anchor": [0, 0, -120], "path": "Assets/Mosaicary/Models/Greek town square/Asset.schem"},  
  "front-gate": {"anchor": [0, 0, 212]}  
},  
"people": {  
  "marie-curie": {"anchor": [-149, 1, -116], "facing": "south"}  
},  
"things": {  
  "chemistry-furnace": {"anchor": [-143, 1, -120], "object": "minecraft:furnace[facing=south]"},  
  "chemistry-light": {"anchor": [-144, 3, -120], "object": "minecraft:lantern[hanging=true]"},  
  "garden-statue": {"anchor": [85, 0, 150], "path": "Assets/Schematics/Statue.schem"}  
}

The preceding records are fragments, not a replacement layout. Author any fixture explicitly; no automatic interior lighting, roof lighting, dorm beds, furnishing or floor finding in v2. The following fields apply to appropriate records:

| **Field** | **Meaning/default** |
| --- | --- |
| `anchor` | Required integer XYZ for a place, person or thing. |
| `path` | Shared asset-relative `.schem` reference; mutually exclusive with `object`. |
| `object` | `minecraft:...`, `cinter:...` or `cinterforge:...` physical identifier. |
| `facing` | `north` (default), `east`, `south`, `west`; native blocks with no explicit state get a facing property when specified. Use only for blocks that support it. |
| `rotation` | Schematic rotation, 0 (default), 90, 180 or 270 degrees. |
| `scale_xyz` | Schematic integer scale, default `[1,1,1]`; Y scale must be 1. Converter size limits apply. |
| `source_grade_y` | Source-local Y aligned with anchor; defaults to lowest occupied source Y, or 0 for `include_air:true`. |
| `include_air` | Schematic negative space; default false. True places source air, but structure void remains a mask. |
| `strict` | Native setblock behavior, default true; false requests normal neighbor updates. |
| `size` | Terminal variant: `1`, `2`, `3`, `4`, `sm`, `med`, `lg`, `xl`; default `1`. |
| `lines`, `back_lines`, `sign_rotation`, `map_marker` | Oak sign text, optional back text, rotation (default 8), and marker metadata. |

A place without an object/path is a logical map location. A thing without either has no physical placement. People use a matching descriptive person and its entity asset binding, not a generic object path. Native block state syntax belongs directly in `object`, e.g. `minecraft:water[level=0]`. Registered CinterForge physical forms include `workstation`, `terminal`, `collection`, `magazine_rack`, `binder`, `camera` and available stand-in mount functions. The aliases `cinter:` and `cinterforge:` are accepted by the object resolver. Inventory-only IDs are not automatically placeable blocks. For roof color or other visual customization, use the desired source schematic; placement does not perform automatic recoloring.

For a sign:

"university-sign": {"anchor": [2, 1, 209], "object": "minecraft:oak_sign", "lines": ["CraftMaster", "University", "Welcome", ""], "sign_rotation": 8, "map_marker": {"type": "[Campus]", "name": "CraftMaster University", "bounds_xz": [-212, -212, 211, 211]}}

`map_marker.bounds_xz` is relative and converted to world coordinates. Prefer four lines. Custom object visuals, native placement and resource packs must all be present for the expected in-game appearance.

## 10. Construction: fills, grids and order

The construction object describes operations, not specialized University fixtures. Named groups hold ordered arrays. Use `fills` (not `regions`) and `grids`.

"construction": {  
  "steps": ["cleanup", {"fill": "foundation"}, {"fill": "clear"}, {"fill": "grade"}, "places", {"grid": "outdoor-lights"}, "things", "people", "final_cleanup"],  
  "fills": {  
    "foundation": [  
      {"from": [-204, -4, -204], "to": [203, -1, 203], "block": "dirt"}  
    ],  
    "clear": [  
      {"from": [-212, 1, -212], "to": [211, "world_top", 211], "block": "air"}  
    ],  
    "grade": [  
      {"from": [-204, 0, -204], "to": [203, 0, 203], "block": "grass_block"}  
    ]  
  },  
  "grids": {  
    "outdoor-lights": [  
      {"from": [-198, 1, -198], "to": [198, 1, 198], "path": "Assets/Schematics/Decorations/LightPost.schem", "xStep": 10, "zStep": 10}  
    ]  
  }  
}

## Fill row

| **Field** | **Contract** |
| --- | --- |
| `from`, `to` | Required inclusive XYZ corners; minimum to maximum on each axis. |
| `block` | Required block ID/state; unqualified names default to `minecraft:`. |
| `strict` | Optional; default false, true suppresses immediate native updates. |

Y may be an integer offset, `world_top` (absolute 319) or `world_bottom` (absolute -64). Fills are split into efficient native Java fill commands as needed. A fill of air cuts out existing blocks. Bounds are inclusive.

## Grid row

| **Field** | **Contract** |
| --- | --- |
| `from`, `to` | Required integer XYZ corners; inclusive when reached. |
| `xStep`, `yStep`, `zStep` | Positive integer increments, default 1 each. |
| `object` or `path` | Exactly one physical block/registered object or schematic. |
| Other placement fields | Applicable `facing`, `rotation`, `scale_xyz`, `source_grade_y`, `include_air`, `strict`, etc. |

Grid iteration is Y, then Z, then X (X changes fastest). With `from:[0,1,0]`, `to:[20,1,20]`, and steps 10 along X and Z, the grid places nine objects. It does not add a final point when the increment does not reach the upper bound. Grid Y is exact, not terrain-following. Use arrays for named grid groups. Grids use individual placements; choose reasonable counts. No collision avoidance or clipping to building footprints.

## Execution steps

| **Step** | **Effect** |
| --- | --- |
| `"cleanup"` | Bounded removal of non-player entities before rebuilding. |
| `{"fill":"name"}` / `{"grid":"name"}` | Execute the named operations in order. |
| `"places"`, `"things"`, `"people"` | Execute the corresponding collection in authored record order. |
| `{"place":"id"}`, `{"thing":"id"}`, `{"person":"id"}` | Execute just that record. |
| `{"function":"cinter:campus/...", "at_xyz":[...], "bounds_xz":[...]}` | Run an authored Java function within a declared chunk-loading window. |
| `"final_cleanup"` | Remove bounded hostile entities, dropped items and experience orbs. |

Operations can be omitted, repeated or interleaved. Later writes replace earlier blocks; air is subtraction. Overlap is intentional and not a reason to skip, relocate or fail. Minecraft physics, block legality, world height and entity behavior still apply. Missing individual sources, unsupported objects and rejected placement commands produce warnings and remaining valid commands continue where handled. Unsafe paths, invalid core data/references, incompatible or corrupt native structure packages, connectivity failure and cancellation can still stop construction. Warnings and attempted command counts do not prove live placement success. Cleanup and air fills are destructive; save the world before reconstructing.

## 11. Logical map, layout reconciliation and validation inputs


![Screenshot placeholder: Story paths](Images/03-paths.png)

*Figure 03.05 — Story paths. Capture Walkthrough and Validation overlays in Layout. Screenshot pending.*


`Source/Story/map.json` is the editable logical map (`cinterforge.ifplayer.story-map-overrides.v1`). It describes positions of logical room nodes, not physical construction commands. It contains `story`, `rooms` and `groups`. The rooms dictionary is keyed by stable location identity; each record has `id`, `localXYZ`, `groups`, `asset_ref`, `name`, `location_id` and optional `floorY`. `location_id` links to a place record and the corresponding Inform key. Groups use `id`, `name`, `offset`. Legacy map rows may still use `object:<number>` keys; only an explicit stable `location_id` binds such a row. Never infer identity from a compiled object number.

The starter's logical map input is:

```json
{
  "schema": "cinterforge.ifplayer.story-map-overrides.v1",
  "story": "story-lets-all-go-to-the-lobby",
  "rooms": {
    "lobby": {
      "location_id": "lobby",
      "name": "Lobby",
      "localXYZ": [
        0,
        0,
        0
      ]
    }
  },
  "groups": {}
}
```

These are logical map nodes, not physical placements. The starter uses one logical room and a separate physical oak-plank platform layout. When authoring Minecraft placements, respect the declared coordinate convention. For an IF point `[0,16,0]` at zero group offset, the Minecraft-relative point is `[0,0,-16]`; layout anchors already expressed in Minecraft XYZ must not be transformed again. Do not infer a physical construction origin from this logical map.

## Layout Viewer

The Layout Viewer is a read-only physical XZ plan on the left and an isolated selected-object elevation on the right. Both reflect selection, anchor and bounds. The separate nine-tab Story inspector reconciles source, catalogs, map and physical bindings. Edit authored geometry in JSON.

| **Status** | **Required authoring behavior** |
| --- | --- |
| Matched and placed | Inspect, select or move; preserve stable ID. |
| Story only | Add a missing position and bind any required structure/entity asset. |
| Map only | Review: remove obsolete map node or add the intended logical place to Inform. |
| Unresolved / ambiguous | Resolve identity explicitly. No automatic guessed matches. |
| Physical-only / external-only | Preserve decorations, native blocks and catalog items that are not logical story entities. |

`Source/Story/walkthrough.json` is an ordered array of IF command strings, for example `["enter lobby", "examine workstation", "talk to Cinter", "buy popcorn", "buy graphic novel"]`. These are logical player instructions, not Minecraft console commands. Authors can maintain multiple tests using Inform `Test` declarations and validation expectations.

`Source/Story/validation.json` is the authored solution/validation configuration, schema `cinterforge.if.authored-solution.v1`, containing `source` (a real project-relative walkthrough source), `expected_commands`, `expected_score`, `random_seed` and `completion_markers`. For the Lobby starter the expected command count is 5, score 6, random seed 1, and completion marker `You win!`. The validation output also records expected starting/ending location, inventory, scenes, objective completion and win/loss. The solver-generated solution is a Build output, never an independent authored rule source. The test suite verifies the authored sequence, independently discovered solution, rejection paths and state restoration.

## 12. Schematics, packs and custom functions

Shared assets resolve relative to the Builds root, not the project or repository. Supported source format is Sponge v2/v3 `.schem` containing native Minecraft block states. For example:

Builds/Assets/  
  Schematics/Decorations/LightPost.schem  
  Schematics/Farms/Greenhouse.schem  
  Mosaicary/Models/European long house/Asset.schem  
  Mosaicary/Models/European long house/Metadata.json

Reference these with `path: "Assets/Schematics/Farms/Greenhouse.schem"`, etc. Standalone schematics require no Mosaicary metadata. Referenced assets are converted to native `.nbt` structures during content preparation; unreferenced standalone files do not need conversion. The Mosaicary library has its existing cache and index. The converter validates palettes and sizes (up to 8 million source cells, 16 million scaled cells; Y scaling unsupported). Generated IDs and hashes protect against stale or incomplete templates. Do not manually create, rename or edit the NBT equivalents. The importer is not a guarantee of exact entity/block-entity behavior on a live server.

## Project-owned packs

| **Directory** | **Format and usage** |
| --- | --- |
| `Source/Minecraft/Java Data/data/cinter/function/` | Public native `.mcfunction` commands; `campus/` for custom construction scripts. |
| `Source/Minecraft/Java Data/data/cinterforge/function/` | Internal gameplay, item, visual, terminal, stand-in and workstation functions. |
| `Source/Minecraft/Java Resources/assets/cinterforge/` | Native Java resource JSON/models/textures and client assets. |
| `Source/bedrock_resources/` (project-configured path) | Bedrock Blockify entity geometry, textures, animations, resource definitions and supporting behavior bindings. |

For example create `Source/Minecraft/Java Data/data/cinter/function/campus/garden_bench.mcfunction`:

setblock ~ ~ ~ minecraft:oak_stairs[facing=north]  
setblock ~1 ~ ~ minecraft:oak_stairs[facing=north]  
return 1

Reference it in `construction.steps`:

{"function": "cinter:campus/garden_bench", "at_xyz": [20, 1, 20], "bounds_xz": [20, 20, 21, 20]}

The controller loads the declared inclusive horizontal window (up to 256 chunks) and runs the function at the exact relative origin. This script contract retains bounds and native height validation; it is not a creative collision guard. Minecraft commands inside functions omit the leading slash. Return a verified success or failure using `return 1` / `return fail`. Bounds are a loading contract, not a sandbox. Functions can intentionally alter existing blocks; cancellation is between execution batches.

## Entity binding and physical interactions

A physically represented Person or Thing has a stable semantic ID and edition-specific assets. The authored catalogs, artwork registry and project-owned packs bind that ID to a Java entity/data/resource-pack form and the corresponding Bedrock Blockify entity (geometry, texture, animations and behavior attachment). Native Minecraft blocks and native item states keep their existing conversion semantics. Places bind to schematics or structures, or have logical anchors without a separate schematic. Asset availability, identifier uniqueness, resource-pack resolution and orientation are validated before deployment.

| **Entity class** | **Java** | **Bedrock** |
| --- | --- | --- |
| Person | Named entity with project data and resource assets | Blockify model, texture and animations; corresponding behavior binding |
| Thing | Entity/collectable representation or registered native object | Corresponding Blockify entity or converted native representation |
| Place | `.schem` converted to native structure | Converted structure, same logical room ID |
| Native block | Native block ID and states | Java-to-Bedrock block conversion |

The Minecraft adapter translates interactions, navigation, inventory operations and other physical events into native engine action requests with a player/session ID, stable target identity and operands. The engine validates and commits the rule-driven result, and the adapter updates the world, inventory, character behavior, dialogue, score and scene state. Physical side effects and native state changes are synchronized; an invalid action cannot grant an item, open a door or duplicate a reward. Session persistence, isolation and reload are part of the acceptance contract. Project functions implement presentation and controlled effects, not a second manually maintained version of the story rules.

## 13. Companion website, artwork and portfolio


![Screenshot placeholder: Site file browser](Images/03-site.png)

*Figure 03.06 — Site file browser. Show Site/index.html and generated entity pages. Screenshot pending.*


Every Story uses a shared generic site generator. `Source/Story/website.json` specifies the title, home content and visibility; `Source/UI/WebsiteTheme/` owns template overrides, CSS, media, and artwork. Do not author files in `Site/`. Build generates a portable, human-readable site from the resolved model and authored data.

```text
Site/
    index.html
    play.html
    Game/
    people.html
    people/<person-id>.html
    places.html
    places/<place-id>.html
    things.html
    things/<thing-id>.html
    map.html
    models.html
    portfolio.html
    style.css
    site.js
    media/
```

Every person, place and thing receives an individual stable-ID page. Profiles link to related entities, locations, holdings and assets. Use the same templates for CraftMaster University, Dracula and every other story. Theme-specific styling and vocabulary belong in authored content, not generator code. The public navigation includes People, Places and Things, with project-defined labels. The home page links to Play Game, embedding the standalone Game package, and includes a non-autoplay music player when audio is supplied. Set `audio` in `Source/Story/website.json` to `Sounds/Atlas.mp3` to use the authored world soundtrack; Atlas uses the same world audio.

Each person has a shared portrait binding in `people.json`, resolved from the existing character asset or an explicit project-owned portrait reference. Use the same image in directory/profile cards, website Talk, Minecraft's custom villager conversation/trading dialog, and Companion. A missing portrait is an authoring diagnostic; select a real image rather than invent an identity. Use a portable local asset reference and include the resolved image in the generated Site media. Thing artwork and Java model textures are similarly resolved and packaged, without links escaping the generated site's directory. The asset pipeline owns conversions.

Select **Talk** on an individual character page. The shared RiveScript engine receives the stable character ID, authored personality, structured world context and current session/game context when attached; browser code does not duplicate the conversation engine. A static directory can be browsed offline; live conversation requires the configured service. The map uses authored map and layout coordinates. The portfolio uses the project's photo collection. Generated HTML, CSS, JavaScript and JSON are indented and readable; project theme inputs survive rebuilding.

## 14. Generated artifacts and acceptance

All derived outputs refer to the same source and data revision. Generated artifacts must not become independent authoring inputs. Build records hashes, tool versions, provenance, diagnostics and semantic coverage. The following describes the finished product contract.

| **Location** | **Outputs and consumers** |
| --- | --- |
| `Intermediates/semantic.json` | Resolved People, Places, Things, Actions, Rules, Scenes, scoring, objectives and tests. Consumed by Code, Layout, Website and game generation. |
| `Intermediates/native_game.json` | Executable native model: action grammar, rule order, typed conditions/effects, initial state, transitions and endings. Consumed by CinterForge Engine and Agatha. |
| `Intermediates/actions.json`, `Intermediates/rules.json`, `Intermediates/scenes.json`, `Intermediates/scoring.json` | Deterministic read-only projections of the same native model: action grammar, executable rule operations, scene predicates and score/ending effects. They share source digest, coverage diagnostics and candidate receipt. Never author these files or maintain a second game language. |
| `Intermediates/reconciliation.json` | Matched identities, placement coverage, unresolved entries and external-only entities. |
| `Intermediates/candidate.json` | Source and input hashes, compiler provenance, model coverage, diagnostics, solver and product integrity. |
| `Intermediates/` | Glulx executable, graph/world JSON, `world_svg.svg`, `world_gltf.gltf`, spatial plan and IF panels. |
| `Game/` | Lightweight standalone Terminal: `index.html`, `manifest.json`, Glulxe runtime, style, story and media. No native RPG dependencies required. |
| `Site/` | Complete generated static site and resolved artwork/media. |
| `Intermediates/Validation/` | Authored and discovered solutions, JSONL replay, transcripts, parity/behavior checks, scene/score/ending checks and acceptance evidence. |
| `Builds/Assets/Mosaicary/Structures/` | Native templates and `Index.json`. |
| `Builds/Assets/Mosaicary/MosaicaryStructures.zip` | Native Java structure datapack. |
| Managed content distribution | Content ZIP, catalog, verified website and Java/Bedrock pack candidates. |
| Runtime `craftu_construction/Project/ResolvedLayout.json` | Generated geometry, placement aliases and source references; never author directly. |
| Runtime `craftu_construction/Mosaicary/` | Packaged source, metadata, native templates/index and datapack. |

An installed runtime receives a verified content revision under `Builds/Applications/CinterForgeCraftMaster/Content/<sha256>`; `Active.json` tracks the selected revision. The world save and mutable game/session state are separate persistent artifacts. Publishing content does not upload a new world save, edit existing terrain or install application code. Ignore `.DS_Store`, `._*`, `__MACOSX` and Finder icon metadata at every depth, including manifest, hashing, extraction, staging and runtime verification.

## Lifecycle contract

| **Operation** | **Responsibility** |
| --- | --- |
| Setup | Acquire pinned, verified prebuilts for all supported platforms; cache in Builds. No story compilation or acceptance testing. |
| Build | Fresh compiler validation, semantic extraction, native executable model, solver products, Glulx, website and physical content candidates. Unsupported behavior is fatal. |
| Stage | Seal and package products, manifests and required assets without running acceptance tests. |
| Test | Execute real compilation/play, semantic coverage, solver replay, cross-engine state parity, website and asset/link validation, and platform/world acceptance. |
| Publish | Distribute only accepted content revisions; reject stale receipts. |

The acceptance contract includes independent traditional IF execution in Glulxe, native engine solving and replay, and Java and Bedrock gameplay tests. Compiler validity does not establish solvability or cross-engine equivalence. Compare actions, rule effects, inventory, room transitions, scene state, score and successful/failed endings. The platform acceptance tests exercise source-backed Glulx, not fallback Z-code; no fallback or stale compiled output is accepted for a `.ni` project. Legacy compiled-only games remain outside the Inform 7 project contract.

## 15. Java construction and Bedrock deployment

Build and accept the logical story before assigning physical assets, then resolve map/layout and edition-specific representations. Java is the canonical physical world. Construct the selected world with the project's ordered layout at its origin. Verify the initial spawn, room boundaries, entity identities, interactions, item collection, rule rejection, scenes, score, winning outcome and save/reload. Test the same authored objective and discovered solution using physical actions. A working construction is not equivalent to working game logic.

For CraftMaster content iteration, the existing lifecycle uses:

./Cinter build content  
./Cinter publish sdk interserver

Publish builds/validates automatically, activates a compatible content revision and does not stop Java for ordinary data changes. The matching application must be deployed first. Ordinary datapack changes can be loaded in the Java console with `cinter:reload_content`. Save and back up the world before reconstruction. In the University project, construction uses `cinter:construct_craftu 0 64 0` (operator chat: `/function cinter:construct_craftu {x:0,y:64,z:0}`). `cinter:cancel` cancels between batches; it does not undo completed commands. Client resource-pack updates require restarting Java to deliver the pack. Application changes require the normal deployment lifecycle. Inform behavior changes go through the Server Story Build and corresponding content/engine acceptance, not just an asset publish.

Convert the accepted Java world through the established Java-to-Bedrock conversion. Package Bedrock Blockify representations and stable-ID interaction bindings; native blocks and schematic geometry convert using the existing converter. Repeat gameplay, asset orientation, inventory, dialogue, score, scene and persistence checks against the Bedrock runtime. Publish the accepted world revision, packs, portable Game and companion Site. Conversion of blocks does not convert arbitrary executable rules; both editions invoke the same native semantic engine and enforce the same authored behavior.

CinterForge maintains one authored game with multiple manifestations: a website for exploration, a traditional Glulxe game for independent IF play, and a native interactive Minecraft world on Java and Bedrock. Presentation differs; logical identity, permitted behavior and winning conditions remain consistent.

## 16. Baseline character conversation

Every authored Inform Person other than the player receives offline conversational capability in the native CinterForge game automatically. No dialogue tree, asset or additional declaration is required. Conversation uses the same stable character-key as the semantic model and physical entity bindings. Traditional IF remains independently playable through Glulxe; it does not require this conversational runtime.

## Runtime ownership and acquisition

Server owns the shared conversation capability. Setup acquires and verifies a pinned prebuilt RiveScript JavaScript distribution and a pinned, converted A.L.I.C.E. dialogue library; cache them in the managed Builds roots and distribute them through RuntimeEnv on macOS, Windows and Linux. Reuse the existing Chromium execution infrastructure, with no new dedicated service, port or JavaScript installation. Verify that Chromium can execute authoritatively in the server deployment before accepting multiplayer support.

The shared brain must work offline, without an LLM or external API. Review the interpreter and dialogue-content licenses separately, retain required notices, and test and correct recursive redirects before distribution. Record versions, hashes and provenance in the existing build manifest.

## Authoring and character context

The common brain supplies general conversation. Inject the character’s name, description, profession, biography, current location and permitted game context from the resolved semantic model and existing people.json metadata. Optional project-owned .rive files may add story-wide topics or character-specific responses bound to character-key; no copies of the common brain are required per project. Use the project dialogue and stable-character binding conventions.

Conversation state is isolated by native game session, player and character; include it in snapshot/restore when it affects replay. Authored dialogue may request an existing native action through the same validation and rule execution pipeline. It cannot directly change inventory, score, scenes, objectives or Minecraft state. Inform remains the authority for gameplay semantics; essential actions and winning paths must remain available in the independent IF reference.

## Presentation and acceptance

Native Terminal and CraftMaster Java/Bedrock share the conversation contract; CraftMaster supplies the physical interaction and presentation only. Use the RiveScript editor and interactive character preview without Minecraft. Build validates optional scripts, stable bindings and action references; test offline conversation, isolation, restore, bounded redirects and rejected actions, plus parity of game-changing outcomes across manifestations. Baseline small talk must not become a mandatory step for Agatha or the authored walkthrough.

## Upstream candidates

Interpreter: github.com/aichaos/rivescript-js  
Prebuilt candidate: unpkg.com/rivescript@2.2.1/dist/rivescript.min.js  
Converted brain: github.com/aichaos/alice-benchmarks/tree/master/alice

## CraftMaster Runtime SDK

Code mounts the installed shared SDK as a read-only `RuntimeSDK` reference; `Source/Code/JavaScript/` contains only authored Story logic. Runtime gameplay support scripts belong in that folder or its subfolders. Code migrates legacy `Data/*.js` and `Data/Scripts/**/*.js` on opening or building an editable Story, preserving authored bytes and rejecting conflicting copies. Authored native Java dialog JSON belongs in `Source/UI/Dialogs/`. Managed Java dialog discovery and rendering are implemented; generic Bedrock conversion and visual Code preview remain planned. The Lobby supplies working author definitions for Talk and Trade and uses its authored JavaScript scoreboard. See [CinterForge CraftMaster Runtime SDK](Developer/CraftMaster%20Runtime%20SDK.md) for the event and command contract, live Build and Run behavior, and current implementation coverage.


Story-specific character callbacks belong in the Story JavaScript (for example `Source/Code/JavaScript/Lobby.js`), not the shared Character class. See the Runtime SDK Character reference for movement, facing, and native edition coverage.

### SDK example distribution

The canonical editable Lobby is `STORY-Lets-All-Go-to-the-Lobby/` in the configured Projects collection. CraftMaster Build bundles its authored inputs; the installed example is seeded only when absent. Existing user-owned Stories and their outputs are never replaced by application updates. The shared RuntimeSDK is displayed as a separate read-only Code workspace root. The Lobby uses layout.json as its sole authored spatial input; logical map views are derived from its Place anchors. The verified CraftMaster Stage provides the managed SDK independently. Build consumes the canonical example for the standalone runtime closure; Stage installs built output. The shared Java datapack now belongs to `cinterforge-craftmaster/RuntimeSDK/Java/java_object_datapack` and is not copied into the seed. Shared Java artwork is also independently owned at `cinterforge-craftmaster/RuntimeSDK/Java/java_object_resources`. The Lobby retains its own item artwork, item registry and Story packs. Redundant Lobby copies of the Bedrock native bridge and Terminal resources are removed; current native owner packages them separately. Native shared Bedrock packs are owned by ServerSDK/Bedrock/Packs.


### Portable entity folders


![Screenshot placeholder: Portable entity folder](Images/03-entity.png)

*Figure 03.07 — Portable entity folder. Expand entity.json, dialogue, native assets and media; show Preview and Source. Screenshot pending.*


Catalogs contain a stable ID and an explicit reference, plus Story-specific relationships. Entity files own portable metadata and local resources. The exact reference is `People/<id>/entity.json`, `Places/<id>/entity.json`, or `Things/<id>/entity.json`, relative to the catalog root. Duplicate fields, invalid IDs, missing local resources and native-pack conflicts are errors.

Example — actual Cinter catalog reference:

```json
[
  {"id": "cinter", "entity": "People/cinter/entity.json", "initial_location_id": "lobby", "workstation_id": "workstation", "merchandise_ids": ["popcorn", "graphic-novel"]}
]
```

An entity owns its metadata, portraits, dialogue, JavaScript, PDF/Markdown, and native assets where applicable. Java item pack files live under the entity's `Java/assets/`; Bedrock item definitions and textures under `Bedrock/Behavior/` and `Bedrock/Resources/`. Shared headers stay Story-level. Copying an entity does not copy the Story's placement, scoring, relationships or Inform rules. Keep IDs stable and reconcile any Story references before Build. Legacy inline catalog records remain supported; no automatic conversion of other Stories is required.
