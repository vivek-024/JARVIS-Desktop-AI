"""Hand pose geometry in mirrored screen coordinates, independent of the camera."""

import math
from collections import deque
from dataclasses import dataclass


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def clip(value, limit):
    return max(-limit, min(limit, value))


@dataclass
class HandResult:
    pose: str
    gesture: dict | None = None


class Recognizer:
    """One active hand. Use aspect-corrected, palm-relative distances for pose tests."""

    def __init__(self):
        self.cooldown = 0.0
        self.reset()

    def reset(self):
        self.trail = deque()
        self.grab = None
        self.armed_until = -1.0
        self.candidate = None
        self.held_since = 0.0
        self.fired = False
        self.last_time = None

    def update(self, points, now: float, aspect: float = 1.0) -> HandResult:
        if (
            not points
            or len(points) != 21
            or any(not math.isfinite(v) for p in points for v in p[:2])
        ):
            self.reset()
            return HandResult("none")
        if self.last_time is not None and (now - self.last_time > 0.48 or now < self.last_time):
            self.reset()
        self.last_time = now
        p = [(x * aspect, y) for x, y, *_ in points]
        scale = max(dist(p[0], p[9]), dist(p[5], p[17]))
        if scale < 0.035:
            self.reset()
            return HandResult("none")
        center = tuple(sum(points[i][k] for i in (0, 5, 9, 13, 17)) / 5 for k in (0, 1))
        extended = [dist(p[t], p[0]) > dist(p[t - 2], p[0]) + 0.16 * scale for t in (8, 12, 16, 20)]
        folded = [dist(p[t], p[0]) < dist(p[t - 2], p[0]) + 0.05 * scale for t in (8, 12, 16, 20)]
        tip = p[4]
        thumb = (
            tip[1] < p[3][1] < p[2][1]
            and p[2][1] - tip[1] > 0.40 * scale
            and abs(tip[0] - p[2][0]) < 0.58 * scale
            and tip[1] < min(p[i][1] for i in (6, 10, 14, 18)) - 0.14 * scale
        )
        pinch = dist(p[4], p[8]) / scale
        grasp = (
            pinch < (0.53 if self.grab else 0.36)
            and (self.grab or now <= self.armed_until)
            and not all(folded)
        )
        if grasp:
            pose = "pinch"
        elif all(folded):
            pose = "thumb_up" if thumb else "fist"
        elif sum(extended) >= 3 and extended[0] and pinch > 0.45:
            pose = "palm"
        else:
            pose = "tracking"

        if pose != self.candidate:
            self.candidate, self.held_since, self.fired = pose, now, False
        if pose != "palm":
            self.trail.clear()
        if pose != "pinch":
            self.grab = None

        if pose == "palm":
            self.armed_until = now + 1.1
            self.trail.append((now, *center))
            while self.trail and now - self.trail[0][0] > 0.46:
                self.trail.popleft()
            t, x, y = self.trail[0]
            dx = center[0] - x
            if (
                now >= self.cooldown
                and 0.10 <= now - t
                and abs(dx) > 0.21
                and abs(center[1] - y) < 0.14
            ):
                self.trail.clear()
                self.cooldown = now + 0.85
                return HandResult(
                    pose, {"action": "swipe", "direction": "right" if dx > 0 else "left"}
                )
        elif pose == "pinch":
            x, y = center
            current = (x, y, math.log(scale))
            if not self.grab:
                self.grab = current
            old = self.grab
            smooth = tuple(0.52 * a + 0.48 * b for a, b in zip(current, old, strict=True))
            self.grab = smooth
            return HandResult(
                pose,
                {
                    "action": "globe",
                    "dx": clip(smooth[0] - old[0], 0.1),
                    "dy": clip(smooth[1] - old[1], 0.1),
                    "zoom": clip(smooth[2] - old[2], 0.1),
                },
            )
        elif pose in {"thumb_up", "fist"}:
            if now - self.held_since >= 0.52 and not self.fired and now >= self.cooldown:
                self.fired = True
                self.cooldown = now + 1.0
                self.armed_until = -1
                return HandResult(pose, {"action": "listen" if pose == "thumb_up" else "sleep"})
        return HandResult(pose)
