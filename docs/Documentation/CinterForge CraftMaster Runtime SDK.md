# CinterForge CraftMaster Runtime SDK

[Detailed API reference](#detailed-api-reference) · [Lobby walkthrough](#lobby-walkthrough-how-the-callbacks-fit-together) · [Acceptance](#acceptance)

## Authoring a game

The CraftMaster Runtime SDK is the programmable Story interface shared by Java and Bedrock. Open your existing Story in CinterForge Code. Edit its JavaScript, save, and select **Build and Run**. You do not need Node, imports, exports, Fabric, Paper, a client modification, a separate project, or a binding manifest. Minecraft remains vanilla. The installed CinterForge Server RuntimeEnv supplies the JavaScript engine (MiniRacer/V8); CraftMaster owns native event delivery and commands.

### Code and content are different

For a Java world already running and bound to the exact editable Story, a successful Build requests a live SDK update through CraftMaster's existing owner. The runtime loads a replacement context, validates all handler declarations, then switches between events. It does not stop or start Minecraft, clear the world, reconnect the players or rebind the Story. A successful acknowledgement displays **CinterForge API Updated** once in Minecraft. A failed JavaScript load leaves the old context active; inspect the Build output for the error. Script-global variables are reinitialized; durable game state belongs to the existing Story/session engine, not global JS variables. A named object such as `var LobbyState = { DebugMode: true };` is shared across scripts and players within the active context, but not across context replacement, server restart or editions. Do not store per-player durable progress in it. Commands cannot be issued at script load time.

Build and Run refreshes the Game preview and open Site previews; the owner-served localhost website automatically checks the Site manifest and refreshes on change (ordinary browser navigation, not DOM/state-preserving hot replacement). This browser-only check is not gameplay polling. The initial live integration targets the managed Java owner; a stopped or different world is not started or switched for you. Bedrock live Build integration remains an acceptance item. Changes to Inform semantics, resources, layout, data packs and behavior packs are **not** applied by the script-only update. Use the existing content refresh/reload, reconnect or restart workflow as appropriate; construction is explicit. Do not reset the save to update code.

## The shared JavaScript context

The eighteen SDK files are automatically seeded for new Stories and missing files are added to existing editable Stories without overwriting them. All authored runtime `.js` files in `Source/JavaScript/`, including nested folders, are loaded in deterministic path order into one context per running Story/edition. Existing Stories are migrated on open or Build and Run: legacy top-level `Data/*.js` and `Data/Scripts/**/*.js` are moved without changing their bytes; conflicting copies are never overwritten. `Data/` remains for content overlays. Do not put gameplay scripts in generated Game/Site folders or native packs; those are not evaluated by the SDK. Use traditional named objects, PascalCase methods, parameters and event fields, and Allman braces. Declare functions at load time and invoke them from handlers. There is no module or registration system. Other scripts can call any declared object directly.

```javascript
var CinterMinecraftAPI =
{
    // The project template contains all eleven handlers.
    PlayerEnter: function(Event)
    {
        if (Event.Place == "lobby")
        {
            Lobby.Welcome(Event);
        }
    }
    // Retain the other ten template handlers.
};
```

In `Source/JavaScript/Lobby.js`:

```javascript
var Lobby =
{
    Welcome: function(Event)
    {
        CinterMinecraftAPI.RunCommand("say Welcome to the Lobby!");
    }
};
```

`RunCommand(Command)` is bound by the runtime after loading. It accepts one standard Java Minecraft command (optional leading slash); Java executes it natively. `CinterMinecraftAPI.RunCommand("function cinter:welcome");` uses the namespace binding of an already loaded Java data-pack function, not a file-system path. Bedrock uses the existing bounded Java-command translator; its initial supported grammar is list, time, weather, simple named-player teleport and say. Arbitrary Java functions, selectors and commands are **not yet generally translated**. Unsupported commands fail explicitly. Commands are synchronous submissions into a bounded buffer (32 raw commands per event, 96 total including scoreboard expansion, 1800 characters per command), not synchronous game queries. The complete buffer is validated/translated before submission; the Minecraft command sequence is not an atomic transaction. A handler error discards that buffer. Do not put secrets, untrusted player text or arbitrary shell commands into Minecraft command strings.

## The eleven Minecraft events

Each handler takes one `Event` object. Common fields: `Type`, `Story`, `Edition`, `Player` (native name, or null for server/block-only events). Fields listed below supplement these. Native transports are private. The API callback runs before the applicable object-specific callbacks. Most events are notifications. The explicitly opted-in native action hooks described below choose existing semantic operations before execution; they are not a second semantic engine.

| Handler | Event fields / trigger |
| --- | --- |
| ServerStarted | Native host initialized with a bound Story. |
| ServerStopping | Orderly host shutdown; not guaranteed on crashes. |
| PlayerJoin | Native player presence; committed Story session opened. |
| PlayerLeave | Native player leaves; session closes. |
| PlayerEnter | `Place` — authored volume entered. |
| PlayerExit | `Place` — authored volume exited. |
| PlayerMeet | `Person` — first credited encounter in the existing achievement ledger; uncredited People need additional detection. |
| PlayerTalk | `Person`, `Direction` (`PlayerToCharacter` or `CharacterToPlayer`), `Speaker`, `Recipient`, `Text`; currently NPC dialogue. |
| PlayerTrade | `Person`, `Phase` (`Started`, `Selected`, `Completed`), `Item` when applicable; completed only after confirmed change. Cancellation not yet delivered. |
| PlayerInventoryChanged | Inventory change notification; no complete native inventory delta promised. |
| Command | `Name`, `Data` — explicit authored command event; not an arbitrary host or Minecraft command execution endpoint. |

Place detection is based on authored 3D layout bounds, not pressure plates. Native Java advancement/volume data-pack functions use a single silent bounded mailbox; Bedrock uses Script API events. There is no new continuous external NPC or inventory scan. Native detection coverage and large-world performance still require acceptance. Event delivery is best effort, separate from the existing transaction journal.

## Object interfaces and implementation coverage

The project template supplies these editable handlers. `On` distinguishes an event from an operation. Empty handlers are valid; they are not simulated game implementations. Runtime-bound operations are deliberately not empty placeholder methods that pretend to succeed. The following is the **initial integration**, not a claim that all game objects have been implemented.

| File / object | Handler template | Routed by this implementation |
| --- | --- | --- |
| CinterMinecraftAPI.js | The eleven above | Native host sources above; acceptance pending |
| CinterForgePlayer.js | OnJoin, OnLeave, OnEnter, OnExit, OnMeet, OnInventoryChanged | Corresponding API events |
| CinterForgeStory.js | OnStarted, OnScoreChanged, OnCompleted | Host start and committed native Story transitions |
| CinterForgeConversation.js | OnStarted, OnPlayerSpoke, OnCharacterSpoke, OnEnded | Start and both directions; Ended pending |
| CinterForgeTrade.js | OnStarted, OnItemSelected, OnCompleted, OnCancelled | First three; Cancelled pending |
| CinterForgeTerminal.js | OnOpen, OnClose, OnCommand, OnOutput | Reserved handlers; native adapter pending |
| CinterForgeArcade.js | OnStarted, OnCommand, OnOutput, OnEnded | Reserved; reuse existing Terminal game sessions in later integration |
| CinterForgeMap.js | OnOpen, OnClose, OnPlaceSelected | Reserved; Atlas adapter pending |
| CinterForgeRack.js | OnOpen, OnClose, OnSelectNovel | Reserved; native adapter pending |
| CinterForgeNovel.js | OnOpen, OnClose, OnPageChanged | Reserved; native adapter pending |
| CinterForgeBinder.js | OnOpen, OnClose, OnCardAdded, OnCardRemoved, OnSelectCard | Reserved; personal Collection adapter pending |
| CinterForgeCard.js | OnDiscovered, OnAwarded, OnInspect | OnAwarded from committed Story achievement transitions |
| CinterForgeBox.js | OnOpen, OnClose, OnSelectBinder, OnSelectCard | Reserved; personal Collection adapter pending |
| CinterForgeCamera.js | OnView, OnExit, OnScreenshot | Reserved; camera adapter and Java-only screenshot capture pending |
| CinterForgePortfolio.js | OnOpen, OnClose, OnPhotoAdded, OnPhotoRemoved, OnPhotoViewed, OnNovelAdded, OnNovelRemoved, OnNovelViewed | Reserved; reuse the existing world Portfolio backend and website |
| CinterForgeDialog.js | OnOpen, OnClose, OnAction, OnSubmit, OnCancel | Java managed dialog events and methods; Bedrock conversion and Code preview pending |
| CinterForgeScoreboard.js | OnRefresh | Startup and changed script reload; native Java HUD methods bound |
| CinterForgeCharacter.js | OnSpawn, OnIdle, OnPlayerApproach, OnPlayerDepart, OnInteract, OnTalk, OnTrade, OnMoveCompleted, OnTick | Java native lifecycle and explicit movement; Bedrock adapter pending |

Score transitions carry `PreviousScore` and `Score`; Card awards carry `Card` (existing engine's nested Card record). Completion carries `Score`. The Player object provides `GetScore(Player)` and `GetStoryInventory(Player)` for the event's current player if a committed Story session exists. Inventory is the existing semantic inventory (IDs or counts), **not** a live Minecraft inventory query. It returns a copy; no direct mutation. Methods reject missing or different players instead of inventing state. Other domain operations such as opening a Novel, awarding Cards or accessing a personal cross-world Collection remain to be connected to the existing runtime. Do not create a second ledger or store collection ownership in a world-local box.

## Lobby reconstruction versus live authoring

On Java, `/function cinter:construct {story:"lobby",x:0,y:-60,z:0}` reconstructs a fresh Lobby game (the Y coordinate is for the flat world used in acceptance). The construction clears the bounded previous and selected Lobby footprints, including old display entities and their occupied blocks, before placing replacements. It retires the Java Lobby session and transaction records to a recovery archive, resets Story scores, and clears only the exact Lobby Gold Coin, Popcorn and Graphic Novel inventory bindings before a player's fresh Story initialization. Connected players are initialized after construction; offline players are initialized on their next join. The authored starting grant is two coins and one point; entering the Lobby can then award the location point. Other Stories and the separate Bedrock session directory are not reset by this Java command. Unrelated inventory is retained. The bounded physical clear removes all non-player entities in its footprint, so use it in the dedicated Lobby area. Build and Run / SDK reload are non-destructive authoring operations, not game resets.

## Required native object interfaces (implementation pending)

Each physical object has its own authored, object-specific UI rather than a generic shared menu. The managed Dialog class is the common Java presentation and action-routing infrastructure wherever native Dialog controls are suitable. Bedrock presentation must use its native equivalent; the semantic operations remain shared. These are design requirements, not claims of implemented adapters:

| Object | Required interface and existing owner |
| --- | --- |
| Arcade | Games-only Terminal catalog, play selection, text input and output, active session and exit; reuse the shipped playable IF catalog and Terminal game sessions. |
| Collection Box | Personal cross-world Card Collection, including navigation to Binders and Cards; no world-local duplicate ownership ledger. |
| Rack | Available publications with artwork and selection; reuse existing publication records and authorized distribution. |
| Binder | Story-specific earned and unearned Card slots, completion status and Card inspection; reuse the existing achievement and Collection model. |
| Card | Front/back artwork and metadata inspection; read existing Card identity and ownership. |
| Novel | Publication reader with page navigation, artwork and exit; reuse the existing Graphic Novel reader and page assets, not a second publication store. |

These interfaces follow Java Talk and Trade acceptance. Author-facing dialog definitions belong in `Source/Dialogs`; SDK handlers belong in `Source/JavaScript`. The exact UI and native interaction adapters still require implementation and acceptance.

## Authored native gameplay actions

The Lobby now uses its own SDK handlers for Minecraft-specific gameplay orchestration. `CinterForgeStory.AuthorControlsActions = true` opts in to this behavior (older Stories without the property retain their existing automatic actions). Inform 7 remains the independently playable reference and the source of semantic rules, achievement credit, prices, inventory changes and completion. Do not duplicate those rules in JavaScript or bypass the shared transaction journal with raw give/clear commands.

The runtime binds these methods to the existing native Story session. They request **one** semantic action for the current authenticated player during the indicated input event, not an immediate mutation or a synchronous return value. A missing request means no automatic semantic action for opted-in Stories; a script error fails the requested action rather than falling back. The host validates the observed Place, Person, dialogue input or offered purchase before executing. The API and object handlers run only once for the input event; committed score/Card/completion and character reply events follow separately. `GetScore` and `GetStoryInventory` see the committed state at event dispatch.

| Method | Available during |
| --- | --- |
| `CinterForgeStory.EnterPlace(Player, Place)` | `PlayerEnter` / `CinterForgePlayer.OnEnter`, observed Place only |
| `CinterForgeStory.PerformAction(Player, Action, Noun)` | `CinterForgeConversation.OnStarted` (observed Person), or a player-scoped `Command` event |
| `CinterForgeConversation.Talk(Player, Person, Text)` | `PlayerTalk` / `OnPlayerSpoke`, received input only |
| `CinterForgeTrade.Purchase(Player, Person, Item)` | `PlayerTrade` with `Phase == "Selected"` / `OnItemSelected`, offered item only |

For example, the Lobby's trade policy is in `Source/JavaScript/CinterForgeTrade.js`:

```javascript
OnItemSelected: function(Event)
{
    if (Event.Person == "cinter" &&
        (Event.Item == "popcorn" || Event.Item == "graphic-novel"))
    {
        CinterForgeTrade.Purchase(Event.Player, Event.Person, Event.Item);
    }
},
```

The existing purchase path still checks the catalog, inventory, physical item bindings, transaction receipts and semantic rule result before committing. `CinterForgePlayer.OnEnter` selects the Lobby/Flatland transition; `CinterForgeConversation.OnStarted` chooses the authored `talking` action for Cinter and `OnPlayerSpoke` requests the dialogue response. `CinterMinecraftAPI.Command` dispatches the explicit `ExamineArcade` event to `CinterForgeArcade.OnCommand`, which requests `examining workstation`. A Java operator can test that authored command from the server console with `execute as PLAYER at @s run function cinter:event {event:{name:"ExamineArcade"}}` (replace PLAYER). This is not yet a native Arcade click binding or a playable Terminal session. Do not mistake the command test for completion of the physical-object adapters. The starting coins, six score points and seventh completion Card still come from the existing authored Inform rules and session engine.

## Photography and publications: Camera and Portfolio

The Camera and Portfolio extend the SDK with two named objects. The eleven fundamental Minecraft events are unchanged. The handlers below are editable project stubs; capture, event delivery, callable photography and publication methods and native Bedrock Portfolio export are planned, not implemented by these templates. Do not call a method until its runtime binding exists.

### Camera

Java uses a native custom dialog to select an authored viewpoint and temporary teleport/view state to look through it. Save and restore position, dimension, orientation and game mode; handle disconnects and failures, and do not count temporary camera motion as Story exploration. Bedrock uses only its built-in camera and photography facilities where supported; no Bedrock screenshot-folder watcher or client capture replacement.

On Java, Terminal watches the active local Minecraft client's screenshot directory using filesystem notifications. F2 or another configured screenshot key writes an image; do not intercept keys or poll gameplay. Wait for the file to be complete, keep the original unchanged, deduplicate, and correlate the capture with the authenticated player and bound world/session. A remote player needs their own connected Terminal for automatic import. Unknown world/player context must not silently attribute a photograph to another player or world. Manual upload remains available in the Portfolio website. Capture coordinates and camera identity are optional when not known; do not invent them.

| CinterForgeCamera handler | Trigger and payload |
| --- | --- |
| OnView | Player starts viewing a camera; Camera, Player, World, optional latest captured Image. No live framebuffer is promised. |
| OnExit | Camera viewing ends and normal view is restored. |
| OnScreenshot | Java only: Terminal has received a completed screenshot, with access to Image and known capture metadata; works for ordinary F2 captures too. |

Planned methods: `View(Player, Camera)`, `Exit(Player)`, `GetImage(Player, Camera)` (most recent captured image, not live video).

### Java Portfolio and website

The Portfolio is the player’s personal library of photographs and Graphic Novels. The Rack displays and distributes novels; `CinterForgeNovel` owns the reading experience; the Box remains the personal Card Collection, organized into Binders. No separate Book or publication object is introduced.

The existing world Portfolio website is the management interface. Reuse its per-player gallery, upload, caption editing, deletion and download capabilities. Reuse the current world-local `CinterForge/portfolio` library and its `photos.json` manifests and image storage; do not create another gallery or database. The existing website/backend is available independently of the new SDK handlers. Its current identity model uses a Minecraft ID; the automated client and SDK upload path must authenticate ownership rather than trusting a user-supplied name.

The Java Portfolio is the authoritative conversion input for every image, whether collected from a Java screenshot, manually uploaded in the website, or created/added by game code through the SDK. Route all three sources through the same import path. On Java-to-Bedrock conversion, export the images to the corresponding player's **native Bedrock Portfolio**, preserving ownership and the original image. Reuse existing conversion tooling; perform native save-format writes only on the offline conversion output, never directly mutate a live Bedrock database. Confirm native Portfolio support in the target Bedrock version and map player identities explicitly. Do not substitute a custom Bedrock screenshot pipeline or silently drop photos if native conversion is unsupported. Native conversion remains unverified; retain the authoritative Java source on failure.

| CinterForgePortfolio handler | Trigger and payload |
| --- | --- |
| OnOpen | Player opens their Portfolio. |
| OnClose | Player closes their Portfolio. |
| OnPhotoAdded | A new photograph is committed to the Portfolio, with Photo and Image access, regardless of ingestion source. |
| OnPhotoRemoved | A photograph is removed from the Portfolio. |
| OnPhotoViewed | Player views a photograph, with Photo and Image access. |
| OnNovelAdded | A Graphic Novel is successfully added to the player's Portfolio; Player and Novel (stable publication identity). |
| OnNovelRemoved | A Graphic Novel is removed from the player's Portfolio; Player and Novel. Does not delete the authored publication or other players' entries. |
| OnNovelViewed | Player opens a Graphic Novel from the Portfolio; Player and Novel. Page changes remain CinterForgeNovel.OnPageChanged. |

Planned methods: `Open(Player)`, `AddPhoto(Player, Image, Caption)`, `RemovePhoto(Player, ID)`, `GetPhoto(Player, ID)`, `GetPhotos(Player)`, `AddNovel(Player, Novel)`, `RemoveNovel(Player, Novel)`, `GetNovel(Player, Novel)`, `GetNovels(Player)`. These are proposed runtime bindings, not placeholder methods that pretend to succeed. Use a runtime-managed image reference for access to actual image content; no arbitrary filesystem paths, Node APIs or unbounded image bytes in event payloads. The exact image reference interface is to be finalized with implementation.

Common photographic metadata: ID, Player, World, Story, Camera (optional), Location (optional), Rotation (optional), Timestamp, Edition, Image and Caption. Keep the authoritative image independent of a particular native manifestation. `OnScreenshot` signals capture; `OnPhotoAdded` signals a successful new Portfolio entry, not a duplicate import. Portfolio events are semantic and can be generated from any supported source; only `OnScreenshot` is Java-specific.

### Graphic Novels in the Portfolio

Extend the existing Portfolio website to list both photographs and Graphic Novels, with per-player ownership. Selecting a photograph opens the existing image viewer; selecting a novel opens the existing Graphic Novel reader, preserving publication identity and page order. Reuse existing publication assets and Portfolio storage rather than create a second library. Store a stable publication reference and enough information to resolve its pages in the conversion input. An authored game may award a novel, or an existing successful purchase may add it, using `AddNovel`. A duplicate addition must not create another entry or emit `OnNovelAdded`; emit add/remove events only after a committed change. Authenticate the player and validate access to the publication. Removing a Portfolio entry does not remove it from the Rack or other owners.

Example author code for a confirmed Lobby novel purchase (planned binding; the current trade event exposes `Event.Item`, not `Event.Novel`):

```javascript
OnCompleted: function(Event)
{
    if (Event.Item == "graphic-novel")
    {
        CinterForgePortfolio.AddNovel(Event.Player, Event.Item);
    }
},
```

During offline Java-to-Bedrock world conversion, preserve each novel's owner, stable publication identity, page images and page order. Verify whether the target native Bedrock Portfolio supports grouped publications before choosing a representation. Do not silently flatten, discard or misattribute a novel; report an unsupported native representation and preserve the authoritative Java Portfolio. This does not imply a Bedrock screenshot watcher or direct writes to a live world database.

### Photography and publication acceptance

Test a Java screenshot from a connected non-operator client, a manual website upload and an SDK-added image; verify correct owner/world, original preservation and duplicate handling. Test camera exit/recovery and isolation from Story exploration. Verify the existing website can manage all three sources, then convert the Java world and confirm the corresponding players can open the images in the actual native Bedrock Portfolio. Also test adding a novel through the SDK, duplicate additions, removal without deleting shared publication assets, per-player isolation, opening the existing reader in page order, and conversion into the native Bedrock Portfolio if grouped publications are supported. None of these new photography or publication paths is claimed as working by the stub-only delivery.

## Explicit command events

Java native function macro (operator or command block):

```mcfunction
execute as @p at @s run function cinter:event {event:{name:"demo",data:{message:"Hello",value:42}}}
```

Bedrock native equivalent:

```mcfunction
/scriptevent cinter:event {"name":"demo","data":{"message":"Hello","value":42}}
```

In the template's `Command: function(Event)` handler, inspect `Event.Name` and `Event.Data`. A command block without player context has no implied player. Payloads are data, never executable JS. Native permissions still apply.

## Vanilla dialog return channel

The real Minecraft 26.3 probe confirmed that native custom-click dialog input is emitted by the `net.minecraft.server.MinecraftServer` DEBUG logger. CraftMaster enables only the targeted dialog logger and captures structured action IDs and SNBT payloads on the existing console bridge, excluding private dialogue and ticket IDs from its ordinary log. No Fabric or `/msg` workaround. Management RPC was separately demonstrated for player notifications; the new production dialog path does not require an RPC connection. The dialog log does not include an independently authenticated sender ID. The host issues a random single-use, expiring ticket for the current player's menu and checks active presence, allowed action and proximity. Treat it as a bearer capability; multiplayer replay/isolation and arbitrary text tests remain necessary before claiming production-ready transactions. Bedrock uses its existing native form bridge.

## Detailed API reference

Each SDK “class” below is a traditional named JavaScript object, not an ES class. Its file is in the Story’s `Source/JavaScript/` directory. Every reserved event has its own entry, including currently empty handlers. Methods are runtime-bound only where explicitly listed as implemented. **Do not define an empty replacement for a runtime-bound method.**

### Reading the examples

The event examples are object-member replacements: place the shown member inside the existing object, preserving adjacent members and commas. Method examples are statements inside an appropriate handler, not top-level script code. Actual Lobby excerpts are identified by their source file. All other examples are illustrative author code, not additions to the Lobby. For reserved handlers, the example shows intended author usage after native delivery exists; it will not fire today. Proposed method examples must not be executed until their runtime binding exists. Fixed diagnostic `say` messages are used deliberately; no untrusted dialogue is inserted into commands. `Player`, `Place`, `Person`, `Item` and publication identifiers are distinct; a native player name is not an authored Thing ID. `Event.Type` is the API event name for routed API callbacks, even in the object-specific callback. Standalone semantic object events use their handler name. Common fields are `Type`, `Story`, `Edition` and `Player` where supplied; proposed event fields are not a finalized wire schema. Each event has a separate entry. Runtime methods and earlier design candidates are grouped under their owning object. Eighteen method bindings are currently implemented (seven existing bindings, eight Java Scoreboard methods and three Java Dialog methods).

### Object index

1. [CinterMinecraftAPI](#cinterminecraftapi)
2. [CinterForgePlayer](#cinterforgeplayer)
3. [CinterForgeStory](#cinterforgestory)
4. [CinterForgeConversation](#cinterforgeconversation)
5. [CinterForgeTrade](#cinterforgetrade)
6. [CinterForgeTerminal](#cinterforgeterminal)
7. [CinterForgeArcade](#cinterforgearcade)
8. [CinterForgeMap](#cinterforgemap)
9. [CinterForgeRack](#cinterforgerack)
10. [CinterForgeNovel](#cinterforgenovel)
11. [CinterForgeBinder](#cinterforgebinder)
12. [CinterForgeCard](#cinterforgecard)
13. [CinterForgeBox](#cinterforgebox)
14. [CinterForgeCamera](#cinterforgecamera)
15. [CinterForgePortfolio](#cinterforgeportfolio)
16. [CinterForgeDialog](#cinterforgedialog)
17. [CinterForgeScoreboard](#cinterforgescoreboard)
18. [CinterForgeCharacter](#cinterforgecharacter--authored-character-lifecycle)

### CinterMinecraftAPI

**File:** `Source/JavaScript/CinterMinecraftAPI.js`

The platform boundary. It receives the eleven public Minecraft events and exposes the single raw command operation. The native Java/Bedrock adapters are not part of the author API.

**Event handlers (11)**

#### ServerStarted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs when the native host initializes with the bound Story. It is not a per-player spawn event or a Build and Run notification. Initialize transient script state here, not the physical world unless deliberately requested.

**Event fields:** Story, Edition; Player is null.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
ServerStarted: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Welcome to CinterForge!");
}
```

#### ServerStopping(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs on orderly native host shutdown. Do not rely on it after a crash, or use it as the only place to save durable state.

**Event fields:** Story, Edition; Player is null.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
ServerStopping: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby server stopping");
}
```

#### PlayerJoin(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs once for a tracked join after the Story session opens. The corresponding Player.OnJoin callback follows. Reconnection is a new join, not a new achievement ledger.

**Event fields:** Player (native player name). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerJoin: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Welcome to the Lobby!");
}
```

#### PlayerLeave(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs when a tracked player leaves. The session is closed after dispatch; do not treat departure as completion or erase progress.

**Event fields:** Player; a tracked Place exit may precede this event. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerLeave: function(Event)
{
    CinterMinecraftAPI.RunCommand("say A player left the Lobby world");
}
```

#### PlayerEnter(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs when the player enters an authored volume. In an opted-in Story this is an input event; request EnterPlace once, either here or in Player.OnEnter. The latter is the actual Lobby policy.

**Event fields:** Player, Place (authored Place ID). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerEnter: function(Event)
{
    if (Event.Place == "lobby")
    {
        CinterMinecraftAPI.RunCommand("say Entered the Lobby");
    }
}
```

#### PlayerExit(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Runs when a tracked Place is exited, including a tracked exit during disconnect. It is not a request to teleport or change the semantic inventory.

**Event fields:** Player, Place (the volume being left). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerExit: function(Event)
{
    if (Event.Place == "lobby")
    {
        CinterMinecraftAPI.RunCommand("say Left the Lobby");
    }
}
```

#### PlayerMeet(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Reports a first credited encounter from the achievement ledger. Repeated talk does not award the same encounter again. Uncredited NPC discovery is not implemented.

**Event fields:** Player, Person (authored Person ID). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerMeet: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterMinecraftAPI.RunCommand("say Cinter met");
    }
}
```

#### PlayerTalk(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Reports player input (PlayerToCharacter) or the character reply (CharacterToPlayer). Only the former can request Talk in an authored native action. The actual Lobby delegates that decision to Conversation.OnPlayerSpoke. Never interpolate Text into commands.

**Event fields:** Player, Person, Direction, Speaker, Recipient, Text. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerTalk: function(Event)
{
    if (Event.Direction == "CharacterToPlayer" && Event.Person == "cinter")
    {
        CinterMinecraftAPI.RunCommand("say Cinter replied");
    }
}
```

#### PlayerTrade(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Distinguishes an offered menu, selected merchandise and confirmed inventory change. Only Selected permits Purchase. Lobby handles that in Trade.OnItemSelected. Cancelled is recognized by dispatch but not emitted by the current native path.

**Event fields:** Player, Person, Phase (Started, Selected, Completed), Item on selection/completion. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerTrade: function(Event)
{
    if (Event.Phase == "Completed" && Event.Item == "popcorn")
    {
        CinterMinecraftAPI.RunCommand("say Popcorn purchased");
    }
}
```

#### PlayerInventoryChanged(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Reports the native inventory-change notification. It is not a purchase receipt or evidence of a new Card; use committed semantic events for those.

**Event fields:** Player; no complete slot/item delta is promised. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
PlayerInventoryChanged: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby inventory changed");
}
```

#### Command(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Receives a named explicit command event; it is not a general command execution endpoint. A player-scoped opted-in event can request PerformAction. The Lobby explicitly dispatches ExamineArcade to its Arcade object.

**Event fields:** Name, Data (author-defined payload), Player (null if no player context). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterMinecraftAPI.js`:**

```javascript
Command: function(Event)
{
    if (Event.Name == "ExamineArcade" && Event.Player)
    {
        CinterForgeArcade.OnCommand(Event);
    }
}
```

**Methods**

#### RunCommand(Command)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Command: one standard Java Minecraft command string; optional leading slash.

**Behavior / return / constraints:** No result value. Queues a command during dispatch, with the limits and edition translation described above. Cannot query state synchronously, run at top-level or issue host commands. The engine validates the buffer before submission; it is not an atomic transaction.

**Lobby usage:** CinterMinecraftAPI.RunCommand("function cinter:welcome"); is valid only if that function has been authored and installed in a loaded data pack; it is an illustrative identifier, not a guaranteed Lobby asset.

**Example (inside a suitable event handler):**

```javascript
CinterMinecraftAPI.RunCommand("say Welcome to the Lobby!");
```

### CinterForgePlayer

**File:** `Source/JavaScript/CinterForgePlayer.js`

Player lifecycle, authored Place encounters and read-only semantic session state. The Lobby uses the authored IDs `lobby` and `outside` (Flatland).

**Event handlers (6)**

#### OnJoin(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows the API join callback, with the committed Story session open. Read state here if needed; do not reinitialize the starting coins on every join.

**Event fields:** Player; Type is PlayerJoin. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnJoin: function(Event)
{
    var Score = CinterForgePlayer.GetScore(Event.Player);
}
```

#### OnLeave(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows PlayerLeave while the session is still available. Use for transient cleanup; persistence belongs to the existing engine.

**Event fields:** Player; Type is PlayerLeave. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnLeave: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby session closing");
}
```

#### OnEnter(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** The Lobby requests the observed semantic transition to lobby or outside. The runtime validates it and the engine decides credit. Do not request it twice in PlayerEnter and OnEnter.

**Event fields:** Player, Place; Type is PlayerEnter. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterForgePlayer.js`:**

```javascript
OnEnter: function(Event)
{
    if (Event.Place == "lobby" || Event.Place == "outside")
    {
        CinterForgeStory.EnterPlace(Event.Player, Event.Place);
    }
}
```

#### OnExit(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows the API volume-exit notification. Do not revoke a previously earned exploration achievement.

**Event fields:** Player, Place; Type is PlayerExit. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnExit: function(Event)
{
    if (Event.Place == "lobby")
    {
        CinterMinecraftAPI.RunCommand("say Leaving the Lobby platform");
    }
}
```

#### OnMeet(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows a first credited encounter, not every entity click. The existing achievement ledger owns first-meeting identity.

**Event fields:** Player, Person; Type is PlayerMeet. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnMeet: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterMinecraftAPI.RunCommand("say Met the concession vendor");
    }
}
```

#### OnInventoryChanged(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Native inventory change notification. GetStoryInventory reads semantic state rather than native slots; these may not represent the same change.

**Event fields:** Player; Type is PlayerInventoryChanged. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnInventoryChanged: function(Event)
{
    var Inventory = CinterForgePlayer.GetStoryInventory(Event.Player);
}
```

**Methods**

#### GetScore(Player)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: the current event's native player name.

**Behavior / return / constraints:** Returns the committed semantic score. Throws if the event lacks a committed snapshot or names a different player. In an action-selection hook it is the pre-action score.

**Lobby usage:** Read the current Lobby score; do not maintain a parallel counter.

**Example (inside a suitable event handler):**

```javascript
var Score = CinterForgePlayer.GetScore(Event.Player);
```

#### GetStoryInventory(Player)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: the current event's native player name.

**Behavior / return / constraints:** Returns a detached copy of the committed Story inventory, using the engine's IDs/counts representation. It is not a Minecraft slot list. Editing the copy does not change the game; missing/different players are rejected.

**Lobby usage:** Inspect semantic coin and merchandise state rather than guessing from native items.

**Example (inside a suitable event handler):**

```javascript
var Inventory = CinterForgePlayer.GetStoryInventory(Event.Player);
```

**Earlier method design candidates — not runtime bindings**

These operations were discussed during design, but the current source does not declare or bind them. Signatures and result contracts are not finalized.

#### GetLocation(Player)

**Status:** Earlier design candidate; unbound.

Read native player location; not a currently available SDK query.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### GetInventory(Player)

**Status:** Earlier design candidate; unbound.

Read native inventory, distinct from GetStoryInventory.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### GetCollection(Player)

**Status:** Earlier design candidate; unbound.

Access the personal cross-world Card Collection without duplicating it.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### GiveItem(Player, Item, Quantity)

**Status:** Earlier design candidate; unbound.

Request an authorized item grant; not a replacement for semantic achievement/purchase transactions.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### RemoveItem(Player, Item, Quantity)

**Status:** Earlier design candidate; unbound.

Request an authorized item removal; do not bypass trade receipts.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### SendMessage(Player, Message)

**Status:** Earlier design candidate; unbound.

Deliver an authorized player message; currently RunCommand is the raw command interface.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

#### Teleport(Player, Location)

**Status:** Earlier design candidate; unbound.

Request movement through native commands; do not write live world saves.

**Lobby context:** The existing Lobby session owns its player state and two spendable coins; do not create a parallel state store.

### CinterForgeStory

**File:** `Source/JavaScript/CinterForgeStory.js`

The semantic game interface. Inform and the shared engine own score, inventory, achievement credit and completion; JavaScript selects existing actions.

**Event handlers (3)**

#### OnStarted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows the API server-start callback. It denotes the host start for the bound Story, not the start of each player’s personal game. Hot reload does not imply a new start.

**Event fields:** Story, Edition; Type is ServerStarted, Player is null. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnStarted: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Story ready");
}
```

#### OnScoreChanged(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Emitted after a committed semantic transition changes score. A purchase selection alone does not increase it. The Lobby has six score points.

**Event fields:** Player, PreviousScore, Score. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnScoreChanged: function(Event)
{
    if (Event.Score == 6)
    {
        CinterMinecraftAPI.RunCommand("say Lobby score is six");
    }
}
```

#### OnCompleted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Emitted when the committed Story changes from not won to won. Do not manually grant the seventh completion Card; the engine owns that award.

**Event fields:** Player, Score. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnCompleted: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby completed!");
}
```

#### AuthorControlsActions (property)

**Status:** Implemented opt-in; the Lobby sets it to `true`.

Controls whether the SDK selects native semantic actions. For legacy Stories without `true`, existing automatic behavior remains. In opted-in Stories, the absence of an action request suppresses automatic execution; a failed request does not silently fall back. It does not change Inform rules or grant permission to bypass transaction validation.

**Actual Lobby declaration:**

```javascript
AuthorControlsActions: true,
```

**Methods**

#### EnterPlace(Player, Place)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: current authenticated event player. Place: exactly the observed authored Place ID.

**Behavior / return / constraints:** Queues one native semantic transition in the opted-in PlayerEnter/OnEnter input event. Returns no synchronous result. The engine owns credit and persistence; the host rejects a different Place.

**Lobby usage:** Actual Lobby OnEnter calls this only for lobby or outside.

**Example (inside a suitable event handler):**

```javascript
CinterForgeStory.EnterPlace(Event.Player, Event.Place);
```

#### PerformAction(Player, Action, Noun)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: current event player. Action and Noun: authored IDs (1–128 letters, numbers, underscores or hyphens).

**Behavior / return / constraints:** Queues one existing semantic action during opted-in Conversation.OnStarted or a player-scoped Command. The conversation noun must match the observed Person. A Command may supply an authored noun; the engine still validates it. No synchronous result or direct mutation.

**Lobby usage:** Actual Lobby Arcade.OnCommand calls this for ExamineArcade; Conversation.OnStarted uses talking with cinter.

**Example (inside a suitable event handler):**

```javascript
CinterForgeStory.PerformAction(Event.Player, "examining", "workstation");
```

### CinterForgeConversation

**File:** `Source/JavaScript/CinterForgeConversation.js`

NPC dialogue and the two directions of conversation. The Lobby Person is `cinter`, with authored RiveScript dialogue.

**Event handlers (4)**

#### OnStarted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** An NPC interaction opens. For an opted-in Story, this is the input hook where the author can request PerformAction against the observed Person. The Lobby uses talking to meet Cinter.

**Event fields:** Player, Person. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterForgeConversation.js`:**

```javascript
OnStarted: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterForgeStory.PerformAction(Event.Player, "talking", Event.Person);
    }
}
```

#### OnPlayerSpoke(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Receives the text from the current native NPC interaction. Request Talk with exactly the received text and Person. Host verifies the dialog ticket; the existing conversation engine generates the reply.

**Event fields:** Player, Person, Direction, Speaker, Recipient, Text; Type is PlayerTalk. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterForgeConversation.js`:**

```javascript
OnPlayerSpoke: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterForgeConversation.Talk(Event.Player, Event.Person, Event.Text);
    }
}
```

#### OnCharacterSpoke(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Receives the reply generated after the accepted player input. It is a notification, not another Talk input; do not call Talk again.

**Event fields:** Player, Person, Direction, Speaker, Recipient, Text; Type is PlayerTalk. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnCharacterSpoke: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterMinecraftAPI.RunCommand("say Conversation response received");
    }
}
```

#### OnEnded(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would notify when the conversation ends or is dismissed. Native close/cancel detection is not yet routed; do not rely on this for cleanup or releasing resources.

**Event fields:** Proposed: Player, Person. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnEnded: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Conversation ended");
}
```

**Methods**

#### Talk(Player, Person, Text)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: current event player. Person and Text: exactly the observed Person and submitted text.

**Behavior / return / constraints:** Queues the existing dialogue operation during an opted-in PlayerToCharacter input. The host checks active interaction; a character reply follows separately. No synchronous response value. Do not call from OnCharacterSpoke.

**Lobby usage:** Actual Lobby OnPlayerSpoke calls this only for cinter.

**Example (inside a suitable event handler):**

```javascript
CinterForgeConversation.Talk(Event.Player, Event.Person, Event.Text);
```

### CinterForgeTrade

**File:** `Source/JavaScript/CinterForgeTrade.js`

Offered merchandise, validated purchase selection and confirmed completion. The Lobby offers `popcorn` and `graphic-novel` for one `gold-coin` each.

**Event handlers (4)**

#### OnStarted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Follows opening an NPC menu with merchandise. No money or items change at this stage. Cinter offers popcorn and the graphic novel.

**Event fields:** Player, Person, Phase = Started; Type is PlayerTrade. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnStarted: function(Event)
{
    if (Event.Person == "cinter")
    {
        CinterMinecraftAPI.RunCommand("say Concession menu opened");
    }
}
```

#### OnItemSelected(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Input hook for an offered merchandise selection. The actual Lobby policy permits its two sale items and requests one Purchase. The semantic engine and native transaction adapter validate and commit.

**Event fields:** Player, Person, Item, Phase = Selected; Type is PlayerTrade. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterForgeTrade.js`:**

```javascript
OnItemSelected: function(Event)
{
    if (Event.Person == "cinter" &&
        (Event.Item == "popcorn" || Event.Item == "graphic-novel"))
    {
        CinterForgeTrade.Purchase(Event.Player, Event.Person, Event.Item);
    }
}
```

#### OnCompleted(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Reports a confirmed purchase inventory change. Do not deduct coins or award items again. The Portfolio novel integration is planned, not a current effect of this event.

**Event fields:** Player, Person, Item, Phase = Completed; Type is PlayerTrade. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnCompleted: function(Event)
{
    if (Event.Item == "graphic-novel")
    {
        CinterMinecraftAPI.RunCommand("say Lobby Graphic Novel purchased");
    }
}
```

#### OnCancelled(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a dismissed or cancelled trade. The dispatcher recognizes the phase but the native path does not emit it yet. Cancellation is not a committed purchase.

**Event fields:** Proposed: Player, Person, Phase = Cancelled. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnCancelled: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Concession trade cancelled");
}
```

**Methods**

#### Purchase(Player, Person, Item)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**Parameters:** Player: current event player; Person and Item: the offered NPC and selected item IDs.

**Behavior / return / constraints:** Queues one existing native/semantic purchase during an opted-in Selected event. The engine validates stock, price, coin balance, native projection and receipts. Returns no receipt synchronously; OnCompleted reports confirmed inventory change.

**Lobby usage:** Actual Lobby OnItemSelected permits cinter and popcorn or graphic-novel.

**Example (inside a suitable event handler):**

```javascript
CinterForgeTrade.Purchase(Event.Player, Event.Person, Event.Item);
```

### CinterForgeTerminal

**File:** `Source/JavaScript/CinterForgeTerminal.js`

Mounted Terminal behavior, distinct from the physical Map and games-only Arcade. The Lobby Thing is `terminal`.

**Event handlers (4)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening the mounted Terminal, distinct from the Arcade and Map. No native SDK adapter is connected.

**Event fields:** Proposed: Player, terminal identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Terminal opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing the Terminal interface, not leaving the Minecraft server.

**Event fields:** Proposed: Player, terminal identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Terminal closed");
}
```

#### OnCommand(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would receive an input submitted to the mounted Terminal. Use existing Terminal session behavior; never run arbitrary host commands from a player's text.

**Event fields:** Proposed: Player, command text and terminal/session identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnCommand: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Terminal input received");
}
```

#### OnOutput(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report Terminal output for display or Story reactions. Do not feed it back into input automatically.

**Event fields:** Proposed: Player, output text and terminal/session identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOutput: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Terminal output received");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

### CinterForgeArcade

**File:** `Source/JavaScript/CinterForgeArcade.js`

Games-only Terminal manifestation, bound in the Lobby as `workstation`. The intended game catalog and sessions are the existing Terminal text IF runtime, not another engine.

**Event handlers (4)**

#### OnStarted(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a playable game session beginning on the Arcade. Reuse the existing text IF catalog and sessions; no separate game engine.

**Event fields:** Proposed: Player, game/session identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnStarted: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Arcade game started");
}
```

#### OnCommand(Event)

**Status:** Implemented only through the explicit Lobby ExamineArcade command dispatch; physical Arcade integration is pending.

**When / behavior:** The Lobby manually dispatches ExamineArcade from CinterMinecraftAPI.Command. It requests examining workstation, not launching a game. Native physical clicks and arbitrary game text input are not connected yet.

**Event fields:** For the implemented explicit route: Player, Name, Data; Type is Command. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Actual Lobby example — `Source/JavaScript/CinterForgeArcade.js`:**

```javascript
OnCommand: function(Event)
{
    if (Event.Name == "ExamineArcade" && Event.Player)
    {
        CinterForgeStory.PerformAction(Event.Player, "examining", "workstation");
    }
}
```

#### OnOutput(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report output from the existing IF session, including a text response to a command. This is not the Inform compiler output.

**Event fields:** Proposed: Player, game/session identity and output. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOutput: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Arcade game output received");
}
```

#### OnEnded(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report the end of a game session, not completion of the containing Lobby Story.

**Event fields:** Proposed: Player, game/session identity and end reason. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnEnded: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Arcade session ended");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

### CinterForgeMap

**File:** `Source/JavaScript/CinterForgeMap.js`

The current world’s Atlas manifestation. The Lobby Thing is `map`.

**Event handlers (3)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening the current-world Atlas through the physical Map. It is not a Terminal mode.

**Event fields:** Proposed: Player, Map identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Map opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report leaving the Map view. No world mutation is implied.

**Event fields:** Proposed: Player, Map identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Map closed");
}
```

#### OnPlaceSelected(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report selection of a named authored Place on the Map. Selection is not physical arrival and must not award exploration credit.

**Event fields:** Proposed: Player, Place. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnPlaceSelected: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Map place selected");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

### CinterForgeRack

**File:** `Source/JavaScript/CinterForgeRack.js`

Publication display and selection, not ownership. The Lobby Thing `magazine-rack` contains `graphic-novel`.

**Event handlers (3)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report browsing the Lobby magazine-rack display. Opening it does not grant ownership.

**Event fields:** Proposed: Player, Rack identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Magazine Rack opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing the publication display, not discarding the player's purchased novel.

**Event fields:** Proposed: Player, Rack identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Magazine Rack closed");
}
```

#### OnSelectNovel(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report selecting the displayed graphic-novel entry. Selecting is not a purchase; reuse trade and ownership checks where required.

**Event fields:** Proposed: Player, Rack and Novel identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnSelectNovel: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Rack novel selected");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

### CinterForgeNovel

**File:** `Source/JavaScript/CinterForgeNovel.js`

The Graphic Novel reading interface. The Lobby publication `graphic-novel` references `Data/Books/Lets-All-Go-to-the-Lobby.pdf` and its Markdown companion.

**Event handlers (3)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening the existing Graphic Novel reader, e.g. Let's All Go to the Lobby after authorized access.

**Event fields:** Proposed: Player, Novel identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Graphic Novel opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing the reader. Does not remove the publication or its ownership.

**Event fields:** Proposed: Player, Novel identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Graphic Novel closed");
}
```

#### OnPageChanged(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report navigating to another page in the existing reader. Page numbering and exact payload are not finalized; repeated page views are not automatic achievement awards.

**Event fields:** Proposed: Player, Novel, Page. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnPageChanged: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Graphic Novel page changed");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

**Earlier method design candidates — not runtime bindings**

These operations were discussed during design, but the current source does not declare or bind them. Signatures and result contracts are not finalized.

#### Open(Player, Novel)

**Status:** Earlier design candidate; unbound.

Open the authorized Graphic Novel reader.

**Lobby context:** The Lobby publication is graphic-novel.

#### Close(Player)

**Status:** Earlier design candidate; unbound.

Close the reader without changing ownership.

**Lobby context:** The Lobby publication is graphic-novel.

#### SetPage(Player, Page)

**Status:** Earlier design candidate; unbound.

Navigate the reader; page indexing remains to be defined.

**Lobby context:** The Lobby publication is graphic-novel.

### CinterForgeBinder

**File:** `Source/JavaScript/CinterForgeBinder.js`

Story-specific Card organization within the player’s personal Collection. The Lobby Thing is `binder`.

**Event handlers (5)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening a Story Binder within the player's personal Collection. The Lobby Binder organizes its six entity Cards and completion Card.

**Event fields:** Proposed: Player, Binder identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Binder opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing the Binder view. The durable Cards remain in the Collection.

**Event fields:** Proposed: Player, Binder identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Binder closed");
}
```

#### OnCardAdded(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a committed organization change when a Card is added to a Binder. It is distinct from earning the Card.

**Event fields:** Proposed: Player, Binder, Card. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnCardAdded: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Binder Card added");
}
```

#### OnCardRemoved(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report removal from a Binder, not necessarily deletion from the personal Collection. No achievement revocation is implied.

**Event fields:** Proposed: Player, Binder, Card. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnCardRemoved: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Binder Card removed");
}
```

#### OnSelectCard(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report selecting a Card within the Binder, such as the starting Gold Coin achievement Card.

**Event fields:** Proposed: Player, Binder, Card. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnSelectCard: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Binder Card selected");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

**Earlier method design candidates — not runtime bindings**

These operations were discussed during design, but the current source does not declare or bind them. Signatures and result contracts are not finalized.

#### Open(Event)

**Status:** Earlier design candidate; unbound.

Open the selected authorized Binder; the earlier sketch used Event, not a finalized parameter contract.

**Lobby context:** The Lobby Binder organizes the six entity achievements and completion Card.

#### Close(Event)

**Status:** Earlier design candidate; unbound.

Close the Binder view.

**Lobby context:** The Lobby Binder organizes the six entity achievements and completion Card.

#### SelectCard(Event)

**Status:** Earlier design candidate; unbound.

Select an authorized Card in the Binder.

**Lobby context:** The Lobby Binder organizes the six entity achievements and completion Card.

#### AddCard(Event)

**Status:** Earlier design candidate; unbound.

Organize an existing Card in a Binder; not an achievement award.

**Lobby context:** The Lobby Binder organizes the six entity achievements and completion Card.

#### RemoveCard(Event)

**Status:** Earlier design candidate; unbound.

Remove the organization link without silently destroying the personal Card.

**Lobby context:** The Lobby Binder organizes the six entity achievements and completion Card.

### CinterForgeCard

**File:** `Source/JavaScript/CinterForgeCard.js`

Individual achievements and their presentation. Lobby scoring and Card awards are derived from the existing semantic ledger, not the physical spendable Gold Coin.

**Event handlers (3)**

#### OnDiscovered(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report discovering an object/Card independently of a committed award. Do not replace the existing semantic achievement rules.

**Event fields:** Proposed: Player, Card or discovery identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnDiscovered: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Card discovered");
}
```

#### OnAwarded(Event)

**Status:** Implemented runtime path; installed/native acceptance still pending.

**When / behavior:** Emitted for a newly earned Card in a committed transition. The initial Gold Coin award may already exist at join, so this is not a complete historical list. Do not grant the same award again.

**Event fields:** Player, Card (existing nested record; nested keys retain their engine spelling, such as category and entity_id). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (not currently authored):**

```javascript
OnAwarded: function(Event)
{
    if (Event.Card.entity_id == "workstation")
    {
        CinterMinecraftAPI.RunCommand("say Arcade achievement earned");
    }
}
```

#### OnInspect(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report inspecting an individual Card from a Binder, Box or other authorized view. Viewing does not change ownership.

**Event fields:** Proposed: Player, Card. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnInspect: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Card inspected");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

**Earlier method design candidates — not runtime bindings**

These operations were discussed during design, but the current source does not declare or bind them. Signatures and result contracts are not finalized.

#### Award(Player, Card)

**Status:** Earlier design candidate; unbound.

Request an authorized Card award. The existing semantic achievement ledger must own validation and deduplication; no current public award binding.

**Lobby context:** The Lobby awards its Cards through the committed Inform-derived engine.

### CinterForgeBox

**File:** `Source/JavaScript/CinterForgeBox.js`

An access point to the entire personal Card Collection, not a separate world-local inventory. The Lobby Thing is `collection-box`.

**Event handlers (4)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening the Collection Box, an access point to the entire personal CinterForge Card Collection rather than world-local container storage.

**Event fields:** Proposed: Player, Box identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Collection Box opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing that access point. Personal Collection state must remain intact.

**Event fields:** Proposed: Player, Box identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Collection Box closed");
}
```

#### OnSelectBinder(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report choosing a Binder, including the Lobby Story Binder, from the personal Collection.

**Event fields:** Proposed: Player, Binder. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnSelectBinder: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Story Binder selected");
}
```

#### OnSelectCard(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report choosing an individual Card from the personal Collection. No physical item or achievement is awarded by selection.

**Event fields:** Proposed: Player, Card. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnSelectCard: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Collection Card selected");
}
```

**Methods**

No callable runtime method is currently bound for this object. Its editable handlers are the interface provided by the current template. Do not assume an `Open`, `Close`, `Award` or other operation exists merely because the corresponding event is declared.

### CinterForgeCamera

**File:** `Source/JavaScript/CinterForgeCamera.js`

Authored viewpoint selection, restoration and Java-only local screenshot capture. There is no current Lobby camera Thing or working camera adapter.

**Event handlers (3)**

#### OnView(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report entering an authored viewpoint. Java temporarily changes view/player state; Bedrock uses native facilities. No live framebuffer is available. Temporary movement should not credit Place exploration.

**Event fields:** Proposed: Player, World, Camera, optional latest captured Image. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnView: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Camera viewing started");
}
```

#### OnExit(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report leaving the camera and restoring normal view. Recovery must also cover failure/disconnect; do not use this as the only restoration mechanism.

**Event fields:** Proposed: Player, World, Camera. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnExit: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Camera viewing ended");
}
```

#### OnScreenshot(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a complete local Java screenshot received by Terminal, even outside a camera session. It is not a confirmed Portfolio addition. No Bedrock screenshot watcher.

**Event fields:** Proposed: Player, World, Image and known capture metadata; Java only. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnScreenshot: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby screenshot received");
}
```

**Methods**

#### View(Player, Camera)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: intended owner/viewer. Camera: authored viewpoint ID.

**Behavior / return / constraints:** Request camera viewing, preserving normal Java position/dimension/orientation/game mode; use native Bedrock viewpoint where supported. Return and failure contract pending.

**Lobby usage:** Illustrative viewpoint ID, not an existing Lobby camera binding.

**Proposed usage (not callable yet):**

```javascript
CinterForgeCamera.View(Event.Player, "lobby-camera");
```

#### Exit(Player)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: current camera viewer.

**Behavior / return / constraints:** Request restoration of the saved normal view. Return contract and recovery handling pending.

**Lobby usage:** A future Lobby camera exit button could call this.

**Proposed usage (not callable yet):**

```javascript
CinterForgeCamera.Exit(Event.Player);
```

#### GetImage(Player, Camera)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player and authored Camera identity.

**Behavior / return / constraints:** Retrieve the most recent authorized captured image reference, not live pixels. Return type and missing-image handling pending.

**Lobby usage:** Illustrative viewpoint; no current Lobby camera capture.

**Proposed usage (not callable yet):**

```javascript
var Image = CinterForgeCamera.GetImage(Event.Player, "lobby-camera");
```

### CinterForgePortfolio

**File:** `Source/JavaScript/CinterForgePortfolio.js`

The personal photo and Graphic Novel library backed by the existing Java world Portfolio website; offline conversion to native Bedrock Portfolio is planned. Separate from the Card Collection.

**Event handlers (8)**

#### OnOpen(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening the player's Portfolio of photos and Graphic Novels. Reuse the existing web Portfolio; this SDK event is not currently emitted.

**Event fields:** Proposed: Player, World. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnOpen: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Portfolio opened");
}
```

#### OnClose(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report closing the Portfolio view; contents and ownership persist.

**Event fields:** Proposed: Player, World. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Portfolio closed");
}
```

#### OnPhotoAdded(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a committed, nonduplicate photo entry from Java screenshot ingestion, SDK addition or website upload. Use it for photography objectives, not capture alone.

**Event fields:** Proposed: Player, Photo, Image and known metadata. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnPhotoAdded: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Lobby Portfolio photo added");
}
```

#### OnPhotoRemoved(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a committed removal from the owner's Portfolio. Do not erase another player's entry or the original client screenshot.

**Event fields:** Proposed: Player, Photo identity. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnPhotoRemoved: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Portfolio photo removed");
}
```

#### OnPhotoViewed(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening an existing photograph for viewing, without changing ownership.

**Event fields:** Proposed: Player, Photo, Image. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnPhotoViewed: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Portfolio photo viewed");
}
```

