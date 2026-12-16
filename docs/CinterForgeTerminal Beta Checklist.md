
# CinterForgeTerminal — Complete Beta 1 Master Checklist

**Checklist legend:** 

```
[x] = Source implementation or source-level verification observed 
[-] = Fix pending 
[ ] = Known issue or not started 
```

## 1. Windows Installer UI/UX
- [-] Icon
- [-] Start Menu Icon
- [-] Installer Icon
- [-] Installer Dialog Image
- [-] Readme

**Beta not yet accepted.** Native macOS compilation passed; complete publication, integrated launch and clean installation are outstanding.

### Current release sequence

1. Finish Registry separation and newest-file-wins synchronization; verify Kevin's clean Setup without Registry.
2. Complete Assets/Content private publication and Plugins native publication/consumer acceptance.
3. Restore Converter WebApp integration, build integrated Website/WebApp, stage and launch Terminal on macOS; verify free features and actual Catalog/installer runtime.
4. Finish hosted accounts, entitlements and cash register (real test Checkout, signed webhooks, grants, refund/revocation), then release Terminal. Companion follows; Code, Creative Suite I (Forge/Voxel), scoped Converter, IF/RuntimeSDK/Minecraft/Publisher and Candlewood, remaining Creative Suite, Identifire and Lagomorph follow the agreed phased roadmap. No unapproved release dates.

Native build success alone is not shipping acceptance. Clean workspace and installed-app tests, source/receipt continuity, supported UI, independent data install, offline Cinter, actual error reporting and rights checks are release gates.
