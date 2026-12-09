"""Compatibility import of ServerSDK-owned LinuxKit code."""
from host.lifecycle.server_sdk import import_member
_impl = import_member('Bedrock.Hosting.LinuxKit.bedrock_launcher')
globals().update({k:v for k,v in vars(_impl).items() if not k.startswith('__')})
