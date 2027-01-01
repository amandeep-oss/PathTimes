"""Version the server cache once per process from the shipped inference inputs."""

from hashlib import sha256
from pathlib import Path


def inference_version(root: Path) -> str:
    files = [root / "models.py", root / "settings.py", root / "version.py"]
    files.extend(
        p
        for p in (root / "llm").rglob("*")
        if p.suffix in {".py", ".txt", ".json"}
        and "responses" not in p.relative_to(root).parts
    )
    digest = sha256()
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:16]


CACHE_VERSION = inference_version(Path(__file__).parent)
