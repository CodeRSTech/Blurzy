from __future__ import annotations

from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

_SRC_ROOT = str(Path(__file__).resolve().parents[3] / "src" / "app")


def _package(name: str, path: str) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__path__ = [path]
    return module


sys.modules.setdefault("app", _package("app", _SRC_ROOT))
sys.modules.setdefault("app.application", _package("app.application", f"{_SRC_ROOT}/application"))
sys.modules.setdefault(
    "app.application.services",
    _package("app.application.services", f"{_SRC_ROOT}/application/services"),
)
sys.modules.setdefault("app.infrastructure", _package("app.infrastructure", f"{_SRC_ROOT}/infrastructure"))
sys.modules.setdefault(
    "app.infrastructure.session",
    _package("app.infrastructure.session", f"{_SRC_ROOT}/infrastructure/session"),
)

class _QObjectStub:
    def __init__(self, *args, **kwargs):
        pass


_qtcore_module = sys.modules.get("PySide6.QtCore")
if isinstance(_qtcore_module, MagicMock):
    _qtcore_module.QObject = _QObjectStub

for _module_name in (
    "app.infrastructure.session.session_data_store",
    "app.infrastructure.session.session",
    "app.application.services.project_service",
):
    _module = sys.modules.get(_module_name)
    if _module is not None:
        importlib.reload(_module)

from app.application.services.project_service import ProjectService  # noqa: E402
from app.domain import VideoDataLayer  # noqa: E402
from app.domain.export import ProcessingSettings  # noqa: E402
from app.domain.session import SessionId  # noqa: E402
from app.infrastructure.session.session_data_store import SessionDataStore  # noqa: E402


@dataclass
class _FakeSession:
    s_id: SessionId
    state: object
    data: SessionDataStore

    def close(self) -> None:
        pass


class _FakeSessionManager:
    def __init__(self, sessions: list[_FakeSession] | None = None) -> None:
        self._sessions = {session.s_id: session for session in sessions or []}

    @property
    def all_sessions(self):
        return list(self._sessions.values())

    def close_all(self) -> None:
        self._sessions.clear()

    def add(self, session: _FakeSession) -> None:
        self._sessions[session.s_id] = session

    def discard_session(self, s_id: SessionId) -> None:
        session = self._sessions.pop(s_id, None)
        if session is not None:
            session.close()


class _FakeApp:
    def __init__(self, sessions: list[_FakeSession] | None = None) -> None:
        self.sm = _FakeSessionManager(sessions)
        self._active_session_id = sessions[0].s_id if sessions else None

    @property
    def active_session_id(self):
        return self._active_session_id

    @active_session_id.setter
    def active_session_id(self, value):
        self._active_session_id = value

    def open_video_from_path(self, path: str) -> bool:
        data = SessionDataStore(s_id=SessionId(path))
        state = SimpleNamespace(
            playback=SimpleNamespace(current_frame_index=0),
            metadata=SimpleNamespace(frame_count=10),
            next_annotation_id=1,
            settings=ProcessingSettings(),
        )
        self.sm.add(_FakeSession(SessionId(path), state, data))
        return True

    def get_session_by_id(self, s_id: SessionId) -> _FakeSession:
        return self.sm._sessions[s_id]

    def initialize_active_session(self) -> None:
        sessions = self.sm.all_sessions
        self._active_session_id = sessions[0].s_id if sessions else None


def _make_session(path: str) -> _FakeSession:
    data = SessionDataStore(s_id=SessionId(path))
    data.add_box_to_layer_at_frame_index(
        VideoDataLayer.B,
        7,
        SimpleNamespace(
            id="ann-1",
            source=SimpleNamespace(value="Manual"),
            label="person",
            bbox_xyxy=(1, 2, 3, 4),
            color_hex="#00ff00",
            confidence=None,
            key="box-1",
        ),
    )
    state = SimpleNamespace(
        playback=SimpleNamespace(current_frame_index=7),
        next_annotation_id=3,
        settings=ProcessingSettings(),
    )
    return _FakeSession(SessionId(path), state, data)


