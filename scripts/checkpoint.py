"""Version project inputs and deliverables without modifying working files."""

import argparse
import contextlib
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath


META = '.blockwright/checkpoints'
SHA256 = re.compile(r'[0-9a-f]{64}')
RESERVED = re.compile(r'(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])(?:\..*)?$', re.I)


def portable_path(value):
    name = value.replace('\\', '/')
    parts = name.split('/')
    if (PureWindowsPath(name).drive or any(
            p in ('', '.', '..') or p.casefold() in ('.blockwright', '.git')
            or p.endswith((' ', '.')) or RESERVED.fullmatch(p)
            or any(ord(c) < 32 or c in '<>:"|?*' for c in p) for p in parts)):
        raise ValueError('Use a project-relative portable file path: ' + value)
    return str(PurePosixPath(name))


def safe_join(root, relative):
    """Disallow links and Windows junctions along tracked and metadata paths."""
    current = root
    for part in PurePosixPath(relative).parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Symlink or reparse point: ' + str(current))
    return current


def file_digest(path, sink=None):
    if not path.is_file():
        raise ValueError('Missing or non-regular file: ' + str(path))
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while True:
            data = stream.read(1024 * 1024)
            if not data:
                break
            digest.update(data)
            if sink is not None:
                sink.write(data)
    return digest.hexdigest()


def sync_directory(directory):
    if os.name != 'nt':
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextlib.contextmanager
def staging(directory):
    fd, filename = tempfile.mkstemp(prefix='.pending-', dir=directory)
    stage = Path(filename)
    try:
        with os.fdopen(fd, 'wb') as stream:
            yield stage, stream
    finally:
        if stage.exists():
            stage.unlink()


def finish_write(stream):
    stream.flush()
    os.fsync(stream.fileno())
    stream.close()


def atomic_bytes(path, data):
    with staging(path.parent) as (stage, stream):
        stream.write(data)
        finish_write(stream)
        os.replace(stage, path)
        sync_directory(path.parent)


def read_id(value):
    if not SHA256.fullmatch(value):
        raise ValueError('Invalid checkpoint hash: ' + value)
    return value


def head_id(meta):
    head = safe_join(meta, 'HEAD')
    return read_id(head.read_text(encoding='ascii').strip()) if head.exists() else None


