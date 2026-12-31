"""
Module for preview container; implements the Qt presentation components.

See Also:
    - [`VideoDisplayWidget`][app.ui.qt.widgets.preview.layer_video.VideoDisplayWidget] — presents decoded frames
    - [`AnnotationOverlayWidget`][app.ui.qt.widgets.preview.layer_bbox.layer_bbox.AnnotationOverlayWidget] — overlays editable bounding boxes

Layer: Presentation.
Context: Implements the qt presentation components at this architectural boundary.
"""

# app/ui/qt/preview/preview_container.py
from __future__ import annotations

import os
from typing import TYPE_CHECKING, final, override

from PySide6.QtCore import Signal, QPointF, Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget,
)

from app.ui.qt.widgets import AnnotationOverlayWidget, VideoDisplayWidget


from app.shared.logging_cfg import get_logger
if TYPE_CHECKING:
    from PySide6.QtCore import QRect, QSize
    from PySide6.QtGui import QImage
    from app.ui.view_state.preview_state import ToolMode

if TYPE_CHECKING:
    from app.domain.base.dtypes import BBoxXYXYTuple, ListOfBoxes

logger = get_logger("UI->Preview->Container")

_WELCOME_MESSAGE = "Drop videos or a .blurzy project here to get started."


@final
class PreviewContainer(QWidget):
    """
    SRP: Composes the Video Base Layer and Interactive Overlays using QStackedLayout.
    Acts as the single Facade API for the EditorController.

    TODO:
     The AnnotationOverlayWidget is likely handling
     both Qt Event processing (mouse press, mouse move) AND
     Coordinate Algebra (translating physical screen pixels to video-relative ratios,
     handling zoom offsets, aspect ratio letterboxing calculations).
     -
     TL;DR VERSION:
     Separate aforementioned responsibilities into separate classes.



    Args:
        parent: Optional Qt parent object.
    """

    # --- Signals echoed up to the Controller ---
    bbox_drawn = Signal(int, int, int, int)
    bbox_edited = Signal(str, int, int, int, int)
    bbox_deleted = Signal(str)
    context_action_triggered = Signal(str, str)  # action_name, item_key
    bbox_selected = Signal(str)  # item_key (new: canvas-driven selection)
    bbox_selection_requested = Signal(str, bool)
    bbox_selection_cleared = Signal()
    bbox_marquee_selected = Signal(list)
    bboxes_moved = Signal(list, int, int)
    viewport_state_changed = Signal(float, float, float)
    open_video_requested = Signal()
    open_project_requested = Signal()
    recent_project_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._parent = parent
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(640, 360)

        # Visual layer is underneath; interactive detection overlay sits on top.
        self.video_layer = VideoDisplayWidget()
        self.bbox_layer = AnnotationOverlayWidget()
        self.empty_state_layer = self._build_empty_state()

        # 2. Stack them (Top to Bottom)
        self._layout: QStackedLayout = QStackedLayout(self)
        self._layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self._layout.addWidget(self.video_layer)
        self._layout.addWidget(self.bbox_layer)
        self._layout.addWidget(self.empty_state_layer)
        self._layout.setCurrentWidget(self.empty_state_layer)

        # 3. Internal Event Routing
        # When the video resizes and calculates new letterbox margins,
        # it tells the overlay so the bounding boxes scale perfectly.
        self.video_layer.pixmap_rect_changed.connect(self._handle_video_pixmap_rect_change)

        # Route the overlay's business signals up to the outside world
        self.bbox_layer.bbox_drawn.connect(self.bbox_drawn.emit)
        self.bbox_layer.bbox_edited.connect(self.bbox_edited.emit)
        self.bbox_layer.bbox_deleted.connect(self.bbox_deleted.emit)
        self.bbox_layer.bbox_selected.connect(self.bbox_selected.emit)  # New: canvas selection
        self.bbox_layer.bbox_selection_requested.connect(self.bbox_selection_requested.emit)
        self.bbox_layer.bbox_selection_cleared.connect(self.bbox_selection_cleared.emit)
        self.bbox_layer.bbox_marquee_selected.connect(self.bbox_marquee_selected.emit)
        self.bbox_layer.bboxes_moved.connect(self.bboxes_moved.emit)
        self.bbox_layer.context_action_triggered.connect(self.context_action_triggered.emit)

        # --- Viewport State ---
        self._current_zoom = 1.0
        self._current_pan = QPointF(0.0, 0.0)

        # Route viewport events
        self.bbox_layer.zoom_requested.connect(self._handle_zoom)
        self.bbox_layer.pan_requested.connect(self._handle_pan)

    def _build_empty_state(self) -> QWidget:
        overlay = QWidget(self)
        overlay.setObjectName("projectHome")
        overlay.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        overlay_layout = QVBoxLayout(overlay)
        overlay_layout.setContentsMargins(8, 8, 8, 8)

        card = QFrame(overlay)
        card.setObjectName("emptyPreviewCard")
        card.setFixedWidth(472)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 24, 28, 24)
        card_layout.setSpacing(8)

        heading = QHBoxLayout()
        if not self.windowIcon().isNull():
            icon = QLabel()
            icon.setPixmap(self.windowIcon().pixmap(36, 36))
            heading.addWidget(icon)
        title = QLabel("Blurzy")
        title.setObjectName("welcomeTitle")
        heading.addWidget(title)
        heading.addStretch()
        card_layout.addLayout(heading)
        self._empty_state_message = QLabel(_WELCOME_MESSAGE)
        self._empty_state_message.setObjectName("mutedText")
        self._empty_state_message.setWordWrap(True)
        card_layout.addWidget(self._empty_state_message)
        card_layout.addSpacing(8)
        actions = QHBoxLayout()
        for text, shortcut, signal, primary in (
            ("Open Videos", "Ctrl+O", self.open_video_requested, True),
            ("Open Project", "Ctrl+Shift+O", self.open_project_requested, False),
        ):
            column = QVBoxLayout()
            button = QPushButton(text)
            button.setMinimumHeight(36)
            if primary:
                button.setProperty("emphasis", "primary")
            button.clicked.connect(signal.emit)
            hint = QLabel(shortcut)
            hint.setObjectName("mutedText")
            column.addWidget(button)
            column.addWidget(hint, 0, Qt.AlignmentFlag.AlignHCenter)
            actions.addLayout(column, 1)
        card_layout.addLayout(actions)

        self.locate_video_button = QPushButton("Locate Missing Video...")
        self.locate_video_button.hide()
        card_layout.addWidget(self.locate_video_button)
        self._recent_section = QWidget(card)
        recent_layout = QVBoxLayout(self._recent_section)
        recent_layout.setContentsMargins(0, 10, 0, 0)
        recent_layout.setSpacing(3)
        recent_layout.addWidget(QLabel("Recent projects"))
        self._recent_paths: list[str] = []
        self._recent_buttons: list[QPushButton] = []
        for index in range(3):
            button = QPushButton()
            button.setObjectName("recentProject")
            button.clicked.connect(
                lambda checked=False, row=index: self.recent_project_requested.emit(self._recent_paths[row])
            )
            recent_layout.addWidget(button)
            self._recent_buttons.append(button)
        self._recent_section.hide()
        card_layout.addWidget(self._recent_section)
        overlay_layout.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)
        return overlay

    def set_recent_projects(self, paths: list[str]) -> None:
        """Show the newest project paths on the welcome card, eliding long directories.

        Args:
            paths: Project files ordered from newest to oldest.
        """
        self._recent_paths = paths[:len(self._recent_buttons)]
        for index, button in enumerate(self._recent_buttons):
            button.setVisible(index < len(paths))
            button.setEnabled(index < len(paths))
            if index < len(paths):
                path = paths[index]
                name = os.path.basename(path)
                text = f"{name}    {os.path.dirname(path)}"
                display = button.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 390)
                button.setText(display.replace("&", "&&"))
                button.setToolTip(path)
                button.setAccessibleName(f"Open project {path}")
            else:
                button.setText("")
                button.setToolTip("")
                button.setAccessibleName("")
        self._recent_section.setVisible(bool(paths))

    def set_missing_video_count(self, count: int) -> None:
        """Offer recovery instead of a generic welcome when no saved video could open."""
        self.locate_video_button.setVisible(count > 0)
        if count:
            self._empty_state_message.setText(
                "Project media unavailable. Locate the original footage to restore your annotations."
            )
        else:
            self._empty_state_message.setText(_WELCOME_MESSAGE)

    def set_image(self, image: QImage) -> None:
        """
        Display a video frame and hide the empty-state overlay.

        Args:
            image: RGB image to display in the preview.
        """
        self.video_layer.set_image(image)
        self.empty_state_layer.hide()
        self._layout.setCurrentWidget(self.bbox_layer)

    def set_box_border_width(self, width: int) -> None:
        """
        Set box-outline width in the interactive preview overlay.

        Args:
            width: Outline width in pixels from 1 to 10.
        Raises:
            ValueError: If the width is outside the supported range.

        Note:
            The setting affects only the editor viewport.

        Example:
            preview.set_box_border_width(2)
        """
        self.bbox_layer.set_box_border_width(width)

    def set_message(self, message: str = _WELCOME_MESSAGE) -> None:
        """
        Show an empty-state message and clear the displayed frame.

        Args:
            message: Text to show when no frame is displayed; also cancels box editing.
        """
        self.bbox_layer.cancel_edit()
        self.set_selected_bbox_keys([])
        self.bbox_layer.set_annotations([])
        self.video_layer.set_message("")
        self._empty_state_message.setText(message)
        self.reset_viewport()
        self.empty_state_layer.show()
        self._layout.setCurrentWidget(self.empty_state_layer)

    def set_tool_mode(self, mode: ToolMode) -> None:
        """
        Changes the active interactive tool.
        In the future, if a Draw Polygon tool is added, this method would disable
        the bbox_layer's hit-testing and enable the polygon_layer's hit-testing.
        """
        self.bbox_layer.set_tool_mode(mode)

    def set_active_bboxes(self, bboxes: dict[str, BBoxXYXYTuple]) -> None:
        """
        Injects the live bounding boxes from the current data tab into the overlay.

        Args:
            bboxes: Mapping from box key to `(x1, y1, x2, y2)` coordinates.
        """
        self.bbox_layer.set_active_bboxes(bboxes)

    def set_annotations(self, boxes: ListOfBoxes) -> None:
        """Display current-frame annotations independently of video resolution.

        Args:
            boxes: Visible annotations, including geometry, color, and caption.
                Pass an empty list when preview outlines are disabled.
        """
        self.bbox_layer.set_annotations(boxes)

    def set_selected_bbox_keys(self, box_keys: list[str]) -> None:
        """
        Mirror the shared selection state into the overlay renderer.

        Args:
            box_keys: Keys of boxes to render as selected.
        """
        self.bbox_layer.set_selected_bbox_keys(box_keys)

    def set_tracker_actions_enabled(self, enabled: bool) -> None:
        """
        Tells the overlay whether context menu boxes specific to tracking
        (e.g. 'Delete Next Occurrences') should be enabled.
        """
        self.bbox_layer.set_tracker_actions_enabled(enabled)

    def cancel_active_edits(self) -> None:
        """
        Cancel active edits.
        """
        self.bbox_layer.cancel_edit()

    def reset_viewport(self) -> None:
        """
        Reset viewport.
        """
        self._current_zoom = 1.0
        self._current_pan = QPointF(0.0, 0.0)
        self.video_layer.reset_viewport()
        self.bbox_layer.set_zoom(self._current_zoom)
        self.bbox_layer.set_pan(self._current_pan.x(), self._current_pan.y())
        self._emit_viewport_state()

    def _handle_video_pixmap_rect_change(self, rect: QRect, size: QSize) -> None:
        self.bbox_layer.set_pixmap_rect(rect)
        self.bbox_layer.set_image_size(size)

    @override
    def __str__(self) -> str:
        return f"PreviewContainer(video_layer={self.video_layer}, bbox_layer={self.bbox_layer})"

    @override
    def __repr__(self) -> str:
        return f"PreviewContainer(parent = {self._parent.__repr__()})"

    def _handle_pan(self, dx: int, dy: int) -> None:
        self._current_pan += QPointF(dx, dy)
        self.video_layer.set_pan(self._current_pan.x(), self._current_pan.y())
        self.bbox_layer.set_pan(self._current_pan.x(), self._current_pan.y())  # Sync to overlay
        self._emit_viewport_state()

    def _handle_zoom(self, scroll_delta: float, mouse_x: int, mouse_y: int) -> None:
        # TODO:
        #  The UI widget should just say
        #  `CoordinateMapper.screen_to_video(mouse_x, mouse_y, current_zoom)` and get the result.
        #  This makes your complex panning/zooming logic easily unit-testable without needing a GUI.
        zoom_step = 1.1 if scroll_delta > 0 else 0.9
        new_zoom = max(1.0, min(self._current_zoom * zoom_step, 10.0))

        if new_zoom == self._current_zoom:
            return

        # 1. Find the physical center of the widget
        cx = self.width() / 2.0
        cy = self.height() / 2.0

        # 2. Calculate the distance of the mouse from the center
        mx = mouse_x - cx
        my = mouse_y - cy

        # 3. Calculate the counter-shift required to keep the pixel under the mouse stationary
        scale_ratio = new_zoom / self._current_zoom
        shift_x = mx * (scale_ratio - 1.0)
        shift_y = my * (scale_ratio - 1.0)

        # 4. Apply the counter-shift directly to the pan offset
        self._current_pan.setX(self._current_pan.x() - shift_x)
        self._current_pan.setY(self._current_pan.y() - shift_y)

        self._current_zoom = new_zoom

        # Reset pan if zoomed all the way out
        if self._current_zoom == 1.0:
            self._current_pan = QPointF(0, 0)

        self.video_layer.set_zoom(self._current_zoom)
        self.video_layer.set_pan(self._current_pan.x(), self._current_pan.y())
        # Sync to overlay
        self.bbox_layer.set_zoom(self._current_zoom)
        self.bbox_layer.set_pan(self._current_pan.x(), self._current_pan.y())
        self._emit_viewport_state()

    def _emit_viewport_state(self) -> None:
        self.viewport_state_changed.emit(
            self._current_zoom,
            self._current_pan.x(),
            self._current_pan.y(),
        )