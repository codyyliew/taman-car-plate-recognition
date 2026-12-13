import random
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from backend.plate_reader import BoundingBox, Frame, PlateRead
from backend.plates.matching import LOOK_ALIKE_GROUPS
from backend.plates.vehicle_pass import FrameReads, PlatePassVoter, VehiclePass, VotingPolicy

FRAME_INTERVAL = 0.2
LANE_BOX = BoundingBox(x1=200, y1=300, x2=300, y2=340)
POLICY = VotingPolicy(
    min_frames=3,
    emit_confidence=0.9,
    min_box_overlap=0.3,
    leave_after_seconds=1.0,
    cooldown_seconds=10.0,
)


def blank_frame(shade: int = 0) -> Frame:
    return np.full((480, 640, 3), shade, dtype=np.uint8)


def plate_read(text: str, confidence: float = 0.95, box: BoundingBox = LANE_BOX) -> PlateRead:
    return PlateRead(text=text, confidence=confidence, bounding_box=box)


@dataclass
class Clip:
    frames: list[FrameReads]
    next_at: float = 0.0

    def show(self, *reads: PlateRead, shade: int = 0) -> "Clip":
        self.frames.append(FrameReads(self.next_at, blank_frame(shade), list(reads)))
        self.next_at += FRAME_INTERVAL
        return self

    def show_each(self, reads: Iterable[PlateRead]) -> "Clip":
        for read in reads:
            self.show(read)
        return self

    def empty_for(self, seconds: float) -> "Clip":
        for _ in range(round(seconds / FRAME_INTERVAL)):
            self.show()
        return self


def new_clip() -> Clip:
    return Clip(frames=[])


def play(clip: Clip, policy: VotingPolicy = POLICY) -> list[VehiclePass]:
    voter = PlatePassVoter(policy)
    passes = [vehicle_pass for frame in clip.frames for vehicle_pass in voter.observe(frame)]
    return passes + voter.flush()


def test_recorded_clip_gives_one_event_per_vehicle_pass():
    clip = (
        new_clip()
        .show_each([plate_read("WXY 1234")] * 8)
        .empty_for(2)
        .show_each([plate_read("JQB 1", 0.95), plate_read("JQB 1", 0.5)] * 4)
        .empty_for(0.4)
        .show_each([plate_read("JQB 1")] * 6)
        .empty_for(3)
        .show_each([plate_read("V 1234 A", 0.6)] * 5)
        .empty_for(2)
    )

    assert [vehicle_pass.plate for vehicle_pass in play(clip)] == ["WXY1234", "JQB1", "V1234A"]


def test_a_confident_plate_is_emitted_while_the_car_is_still_at_the_gate():
    voter = PlatePassVoter(POLICY)
    frames = new_clip().show_each([plate_read("WXY1234")] * 6).frames

    emitted_per_frame = [voter.observe(frame) for frame in frames]

    assert [len(passes) for passes in emitted_per_frame] == [0, 0, 1, 0, 0, 0]
    assert emitted_per_frame[2][0].frame_count == 3
    assert voter.flush() == []


def test_a_plate_never_confident_is_emitted_once_when_the_car_leaves():
    passes = play(new_clip().show_each([plate_read("WXY1234", 0.5)] * 4).empty_for(2))

    assert len(passes) == 1
    assert passes[0].plate == "WXY1234"
    assert passes[0].confidence == 0.5
    assert passes[0].first_seen == 0.0
    assert passes[0].last_seen == 3 * FRAME_INTERVAL


def test_a_waiting_car_hidden_longer_than_the_leave_gap_does_not_retrigger():
    clip = new_clip().show_each([plate_read("WXY1234")] * 4).empty_for(3)
    clip.show_each([plate_read("WXY1234")] * 4)

    assert len(play(clip)) == 1


def test_the_same_plate_after_the_cooldown_is_a_new_pass():
    clip = new_clip().show_each([plate_read("WXY1234")] * 4).empty_for(12)
    clip.show_each([plate_read("WXY1234")] * 4)

    assert len(play(clip)) == 2


