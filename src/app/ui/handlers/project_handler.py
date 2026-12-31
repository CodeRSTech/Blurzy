"""
Module for project handler; translates user actions into application calls and UI feedback.

See Also:
    - [`ProjectService`][app.application.services.project_service.ProjectService] — loads and saves project state
    - [`ProjectStore`][app.infrastructure.project.project_store.ProjectStore] — persists project documents

Layer: Presentation.
Context: Translates user actions into application calls and ui feedback at this architectural boundary.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, final, override

from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QFileDialog, QMessageBox

from app.shared.app_preferences import AppPreferencesStore
from app.shared.logging_cfg import get_logger

if TYPE_CHECKING:
    from app.ui.uicontroller import UIController


logger = get_logger("UI->ProjectHandler")


@final
class ProjectHandler(QObject):
    """
    Coordinate project transitions, unsaved-change prompts and local history.

    Args:
        controller: Controller supplying project operations, the project window, and session-list refresh callbacks.
    """
    def __init__(self, controller: UIController) -> None:
        super().__init__()
        self.setParent(controller)
        self._controller = controller
        self._window = controller.window
        self._app = controller.app
        self._preferences_store = AppPreferencesStore()
        self._connect_signals()
        self._window.set_current_project_path(self._app.current_project_path)
        self._window.set_recent_projects(self._preferences_store.recent_projects())

    @override
    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"

    def _connect_signals(self) -> None:
        self._window.new_project_action.triggered.connect(self.on_new_project)
        self._window.open_project_action.triggered.connect(self.on_open_project)
        self._window.open_project_requested.connect(self.open_project)
        self._window.locate_video_action.triggered.connect(self.on_locate_video)
        self._window.clear_recent_projects_requested.connect(self._clear_recent_projects)
        self._window.save_project_action.triggered.connect(self.on_save_project)
        self._window.save_project_as_action.triggered.connect(self.on_save_project_as)

    def _project_dialog_directory(self) -> str:
        if self._app.current_project_path:
            return os.path.dirname(self._app.current_project_path)
        return self._preferences_store.load().last_project_directory

    @Slot()
    def _clear_recent_projects(self) -> None:
        self._preferences_store.clear_recent_projects()
        self._window.set_recent_projects([])

    def _show_project(self, path: str, status: str) -> None:
        self._window.set_current_project_path(path)
        self._window.set_missing_video_count(len(self._app.missing_project_videos))
        self._window.set_status_text(status)
        if path:
            self._preferences_store.remember_project(path)
            self._window.set_recent_projects(self._preferences_store.recent_projects())

    def _can_change_sessions(self) -> bool:
        if self._controller.export_handler.is_exporting or self._controller.model_handler.is_loading or any(
            session.has_running_detection_worker or session.has_running_tracking_worker
            for session in self._app.sm.all_sessions
        ):
            self._window.show_warning(
                "Project in Use", "Wait for processing to finish before changing projects or locating a video."
            )
            return False
        return True

    def confirm_save_changes(self) -> bool:
        """Allow a destructive action only after saving, explicitly discarding, or finding no edits.

        Returns:
            `False` on Cancel, a dismissed Save As dialog or a failed save.
        """
        if not self._app.has_unsaved_changes:
            return True
        choice = self._window.confirm_save_changes()
        if choice == QMessageBox.StandardButton.Save:
            if not self.on_save_project():
                return False
            if self._app.has_unsaved_changes:
                self._window.show_warning("Project Changed", "More changes arrived during the save. Please save again.")
                return False
            return True
        return choice == QMessageBox.StandardButton.Discard

    def _show_partial_load_warning(self, skipped_session_paths: list[str]) -> None:
        formatted_paths = "\n".join(f"- {path}" for path in skipped_session_paths)
        self._window.show_warning(
            "Project Partially Loaded",
            "These videos could not be opened. Their saved data is kept in the project.\n"
            "Use File > Locate Missing Video to reconnect the original footage:\n\n"
            f"{formatted_paths}",
        )

    @Slot()
    def on_locate_video(self) -> None:
        """Reconnect a saved session to a user-selected video without reloading the project."""
        paths = self._app.missing_project_videos
        if not paths or not self._can_change_sessions():
            return
        original, replacement = self._window.choose_missing_video(paths, self._project_dialog_directory())
        if not replacement:
            return
        try:
            self._controller.playback_handler.stop_playback()
            self._app.relink_project_video(original, replacement)
        except Exception as exc:
            self._window.show_error("Locate Video Failed", str(exc))
            logger.opt(exception=exc).error("Failed to relink '{}' to '{}'", original, replacement)
            return
        self._window.set_missing_video_count(len(self._app.missing_project_videos))
        self._window.reset_session_view()
        self._controller.session_handler.prepare_active_session_initial_frame_render()
        self._controller.session_handler.refresh_session_views()
        self._window.set_project_modified(True)
        self._window.set_status_text(f"Reconnected {os.path.basename(replacement)}. Save to keep this location.")

    @Slot()
    def on_new_project(self) -> None:
        """
        Clear the current project and its sessions, then reset project-related UI state.
        """
        if not self._can_change_sessions() or not self.confirm_save_changes():
            return
        logger.debug("Starting a new project")
        self._controller.playback_handler.stop_playback()
        self._app.clear_project()
        self._window.reset_project_view()
        self._controller.session_handler.refresh_session_views()
        self._show_project("", "Started a new project.")

    @Slot()
    def on_open_project(self) -> None:
        """
        Prompt for a project file, restore it, and refresh the session and project UI.
        """
        start_dir = self._project_dialog_directory()
        path, _ = QFileDialog.getOpenFileName(
            self._window,
            "Open Project",
            start_dir,
            "Blurzy Project Files (*.blurzy);;JSON Files (*.json)",
        )
        if path:
            self.open_project(path)

    @Slot(str)
    def open_project(self, path: str) -> None:
        """Open a project chosen from the file dialog, history or a drop.

        Args:
            path: Local project path. Only successful loads enter history.
        """
        if not self._can_change_sessions() or not self.confirm_save_changes():
            return

        try:
            self._controller.playback_handler.stop_playback()
            report = self._app.load_project(path)
            self._window.reset_project_view()
            self._controller.session_handler.prepare_active_session_initial_frame_render()
            self._controller.session_handler.refresh_session_views()
            self._show_project(path, f"Project loaded: {os.path.basename(path)}")
            if report.skipped_session_paths:
                self._show_partial_load_warning(report.skipped_session_paths)
        except Exception as exc:
            self._window.show_error("Open Project Failed", str(exc))
            logger.opt(exception=exc).error("Failed to open project '{}'", path)

    @Slot()
    def on_save_project(self) -> bool:
        """
        Save to the current path, or use Save As. Return whether the save succeeded.
        """
        path = self._app.current_project_path
        if not path:
            return self.on_save_project_as()
        return self._save(path)

    @Slot()
    def on_save_project_as(self) -> bool:
        """
        Prompt for a `.blurzy` destination. Return `False` on cancellation or failure.
        """
        start_dir = self._project_dialog_directory()
        name = os.path.splitext(os.path.basename(self._app.current_project_path))[0] or "project"
        path, _ = QFileDialog.getSaveFileName(
            self._window,
            "Save Project As",
            os.path.join(start_dir, f"{name}.blurzy"),
            "Blurzy Project Files (*.blurzy)",
        )
        if not path:
            return False
        if not path.lower().endswith(".blurzy"):
            path += ".blurzy"
            if os.path.exists(path) and QMessageBox.question(
                self._window, "Replace Project?", f'"{os.path.basename(path)}" already exists. Replace it?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return False
        return self._save(path)

    def _save(self, path: str) -> bool:
        try:
            self._app.save_project(path)
            self._show_project(path, f"Project saved: {os.path.basename(path)}")
            return True
        except Exception as exc:
            self._window.show_error("Save Project Failed", str(exc))
            logger.opt(exception=exc).error("Failed to save project '{}'", path)
            return False
