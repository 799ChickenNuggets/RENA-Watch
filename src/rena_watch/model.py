"""Pin public, non-executable model weights by SHA-256. No remote inference."""

import hashlib
import subprocess
import sys
from pathlib import Path

REV = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
MODEL = {
    "model.onnx": "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


def get(root):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    for name, digest in MODEL.items():
        dest = root / name
        if not dest.exists():
            u = f"https://huggingface.co/intfloat/multilingual-e5-small/resolve/{REV}/onnx/{name}"
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--connect-timeout",
                    "20",
                    "--retry",
                    "2",
                    "-o",
                    str(dest) + ".part",
                    u,
                ],
                check=True,
            )
            Path(str(dest) + ".part").replace(dest)
        with dest.open("rb") as f:
            actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != digest:
            raise ValueError("checksum mismatch " + name)
        print(name, actual, flush=True)


if __name__ == "__main__":
    get(sys.argv[1])