#### OnNovelAdded(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report a committed nonduplicate Graphic Novel entry. The Lobby purchase is a natural source after the binding exists; no duplicate award or copy of shared assets.

**Event fields:** Proposed: Player, Novel (stable publication identity). In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnNovelAdded: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Portfolio novel added");
}
```

#### OnNovelRemoved(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report removal of the owner's entry, not deletion of authored publication assets, Rack merchandise or another owner's entry.

**Event fields:** Proposed: Player, Novel. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnNovelRemoved: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Portfolio novel removed");
}
```

#### OnNovelViewed(Event)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**When / behavior:** Would report opening a Graphic Novel through Portfolio. Subsequent pages belong to Novel.OnPageChanged.

**Event fields:** Proposed: Player, Novel. In addition to common fields where applicable.

**Return:** No callback result is consumed; use supported methods for operations. Handlers are synchronous.

**Illustrative Lobby example (future delivery):**

```javascript
OnNovelViewed: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Portfolio novel viewed");
}
```

**Methods**

#### Open(Player)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: authenticated owner/viewer.

**Behavior / return / constraints:** Request the existing Portfolio UI with photos and novels. Return contract pending.

**Lobby usage:** A future Lobby interaction could open the player's library.

**Proposed usage (not callable yet):**

```javascript
CinterForgePortfolio.Open(Event.Player);
```

