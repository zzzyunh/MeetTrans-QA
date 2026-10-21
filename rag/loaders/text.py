from pathlib import Path
from .base import section


class TextLoader:
    def load(self, path):
        return [section(path, Path(path).read_text(encoding="utf-8-sig"))]
