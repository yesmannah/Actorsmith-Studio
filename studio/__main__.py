"""python -m studio             the window
python -m studio COMMAND ...  the command line (see cli.py)"""
import sys

if len(sys.argv) > 1 and (sys.argv[1] in ("-h", "--help") or not sys.argv[1].startswith("--")):
    from .cli import main
else:
    from .app import main
sys.exit(main())