#### AddPhoto(Player, Image, Caption)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner; Image: runtime-managed image reference; Caption: authored/user description.

**Behavior / return / constraints:** Import through the existing authoritative Java Portfolio path, deduplicating and preserving owner. OnPhotoAdded follows a committed addition only. Exact return and image-reference format pending.

**Lobby usage:** Future OnScreenshot integration; avoid adding again if ingestion already committed the entry.

**Proposed usage (not callable yet):**

```javascript
CinterForgePortfolio.AddPhoto(Event.Player, Event.Image, "The Lobby");
```

#### RemovePhoto(Player, ID)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner; ID: stable photo identity.

**Behavior / return / constraints:** Remove an authorized Portfolio entry without deleting the original client screenshot. OnPhotoRemoved after commit; return contract pending.

**Lobby usage:** PhotoID must be an owned entry selected by the player, not an arbitrary file path.

**Proposed usage (not callable yet):**

```javascript
CinterForgePortfolio.RemovePhoto(Event.Player, PhotoID);
```

#### GetPhoto(Player, ID)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner/viewer; ID: stable photo identity.

**Behavior / return / constraints:** Retrieve authorized image reference and metadata; result shape and missing-entry behavior pending.

**Lobby usage:** A future Lobby photo viewer can read a selected entry.

