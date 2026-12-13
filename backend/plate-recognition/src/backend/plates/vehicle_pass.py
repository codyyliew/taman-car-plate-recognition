from collections.abc import Iterator
from dataclasses import dataclass, field

from backend.plate_reader import BoundingBox, Frame, PlateRead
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
    min_box_overlap: float = 0.3
    leave_after_seconds: float = 1.5
    cooldown_seconds: float = 30.0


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
    snapshot: PassSnapshot
    sightings: list[TextSighting] = field(default_factory=list)
    emitted_plate: str | None = None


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


def take_snapshot(frame: Frame, box: BoundingBox) -> PassSnapshot:
    height, width = frame.shape[:2]
    clipped = BoundingBox(
        x1=min(max(box.x1, 0), width),
        y1=min(max(box.y1, 0), height),
        x2=min(max(box.x2, 0), width),
        y2=min(max(box.y2, 0), height),
    )
    crop = frame[clipped.y1 : clipped.y2, clipped.x1 : clipped.x2].copy()
    return PassSnapshot(frame=frame.copy(), plate_crop=crop, bounding_box=clipped)


def readable_sightings(reads: list[PlateRead]) -> Iterator[tuple[PlateRead, TextSighting]]:
    for read in reads:
        try:
            text = normalise_plate(read.text)
        except InvalidPlateError:
            continue
        yield read, TextSighting(text=text, confidence=read.confidence)


class PlatePassVoter:
    def __init__(self, policy: VotingPolicy | None = None) -> None:
        self._policy = policy or VotingPolicy()
        self._tracks: list[PlateTrack] = []
        self._last_seen_by_plate: dict[str, float] = {}

    def observe(self, frame_reads: FrameReads) -> list[VehiclePass]:
        updated: list[PlateTrack] = []
        for read, sighting in readable_sightings(frame_reads.reads):
            track = self._find_track(read, sighting, updated) or self._start_track(
                frame_reads, read
            )
            self._add_sighting(track, frame_reads, read, sighting)
            updated.append(track)
        confident = [self._emit(track) for track in updated if self._is_ready(track)]
        departed = self._close_departed(frame_reads.captured_at)
        return [vehicle_pass for vehicle_pass in confident + departed if vehicle_pass]

    def flush(self) -> list[VehiclePass]:
        remaining = [self._emit(track) for track in self._tracks if track.emitted_plate is None]
        self._tracks = []
        return [vehicle_pass for vehicle_pass in remaining if vehicle_pass]

    def _find_track(
        self, read: PlateRead, sighting: TextSighting, taken: list[PlateTrack]
    ) -> PlateTrack | None:
        candidates = [track for track in self._tracks if track not in taken]
        matching = [track for track in candidates if self._is_same_vehicle(track, read, sighting)]
        if not matching:
            return None
        return max(matching, key=lambda track: box_overlap(track.last_box, read.bounding_box))

    def _is_same_vehicle(self, track: PlateTrack, read: PlateRead, sighting: TextSighting) -> bool:
        overlap = box_overlap(track.last_box, read.bounding_box)
        is_same_text = any(seen.text == sighting.text for seen in track.sightings)
        return overlap >= self._policy.min_box_overlap or is_same_text

    def _start_track(self, frame_reads: FrameReads, read: PlateRead) -> PlateTrack:
        track = PlateTrack(
            first_seen=frame_reads.captured_at,
            last_seen=frame_reads.captured_at,
            last_box=read.bounding_box,
            snapshot=take_snapshot(frame_reads.frame, read.bounding_box),
        )
        self._tracks.append(track)
        return track

    def _add_sighting(
        self, track: PlateTrack, frame_reads: FrameReads, read: PlateRead, sighting: TextSighting
    ) -> None:
        track.sightings.append(sighting)
        track.last_seen = frame_reads.captured_at
        track.last_box = read.bounding_box
        if box_area(read.bounding_box) > track.snapshot.plate_area:
            track.snapshot = take_snapshot(frame_reads.frame, read.bounding_box)
        if track.emitted_plate is not None:
            self._last_seen_by_plate[track.emitted_plate] = track.last_seen

    def _is_ready(self, track: PlateTrack) -> bool:
        if track.emitted_plate is not None or len(track.sightings) < self._policy.min_frames:
            return False
        return vote_plate(track.sightings).confidence >= self._policy.emit_confidence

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
        voted = vote_plate(track.sightings)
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
        frame_count=len(track.sightings),
        first_seen=track.first_seen,
        last_seen=track.last_seen,
        snapshot=track.snapshot,
    )
