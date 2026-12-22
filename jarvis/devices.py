"""PortAudio device negotiation and short local hardware tests."""

import math
from contextlib import contextmanager

from .memory import UserError


def inventory():
    try:
        import sounddevice as sd

        apis = sd.query_hostapis()
        items = [
            {
                "id": i,
                "label": f"{d['name']} ({apis[d['hostapi']]['name']})",
                "input": bool(d["max_input_channels"]),
                "output": bool(d["max_output_channels"]),
            }
            for i, d in enumerate(sd.query_devices())
        ]
        return {"items": items}
    except Exception as exc:
        raise UserError("Cannot enumerate audio. Run Setup-Voice.cmd and restart.") from exc


@contextmanager
def stream(sd, device, rate, block, recording):
    """Prefer mono. Retry at the device's shared rate and with stereo if necessary."""
    factory = sd.InputStream if recording else sd.OutputStream
    kind = "input" if recording else "output"
    choices = [(rate, 1)]
    try:
        info = sd.query_devices(device, kind)
        native = round(info["default_samplerate"])
        choices.append((native, 1))
        if info["max_" + kind + "_channels"] >= 2:
            choices.append((native, 2))
    except Exception:
        pass
    reason = ""
    for hz, channels in dict.fromkeys(choices):
        frames = round(hz * block / rate)
        handle = None
        try:
            handle = factory(
                samplerate=hz, channels=channels, dtype="int16", device=device, blocksize=frames
            )
            io = handle.__enter__()
        except Exception as exc:
            if handle is not None and hasattr(handle, "close"):
                handle.close()
            reason = str(exc).splitlines()[0][:120] if str(exc) else type(exc).__name__
            continue
        try:
            yield io, hz, channels, frames
        finally:
            handle.__exit__(None, None, None)
        return
    raise UserError(
        f"Audio {kind} failed. Check Windows permissions and choose a different device in Settings. {reason}"
    )


def convert(pcm, source, target):
    if source == target:
        return pcm
    import numpy as np
    from scipy.signal import resample_poly

    factor = math.gcd(source, target)
    out = resample_poly(pcm.astype(np.float32), target // factor, source // factor)
    return np.clip(np.rint(out), -32768, 32767).astype(np.int16)


def microphone_block(data, hz, size):
    import numpy as np

    from .audio import RATE

    # Some stereo headsets expose the microphone on one side only.
    channel = (
        0 if data.shape[1] == 1 else int(np.argmax(np.mean(data.astype(np.float32) ** 2, axis=0)))
    )
    block = convert(np.ascontiguousarray(data[:, channel]), hz, RATE)
    if len(block) < size:
        block = np.pad(block, (0, size - len(block)))
    return block[:size].copy()


def probe(action, device, threshold):
    try:
        import numpy as np
        import sounddevice as sd

        from .audio import BLOCK, RATE, chime

        recording = action == "mic"
        with stream(sd, device, RATE, BLOCK, recording) as (io, hz, channels, frames):
            if not recording:
                pcm = convert(chime(), RATE, hz)
                io.write(np.repeat(pcm[:, None], channels, axis=1))
                return {"message": f"Chime sent at {hz} Hz. If silent, try another output."}
            peak = 0
            for _ in range(60):
                data, _ = io.read(frames)
                pcm = microphone_block(data, hz, BLOCK)
                peak = max(peak, float(np.sqrt(np.mean((pcm.astype(np.float32) / 32768) ** 2))))
            result = (
                "Speech level detected"
                if peak >= threshold
                else "Too quiet. Check mute, input volume or microphone selection"
            )
            return {"message": f"{result} · {hz} Hz · peak {peak:.4f} · trigger {threshold:.4f}"}
    except UserError:
        raise
    except Exception as exc:
        raise UserError(
            f"Audio test failed ({type(exc).__name__}). Check device permissions and setup."
        ) from exc
