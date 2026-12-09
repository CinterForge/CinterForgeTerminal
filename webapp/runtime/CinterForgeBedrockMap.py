"""Compatibility import of the ServerSDK-owned Bedrock map renderer."""
import runpy
from runtime.CinterForgeServerResources import resource
_impl = runpy.run_path(str(resource('Bedrock/Display/CinterForgeBedrockMap.py','bedrock_display/CinterForgeBedrockMap.py')))
globals().update({k:v for k,v in _impl.items() if not k.startswith('__')})
