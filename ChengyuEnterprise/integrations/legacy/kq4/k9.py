"""宁纺 9 柜上型。"""

from .panel import Driver, register


@register(9)
class Nine(Driver):
    shapes = ('in','out','','resume','pause','briefing','return')

    def kind(self, button):
        return self.shapes[button]
