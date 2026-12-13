"""启明 KQ-4 型键盘。"""

from .panel import Driver, register


@register(4)
class Four(Driver):
    legends = {1:'in',2:'out',3:'pause',4:'resume',7:'briefing',8:'return'}

    def kind(self, button):
        return self.legends[button]

    def token(self, line):
        return line['seq']
