from __future__ import annotations

import os

import pytest

from app.domain.project import ProjectDirectories, ProjectDocument, ProjectSessionDocument
from app.infrastructure.project import ProjectStore
from app.shared.exceptions import ProjectFormatException


class TestProjectStore:
    @pytest.mark.parametrize("failure", ["encoding", "replace"])
    def test_failed_save_preserves_destination_and_cleans_up(self, tmp_path, monkeypatch, failure):
        project_path = tmp_path / "demo.blurzy"
        project_path.write_bytes(b"last good contents")
        document = ProjectDocument()
        if failure == "encoding":
            document.sessions.append(ProjectSessionDocument("video.mp4", 0, 1, {"bad": object()}, {}))
        else:
            def fail_replace(source, destination):
                raise PermissionError("busy")

            monkeypatch.setattr(os, "replace", fail_replace)
        with pytest.raises(TypeError if failure == "encoding" else PermissionError):
            ProjectStore().save(str(project_path), document)
        assert project_path.read_bytes() == b"last good contents"
        assert list(tmp_path.iterdir()) == [project_path]

    def test_duplicate_session_is_rejected_before_restore(self, tmp_path):
        path = tmp_path / "duplicate.blurzy"
        path.write_text('{"format_version":"1.0","sessions":[{"video_path":"a.mp4"},{"video_path":"a.mp4"}]}')
        with pytest.raises(ProjectFormatException, match="duplicate"):
            ProjectStore().load(str(path))

    def test_save_and_load_round_trip(self, tmp_path) -> None:
        store = ProjectStore()
        project_path = tmp_path / "sample.blurzy"
        document = ProjectDocument(
            active_session_path="/videos/a.mp4",
            directories=ProjectDirectories(
                last_import_directory="/imports",
                last_export_directory="/exports",
                export_prefix="pre_",
                export_suffix="_suf",
            ),
            sessions=[
                ProjectSessionDocument(
                    video_path="/videos/a.mp4",
                    current_frame_index=12,
                    next_annotation_id=5,
                    settings={"detection_model_name": "None"},
                    layers={"b": {"12": [{"id": "1", "source": "Manual", "label": "person", "bbox_xyxy": [1, 2, 3, 4], "color_hex": "#00ff00", "confidence": None, "key": "k1"}]}},
                )
            ],
        )

        store.save(str(project_path), document)
        loaded = store.load(str(project_path))

        assert loaded.active_session_path == "/videos/a.mp4"
        assert loaded.directories.last_import_directory == "/imports"
        assert loaded.directories.export_prefix == "pre_"
        assert loaded.sessions[0].current_frame_index == 12
        assert loaded.sessions[0].layers["b"]["12"][0]["key"] == "k1"

    def test_load_rejects_unsupported_format_version(self, tmp_path) -> None:
        project_path = tmp_path / "bad.blurzy"
        project_path.write_text('{"format_version":"9.9","sessions":[]}', encoding="utf-8")

        with pytest.raises(ProjectFormatException):
            ProjectStore().load(str(project_path))
