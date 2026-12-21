import argparse
from pathlib import Path

from . import installer


def main(argv=None):
    parser = argparse.ArgumentParser(prog="notebook")
    parser.add_argument("action", choices=("install", "uninstall"))
    parser.add_argument("--home", type=Path, default=Path.home())
    args = parser.parse_args(argv)
    for path in getattr(installer, args.action)(args.home):
        print(path)


if __name__ == "__main__":
    main()
