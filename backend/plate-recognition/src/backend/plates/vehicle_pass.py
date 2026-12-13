from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher

from backend.plate_reader import BoundingBox, Frame, PlateRead
from backend.plates.matching import look_alike_key
from backend.plates.normalise import InvalidPlateError, normalise_plate
from backend.plates.voting import TextSighting, VotedPlate, vote_plate


@dataclass(frozen=True, slots=True)
class FrameReads:
    captured_at: float
    frame: Frame
    reads: list[PlateRead]


@dataclass(frozen=True, slots=True)
class VotingPolicy:
    min_frames: int = 3
    emit_confidence: float = 0.9
    min_text_similarity: float = 0.6
    leave_after_seconds: float = 1.5
    cooldown_seconds: float = 30.0
    max_votes: int = 50


@dataclass(frozen=True, slots=True)
class PassSnapshot:
    frame: Frame
    plate_crop: Frame
    bounding_box: BoundingBox

    @property
    def plate_area(self) -> int:
        return box_area(self.bounding_box)


@dataclass(frozen=True, slots=True)
class VehiclePass:
    plate: str
    confidence: float
    frame_count: int
    first_seen: float
    last_seen: float
    snapshot: PassSnapshot


@dataclass(slots=True, eq=False)
class PlateTrack:
    first_seen: float
    last_seen: float
    last_box: BoundingBox
    last_text: str
    snapshot: PassSnapshot
    sightings: deque[TextSighting]
    frame_count: int = 0
    emitted_plate: str | None = None


@dataclass(frozen=True, slots=True)
class VisibleSighting:
    sighting: TextSighting
    box: BoundingBox


def box_area(box: BoundingBox) -> int:
    return max(0, box.x2 - box.x1) * max(0, box.y2 - box.y1)


def box_overlap(first: BoundingBox, second: BoundingBox) -> float:
    intersection = BoundingBox(
        x1=max(first.x1, second.x1),
        y1=max(first.y1, second.y1),
        x2=min(first.x2, second.x2),
        y2=min(first.y2, second.y2),
    )
    shared = box_area(intersection)
    union = box_area(first) + box_area(second) - shared
    return shared / union if union else 0.0


def clip_box(box: BoundingBox, frame: Frame) -> BoundingBox:
    height, width = frame.shape[:2]
    return BoundingBox(
        x1=min(max(box.x1, 0), width),
        y1=min(max(box.y1, 0), height),
        x2=min(max(box.x2, 0), width),
        y2=min(max(box.y2, 0), height),
    )


def take_snapshot(frame: Frame, visible_box: BoundingBox) -> PassSnapshot:
    crop = frame[visible_box.y1 : visible_box.y2, visible_box.x1 : visible_box.x2].copy()
    return PassSnapshot(frame=frame.copy(), plate_crop=crop, bounding_box=visible_box)


def text_similarity(first: str, second: str) -> float:
    return SequenceMatcher(None, look_alike_key(first), look_alike_key(second)).ratio()


def visible_sightings(frame_reads: FrameReads) -> Iterator[VisibleSighting]:
    for read in frame_reads.reads:
        visible_box = clip_box(read.bounding_box, frame_reads.frame)
        if box_area(visible_box) == 0:
            continue
        try:
            text = normalise_plate(read.text)
        except InvalidPlateError:
            continue
        yield VisibleSighting(TextSighting(text=text, confidence=read.confidence), visible_box)


