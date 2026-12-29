from dataclasses import dataclass

STEPS = ("waiting", "preparing", "ready", "served")


class InvalidStep(Exception):
    pass


@dataclass(frozen=True)
class Work:
    stations: list[str]
    states: list[str]

    def visible(self, station: str, index: int) -> bool:
        return 0 <= index < len(self.stations) and (
            station == "handoff" or self.stations[index] == station
        )

    def advance(
        self, station: str, index: int, version: int, action: str
    ) -> tuple[str, str, list[str]]:
        if not self.visible(station, index):
            raise InvalidStep
        before = self.states[index]
        expected = {"waiting": "start", "preparing": "finish", "ready": "serve"}.get(
            before
        )
        if (
            action != expected
            or (station == "handoff") != (action == "serve")
            or version != STEPS.index(before)
        ):
            raise InvalidStep
        states = self.states.copy()
        states[index] = STEPS[version + 1]
        if all(s == "served" for s in states):
            return "served", "served", states
        if all(s in ("ready", "served") for s in states):
            return ("line_served" if action == "serve" else "ready"), "ready", states
        event = {
            "start": "line_started",
            "finish": "line_finished",
            "serve": "line_served",
        }[action]
        status = "partially_served" if "served" in states else "preparing"
        return event, status, states

    def batch(self, station: str, action: str) -> tuple[str, str, list[str]]:
        indices = [
            i
            for i in range(len(self.states))
            if self.visible(station, i)
            and self.states[i]
            not in (("served",) if station == "handoff" else ("ready", "served"))
        ]
        if not indices:
            raise InvalidStep
        first = min(STEPS.index(self.states[i]) for i in indices)
        task = self
        for i in indices:
            if STEPS.index(self.states[i]) == first:
                event, state, updated = task.advance(station, i, first, action)
                task = Work(self.stations, updated)
        return event, state, updated
