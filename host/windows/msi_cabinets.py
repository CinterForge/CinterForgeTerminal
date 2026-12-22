"""Bounded, offline MSZIP cabinet media for the Windows MSI producer.

wixl 0.106 accepts only File.DiskId=1 and discards external cabinet streams.
The installer producer imports the complete File and Media tables into its
small compiled database. Generate the CABs in verified File.Sequence order.
The MSI retains ownership of every installed file (repair/uninstall included).
"""
from __future__ import annotations

import hashlib
import re
import struct
import zlib
from pathlib import Path

CAB_BYTES = 512 * 1024 * 1024
CAB_FILES = 8000
MAX_FILE_BYTES = 1536 * 1024 * 1024
MAX_MEDIA = 80
FEATURE_COMPONENTS = 1000
BLOCK = 32768
HEADER = struct.Struct('<4sIIIIIBBHHHHH')
FOLDER = struct.Struct('<IHH')
FILE = struct.Struct('<IIHHHH')
DATA = struct.Struct('<IHH')
FILE_ID = re.compile(r'F[0-9a-f]{28}\Z')
CAB_NAME = re.compile(r'cf[0-9]{6}\.cab\Z')


def file_id(name: str) -> str:
    return 'F' + hashlib.sha1(name.lower().encode()).hexdigest()[:28]


def cabinet_name(disk: int) -> str:
    return f'cf{disk:06d}.cab'


def plan_media(sizes: dict[str, int], *, max_bytes: int = CAB_BYTES,
               max_files: int = CAB_FILES) -> dict[str, int]:
    """Keep cabinets bounded and reject ambiguous Windows paths before wixl."""
    if not 1 <= max_files <= CAB_FILES or not 1 <= max_bytes <= MAX_FILE_BYTES:
        raise ValueError('Invalid cabinet policy')
    media: dict[str, int] = {}
    aliases: dict[str, str] = {}
    ids: set[str] = set()
    disk, count, total = 1, 0, 0
    for name, size in sorted(sizes.items()):
        parts = name.split('/')
        if (not parts or any(not part or part in ('.', '..') or
                part.rstrip(' .') != part or any(c in part for c in '\\:*?"<>|') or
                any(ord(c) < 32 for c in part) for part in parts)):
            raise RuntimeError('Unsafe Windows MSI member: ' + name)
        if any(part.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL',
                  *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
               for part in parts):
            raise RuntimeError('Reserved Windows MSI member: ' + name)
        for i in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:i]); key = prefix.casefold()
            if i < len(parts) and prefix in sizes:
                raise RuntimeError('Windows MSI file is also a directory: ' + prefix)
            if aliases.setdefault(key, prefix) != prefix:
                raise RuntimeError('Case-colliding Windows MSI paths: ' + aliases[key] + ' / ' + prefix)
        ident = file_id(name)
        if ident in ids:
            raise RuntimeError('Duplicate Windows MSI File identifier: ' + name)
        ids.add(ident)
        if not isinstance(size, int) or not 0 <= size <= MAX_FILE_BYTES:
            raise RuntimeError(f'Windows MSI member exceeds bounded cabinet capacity: {name} ({size} bytes)')
        if count and (count >= max_files or total + size > max_bytes):
            disk += 1; count = total = 0
        if disk > MAX_MEDIA:
            raise RuntimeError('Windows MSI exceeds 80 cabinet media; split runtime/data ownership before publishing')
        media[name] = disk
        count += 1; total += size
    return media


def _header(length: int, count: int, start: int, blocks: int) -> bytes:
    return (HEADER.pack(b'MSCF', 0, length, 0, HEADER.size + FOLDER.size, 0,
                        3, 1, 1, count, 0, 0, 0) + FOLDER.pack(start, blocks, 1))


def _block_checksum(compressed: bytes, uncompressed_size: int) -> int:
    """CFDATA parity: little-endian words, big-endian trailing 1–3 bytes.

    Includes the two 16-bit sizes and all compressed bytes (including CK).
    Even readers which require the optional checksum must accept our media.
    """
    end = len(compressed) & ~3
    value = len(compressed) | (uncompressed_size << 16)
    for (word,) in struct.iter_unpack('<I', compressed[:end]):
        value ^= word
    return value ^ int.from_bytes(compressed[end:], 'big')


