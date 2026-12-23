"""Run the simulator and the offline audit on a temporary copy of this directory."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    base = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp)/'lab'
        shutil.copytree(base, sandbox, ignore=shutil.ignore_patterns(
            '.venv', '__pycache__', 'remote-run', '.env', 'replay.html'))
        # Run without the --send switch. All spans stay in the local SDK transport.
        for args in [('check.py',), ('study.py',), ('study.py', '--study'),
                     ('controls.py',), ('followup.py',), ('verify.py',)]:
            print('Running', *args, flush=True)
            subprocess.run([sys.executable, *args], cwd=sandbox, check=True)


if __name__ == '__main__':
    main()
