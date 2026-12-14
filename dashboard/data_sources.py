"""Locate relocated source files only when their recorded content hashes match."""
import copy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import os

@lru_cache(maxsize=16)
def content_hash(path,mtime,size):
    digest=sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()

def resolve_manifest_sources(manifest,data_dir):
    sources=manifest.get('sources',[])
    if not sources or all(Path(item['path']).is_file() for item in sources):
        return manifest
    roots=[]
    configured=os.getenv('KHANOOMI_DATA_DIR')
    if configured:roots.append(Path(configured))
    for base in [Path(data_dir).resolve(),Path(__file__).resolve().parent,Path.cwd(),Path.home()/'Downloads'/'khanoomi-dataset']:
        for parent in [base,*list(base.parents)[:4]]:
            roots.extend([parent,parent/'khanoomi-dataset',parent/'data'/'khanoomi-dataset'])
    seen=set()
    for root in roots:
        key=str(root)
        if key in seen:continue
        seen.add(key)
        if not all((root/item['file']).is_file() for item in sources):continue
        verified=True
        for item in sources:
            file=root/item['file'];stat=file.stat()
            expected=item.get('sha256')
            # Never silently substitute another dataset with the same filenames.
            if not expected or content_hash(str(file),stat.st_mtime_ns,stat.st_size)!=expected:
                verified=False;break
        if verified:
            result=copy.deepcopy(manifest)
            for item in result['sources']:item['path']=str((root/item['file']).resolve())
            return result
    return manifest
