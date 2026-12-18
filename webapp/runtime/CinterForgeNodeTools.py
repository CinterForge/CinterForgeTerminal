"""Relocatable launchers for the managed Node package in symlink-free DevTools ZIPs.

npm and npx resolve JS imports relative to their own real file. Copying the
upstream symlink target into env/bin breaks those imports. Keep the canonical
npm package intact, and use ordinary executable launchers in exported SDKs.
"""
from pathlib import Path
import hashlib
import os
import tempfile

NAMES = ('npm', 'npx')
MEMBER_PREFIX = 'DevTools/Builds/Toolchains/mac/env/'


def cli_relative(name):
    if name not in NAMES:
        raise ValueError('Unknown Node launcher: ' + name)
    return 'lib/node_modules/npm/bin/' + name + '-cli.js'


def launcher_bytes(name):
    return ('#!/bin/sh\n'
            'bin=$(CDPATH= cd "$(dirname "$0")" && pwd -P) || exit 1\n'
            'exec "$bin/node" "$bin/../' + cli_relative(name) + '" "$@"\n').encode()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(prefix, name):
    path = prefix / cli_relative(name)
    if not path.is_file() or not path.resolve().is_relative_to(prefix.resolve()):
        raise RuntimeError('Managed Node package missing or unsafe: ' + str(path))
    return path


def packaged_launchers(prefix):
    """Return ZIP overrides only for verified package-relative entrypoints."""
    prefix = Path(prefix)
    result = {}
    for name in NAMES:
        alias = prefix / 'bin' / name
        cli = _canonical(prefix, name)
        if (not alias.is_file() or not alias.resolve().is_relative_to(prefix.resolve()) or
                alias.read_bytes() not in (cli.read_bytes(), launcher_bytes(name))):
            raise RuntimeError('Unexpected managed Node launcher: ' + str(alias))
        result[MEMBER_PREFIX + 'bin/' + name] = launcher_bytes(name)
    return result


def repair_flattened_launchers(prefix, files=None):
    """Repair only an exact copy of its in-tree CLI; never replace foreign scripts.

    When an archive receipt is available, require both original member hashes.
    The deterministic wrapper is a derived local representation of that member;
    the original archive receipt remains unchanged.
    """
    prefix = Path(prefix)
    for name in NAMES:
        alias = prefix / 'bin' / name
        if not alias.is_file() or alias.is_symlink():
            continue  # normal symlinks/missing executables are checked by probes
        if not alias.resolve().is_relative_to(prefix.resolve()):
            raise RuntimeError('Unsafe Node launcher: ' + str(alias))
        current = alias.read_bytes()
        if current == launcher_bytes(name):
            continue
        cli = prefix / cli_relative(name)
        if not cli.is_file():
            continue  # probe exposes the actual missing package
        cli = _canonical(prefix, name)
        if current != cli.read_bytes():
            continue  # not the known flattening defect
        if files is not None:
            digest = _digest(current)
            if (files.get(MEMBER_PREFIX + 'bin/' + name) != digest or
                    files.get(MEMBER_PREFIX + cli_relative(name)) != digest):
                raise RuntimeError('Flattened Node launcher does not match archive receipt: ' + str(alias))
        fd, temporary = tempfile.mkstemp(prefix='NodeLauncher-', dir=alias.parent)
        temp = Path(temporary)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(launcher_bytes(name))
            temp.chmod(0o755)
            temp.replace(alias)
        finally:
            temp.unlink(missing_ok=True)
        print('[DEVTOOLS] repaired flattened managed launcher: ' + str(alias), flush=True)


def verified_derived_launcher(prefix, member, files):
    """Recognize the exact legacy archive transformation, not arbitrary edits."""
    prefix = Path(prefix)
    for name in NAMES:
        if member != MEMBER_PREFIX + 'bin/' + name:
            continue
        alias = prefix / 'bin' / name
        if (not alias.is_file() or alias.is_symlink() or
                alias.read_bytes() != launcher_bytes(name)):
            return False
        try:
            cli = _canonical(prefix, name)
        except RuntimeError:
            return False
        digest = _digest(cli.read_bytes())
        return (files.get(member) == digest and
                files.get(MEMBER_PREFIX + cli_relative(name)) == digest)
    return False
