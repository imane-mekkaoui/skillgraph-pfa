"""Download public inputs on explicit request. No user document is uploaded."""

import argparse
import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path
import requests

DATA = Path(__file__).resolve().parents[1] / "dataset_projetPFA"
MODELS = {
    "e5": (
        "intfloat/multilingual-e5-small",
        "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    ),
    "mpnet": (
        "sentence-transformers/all-mpnet-base-v2",
        "e8c3b32edf5434bc2275fc9bab85f82640a19130",
    ),
}
ONET = "b5479271931796b838f7173dc0f673a9ec961b7833ac87168fd11e92e7453741"
RESUME = "816a7cd985a9a41e3ce8d1e83cb7e1beb1e854a89c1cf1fd0d75494faaa0559d"


def check(path, digest):
    if digest:
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Version différente de celle auditée : {path.name}")


def fetch(url, path, digest=None):
    if path.exists():
        check(path, digest)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / path.name
        with requests.get(url, stream=True, timeout=(20, 120)) as response:
            response.raise_for_status()
            with tmp.open("wb") as f:
                for block in response.iter_content(1024**2):
                    f.write(block)
        check(tmp, digest)
        tmp.rename(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dense", action="store_true")
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    fetch(
        "https://www.onetcenter.org/dl_files/database/db_30_2_text.zip",
        DATA / "onet_30_2.zip",
        ONET,
    )
    cv = DATA / "Resume.csv"
    if not cv.exists():
        fetch(
            "https://api.kaggle.com/v1/datasets/download/snehaanbhawal/resume-dataset",
            DATA / "resumes.zip",
        )
        with (
            zipfile.ZipFile(DATA / "resumes.zip") as z,
            tempfile.TemporaryDirectory(dir=DATA) as folder,
        ):
            tmp = Path(folder) / cv.name
            with z.open("Resume/Resume.csv") as src, tmp.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            check(tmp, RESUME)
            tmp.rename(cv)
    check(cv, RESUME)
    if args.dense:
        for key, (repo, rev) in MODELS.items():
            for name in [
                "config.json",
                "modules.json",
                "sentence_bert_config.json",
                "special_tokens_map.json",
                "tokenizer.json",
                "tokenizer_config.json",
                "1_Pooling/config.json",
                "model.safetensors",
            ]:
                fetch(
                    f"https://huggingface.co/{repo}/resolve/{rev}/{name}",
                    DATA / key / name,
                )


if __name__ == "__main__":
    main()