def test_two_plates_in_one_frame_are_separate_passes():
    other_lane = BoundingBox(x1=450, y1=300, x2=550, y2=340)
    clip = new_clip()
    for _ in range(4):
        clip.show(plate_read("WXY1234"), plate_read("JKL88", box=other_lane))

    assert sorted(vehicle_pass.plate for vehicle_pass in play(clip)) == ["JKL88", "WXY1234"]


def test_unreadable_text_is_ignored():
    passes = play(new_clip().show(plate_read("WXY+1234")).show_each([plate_read("WXY1234")] * 3))

    assert [vehicle_pass.plate for vehicle_pass in passes] == ["WXY1234"]
    assert passes[0].frame_count == 3


def test_snapshot_keeps_the_largest_plate_crop_and_its_full_frame():
    small = BoundingBox(x1=200, y1=300, x2=260, y2=320)
    large = BoundingBox(x1=190, y1=290, x2=310, y2=350)
    clip = new_clip().show(plate_read("WXY1234", 0.5, small), shade=10)
    clip.show(plate_read("WXY1234", 0.5, large), shade=20)
    clip.show(plate_read("WXY1234", 0.5, LANE_BOX), shade=30)

    snapshot = play(clip)[0].snapshot

    assert snapshot.bounding_box == large
    assert snapshot.plate_crop.shape == (60, 120, 3)
    assert snapshot.frame.shape == (480, 640, 3)
    assert int(snapshot.frame[0, 0, 0]) == 20


def test_snapshot_crop_is_clipped_to_the_frame():
    beyond_edge = BoundingBox(x1=600, y1=460, x2=700, y2=500)

    snapshot = play(new_clip().show(plate_read("WXY1234", 0.5, beyond_edge)))[0].snapshot

    assert snapshot.bounding_box == BoundingBox(x1=600, y1=460, x2=640, y2=480)
    assert snapshot.plate_crop.shape == (20, 40, 3)


def test_snapshot_does_not_change_when_the_camera_reuses_its_buffer():
    shared_buffer = blank_frame(10)
    voter = PlatePassVoter(POLICY)
    voter.observe(FrameReads(0.0, shared_buffer, [plate_read("WXY1234", 0.5)]))
    shared_buffer[:] = 99

    assert int(voter.flush()[0].snapshot.frame[0, 0, 0]) == 10


LOOK_ALIKE_OF = {
    member: group.replace(member, "") for group in LOOK_ALIKE_GROUPS for member in group
}
EVAL_PLATES = [
    f"{prefix}{number}"
    for prefix in ("WXY", "JQB", "BSD", "QAA")
    for number in (
        "1234",
        "5081",
        "6602",
        "8315",
        "2019",
    )
]
FRAMES_PER_PASS = 7
MISREAD_RATE = 0.25


def misread(plate: str, rng: random.Random) -> PlateRead:
    characters = [
        rng.choice(LOOK_ALIKE_OF[char])
        if char in LOOK_ALIKE_OF and rng.random() < MISREAD_RATE
        else char
        for char in plate
    ]
    text = "".join(characters)
    return plate_read(text, 0.95 if text == plate else 0.7)


def build_eval_set(seed: int) -> list[tuple[str, list[PlateRead]]]:
    rng = random.Random(seed)
    return [(plate, [misread(plate, rng) for _ in range(FRAMES_PER_PASS)]) for plate in EVAL_PLATES]


def single_frame_accuracy(eval_set: list[tuple[str, list[PlateRead]]]) -> float:
    reads = [(plate, read.text) for plate, frames in eval_set for read in frames]
    return sum(plate == text for plate, text in reads) / len(reads)


def voted_accuracy(eval_set: list[tuple[str, list[PlateRead]]]) -> float:
    correct = 0
    for plate, frames in eval_set:
        passes = play(new_clip().show_each(frames).empty_for(2))
        correct += [vehicle_pass.plate for vehicle_pass in passes] == [plate]
    return correct / len(eval_set)


def test_voted_reads_are_more_accurate_than_single_frames_on_the_eval_set():
    for seed in range(5):
        eval_set = build_eval_set(seed)

        assert voted_accuracy(eval_set) > single_frame_accuracy(eval_set) + 0.3
