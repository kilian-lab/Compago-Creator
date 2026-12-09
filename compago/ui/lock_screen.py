"""Lock screen: shown at start (and on Ctrl+L) when an app password is set.

A glass card with one password field. After 3 wrong passwords the next attempt has to
wait (30 s, doubling up to 15 min – see storage/auth_store.py); the wait is stored, so
restarting the app does not skip it. "Passwort vergessen?" switches the field to the
one-time recovery key, which removes the password.

Since Phase 44 (developer, 04.12.2026: "die Begrüßung nur beim Login, bei der Passwort-Eingabe")
the card greets by name and shows one quote in the app's language each time it appears –
unless "Begrüßung" is switched off in Einstellungen.

Note: this guards the app window, it does not encrypt the database file.
"""

from datetime import datetime

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..core import greeting as greeting_text
from ..core import user_settings
from ..core.calendar import MONTHS, WEEKDAYS
from ..storage import auth_store, profile_store, settings_store
from . import brand, live, motion, theme
from .glass import GlassFrame
from compago.i18n import tr

FLOAT_PX = 30            # the card floats up this far when the password is right
FLOAT_MS = 240


class _TypePulse(QWidget):
    """A soft glow around the password field that flares up with every typed character."""

    def __init__(self, field, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.field = field
        self.level = 0.0

    def flash(self):
        self.setGeometry(self.field.geometry().adjusted(-4, -4, 4, 4))
        self.raise_()
        self.show()
        motion.animate(self, "pulse", 1.0, 0.0, 420, self._set, motion.EXIT)

    def _set(self, value):
        self.level = value
        self.update()

    def paintEvent(self, event):
        if self.level <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(theme.ACCENT)
        for width, alpha in ((5, 26), (2.5, 60), (1.2, 150)):
            color.setAlpha(int(alpha * self.level))
            p.setPen(QPen(color, width))
            inset = 4 - width / 2
            p.drawRoundedRect(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), 14, 14)


def _label(text, name, wrap=False):
    label = QLabel(text)
    label.setObjectName(name)
    label.setAlignment(Qt.AlignCenter)
    label.setWordWrap(wrap)
    return label


