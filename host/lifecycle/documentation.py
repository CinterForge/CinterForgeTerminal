"""Terminal product Build integration for the reusable Server Markdown compiler."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

PDF_NAME = 'CinterForge Documentation.pdf'


def built_pdf(builds: Path) -> Path:
    return Path(builds) / 'Intermediates/CinterForgeTerminal/Documentation' / PDF_NAME


def build_documentation(repo: Path, builds: Path) -> Path:
    """Render via the native Setup-verified Server RuntimeEnv; never acquire tools."""
    import sys
    webapp = str(repo / 'webapp')
    if webapp not in sys.path:
        sys.path.insert(0, webapp)
    from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
    launcher, server, env = runtime_if_context(_server_environment_root(builds), builds)
    source = repo / 'docs/Documentation'
    output = built_pdf(builds)
    subprocess.run([str(launcher), '-B', '-m', 'cf.io.CinterMarkdownPDF', str(source),
                    str(output), '--title', 'CinterForge Documentation'],
                   cwd=server, env=env, check=True, stdin=subprocess.DEVNULL)
    from webapp.runtime.CinterForgePaths import projects_root
    projects = projects_root()
    destination = projects / PDF_NAME
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError('Unsafe Projects documentation PDF path: ' + str(destination))
    projects.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='DocumentationPDF-', dir=projects) as scratch:
        pending = Path(scratch) / PDF_NAME
        shutil.copyfile(output, pending)
        os.replace(pending, destination)
    print('[Documentation Build] Updated ' + str(destination), flush=True)
    return output
