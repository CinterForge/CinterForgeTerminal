# 04 - Story Assets

**Plan checkpoint: December 16, 2026 (Drop 83 delivered; Drop 84 unfinished).** The target contracts below supersede conflicting older design text. They are not release certification. Current native evidence: Terminal compiled on macOS; Stories published; Plugins built, staged and tested before R2 publication failed; Assets sync conflict, UCReg separation, end-to-end Plugins publication and installed Terminal launch remain open. Do not publish or expose unfinished features as available.

### Prepared indexes, models and Installer Cards

Plugins drives Converter's nine provider index producers (PD12M, Objaverse, Polyhaven, Openclipart, Heroicons, Lucide, Kenney, Incompetech, Mixamo) and their tests. Publish the prepared SQLite files independently, with verified version, size and hash records, subject to rights review. A single Installer Card identifies each provider and its prepared index; no second Card or embedded index. Mixamo indexes repository metadata only, with pinned asset references; never publish or bulk-acquire FBX/GLB assets for indexing. Selected source assets are acquired directly on demand. Cinter ships its existing Pleias Q4 brain for immediate offline use. Forge's AI Control Plugin manages catalog-driven creative models (Mitsua Diffusion One, Depth Anything V2, RealESRGAN, RemBG and future models) using shared install/uninstall/update/verify infrastructure and direct anonymous source acquisition. Do not distribute Forge weights through Cloudflare. No standalone Mitsua installer artwork required. Maintain local model acquisition acceptance; no interactive sign-in or fabricated products. Prepared-index publication is implemented in delivered Drops 81–82 but live acceptance and end-user installer dispatch remain open.

### Private library synchronization (target, not yet accepted)

Stories and Assets use the native CinterForge Projects and Assets roots. `content internal` synchronizes only sibling Builds `Templates`, `SharedCode`, `Lagomorph`, `Research` and `RAG`. Exclude the **entire Registry tree** from inventory, transfer, and deletion scope, including old manifests; never remove existing local Registry data during migration. Exclude operational logs, Finder debris and generated application/toolchain output. The independent UCReg lifecycle belongs to Plugins, not CraftMaster or Terminal.

For private Stories, Assets and Content, identical SHA-256 hashes skip. Where bytes differ, compare original source modification timestamps preserved across staging and transfers: newer replaces older in either direction on Setup or Publish. Do not require `--replace` or create conflict copies when order is known. Equal or unavailable trustworthy timestamps with different bytes require an explicit diagnostic; never guess using staging timestamps. Verify transferred hashes and fail on actual errors. The delivered Drop 83 still uses the earlier conflict policy and includes Registry; the Drop 84 candidate is unfinished. Existing deletion protections and explicit scoped operations remain separate from this file-version policy.

[Back to the User Manual](01%20-%20User%20Manual.md)

## Asset architecture and integration


A Story asset can be a portrait, item artwork, structure, model, texture, document, sound, conversation or a native pack. One authored asset can serve several manifestations; the native adapters determine platform rendering. Use the visualizers in [05 – Story Visualizers](05%20-%20Story%20Visualizers.md) to inspect each format.


![Lobby illustration](Images/lobby-artwork.svg)

*Figure 04.01 — Lobby illustration. Authored visual resource for the Place. Actual authored asset, not a screenshot.*



![Gold Coin artwork](Images/gold-coin.svg)

*Figure 04.02 — Gold Coin artwork. Portable Thing artwork. Actual authored asset, not a screenshot.*



![Popcorn artwork](Images/popcorn.svg)

*Figure 04.03 — Popcorn artwork. Portable Thing artwork. Actual authored asset, not a screenshot.*


**Terminal owns the shared asset technology.** No Terminal command, lifecycle
step, viewer, or stage may require `./CC build web` or a checked-out
CinterForgeConverter/WebApp/Server repository. The existing authored Blockify
and animation algorithms were moved byte-for-byte from Converter/WebApp to:

