import logging
import queue

from backend.events.outbox import SqliteEventOutbox, queue_decision
from backend.gate_decisions import GateDecision

logger = logging.getLogger("plate-recognition.events")


class DecisionRecorder:
    def __init__(self, outbox: SqliteEventOutbox) -> None:
        self._outbox = outbox
        self._pending: queue.SimpleQueue[GateDecision] = queue.SimpleQueue()

    def record(self, decision: GateDecision) -> None:
        self._pending.put(decision)

    def write_next(self) -> None:
        decision = self._pending.get()
        try:
            queue_decision(self._outbox, decision)
        except Exception as error:
            logger.exception(
                "queueing the %s decision at gate %s failed (%s), event not queued",
                decision.action,
                decision.gate_id,
                type(error).__name__,
            )

    def write_forever(self) -> None:
        while True:
            self.write_next()
