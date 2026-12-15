# Minecraft Events

**Shared RuntimeSDK authoring contract (December 5, 2026).** See the installed read-only `RuntimeSDK/README.md` reference in Code for the complete public reference and delivery/capability status. Both editions use the same SDK and Story callbacks. The SDK is distributed in the staged CraftMaster package at `data/Projects/RuntimeSDK`; Story-specific callbacks belong in `Source/Code/JavaScript/`, not in per-Story copies of SDK classes. Do not redeclare SDK objects. The following is a synchronous Story callback:

```javascript
CinterMinecraftAPI.PlayerJoin = function(Event)
{
    CinterMinecraftAPI.RunCommand("time set day");
};
```

The JavaScript SDK selects callbacks and normalizes event fields. The API callback runs before applicable object callbacks. The host admits only supported native event types, validates queued operations and retains native authorization and transaction checks. A compatible SDK and host must be staged together; private worker dispatch is not the public REST API. Scripts are trusted Story author code, not player-supplied programs. They run in a bounded context without arbitrary filesystem access. Edits activate through the existing reload workflow; ordinary callbacks are not read from disk on every event. `RunCommand` queues one canonical Java command. The host translates supported Bedrock commands and rejects unsupported commands during batch validation. Commands are not synchronous queries; no native execution result is promised. Do not construct commands from unchecked player input or create inventory-event feedback loops.

`Event.Type`, `Event.Story`, `Event.Edition` and `Event.Player` are common where supplied. `Player` may be null for server events or custom events without player context. Place events carry `Place`, NPC events carry `Person` (authored IDs). The custom event callback is `CinterMinecraftAPI.Command` with `Event.Name` and `Event.Data`. Java vanilla cannot supply every Bedrock-specific field. The existing Story engine still owns authoritative scoring and transactions. Source-level dispatch tests are not evidence of native delivery or live acceptance; consult the SDK manual for supported versus reserved callbacks.

Java command block (operator): `function cinter:event {event:{name:"demo",data:{message:"Hello",value:42}}}`. For player context: `execute as @p at @s run function cinter:event {event:{name:"demo",data:{message:"Hello",value:42}}}`.

Bedrock command block: `scriptevent cinter:event {"name":"demo","data":{"message":"Hello","value":42}}`. For player context: `execute as @p at @s run scriptevent cinter:event {"name":"demo","data":{"message":"Hello","value":42}}`.

Java native sensors emit only transitions and use a shared silent command-storage mailbox (also used for construction). Bedrock uses Script API callbacks and local volume transitions. There are no physical pressure plates. Event delivery and command execution are best effort across a server crash; they are not an exactly-once transaction service. The native Story purchase journal remains separate.