- `CinterForgeTerminal/webapp/data/asset_engine/blockify/CIFBlockify.js`
- `CIFBlockifyPreview.js`, `CIFBlockifyBatch.js`, `CIFBlockifyMinecraftServer.js`
- `webapp/data/asset_engine/api/asset_gallery.py` (Babylon HTML viewer)
- `webapp/data/asset_engine/api/asset_packaging.py` (Bedrock pack assembler)
- `webapp/data/asset_engine/api/asset_minecraft.py` (original per-asset static/animated Bedrock exporter, extracted unchanged)
- `webapp/data/asset_engine/build/browser-dependencies.json` (pinned Babylon)

`./Cinter setup` provisions pinned Babylon bytes and Assimp/FFmpeg/FFprobe/
ImageMagick prebuilt tools inside sibling `Builds` and the managed Linux/Windows
toolchains. `./Cinter build` produces a SHA-256-verified shared engine under:

```
Builds/Applications/CinterForgeTerminal/Assets/2026/
```

`./Cinter stage` embeds the verified renderer, JS modules, Python modules and
Babylon dependencies into native Terminal applications for Mac/Linux/Windows.
Xcode Build & Run must call this same Build/Stage path; no Converter producer.
Optional DevTools holds the prebuilt media executables; the lightweight installed
Terminal should not recreate developer Builds on launch. `./Cinter test`
validates staged engine bytes and runs real miniature Assimp/FFmpeg/FFprobe/
ImageMagick conversions on the three platform toolchains. No media processing
occurs during Setup tests.

**Consumers:** Converter reads the immutable Terminal build and exposes its
queue, batch orchestration, drop UI and management interface; it does not own
Blockify JS, the Babylon gallery, or themed pack assembly. WebApp's IFPlayer
build injects the verified Terminal Blockify modules, and Server's legacy
pack command delegates to the Terminal-produced Python assembler after
verifying its SHA-256 receipt. The old duplicate authored Blockify scripts
were removed from Converter and WebApp. Those apps may be built **after**
Terminal as consumers, but building/running Terminal never requires them.

The original Server's asset-management and export *orchestration* remain
Server-specific. The actual static/animated per-asset Minecraft Add-On
writer is now Terminal-owned and Server calls it through a verified adapter. Terminal now bridges the installed native HTTP service to the **original**
CinterForgeServer saved-asset and migration commands and the CinterForgeWebApp
IFPlayer Asset Browser/Blockify batch scripts. The retained source closure is
under `webapp/data/asset_engine/original` and is staged with the pinned asset
engine receipt. This is an explicit build/stage source snapshot, not a runtime
checkout traversal, new UCI format, or new voxel algorithm. Server path-provider
and original saved-version UCI compatibility adaptors are recorded in that
snapshot. The shell adapter is `webapp/runtime/CinterForgeAssetOriginal.py`.

- `assets import <path>` uses the original Server saved-version writer and
  the original Plugins UCI algorithm for an imported GLB/glTF; preserves the
  imported bytes and existing versions; opens that UCI in the original Asset
  Viewer without silently changing it. The original `CIFBlockifyBatch` batch
  conversion runs only through the separate `assets blockify <CSV>` command.
  Canonical UCI folder/ZIP imports
  copy existing user data unchanged; ZIPs here are user-supplied import archives,
  **not** Cloudflare publication containers.
- `assets report` generates the existing Converter `AssetGallery.html` under
  the selected `Builds/Assets` root. `assets view <uci>` opens only that UCI in
  the original WebApp IFPlayer Babylon Asset Viewer, using original Server saved
  listings, metadata, animation and Blockbench operations. These are separate
  interfaces; neither opens the IFPlayer provider-search page as a report.
- `assets blockify <absolute CSV>` validates the existing ContentPacks columns,
  persists the CSV under `Builds/Assets/ContentPacks.csv` without replacing a
  different authored file, queues the exact WebApp `CIFBlockifyBatch` authoring
  implementation, streams progress, and delegates pack assembly to the original
  Server migration implementation. No new voxelizer or pack generator exists.

The shared asset pipeline packages model geometry, textures, animations, and portrait media for the supported consumers. Select the appropriate content pack alongside the Bedrock communications pack. Verify imported artwork and model rendering before deploying a pack.

## Canonical source data and outputs


![Screenshot placeholder: Assets browser](Images/04-asset-browser.png)

