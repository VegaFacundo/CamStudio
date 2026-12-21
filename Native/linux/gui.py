"""Compact GTK4 frontend for the Debian receiver."""
import ctypes
import ipaddress
import json
import os
import socket
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

import camstudio as core

PW, PH = 416, 234
DEFAULT_CONNECTION = ("192.168.100.203", 5000)
SETTINGS = Path(GLib.get_user_config_dir()) / "camstudio" / "connection.json"


def load_connection():
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        host, port = data["Host"], data["Port"]
        if isinstance(host, str) and type(port) is int and 1 <= port <= 65535:
            return str(ipaddress.IPv4Address(host)), port
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return DEFAULT_CONNECTION


def save_connection(host, port):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.NamedTemporaryFile(dir=SETTINGS.parent, delete=False)
        try:
            with tmp:
                tmp.write(json.dumps({"Host": host, "Port": port}).encode())
            os.replace(tmp.name, SETTINGS)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    except OSError as exc:
        print(f"No se pudo guardar la conexión: {exc}", flush=True)


class Preview:
    """A single latest frame in each direction, never a backlog of stale frames."""
    def __init__(self):
        self.source = deque(maxlen=1)
        self.ready = deque(maxlen=1)
        self.stop = threading.Event()
        self.lib = ctypes.CDLL(str(Path(__file__).resolve().with_name("libCamStudioPreview.so")))
        self.lib.PreviewCreate.argtypes = [ctypes.c_int] * 4
        self.lib.PreviewCreate.restype = ctypes.c_void_p
        self.lib.PreviewScale.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
            ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        self.lib.PreviewScale.restype = ctypes.c_int
        self.lib.PreviewFree.argtypes = [ctypes.c_void_p]
        self.lib.PreviewFree.restype = None
        self.ctx = self.lib.PreviewCreate(core.WIDTH, core.HEIGHT, PW, PH)
        if not self.ctx:
            raise OSError("No se pudo iniciar el escalado")
        self.thread = threading.Thread(target=self.run)
        self.thread.start()

    def run(self):
        rgb = ctypes.create_string_buffer(PW * PH * 3 + 64)
        try:
            while not self.stop.wait(1 / 20):
                if self.source:
                    frame = self.source.pop()
                    rows = self.lib.PreviewScale(self.ctx, frame, core.WIDTH * 3,
                                                 core.HEIGHT, rgb, PW * 3)
                    if rows == PH:
                        self.ready.append(rgb[:PW * PH * 3])
        finally:
            self.lib.PreviewFree(self.ctx)

    def close(self):
        self.stop.set()
        self.thread.join()


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Cam Studio", resizable=False)
        self.worker = self.sock = self.scaler = self.lib = None
        self.stopping = threading.Event()
        self.closing = False
        self.output = ""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, "set_margin_" + side)(14)
        self.set_child(box)
        row = Gtk.Box(spacing=8)
        host, port = load_connection()
        self.ip = Gtk.Entry(text=host, width_chars=15, hexpand=True)
        self.port = Gtk.Entry(text=str(port), width_chars=5, max_length=5)
        for widget in (Gtk.Label(label="IP"), self.ip, Gtk.Label(label="Puerto"), self.port):
            row.append(widget)
        box.append(row)
        self.preview = Gtk.Picture(can_shrink=True, halign=Gtk.Align.CENTER)
        self.preview.set_size_request(PW, PH)
        self.placeholder = Gtk.Label(label="Sin señal", width_request=PW, height_request=PH)
        self.stack = Gtk.Stack()
        self.stack.add_named(self.placeholder, "off")
        self.stack.add_named(self.preview, "video")
        css = Gtk.CssProvider()
        css.load_from_data(b".monitor {background:#111820;color:#c1ccd8;border-radius:8px;}")
        Gtk.StyleContext.add_provider_for_display(self.get_display(), css, 600)
        self.stack.add_css_class("monitor")
        box.append(self.stack)
        self.status = Gtk.Label(label="Desconectado", xalign=0, wrap=True, max_width_chars=48)
        box.append(self.status)
        buttons = Gtk.Box(spacing=8, homogeneous=True)
        self.start = Gtk.Button(label="Conectar")
        self.start.add_css_class("suggested-action")
        self.stop = Gtk.Button(label="Desconectar", sensitive=False)
        buttons.append(self.start)
        buttons.append(self.stop)
        box.append(buttons)
        self.start.connect("clicked", self.begin)
        self.stop.connect("clicked", self.disconnect_video)
        self.port.connect("activate", self.begin)
        self.ip.connect("activate", self.begin)
        self.connect("close-request", self.on_close)
        self.timer = GLib.timeout_add(50, self.draw_latest)

    def begin(self, *_):
        if self.worker:
            return
        try:
            host = str(ipaddress.IPv4Address(self.ip.get_text().strip()))
            port = int(self.port.get_text())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.status.set_text("Revisá la dirección IPv4 y el puerto (1–65535).")
            return
        self.stopping.clear()
        self.times = deque(maxlen=60)
        self.rate = ""
        self.stop.set_sensitive(True)
        self.stop.grab_focus()
        self.status.set_text("Conectando al celular…")
        for widget in (self.start, self.ip, self.port):
            widget.set_sensitive(False)
        self.worker = threading.Thread(target=self.receive, args=(host, port))
        self.worker.start()

    def receive(self, host, port):
        message = "Desconectado"
        try:
            with socket.create_connection((host, port), timeout=8) as sock:
                self.sock = sock
                if self.stopping.is_set():
                    return
                device = os.getenv("CAMSTUDIO_DEVICE", "/dev/video42")
                try:
                    self.lib = core.camera(device)
                    self.output = f"En vivo  ·  Cámara virtual {device}"
                except OSError as exc:
                    print(exc, flush=True)
                    self.output = f"Solo vista previa  ·  {device} no disponible"
                self.scaler = Preview()
                self.pending_connection = (host, port)
                core.stream(sock, self)
        except (OSError, ValueError) as exc:
            message = f"Sin señal. Revisá la app y la red. {exc}"
        finally:
            self.sock = None
            if self.scaler:
                self.scaler.close()
            if self.lib:
                self.lib.CamStudioShutdown()
                self.lib = None
            GLib.idle_add(self.finished, message)

    def CamStudioWriteFrame(self, frame, size):
        if self.pending_connection and not self.stopping.is_set():
            save_connection(*self.pending_connection)
            self.pending_connection = None
        if self.lib and not self.lib.CamStudioWriteFrame(frame, size):
            print(os.strerror(ctypes.get_errno()), flush=True)
            self.lib.CamStudioShutdown()
            self.lib = None
            self.output = "Solo vista previa  ·  Falló la salida virtual"
        self.scaler.source.append(frame)
        self.times.append(time.monotonic())
        if len(self.times) >= 10:
            fps = (len(self.times) - 1) / (self.times[-1] - self.times[0])
            self.rate = f"  ·  {fps:.1f} fps"
        return True

    def draw_latest(self):
        if self.scaler and self.scaler.ready and not self.stopping.is_set():
            rgb = self.scaler.ready.pop()
            self.preview.set_paintable(Gdk.MemoryTexture.new(PW, PH,
                Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(rgb), PW * 3))
            self.stack.set_visible_child_name("video")
            self.status.set_text(self.output + self.rate)
        return True

    def disconnect_video(self, *_):
        self.stopping.set()
        self.stop.set_sensitive(False)
        self.status.set_text("Desconectando…")
        sock = self.sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def finished(self, message):
        self.worker = self.scaler = None
        self.preview.set_paintable(None)
        self.stack.set_visible_child_name("off")
        self.status.set_text("Desconectado" if self.stopping.is_set() else message)
        self.stop.set_sensitive(False)
        for widget in (self.start, self.ip, self.port):
            widget.set_sensitive(True)
        if self.closing:
            self.close()
        return False

    def on_close(self, *_):
        if self.worker:
            self.closing = True
            self.disconnect_video()
            return True
        GLib.source_remove(self.timer)
        return False


def activate(app):
    window = app.get_active_window() or Window(app)
    window.present()


if __name__ == "__main__":
    app = Gtk.Application(application_id="local.camstudio.Receiver")
    app.connect("activate", activate)
    app.run(None)