**Proposed usage (not callable yet):**

```javascript
var Photo = CinterForgePortfolio.GetPhoto(Event.Player, PhotoID);
```

#### GetPhotos(Player)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner.

**Behavior / return / constraints:** List authorized photo entries; result shape, ordering and paging pending.

**Lobby usage:** A future Lobby photo assignment can inspect the library without copying images.

**Proposed usage (not callable yet):**

```javascript
var Photos = CinterForgePortfolio.GetPhotos(Event.Player);
```

#### AddNovel(Player, Novel)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner; Novel: stable publication ID.

**Behavior / return / constraints:** Add an authorized reference once; preserve identity/page order and emit OnNovelAdded only after commit. Does not itself purchase merchandise. Return contract pending.

**Lobby usage:** Future use in Trade.OnCompleted after checking Event.Item == "graphic-novel". The Lobby's current trade event exposes Item, not Novel.

**Proposed usage (not callable yet):**

```javascript
CinterForgePortfolio.AddNovel(Event.Player, "graphic-novel");
```

#### RemoveNovel(Player, Novel)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner; Novel: stable publication ID.

**Behavior / return / constraints:** Remove only the owner's Portfolio entry. Does not delete the PDF, Rack entry or other owners. OnNovelRemoved after commit; return pending.

