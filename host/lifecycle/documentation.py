"""Terminal product Build integration for the reusable Server Markdown compiler."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

PDF_NAME = 'CinterForge Documentation.pdf'


def built_pdf(builds: Path) -> Path:
    return Path(builds) / 'Intermediates/CinterForgeTerminal/Documentation' / PDF_NAME


def developer_browser_available(builds: Path) -> bool:
    """Fast development does not acquire a browser solely for the PDF handbook.

    The Server compiler uses Chrome/Edge or Playwright's existing headless
    Chromium. This check is only for the optional Mac development handbook;
    ordinary release documentation Build remains strict.
    """
    browsers = (Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
                Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'))
    if any(p.is_file() and os.access(p, os.X_OK) for p in browsers):
        return True
    cache = Path(builds) / 'InteractiveFiction/Intermediates/Playwright'
    return any(p.is_file() and os.access(p, os.X_OK)
               for name in ('chrome-headless-shell', 'headless_shell')
               for p in cache.glob('chromium_headless_shell-*/**/' + name))


def build_documentation(repo: Path, builds: Path, *, developer: bool = False) -> Path:
    """Render via the native Setup-verified Server RuntimeEnv; never acquire tools."""
    import sys
    webapp = str(repo / 'webapp')
    if webapp not in sys.path:
        sys.path.insert(0, webapp)
    from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
    launcher, server, env = runtime_if_context(_server_environment_root(builds), builds)
    if developer:
        # The development receipt hashes the current Server compiler, not the
        # copy of it retained inside the RuntimeEnv archive.
        server = repo.parent / 'CinterForgeServer'
        env.update(PYTHONPATH=str(server))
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
