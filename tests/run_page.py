"""Run a page headless and report exceptions:  python tests/run_page.py app/pages/1_IPL_Analytics.py"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

def run(path, setup=None, timeout=180):
    t = time.time()
    at = AppTest.from_file(str(Path(path).resolve()), default_timeout=timeout).run()
    if setup: setup(at); at.run()
    errs = [e.value for e in at.exception]
    print(f"{path}: {time.time()-t:.1f}s | exceptions={len(errs)} | charts? tabs={len(at.tabs)} metrics={len(at.metric)} dataframes={len(at.dataframe)}")
    for e in errs: print("  EXC:", e[:600])
    return at

if __name__ == "__main__":
    run(sys.argv[1])