**Lobby usage:** Future explicit removal of the Lobby publication from the personal library.

**Proposed usage (not callable yet):**

```javascript
CinterForgePortfolio.RemoveNovel(Event.Player, "graphic-novel");
```

#### GetNovel(Player, Novel)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner/viewer; Novel: stable publication ID.

**Behavior / return / constraints:** Retrieve authorized publication reference and page metadata. Use existing reader; exact return and absent-entry contract pending.

**Lobby usage:** Future retrieval of the purchased Lobby publication.

**Proposed usage (not callable yet):**

```javascript
var Novel = CinterForgePortfolio.GetNovel(Event.Player, "graphic-novel");
```

#### GetNovels(Player)

**Status:** Reserved handler or planned method; native delivery/binding is not implemented. Example is design-only.

**Parameters:** Player: owner.

**Behavior / return / constraints:** List authorized publications, preserving stable identity. Result schema and ordering pending.

**Lobby usage:** Future Lobby Portfolio library display.

**Proposed usage (not callable yet):**

```javascript
var Novels = CinterForgePortfolio.GetNovels(Event.Player);
```

### CinterForgeDialog

**File:** `Source/JavaScript/CinterForgeDialog.js`

**Status:** Java authored JSON discovery, `Open`, `Close`, `Update`, five managed event routes and Lobby Talk/Trade integration are implemented. Fixture tests cover native command generation, typed input, replacement and one-use actions; live Minecraft 26.3 acceptance and real embedded dialogue execution remain pending. The installed dialogue loader now resolves `Tools/Dialogue`, not its parent `Tools`. Bedrock retains its existing native NPC forms; generic Java-to-Bedrock dialog conversion and the Code visual preview remain pending. This chapter describes both the native schema and the narrower managed SDK support.

Dialogs are modal: use them when players must select an action, read a longer message, type a response, or navigate between Talk and Trade. The client decides overall positioning, scrolling, font metrics, and scaling. A dialog is not an HTML page, custom inventory container, or arbitrary pixel canvas. An existing resource pack may supply item models and font glyphs. An item's element dimensions are not a request to scale its rendered inventory model to that size.

#### Screenshot gallery — author-supplied images

> **SCREENSHOT PLACEHOLDER: Java — Lobby Talk dialog.** Insert an in-game image of Cinter, message input and navigation buttons here.
<!-- Screenshot filename: Images/Lobby-Dialog-Talk-Java.png; alt text: Lobby Talk in Java. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Java — Lobby Trade dialog.** Insert the merchant-style interface with currency and merchandise models.
<!-- Screenshot filename: Images/Lobby-Dialog-Trade-Java.png; alt text: Lobby Trade in Java. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Java — control gallery.** Insert a native dialog with a text box, checkbox, option selector, slider and button.
<!-- Screenshot filename: Images/Dialog-Controls-Java.png; alt text: Native Java dialog controls. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Bedrock — converted Talk/Trade.** Insert actual Bedrock screenshots after native conversion is implemented.
<!-- Screenshot filename: Images/Lobby-Dialog-Bedrock.png; alt text: Lobby dialogs in Bedrock. Add a Markdown image reference after capture. -->

