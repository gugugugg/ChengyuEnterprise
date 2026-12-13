import os
os.environ.setdefault("WORKSTATION","http://127.0.0.1:17615")
from journey import *
with visit("/") as p:
    p.get_by_role("heading",name="进入工作台").wait_for()
    for w,h in [(1440,960),(1366,768),(1024,768),(390,844)]:
        p.set_viewport_size({"width":w,"height":h})
        p.wait_for_load_state("networkidle")
        print(w,h,p.locator('body').bounding_box())
        shot(p,'entry-'+str(w))
