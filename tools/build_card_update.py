"""Export the in-place public reader update for the desktop room's static assets."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.card_face import build

MARK=b'print("NEST_READY")'
HOOK=b'from passport_card_v1 import attach as attach_status_card\nattach_status_card(globals())\n'
BASES=('4c0f56e','bc9e251','ad8c34e','146e567')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def payload():
    old_entries={}
    for commit in BASES:
        source=subprocess.check_output(['git','show',commit+':device/main.py'],cwd=ROOT)
        if source.count(MARK)!=1:raise ValueError('unexpected public entry')
        old_entries[digest(source)]=digest(source.replace(MARK,HOOK+MARK))
    current=(ROOT/'device/main.py').read_bytes()
    if current.count(HOOK)!=1:raise ValueError('missing card entry')
    ready=sorted(set(old_entries.values())|{digest(current)})
    files=[]
    for path,data in [('/passport_card_v1.py',(ROOT/'device/passport_card_v1.py').read_bytes()),('/nest/card-face-v1.bin',build())]:
        files.append({'path':path,'sha256':digest(data),'data':base64.b64encode(data).decode()})
    return {'from':old_entries,'ready':ready,'files':files}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(payload(),sort_keys=True,separators=(',',':'))+'\n')
