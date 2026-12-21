"""Create independent product preload assets or a lightweight sample."""
import argparse
import json
import tarfile
from pathlib import Path

from installer.contract import load_sample, validate_document
from installer.offline_image import MAX_OFFLINE_CONTENT, MAX_OFFLINE_FILE, file_sha, validate_layout
from tools.publication.build_candidate import ROOT, build


REGISTRIES = {
    'swr': 'swr.cn-east-3.myhuaweicloud.com/openbkn-ai',
    'ghcr': 'ghcr.io/openbkn-ai',
}


def prepare_image(archive, layouts, registry='swr'):
    import tempfile
    layouts.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=layouts) as tmp:
        return _stage_image(archive, layouts, Path(tmp), REGISTRIES[registry])


def _stage_image(archive, layouts, layout, registry):
    with tarfile.open(archive) as source:
        size = 0
        for member in source:
            if not (member.isfile() or member.isdir()):
                raise ValueError('unexpected OCI archive member')
            size += member.size
            if size > MAX_OFFLINE_CONTENT or member.size > MAX_OFFLINE_FILE:
                raise ValueError('OCI archive exceeds offline package limits')
            source.extract(member, layout, filter='data')
    index_path = layout / 'index.json'
    index = json.loads(index_path.read_bytes())
    manifests = index['manifests']
    if len(manifests) == 1:
        digest = manifests[0]['digest']
    else:
        # Some exporters put the platform descriptors directly in index.json.
        # Preserve those exact bytes as the pinned image index.
        digest = file_sha(index_path)
        data = index_path.read_bytes()
        (layout / 'blobs/sha256' / digest[7:]).write_bytes(data)
        descriptor = {'mediaType': 'application/vnd.oci.image.index.v1+json',
                      'digest': digest, 'size': len(data)}
        index_path.write_text(json.dumps({'schemaVersion': 2, 'manifests': [descriptor]}))
    ref = registry + '/ecommerce-admin@' + digest
    validate_layout(layout, ref, ['amd64', 'arm64'], require_named=False)
    index = json.loads(index_path.read_bytes())
    annotations = index['manifests'][0].setdefault('annotations', {})
    annotations['io.containerd.image.name'] = ref
    annotations['org.opencontainers.image.ref.name'] = ref
    index_path.write_text(json.dumps(index, sort_keys=True))
    validate_layout(layout, ref, ['amd64', 'arm64'])
    images = layouts / 'images'
    images.mkdir()
    with tarfile.open(images / 'commerce-admin.tar', 'w') as out:
        for path in sorted(layout.rglob('*')):
            if path.is_file() and (path.name in ('index.json', 'oci-layout') or path.parent.name == 'sha256'):
                out.add(path, arcname=path.relative_to(layout).as_posix())
    (images / 'commerce-admin.ref').write_bytes((ref + '\n').encode('ascii'))
    return ref


def package(output):
    sample = ROOT / 'samples/ecommerce-ops-zh-cn'
    document = load_sample(sample)
    errors = validate_document(sample, document)
    if errors:
        raise ValueError(errors)
    target = build(sample, document['metadata']['version'], output / 'out', shared_database=True)
    with tarfile.open(target / 'package.tar.gz') as bundle:
        members = bundle.getmembers()
        if sum(m.size for m in members) > MAX_OFFLINE_CONTENT or any(m.size > MAX_OFFLINE_FILE for m in members):
            raise ValueError('sample exceeds offline extraction limits')
        release = json.load(bundle.extractfile('offline-release.json'))
        if ('serviceImages' in release or 'dataImageRef' in release
                or any(m.name == 'services.lock' or m.name.startswith('runtime/') for m in members)):
            raise ValueError('product image must not be included in the sample')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--product-archive', type=Path, help='Stage a private K3s image instead of building the sample')
    parser.add_argument('--registry', choices=REGISTRIES, default='swr', help='Product preload registry')
    args = parser.parse_args()
    print(prepare_image(args.product_archive, args.output, args.registry) if args.product_archive else package(args.output))