Put the PNG files in an `Images` folder next to this document and insert a Markdown image reference using the filename in the corresponding comment. The placeholders intentionally do not reference nonexistent image files in the rendered documentation.

#### OnOpen(Event)

**Java binding.** Sent after submitting the native show command. Fields: `Player`, `Dialog`, `Person` (when associated with an NPC). This is not proof that the client rendered or the player read the dialog.

```javascript
OnOpen: function(Event)
{
    if (Event.Dialog == "talk")
    {
        CinterMinecraftAPI.RunCommand("say Talk opened");
    }
},
```

#### OnClose(Event)

**Java binding.** Observable dismissal or replacement. Fields: `Player`, `Dialog`, `Person`, `Reason` (for example `Action`, `Closed`, `Replaced`, `OutOfRange`). A Java client closing an arbitrary dialog with Escape is not necessarily observable. Do not depend on this event for mandatory transactions or cleanup.

```javascript
OnClose: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Dialog closed");
},
```

#### OnAction(Event)

**Java binding.** Notification for a managed custom button. Fields: `Player`, `Dialog`, `Person`, `Action` (original authored namespaced ID), `Inputs` (validated controls), `Data` (server-retained authored additions or payload). Treat the submitted action as a request, not permission to buy an item or execute an arbitrary command. A native navigation action may not contact the host at all.

```javascript
OnAction: function(Event)
{
    if (Event.Dialog == "talk" && Event.Action == "cinterforge:dialog/trade")
    {
        CinterForgeDialog.Open(Event.Player, "trade");
    }
},
```

#### OnSubmit(Event)

**Java binding.** Called after `OnAction` for a non-exit dynamic custom button with input controls. `Inputs` is a typed map keyed by native control `key` strings. For Lobby Talk, `Inputs.message` is player text, not a command string. The adapter must validate input against the offered dialog instance and identify the authenticated player before notifying author code.

```javascript
OnSubmit: function(Event)
{
    if (Event.Dialog == "talk" && Event.Action == "cinterforge:npc/talk")
    {
        // Event.Inputs.message is conversation input.
        // The native dispatch routes it through the existing Conversation
        // transaction owner, not through string-interpolated Minecraft commands.
    }
},
```

#### OnCancel(Event)

**Java binding.** Notification for a managed explicit exit action, with `Player`, `Dialog`, `Person`, `Reason` (`Exit`). Do not treat the absence of this callback as evidence that an interface is still open.

```javascript
OnCancel: function(Event)
{
    CinterMinecraftAPI.RunCommand("say Dialog cancelled");
},
```

#### Open(Player, Dialog, Values)

**Java binding.** `Player` must be the active native recipient. `Dialog` is the path relative to `Source/Dialogs/` without `.json`. Optional `Values` is a map of display-only substitutions. The runtime resolves the accepted definition, binds single-use actions and queues presentation. Opening replaces a previous managed dialog. No synchronous UI result. Example: `CinterForgeDialog.Open(Event.Player, "talk");`.

#### Close(Player)

**Java binding.** Dismiss the addressed player's active managed dialog using `dialog clear`. Revokes its outstanding buttons. No synchronous return value; no effect if no managed view exists. Example: `CinterForgeDialog.Close(Event.Player);`.

#### Update(Player, Dialog, Values)

**Java binding.** Replace the addressed dialog, optionally with new display bindings. Unsent input is not guaranteed to survive. Outstanding tickets from the old view are revoked. No synchronous return value. Example: `CinterForgeDialog.Update(Event.Player, "trade");`.

#### Native Java JSON authoring

Use the native schema, not a CinterForge layout DSL. In a Java data pack the registered definition belongs in `data/<namespace>/dialog/<name>.json`. The SDK discovers `Source/Dialogs/<name>.json` recursively in the bound Story and includes accepted JSON in its live script revision. It sends inline native definitions, so these files need no registration in a data pack. An inline dialog can also be supplied to `dialog show`. The native command `dialog clear` dismisses dialogs. A direct `RunCommand` is available in Java for testing a registered dialog; this does not wire its actions to the managed SDK events.

```javascript
CinterMinecraftAPI.RunCommand("dialog show @a cinterforge:talk");
```

