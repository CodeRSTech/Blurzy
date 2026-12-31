from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore
from PySide6.QtWidgets import QMessageBox

from app.shared.app_preferences import AppPreferences


class _QObjectStub:
    def __init__(self, *args, **kwargs):
        pass

    def setParent(self, parent) -> None:
        self.parent = parent


_MODULE_PATH = Path(__file__).resolve().parents[3] / "src" / "app" / "ui" / "handlers" / "project_handler.py"
_spec = importlib.util.spec_from_file_location("project_handler_under_test", _MODULE_PATH)
assert _spec is not None and _spec.loader is not None
project_handler_module = importlib.util.module_from_spec(_spec)
with patch.object(QtCore, "QObject", _QObjectStub):
    _spec.loader.exec_module(project_handler_module)
ProjectHandler = project_handler_module.ProjectHandler


class _Signal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback


class _Action:
    def __init__(self) -> None:
        self.triggered = _Signal()


class _Window:
    def __init__(self) -> None:
        self.new_project_action = _Action()
        self.open_project_action = _Action()
        self.save_project_action = _Action()
        self.save_project_as_action = _Action()
        self.open_project_requested = _Signal()
        self.clear_recent_projects_requested = _Signal()
        self.locate_video_action = _Action()
        self.reset_project_view = MagicMock()
        self.confirm_save_changes = MagicMock()
        self.set_recent_projects = MagicMock()
        self.set_missing_video_count = MagicMock()
        self.current_project_path = None
        self.status_text = None
        self.errors = []
        self.warnings = []

    def set_current_project_path(self, path: str) -> None:
        self.current_project_path = path

    def set_status_text(self, text: str) -> None:
        self.status_text = text

    def show_error(self, title: str, msg: str) -> None:
        self.errors.append((title, msg))

    def show_warning(self, title: str, msg: str) -> None:
        self.warnings.append((title, msg))


@pytest.fixture
def controller(monkeypatch):
    controller = MagicMock(window=_Window())
    controller.app.current_project_path = ""
    controller.app.has_unsaved_changes = False
    controller.app.missing_project_videos = []
    controller.app.sm.all_sessions = []
    controller.export_handler.is_exporting = False
    controller.model_handler.is_loading = False
    store = MagicMock()
    store.load.return_value = AppPreferences()
    store.recent_projects.return_value = []
    monkeypatch.setattr(project_handler_module, "AppPreferencesStore", lambda: store)
    return controller


class TestProjectHandler:
    def test_save_project_as_appends_extension_and_updates_project_display(self, controller, monkeypatch, tmp_path):
        window, app = controller.window, controller.app
        monkeypatch.setattr(
            project_handler_module.QFileDialog,
            "getSaveFileName",
            staticmethod(lambda *args, **kwargs: (str(tmp_path / "demo"), "")),
        )

        handler = ProjectHandler(controller)
        handler.on_save_project_as()

        expected_path = str(tmp_path / "demo.blurzy")
        app.save_project.assert_called_once_with(expected_path)
        assert window.current_project_path == expected_path
        assert window.status_text == "Project saved: demo.blurzy"
        handler._preferences_store.remember_project.assert_called_once_with(expected_path)
        controller.session_handler.refresh_session_views.assert_not_called()

    def test_new_project_clears_project_display(self, controller) -> None:
        window, app = controller.window, controller.app
        app.current_project_path = "/tmp/existing.blurzy"
        app.has_unsaved_changes = True
        window.confirm_save_changes.return_value = QMessageBox.StandardButton.Discard

        handler = ProjectHandler(controller)
        handler.on_new_project()

        app.clear_project.assert_called_once_with()
        window.reset_project_view.assert_called_once_with()
        assert window.current_project_path == ""
        assert window.status_text == "Started a new project."

    def test_open_project_warns_when_some_videos_are_missing(self, controller, monkeypatch, tmp_path):
        window, app = controller.window, controller.app
        app.missing_project_videos = ["/missing/video.mp4"]
        app.load_project.return_value = SimpleNamespace(
            restored_sessions=1,
            skipped_session_paths=["/missing/video.mp4"],
        )
        monkeypatch.setattr(
            project_handler_module.QFileDialog,
            "getOpenFileName",
            staticmethod(lambda *args, **kwargs: (str(tmp_path / "demo.blurzy"), "")),
        )

        handler = ProjectHandler(controller)
        handler.on_open_project()

        app.load_project.assert_called_once_with(str(tmp_path / "demo.blurzy"))
        controller.session_handler.prepare_active_session_initial_frame_render.assert_called_once_with()
        assert window.current_project_path == str(tmp_path / "demo.blurzy")
        assert window.status_text == "Project loaded: demo.blurzy"
        window.set_missing_video_count.assert_called_once_with(1)
        assert window.warnings[0][0] == "Project Partially Loaded"
        assert "Locate Missing Video" in window.warnings[0][1]
        assert "/missing/video.mp4" in window.warnings[0][1]

    @pytest.mark.parametrize("decision", ["cancel", "cancel-save-as", "failed", "late-write", "saved"])
    def test_open_request_waits_for_unsaved_changes_decision(self, controller, monkeypatch, decision):
        window, app = controller.window, controller.app
        app.current_project_path = "" if decision == "cancel-save-as" else "work.blurzy"
        app.has_unsaved_changes = True
        app.load_project.return_value = SimpleNamespace(skipped_session_paths=[])
        buttons = QMessageBox.StandardButton
        window.confirm_save_changes.return_value = buttons.Cancel if decision == "cancel" else buttons.Save
        monkeypatch.setattr(project_handler_module.QFileDialog, "getSaveFileName", lambda *args: ("", ""))
        if decision == "failed":
            app.save_project.side_effect = OSError("disk full")
        elif decision == "saved":
            app.save_project.side_effect = lambda path: setattr(app, "has_unsaved_changes", False)

        ProjectHandler(controller)
        window.open_project_requested.callback("next.blurzy")
        if decision == "saved":
            app.save_project.assert_called_once_with("work.blurzy")
            app.load_project.assert_called_once_with("next.blurzy")
        else:
            app.load_project.assert_not_called()
            window.reset_project_view.assert_not_called()
        if decision == "failed":
            assert window.errors == [("Save Project Failed", "disk full")]
        if decision == "late-write":
            assert window.warnings[0][0] == "Project Changed"

    def test_busy_project_cannot_be_replaced(self, controller):
        controller.export_handler.is_exporting = True
        handler = ProjectHandler(controller)
        handler.on_new_project()
        controller.app.clear_project.assert_not_called()
        assert controller.window.warnings[0][0] == "Project in Use"

    def test_failed_open_does_not_replace_view_or_update_history(self, controller):
        controller.app.load_project.side_effect = OSError("missing file")
        handler = ProjectHandler(controller)
        handler.open_project("lost.blurzy")
        handler._preferences_store.remember_project.assert_not_called()
        controller.window.reset_project_view.assert_not_called()
        assert controller.window.errors == [("Open Project Failed", "missing file")]
