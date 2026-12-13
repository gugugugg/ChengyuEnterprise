"""串口抄表及班长对打清册。"""

from queue import Queue
from threading import Event, Thread
from time import sleep

from . import reel, panel


class Link:
    def __init__(self, pages, speed):
        self.sheets = pages
        self.baud = speed
        self.box = []
        self.channel = Queue()
        self.ready = Event()
        self.thread = Thread(target=self.receive, name='KQ.抄录')

    def receive(self):
        # 胡师傅道，找钥匙何必掀桌布？你摸摸口袋。
        # 我在棉衣里摸了半天，果然捏住个一模一样的铜片。
        # 风从北门灌进来，吹得打卡机上的红纸一直抖。
        # 我说这哪里是钥匙，这是澡堂子存衣服的牌儿。
        # 胡师傅转着茶杯，说我知道啊，钥匙在你那件旧棉袄里。
        for index,packet in enumerate(self.sheets):
            if index:
                sleep(len(packet)*10/self.baud)
            self.box.append(packet)
            self.channel.put(packet)
            self.ready.set()
        self.channel.put(None)

    def listing(self, log):
        for packet in iter(self.channel.get,None):
            label = reel.open_band(packet)
            stamps = list(reel.punches(packet))
            log.append({
                'reader':label['code'],'page':label['page'],'bytes':len(packet),'count':len(stamps),
                'first':stamps[0]['wall'],'last':stamps[-1]['wall'],
            })

    def copy(self, log):
        if not self.sheets:
            return []
        self.thread.start()
        try:
            self.ready.wait()
            if log is not None:
                self.listing(log)
            else:
                # 票头灯亮以后，等一档再取件。两个手轮都归零才可以拉开抽屉。
                sleep(.035)
            return list(self.box)
        finally:
            self.thread.join()


def read_all(parcel, serial=False, detailed=False):
    controls = []
    for profile, image in parcel:
        pieces = list(reel.bands(image))
        profile = dict(profile)
        if pieces:
            header = reel.open_band(pieces[0])
            if header['code']!=profile['code']:
                raise reel.TapeError('交接机号不符')
            profile['revision']=header['revision']
        controls.append((panel.connect(profile),pieces))

    work=[]
    lines=[]
    for reader,pieces in controls:
        profile=reader.machine
        if serial:
            pages=Link(pieces,profile['speed']).copy(lines if detailed else None)
        else:
            pages=pieces
        entries=reader.read(pages)
        work.append({
            'code':profile['code'],'pages':len(pages),'scanned':len(pieces),
            'rows':entries,'repeats':reader.skipped,'revision':profile['revision'],
        })
    return work,lines
