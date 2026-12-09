"""Terminal-specific official archive delegation; generic guest inputs are ServerSDK-owned."""
from pathlib import Path
from host.lifecycle.server_sdk import import_member
_impl = import_member('Bedrock.Hosting.LinuxKit.guest_inputs')
_require_elf = _impl._require_elf
provision_guest_runtime = _impl.provision_guest_runtime

def official_bedrock_archive(repo: Path, target: str = 'linux') -> Path:
    """Read-only lookup through the CraftMaster-owned archive cache."""
    from host.lifecycle.craftmaster_dependency import craftmaster_bedrock_module
    builds = repo.resolve().parent / 'Builds'
    return craftmaster_bedrock_module(builds, 'CinterForgeLifecycleBedrock').official_bedrock_archive(builds, target)


def prepare_official_bedrock_archive(repo: Path, target: str = 'linux') -> Path:
    """Delegate Setup-only acquisition, verification and legacy-cache reuse."""
    import platform
    from host.lifecycle.craftmaster_dependency import craftmaster_bedrock_module
    builds = repo.resolve().parent / 'Builds'
    system = {'Darwin': 'mac', 'Linux': 'linux', 'Windows': 'win'}[platform.system()]
    return craftmaster_bedrock_module(builds, 'CinterForgeLifecycleBedrock').prepare_official_bedrock_archive(
        builds, target, system=system, app='CinterForgeTerminal')


