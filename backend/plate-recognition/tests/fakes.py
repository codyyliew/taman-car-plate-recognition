import numpy as np

from backend.camera import Frame

FRAME_SIZE = (32, 24)


def make_frame(brightness: int) -> Frame:
    return np.full((FRAME_SIZE[1], FRAME_SIZE[0], 3), brightness, dtype=np.uint8)


class FakeCapture:
    def __init__(self, frames: list[Frame]) -> None:
        self._frames = iter(frames)
        self.is_released = False

    def read(self) -> tuple[bool, Frame | None]:
        frame = next(self._frames, None)
        return frame is not None, frame

    def release(self) -> None:
        self.is_released = True


class FakeCaptureFactory:
    def __init__(self, frames_per_connection: list[list[Frame]]) -> None:
        self._frames_per_connection = iter(frames_per_connection)
        self.opened_locations: list[int | str] = []
        self.captures: list[FakeCapture] = []

    def __call__(self, location: int | str) -> FakeCapture:
        self.opened_locations.append(location)
        capture = FakeCapture(next(self._frames_per_connection, []))
        self.captures.append(capture)
        return capture
