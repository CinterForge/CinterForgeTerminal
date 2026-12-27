"""Terminal build adapter for the Server-owned Code-OSS extension producer."""
from pathlib import Path
import sys

SERVER = Path(__file__).resolve().parents[3] / 'CinterForgeServer'
OWNER = SERVER / 'cf/ifserver/maintenance/extension_bundle.py'
if not OWNER.is_file():
    raise FileNotFoundError(f'Missing Code-OSS extension owner: {OWNER}')
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))
from cf.ifserver.maintenance import extension_bundle as owner
if Path(owner.__file__).resolve() != OWNER.resolve():
    raise RuntimeError(f'Code-OSS extension producer loaded from an unexpected Server: {owner.__file__}')

authored_extension = owner.authored_extension
render_extension_bundle = owner.render_extension_bundle
build_extension_bundle = owner.build_extension_bundle
extension_fingerprint = owner.extension_fingerprint
stage_extension = owner.stage_extension
