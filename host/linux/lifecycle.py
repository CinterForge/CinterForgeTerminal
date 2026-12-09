"""Terminal-owned LinuxKit lifecycle: Setup prepares; Stage only verifies.

Setup provisions the kernel, signed VM launcher with LAN relay, guest glibc and native
NetherNet probe. Stage is read-only; Test starts only the completed runtime for acceptance.
"""
# CINTERFORGE SOURCE HEADER — host/linux/lifecycle.py
# PURPOSE: Implements the Linux lifecycle owner for guest VM tooling, Bedrock runtime and cross-platform launcher integration.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _call: Handle call through this component's established interfaces.
#   _linuxkit: Handle linuxkit through this component's established interfaces.
#   managed_setup_docker: Start the single disposable c Docker producer for LinuxKit inputs.
#   setup_kernel: Build the LinuxKit kernel/initrd in Setup, never in Build/Stage/Test.
#   verify: Verify verify for this module.
#   prepare_guest: Produce the Terminal's complete guest closure during Setup only.
#   verify_guest: Read-only closure verification; never starts Docker, Colima or a compiler.
#   setup: Handle setup through this component's established interfaces.
#   stage_guest: Read-only check of the Setup-produced closure (no VM, writes or builds).
#   _licensed: Handle licensed through this component's established interfaces.
#   ...and 3 additional internal entry points; see their local documentation.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
WORKSPACE = REPO.parent
BUILDS = WORKSPACE / 'Builds'
HERE = Path(__file__).resolve().parent

# Direct `python host/linux/lifecycle.py` starts with host/linux/ on sys.path, not
# the repository root; make package imports independent of the caller's PATH.
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


from host.lifecycle.server_sdk import import_member
_impl = import_member('Bedrock.Hosting.LinuxKit.lifecycle')
_call = _impl._call
_linuxkit = _impl._linuxkit
managed_setup_docker = _impl.managed_setup_docker
setup_kernel = _impl.setup_kernel
verify = _impl.verify
prepare_guest = _impl.prepare_guest
verify_guest = _impl.verify_guest

def setup() -> None:
    verify_guest()
    # Official Bedrock bytes belong to Setup, never the later offline Test.
    _licensed()
    from host.linux.guest_inputs import prepare_official_bedrock_archive
    prepare_official_bedrock_archive(REPO)
    print('[CinterForgeTerminal LinuxKit] Setup prepared kernel, signed VZ launcher, LAN relay and guest runtime', flush=True)


def stage_guest() -> Path:
    """Read-only check of the Setup-produced closure (no VM, writes or builds)."""
    return verify_guest()


def _licensed() -> None:
    # CLI developers explicitly accept via terminal; packaged apps use WebView.
    # Both routes store the same receipt, which the existing installer verifies.
    from host.linux.bedrock_consent import require_bedrock_eula
    require_bedrock_eula(BUILDS, 'mac')


def test(*, offline: bool = True) -> None:
    # Test only consumes the official archive already acquired by Setup.
    # Missing bytes are a hard failure, never a reason to download during Test.
    _licensed()
    # Real official-Bedrock/Rosetta acceptance lives exclusively in root test.py.
    from host.lifecycle.test import test_linuxkit
    test_linuxkit(REPO, offline=True)


def launch(server: Path) -> None:
    verify()
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise RuntimeError('The copied LinuxKit VM launcher requires Apple Silicon macOS')
    server = server.expanduser().resolve(strict=True)
    if not server.is_dir():
        raise RuntimeError(f'Bedrock directory missing: {server}')
    required = ('bedrock_server', 'server.properties', '.cinter/glibc-x86_64/ld-linux-x86-64.so.2', '.cinter/cinter-nethernet-probe')
    for filename in required:
        if not (server / filename).is_file():
            raise RuntimeError(f'Bedrock runtime component missing: {server / filename}')
    guest = verify_guest()
    launcher = guest / 'CinterBDSVM'
    if not launcher.is_file():
        raise RuntimeError(f'Missing signed Terminal VM launcher: {launcher}')
    print(f'[CinterForgeTerminal LinuxKit] launching official Bedrock runtime from {server}', flush=True)
    _call('/bin/sh', str(guest / 'run-mac-bds.sh'), str(server))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('setup', 'build', 'stage', 'test', 'launch', 'verify'))
    parser.add_argument('--server', type=Path)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args(argv)
    if not (REPO / 'Cinter').is_file():
        raise RuntimeError('LinuxKit lifecycle must execute from CinterForgeTerminal checkout')
    if args.action == 'setup':
        BUILDS.mkdir(parents=True, exist_ok=True)
    elif not BUILDS.is_dir():
        raise RuntimeError('Setup prerequisites missing; run ./Cinter setup all')
    if args.action == 'setup': setup()
    if args.action == 'build': verify_guest()  # Build consumes Setup output; never recreates it.
    if args.action == 'stage': stage_guest()
    if args.action == 'test': test(offline=args.offline)
    if args.action == 'verify': verify_guest()
    if args.action == 'launch':
        if not args.server:
            parser.error('launch requires --server with the already provisioned official Bedrock directory')
        launch(args.server)
    return 0

if __name__ == '__main__':
    try: raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print('[CinterForgeTerminal LinuxKit] ' + str(error), file=sys.stderr, flush=True)
        raise SystemExit(1)
