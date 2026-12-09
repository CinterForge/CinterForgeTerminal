# CinterForge Semantic Extraction

[Back to the User Manual](CinterForge%20Terminal%20User%20Manual.md)

*Technical reference • Story compilation and native semantics*

The Inform 7 source is the authored logical world. CinterForge extracts a bounded, explicit semantic model from that source, joins fresh compiler World-index evidence, and generates a native executable profile. The independently compiled Glulx reference is used for behavioral checks, not for extracting game logic.

## Architecture at a glance

```
Project/Source/.../story.ni
  |
  +-- source_topology.py --> source outline + stable identities
  |                           |
  +-- Inform 7 translator --> World.html -- join --+
  |                                               |
  +-- generated auto.inf --> Inform 6 --> reference.ulx
                                                  |
      semantic.json --> native_game.json --> native solver
             |                    |             |
       map reconciliation    native actions     reference replay
             |                                  (Glulxe)
       Site generator / Story binding inspector
```

## Ownership and invariants

- CinterForgeServer owns the shared extractor, native execution profile, compiler orchestration and candidate verification. Terminal and CraftMaster are consumers, not competing parsers.

- The source-backed path does not reverse-engineer Glulx or Z-machine binaries. Existing historical topology and Z-machine paths remain separate.

- Authored JSON maps, layout, catalog metadata and assets remain independent inputs. Generated candidates stay under Builds and never silently rewrite authored data.


# 1  |  Source modules

All paths in this table are relative to CinterForgeServer/cf/ifserver/. The refactor retains the public entry points and schemas used by existing consumers.

| **Module** | **Purpose and principal entry points** |
| --- | --- |
| engine/source_topology.py | inform7_source_outline(), inform7_world_index(), resolve_inform7_world_index(), reconcile_inform7_map(), reconcile_inform7_inventory(). Lexical and semantic source reader plus legacy topology helpers. |
| engine/native_game.py | compile_native_profile(), NativeGame, solve_native_profile(), reference_command(). Converts the outline into bounded executable rules and stable-ID actions. |
| data/project_source.py | authoritative_ni_source(), inspect_inform7_project(), inform7_authored_input_sha256(), read_inform7_candidate_receipt(), read_inform7_candidate_member(), verify_inform7_candidate_source(), inspect_inform7_map(). Source and evidence authority. |
| maintenance/update_data.py | compile_inform7_world_model(), prepare_inform7_build_candidate(), build_source_candidates(), test_source_candidates(), build(), _build_legacy_catalog(). Isolated compiler, products, receipts, and routing. |

## Source authority

A customer Story lives in the configured Projects collection (conventional developer default: Builds/InteractiveFiction/Projects/STORY-<id>). The editable Lobby example lives in that same Projects collection; the installed seed is a generated distribution, not another authored copy. Source resolution searches Project/Source for a maintained .ni entry, excluding generated wrappers, examples, Build, Index and Release copies. Ambiguous candidates are errors. A non-runnable Series is selected from its manifest and is not treated as a standalone game.

The source hash is computed from UTF-8 source bytes. The authored-input fingerprint combines the entry and local extension filenames and their content digests. The current fingerprint is checked when opening a candidate; JSON overlay edits are reconciled live rather than treated as a change to logical source identity.

## What did not change

The existing legacy catalog body, graph traversal, staged runtime selection, artwork, card and installer production were not rewritten. Legacy .inf, ZIL, compiled-only stories and Series composition are preserved. No story source or JSON overlay was modified in this refactor.

# 2  |  Semantic extraction

## Lexical and declarative passes

inform7_source_outline() begins with _mask_inform7_comments(). Nested comments are replaced with spaces while keeping character positions and line breaks. Quoted text, including bracketed Inform substitutions, is preserved. _scan_inform7_declarations() then separates top-level statements, headings and indented rule bodies. Each record carries source spans for editor navigation.

The declaration pass resolves kinds, People, Places, Things, actions, scene declarations, grammar, score metadata and named tests. Properties are bound after declarations have been collected; relationships are resolved in a subsequent pass. Unknown or conflicting references produce diagnostics rather than invented identities.

```
The Lobby is a room.
The location-key of the Lobby is "lobby".
The Auditorium is a room.
The location-key of the Auditorium is "auditorium".
The Auditorium is north of the Lobby.
The player is in the Lobby.
```

## Stable identity contract

| **Category** | **Authored key property** |
| --- | --- |
| Place / room | location-key |
| Person | character-key |
| Thing | thing-key |

Keys are globally unique lowercase identifiers. Compiler object numbers are never used as the cross-product identity. An entity without a valid key can remain visible in the authoring outline, but unresolved identity prevents supported native execution.

## Compiler World evidence

inform7_world_index() reads the pinned Inform 7 HTML World index. resolve_inform7_world_index() joins source entities to compiler records by explicit key and category, reporting missing, duplicate and compiler-only keys. It records compiler properties and exits separately. A fresh successful translation establishes compiler World evidence; it does not prove the native implementation of all Inform behavior.

