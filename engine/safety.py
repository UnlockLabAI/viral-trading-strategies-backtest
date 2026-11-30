"""Runtime write confinement and explicit source allow-list; no network access."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get('STRATEGYTEST_DATA_DIR', ROOT / 'data')).resolve()
DATA_DIR_ALIAS = DATA_DIR
DATA_CACHE = DATA_DIR / 'cache'
RAW_DIR = DATA_DIR / 'raw'

SOURCES = {
    'XAU': [RAW_DIR / 'XAU_M1.csv'],
    'BTC': [RAW_DIR / 'BTC_M1.csv'],
    'NAS': [RAW_DIR / 'NAS_M1.csv'],
    'EURUSD': [RAW_DIR / 'EURUSD_M1_part1.csv', RAW_DIR / 'EURUSD_M1.csv'],
    'GBPUSD': [RAW_DIR / 'GBPUSD_M1_part1.csv', RAW_DIR / 'GBPUSD_M1.csv'],
    'USDJPY': [RAW_DIR / 'USDJPY_M1.csv'],
    'SPY': [RAW_DIR / 'SPY_M1.csv'],
}
SOURCES.update({s: [RAW_DIR / (s+'_M1.csv')] for s in ('TSLA','NVDA','QQQ','AAPL','MSFT','AMZN')})
SOURCES.update({'ETH':[RAW_DIR/'ETH_M1.csv'], 'AUDUSD':[RAW_DIR/'AUDUSD_M1.csv']})
ACCESS = set()
DENIED = []
_installed = False


def norm(p):
    return os.path.normcase(os.path.abspath(os.fsdecode(p)))


def under(p, parent):
    return p == parent or p.startswith(parent + os.sep)


def install():
    global _installed
    if _installed:
        return
    _installed = True
    root, data_dir, data_dir_alias, data_cache = map(norm, (ROOT, DATA_DIR, DATA_DIR_ALIAS, DATA_CACHE))
    allowed = {norm(p) for ps in SOURCES.values() for p in ps}

    def reject(msg):
        DENIED.append(msg)
        raise PermissionError(msg)

    def hook(event, args):
        if event in ('socket.connect', 'socket.getaddrinfo', 'socket.bind'):
            reject('Network forbidden: ' + event)
        if event == 'open':
            path, mode, flags = args
            if isinstance(path, int):
                return
            p = norm(path)
            writing = (isinstance(mode, str) and any(x in mode for x in 'wax+')) or bool(
                isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            if writing and not under(p, root):
                reject('Write outside package: ' + p)
            if (under(p, data_dir) or under(p, data_dir_alias)) and not under(p, data_cache):
                if p not in allowed:
                    reject('Non-authorized data file: ' + p)
                ACCESS.add(p)
        if event in ('os.listdir', 'os.scandir') and args and args[0] is not None:
            if isinstance(args[0], int):
                return
            p = norm(args[0])
            if (under(p, data_dir) or under(p, data_dir_alias)) and not under(p, data_cache):
                reject('Data directory listing forbidden: ' + p)
        if event in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.chmod', 'os.utime'):
            if not isinstance(args[0], int) and not under(norm(args[0]), root):
                reject('Mutation outside package: ' + event)
        if event in ('os.rename', 'os.replace'):
            if any(not under(norm(p), root) for p in args[:2]):
                reject('Move outside package')
    sys.addaudithook(hook)


def verify_rule():
    digest = hashlib.sha256((ROOT / 'docs' / 'verdict_rule.md').read_bytes()).hexdigest()
    expected = '4aa8e2c541492a6dcd633d23014e688de34a956b051565e5be4ab9799525339a'
    if digest != expected:
        raise RuntimeError('Frozen verdict rule hash changed')
    return digest


def save_access(name):
    (ROOT / name).write_text(json.dumps({'opened_source_files': sorted(ACCESS),
        'denied': DENIED, 'network_used': False, 'writes_confined_to': str(ROOT)},
        ensure_ascii=False, indent=2), encoding='utf-8')