Use an authorized named recipient in production rather than broadcasting a private conversation. Field names, identifiers and constraints below follow the native Java dialog contract introduced in 1.21.6; 26.3 is our target. Native schema changes must be checked against the installed Minecraft release. Official references: [Java Edition 1.21.6 — dialogs and text components](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-6), [Java Edition 26.3 changes](https://www.minecraft.net/en-us/article/minecraft-java-edition-26-3), [Minecraft Wiki — Dialog](https://minecraft.wiki/w/Dialog). Schema identifiers are reproduced as code, not a new SDK vocabulary.

##### Root properties — common to dialog types

| Property | Type / default | Use |
| --- | --- | --- |
| `type` | Registry ID; required | Choose one of the native dialog layouts listed below. |
| `title` | Text component; required | Heading displayed on the dialog. |
| `external_title` | Text component; defaults to title | Name used by another interface to open this dialog. |
| `body` | Element or array; optional | Ordered content such as messages and item previews. |
| `inputs` | Array; optional | Ordered input controls. Each key should be unique. |
| `can_close_with_escape` | Boolean; true | Permit Escape dismissal. Ensure a usable exit even when false. |
| `pause` | Boolean; true | Pause in singleplayer; does not pause a multiplayer server. |
| `after_action` | `close`, `none`, `wait_for_response`; default `close` | Choose what the client does following activation. Use `none` only with `pause: false`; `wait_for_response` is intended for a server reply/replacement and has a native escape path after a delay. |

The implemented Lobby uses `pause: false`, `after_action: "close"`; the server opens a fresh screen with the reply or updated balance. Managed custom actions cannot use `none`. Prefer `close` for generic actions unless the handler explicitly replaces the screen; waiting without a response is not a supported interaction pattern.

##### Layout types

| Type | Additional properties | Lobby use |
| --- | --- | --- |
| `minecraft:notice` | `action` (optional button; native OK default) | Welcome or completion notice. |
| `minecraft:confirmation` | `yes`, `no` (both button definitions) | Ask whether to purchase a Graphic Novel. |
| `minecraft:multi_action` | `actions` (nonempty button array), `exit_action` (optional button), `columns` (positive integer, 2 by default) | Talk/Trade navigation and purchase selection. |
| `minecraft:server_links` | `exit_action`, `columns` (2), `button_width` (1–1024, 150) | Server-supplied links, not a custom merchandise list. |
| `minecraft:dialog_list` | `dialogs` (native reference, inline dialog, list or tag), `exit_action`, `columns` (2), `button_width` (1–1024, 150) | Menu leading to multiple registered dialogs. |

Button columns are a native wrapping arrangement for action buttons, not arbitrary nested grids. The footer/exit handling is determined by the selected type. For confirmation the negative choice is the exit action; for notice it is the main action. For multi-action and list-like screens the optional `exit_action` is the designated exit action. The client may also provide its own warning or navigation controls.

##### Body control: `minecraft:plain_message`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:plain_message` |
| `contents` | Text component, required |
| `width` | Integer 1–1024; 200 |

Displays wrapped text with native component styling. Example:

```json
{"type":"minecraft:plain_message","contents":{"text":"Welcome to the Lobby!","color":"gold","bold":true},"width":280}
```

##### Body control: `minecraft:item`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:item` |
| `item` | Native item stack; required (item `id`, optional `count` and item `components` according to the target version) |
| `description` | Optional text component or object containing `contents` and optional `width` (1–1024, default 200) |
| `show_decorations` | Boolean; true (native count/damage overlay) |
| `show_tooltip` | Boolean; true |
| `width` | Integer 1–256; 16 |
| `height` | Integer 1–256; 16 |

Example using a vanilla item purely to illustrate the control. The real Lobby uses its existing Gold Coin/Popcorn/Novel resource-pack bindings, not this substitute.

```json
{"type":"minecraft:item","item":{"id":"minecraft:gold_ingot","count":1},"description":{"contents":"1 Gold Coin","width":160},"show_decorations":false,"show_tooltip":true,"width":32,"height":32}
```

##### Shared input properties

Every input has `type` (native control ID) and `key` (letters, digits and underscore; required). The key is a stable identifier, not a displayed label. Inputs are submitted by an action. Local edits are not automatically streamed to the server. Use unique keys that cannot collide with reserved transport metadata.

##### Input control: `minecraft:text`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:text` |
| `key` | String; required |
| `label` | Text component; required |
| `width` | Integer 1–1024; 200 |
| `label_visible` | Boolean; true |
| `initial` | String; empty |
| `max_length` | Positive integer; 32 |
| `multiline` | Optional object. Presence enables multiple lines. |
| `multiline.max_lines` | Optional positive integer |
| `multiline.height` | Optional integer 1–512. If omitted, native sizing uses max_lines when available, otherwise a four-line default. |

The native custom action sends a string. The existing Lobby Talk input uses a single line and a 160-character limit. Never concatenate this text into a server command.

```json
{"type":"minecraft:text","key":"message","label":"Say something","width":280,"max_length":160}
```

##### Input control: `minecraft:boolean`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:boolean` |
| `key` | String; required |
| `label` | Text component; required |
| `initial` | Boolean; false |
| `on_true` | String; `"true"` for macro substitution |
| `on_false` | String; `"false"` for macro substitution |

A native custom-action payload carries a boolean-like byte tag, not the custom macro strings. Example for a future preference checkbox:

```json
{"type":"minecraft:boolean","key":"show_prices","label":"Show prices","initial":true}
```

##### Input control: `minecraft:single_option`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:single_option` |
| `key` | String; required |
| `label` | Text component; required |
| `label_visible` | Boolean; true |
| `width` | Integer 1–1024; 200 |
| `options` | Nonempty list of strings or option objects |
| `options[].id` | String; stable value |
| `options[].display` | Optional text component; ID when omitted |
| `options[].initial` | Optional boolean; at most one initial option |

The button cycles through available entries. Submission uses the selected option's ID, not its displayed label. The server must check that the ID was actually offered.

```json
{"type":"minecraft:single_option","key":"item","label":"Merchandise","options":[{"id":"popcorn","display":"Popcorn","initial":true},{"id":"graphic-novel","display":"Graphic Novel"}]}
```

##### Input control: `minecraft:number_range`

| Property | Type / default |
| --- | --- |
| `type` | `minecraft:number_range` |
| `key` | String; required |
| `label` | Text component; required |
| `label_format` | Translation key; `options.generic_value` |
| `width` | Integer 1–1024; 200 |
| `start` | Numeric minimum; required |
| `end` | Numeric maximum; required |
| `initial` | Numeric initial value; midpoint if omitted |
| `step` | Optional positive numeric increment |

This is a slider, not a text quantity field. The label format combines the label and the current value. Native custom actions carry a float tag. An eventual merchant quantity control must enforce authoritative limits on the server; the current Lobby rules allow a one-time purchase, so a quantity slider is an illustrative control rather than a change to gameplay.

```json
{"type":"minecraft:number_range","key":"volume","label":"Arcade volume","start":0,"end":100,"initial":50,"step":5}
```

##### Buttons and action properties

| Property | Type / default |
| --- | --- |
| `label` | Text component; required |
| `tooltip` | Optional text component |
| `width` | Integer 1–1024; 150 |
| `action` | Optional native action object |
| `action.type` | Native action ID when action is present |

Static actions use the native text-component click-event structure with `type` in place of `action`. Relevant action types and arguments:

| Action type | Specific properties / caution |
| --- | --- |
| `minecraft:show_dialog` | `dialog`: native registered ID or inline definition; local navigation may bypass host events. |
| `minecraft:custom` | `id`, optional `payload`: native custom event; no implicit authenticated SDK session. |
| `minecraft:open_url` | `url`: HTTP(S) destination; client confirmation/security applies. |
| `minecraft:run_command` | `command`: client requests command execution; permissions and confirmation apply. Do not use for purchases. |
| `minecraft:suggest_command` | `command`: suggest command to the client; does not constitute server authorization. |
| `minecraft:copy_to_clipboard` | `value`: text for clipboard. |
| `minecraft:change_page` | `page`: positive page number, primarily meaningful for book context. |
| `minecraft:dynamic/run_command` | `template`: command macro with `$(key)` substitutions. Do not accept raw player-entered commands. |
| `minecraft:dynamic/custom` | `id`: namespaced ID; `additions`: optional static compound merged with submitted input values. This is the intended SDK submission transport. |

`open_file` is not a native dialog action. Client-local actions need not emit SDK callbacks. Native text components have their own click/hover actions and are not a substitute for verified SDK event routing. Managed custom buttons are rewritten to random single-use IDs; authored action data remains on the host. The host checks active recipient, five-minute expiry, offered input schema, NPC proximity and offered purchase. The vanilla log does not include sender identity: tickets are bearer capabilities, not independent proof of the sender. Do not use them as a substitute for server-side transaction authorization.

##### Managed authoring contract

The initial managed adapter supports `notice`, `confirmation` and `multi_action`, with text, boolean, single-option and number-range inputs. `server_links` and `dialog_list` above describe native Minecraft, but are not accepted as managed top-level layouts yet. Native message and item body definitions pass through to the client. The host validates managed input/action structure; Minecraft remains the authority for complete native codec validation. Local native actions may bypass SDK callbacks. Prefer managed custom actions for gameplay.

Use `${Name}`-style placeholders in displayed text only. Keys may contain letters, digits, underscores or hyphens (1–64 characters); values are strings or numbers (up to 1200 characters as text, at most 64 bindings). Missing bindings render empty text. No interpolation into item stacks, actions, payloads, commands or identifiers. Files are limited to 64 KiB each, 128 definitions and 2 MiB of total JSON source. Native dialog commands are limited to 65,536 characters by the host.

For NPC dialogs the host fills `Name`, `Description`, `Reply`, `Balance`, `Currency`, `Name_<item-id>` and `Price_<item-id>` from the selected person, offered catalog and committed Story inventory. Physical inventory and purchase rules are still validated by the existing transaction engine. The balance is semantic state, not a separate currency ledger.

##### Actual Lobby Talk definition

`Source/Dialogs/talk.json`:

```json
{
    "type": "minecraft:multi_action",
    "title": {
        "text": "${Name} — Lobby Vendor",
        "color": "gold",
        "bold": true
    },
    "pause": false,
    "after_action": "close",
    "columns": 2,
    "can_close_with_escape": true,
    "exit_action": {
        "label": "Done",
        "width": 135,
        "action": {
            "type": "minecraft:dynamic/custom",
            "id": "cinterforge:dialog/close"
        }
    },
    "body": [
        {
            "type": "minecraft:plain_message",
            "contents": {
                "text": "${Description}",
                "color": "gray"
            },
            "width": 280
        },
        {
            "type": "minecraft:plain_message",
            "contents": {
                "text": "${Reply}",
                "color": "white"
            },
            "width": 280
        }
    ],
    "inputs": [
        {
            "type": "minecraft:text",
            "key": "message",
            "label": "Say something",
            "width": 280,
            "max_length": 160
        }
    ],
    "actions": [
        {
            "label": "Send",
            "width": 135,
            "action": {
                "type": "minecraft:dynamic/custom",
                "id": "cinterforge:npc/talk"
            }
        },
        {
            "label": "Trade",
            "width": 135,
            "action": {
                "type": "minecraft:dynamic/custom",
                "id": "cinterforge:dialog/trade"
            }
        }
    ]
}
```

##### Actual Lobby Trade definition

`Source/Dialogs/trade.json`:

```json
{
    "type": "minecraft:multi_action",
    "title": {
        "text": "${Name} — Lobby Vendor",
        "color": "gold",
        "bold": true
    },
    "pause": false,
    "after_action": "close",
    "columns": 2,
    "can_close_with_escape": true,
    "exit_action": {
        "label": "Done",
        "width": 135,
        "action": {
            "type": "minecraft:dynamic/custom",
            "id": "cinterforge:dialog/close"
        }
    },
    "body": [
        {
            "type": "minecraft:plain_message",
            "contents": {
                "text": "Your balance: ${Balance} ${Currency}",
                "color": "gold"
            },
            "width": 280
        },
        {
            "type": "minecraft:item",
            "item": {
                "id": "minecraft:gold_nugget",
                "count": 1,
                "components": {
                    "minecraft:item_model": "cinterforge:story/gold_coin"
                }
            },
            "description": {
                "contents": {
                    "text": "Gold Coin",
                    "color": "gold"
                },
                "width": 190
            },
            "show_decorations": false,
            "show_tooltip": true,
            "width": 32,
            "height": 32
        },
        {
            "type": "minecraft:item",
            "item": {
                "id": "minecraft:paper",
                "count": 1,
                "components": {
                    "minecraft:item_model": "cinterforge:story/popcorn"
                }
            },
            "description": {
                "contents": {
                    "text": "${Name_popcorn} — ${Price_popcorn} ${Currency}",
                    "color": "white"
                },
                "width": 190
            },
            "show_decorations": false,
            "show_tooltip": true,
            "width": 32,
            "height": 32
        },
        {
            "type": "minecraft:item",
            "item": {
                "id": "minecraft:written_book",
                "count": 1,
                "components": {
                    "minecraft:item_model": "cinterforge:graphic_novel"
                }
            },
            "description": {
                "contents": {
                    "text": "${Name_graphic-novel} — ${Price_graphic-novel} ${Currency}",
                    "color": "white"
                },
                "width": 190
            },
            "show_decorations": false,
            "show_tooltip": true,
            "width": 32,
            "height": 32
        },
        {
            "type": "minecraft:plain_message",
            "contents": {
                "text": "${Reply}",
                "color": "yellow"
            },
            "width": 280
        }
    ],
    "actions": [
        {
            "label": "Buy Popcorn",
            "width": 135,
            "action": {
                "type": "minecraft:dynamic/custom",
                "id": "cinterforge:npc/buy",
                "additions": {
                    "item": "popcorn"
                }
            }
        },
        {
            "label": "Buy Graphic Novel",
            "width": 135,
            "action": {
                "type": "minecraft:dynamic/custom",
                "id": "cinterforge:npc/buy",
                "additions": {
                    "item": "graphic-novel"
                }
            }
        },
        {
            "label": "Talk",
            "width": 135,
            "action": {
                "type": "minecraft:dynamic/custom",
                "id": "cinterforge:dialog/talk"
            }
        }
    ]
}
```

##### Author-controlled navigation and native transactions

The Lobby's `CinterForgeConversation.OnStarted` requests the existing semantic talking action; `CinterForgeCharacter.OnInteract` opens `talk` on Java after the native encounter and menu have been initialized. The `CinterForgeDialog.OnAction` handler navigates between `talk` and `trade`. Reserved semantic action IDs `cinterforge:npc/talk` and `cinterforge:npc/buy` route to the existing Conversation and Trade input handlers. Talk passes the validated `message` control; Buy uses the server-retained `Data.item`. A successful reply or purchase refreshes the view unless an author handler already replaced it. Native score and Card updates remain owned by the committed Story transaction.

> **SCREENSHOT PLACEHOLDER: Java — Cinter's response after Send.** Capture actual dialogue output and both navigation buttons.
<!-- Screenshot filename: Images/Lobby-Talk-Reply-Java.png; alt text: Cinter replies to the player. -->

> **SCREENSHOT PLACEHOLDER: Java — Trade after purchase.** Capture the changed balance and purchase response.
<!-- Screenshot filename: Images/Lobby-Trade-Purchased-Java.png; alt text: Trade after a completed purchase. -->

##### Live acceptance checklist

Start the rebuilt Java host with the editable Lobby bound. Right-click Cinter, enter a message, press Send, confirm a real reply. Switch to Trade, check the Gold Coin, Popcorn and Novel previews and balance; purchase with sufficient coins and confirm score, inventory and refreshed balance. Return to Talk, close explicitly, and verify an expired/replaced action cannot charge twice. With Java still running, change a dialog title or text and Build and Run; reopen the dialog and confirm the accepted revision. Use a fresh test player/world for first-time purchases if the original player already completed them. Test multiplayer isolation separately. No Setup should be required by installed conversation execution.

##### Bedrock mapping and Code preview — planned

- Message/item description → native labels and, where supported, corresponding pack image.
- Text → native text field; checkbox → toggle; single-option → dropdown or choice button; range → slider; action → native button callback.
- Navigation and submission → host-routed action with the same semantic ID. No execution of Java command macros on Bedrock without explicit supported translation.
- The native Bedrock forms and newer Data-Driven UI have different layout and lifecycle semantics. Do not promise pixel-identical rendering or unsupported live updates. Test the actual installed Bedrock API version.
- Preview a native JSON definition in an isolated Code editor; show controls, item assets, Java versus Bedrock differences and sample event data. Do not connect preview clicks to live commands or purchases. Preview and converter are pending.

### CinterForgeScoreboard

**File:** `Source/JavaScript/CinterForgeScoreboard.js`

**Status:** Eight methods and `OnRefresh` are bound in the shared SDK context. Native command generation and Lobby event routing are tested in fixtures. The rich Java sidebar must still be accepted in the actual Minecraft 26.3 client. Bedrock retains the previous native `cf_story` numeric scoreboard; the rich sidebar methods explicitly reject Bedrock until an equivalent adapter is available. The Code visual preview and a separate authored scoreboard JSON editor are pending.

Use this object as a persistent non-modal text HUD. It owns the shared display objective `cf_hud`. The existing Story transaction engine and the `cf_story` projection are separate; changing a HUD value cannot award points, alter inventory, or complete a Story. No NBT/save-file mutation occurs; all changes use native Java scoreboard commands.

#### Screenshot gallery — author-supplied images

> **SCREENSHOT PLACEHOLDER: Lobby scoreboard at join.** Insert the gold title, colored instructions, product prices and player score rows.
<!-- Screenshot filename: Images/Lobby-Scoreboard-Join-Java.png; alt text: Lobby scoreboard at join. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Lobby scoreboard after a purchase.** Insert a screenshot showing the committed score update while remaining in gameplay.
<!-- Screenshot filename: Images/Lobby-Scoreboard-Progress-Java.png; alt text: Lobby scoreboard after a purchase. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Styled scoreboard reference.** Insert your preferred in-game scoreboard design demonstrating different colors, headings, spacing, separators, values and glyphs.
<!-- Screenshot filename: Images/Scoreboard-Style-Reference.png; alt text: Styled scoreboard reference. Add a Markdown image reference after capture. -->

> **SCREENSHOT PLACEHOLDER: Bedrock scoreboard.** Insert the native fallback now and replace/add the converted HUD when implemented.
<!-- Screenshot filename: Images/Lobby-Scoreboard-Bedrock.png; alt text: Bedrock scoreboard. Add a Markdown image reference after capture. -->

#### Layout, styling and limits

| Feature | Java SDK behavior |
| --- | --- |
| Title | Native text component. |
| Rows | Numbered 1–15 in authored order; unset rows consume no space. |
| Left column | Native text component, independent of its order value. |
| Right column | Optional fixed component; omitted/null hides the underlying number. |
| Blank separator | Set a row to a space and omit its value. |
| Text | Plain strings, styled objects and native component arrays. |
| Colors | Native named colors or `#RRGGBB`. |
| Styles | Native `bold`, `italic`, `underlined`, `strikethrough`, `obfuscated` flags. |
| Mixed styles | Component `extra` or a component array. |
| Font/glyph | Native `font` resource identifier; corresponding resource pack must be installed. |
| Public player scores | Additional named score rows, below the authored rows. |
| Background / position | Native sidebar rendering; no arbitrary coordinates, widths, or background images. |
| Interaction | Read-only visual presentation, not clickable buttons or text fields. Use Dialog for interaction. |

The native Java renderer displays at most **15 entries total**, including public score rows. Rows and player scores are not two separate 15-row lists. Author `SetLine(1, ...)` through `SetLine(15, ...)` for a full static HUD, or leave room for public player scores. An empty/removed row does not reserve vertical space; use a space for a deliberate blank. The HUD is global to the normal sidebar display slot. Do not put a player's private balance, quest state, or private inventory there in multiplayer. Vanilla Java has limited team-colored sidebar slots, not an unrestricted per-player HUD; this SDK does not allocate team slots, change team membership or simulate individual sidebars. Bedrock's normal sidebar cannot hide the order number or independently format it like Java. The rich generic conversion remains pending.

Native text components are passed to Minecraft as serialized component data; the SDK does not implement its own text renderer. Minecraft owns the supported component schema, fonts, atlas sprites and localization. The methods accept a string, object or array; they impose a serialized size limit of 1400 characters per component, not a guarantee that arbitrary objects will pass Minecraft's native validation. Use simple literal text styles for portable authoring. Dynamic selectors, NBT, score and translation components depend on Minecraft's component-resolution context. No interactive behavior should be inferred from a click or hover property in sidebar text.

| Common component property | Use |
| --- | --- |
| `text` | Literal display string. |
| `color` | Named color (`gold`, `aqua`, `green`, etc.) or hex RGB. |
| `bold`, `italic`, `underlined`, `strikethrough`, `obfuscated` | Independent boolean styles. |
| `font` | Optional namespaced resource-pack font. |
| `extra` | Additional components, preserving style inheritance. |
| `translate`, `with`, `fallback` | Native translation component and arguments; not plain-text fields. |

Example: independently style the label and its value, or use several colors on one line.

```javascript
CinterForgeScoreboard.SetLine(1,
{
    text: "Popcorn",
    color: "yellow",
    extra: [{text: "  (available)", color: "green"}]
},
{
    text: "1 Coin",
    color: "gold"
});
```

Further references: [Java scoreboard command format](https://minecraft.wiki/w/Commands/scoreboard), [Java text component format](https://minecraft.wiki/w/Text_component_format), [Mojang — native number formatting](https://www.minecraft.net/en-us/article/minecraft-snapshot-23w46a), [Bedrock scoreboard command](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands/scoreboard?view=minecraft-bedrock-stable).

#### OnRefresh(Event)

**Routed.** Called once when the bound native owner starts and again after a changed, successfully loaded script revision. Rebuild authored presentation from the new code. Common fields: `Story`, `Edition`, `Player` (null), `Type` (`OnRefresh`). `Reason` is `Started` or `Reload`. `Players` is an ordered array of `{Player, Score}` for currently active sessions whose committed state is available. Only public score values are provided; no private inventory is included. It is not a periodic render tick. Ordinary committed changes are delivered by the existing `Player.OnJoin`, `Player.OnLeave` and `Story.OnScoreChanged` handlers. The runtime reload success is distinct from client rendering success; event failures are logged by the host.

Actual Lobby excerpt (see the full authored `Source/JavaScript/CinterForgeScoreboard.js`):

```javascript
OnRefresh: function(Event)
{
    if (Event.Edition != "java")
    {
        return;
    }

    CinterForgeScoreboard.Clear();
    CinterForgeScoreboard.SetTitle({text: "THE LOBBY", color: "gold", bold: true});
    CinterForgeScoreboard.SetLine(1, {text: "Let's all go to the Lobby!", color: "yellow"});
    CinterForgeScoreboard.SetLine(2, " ");
    CinterForgeScoreboard.SetLine(3, {text: "Meet Cinter", color: "aqua"});
    CinterForgeScoreboard.SetLine(4, {text: "Discover the Arcade", color: "aqua"});
    CinterForgeScoreboard.SetLine(5, {text: "Popcorn", color: "white"}, {text: "1 Coin", color: "gold"});
    CinterForgeScoreboard.SetLine(6, {text: "Graphic Novel", color: "white"}, {text: "1 Coin", color: "gold"});
    CinterForgeScoreboard.SetLine(7, " ");
    CinterForgeScoreboard.SetLine(8, {text: "PLAYER SCORES", color: "green", bold: true}, {text: "/ 6", color: "gray"});
    Event.Players.forEach(function(Player)
    {
        CinterForgeScoreboard.SetPlayerScore(Player.Player, Player.Score);
    });
    CinterForgeScoreboard.Show();
}
```

#### Show()

**Bound, Java.** Assigns `cf_hud` to the shared `sidebar` display slot. No parameters; no synchronous result. It does not clear or initialize rows and does not affect Story scoring. Call after authoring the intended title and rows. Legacy Stories retain `cf_story` until they explicitly call `Show`.

```javascript
CinterForgeScoreboard.Show();
```

#### Hide()

**Bound, Java.** Clears the native sidebar display slot, including any objective currently assigned to it. It does not delete `cf_hud` data. This is a world-wide display operation, not a per-player toggle. Use only when your Story owns the sidebar.

```javascript
CinterForgeScoreboard.Hide();
```

#### SetTitle(Text)

**Bound, Java.** Changes the display title of `cf_hud`. `Text` is a native component (string, object or array). Returns no synchronous result; it can be used before or after Show.

```javascript
CinterForgeScoreboard.SetTitle({text: "THE LOBBY", color: "gold", bold: true});
```

#### SetLine(Row, Text, Value)

**Bound, Java.** `Row` is an integer 1–15. `Text` is the left component. Optional `Value` is a string/component or number rendered as a fixed right-hand component. Omit it or pass null to hide the ordering score; numbers are converted to literal text. Updating the same row replaces its presentation without adding a duplicate. This method writes an internal sort value above the public score rows and assigns native display/number formatting. It does not alter Story state. Native client text may wrap/clip according to its renderer. Returns no synchronous result.

```javascript
CinterForgeScoreboard.SetLine(5, {text: "Popcorn", color: "white"}, {text: "1 Coin", color: "gold"});
```

A blank separator uses `CinterForgeScoreboard.SetLine(2, " ");`. A multi-colored line is a single native component with `extra`, not multiple rows. A full refresh may submit up to three commands per row; the SDK keeps the existing 32 raw-command budget, permits up to 96 total commands including scoreboard expansion, and rejects commands longer than 1800 characters. No new background polling is used.

#### RemoveLine(Row)

**Bound, Java.** Remove the fake score holder for row 1–15 from `cf_hud`, removing both its label and optional value. Remaining rows retain their relative order. This has no effect on `cf_story` or other objectives. Returns no synchronous result.

```javascript
CinterForgeScoreboard.RemoveLine(5);
```

#### Clear()

**Bound, Java.** Remove all row entries and public player-score entries in `cf_hud`, leaving its title and display-slot assignment intact. The next refresh can repopulate both kinds of entries. Do not use Clear as a Story reset. Returns no synchronous result.

```javascript
CinterForgeScoreboard.Clear();
```

#### SetPlayerScore(Player, Score)

**Bound, Java.** Add or update a public named score row in `cf_hud`. `Player` is a native Java account name (1–16 ASCII letters/digits/underscore); selectors are rejected. `Score` is an integer from -2147483648 through 1000000 so authored text rows sort above it. Native score rows sort by their scores; ties and exact formatting are controlled by Minecraft. Use committed state, not a second ledger. This is intentionally public and is not a personal HUD. The 15-visible-entry limit still applies. Returns no synchronous result.

Actual Lobby join handler in `Source/JavaScript/CinterForgePlayer.js`:

```javascript
OnJoin: function(Event)
{
    if (Event.Edition == "java")
    {
        CinterForgeScoreboard.SetPlayerScore(Event.Player, CinterForgePlayer.GetScore(Event.Player));
    }
},
```

Actual Lobby score-change handler in `Source/JavaScript/CinterForgeStory.js`:

```javascript
OnScoreChanged: function(Event)
{
    if (Event.Edition == "java")
    {
        CinterForgeScoreboard.SetPlayerScore(Event.Player, Event.Score);
    }
},
```

#### RemovePlayerScore(Player)

**Bound, Java.** Remove the named player's public HUD entry only. The committed Story session and `cf_story` are unchanged. Returns no synchronous result. Actual Lobby leave handler:

```javascript
OnLeave: function(Event)
{
    if (Event.Edition == "java")
    {
        CinterForgeScoreboard.RemovePlayerScore(Event.Player);
    }
},
```

#### Live Lobby acceptance

Install the matching CraftMaster host once and ensure the editable Lobby has the new Scoreboard file and the updated Player/Story callbacks. Do not replace a locally edited `CinterMinecraftAPI.js`. Start Java once to initialize the new objective. Join the world; the gold heading, instructional rows, two price values and actual public score should appear. While still connected, change a title color or add a line in `OnRefresh`, save and press Build and Run. The new context should refresh the HUD immediately without rejoining; test two players and verify scores are restored from committed state, not global JS state. Confirm a purchase updates the score without displacing the authored sidebar. Hide/Clear must not reset `cf_story`. Test 15 visible entries, mixed colors, separators, and optional number formats. Capture the screenshots in the slots above. Bedrock continues the original scoreboard and does not execute the Java-only HUD methods.


### Lobby walkthrough: how the callbacks fit together

0. Start or update the Java HUD: `CinterForgeScoreboard.OnRefresh` renders the shared sidebar; join, leave and committed score changes update public score rows. Bedrock retains the original score display.
1. Join: `PlayerJoin` → `CinterForgePlayer.OnJoin`; the existing session carries the starting Gold Coin achievement and two spendable coins.
2. Enter Lobby: `PlayerEnter` → `CinterForgePlayer.OnEnter` → `EnterPlace`; the committed engine transition can produce `OnScoreChanged` and `OnAwarded`.
3. Meet Cinter: `CinterForgeConversation.OnStarted` → `PerformAction(Player, "talking", "cinter")`; the first credited encounter emits `PlayerMeet` and `OnMeet`.
4. Submit Talk: `PlayerTalk` → `OnPlayerSpoke` → `Talk`; the reply emits `PlayerTalk` → `OnCharacterSpoke`.
5. Examine Arcade: explicit `Command` named `ExamineArcade` → authored `CinterForgeArcade.OnCommand` → `PerformAction(Player, "examining", "workstation")`. The physical Arcade click and playable session are not yet wired.
6. Buy Popcorn and Graphic Novel in either order: `PlayerTrade` Selected → `OnItemSelected` → `Purchase`; a confirmed purchase emits Completed and then score/Card/completion notifications. The engine owns the two-coin balance and duplicate prevention.
7. Reach six score points and earn the seventh completion Card through the existing rules. `OnCompleted` is a notification, not a second award mechanism.
8. Future: read the Graphic Novel, add it to Portfolio, take photographs and manage the Binder/Collection through the reserved object adapters. Those steps are not part of the verified initial Lobby transaction fixture.

For the first live SDK test, edit the existing `PlayerJoin` or `OnJoin` handler to issue a fixed `say` message, then use Build and Run while the managed Java server is running and bound to the exact Lobby Story. Verify `CinterForge API Updated` and reconnect to trigger the join callback. Use the explicit Arcade command described above to test command dispatch. Restore the diagnostic code afterward. Do not use pending methods as acceptance tests for the initial drop.

## Acceptance

The code path is designed for **write → Build and Run → play**, without a server restart for JavaScript edits. The real vanilla dialog transport was proven separately on the user's Mac. Full SDK integration, live reload across connected players, installed preview refresh, and native Java/Bedrock gameplay require installed-product testing. Verify two players retain independent sessions, valid scripts replace old behavior and invalid scripts preserve it, only the bound Story reloads, command failures are explicit, no duplicate awards/trades occur, and a failed reload never announces success. Resource or semantic changes remain a separate operation. This SDK does not yet turn every physical object into a fully functioning application.


## CinterForgeCharacter — authored character lifecycle

`Source/JavaScript/CinterForgeCharacter.js` owns character behavior. Authored Java Story villagers spawn with `NoAI:1b` and are kept AI-disabled by the native event datapack. All Cinter-branded villagers (including spawn eggs) are also AI-disabled. Ordinary vanilla villagers retain their behavior. Construction removes obsolete Lobby vendors; idle processing does not teleport the current character back to its spawn. All movement is explicit through the SDK or canonical Java commands.

| Event | Fields and timing |
|---|---|
| OnSpawn | Person; first native observation of the spawned entity |
| OnIdle | Person, Ticks=20; nearby loaded character without an active NPC dialog |
| OnPlayerApproach / OnPlayerDepart | Person, Player; crossing the six-block radius, sampled every 20 server ticks |
| OnInteract | Person, Player; after native encounter and menu initialization |
| OnTalk | Person, Player, Text, Reply; after successful conversation |
| OnTrade | Person, Player, Item, Phase; after committed purchase |
| OnMoveCompleted | Person, Position; confirmed native teleport |
| OnTick | Person, Ticks=20; periodic heartbeat for a loaded character within 16 blocks of a player |

`MoveTo(Person, X, Y, Z)` teleports to absolute Overworld coordinates and confirms the destination before emitting OnMoveCompleted. `LookAt(Person, Player)`, `LookAtNearestPlayer(Person)` (six-block radius), and `SetRotation(Person, Yaw, Pitch)` change facing without enabling AI. These are synchronous authored requests, executed by the existing native controller; there is no separate character engine. Smooth path movement, configurable/per-tick JS cadence, and the Bedrock lifecycle/movement adapter remain outstanding. The shared authored object and event naming are edition-neutral.

The Lobby's OnIdle faces nearby players, and OnPlayerApproach/OnInteract face the selected player. OnInteract opens the authored Talk dialog; Conversation still owns the semantic encounter and Talk transaction. Native Talk and purchase still validate current proximity, while navigation and closing a Dialog do not require a new encounter. No direct save/NBT mutations are used.
