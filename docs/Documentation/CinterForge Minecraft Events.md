# Story event handlers

**Authoring contract and starter stubs (December 4, 2026).** Native event dispatch is under development. These files are safe no-op templates; their presence does not mean the installed application can invoke them yet. See CraftMaster `docs/Story NPC UI.md` for the workflow and current acceptance status.

Each event has one optional JavaScript file. Both editions use the same file and `function handle(event, world)`. Edit a handler in Code; the configured editable project is read on each event. Installed bundled copies require a product update. Scripts are trusted Story author code, run with a bounded JavaScript context, not player-supplied programs. No OS or filesystem access is provided. `world.command("time set day")` buffers a single standard Java command; CraftMaster sends it through the existing edition adapter when the handler completes. On Bedrock, unmapped Java commands are rejected before any command in that handler is sent. Commands are not synchronous queries; no return value from Minecraft is promised. Do not build executable command text from unchecked player input. Avoid command loops, such as granting an item on every inventory event.

`event.type`, `event.story`, `event.edition`, and `event.player` are common. `player` is null for a custom event without a player source. Native events may include additional fields. Place events carry `place` (the authored ID). NPC events carry `person` (the authored ID). Java vanilla does not expose every entity/block/inventory field through advancements; do not assume Bedrock-only target details are present. Built-in Story scoring and transactions are still owned by the shared Story engine, not these handlers.

Java command block (operator): `function cinter:event {event:{name:"demo",data:{message:"Hello",value:42}}}`. For player context: `execute as @p at @s run function cinter:event {event:{name:"demo",data:{message:"Hello",value:42}}}`.

Bedrock command block: `scriptevent cinter:event {"name":"demo","data":{"message":"Hello","value":42}}`. For player context: `execute as @p at @s run scriptevent cinter:event {"name":"demo","data":{"message":"Hello","value":42}}`.

Java native sensors emit only transitions and use a shared silent command-storage mailbox (also used for construction). Bedrock uses Script API callbacks and local volume transitions. There are no physical pressure plates. Event delivery and command execution are best effort across a server crash; they are not an exactly-once transaction service. The native Story purchase journal remains separate.
