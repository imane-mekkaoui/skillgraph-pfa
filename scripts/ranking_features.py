"""Build local, versioned occupation index and dense pair features in bounded batches."""

import json
import time
import hashlib
import joblib
import numpy as np
from scripts.prepare_ranking import dataset, WORK, REPORT, MODEL, digest
from ml.retrieval import Index, ARCHIVE, documents, FEATURES, ROOT


def main():
    frame, _, _ = dataset()
    parts = np.load(WORK / "split.npz")
    assert str(parts["digest"]) == digest() and np.array_equal(parts["ids"], frame.ID)
    old = np.load(WORK / "old.npy", mmap_mode="r")
    occ = json.loads(
        (ROOT / "matching/occupation_profiles.json").read_text(encoding="utf8")
    )
    assert parts["codes"].tolist() == [o["onet_soc_code"] for o in occ]
    docs = documents(occ)
    audit = {
        k: {
            "occupations": sum(bool(d[k]) for d in docs),
            "records": sum(len(d[k]) for d in docs),
        }
        for k in docs[0]
        if k not in ("title", "desc")
    }
    audit["archive_sha256"] = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    audit["fields"] = FEATURES
    print(audit, flush=True)
    index = Index(occ, docs)
    del docs
    joblib.dump(index, MODEL / "index.joblib", compress=3)
    x = np.lib.format.open_memmap(
        WORK / "features.npy",
        mode="w+",
        dtype=np.float32,
        shape=(len(frame), len(occ), len(FEATURES)),
    )
    start = time.perf_counter()
    for i in range(0, len(frame), 48):
        batch = slice(i, i + 48)
        x[batch], _ = index.transform(
            frame.Resume_str.iloc[batch].tolist(), old[batch, :, 2]
        )
        if i % 480 == 0:
            print(i, round(time.perf_counter() - start, 1), flush=True)
    x.flush()
    audit["batch_seconds"] = time.perf_counter() - start
    audit["no_overlap"] = int((x[:, :, 7].max(axis=1) == 0).sum())
    assert np.isfinite(x).all()
    (REPORT / "index.json").write_text(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
