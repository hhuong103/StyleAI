"""Compare numeric D6 traces against D5.5 on the same local clip."""
import argparse
import json
from statistics import median
from collections import Counter
from pathlib import Path

from qa_d55 import replay


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=3002)
    parser.add_argument("--d7",action="store_true",help="Compare D7 to saved D6 port 3002 traces")
    args = parser.parse_args()
    video = Path(".local/qa2r1/raw-webcam.avi")
    stamps = json.loads(Path(str(video)+".timestamps.json").read_text())
    folder = Path(".local/qa-fabric")
    for name in ("rose-boucle","cream-blazer","lilac-puffer","teal-tweed-jacket"):
        baseline = f"d6-3002-{name}.json" if args.d7 else f"d55-{name}-debug.json"
        old = json.loads((folder/baseline).read_text())
        rows = list(replay(name,True,video,stamps,details=True,port=args.port))
        version = "d7" if args.d7 else "d6"
        (folder/f"{version}-{args.port}-{name}.json").write_text(json.dumps(rows))
        assert [(x["id"],x["capture"]) for x in old]==[(x["id"],x["capture"]) for x in rows]
        print(name,Counter(x["reason"] for x in rows),flush=True)
        if args.d7:
            warm = [x["geometry"] for x in rows[1:] if x["shown"]]
            if warm:
                print("segmentation ms",median(g["segmentation_ms"] for g in warm),
                      "calls",Counter(g["segmentation_calls"] for g in warm))
        for side in ("left","right"):
            changed = [(a["id"],a.get(side),b.get(side)) for a,b in zip(old,rows)
                       if a.get(side)!=b.get(side)]
            print(side,Counter(x.get(side) for x in rows),changed,flush=True)


if __name__=="__main__":
    main()