The outline is a bounded recognizer, not a complete Inform compiler. Opaque tables, extensions, unrecognized predicates and general Inform semantics require additional coverage. A zero diagnostic count means the current supported profile reported none; it is not a parity certificate.

# 3  |  Native game behavior

## Compile the executable profile

compile_native_profile() checks that the supplied semantic outline has the same source digest. It resolves stable entities, the player, exits, doors, initial placements, keys, flags and properties. It compiles supported rule bodies into structured operations, then records unsupported constructs in diagnostics. Utility rules for mapping/exporting are explicitly identified rather than executed as gameplay.

```
Source: increase the score by 1;
Native effect: ["score", 1]
Source: if the score is the maximum score:
Native predicate: ["max-score"]
Source: end the story finally saying "Done!".
Native effect: ["end", true, "Done!"]
```

## Execution and state

NativeGame.act(action, **context) is the stable-ID interface intended for physical game consumers. It processes supported before/instead/check rules, default action mechanics, carry out/after rules and eligible scene/turn rules. The smaller command() parser is for development text play. The snapshot binds mutable state to the exact model hash; restore rejects a different model.

| **State component** | **Meaning** |
| --- | --- |
| parents / states | Containment, room membership, held objects and state flags. |
| properties / score | Mutable values and points. |
| seen / scenes | First-time rule markers and scene active/begun/ended state. |
| finished / won | Native ending flags. |

## Scenes and solver

Supported scenes begin or end on compiled predicates, can recur and dispatch scene-specific rules. Scene processing is bounded at each action boundary. The solver explores stable-ID action candidates with deterministic score-prioritized best-first search, deduplicates complete state fingerprints and independently replays a winning route. Limits are explicit; not-found does not establish unsolvability.

Reference replay maps stable actions to ordinary Inform commands using built-in verbs or authored grammar. That mapping does not make the native engine an interpreter.

# 4  |  Build products and verification

## From fresh source to candidate

prepare_inform7_build_candidate() creates an isolated scratch project and copies the source bytes and local extensions. It checks prepared dependencies, runs Inform 7 with target Inform6/32, reads the new World.html, and compiles the same translation to a reference.ulx with the Inform 6 backend. The generated auto.inf is only a compiler intermediate.

```
Builds/InteractiveFiction/Intermediates/
  SourceStoryCandidates/STORY-<id>/<receipt-sha256>/
    candidate.json
    semantic.json
    native_game.json
    actions.json
    rules.json
    scenes.json
    scoring.json
    reconciliation.json
    reference.ulx
    website.html
    website.css
  SourceStorySelection.json
  SourceStoryCompilerLogs/STORY-<id>/inform6-*.log
  SourceStoryTests/STORY-<id>/<receipt-sha256>/replay.json
```

| **Product** | **Contract** |
| --- | --- |
| semantic.json | Source outline + fresh World-index evidence; source spans and stable keys. |
| native_game.json | Executable bounded profile and diagnostics. |
| actions.json / rules.json / scenes.json / scoring.json | Generated by `engine/story_bindings.py` as deterministic source-digest-bound projections of the native profile; verified with candidate receipts. |
| reconciliation.json | Comparison to authored map/inventory overlays; unplaced and unresolved entries retained. |
| reference.ulx | Independent compiled reference executable; validated header, boundaries and checksum. |
| website.html / .css | Intermediate site presentation using the shared model and project theme. |
| candidate.json | Source and compiler provenance; all payload digests; production_certified=false and execution_tested=false. |

The folder identity is the SHA-256 of candidate.json. Payload bytes are serialized deterministically and checked before a retained candidate is reused. Selection records are atomically replaced only after the aggregate candidate generation completes; targeted builds do not replace the aggregate selection. Test writes separate evidence rather than mutating Build receipts.

# 5  |  Lifecycle

| Phase | Responsibility |
|---|---|
| Setup | Acquire verified interpreter and compiler dependencies. |
| Build | Compile the authored Inform source, produce the native model, and generate `Source/Intermediates/`, `Game/` and `Site/`. |
| Stage | Package generated content, dependencies and receipts. |
| Test | Verify source identity, candidate integrity, native execution, reference replay and authored validation expectations. |
| Publish | Distribute the accepted content revision. |

Compiler diagnostics are retained in logs. A successful compilation alone does not prove semantic parity or solvability; validation checks the authored expectations and actual behavior. Source-backed projects never fall back to a legacy compiled game.

# 6  |  Consumers and project artifacts

The Layout Viewer displays physical geometry; the Story inspector reconciles current Inform and authored overlays across People, Places, Things, Actions, Rules, Scenes, Scoring, Walkthrough and World. Unbuilt source changes are identified separately from verified Build results. `engine/story_bindings.py` creates deterministic projections of the native model; no second authoring language is needed.

The project stores authored expectations in `Data/validation.json`, generated semantics and validation evidence under `Source/Intermediates/`, the playable reference in `Game/`, and the generic interactive website in `Site/`. The Site generator consumes the same stable IDs for People, Places and Things, portrait and artwork bindings, and the shared conversation service. CraftMaster consumes the native model for physical interactions. Native state remains independent of Glulxe.
