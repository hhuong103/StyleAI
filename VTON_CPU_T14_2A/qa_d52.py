"""Compare D5.1 and D5.2 on identical pose, mesh inputs and segmentation."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np
import articulated
import qa_d2


def main():
    counts = Counter()
    dress = articulated.dress

    def compare(*args, **kwargs):
        before = deepcopy(args[8])
        baseline = dict(kwargs,sleeves=deepcopy(kwargs["sleeves"]))
        with patch.object(articulated,"recover_sections",return_value=0):
            old = dress(*args[:8],before,**baseline)
        new = dress(*args,**kwargs)
        after = args[8]
        assert (old is None) == (new is None)
        if new is not None:
            np.testing.assert_array_equal(before["protection"],after["protection"])
            assert not (before["visible"] & ~after["visible"]).any()
            assert not after["alpha"][after["protection"]].any()
            counts["composites"] += 1
            counts["changed"] += int(not np.array_equal(old,new))
            counts["new_visible"] += int((after["visible"] & ~before["visible"]).sum())
            counts.update(after.get("section_recovery",{}))
        return new

    with patch.object(articulated,"dress",compare):
        rows = qa_d2.replay(Path(".local/qa2r1/raw-webcam.avi").resolve(),"rose-boucle",verify=True)
    print(len(rows),dict(counts))


if __name__=="__main__":
    main()
