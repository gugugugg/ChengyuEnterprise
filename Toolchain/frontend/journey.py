from playwright.sync_api import sync_playwright, expect
from contextlib import contextmanager
import os
from pathlib import Path

OUT = Path(__file__).parent / "output" / "playwright"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("WORKSTATION", "http://127.0.0.1:17614")

@contextmanager
def visit(url, size=(1440,960)):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width":size[0],"height":size[1]}, locale="zh-CN")
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: print("JS:",error))
        page.on("response", lambda r: print("HTTP",r.status,r.url) if r.status >=400 else None)
        page.goto(BASE+url)
        try:
            yield page
        except Exception as e:
            print(page.locator("body").inner_text()[-900:])
            shot(page,"last-state")
            raise
        finally:
            browser.close()

def shot(page, name):
    page.screenshot(path=str(OUT/(name+".png")), animations="disabled")

def text(p,label):
    return p.get_by_text(label,exact=True)
def control(p,label):
    return p.get_by_role("button",name=label,exact=True)
def dlg(p):
    return p.get_by_role("dialog")
def field(p,label):
    return p.get_by_label(label,exact=True)
def row(p,code):
    return p.get_by_role("row").filter(has_text=code).first

def body(p,path):
    return p.request.get(BASE+"/api/"+path).json()["data"]

def post(p,path,obj):
    result=p.request.post(BASE+"/api/"+path,data=obj).json()
    if "error" in result: print(result)
    return result.get("data")
