"""Native animated hologram renderer for Gia, built entirely with PySide6."""
import math
import random

from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QColor, QBrush, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class HologramWidget(QWidget):
    """Faceless holographic bust with breathing, listening and speaking states."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "idle"
        self._time = 0.0
        rng = random.Random(23)
        self._particles = [(rng.uniform(35, 565), rng.uniform(25, 625),
                            rng.uniform(.7, 2.0), rng.uniform(.5, 1.5),
                            rng.uniform(0, math.tau)) for _ in range(64)]
        self._hair = self._build_hair()
        self.setMinimumSize(220, 270)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_state(self, state):
        state = (state or "idle").lower()
        if state not in {"idle", "listening", "transcribing", "thinking", "speaking"}:
            state = "idle"
        if state != self._state:
            self._state = state
            self.update()

    def _tick(self):
        self._time += 1 / 30
        self.update()

    def _build_hair(self):
        rng = random.Random(81)
        strands = []
        for i in range(112):
            side = -1 if i < 70 else 1
            u = (i % (70 if side < 0 else 42)) / (69 if side < 0 else 41)
            if side < 0:
                start = (300 - 25*u + rng.uniform(-8, 8), 94 + 110*u)
                c1 = (190 - 55*u, 28 + 110*u)
                c2 = (55 + 25*u, 260 + 100*u)
                end = (45 + 115*u, 515 - 115*u + rng.uniform(-18, 18))
            else:
                start = (300 + 25*u + rng.uniform(-8, 8), 94 + 115*u)
                c1 = (420 + 65*u, 28 + 110*u)
                c2 = (555 - 20*u, 260 + 100*u)
                end = (555 - 105*u, 500 - 90*u + rng.uniform(-18, 18))
            strands.append((start, c1, c2, end, rng.uniform(.3, .8), rng.random()*math.tau))
        return strands

    @staticmethod
    def _pen(color, width=1):
        p = QPen(QColor(color))
        p.setWidthF(width)
        p.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return p

    def _glow(self, painter, path, color, strength=1, width=1):
        painter.save()
        c = QColor(color)
        c.setAlphaF(min(.16, .11*strength))
        painter.setPen(self._pen(c, width*5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        c.setAlphaF(min(.38, .28*strength))
        painter.setPen(self._pen(c, width*2))
        painter.drawPath(path)
        c.setAlphaF(min(1, .78*strength))
        painter.setPen(self._pen(c, width))
        painter.drawPath(path)
        painter.restore()

    def _halo(self, painter, rect, color, alpha):
        g = QRadialGradient(rect.center(), max(rect.width(), rect.height())/2)
        c = QColor(color)
        c.setAlphaF(alpha)
        g.setColorAt(0, c)
        c.setAlpha(0)
        g.setColorAt(1, c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(g))
        painter.drawEllipse(rect)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#00030A"))
        scale = min(self.width()/600, self.height()/660)
        p.translate((self.width()-600*scale)/2, (self.height()-660*scale)/2)
        p.scale(scale, scale)
        t = self._time
        state = self._state
        breath = math.sin(t*1.35)
        pulse = .5 + .5*math.sin(t*(4.2 if state == "listening" else 3.0))
        lift = breath*3 if state == "idle" else breath*1.5
        glow = 1.0 + (.28*pulse if state in {"listening", "speaking"} else 0)
        self._halo(p, QRectF(70, 100, 460, 500), "#075B86", .19)
        self._halo(p, QRectF(120, 500, 360, 130), "#00DCC5", .18)
        self._floor(p, t, state, pulse)
        self._body(p, t, lift, glow)
        self._head(p, lift, glow)
        self._draw_hair(p, t, glow)
        self._state_fx(p, t, state, pulse)
        self._draw_particles(p, t, state)
        p.end()

    def _floor(self, p, t, state, pulse):
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, (rx, ry) in enumerate(((218,22),(184,18),(145,14),(108,10))):
            c = QColor("#36D9F4" if i%2 == 0 else "#20E6B5")
            c.setAlphaF(.34 + .12*math.sin(t*1.2-i*.6))
            p.setPen(self._pen(c, 1.2))
            p.drawEllipse(QRectF(300-rx, 590-ry, rx*2, ry*2))
        if state == "listening":
            for i in range(2):
                r = 145 + ((t*70+i*95)%125)
                c = QColor("#36DDF8")
                c.setAlphaF(max(0, .36-(r-145)/125*.32))
                p.setPen(self._pen(c, 1.5))
                p.drawEllipse(QRectF(300-r, 590-r*.1, r*2, r*.2))
        p.restore()

    def _body(self, p, t, lift, glow):
        p.save()
        p.translate(0, lift)
        path = QPainterPath()
        path.moveTo(252,355)
        path.cubicTo(235,402,188,414,130,438)
        path.cubicTo(78,460,72,520,78,590)
        path.cubicTo(160,625,225,632,300,632)
        path.cubicTo(375,632,440,625,522,590)
        path.cubicTo(528,520,522,460,470,438)
        path.cubicTo(412,414,365,402,348,355)
        path.closeSubpath()
        fill = QLinearGradient(150,370,450,630)
        fill.setColorAt(0,QColor("#031A30"))
        fill.setColorAt(.55,QColor("#06445A"))
        fill.setColorAt(1,QColor("#021426"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fill))
        p.drawPath(path)
        self._glow(p,path,"#27BFE9",.9*glow,1.2)
        p.save()
        p.setClipPath(path)
        for i in range(19):
            y = 420+i*10
            line = QPainterPath()
            line.moveTo(82,y+14*math.sin(t*.8+i))
            line.cubicTo(190,y-35,390,y+40,518,y+8*math.cos(t+i))
            self._glow(p,line,"#35E9BD" if i%3==0 else "#39BFEF",.48*glow,.65)
        for i in range(9):
            x = 150+i*38
            line = QPainterPath()
            line.moveTo(x,440)
            line.cubicTo(x-32,500,x+38,560,300+(x-300)*.8,630)
            self._glow(p,line,"#45DDF4",.38*glow,.55)
        p.restore()
        collar = QPainterPath()
        collar.moveTo(208,410)
        collar.cubicTo(245,430,275,437,300,430)
        collar.cubicTo(325,437,355,430,392,410)
        self._glow(p,collar,"#73F5DE",.75*glow,1)
        p.restore()

    def _head(self, p, lift, glow):
        p.save()
        p.translate(0,lift*.65)
        head = QPainterPath()
        head.moveTo(250,130)
        head.cubicTo(224,150,214,205,222,258)
        head.cubicTo(229,315,260,357,300,368)
        head.cubicTo(340,357,371,315,378,258)
        head.cubicTo(386,205,376,150,350,130)
        head.cubicTo(324,108,276,108,250,130)
        head.closeSubpath()
        fill = QLinearGradient(225,145,380,360)
        fill.setColorAt(0,QColor("#031A30"))
        fill.setColorAt(.55,QColor("#063A58"))
        fill.setColorAt(1,QColor("#05223B"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fill))
        p.drawPath(head)
        p.save()
        p.setClipPath(head)
        for i in range(-5,6):
            x = 300+i*13
            line = QPainterPath()
            line.moveTo(x,125)
            line.cubicTo(x-34,210,x+28,292,x,362)
            self._glow(p,line,"#42DDF4",.25*glow,.55)
        for i in range(9):
            y = 158+i*23
            line = QPainterPath()
            line.moveTo(225,y)
            line.quadTo(300,y+22*math.sin(i*.45),375,y-2)
            self._glow(p,line,"#56DCEB",.25*glow,.55)
        p.restore()
        self._glow(p,head,"#5BDDF7",.95*glow,1.3)
        p.restore()

    def _draw_hair(self, p, t, glow):
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i,(start,c1,c2,end,alpha,phase) in enumerate(self._hair):
            sway = math.sin(t*.85+phase)*(4 if i%4 else 7)
            line = QPainterPath()
            line.moveTo(*start)
            line.cubicTo(c1[0]+sway,c1[1],c2[0]-sway,c2[1],end[0]+sway*.55,end[1])
            self._glow(p,line,"#28E8C2" if i%5==0 else "#39BFEF",alpha*glow,.7 if i%6 else 1.1)
        for side in (-1,1):
            line = QPainterPath()
            if side < 0:
                line.moveTo(245,130)
                line.cubicTo(155,165,100,285,92,475)
                line.cubicTo(92,520,110,548,140,560)
            else:
                line.moveTo(355,130)
                line.cubicTo(445,165,500,285,508,475)
                line.cubicTo(508,520,490,548,460,560)
            self._glow(p,line,"#28E6C6",.82*glow,1.4)
        p.restore()

    def _state_fx(self, p, t, state, pulse):
        p.save()
        if state == "listening":
            for i in range(3):
                r = 92+((t*48+i*82)%118)
                c = QColor("#45E9F5")
                c.setAlphaF(max(0,.32*(1-(r-92)/118)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(self._pen(c,1.2))
                p.drawEllipse(QRectF(300-r,235-r*.65,r*2,r*1.3))
            self._audio_bars(p,t,"#48E8F3",.55+pulse*.35)
        elif state == "speaking":
            self._audio_bars(p,t,"#55DDF8",.65+pulse*.35)
            for i in range(4):
                y = 390+i*13+math.sin(t*5-i)*5
                line = QPainterPath()
                line.moveTo(165,y)
                line.cubicTo(220,y-10,380,y+10,435,y)
                self._glow(p,line,"#45E8C8",.38+pulse*.25,.8)
        elif state in {"thinking","transcribing"}:
            y = 120+(t*95)%390
            line = QPainterPath()
            line.moveTo(180,y)
            line.cubicTo(245,y-8,355,y+8,420,y)
            self._glow(p,line,"#8CECF5",.58,1)
        else:
            c = QColor("#4EEBD3")
            c.setAlphaF(.16+.08*(.5+.5*math.sin(t*1.3)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(self._pen(c,1))
            p.drawEllipse(QRectF(190,78,220,310))
        p.restore()

    def _audio_bars(self, p, t, color, strength):
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for side in (-1,1):
            cx = 300+side*205
            for i in range(5):
                h = 5+(8+17*abs(math.sin(t*5.5+i*.8+side)))*strength
                c = QColor(color)
                c.setAlphaF(.38+.4*strength)
                p.setBrush(QBrush(c))
                p.drawRoundedRect(QRectF(cx+(i-2)*7,318-h/2,2.8,h),1.4,1.4)
        p.restore()

    def _draw_particles(self, p, t, state):
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for x,y,r,speed,phase in self._particles:
            py = 30+((y-30-t*speed*9)%600)
            px = x+math.sin(t*.45+phase)*7
            alpha = .30+.24*math.sin(t*1.5+phase)+(.12 if state=="listening" else 0)
            c = QColor("#54EBC8" if int(phase*10)%2 else "#5CCEF5")
            c.setAlphaF(max(.06,min(.72,alpha)))
            p.setBrush(QBrush(c))
            p.drawEllipse(QRectF(px-r,py-r,r*2,r*2))
        p.restore()

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)
