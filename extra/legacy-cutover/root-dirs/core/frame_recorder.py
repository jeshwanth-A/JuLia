"""
JuLia Frame Recorder - Generate test visualization videos

This module captures simulation frames for visualization of physics tests.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from datetime import datetime


@dataclass
class Frame:
    """A single frame of a physics simulation."""

    index: int
    time: float  # Simulation time in seconds
    objects: List[Dict[str, Any]] = field(default_factory=list)

    def add_object(
        self,
        obj_id: str,
        obj_type: str,
        position: Tuple[float, float, float],
        rotation: Tuple[float, float, float, float] = (0, 0, 0, 1),
        scale: Tuple[float, float, float] = (1, 1, 1),
        color: str = "#808080",
        **kwargs,
    ):
        """Add an object to this frame."""
        self.objects.append(
            {
                "id": obj_id,
                "type": obj_type,
                "position": list(position),
                "rotation": list(rotation),  # Quaternion (x, y, z, w)
                "scale": list(scale),
                "color": color,
                **kwargs,
            }
        )

    def to_dict(self) -> dict:
        """Serialize frame to dictionary."""
        return {
            "index": self.index,
            "time": self.time,
            "objects": self.objects,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Frame":
        """Deserialize frame from dictionary."""
        frame = cls(
            index=data.get("index", 0),
            time=data.get("time", 0.0),
        )
        frame.objects = data.get("objects", [])
        return frame


@dataclass
class Recording:
    """A sequence of frames from a simulation."""

    name: str
    fps: float = 30.0
    frames: List[Frame] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def duration(self) -> float:
        """Total duration in seconds."""
        if self.frames:
            return self.frames[-1].time - self.frames[0].time
        return 0.0

    @property
    def frame_count(self) -> int:
        """Number of frames."""
        return len(self.frames)

    def add_frame(self, frame: Frame):
        """Add a frame to the recording."""
        self.frames.append(frame)

    def get_frame(self, index: int) -> Optional[Frame]:
        """Get a frame by index."""
        if 0 <= index < len(self.frames):
            return self.frames[index]
        return None

    def get_frame_at_time(self, time: float) -> Optional[Frame]:
        """Get the frame closest to a given time."""
        if not self.frames:
            return None

        # Binary search for closest frame
        times = [f.time for f in self.frames]
        idx = np.searchsorted(times, time)

        if idx == 0:
            return self.frames[0]
        if idx >= len(self.frames):
            return self.frames[-1]

        # Return closer of the two bracketing frames
        if time - times[idx - 1] < times[idx] - time:
            return self.frames[idx - 1]
        return self.frames[idx]

    def to_dict(self) -> dict:
        """Serialize recording to dictionary."""
        return {
            "name": self.name,
            "fps": self.fps,
            "frames": [f.to_dict() for f in self.frames],
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Recording":
        """Deserialize recording from dictionary."""
        created_at = datetime.now()
        created_at_raw = data.get("created_at")
        if isinstance(created_at_raw, str) and created_at_raw.strip():
            try:
                created_at = datetime.fromisoformat(created_at_raw)
            except ValueError:
                created_at = datetime.now()

        recording = cls(
            name=data.get("name", "Unnamed"),
            fps=data.get("fps", 30.0),
            metadata=data.get("metadata", {}),
            created_at=created_at,
        )
        recording.frames = [Frame.from_dict(f) for f in data.get("frames", [])]
        return recording


class FrameRecorder:
    """
    Records simulation frames for visualization.

    Used during physics test execution to capture the state
    of objects at each timestep for later playback.
    """

    def __init__(self, fps: float = 30.0):
        self.fps = fps
        self._recording: Optional[Recording] = None
        self._recordings: Dict[str, Recording] = {}

    def start_recording(self, name: str, metadata: Dict[str, Any] = None):
        """Start a new recording."""
        self._recording = Recording(
            name=name,
            fps=self.fps,
            metadata=metadata or {},
        )

    def record_frame(
        self,
        time: float,
        objects: List[Dict[str, Any]],
    ):
        """
        Record a frame.

        Args:
            time: Simulation time in seconds
            objects: List of object states with position, rotation, etc.
        """
        if self._recording is None:
            raise RuntimeError("No active recording. Call start_recording first.")

        frame = Frame(
            index=len(self._recording.frames),
            time=time,
        )
        frame.objects = objects
        self._recording.add_frame(frame)

    def stop_recording(self) -> Optional[Recording]:
        """Stop recording and return the recording."""
        if self._recording is None:
            return None

        recording = self._recording
        self._recordings[recording.name] = recording
        self._recording = None
        return recording

    def get_recording(self, name: str) -> Optional[Recording]:
        """Get a recording by name."""
        return self._recordings.get(name)

    def get_all_recordings(self) -> List[Recording]:
        """Get all recordings."""
        return list(self._recordings.values())

    def export_recording(self, name: str, filepath: str):
        """Export a recording to JSON file."""
        import json

        recording = self.get_recording(name)
        if recording is None:
            raise ValueError(f"Recording not found: {name}")

        with open(filepath, "w") as f:
            json.dump(recording.to_dict(), f, indent=2)

    def import_recording(self, filepath: str) -> Recording:
        """Import a recording from JSON file."""
        import json

        with open(filepath, "r") as f:
            data = json.load(f)

        recording = Recording.from_dict(data)
        self._recordings[recording.name] = recording
        return recording
