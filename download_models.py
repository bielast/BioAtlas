"""Fetch and authenticate BioAtlas model files using HTTPS or a local parts directory."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request
import http.client
import tempfile
import time

ROOT = Path(__file__).resolve().parent
REPO = 'bielast/BioAtlas'
# The model files are versioned independently of the application.
TAG = 'v1.0.0'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def valid(path, size, sha):
    return path.is_file() and path.stat().st_size == size and digest(path) == sha


def fetch(name, size, sha, source, cache):
    if Path(name).name != name:
        raise ValueError('Unexpected part name')
    if source:
        part = source / name
        if not valid(part, size, sha):
            raise ValueError(f'Missing or corrupt local file: {name}')
        return part
    part = cache / name
    if valid(part, size, sha):
        return part
    for attempt in range(3):
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            candidate = Path(tmp) / name
            url = f'https://github.com/{REPO}/releases/download/{TAG}/{name}'
            try:
                with urllib.request.urlopen(url, timeout=120) as response, candidate.open('wb') as out:
                    shutil.copyfileobj(response, out, 1024 * 1024)
            except (OSError, EOFError, http.client.HTTPException) as exc:
                print(name, type(exc).__name__, flush=True)
            if valid(candidate, size, sha):
                candidate.replace(part)
                print('Verified', name, flush=True)
                return part
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f'Could not verify {name}. Check network access or use --parts.')


def install(entry, opts):
    name, meta = entry
    if Path(name).name != name:
        raise ValueError('Unexpected target name')
    target = ROOT / name
    if valid(target, meta['size'], meta['sha256']):
        print('OK', name)
        return
    if opts.check:
        raise ValueError(f'Missing or invalid: {name}')
    if target.exists() and not opts.replace:
        raise FileExistsError(f'{name} differs. Back it up and use --replace to repair.')
    cache = ROOT / '.model-cache'
    cache.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=ROOT, suffix='.part', delete=False) as out:
        tmp = Path(out.name)
    try:
        with tmp.open('wb') as out:
            for part in meta['parts']:
                path = fetch(*part, opts.parts, cache)
                with path.open('rb') as src:
                    shutil.copyfileobj(src, out, 1024 * 1024)
        if not valid(tmp, meta['size'], meta['sha256']):
            raise ValueError(f'Assembled file did not pass verification: {name}')
        tmp.replace(target)
        print('Installed', name, flush=True)
        if not opts.parts:
            for part, _, _ in meta['parts']:
                (cache / part).unlink(missing_ok=True)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify installed files without downloading')
    parser.add_argument('--parts', type=Path, help='Offline directory of release parts')
    parser.add_argument('--replace', action='store_true', help='Replace mismatched model files after verification')
    parser.add_argument('--jobs', type=int, choices=range(1, 7), default=2)
    opts = parser.parse_args()
    files = json.loads((ROOT / 'models.json').read_text('utf8'))
    with concurrent.futures.ThreadPoolExecutor(opts.jobs) as pool:
        list(pool.map(lambda entry: install(entry, opts), files.items()))


if __name__ == '__main__':
    main()
