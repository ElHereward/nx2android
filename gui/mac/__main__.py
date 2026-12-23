# python -m gui.mac              compile the Mac app when a source changed, and open it
# python -m gui.mac --build      only compile it
# python -m gui.mac --backend    what the app itself starts: answers its requests until stdin ends
import argparse, sys

from gui.mac import app

ap = argparse.ArgumentParser(prog='gui.mac', description='The native Mac app of nx2android (docs/MAC_APP_GUIDE.md).')
ap.add_argument('--build', action='store_true', help='compile the app without opening it')
ap.add_argument('--backend', action='store_true', help='answer the app over stdin and stdout (the app starts this itself)')
ap.add_argument('--test-copy', metavar='FOLDER', help='compile a copy into FOLDER that a test controls through files there (mac-app/test/)')
a = ap.parse_args()
if a.backend:
    from gui.mac import backend
    sys.exit(backend.main())
try: app.main(open_it=not a.build, test_copy=a.test_copy)
except app.AppError as e: sys.exit(f'error: {e}')
