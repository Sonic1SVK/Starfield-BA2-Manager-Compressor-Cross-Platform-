"""Prehrávanie zvuku zo Starfield BA2 (.wem – Audiokinetic Wwise).

Starfield ukladá zvuk ako .wem (RIFF s kodekom Wwise Vorbis 0xFFFF alebo Wwise Opus 0x3040/0x3041).
Bežné prehrávače ich nepoznajú, preto sa najprv dekódujú do .wav:
  1. 'vgmstream-cli' (odporúčané, zvláda všetky varianty) – v priečinku programu alebo v PATH,
  2. záloha: čisté PCM .wem sa len skopíruje, inak sa skúsi 'ffmpeg'.
Hotový .wav sa prehrá systémovým prehrávačom (winsound / afplay / ffplay / paplay / pw-play / aplay / play).
"""
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import time
import wave

from ba2_core import BA2Error

HERE = os.path.dirname(os.path.realpath(__file__))
_WIN = sys.platform == "win32"
_NOWINDOW = {"creationflags": 0x08000000} if _WIN else {}      # CREATE_NO_WINDOW
AUDIO_EXTS = (".wem", ".wav", ".ogg", ".mp3", ".flac")


class AudioError(BA2Error):
    """key = kľúč prekladu (no_decoder / no_player / decode_failed), detail = doplnok do správy."""

    def __init__(self, key: str, detail: str = ""):
        super().__init__(f"{key}: {detail}" if detail else key)
        self.key = key
        self.detail = detail


def is_audio(name: str) -> bool:
    return name.lower().endswith(AUDIO_EXTS)


# ---------------------------------------------------------------- hľadanie nástrojov
def _find_tool(names):
    exe = [n + ".exe" for n in names] if _WIN else []
    for base in (HERE, os.path.join(HERE, "vgmstream"), os.path.join(HERE, "tools")):
        for n in exe + list(names):
            p = os.path.join(base, n)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def find_vgmstream():
    return _find_tool(("vgmstream-cli", "vgmstream_cli", "vgmstream"))


def find_ffmpeg():
    return _find_tool(("ffmpeg",))


# ---------------------------------------------------------------- dekódovanie
def _riff_format_tag(data: bytes):
    if len(data) >= 22 and data[:4] == b"RIFF" and data[8:12] == b"WAVE" and data[12:16] == b"fmt ":
        return struct.unpack_from("<H", data, 20)[0]
    return None


def _run(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, **_NOWINDOW)


def _ok(path):
    return os.path.isfile(path) and os.path.getsize(path) > 44


def decode_to_wav(data: bytes, name: str, tmp_dir: str) -> str:
    """Z dát súboru (rozbalený .wem/.wav/...) vyrobí .wav v tmp_dir a vráti jeho cestu.
    Už dekódované súbory sa znova nedekódujú (cache podľa obsahu)."""
    key = hashlib.md5(data).hexdigest()
    wav = os.path.join(tmp_dir, key + ".wav")
    if _ok(wav):
        return wav
    ext = os.path.splitext(name)[1].lower() or ".wem"
    src = os.path.join(tmp_dir, key + "_src" + ext)
    with open(src, "wb") as fh:
        fh.write(data)
    errors = []
    try:
        vgm = find_vgmstream()
        if vgm:
            r = _run([vgm, "-i", "-o", wav, src])             # -i = bez opakovania slučky
            if r.returncode == 0 and _ok(wav):
                return wav
            errors.append("vgmstream: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
        if ext == ".wav" or (ext == ".wem" and _riff_format_tag(data) == 1):    # čisté PCM
            shutil.copyfile(src, wav)
            if _ok(wav):
                return wav
        ff = find_ffmpeg()
        if ff:
            r = _run([ff, "-y", "-v", "error", "-i", src, "-f", "wav", wav])
            if r.returncode == 0 and _ok(wav):
                return wav
            errors.append("ffmpeg: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
        if not vgm:
            raise AudioError("no_decoder")
        raise AudioError("decode_failed", "\n".join(errors))
    except subprocess.TimeoutExpired:
        raise AudioError("decode_failed", "timeout")
    finally:
        try:
            os.remove(src)
        except OSError:
            pass
        if os.path.exists(wav) and not _ok(wav):
            try:
                os.remove(wav)
            except OSError:
                pass


# ---------------------------------------------------------------- prehrávanie
def _wav_seconds(path: str) -> float:
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except Exception:
        return 0.0


class Player:
    """Jednoduchý prehrávač .wav cez systémové prostriedky (bez ďalších Python balíkov)."""

    def __init__(self):
        self.proc = None
        self._deadline = 0.0

    def _linux_cmd(self, path):
        for exe, args in (("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
                          ("paplay", []), ("pw-play", []), ("aplay", ["-q"]), ("play", ["-q"])):
            p = shutil.which(exe)
            if p:
                return [p] + args + [path]
        return None

    def play(self, wav: str) -> None:
        self.stop()
        if _WIN:
            import winsound
            winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC)
            self._deadline = time.monotonic() + _wav_seconds(wav) + 0.3
            return
        if sys.platform == "darwin":
            cmd = ["afplay", wav]
        else:
            cmd = self._linux_cmd(wav)
        if not cmd:
            raise AudioError("no_player")
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
        except OSError as e:
            raise AudioError("no_player", str(e))

    def is_playing(self) -> bool:
        if _WIN:
            return time.monotonic() < self._deadline
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if _WIN:
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
            self._deadline = 0.0
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=2)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
            self.proc = None