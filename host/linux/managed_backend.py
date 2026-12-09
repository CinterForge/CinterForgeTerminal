"""Compatibility import of the shared LinuxKit producer."""
from host.lifecycle.server_sdk import import_member
_impl = import_member('Bedrock.Hosting.LinuxKit.managed_backend')
globals().update({k:v for k,v in vars(_impl).items() if not k.startswith('__')})
