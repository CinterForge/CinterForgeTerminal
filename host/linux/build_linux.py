"""Compatibility import of ServerSDK-owned LinuxKit code."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from host.lifecycle.server_sdk import import_member
_impl = import_member('Bedrock.Hosting.LinuxKit.build_linux')
globals().update({k:v for k,v in vars(_impl).items() if not k.startswith('__')})
if __name__ == "__main__":
    raise SystemExit(_impl.main())