*Figure 04.04 — Assets browser. Capture a model, texture and source asset hierarchy. Screenshot pending.*


`ContentPacks.csv` has nine columns (`Asset Name`, `Minecraft Name`,
`Command Name`, `Pack Name`, `Top Level Folder`, `UCI`, `Source Format`,
`Blockify Resolution`, `Notes`), 512 unique UCIs and two command-name
collisions. Preserve identities, animation/solid/block representations, and
CSV pack assignments; do not silently deduplicate command names. The source
example asset's `manifest.json`, `solid/` and `block_32/` are authoritative.
Use the existing complete two-nested-pack `.mcaddon` assembly semantics.

```
Builds/Assets/ContentPacks.csv
Builds/Assets/ContentPacks/<pack>/<pack>.mcaddon
Builds/Assets/<canonical UCI directories>
```

## Existing Assets library and Cloudflare contract


![Screenshot placeholder: Shared Assets library](Images/04-asset-library.png)

*Figure 04.05 — Shared Assets library. Show a selected imported asset and its source location. Screenshot pending.*


The developer's authoritative local asset library is the sibling
`Builds/Assets` (next to the repositories; no shell setup required), including nested directories such as
`Animated/Mixamo/<UCI>` and `Animated/Fixed/<UCI>`. The installed lightweight
Terminal retains its Steam state root, but Assets report/import/view and
Assets setup/publish use the ONE explicitly selected DevTools Builds root when
configured. The installed application saves its Assets selection in workspace
settings. `CINTERFORGE_ASSETS_ROOT` is only an optional process-local
absolute-path override for special invocations, not persistent configuration. No automatic search of `~/Source`, no new Builds on app launch, and
no alternate asset libraries invented by the Host. Without an explicitly selected shared library, import, view and report
refuse to create another independent Assets tree under Steam and report the
selection error. The installed app's mutable Steam state remains for its own
runtime state only.

Cloudflare uses the **existing Host R2 provider, bucket mapping and provider
object-prefix**; Assets is a folder inside those buckets, not a bucket or a
new credential provider. This matches Server
`asset_transport._cloudflare_prefix()`:

- `internal`: existing private `cdn-assets-dev` bucket,
  `<configured-object-prefix>/assets/` (or `assets/` when there is no prefix).
- `beta`: existing public `cinterforge` bucket, same Assets prefix with a
  `beta/` subfolder to isolate the channel.
- `release`: existing public `cinterforge` bucket, the Assets root.

The historical Server implementation uses **lowercase `assets`** in R2 keys.
The local directory remains capitalized `Builds/Assets`; key spelling is
not normalized or renamed by Terminal. For example, a provider configured
with `object_prefix=cinterforge` uses the R2 key prefix
`cinterforge/assets` (or `cinterforge/assets/beta`), inside its existing
configured bucket. Never confuse this prefix with the bucket name.

`assets publish` uploads **every regular file and directory** beneath the selected
`Builds/Assets` tree, without a category, extension, name, provenance, or
hidden-file allowlist. Hidden metadata, provider downloads, arbitrary nested
folders, user ZIPs, and `GameIcons` are included. Files are uploaded
**individually** to the matching key in the existing R2 Assets folder.
Empty directories are included in the manifest and recreated by Setup.
Unsafe symlinks and paths fail explicitly instead of being skipped.
**Native Games Report (December 18):** CraftMaster `publish assets internal`
and `setup assets internal` now synchronize the native CinterForge `Assets`
root, rather than the historical Builds asset path above. The desktop Games
Report reads `Assets/GameIcons/manifest.json` and its referenced
`System71/*.png` and `MacOS76/*.png` from that same native root, independently
of DevTools or Story folder selection. Preserve the real extracted icon files
and matching manifest together when moving the older authored library into
native Assets. The report never creates or downloads substitute artwork.
Close and reopen Games Report after synchronizing Assets.

**Beta and release channels expose uploaded files publicly; review the complete
Assets folder for secrets, private content, and redistribution rights before
publishing.**