def manifest(meta, key):
    raw = safe_join(meta, 'records/' + read_id(key) + '.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != key:
        raise ValueError('Damaged checkpoint record: ' + key)
    record = json.loads(raw)
    if record.get('schema') != 1 or not isinstance(record.get('files'), dict):
        raise ValueError('Unsupported checkpoint record')
    names = set()
    for name, item in record['files'].items():
        if portable_path(name) != name or name.casefold() in names:
            raise ValueError('Conflicting or invalid path: ' + name)
        names.add(name.casefold())
        read_id(item['sha256'])
        if item['role'] not in ('input', 'output'):
            raise ValueError('Unknown file role: ' + name)
    return record


def history(meta):
    key = head_id(meta)
    seen = set()
    while key:
        if key in seen:
            raise ValueError('Checkpoint history contains a cycle')
        seen.add(key)
        record = manifest(meta, key)
        yield key, record
        key = record['parent']


def create_store(root):
    meta = safe_join(root, META)
    for name in ('records', 'blobs'):
        safe_join(meta, name).mkdir(parents=True, exist_ok=True)
    return meta


@contextlib.contextmanager
def writer_lock(meta):
    """The operating system releases this lock if the process exits."""
    with safe_join(meta, 'writer.lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def blob(meta, digest):
    return safe_join(meta, 'blobs/' + read_id(digest))


def verify_blob(meta, digest):
    path = blob(meta, digest)
    if file_digest(path) != digest:
        raise ValueError('Damaged snapshot bytes: ' + digest)
    return path


def capture(meta, path):
    with staging(safe_join(meta, 'blobs')) as (stage, stream):
        key = file_digest(path, stream)
        finish_write(stream)
        dest = blob(meta, key)
        if dest.exists():
            verify_blob(meta, key)
        else:
            os.replace(stage, dest)
            sync_directory(dest.parent)
    return key


def publish(meta, record):
    raw = (json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')
    key = hashlib.sha256(raw).hexdigest()
    target = safe_join(meta, 'records/' + key + '.json')
    if target.exists():
        manifest(meta, key)
    else:
        atomic_bytes(target, raw)
    atomic_bytes(safe_join(meta, 'HEAD'), (key + '\n').encode('ascii'))
    return key


def saved_roles(previous, args):
    roles = {n: v['role'] for n, v in previous.items()}
    for value in args.drop:
        name = portable_path(value)
        if name not in roles:
            raise ValueError('Cannot drop an untracked file: ' + name)
        del roles[name]
    for role, values in [('input', args.input), ('output', args.output)]:
        for value in values:
            name = portable_path(value)
            if roles.get(name, role) != role:
                raise ValueError('Conflicting roles for ' + name)
            roles[name] = role
    if not roles or len({n.casefold() for n in roles}) != len(roles):
        raise ValueError('Track at least one file, without case-insensitive name collisions')
    return roles


def by_role(files, role):
    return {n: v['sha256'] for n, v in files.items() if v['role'] == role}


def save(root, meta, args):
    with writer_lock(meta):
        parent = head_id(meta)
        old = manifest(meta, parent)['files'] if parent else {}
        roles = saved_roles(old, args)
        verified = {portable_path(n) for n in args.verified_output}
        if any(roles.get(n) != 'output' for n in verified) or (verified and not args.note.strip()):
            raise ValueError('--verified-output needs a tracked output and a --note describing the check')
        if not args.next.strip():
            raise ValueError('--next must describe the next action or completion')
        files = {n: {'role': role, 'sha256': capture(meta, safe_join(root, n))}
                 for n, role in roles.items()}
        inputs_changed = by_role(files, 'input') != by_role(old, 'input')
        # A manually edited native diagram can be an input to its sibling exports.
        # We do not infer a dependency graph from extensions or file names.
        old_outputs = by_role(old, 'output')
        new_outputs = by_role(files, 'output')
        previous_output_changed = any(new_outputs.get(n) != h for n, h in old_outputs.items())
        saved_at = datetime.now(timezone.utc).isoformat()
        for name, item in files.items():
            if item['role'] == 'output':
                prior = old.get(name, {})
                item['checked'] = name in verified or bool(
                    not inputs_changed and not previous_output_changed and prior.get('checked')
                    and prior['sha256'] == item['sha256'])
                if name in verified:
                    item['check_record'] = {'time': saved_at, 'note': args.note}
                elif item['checked'] and 'check_record' in prior:
                    item['check_record'] = prior['check_record']
        # Refuse a mixed checkpoint if a concurrently edited file changed while gathering inputs.
        for name, item in files.items():
            if file_digest(safe_join(root, name)) != item['sha256']:
                raise ValueError('File changed during save; retry: ' + name)
        record = {'schema': 1, 'parent': parent, 'time': saved_at,
                  'next': args.next, 'note': args.note, 'files': files}
        return {'checkpoint': publish(meta, record), 'files': len(files), 'next': args.next}


def status(root, meta):
    key = head_id(meta)
    if not key:
        return {'checkpoint': None, 'files': {}, 'next': 'Save the first checkpoint.'}
    record = manifest(meta, key)
    result = {}
    working_files_changed = False
    for name, item in record['files'].items():
        verify_blob(meta, item['sha256'])
        path = safe_join(root, name)
        current = file_digest(path) if path.is_file() else None
        state = 'unchanged' if current == item['sha256'] else 'modified' if current else 'missing'
        result[name] = {**item, 'current_sha256': current, 'state': state}
        if state != 'unchanged':
            working_files_changed = True
    for item in result.values():
        if item['role'] == 'output':
            item['verification'] = ('recorded' if item['checked'] and item['state'] == 'unchanged'
                                    and not working_files_changed else 'needs-check')
    return {'checkpoint': key, 'next': record['next'], 'note': record['note'], 'files': result}


def restore(root, meta, args):
    # An explicitly named immutable record also works when HEAD or a later
    # record is damaged. Normal recovery only follows the published HEAD.
    requested = read_id(args.checkpoint) if args.checkpoint else head_id(meta)
    if not requested:
        raise ValueError('No checkpoint yet')
    record = manifest(meta, requested)
    dest = Path(args.destination).absolute()
    # Resolve the parent, while leaving the leaf untouched to detect existing links and folders.
    dest = dest.parent.resolve(strict=True) / dest.name
    if dest == root or meta == dest or meta in dest.parents:
        raise ValueError('Choose a new workspace outside the checkpoint store')
    if dest.exists() or dest.is_symlink():
        raise FileExistsError('Restore requires a new directory: ' + str(dest))
    for digest in {item['sha256'] for item in record['files'].values()}:
        verify_blob(meta, digest)
    dest.mkdir()  # Atomically reserve the name. Even an empty existing directory is protected.
    new_meta = create_store(dest)
    for name, item in record['files'].items():
        target = safe_join(dest, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            digest = file_digest(blob(meta, item['sha256']), stream)
            finish_write(stream)
        if digest != item['sha256'] or capture(new_meta, target) != digest:
            raise ValueError('Integrity changed during restore; new folder is incomplete: ' + name)
    restored = {**record, 'parent': None, 'restored_from': requested}
    return {'checkpoint': publish(new_meta, restored), 'restored_from': requested,
            'destination': str(dest), 'next': record['next']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', default='.', help='Existing project root, default current directory')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init', help='Initialize or reuse an existing store')
    sub.add_parser('status', help='Compare working files, verify snapshot bytes and show the next action')
    sub.add_parser('history', help='List published checkpoints, newest first')
    p = sub.add_parser('save', help='Snapshot tracked files; previous registrations carry forward')
    for flag in ('input', 'output', 'verified-output', 'drop'):
        p.add_argument('--' + flag, action='append', default=[], metavar='PATH')
    p.add_argument('--next', required=True)
    p.add_argument('--note', default='')
    p = sub.add_parser('restore', help='Recreate a checkpoint in a new directory, with an independent store')
    p.add_argument('destination')
    p.add_argument('--checkpoint', metavar='SHA256')
    args = parser.parse_args()
    root = Path(args.project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('--project must be a directory')
    if args.command == 'init':
        result = {'store': str(create_store(root)), 'checkpoint': head_id(safe_join(root, META))}
    else:
        meta = safe_join(root, META)
        if not all(safe_join(meta, d).is_dir() for d in ('records', 'blobs')):
            raise ValueError('Uninitialized project; run init')
        if args.command == 'save':
            result = save(root, meta, args)
        elif args.command == 'restore':
            result = restore(root, meta, args)
        elif args.command == 'status':
            result = status(root, meta)
        else:
            result = [{'checkpoint': key, 'time': r['time'], 'next': r['next'], 'note': r['note']}
                      for key, r in history(meta)]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('checkpoint: ' + str(exc), file=sys.stderr)
        sys.exit(1)
