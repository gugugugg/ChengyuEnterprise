import os
os.environ.setdefault('WORKSTATION','http://127.0.0.1:17615')
from journey import *
with visit('/#/warehouse',(1440,910)) as p:
    text(p,'茶叶茶具').wait_for()
    shot(p,'wms-home')
    p.set_viewport_size({"width":390,"height":854})
    shot(p,'wms-home-small')