def write_cabinet(path: Path, files: list[tuple[str, Path, int, str]]) -> dict:
    """Write independent MSZIP blocks; source hashes must match the Build receipt.

    The order is supplied by the *compiled* MSI File table, not filesystem order.
    Write real CFDATA checksums for strict CAB readers, and verify every
    decompressed file against its original SHA-256 before sealing the release.
    """
    if not files or len(files) > CAB_FILES:
        raise RuntimeError('Invalid Windows cabinet file count')
    if path.exists() or path.is_symlink():
        raise RuntimeError('Windows cabinet candidate already exists: ' + str(path))
    table = bytearray(); offset = 0; ids = set()
    for ident, source, size, digest in files:
        if (not FILE_ID.fullmatch(ident) or ident in ids or not 0 <= size <= MAX_FILE_BYTES or
                not re.fullmatch(r'[0-9a-f]{64}', digest) or source.is_symlink() or not source.is_file()):
            raise RuntimeError('Invalid Windows cabinet input: ' + ident)
        ids.add(ident)
        # DOS date 1980-01-01; fixed metadata makes equivalent payloads reproducible.
        table.extend(FILE.pack(size, offset, 0, 0x21, 0, 0x20) + ident.encode('ascii') + b'\0')
        offset += size
    if offset > max(CAB_BYTES, max(size for _, _, size, _ in files)):
        raise RuntimeError('Windows cabinet exceeds its planned byte budget')
    start = HEADER.size + FOLDER.size + len(table)
    blocks = (offset + BLOCK - 1) // BLOCK
    if blocks > 65535:
        raise RuntimeError('Windows cabinet data block count overflow')
    try:
        with path.open('xb') as out:
            out.write(_header(0, len(files), start, blocks)); out.write(table)
            pending = bytearray()
            def emit(raw: bytes) -> None:
                compressor = zlib.compressobj(level=3, wbits=-15)
                compressed = b'CK' + compressor.compress(raw) + compressor.flush()
                out.write(DATA.pack(_block_checksum(compressed, len(raw)), len(compressed), len(raw)))
                out.write(compressed)
            for ident, source, expected, expected_sha in files:
                digest = hashlib.sha256(); read = 0
                with source.open('rb') as stream:
                    while block := stream.read(BLOCK - len(pending)):
                        digest.update(block); read += len(block); pending.extend(block)
                        if len(pending) == BLOCK:
                            emit(bytes(pending)); pending.clear()
                if read != expected or digest.hexdigest() != expected_sha:
                    raise RuntimeError('Windows cabinet input changed after Build: ' + str(source))
            if pending:
                emit(bytes(pending))
            length = out.tell()
            if length >= 2**31:
                raise RuntimeError('Windows cabinet exceeds 2 GiB')
            out.seek(0); out.write(_header(length, len(files), start, blocks))
        verify_cabinet(path, files)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                digest.update(block)
        return {'bytes': path.stat().st_size, 'sha256': digest.hexdigest()}
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def verify_cabinet(path: Path, files: list[tuple[str, Path, int, str]]) -> None:
    """Verify all file metadata and uncompressed bytes before release."""
    with path.open('rb') as stream:
        header = HEADER.unpack(stream.read(HEADER.size))
        signature, r1, length, r2, table_start, r3, minor, major, folders, count, flags, setid, index = header
        start, blocks, compression = FOLDER.unpack(stream.read(FOLDER.size))
        if (signature != b'MSCF' or length != path.stat().st_size or
                (r1, r2, r3, flags, setid, index) != (0,)*6 or
                (minor, major, folders, compression) != (3, 1, 1, 1) or
                table_start != stream.tell() or count != len(files)):
            raise RuntimeError('Invalid Windows cabinet header: ' + str(path))
        offset = 0
        for ident, _, size, _ in files:
            actual_size, actual_offset, folder, _, _, _ = FILE.unpack(stream.read(FILE.size))
            if (actual_size, actual_offset, folder) != (size, offset, 0) or stream.read(len(ident)+1) != ident.encode('ascii')+b'\0':
                raise RuntimeError('Windows cabinet file table mismatch: ' + ident)
            offset += size
        if stream.tell() != start or blocks != (offset + BLOCK - 1)//BLOCK:
            raise RuntimeError('Windows cabinet folder extent mismatch')
        def decoded_blocks():
            for i in range(blocks):
                checksum, compressed, size = DATA.unpack(stream.read(DATA.size))
                data = stream.read(compressed)
                if len(data) != compressed or data[:2] != b'CK':
                    raise RuntimeError('Invalid Windows cabinet MSZIP block')
                if checksum != _block_checksum(data, size):
                    raise RuntimeError(f'Windows cabinet CFDATA checksum mismatch: {path.name}, block {i + 1}')
                decoder = zlib.decompressobj(wbits=-15)
                raw = decoder.decompress(data[2:]) + decoder.flush()
                if not decoder.eof or decoder.unused_data or len(raw) != size or size != min(BLOCK, offset - i*BLOCK):
                    raise RuntimeError('Windows cabinet decompression mismatch')
                yield raw
        decoded = iter(decoded_blocks()); current = b''
        for ident, _, size, expected_sha in files:
            digest = hashlib.sha256(); left = size
            while left:
                if not current:
                    current = next(decoded)
                take = min(left, len(current)); digest.update(current[:take]); current = current[take:]; left -= take
            if digest.hexdigest() != expected_sha:
                raise RuntimeError('Windows cabinet payload SHA-256 mismatch: ' + ident)
        if current or next(decoded, None) is not None or stream.read(1):
            raise RuntimeError('Unexpected bytes after Windows cabinet payload')
