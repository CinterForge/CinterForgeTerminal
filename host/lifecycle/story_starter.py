"""Verify the CraftMaster-owned Lobby in the existing native Stage."""
from pathlib import Path
import hashlib


def verify_lobby_stage(stage: Path):
    from webapp.runtime.CinterForgeStoryFolders import lobby_members
    members = lobby_members(stage)
    for name,(source,digest) in members.items():
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise RuntimeError('CraftMaster Lobby Stage hash mismatch: ' + name)
    print('[CraftMaster Lobby] verified '+str(len(members))+' staged project files',flush=True)
    return stage