class TestProjectService:
    def test_layer_exchange_preserves_empty_detection_results_and_rejects_project_json(self, tmp_path):
        from app.application.services.helpers.import_mode import ImportMode
        from app.application.services.helpers.layer_io import (
            apply_import_to_layer,
            deserialize_layer_from_json,
            serialize_layer_to_json,
        )

        session = _make_session("video.mp4")
        boxes = session.data.get_boxes_for_layer_at_frame_index_as_list(VideoDataLayer.B, 7)
        path = str(tmp_path / "detections.json")
        assert serialize_layer_to_json("a", {0: boxes, 1: [], 2: []}, path) == 1
        incoming = deserialize_layer_from_json(path)
        assert apply_import_to_layer(session.data, VideoDataLayer.A, incoming, ImportMode.OVERWRITE) == 1
        assert session.data.to_project_payload()["a"]["1"] == []
        assert session.data.to_project_payload()["a"]["2"] == []
        ProjectService(_FakeApp([session])).save_project(path)
        with pytest.raises(ValueError, match="Open Project"):
            deserialize_layer_from_json(path)

    def test_dirty_state_tracks_inactive_edits_not_navigation_and_survives_failed_save(self, tmp_path, monkeypatch):
        app = _FakeApp()
        service = ProjectService(app)
        assert not service.has_unsaved_changes
        first = _make_session("one.mp4")
        second = _make_session("two.mp4")
        app.sm.add(first)
        app.sm.add(second)
        app.active_session_id = first.s_id
        assert service.has_unsaved_changes
        path = str(tmp_path / "saved.blurzy")
        service.save_project(path)
        first.state.playback.current_frame_index += 1
        service.update_directories(last_import_directory="somewhere")
        app.active_session_id = second.s_id
        assert not service.has_unsaved_changes
        first.state.settings.blur_enabled = not first.state.settings.blur_enabled
        assert service.has_unsaved_changes
        service.save_project(path)
        assert not service.has_unsaved_changes
        first.data.delete_boxes_from_layer_by_id_at_frame_index(VideoDataLayer.B, ["box-1"], 7)
        assert service.has_unsaved_changes
        monkeypatch.setattr(service._store, "save", MagicMock(side_effect=OSError("disk full")))
        with pytest.raises(OSError, match="disk full"):
            service.save_project("different.blurzy")
        assert service.has_unsaved_changes
        assert service.current_project_path == path
        service.clear_project()
        assert not service.has_unsaved_changes

    def test_layer_write_during_save_does_not_mark_late_changes_saved(self, tmp_path, monkeypatch):
        session = _make_session("video.mp4")
        service = ProjectService(_FakeApp([session]))
        save = service._store.save

        def concurrent_save(path, document):
            session.data.clear_layer_by_name(VideoDataLayer.B)
            save(path, document)

        monkeypatch.setattr(service._store, "save", concurrent_save)
        service.save_project(str(tmp_path / "project.blurzy"))
        assert service.has_unsaved_changes

    def test_relink_validates_candidate_without_losing_offline_data_or_other_sessions(self, tmp_path):
        missing = str(tmp_path / "moved.mp4")
        other = tmp_path / "other.mp4"
        other.touch()
        replacement = tmp_path / "replacement.mp4"
        replacement.touch()
        offline = _make_session(missing)
        offline.state.settings.blur_enabled = True
        offline.data.overwrite_layer_at_index_with_boxes(VideoDataLayer.D, 9, [])
        app = _FakeApp([offline, _make_session(str(other))])
        service = ProjectService(app)
        path = str(tmp_path / "demo.blurzy")
        service.save_project(path)
        service.load_project(path)
        assert not service.has_unsaved_changes
        with pytest.raises(ValueError, match="another session"):
            service.relink_project_video(missing, str(other))
        assert len(app.sm.all_sessions) == 1
        assert service.missing_project_videos == [missing]
        saved = service.save_project(path)
        retained = next(item for item in saved.sessions if item.video_path == missing)
        assert retained.layers["b"]["7"][0]["key"] == "box-1"

        service.relink_project_video(missing, str(replacement))
        assert not service.missing_project_videos
        assert service.has_unsaved_changes
        service.save_project(path)
        report = service.load_project(path)
        assert report.restored_sessions == 2
        assert not service.has_unsaved_changes
        assert app.active_session_id.path == str(replacement)
        live = app.get_session_by_id(app.active_session_id)
        assert live.state.settings.blur_enabled
        assert live.state.playback.current_frame_index == 7
        assert live.data.has_frame_for_layer_at_frame_index(VideoDataLayer.D, 9)
        assert live.data.get_boxes_for_layer_at_frame_index_as_list(VideoDataLayer.B, 7)[0].key == "box-1"

    def test_failed_relink_keeps_saved_entry_until_new_project(self, tmp_path):
        missing = str(tmp_path / "missing.mp4")
        session = _make_session(missing)
        session.data.overwrite_layer_at_index_with_boxes(VideoDataLayer.A, 10, [])
        app = _FakeApp([session])
        service = ProjectService(app)
        path = str(tmp_path / "demo.blurzy")
        service.save_project(path)
        service.load_project(path)
        with pytest.raises(ValueError, match="shorter"):
            service.relink_project_video(missing, "too-short.mp4")
        assert not app.sm.all_sessions
        assert not service.has_unsaved_changes
        assert service.missing_project_videos == [missing]
        original = Path(path).read_bytes()
        app.open_video_from_path(missing)
        with pytest.raises(ValueError, match="unrecovered video"):
            service.save_project(path)
        assert Path(path).read_bytes() == original
        service.clear_project()
        assert not service.save_project(str(tmp_path / "new.blurzy")).sessions

    def test_save_and_load_round_trip(self, tmp_path) -> None:
        video_path = tmp_path / "video.mp4"
        video_path.write_text("stub", encoding="utf-8")
        session = _make_session(str(video_path))
        app = _FakeApp([session])
        service = ProjectService(app)
        service.update_directories(
            last_import_directory="/imports",
            last_export_directory="/exports",
            export_prefix="pre_",
            export_suffix="_done",
        )
        project_path = tmp_path / "demo.blurzy"

        service.save_project(str(project_path))

        restored_app = _FakeApp()
        restored = ProjectService(restored_app)
        report = restored.load_project(str(project_path))

        restored_session = restored_app.get_session_by_id(SessionId(str(video_path)))
        assert report.restored_sessions == 1
        assert report.skipped_session_paths == []
        assert restored.current_project_path == str(project_path)
        assert restored.directories.last_export_directory == "/exports"
        assert restored_session.state.playback.current_frame_index == 7
        assert restored_session.state.next_annotation_id == 3
        boxes = restored_session.data.get_boxes_for_layer_at_frame_index_as_list(VideoDataLayer.B, 7)
        assert len(boxes) == 1
        assert boxes[0].key == "box-1"

    def test_load_skips_missing_video_assets_and_restores_available_sessions(self, tmp_path) -> None:
        app = _FakeApp()
        service = ProjectService(app)
        existing_video_path = tmp_path / "video.mp4"
        existing_video_path.write_text("stub", encoding="utf-8")
        project_path = tmp_path / "partial.blurzy"
        project_path.write_text(
            json.dumps(
                {
                    "format_version": "1.0",
                    "active_session_path": "/nope/video.mp4",
                    "directories": {},
                    "sessions": [
                        {
                            "video_path": "/nope/video.mp4",
                            "current_frame_index": 0,
                            "next_annotation_id": 1,
                            "settings": {},
                            "layers": {},
                        },
                        {
                            "video_path": str(existing_video_path),
                            "current_frame_index": 0,
                            "next_annotation_id": 1,
                            "settings": {},
                            "layers": {},
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )

        report = service.load_project(str(project_path))

        assert report.restored_sessions == 1
        assert report.skipped_session_paths == ["/nope/video.mp4"]
        assert app.active_session_id == SessionId(str(existing_video_path))

    def test_load_ignores_unknown_saved_setting_keys(self, tmp_path) -> None:
        app = _FakeApp()
        service = ProjectService(app)
        video_path = tmp_path / "video.mp4"
        video_path.write_text("stub", encoding="utf-8")
        project_path = tmp_path / "future.blurzy"
        project_path.write_text(
            json.dumps(
                {
                    "format_version": "1.0",
                    "active_session_path": "",
                    "directories": {},
                    "sessions": [
                        {
                            "video_path": str(video_path),
                            "current_frame_index": 0,
                            "next_annotation_id": 1,
                            "settings": {
                                "detection_model_name": "demo",
                                "future_toggle": True,
                            },
                            "layers": {},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        report = service.load_project(str(project_path))

        restored_session = app.get_session_by_id(SessionId(str(video_path)))
        assert report.restored_sessions == 1
        assert report.skipped_session_paths == []
        assert restored_session.state.settings.detection_model_name == "demo"

    def test_load_discards_session_when_restore_fails(self, tmp_path, monkeypatch) -> None:
        app = _FakeApp()
        service = ProjectService(app)
        video_path = tmp_path / "video.mp4"
        video_path.write_text("stub", encoding="utf-8")
        project_path = tmp_path / "broken.blurzy"
        project_path.write_text(
            json.dumps(
                {
                    "format_version": "1.0",
                    "active_session_path": "",
                    "directories": {},
                    "sessions": [
                        {
                            "video_path": str(video_path),
                            "current_frame_index": 0,
                            "next_annotation_id": 1,
                            "settings": {},
                            "layers": {"b": {"0": [{"bad": True}]}},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(
            SessionDataStore,
            "load_project_payload",
            lambda self, payload: (_ for _ in ()).throw(RuntimeError("broken payload")),
        )

        report = service.load_project(str(project_path))

        assert report.restored_sessions == 0
        assert report.skipped_session_paths == [str(video_path)]
        assert list(app.sm.all_sessions) == []
