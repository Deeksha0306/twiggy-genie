import hashlib
import io
import json
import pathlib
import urllib.request
import zipfile

root = pathlib.Path("data/twiggy_genie_v1")


def seed():
    raw = urllib.request.urlopen(
        "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip",
        timeout=45,
    ).read()
    if (
        hashlib.sha256(raw).hexdigest()
        != "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"
    ):
        raise ValueError("Dataset changed. Inspect before using.")
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for f in ["restaurants.json", "dishes.json", "intents.json", "README.md"]:
            (root / f).write_bytes(z.read(root.name + "/" + f))


def read(name):
    return json.loads((root / (name + ".json")).read_text())


if __name__ == "__main__":
    seed()
    print([len(read(n)) for n in ("restaurants", "dishes", "intents")])
