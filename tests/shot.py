"""Take screenshots of the Streamlit app:  python tests/shot.py <out_dir>   (starts and stops the server itself)"""
import subprocess, sys, time, os
from pathlib import Path
from playwright.sync_api import sync_playwright
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
port = 8601
srv = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app/Home.py", "--server.port", str(port), "--server.headless", "true"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    import urllib.request
    for _ in range(40):
        try: urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2); break
        except Exception: time.sleep(1)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
        for name, path in [("home", ""), ("analytics", "IPL_Analytics"), ("prediction", "Prediction_Zone"), ("explorer", "Custom_Explorer"), ("api", "Developer_API")]:
            pg.set_viewport_size({"width": 1440, "height": 2600 if name in ("home", "api") else 900})
            pg.goto(f"http://localhost:{port}/{path}"); pg.wait_for_timeout(9000)
            pg.screenshot(path=str(out / f"{name}.png"), full_page=False)
            if name == "home": pg.screenshot(path=str(out / "home_full.png"), full_page=True)
        b.close()
finally:
    srv.terminate()
