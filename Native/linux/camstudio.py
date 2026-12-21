"""Cam Studio receiver for Debian. Only Python's standard library is needed."""
import argparse
import ctypes
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import threading

HEADER = struct.Struct(">IqI")
MAX_PACKET = 8 * 1024 * 1024
WIDTH, HEIGHT, FPS = 1280, 720, 30
FRAME = WIDTH * HEIGHT * 3


def receive(sock, count):
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("El celular cerró la conexión")
        data.extend(chunk)
    return data


def packet(sock):
    size, pts, flags = HEADER.unpack(receive(sock, HEADER.size))
    if not 0 < size <= MAX_PACKET:
        raise ValueError(f"Tamaño de paquete inválido: {size}")
    return receive(sock, size), pts, flags


def camera(device):
    os.environ["CAMSTUDIO_DEVICE"] = device
    lib = ctypes.CDLL(str(Path(__file__).resolve().with_name(
        "libCamStudioVirtualCamera.so")), use_errno=True)
    lib.CamStudioInitialize.argtypes = [ctypes.c_int] * 3
    lib.CamStudioInitialize.restype = ctypes.c_bool
    lib.CamStudioWriteFrame.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.CamStudioWriteFrame.restype = ctypes.c_bool
    lib.CamStudioShutdown.argtypes = []
    lib.CamStudioShutdown.restype = None
    if not lib.CamStudioInitialize(WIDTH, HEIGHT, FPS):
        raise OSError(f"No se pudo inicializar {device}. Revisá v4l2loopback y permisos.")
    return lib


def command(preview):
    decoder = ["-loglevel", "warning", "-flags", "low_delay", "-probesize",
               "32768", "-analyzeduration", "1", "-f", "h264", "-i", "pipe:0"]
    if preview:
        return ["ffplay", "-autoexit", "-framedrop", "-window_title", "Cam Studio",
                *decoder]
    return ["ffmpeg", "-nostdin", *decoder, "-vf", f"scale={WIDTH}:{HEIGHT}",
            "-pix_fmt", "bgr24", "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"]


def stream(sock, lib):
    errors = []
    proc = subprocess.Popen(command(lib is None), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE if lib else None)

    def feed():
        try:
            while True:
                payload, _, _ = packet(sock)
                proc.stdin.write(payload)
                proc.stdin.flush()
        except BrokenPipeError:
            pass
        except (OSError, ValueError) as exc:
            errors.append(exc)
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass

    worker = threading.Thread(target=feed, daemon=True)
    worker.start()
    try:
        first = True
        while lib:
            frame = proc.stdout.read(FRAME)
            if not frame:
                raise OSError(errors[0] if errors else "FFmpeg terminó sin más cuadros")
            if len(frame) != FRAME:
                raise OSError("Cuadro incompleto de FFmpeg")
            if not lib.CamStudioWriteFrame(frame, FRAME):
                raise OSError(os.strerror(ctypes.get_errno()))
            if first:
                print("Primer cuadro decodificado.", flush=True)
                first = False
        status = proc.wait()
        if errors:
            raise errors[0]
        if status:
            raise OSError(f"ffplay terminó con código {status}")
    finally:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        worker.join(timeout=2)
        if proc.stdout:
            proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description="Recibir video de Cam Studio Android")
    parser.add_argument("ip", help="IP del celular")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--device", help="Publicar en la cámara virtual, p. ej. /dev/video42")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Puerto fuera de rango")
    lib = camera(args.device) if args.device else None
    try:
        with socket.create_connection((args.ip, args.port), timeout=10) as sock:
            print("TCP conectado. Esperando H.264...", flush=True)
            stream(sock, lib)
    finally:
        if lib:
            lib.CamStudioShutdown()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        sys.exit(f"Cam Studio: {error}")
