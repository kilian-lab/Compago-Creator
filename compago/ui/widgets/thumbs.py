"""Small pictures of image files. Big photos are read at reduced size, so this stays fast;
`ThumbLoader` does it in background threads and the page never freezes."""

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QImageReader, QPixmap


def load_image(path, width, height):
    """The picture fitted into width × height (phone photos upright), or None."""
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)          # a .jpg that really is a .png still works
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid():
        turned = bool(reader.transformation().value & 4)                 # rotated by 90°
        box = QSize(height, width) if turned else QSize(width, height)
        if size.width() > box.width() or size.height() > box.height():
            fitted = size.scaled(box, Qt.KeepAspectRatio)
            reader.setScaledSize(QSize(max(1, fitted.width()), max(1, fitted.height())))
    image = reader.read()
    if image.isNull():
        return None
    if image.width() > width or image.height() > height:
        image = image.scaled(width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return image


def load_pixmap(path, width, height):
    image = load_image(path, width, height)
    return QPixmap.fromImage(image) if image is not None else None


class _Job(QRunnable):
    def __init__(self, loader, key, path, size):
        super().__init__()
        self.loader, self.key, self.path, self.size = loader, key, path, size

    def run(self):
        if self.loader.stopped:
            return
        try:
            image = load_image(self.path, self.size, self.size)
            self.loader._loaded.emit(self.key, self.path, image)
        except RuntimeError:                         # the page was closed meanwhile
            pass


class ThumbLoader(QObject):
    ready = Signal(str, object)                      # path, QPixmap (None = no preview possible)
    _loaded = Signal(object, str, object)

    def __init__(self, size=160, keep=600, parent=None):
        super().__init__(parent)
        self.size, self.keep, self.stopped = size, keep, False
        self.cache, self._running = {}, set()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._loaded.connect(self._store, Qt.QueuedConnection)

    def request(self, path, version=None):
        """Cached pixmap (or None). Otherwise loads it and emits `ready` later.
        `version` (e.g. the change time) makes an edited file load again."""
        key = (path, version)
        if key in self.cache:
            return self.cache[key]
        if key not in self._running:
            self._running.add(key)
            self._pool.start(_Job(self, key, path, self.size))
        return None

    def cancel(self):
        """Forget what has not started yet (the folder was left)."""
        self._pool.clear()
        self._running.clear()

    def close(self):
        self.stopped = True
        self._pool.clear()
        self._pool.waitForDone(3000)

    def _store(self, key, path, image):
        self._running.discard(key)
        pix = QPixmap.fromImage(image) if image is not None else None
        self.cache[key] = pix
        while len(self.cache) > self.keep:
            self.cache.pop(next(iter(self.cache)))
        self.ready.emit(path, pix)
