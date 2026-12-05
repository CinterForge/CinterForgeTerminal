"""Read-only Sponge schematic geometry for the Code layout preview.

No conversion, cache files, or arbitrary filesystem reads. Match CraftMaster's
full source dimensions and lowest non-air source Y (v2/v3 palette VarInts).
"""
from functools import lru_cache
import gzip
import io
from pathlib import Path, PurePosixPath
import struct

AIR = {'minecraft:air', 'minecraft:cave_air', 'minecraft:void_air', 'minecraft:structure_void'}
LIMIT = 64 * 1024 * 1024


def _geometry(raw, projections=False):
    stream = io.BytesIO(raw)
    def read(n):
        if n < 0 or n > len(raw) - stream.tell():
            raise ValueError('Truncated schematic NBT')
        return stream.read(n)
    def num(fmt):
        return struct.unpack('>' + fmt, read(struct.calcsize(fmt)))[0]
    def string():
        return read(num('H')).decode('utf-8')
    def value(tag, depth=0, keep=True):
        if depth > 64:
            raise ValueError('NBT nesting limit')
        if 1 <= tag <= 6:
            return num('bhiqfd'[tag-1])
        if tag == 7:
            n = num('i')
            return read(n) if keep else (read(n) and None)
        if tag == 8:
            return string()
        if tag == 9:
            kind, count = num('B'), num('i')
            if count < 0 or count > len(raw) or (count and not kind):
                raise ValueError('Invalid NBT list')
            for _ in range(count):
                value(kind, depth+1, False)
            return None
        if tag == 10:
            out = {}
            while (kind := num('B')):
                key = string()
                item = value(kind, depth+1, keep and key not in ('BlockEntities','Entities','Metadata','Biomes'))
                if keep:
                    out[key] = item
            return out if keep else None
        if tag in (11, 12):
            read(num('i') * (4 if tag == 11 else 8))
            return None
        raise ValueError('Unsupported NBT tag')
    if num('B') != 10:
        raise ValueError('Expected compound NBT')
    string()
    root = value(10)
    if stream.tell() != len(raw):
        raise ValueError('Trailing NBT')
    root = root.get('Schematic', root)
    if root.get('Version') not in (2, 3):
        raise ValueError('Expected Sponge v2 or v3 schematic')
    w,h,d = (root[k] for k in ('Width','Height','Length'))
    if min(w,h,d) <= 0 or w*h*d > 8_000_000:
        raise ValueError('Invalid schematic size')
    blocks = root.get('Blocks', root)
    palette = {i: name.split('[',1)[0].removesuffix('{}') for name,i in blocks['Palette'].items()}
    payload = blocks.get('Data', blocks.get('BlockData'))
    count = shift = n = 0
    lowest = None
    if projections:
        # Sparse surfaces, sampled only for large schematics. All block data
        # is still parsed and validated. Palette names remain available.
        step = max(1, (max(w,h,d) + 511)//512)
        top, front, right, voxels = {}, {}, {}, {}
        # Bound 3D geometry independently of the orthographic projections.
        voxel_step = 1
        while ((w+voxel_step-1)//voxel_step) * ((h+voxel_step-1)//voxel_step) * ((d+voxel_step-1)//voxel_step) > 90_000:
            voxel_step += 1
    for byte in payload:
        n |= (byte & 127) << shift
        if byte & 128:
            shift += 7
            if shift > 28:
                raise ValueError('Invalid palette VarInt')
            continue
        if n not in palette:
            raise ValueError('Unknown palette index')
        if palette[n] not in AIR:
            y, rem = divmod(count,w*d)
            if lowest is None:
                lowest = y
            if projections:
                z,x = divmod(rem,w)
                k = (x//step,z//step)
                top[k] = n
                k = (x//step,y//step)
                if k not in front or z < front[k][0]:
                    front[k] = (z,n)
                k = (z//step,y//step)
                if k not in right or x > right[k][0]:
                    right[k] = (x,n)
                voxels[(x//voxel_step,y//voxel_step,z//voxel_step)] = n
        count += 1
        n = shift = 0
    if shift or count != w*h*d:
        raise ValueError('Schematic block count mismatch')
    result = {'size': [w,h,d], 'min_y': lowest, 'empty': lowest is None}
    if projections:
        result.update({'step':step, 'palette':palette,
                       'top':[[x,z,n] for (x,z),n in top.items()],
                       'front':[[x,y,n] for (x,y),(_,n) in front.items()],
                       'right':[[z,y,n] for (z,y),(_,n) in right.items()],
                       'voxel_step':voxel_step, 'voxels':[[x,y,z,n] for (x,y,z),n in voxels.items()]})
    return result


@lru_cache(maxsize=256)
def _cached_geometry(path, size, mtime, ctime):
    with gzip.open(path, 'rb') as source:
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('Schematic exceeds preview size limit')
    return _geometry(raw)


def schematic_geometry(root: Path, paths):
    if not isinstance(paths, list) or len(paths) > 256:
        raise ValueError('Expected up to 256 schematic paths')
    root = root.resolve()
    result = {}
    for raw in paths:
        if not isinstance(raw, str) or len(raw) > 2048:
            raise ValueError('Invalid schematic path')
        try:
            rel = PurePosixPath(raw)
            if (len(rel.parts) < 2 or rel.parts[0] != 'Assets' or '..' in rel.parts
                    or '\\' in raw or ':' in raw or rel.suffix.lower() != '.schem'):
                raise ValueError('Expected Assets/... .schem path')
            if any(p == '.DS_Store' or p == '__MACOSX' or p.startswith('._') for p in rel.parts):
                raise ValueError('Ignored metadata')
            path = root.joinpath(*rel.parts[1:]).resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Schematic outside Assets library')
            st = path.stat()
            result[raw] = _cached_geometry(str(path), st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        except (OSError, ValueError, KeyError, TypeError, EOFError, struct.error, UnicodeError) as error:
            result[raw] = {'error': str(error)}
    return result


def schematic_preview(path: Path):
    """Decode the same source used by Layout; show real occupied blocks."""
    with gzip.open(path, 'rb') as source:
        raw = source.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError('Schematic exceeds preview size limit')
    return _geometry(raw, projections=True)
