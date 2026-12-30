"""Bind staged release archives to their source and native verification record."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

from check_release_privacy import text_findings

BUILDS = (14075, 14422, 14505, 14812, 49284, 167409, 204489)
STEPS = ('prepared', 'started', 'login', 'enteredWorld', 'movement', 'jump')
ARCHIVES = ('windows', 'source', 'protocol')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def read_info(dist, version):
    info = json.loads((dist / 'build-info.json').read_text(encoding='utf-8'))
    if info['version'] != version or not re.fullmatch('[a-f0-9]{40}', info['sourceCommit']):
        raise ValueError('Unexpected candidate version or source commit')
    for kind in ARCHIVES:
        if sha256(dist / f'glide-aholic-{version}-{kind}.zip') != info.get(kind + 'ZipSha256'):
            raise ValueError('Candidate archive SHA-256 differs')
    return info


def describe(dist, version):
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'], check=True)
    extra = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard'], text=True)
    if extra.strip():
        raise ValueError('Official release candidates require a clean checkout')
    with zipfile.ZipFile(dist / f'glide-aholic-{version}-source.zip') as archive:
        record = archive.read(f'glide-aholic-{version}/SOURCE-SNAPSHOT.txt').decode('ascii').strip()
    snapshot = record.removeprefix('Source snapshot SHA256: ')
    if not re.fullmatch('[a-f0-9]{64}', snapshot):
        raise ValueError('Invalid source snapshot')
    info = {'format': 2, 'version': version, 'sourceCommit': commit, 'sourceSnapshot': snapshot,
            'windowsZipSha256': sha256(dist / f'glide-aholic-{version}-windows.zip'),
            'sourceZipSha256': sha256(dist / f'glide-aholic-{version}-source.zip'),
            'protocolZipSha256': sha256(dist / f'glide-aholic-{version}-protocol.zip'),
            'toolset': 'v143', 'windowsSdk': '10.0.17763.0',
            'runnerImage': os.environ.get('ImageVersion', ''),
            'compilerVersion': os.environ.get('GLIDE_COMPILER_VERSION', '')}
    write(dist / 'build-info.json', info)


def bind(dist, version):
    info = read_info(dist, version)
    report_text = os.environ.get('QA_REPORT_JSON', '')
    if not report_text or text_findings(report_text.encode('utf-8')):
        raise ValueError('Provide a verification record without private paths or credentials')
    report = json.loads(report_text)
    for key in ('sourceCommit', *(kind + 'ZipSha256' for kind in ARCHIVES)):
        if report.get(key) != info[key]:
            raise ValueError('Native verification does not identify this exact candidate')
    rows = report.get('builds', [])
    if len(rows) != len(BUILDS) or {row['build'] for row in rows} != set(BUILDS):
        raise ValueError('Native verification must cover exactly the seven supported builds')
    for row in rows:
        if any(row.get(step) is not True for step in STEPS):
            raise ValueError(f"Build {row['build']} has pending native verification")
    review = report.get('review', {})
    for name in ('inflaterLicense', 'clientAdaptations', 'documentationArtwork', 'toolchainRedistribution'):
        item = review.get(name, {})
        if item.get('status') != 'approved' or not item.get('responsible', '').strip() or not item.get('evidence', '').strip():
            raise ValueError('Publication approval missing: ' + name)
    prefix = f'glide-aholic-{version}/'
    artifacts = []
    with zipfile.ZipFile(dist / f'glide-aholic-{version}-windows.zip') as archive:
        for entry in archive.infolist():
            if not entry.filename.startswith(prefix):
                raise ValueError('Unexpected archive root')
            name = entry.filename[len(prefix):]
            if name in ('SOURCE.txt', 'SHA256SUMS.txt'):
                continue
            data = archive.read(entry)
            artifacts.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest()})
            if name.startswith('bin/'):
                if not re.fullmatch(r'bin/(?:Win32|x64)/Release/(?:glide-(?:server|launcher|accounts|catalog)\.exe|glide-client\.dll|inject32\.exe)', name):
                    raise ValueError('Unexpected product path')
                destination = Path(name)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
    proof = dict(info, builds=rows, artifacts=artifacts)
    write(dist / 'release-verification.json', proof)
    write(dist / 'publication-review.json', dict(review, sourceSnapshot=info['sourceSnapshot']))


def compare(dist, version, other):
    read_info(dist, version)
    for suffix in (*ARCHIVES, 'SHA256SUMS'):
        name = f'glide-aholic-{version}-{suffix}.{"txt" if suffix == "SHA256SUMS" else "zip"}'
        if sha256(dist / name) != sha256(other / name):
            raise ValueError('Draft attachment differs from the tested candidate: ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('describe', 'bind', 'compare'))
    parser.add_argument('--version', required=True)
    parser.add_argument('--dist', type=Path, default=Path('dist'))
    parser.add_argument('--other', type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?', args.version):
        parser.error('Invalid release version')
    if args.action == 'describe':
        describe(args.dist, args.version)
    elif args.action == 'bind':
        bind(args.dist, args.version)
    else:
        if args.other is None:
            parser.error('--other is required for compare')
        compare(args.dist, args.version, args.other)
    print('Release record check passed: ' + args.action)


if __name__ == '__main__':
    main()
