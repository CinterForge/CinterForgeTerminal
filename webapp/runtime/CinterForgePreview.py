"""Read-only, capability-scoped HTML preview on the existing Terminal listener.

Documents run in an opaque sandbox (never allow-same-origin). The capability
exposes only browser assets in the selected document directory, expires, and
is revoked when the workspace changes. No privileged Terminal API is bridged.
"""
from pathlib import Path
from urllib.parse import quote, unquote
import mimetypes
import json
import re
import secrets
import time

PREFIX = '/code/preview/'
TTL = 7200
TYPES = {'.html':'text/html', '.htm':'text/html', '.js':'text/javascript', '.mjs':'text/javascript', '.wasm':'application/wasm', '.json':'application/json', '.ulx':'application/octet-stream', '.zblorb':'application/octet-stream', '.glb':'model/gltf-binary', '.gltf':'model/gltf+json', '.bin':'application/octet-stream'}
ALLOWED = frozenset(TYPES) | frozenset('.css .svg .png .jpg .jpeg .webp .gif .avif .ico .woff .woff2 .ttf .otf .mp3 .ogg .wav .mp4 .webm .txt .xml .pdf .z1 .z2 .z3 .z4 .z5 .z6 .z7 .z8'.split())

# No API proxy, auth token, filesystem path, or privileged operation is sent
# across this bridge. The containing editor validates source and capability URL.
BRIDGE = '''<script>(function(){
const report=()=>parent.postMessage({type:'cinterforge-preview-location',url:location.href},'*');
addEventListener('DOMContentLoaded',report);addEventListener('pageshow',report);addEventListener('hashchange',report);addEventListener('popstate',report);
addEventListener('message',e=>{
 if(e.source!==parent)return;
 if(e.data?.type==='cinterforge-preview-reload'){location.reload();return;}
 if(e.data?.type!=='cinterforge-ui-css'||!/(?:^|\/)(HUD|Character)\.html$/.test(location.pathname))return;
 const name=location.pathname.split('/').pop().replace(/\.html$/,'.css');
 if(typeof e.data.css!=='string'||e.data.css.length>262144)return;
 for(const link of document.querySelectorAll('link[rel=stylesheet]'))if(new URL(link.href).pathname===location.pathname.replace(/\.html$/,'.css'))link.disabled=true;
 let style=document.getElementById('cf-editor-css');if(!style){style=document.createElement('style');style.id='cf-editor-css';document.head.append(style);}style.textContent=e.data.css;
});
for(const method of ['pushState','replaceState']){const original=history[method];history[method]=function(...args){const result=original.apply(this,args);report();return result;};}
const scope=location.pathname.split('/').slice(0,4).join('/')+'/';
function local(value){try{const u=new URL(value,location.href);return u.origin===location.origin&&u.pathname.startsWith(scope);}catch(_){return false;}}
addEventListener('click',e=>{const a=e.target.closest?.('a[href]');if(a&&!local(a.href)&&!(a.hasAttribute('download')&&a.href.startsWith('blob:'))){e.preventDefault();parent.postMessage({type:'cinterforge-preview-blocked'},'*');}},true);
addEventListener('submit',e=>{if(!local(e.target.action)||String(e.target.method).toLowerCase()!=='get'){e.preventDefault();parent.postMessage({type:'cinterforge-preview-blocked'},'*');}},true);
})();</script>'''


def open_preview(workspace, file: Path, token=None, *, private_root=None):
    if not file.is_file() or file.suffix.lower() not in ('.html','.htm'):
        raise ValueError('Select an existing HTML document')
    # Website pages share the authored site root, including nested faculty pages.
    # Generated Site and Game pages share their own root. Other documents use their own folder.
    root = file.parent
    for ancestor in file.parents:
        if ancestor.name == 'Play' or (ancestor.name in ('Game', 'Site') and ancestor.parent.name.startswith('STORY-')) or (ancestor.name == 'craftu' and ancestor.parent.name in ('Data','data')):
            root = ancestor
            break
    if not any(root.is_relative_to(p) for _,p in workspace.roots):
        root = file.parent
    if private_root is not None:
        preview_base = workspace.writable_root / 'Intermediates/CinterForgeTerminal/StoryPreview'
        root = Path(private_root)
        if (root.name != 'Site' or root.parent.parent != preview_base or
                not re.fullmatch(r'[a-f0-9]{64}', root.parent.name) or
                not file.resolve().is_relative_to(root.resolve()) or
                any(p.is_symlink() for p in (file, *file.parents))):
            raise PermissionError('Unsafe private Website preview')
    now = time.monotonic()
    entries = workspace.html_previews
    for key, (_,_,expires) in list(entries.items()):
        if expires <= now:
            entries.pop(key,None)
    if token not in entries or entries[token][:2] != (root, file):
        if len(entries) >= 64:
            entries.pop(next(iter(entries)))
        token = secrets.token_hex(24)
    entries[token] = (root, file, now+TTL)
    return {'url': PREFIX+token+'/'+quote(file.relative_to(root).as_posix(),safe='/'), 'session':token}


