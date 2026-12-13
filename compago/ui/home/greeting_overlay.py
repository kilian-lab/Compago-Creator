"""Welcome card shown once per launch at the top centre of Home.

Since 2026-11-29 (user wish) it shows only two things: a calm greeting
("Guten Abend, Alex.") and the quote. No caps headline, no "Was möchtest du als
Nächstes tun?" line.

It floats above Home (not part of the layout), so everything else stays clickable.
Dismiss: click it, Esc, Ctrl+K (also focuses the command bar), or wait ~9 s.
"""

from PySide6.QtCore import QEasingCurve, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout

from .. import motion, theme
from ..glass import GlassFrame, find_backdrop
from ..widgets.common import label
from compago.i18n import tr

WIDTH = 560
TOP = 100            # just below the header row with the command bar
SLIDE_PX = 12
IN_MS = 350
OUT_MS = 250
AUTO_HIDE_MS = 9000


class GreetingOverlay(GlassFrame):
    """Floating glass with a stronger tint, so it reads clearly above Home."""

    dismissed = Signal()

    def __init__(self, parent):
        super().__init__(parent, radius=24, tint=theme.GLASS_TINT_STRONG, glass=True)
        self.setObjectName("greetingCard")
        self.setFixedWidth(WIDTH)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Klicken oder Esc zum Schließen"))

        body = QVBoxLayout(self)
        body.setContentsMargins(28, 22, 28, 24)
        body.setSpacing(8)
        self.greeting_label = label("", "greetingText", wrap=True)
        self.quote_label = label("", "greetingQuote", wrap=True)
        body.addWidget(self.greeting_label)
        body.addWidget(self.quote_label)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)
        self._auto_hide = QTimer(self)
        self._auto_hide.setSingleShot(True)
        self._auto_hide.timeout.connect(self.dismiss)
        self._anim = None
        self.hide()

    # --- public ------------------------------------------------------------------
    def present(self, greeting, quote):
        """Show the greeting ("Guten Abend, Alex.") and the quote."""
        self.greeting_label.setText(greeting)
        self.quote_label.setText(quote)
        self.adjustSize()
        end = self._home_pos()
        # Real glass blurs what is under it: take ONE snapshot of Home (scene + cards)
        # under the card's spot while the card is still hidden, blur it, keep it.
        backdrop = find_backdrop(self)
        if backdrop is not None and not self.isVisible():
            top_left = self.parentWidget().mapTo(backdrop, end)
            self.capture_behind(backdrop, QRect(top_left, self.size()))
        self.show()
        self.raise_()
        self._animate(end - QPoint(0, SLIDE_PX), end, 0.0, 1.0, IN_MS, QEasingCurve.OutCubic)
        self._auto_hide.start(AUTO_HIDE_MS)

    def dismiss(self):
        if not self.isVisible() or self.property("closing"):
            return
        self.setProperty("closing", True)
        self._auto_hide.stop()
        start = self.pos()
        self._animate(start, start - QPoint(0, SLIDE_PX), self._opacity.opacity(), 0.0,
                      OUT_MS, QEasingCurve.InCubic, on_done=self._finish_dismiss)

    def _anim_running(self):
        """True while the slide/fade animation still runs (tests wait for it)."""
        return self._anim is not None and self._anim.is_running()

    def reposition(self):
        """Keep it centred when Home is resized."""
        if self.isVisible() and not self.property("closing"):
            self.move(self._home_pos())

    # --- internals -------------------------------------------------------------
    def _home_pos(self):
        return QPoint(max((self.parentWidget().width() - WIDTH) // 2, 0), TOP)

    def _animate(self, start, end, fade_from, fade_to, ms, curve, on_done=None):
        if self._anim:
            self._anim.stop()
        # The opacity effect only runs during the fade: fully shown, the card is drawn
        # directly instead of through an offscreen copy on every repaint.
        self._opacity.setEnabled(True)
        anim = motion.Tween(self, 0.0, 1.0, 1 if theme.REDUCED_MOTION else ms, QEasingCurve(curve))

        def step(k):
            self.move(motion._mix(start, end, k))
            self._opacity.setOpacity(fade_from + (fade_to - fade_from) * k)

        def done():
            if self._opacity.opacity() >= 1.0:
                self._opacity.setEnabled(False)
            if on_done:
                on_done()
        anim.valueChanged.connect(step)
        anim.finished.connect(done)
        self._anim = anim
        step(0.0)
        anim.start()

    def _finish_dismiss(self):
        self.hide()
        self.setProperty("closing", False)
        self.dismissed.emit()

    def mousePressEvent(self, event):
        self.dismiss()
