# (c) github.com/AlexIII
# GPLv3

import sys
from GUI.AppGUI import runApp


def main():
    startMinimized = "--minimized" in sys.argv
    return runApp(startMinimized)


if __name__ == "__main__":
    print("Starting")
    sys.exit(main())