class PlatePassVoter:
    def __init__(self, policy: VotingPolicy | None = None) -> None:
        self._policy = policy or VotingPolicy()
        self._tracks: list[PlateTrack] = []
        self._last_seen_by_plate: dict[str, float] = {}
        self._latest_capture: float | None = None

    def observe(self, frame_reads: FrameReads) -> list[VehiclePass]:
        now = frame_reads.captured_at
        passes = self._restart_if_time_went_back(now) + self._close_departed(now)
        updated: list[PlateTrack] = []
        for visible in visible_sightings(frame_reads):
            track = self._find_track(visible, updated) or self._start_track(frame_reads, visible)
            self._add_sighting(track, frame_reads, visible)
            updated.append(track)
        passes += [self._emit(track) for track in updated if self._is_ready(track)]
        return [vehicle_pass for vehicle_pass in passes if vehicle_pass]

    def flush(self) -> list[VehiclePass]:
        remaining = [self._emit(track) for track in self._tracks if track.emitted_plate is None]
        self._tracks = []
        return [vehicle_pass for vehicle_pass in remaining if vehicle_pass]

    def _restart_if_time_went_back(self, now: float) -> list[VehiclePass | None]:
        went_back = self._latest_capture is not None and now < self._latest_capture
        self._latest_capture = now
        if not went_back:
            return []
        passes: list[VehiclePass | None] = list(self.flush())
        self._last_seen_by_plate = {}
        return passes

    def _find_track(self, visible: VisibleSighting, taken: list[PlateTrack]) -> PlateTrack | None:
        text = visible.sighting.text
        matching = [
            (
                text_similarity(track.last_text, text),
                box_overlap(track.last_box, visible.box),
                track,
            )
            for track in self._tracks
            if track not in taken and self._could_be_same_vehicle(track, text)
        ]
        if not matching:
            return None
        return max(matching, key=lambda scored_track: scored_track[:2])[2]

    def _could_be_same_vehicle(self, track: PlateTrack, text: str) -> bool:
        if track.emitted_plate is not None:
            return look_alike_key(track.emitted_plate) == look_alike_key(text)
        return text_similarity(track.last_text, text) >= self._policy.min_text_similarity

    def _start_track(self, frame_reads: FrameReads, visible: VisibleSighting) -> PlateTrack:
        track = PlateTrack(
            first_seen=frame_reads.captured_at,
            last_seen=frame_reads.captured_at,
            last_box=visible.box,
            last_text=visible.sighting.text,
            snapshot=take_snapshot(frame_reads.frame, visible.box),
            sightings=deque(maxlen=self._policy.max_votes),
        )
        self._tracks.append(track)
        return track

    def _add_sighting(
        self, track: PlateTrack, frame_reads: FrameReads, visible: VisibleSighting
    ) -> None:
        track.sightings.append(visible.sighting)
        track.frame_count += 1
        track.last_seen = frame_reads.captured_at
        track.last_box = visible.box
        track.last_text = visible.sighting.text
        if box_area(visible.box) > track.snapshot.plate_area:
            track.snapshot = take_snapshot(frame_reads.frame, visible.box)
        if track.emitted_plate is not None:
            self._last_seen_by_plate[track.emitted_plate] = track.last_seen

    def _vote(self, track: PlateTrack) -> VotedPlate:
        return vote_plate(track.sightings, min_votes=self._policy.min_frames)

    def _is_ready(self, track: PlateTrack) -> bool:
        if track.emitted_plate is not None or track.frame_count < self._policy.min_frames:
            return False
        return self._vote(track).confidence >= self._policy.emit_confidence

    def _close_departed(self, now: float) -> list[VehiclePass | None]:
        departed = [
            track
            for track in self._tracks
            if now - track.last_seen > self._policy.leave_after_seconds
        ]
        self._tracks = [track for track in self._tracks if track not in departed]
        self._forget_plates_seen_before(now - self._policy.cooldown_seconds)
        return [self._emit(track) for track in departed if track.emitted_plate is None]

    def _forget_plates_seen_before(self, cutoff: float) -> None:
        self._last_seen_by_plate = {
            plate: seen for plate, seen in self._last_seen_by_plate.items() if seen >= cutoff
        }

    def _emit(self, track: PlateTrack) -> VehiclePass | None:
        voted = self._vote(track)
        track.emitted_plate = voted.text
        is_cooling_down = self._is_cooling_down(voted.text, track.first_seen)
        self._last_seen_by_plate[voted.text] = track.last_seen
        return None if is_cooling_down else to_vehicle_pass(track, voted)

    def _is_cooling_down(self, plate: str, first_seen: float) -> bool:
        last_seen = self._last_seen_by_plate.get(plate)
        return last_seen is not None and first_seen - last_seen <= self._policy.cooldown_seconds


def to_vehicle_pass(track: PlateTrack, voted: VotedPlate) -> VehiclePass:
    return VehiclePass(
        plate=voted.text,
        confidence=voted.confidence,
        frame_count=track.frame_count,
        first_seen=track.first_seen,
        last_seen=track.last_seen,
        snapshot=track.snapshot,
    )