Files retain the original hierarchy, names, and web content types. For example,
`Builds/Assets/Animated/Mixamo/<UCI>/solid/model.glb` is stored at
`<provider-prefix>/assets/beta/Animated/Mixamo/<UCI>/solid/model.glb`
for beta, directly retrievable over the bucket's normal public HTTPS URL.
No ZIP bundle is generated or uploaded. The terminal prints file and byte
progress, downloads each newly uploaded object to confirm its SHA-256, then
commits `assets/index.json` with schema `cinterforge.assets-files.v1`.
Unchanged previously verified direct objects can be reused on later uploads.
Publishing refuses to drop files from an existing direct inventory merely
because the local tree is incomplete.

`assets setup` reads that **direct-file** index, fetches individual objects,
checks every size and SHA-256, and merges them into the local library without
overwriting user edits. It never extracts a ZIP or falls back to ZIP transport.
If no current direct index exists, Setup reports that the local library must
be published first; a failed first publication must not be treated as a
successful restore.

When converting a previously published bundle-based Assets channel, only the
**old publisher's generated ZIP bundles** are removed from the remote Assets
prefix, **after** the new direct files and index are verified. This includes
orphaned generated bundles left by an interrupted upload. It does not delete
unrelated/author-supplied ZIP files or other Assets data. There is no ZIP
compatibility path in new publications or restores. Stop any old publisher
before starting the direct-file publisher, to avoid simultaneous writes.
There is no `.cinterforge-asset-backup.json` marker and no new bucket.

- External credentials remain in their existing `cfdev/config.json` provider
  (or explicitly configured alternative); never write them into source, stage,
  browser pages or logs.
- Launch-time signed bucket checks and Discord bot identity checks determine
  advertised command availability. Missing credentials fail closed.
- This code has only been exercised with local transport compatibility tests;
  the user's actual R2 inventory, three native stages and remote CDN URLs have
  not been verified in this environment. Run Test after Stage, and verify
  actual remote inventory before publishing any library.

## Complete CSV Blockify output and authoring gate


![Screenshot placeholder: Blockify and native output](Images/04-blockify.png)

*Figure 04.06 — Blockify and native output. Capture a real asset conversion and the resulting blocks. Screenshot pending.*


The original `CIFBlockifyBatch.MigrateCatalogAsset` creates resolution-zero
Solid/animation resources without fabricating visible thumbnails. Nonzero
resolutions produce Solid GLTF/resources + thumbnail, Block GLTF/resources +
thumbnail, resolution-specific `edits.json`, original voxel/rig/animation
metadata, and an authored per-asset `.mcaddon`. The original Server saves the
UCI manifest, preserves original saved versions and Blockify edits, and stages
per-asset `MCAddons/<pack>/<command>/` resources with `asset.json`, previews,
artifacts and textures. Terminal then calls the original `asset-migration-build-packs`
operation, producing `MCAddons/<pack>/<pack>.mcaddon`; the Terminal Server
adapter distributes only the finished original pack to
`ContentPacks/<pack>/<pack>.mcaddon` without writing another Minecraft pack.
The original `asset-migration-pack-galleries` adds root/per-pack `index.html`,
viewer runtime, authored banner/thumbnail artwork and animated previews. The
existing Converter AssetGallery generates `Assets/AssetGallery.html`.

The original same-origin WebApp authoring requests and progress use a narrowly
authorized browser HTTP route with exact Origin and Fetch-Site checks; every
other privileged native API retains its existing token checks. The normal
Terminal 64 KiB control-message limit remains unchanged for other APIs. The
original JSON GLTF authoring command has a 256 MiB per-request safety cap.
Missing artwork, incomplete staged UCIs, assembly errors, or failed gallery
creation fail the batch and leave source and staged files for reconciliation;
no destructive pack reset or invented placeholder UCI is performed.

**Verification:** Source-level integration tests exercised a real complete
`DefaultCharacter` asset ZIP through original Server stage-existing, themed
pack `.mcaddon` assembly, and the Converter AssetGallery in temporary Builds.
The original Pack gallery generator was observed refusing absent pinned
Babylon in the source-only test; staged Babylon and all required pack artwork
were not supplied for a complete Pack-gallery acceptance. WebGL voxelization
and signed native macOS/Windows/Linux acceptance remain unverified.