class LockScreen(QWidget):
    unlocked = Signal()
    recovered = Signal()          # unlocked with the recovery key; the password is gone now

    def __init__(self, db_path=None, parent=None):
        super().__init__(parent)
        self._db = db_path
        self._recovery = False
        self._greeting = None            # (greeting, quote) while the card greets
        self.greetings_shown = 0

        outer = QVBoxLayout(self)
        outer.setSpacing(4)
        outer.addStretch(1)
        self.clock = _label("", "lockClock")
        self.date = _label("", "lockDate")
        for label in (self.clock, self.date):
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            outer.addWidget(label)
        outer.addSpacing(30)
        self.card = GlassFrame(radius=26, tint=theme.GLASS_TINT_STRONG)
        self.card.setFixedSize(440, 470)
        self.card.shimmer_always = True        # a slow light runs around its edge
        outer.addWidget(self.card, alignment=Qt.AlignHCenter)
        outer.addStretch(1)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(36, 30, 36, 26)
        layout.setSpacing(12)
        self.wordmark = brand.Wordmark(mark_size=64)       # the Compago logo (Figma, 03.12.2026)
        layout.addWidget(self.wordmark, alignment=Qt.AlignHCenter)
        self.title = _label(tr("Gesperrt"), "subtitle")
        layout.addWidget(self.title)
        self.quote = _label("", "greetingQuote", wrap=True)
        self.quote.hide()
        layout.addWidget(self.quote)
        layout.addStretch()
        self.field = QLineEdit()
        self.field.setEchoMode(QLineEdit.Password)
        self.field.returnPressed.connect(self.submit)
        self.field.textEdited.connect(lambda text: self.pulse.flash() if text else None)
        layout.addWidget(self.field)
        self.pulse = _TypePulse(self.field, self.card)
        self.unlock_button = live.ParallaxButton(tr("Entsperren"))
        self.unlock_button.setCursor(Qt.PointingHandCursor)
        self.unlock_button.clicked.connect(self.submit)
        layout.addWidget(self.unlock_button)
        self.status = _label("", "status", wrap=True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.switch_button = QPushButton()
        self.switch_button.setObjectName("textButton")
        self.switch_button.setCursor(Qt.PointingHandCursor)
        self.switch_button.clicked.connect(lambda: self.set_recovery_mode(not self._recovery))
        layout.addWidget(self.switch_button, alignment=Qt.AlignCenter)

        self._countdown = QTimer(self)
        self._countdown.setInterval(1000)
        self._countdown.timeout.connect(self._update_wait)
        self.set_recovery_mode(False)

    # ------------------------------------------------------------------ public
    def start(self):
        """Reset the card and focus the field (called each time the app locks)."""
        self._greeting = self.make_greeting()
        self.set_recovery_mode(False)
        self._update_wait()
        self.field.setFocus()

    def make_greeting(self):
        """("Guten Abend, Alex.", "„…“") – a new quote each time, not the last one again.
        None without a profile or with the greeting switched off."""
        profile = profile_store.load_profile(self._db)
        if not profile or not user_settings.load(self._db)["greeting"]:
            return None
        now = datetime.now()
        collection = greeting_text.load_collection()
        g_index, q_index = greeting_text.pick(now, settings_store.last_greeting(self._db), collection=collection)
        settings_store.remember_greeting(g_index, q_index, self._db)
        self.greetings_shown += 1
        return (greeting_text.simple(now, profile.get("name")),
                greeting_text.format_quote(collection["quotes"][q_index]))

    def set_recovery_mode(self, on):
        self._recovery = on
        self.field.clear()
        self.field.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        self.field.setPlaceholderText(tr("Wiederherstellungsschlüssel") if on else tr("Passwort"))
        greets = self._greeting is not None and not on
        if on:
            self.title.setText(tr("Mit Wiederherstellungsschlüssel entsperren"))
        else:
            self.title.setText(self._greeting[0] if greets else tr("Gesperrt"))
        self.quote.setText(self._greeting[1] if greets else "")
        self.quote.setVisible(greets)
        self.switch_button.setText(tr("‹ Zurück zum Passwort") if on else tr("Passwort vergessen?"))
        self.switch_button.setVisible(on or auth_store.has_recovery_key(self._db))
        self.status.setText("")
        self._update_wait()

    def submit(self):
        if auth_store.wait_seconds(db_path=self._db) > 0:
            self._update_wait()
            return
        text = self.field.text()
        if self._recovery:
            if auth_store.use_recovery_key(text, self._db):
                self.field.clear()
                self._float_away(self.recovered.emit)
                return
        elif auth_store.check_password(text, self._db):
            auth_store.reset_failures(self._db)
            self.field.clear()
            self._float_away(self.unlocked.emit)
            return
        wait = auth_store.register_failure(db_path=self._db)
        self.field.clear()
        live.shake(self.card)                  # a short "no"
        self._set_error(True)
        QTimer.singleShot(600, self, lambda: self._set_error(False))
        wrong = tr("Falscher Schlüssel.") if self._recovery else tr("Falsches Passwort.")
        if wait:
            self._update_wait()
        else:
            left = auth_store.FREE_ATTEMPTS - auth_store.failure_count(self._db)
            more = (tr("Noch 1 Versuch ohne Wartezeit.") if left == 1 else
                    tr("Noch {n} Versuche ohne Wartezeit.", n=left))
            self.status.setText(f"{wrong} {more}" if left > 0 else wrong)

    def is_waiting(self):
        return auth_store.wait_seconds(db_path=self._db) > 0

    def _float_away(self, then):
        """The right password: the card floats up and fades into the app."""
        if not motion.enabled() or not self.card.isVisible():
            then()
            return
        home = self.card.pos()

        def step(k):
            self.card.move(home - QPoint(0, round(FLOAT_PX * k)))

        def done():
            then()
            self.card.move(home)               # back in place for the next lock
        self.unlock_button.setEnabled(False)
        motion.animate(self.card, "float", 0.0, 1.0, FLOAT_MS, step, motion.EXIT, done)

    def _update_clock(self):
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M"))
        self.date.setText(tr("{weekday}, {day}. {month}", weekday=WEEKDAYS[now.weekday()], day=now.day,
                             month=MONTHS[now.month - 1]))
        self._clock_timer.start(1000 - now.microsecond // 1000 + 5)   # next full second

    def showEvent(self, event):
        super().showEvent(event)
        self._update_clock()

    # ----------------------------------------------------------------- helpers
    def _update_wait(self):
        wait = auth_store.wait_seconds(db_path=self._db)
        self.unlock_button.setEnabled(wait == 0)
        self.field.setEnabled(wait == 0)
        if wait:
            minutes, seconds = divmod(wait, 60)
            shown = f"{minutes}:{seconds:02d} min" if minutes else f"{seconds} s"
            self.status.setText(tr("Zu viele Fehlversuche. Nächster Versuch in {time}.", time=shown))
            if not self._countdown.isActive():
                self._countdown.start()
        else:
            if self._countdown.isActive():
                self._countdown.stop()
                self.status.setText("")
                self.field.setFocus()

    def _set_error(self, on):
        self.field.setProperty("error", on)
        self.field.style().unpolish(self.field)
        self.field.style().polish(self.field)

    def hideEvent(self, event):
        self._countdown.stop()           # no timer ticking while the app is unlocked
        self._clock_timer.stop()
        self.unlock_button.setEnabled(True)
        super().hideEvent(event)
