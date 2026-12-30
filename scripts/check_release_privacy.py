"""Check release inputs and archive contents without printing suspected secrets."""
import argparse
import io
import os
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import sys
import zipfile
import zlib

PRIVATE_PATH = re.compile(rb'(?:[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\x00\r\n"<>]+|/(?:home|Users)/[A-Za-z0-9_.-]+/)', re.I)
SECRET = re.compile(rb'(?:-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b|\bAKIA[0-9A-Z]{16}\b|https?://[^\s/"\x27]+:[^\s/"\x27]+@)')
PUBLIC_CREDITS = (b'Author: Karliky / BugCraft', b'Glide Aholic is authored by Karliky / BugCraft')
PRIVATE_NAMES = re.compile(r'^(?:\.env(?:\..*)?|credential(?:s)?(?:\..*)?|secrets?(?:\..*)?|id_(?:rsa|ed25519).*|MEMORY\.md|AGENTS\.md|Gw2(?:-64)?\.exe|Gw2\.dat|Local\.dat)$', re.I)
LOCAL_DIRS = {'.git', '.ssh', '.aws', '.codex', '.agents', '.vs', 'state', 'runtime', 'data', 'imports', 'installations'}


def text_findings(data):
    findings = set()
    representations = [data]
    for offset in (0, 1):
        value = data[offset:]
        if len(value) % 2:
            value = value[:-1]
        for encoding in ('utf-16le', 'utf-16be'):
            representations.append(value.decode(encoding, 'ignore').encode('utf-8'))
    markers = [value.strip().encode('utf-8').lower() for value in os.environ.get('GLIDE_PRIVATE_MARKERS', '').split(';') if value.strip()]
    for value in representations:
        for credit in PUBLIC_CREDITS:
            value = value.replace(credit, b'')
        if PRIVATE_PATH.search(value):
            findings.add('personal-filesystem-path')
        if SECRET.search(value):
            findings.add('possible-credential')
        if any(marker in value.lower() for marker in markers):
            findings.add('private-marker')
    return findings


def png_metadata(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        return []
    offset, result = 8, []
    while offset + 12 <= len(data):
        length = struct.unpack_from('>I', data, offset)[0]
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        if offset + 12 + length > len(data):
            raise ValueError('Truncated PNG')
        if kind in (b'tEXt', b'iTXt', b'eXIf'):
            result.append(payload)
        elif kind == b'zTXt':
            _, compressed = payload.split(b'\0', 1)
            decoder = zlib.decompressobj()
            value = decoder.decompress(compressed[1:], 1024 * 1024)
            if decoder.unconsumed_tail:
                raise ValueError('PNG metadata exceeds limit')
            result.append(value)
        offset += length + 12
    return result


def findings(name, data, runtime=False):
    path = PurePosixPath(name)
    result = set()
    if path.is_absolute() or any(part in ('', '.', '..') for part in name.split('/')) or '\\' in name:
        result.add('unsafe-archive-path')
    if PRIVATE_NAMES.fullmatch(path.name) and path.name not in ('.env.example', '.env.sample'):
        result.add('private-or-game-file')
    if any(part.lower() in LOCAL_DIRS for part in path.parts):
        result.add('local-data-directory')
    if path.suffix.lower() in ('.pdb', '.ilk', '.obj', '.dmp', '.pcap', '.pcapng', '.har', '.pfx', '.p12', '.key', '.db', '.sqlite', '.sqlite3', '.log', '.dat'):
        result.add('local-or-debug-file')
    if path.suffix.lower() == '.png':
        for value in png_metadata(data):
            result.update(text_findings(value))
    else:
        result.update(text_findings(data))
    if data.startswith(b'MZ'):
        for match in re.finditer(b'RSDS', data):
            start = match.start() + 24
            end = data.find(b'\0', start, start + 4096)
            value = data[start:end] if end >= start else b''
            if value.lower().endswith(b'.pdb') and (b'/' in value or b'\\' in value):
                result.add('embedded-pdb-directory')
    return sorted(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--zip', action='append', type=Path, default=[])
    args = parser.parse_args()
    if not args.source and not args.zip:
        parser.error('Provide --source or --zip')
    checked, problems = 0, []
    if args.source:
        root = args.source.resolve()
        names = subprocess.check_output(['git', '-c', 'core.quotepath=false', '-C', str(root), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'])
        for name in sorted(set(names.decode('utf-8').split('\0')) - {''}):
            file = root / name
            if file.is_symlink():
                problems.append((name, 'source-symlink'))
                continue
            checked += 1
            problems.extend((name, finding) for finding in findings(name, file.read_bytes()))
    for archive in args.zip:
        with zipfile.ZipFile(archive) as bundle:
            seen = set()
            for entry in bundle.infolist():
                if entry.filename in seen:
                    problems.append((entry.filename, 'duplicate-zip-entry'))
                seen.add(entry.filename)
                if entry.is_dir():
                    continue
                checked += 1
                problems.extend((entry.filename, finding) for finding in findings(entry.filename, bundle.read(entry)))
    for name, finding in problems:
        print(f'{name}: {finding}', file=sys.stderr)
    print(f'Privacy audit: {checked} files inspected; {len(problems)} findings.')
    return bool(problems)


if __name__ == '__main__':
    raise SystemExit(main())
