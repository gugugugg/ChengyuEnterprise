"""澄屿评测工作台。入口不依赖当前工作目录。"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True

from court.cli import main


if __name__ == "__main__":
    raise SystemExit(main(Path(__file__).resolve().parents[1]))