## Saving dimensions on a local UCI asset


![Screenshot placeholder: Asset dimensions](Images/04-dimensions.png)

*Figure 04.07 — Asset dimensions. Show size, orientation and dimension controls. Screenshot pending.*


In Asset View, use **Re-Blockify** on a saved Block representation to enter the desired block dimensions and regenerate its preview and Minecraft Add-On. **Block Preview** opens the existing representation without changing it. Width, height and depth specify a bounding box; the conversion preserves the asset aspect ratio, so another dimension may limit its achieved height. The saved representation retains the source and Solid asset and binds its voxel data and generated Add-On by SHA-256. Export downloads the committed UCI Add-On and rejects known out-of-sync data; re-Blockify and save to repair an older split save. Reopen the asset to verify its dimensions and inspect the exported geometry and collision bounds before deployment.

## Character portraits


![Screenshot placeholder: Portrait and conversation](Images/04-portrait.png)

*Figure 04.08 — Portrait and conversation. Show the entity page and corresponding portrait binding. Screenshot pending.*


Each person in a Story uses a shared portrait reference in its `Source/Story/people.json` binding, resolved from the character asset or an explicitly supplied image. The same resolved image appears in the Site, Talk, custom Minecraft conversation and trading dialog, and Companion. Preserve original source media and let Build package portable derivatives.


## Shared CraftMaster native content


![Screenshot placeholder: Java and Bedrock resources](Images/04-packs.png)

*Figure 04.09 — Java and Bedrock resources. Capture native models, textures and installed pack views. Screenshot pending.*


The CraftMaster repository owns shared Java packs under RuntimeSDK/Java, the authoring RuntimeSDK, while the canonical editable Lobby lives in the configured Projects collection. Server owns the native shared Bedrock packs and bridge JavaScript under ServerSDK/Bedrock. Build composes the verified SDK inputs into the runtime package; Stage distributes that output. No Assets/CraftMaster library is required. Pack UUIDs, versions, dependency declarations, installed pack names and behavior scripts are unchanged. Story-specific Gold Coin and Popcorn content remains in the Lobby. The legacy University compatibility catalog is still being reconciled; do not delete it. See the SDK manual for the exact ownership and lifecycle contract.

## Portable Story content


![Screenshot placeholder: Portable Graphic Novel and item folders](Images/04-portable.png)

*Figure 04.10 — Portable Graphic Novel and item folders. Show metadata, PDF, artwork and native asset files. Screenshot pending.*


Shared SDK content remains distributed by its owner. Story content belongs in `Source/Media/People/`, `Source/Media/Places/`, and `Source/Media/Things/` with each entity's `entity.json`, optional behavior, portraits, conversations, documents, and native assets. The catalog row owns Story-specific relationships and the entity owns portable assets. The existing exporter composes entity-local Java and Bedrock packs and rejects conflicts; shared pack headers remain Story-level. Legacy inline catalogs remain supported. See [03 – Story Projects](03%20-%20Story%20Projects.md) for the exact reference contract. The migrated Lobby is the example; installed post-migration acceptance is pending.


![Gold Coin native texture](Images/gold-coin-texture.png)

*Figure 04.11 — Gold Coin native texture. Actual small pixel artwork from the Java item pack. Actual authored asset, not a screenshot.*



![Popcorn native texture](Images/popcorn-texture.png)

*Figure 04.12 — Popcorn native texture. Actual small pixel artwork from the Java item pack. Actual authored asset, not a screenshot.*

## Markdown collections and PDF assets

A document collection can be authored as an ordered folder of Markdown files and local images. Number filenames to establish reading order. The shared Server `cf.io.CinterMarkdownPDF.markdown_folder_to_pdf(folder, output, title=...)` compiler renders the collection to one searchable PDF, with a linked chapter list and page numbers. It uses the existing native Chromium/Edge browser renderer in RuntimeEnv, and the pinned Mistune Markdown parser. It does not fetch external images or change the input files. See [08 – Developer Tooling](Developer/08%20-%20Developer%20Tooling.md) for the command and lifecycle details. The PDF compiler is ready for a future Portfolio import UI; no new Portfolio UI has been implemented.