def resolve_preview(workspace, path):
    match = re.fullmatch(re.escape(PREFIX)+r'([a-f0-9]{48})/(.+)',path)
    if not match:
        raise FileNotFoundError('Preview not found')
    token, relative = match[1],unquote(match[2])
    with workspace.lock:
        entry = workspace.html_previews.get(token)
        if not entry or entry[2] <= time.monotonic():
            raise FileNotFoundError('Preview expired; reopen it')
        root, _, _ = entry
        parts = relative.split('/')
        if any(not p or p.startswith('.') or p == '__MACOSX' or '\\' in p or '\x00' in p for p in parts):
            raise FileNotFoundError('Unsafe preview path')
        file = root.joinpath(*parts)
        if any(p.is_symlink() for p in (file,*file.parents) if p == root or root in p.parents):
            raise FileNotFoundError('Preview symlinks are not served')
        if not file.is_file() or not file.resolve().is_relative_to(root.resolve()) or file.suffix.lower() not in ALLOWED:
            raise FileNotFoundError('Preview resource not found')
        if file.stat().st_size > 64*1024*1024:
            raise FileNotFoundError('Preview resource exceeds 64 MiB')
        return token,file


def serve_preview(handler, path, *, head=False):
    if not path.startswith(PREFIX):
        return False
    # Opaque frames cannot present the Code origin; the random read-only URL
    # is the capability. Only its own resources allow Origin:null CORS.
    try:
        token,file = resolve_preview(handler.server.code_workspace,path)
        origin = handler.headers.get('Origin')
        host = handler.headers.get('Host','')
        if not re.fullmatch(r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?',host):
            raise FileNotFoundError('Invalid preview host')
        if origin not in (None,'null','http://'+host):
            raise FileNotFoundError('Preview origin not allowed')
        ctype = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
        content = file.read_bytes()
        scope = 'http://'+host+PREFIX+token+'/'
        if ctype == 'text/html':
            source = content.decode('utf-8-sig')
            # Keep the original doctype and document mode; bridge after <head>.
            match = re.search(r'<head(?:\s[^>]*)?>',source,re.I)
            if match: source = source[:match.end()]+BRIDGE+source[match.end():]
            else:
                doctype = re.match(r'\s*<!doctype[^>]*>',source,re.I)
                offset = doctype.end() if doctype else 0
                source = source[:offset]+BRIDGE+source[offset:]
            content=source.encode('utf-8');ctype += '; charset=utf-8'
        handler.send_response(200)
        for key,value in {'Content-Type':ctype,'Content-Length':str(len(content)), 'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Access-Control-Allow-Origin':'null','Content-Security-Policy':f"sandbox allow-scripts allow-forms allow-downloads; default-src 'none'; script-src {scope} 'unsafe-inline' 'wasm-unsafe-eval'; style-src {scope} 'unsafe-inline'; img-src {scope} data: blob:; font-src {scope} data:; media-src {scope} blob: data:; connect-src {scope}; worker-src {scope} blob:; frame-src {scope}; form-action {scope}; base-uri 'none'; object-src 'none'; frame-ancestors 'self'"}.items():
            handler.send_header(key,value)
        handler.end_headers()
        if not head: handler.wfile.write(content)
    except (OSError,UnicodeError,ValueError):
        handler._json(404,{'error':'Preview resource unavailable; reopen preview if expired'})
    return True


def serve_site_talk(handler, path):
    """Narrow POST capability for generated Site dialogue; never proxy APIs."""
    match = re.fullmatch(re.escape(PREFIX)+r'([a-f0-9]{48})/talk', path)
    if not match:
        return False
    origin = handler.headers.get('Origin')
    host = handler.headers.get('Host', '')
    if (not re.fullmatch(r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?', host)
            or origin not in ('null', 'http://'+host)):
        handler._json(403, {'error': 'Site Talk origin not allowed'})
        return True
    try:
        if handler.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'text/plain':
            raise ValueError('Expected a plain JSON request body')
        length = int(handler.headers.get('Content-Length', '0'))
        if not 0 < length <= 32768:
            raise ValueError('Invalid Talk request length')
        body = json.loads(handler.rfile.read(length))
        if not isinstance(body, dict):
            raise ValueError('Expected a Talk request object')
        result = handler.server.code_workspace.site_talk_operation(match[1], body)
        status, response = 200, {'ok': True, **result}
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, ImportError) as exc:
        status = 403 if isinstance(exc, PermissionError) else 400
        response = {'error': str(exc)[:240]}
    content = json.dumps(response, ensure_ascii=True).encode('utf-8')
    handler.send_response(status)
    for key, value in {'Content-Type':'application/json; charset=utf-8',
                       'Content-Length':str(len(content)), 'Cache-Control':'no-store',
                       'X-Content-Type-Options':'nosniff', 'Access-Control-Allow-Origin':origin,
                       'Referrer-Policy':'no-referrer'}.items():
        handler.send_header(key,value)
    handler.end_headers()
    handler.wfile.write(content)
    return True
