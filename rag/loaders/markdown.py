import re
from pathlib import Path
from .base import section


class MarkdownLoader:
    def load(self, path):
        result, heading, lines = [], None, []
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r"^#{1,6}\s+(.+)", line)
            if match:
                if lines:
                    result.append(section(path, "\n".join(lines), heading=heading))
                heading, lines = match[1], [line]
            else:
                lines.append(line)
        if lines:
            result.append(section(path, "\n".join(lines), heading=heading))
        return result
