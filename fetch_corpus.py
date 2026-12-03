"""Download only explicitly listed CC BY OSTI teaching files into the supplied directory."""
from pathlib import Path
import json
import sys
from urllib.parse import quote
import requests
root=Path(sys.argv[1]);root.mkdir(exist_ok=True,parents=True)
tree=json.loads((Path(__file__).parent/"course-tree.json").read_text("utf-8-sig"))
for item in tree["tree"]:
    name=item["path"]
    if name.endswith((".pptx","LICENCE.txt")):
        url="https://raw.githubusercontent.com/StilettoFiend/OpenScienceTraining/"+tree["sha"]+"/"+quote(name)
        out=root/Path(name).name
        if out.exists() and out.stat().st_size==item["size"]:continue
        r=requests.get(url,timeout=45);r.raise_for_status()
        if len(r.content)!=item["size"]:raise ValueError("Incomplete download "+name)
        out.write_bytes(r.content)

