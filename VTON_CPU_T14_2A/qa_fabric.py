"""Replay one detector and segmentation pass per frame; compare CPU composites."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import json
import numpy as np

import articulated
import qa_d2


def compare(path, garment):
    render = articulated.dress
    counts = Counter()
    changes = []

    def paired(*args, **kwargs):
        # Branch before SleeveState.select. Only the new branch commits state.
        baseline = dict(kwargs, sleeves=deepcopy(kwargs["sleeves"]), fabric_guard=True)
        probe = {"continuity": True}
        with patch.object(articulated,'wrist_boundary',return_value=None):
            before = render(*args[:-1],probe,**baseline)
        after = render(*args,**dict(kwargs,fabric_guard=True))
        assert (before is None) == (after is None)
        d = args[-1]
        if after is not None:
            counts["rendered"] += 1
            diff = np.any(after != before,axis=2)
            counts["changed"] += int(diff.any())
            counts["protected_changes"] += int(diff[d["protection"]].sum())
            released = probe["protection"] & ~d["protection"]
            counts["adjusted"] += int(released.sum())
            counts["previously_masked_visible"] += int((released & d["visible"]).sum())
            assert not (released & ~probe["hands"]).any()
            assert not (released & (args[1][:,:,2] > .3)).any()
            counts["added"] += int((d["visible"] & ~probe["visible"]).sum())
            counts["lost"] += int((~d["visible"] & probe["visible"]).sum())
            counts["depth"] += sum(a.get("depth_promoted",0) for a in d["traces"].values())
            if diff.any():
                changes.append(d["frame_id"])
        # Return the same output to render_garment as the enabled production branch.
        return after

    with patch.object(articulated,"dress",paired):
        rows = qa_d2.replay(path,garment)
    counts["frames"] = len(rows)
    print(garment,dict(counts),changes)
    assert not counts["protected_changes"] and not counts["lost"]
    root = Path(".local/qa-fabric")
    root.mkdir(parents=True,exist_ok=True)
    (root/(garment+"-wrist.json")).write_text(json.dumps(dict(counts=counts,changed=changes,rows=rows),
                                                     allow_nan=False),encoding="utf8")


if __name__=="__main__":
    compare(Path(".local/qa2r1/raw-webcam.avi").resolve(),"teal-tweed-jacket")
