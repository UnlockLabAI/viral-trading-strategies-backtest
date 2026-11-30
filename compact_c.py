"""Lossless gzip of large, regenerable diagnostics/curves; raw trade tables retained."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from engine.safety import ROOT

NAMES={'independent_indicators.csv','audit_independent_all_moments.csv','indicator_trace.csv',
       'equity_zero.csv','equity_base.csv','equity_double.csv'}

def digest(path,compressed=False):
    h=hashlib.sha256()
    with (gzip.open(path,'rb') if compressed else path.open('rb')) as src:
        for b in iter(lambda:src.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def csv_path(directory,name):
    p=Path(directory)/name
    return p if p.exists() else Path(str(p)+'.gz')

def compact_dir(directory):
    d=Path(directory).resolve();assert d.is_relative_to(ROOT.resolve())
    manifest=d/'compression_manifest.json'
    records=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    saved=0
    for p in d.glob('*.csv'):
        size=p.stat().st_size
        if not ((p.name in NAMES and size>1_000_000) or (p.name=='signals.csv' and size>20_000_000)):continue
        assert p.resolve().is_relative_to(ROOT.resolve())
        sha=digest(p);target=Path(str(p)+'.gz')
        with p.open('rb') as src,gzip.open(target,'wb',compresslevel=3) as dst:shutil.copyfileobj(src,dst,1024*1024)
        assert digest(target,True)==sha,('gzip differs',p)
        records[p.name]=dict(original_bytes=size,gzip_bytes=target.stat().st_size,sha256=sha,verified=True)
        saved+=size-target.stat().st_size;p.unlink()
    if records:manifest.write_text(json.dumps(records,indent=2),encoding='utf-8')
    return saved

def compact_all():
    saved=0
    for folder in ['results','results_archive']:
        parent=ROOT/folder
        if parent.exists():
            for d in parent.rglob('*'):
                if d.is_dir():saved+=compact_dir(d)
    return saved

if __name__=='__main__':
    from engine.safety import install
    install();print('GZIP_SAVED_BYTES',compact_all())
