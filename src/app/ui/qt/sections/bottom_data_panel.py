"""
Module for bottom data panel; implements the Qt presentation components.

See Also:
    - [`FrameBoxesViewModel`][app.domain.views.frame_boxes_view_model.FrameBoxesViewModel] — supplies box data for frame tables
    - [`SessionFileListViewModel`][app.domain.views.session_file_list_view_model.SessionFileListViewModel] — supplies session-list entries

Layer: Presentation.
Context: Implements the qt presentation components at this architectural boundary.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, final, cast

from PySide6.QtCore import Signal, Slot, Qt, QSignalBlocker, QSize
from PySide6.QtGui import QIcon, QPalette
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from app.domain import SessionId, VideoDataLayer, VideoDataLayerGroup
from app.shared.distribution import bundled_resource_path
from app.shared.logging_cfg import get_logger
from app.ui.qt.shared.icons import create_tinted_icon
from app.ui.qt.shared.layout_shortcuts import create_hbox_layout, create_vbox_layout
from app.ui.qt.shared.widget_factories import post_data_table_init
from app.ui.qt.widgets.color_swatch_delegate import COLOR_SWATCH_ROLE, ColorSwatchDelegate

if TYPE_CHECKING:
    from app.domain.views import SessionFileListViewModel
    from app.domain.base.dtypes import ListOfBoxes

logger = get_logger("UI->Bottom Data Panel")


@final
class BottomDataPanelContainer(QWidget):

    # --- Signals echoed up to the Controller and MainWindow ---
    """
    Represent bottom data panel container.


    Args:
        parent: Optional Qt parent object.
    """
    session_selected = Signal(object)  # Connected to SessionHandler.on_session_selected() method via Controller.
    tab_changed = Signal(int)       # Connected to MainWindow._on_tab_changed() method via MainWindow itself.

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._init_widgets()
        self._configure_action_buttons()
        self._build_ui()
        self._initialize_data_panels()
        self._connect_signals()
        self._update_frame_box_buttons_state()
        self.refresh_action_icons()

    def _configure_action_buttons(self) -> None:
        """Replace verbose annotation actions with compact, accessible icon buttons."""
        action_buttons = (
            (self.edit_box_btn, "Edit selected annotation", "edit-box-line.svg"),
            (self.relabel_box_btn, "Relabel selected annotation", "label-tag-line.svg"),
            (self.delete_box_btn, "Delete selected annotations", "delete-bin-2-line.svg"),
            (self.delete_next_occurrences_btn, "Delete next tracked occurrences", "delete-next-line.svg"),
            (self.delete_prev_occurrences_btn, "Delete previous tracked occurrences", "delete-previous-line.svg"),
            (self.copy_to_prev_btn, "Duplicate to previous frame", "duplicate-previous-line.svg"),
            (self.copy_to_next_btn, "Duplicate to next frame", "duplicate-next-line.svg"),
        )
        self._action_icon_bindings = action_buttons
        self._icons_dir = bundled_resource_path("icons")
        for button, accessible_name, _ in action_buttons:
            button.setText("")
            button.setObjectName("annotationAction")
            button.setAccessibleName(accessible_name)
            button.setToolTip(accessible_name)
            button.setIconSize(QSize(16, 16))
            button.setFixedSize(30, 28)

    def refresh_action_icons(self) -> None:
        """Tint annotation-action icons for the current application palette."""
        palette = self.edit_box_btn.palette()
        normal_tint = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)
        disabled_tint = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
        icon_size = QSize(16, 16)

        for button, _, filename in self._action_icon_bindings:
            icon_path = self._icons_dir / filename
            if not icon_path.exists():
                logger.warning("Annotation action icon missing: {}", icon_path)
                continue

            icon = create_tinted_icon(icon_path, icon_size, normal_tint, disabled_tint)
            if icon.isNull():
                logger.warning("Could not load annotation action icon: {}", icon_path)
                icon = QIcon(str(icon_path))
            button.setIcon(icon)

    def _build_ui(self):
        self.data_tab.addTab(self.detection_tab_frame_data_table, "Detected objects")
        self.data_tab.addTab(self.tracker_tab_frame_data_table, "Tracking results")
        self.session_tab.addTab(self.session_file_list, "Opened files")

        bottom_layout = create_vbox_layout(self, margins=(0, 0, 0, 0), spacing=3)

        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)
        bottom_splitter.addWidget(self.data_tab)
        bottom_splitter.addWidget(self.session_tab)
        bottom_splitter.setStretchFactor(0, 2)
        bottom_splitter.setStretchFactor(1, 1)

        action_row = create_hbox_layout(margins=(0, 0, 0, 0), spacing=2)
        for group in (
            (self.edit_box_btn, self.relabel_box_btn),
            (self.copy_to_prev_btn, self.copy_to_next_btn),
            (self.delete_box_btn, self.delete_prev_occurrences_btn, self.delete_next_occurrences_btn),
        ):
            if action_row.count():
                action_row.addSpacing(8)
            for button in group:
                action_row.addWidget(button)
        action_row.addStretch()
        self.mask_summary = QLabel()
        self.mask_summary.setObjectName("mutedText")
        self.mask_summary.setToolTip(
            "Mask and export use reviewed tracks (D) if present anywhere in this video, "
            "otherwise original tracks (C). Selecting detection outlines does not change the mask."
        )
        action_row.addWidget(self.mask_summary)

        bottom_layout.addWidget(bottom_splitter)
        bottom_layout.addLayout(action_row)

    def _init_widgets(self) -> None:
        # --- UI Elements: Data tab (Detected objects, Tracking results) ---
        self.detection_tab_frame_data_table = QTableWidget(0, 6)
        self.tracker_tab_frame_data_table = QTableWidget(0, 6)
        self.data_tab = QTabWidget()

        self.edit_box_btn = QPushButton("Edit Selected")
        self.relabel_box_btn = QPushButton("Relabel Selected")
        self.delete_box_btn = QPushButton("Delete Selected")
        self.copy_to_next_btn = QPushButton("Dup to next")
        self.copy_to_prev_btn = QPushButton("Dup to prev")

        self.reset_frame_btn = QPushButton("Reset Review (Frame)")
        self.reset_all_btn = QPushButton("Reset Review (All)")
        self.reset_tracker_frame_btn = QPushButton("Reset Trackers (Frame)")
        self.reset_all_trackers_btn = QPushButton("Reset Trackers (All)")
        self.delete_next_occurrences_btn = QPushButton("Delete Next Occurrences")
        self.delete_prev_occurrences_btn = QPushButton("Delete Prev Occurrences")

        self.relabel_box_btn.setEnabled(False)

        # --- UI Elements: Opened files (session) ---
        self.session_file_list = QListWidget()
        self.session_tab = QTabWidget()

    def _initialize_data_panels(self) -> None:
        detection_data_table = self.detection_tab_frame_data_table
        detection_data_table.setHorizontalHeaderLabels(["ID", "Source", "Label", "Confidence", "Bounds", "Color"])
        post_data_table_init(detection_data_table)
        detection_data_table.setAlternatingRowColors(True)
        detection_data_table.setItemDelegateForColumn(5, ColorSwatchDelegate(detection_data_table))
        detection_data_table.horizontalHeader().setStretchLastSection(False)
        detection_data_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        detection_data_table.setColumnWidth(5, 56)
        detection_data_table.horizontalHeaderItem(5).setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        tracker_data_table = self.tracker_tab_frame_data_table
        tracker_data_table.setHorizontalHeaderLabels(["ID", "Source", "Label", "Confidence", "Bounds", "Color"])
        post_data_table_init(tracker_data_table)
        tracker_data_table.setAlternatingRowColors(True)
        tracker_data_table.setItemDelegateForColumn(5, ColorSwatchDelegate(tracker_data_table))
        tracker_data_table.horizontalHeader().setStretchLastSection(False)
        tracker_data_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        tracker_data_table.setColumnWidth(5, 56)
        tracker_data_table.horizontalHeaderItem(5).setTextAlignment(Qt.AlignmentFlag.AlignCenter)


    def _connect_signals(self) -> None:
        session_list = self.session_file_list
        data_tab = self.data_tab
        detection_table = self.detection_tab_frame_data_table
        tracker_table = self.tracker_tab_frame_data_table

        for signal, slot in [(detection_table.itemSelectionChanged, self._update_frame_box_buttons_state),
                             (tracker_table.itemSelectionChanged,   self._update_frame_box_buttons_state),
                             (detection_table.cellClicked,          self._update_frame_box_buttons_state),
                             (tracker_table.cellClicked,            self._update_frame_box_buttons_state),
                             (data_tab.currentChanged,              self._emit_tab_changed),
                             (session_list.itemSelectionChanged,    self._emit_selected_session)
                             ]:
            _ = signal.connect(slot)

    @property
    def active_tab_index(self) -> VideoDataLayerGroup:
        """
        Return the index of the active data tab.

        Returns:
            Active detection or tracking tab identifier.
        """
        return cast(VideoDataLayerGroup, self.data_tab.currentIndex())

    @property
    def active_data_table_for_current_frame(self) -> QTableWidget:
        """
        Return the data table for the active layer and frame.

        Returns:
            Table for the selected detection or tracking layer; raises for an unsupported tab.
        """
        idx = self.active_tab_index
        if idx == VideoDataLayerGroup.TRACKING:
            return self.tracker_tab_frame_data_table
        elif idx == VideoDataLayerGroup.DETECTION:
            return self.detection_tab_frame_data_table
        else:
            raise NotImplementedError(f"Invalid data tab index: {idx}")

    @property
    def selected_s_id(self) -> SessionId:
        """
        Retrieves the selected session ID from the session list.
        """
        # NOTE: Returns "" (empty string) when no session is selected — callers check for "".
        item: QListWidgetItem | None = self.session_file_list.currentItem()
        if item is not None:  # pyright: ignore[reportUnnecessaryComparison]
            s_id: SessionId = cast(SessionId, item.data(Qt.ItemDataRole.UserRole))
            return s_id
        return SessionId("") # pyright: ignore[reportUnreachable]

    @selected_s_id.setter
    def selected_s_id(self, s_id: SessionId) -> None:
        """
        Select the session-list entry matching the supplied identifier.

        Args:
            s_id: Session identifier to select; empty identifiers are ignored.
        """
        if not s_id:
            logger.warning("Session ID cannot be empty.")
            return
        # NEW: Using signal blocker to avoid issues.
        with QSignalBlocker(self.session_file_list):
            for index in range(self.session_file_list.count()):
                item = self.session_file_list.item(index)
                if item.data(Qt.ItemDataRole.UserRole) == s_id:
                    self.session_file_list.setCurrentItem(item)
                    break

    @property
    def get_selected_box_keys_from_active_tab(self) -> list[str]:
        """
        Return unique box keys from the selected rows of the active table.

        Returns:
            Selected box keys in table-row order, or an empty list if no selection model exists.
        """
        table = self.active_data_table_for_current_frame    # <- Fetch active data table (Detection/Tracking)
        selection_model = table.selectionModel()
        if selection_model is None:
            return []

        selected_keys = []
        seen_keys = set()

        for index in selection_model.selectedRows():
            id_item = table.item(index.row(), 0)
            if id_item is None:
                continue
            item_key = id_item.data(Qt.ItemDataRole.UserRole)
            if item_key not in seen_keys:
                seen_keys.add(item_key)
                selected_keys.append(item_key)

        return selected_keys

    @Slot()
    def _emit_selected_session(self) -> None:
        item = self.session_file_list.currentItem()
        if item is None:
            return
        s_id = cast(SessionId, item.data(Qt.ItemDataRole.UserRole))
        self.session_selected.emit(s_id)

    def _get_current_selection_keys(self, prefer_shared_selection: bool = False) -> list[str]:
        """
        Resolve the current selection from the active table, or from the shared state when requested.
        """
        from app.ui.qt.window.window import Window

        window = self.window()
        if prefer_shared_selection and isinstance(window, Window):
            shared_selection_keys = window.bbox_selection_state.get_selected_keys()
            if shared_selection_keys:
                return shared_selection_keys

        table_selection_keys = self.get_selected_box_keys_from_active_tab
        if not prefer_shared_selection:
            return table_selection_keys

        if isinstance(window, Window):
            shared_selection_keys = window.bbox_selection_state.get_selected_keys()
            if shared_selection_keys:
                return shared_selection_keys

        return table_selection_keys

    @Slot()
    def _emit_tab_changed(self) -> None:
        # Clear selection when switching tabs
        from app.ui.qt.window.window import Window
        window = self.window()
        if isinstance(window, Window):
            window.bbox_selection_state.clear()

        self._sync_selection_to_active_table([])
        self._update_frame_box_buttons_state()

        active_tab_index = self.data_tab.currentIndex()
        self.tab_changed.emit(active_tab_index)

    @Slot()
    def _update_frame_box_buttons_state(self, prefer_shared_selection: bool = False) -> None:
        """
        Enables/Disables certain Buttons based on the number of selected boxes under Detection/Tracking tab.
        Also syncs selection to the shared BBoxSelectionState.
        """
        from app.ui.qt.window.window import Window

        window = self.window()
        selected_keys = self._get_current_selection_keys(prefer_shared_selection=prefer_shared_selection)

        num_selected_boxes = len(selected_keys)

        only_one_selected = num_selected_boxes == 1
        one_or_more_selected = num_selected_boxes >= 1

        self.edit_box_btn.setEnabled(only_one_selected)
        self.relabel_box_btn.setEnabled(one_or_more_selected)

        for btn in (self.delete_box_btn, self.copy_to_next_btn, self.copy_to_prev_btn):
            btn.setEnabled(one_or_more_selected)

        tracker_batch_actions_enabled = (
            one_or_more_selected and self.active_tab_index == VideoDataLayerGroup.TRACKING
        )
        self.delete_next_occurrences_btn.setEnabled(tracker_batch_actions_enabled)
        self.delete_prev_occurrences_btn.setEnabled(tracker_batch_actions_enabled)

        if isinstance(window, Window):
            window.bbox_selection_state.set_selection(selected_keys)
            logger.trace("Synchronizing table selection to overlay: {}", selected_keys)
            window.preview_container.set_selected_bbox_keys(selected_keys)
            self._sync_selection_to_active_table(selected_keys)

    def select_session(self, s_id: SessionId) -> None:
        """
        Select session.

        Args:
            s_id: Identifier of the target session. (SessionId).
        """
        for index in range(self.session_file_list.count()):
            item = self.session_file_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == s_id:
                self.session_file_list.setCurrentItem(item)
                break

    def update_session_file_list(self, session_list: list[SessionFileListViewModel]) -> None:
        """
        Replace the session list contents with the supplied session entries.

        Args:
            session_list: Session entries to display, including title and subtitle.
        """
        # NEW: Using signal blocker to avoid issues
        with QSignalBlocker(self.session_file_list):
            self.session_file_list.clear()
        for session_file in session_list:
            self.add_session_file_to_list(session_file)

    def add_session_file_to_list(self, session_file: SessionFileListViewModel) -> None:
        """
        Append one session entry with its subtitle tooltip and ID data.

        Args:
            session_file: Session details used to populate the list item.
        """
        logger.trace(
            "Adding session file to list: {}",
            session_file.title
        )
        with QSignalBlocker(self.session_file_list):
            item = QListWidgetItem(session_file.title)
            item.setToolTip(session_file.subtitle)
            item.setData(Qt.ItemDataRole.UserRole, session_file.s_id)
            self.session_file_list.addItem(item)

    def set_tracker_data_boxes(self, boxes: ListOfBoxes) -> None:
        """
        Populate the tracking table while preserving shared selection and focus.

        Args:
            boxes: Tracking boxes to display.
        """
        data_table = self.tracker_tab_frame_data_table
        # Read selection from shared state instead of current table
        from app.ui.qt.window.window import Window
        window = self.window()
        if isinstance(window, Window):
            selected_box_keys = set(window.bbox_selection_state.get_selected_keys())
        else:
            selected_box_keys = set()
        
        had_focus = data_table.hasFocus()
        self.set_data_table_boxes(boxes, data_table, selected_box_keys)

        if had_focus:
            data_table.setFocus()

        self._update_frame_box_buttons_state(prefer_shared_selection=True)

    def set_data_boxes_for_tab(self, boxes: ListOfBoxes, tab: VideoDataLayerGroup) -> None:
        """
        Updates the frame detection data table with the provided bounding boxes.
        """
        if tab == VideoDataLayerGroup.DETECTION:
            data_table = self.detection_tab_frame_data_table
        elif tab == VideoDataLayerGroup.TRACKING:
            data_table = self.tracker_tab_frame_data_table
        else:
            raise NotImplementedError(f"Unsupported tab: {tab}")

        # Read selection from shared state instead of current table
        from app.ui.qt.window.window import Window
        window = self.window()
        if isinstance(window, Window):
            selected_box_keys = set(window.bbox_selection_state.get_selected_keys())
        else:
            selected_box_keys = set()
        
        had_focus = data_table.hasFocus()

        self.set_data_table_boxes(boxes, data_table, selected_box_keys)

        if had_focus:
            data_table.setFocus()

        self._update_frame_box_buttons_state(prefer_shared_selection=True)

    def get_all_box_keys_from_active_tab(self) -> list[str]:
        """
        Return all box keys visible in the active data table.

        Returns:
            Unique box keys in the order of their table rows.
        """
        table = self.active_data_table_for_current_frame
        box_keys: list[str] = []
        seen_keys: set[str] = set()

        for row_idx in range(table.rowCount()):
            id_item = table.item(row_idx, 0)
            if id_item is None:
                continue
            item_key = id_item.data(Qt.ItemDataRole.UserRole)
            if item_key in seen_keys:
                continue
            seen_keys.add(item_key)
            box_keys.append(item_key)

        return box_keys

    def _sync_selection_to_active_table(self, selected_box_keys: list[str] | None = None) -> None:
        """
        Mirror the shared selection to the currently active data table.
        """
        if selected_box_keys is None:
            selected_box_keys = self.get_selected_box_keys_from_active_tab

        selected_key_set = set(selected_box_keys)
        data_table = self.active_data_table_for_current_frame

        with QSignalBlocker(data_table):
            data_table.clearSelection()
            rows_to_select: list[int] = []
            for row_idx in range(data_table.rowCount()):
                id_item = data_table.item(row_idx, 0)
                if id_item is None:
                    continue
                item_key = id_item.data(Qt.ItemDataRole.UserRole)
                if item_key in selected_key_set:
                    rows_to_select.append(row_idx)

            for row_idx in rows_to_select:
                data_table.selectRow(row_idx)

            if rows_to_select:
                data_table.setCurrentCell(rows_to_select[0], 0)

    @staticmethod
    def set_data_table_boxes(boxes: ListOfBoxes, data_table: QTableWidget, selected_box_keys: set[str]):
        """
        Replace table rows with box fields and select rows matching the supplied keys.

        Args:
            boxes: Boxes whose ID, source, label, confidence, coordinates, and color are displayed.
            data_table: Table to repopulate.
            selected_box_keys: Box keys whose rows should remain selected.
        """
        with QSignalBlocker(data_table):
            data_table.setRowCount(len(boxes))

            rows_to_select: list[int] = []

            for row_idx, item in enumerate(boxes):
                box_id = QTableWidgetItem(item.id)
                box_id.setData(Qt.ItemDataRole.UserRole, item.key)

                data_table.setItem(row_idx, 0, box_id)

                for col_idx, attr in [(1, "source"),
                                      (2, "label"),
                                      (3, "confidence_txt"),
                                      (4, "bbox_txt")]:
                    data_table.setItem(row_idx,
                                       col_idx,
                                       QTableWidgetItem(item.__getattribute__(attr)))

                color_item = QTableWidgetItem("")
                color_item.setData(COLOR_SWATCH_ROLE, item.color_hex)
                color_item.setToolTip(f"Color: {item.color_hex}")
                color_item.setData(Qt.ItemDataRole.AccessibleTextRole, f"Object color {item.color_hex}")
                data_table.setItem(row_idx, 5, color_item)

                if item.key in selected_box_keys:
                    rows_to_select.append(row_idx)

            data_table.clearSelection()

            for row_idx in rows_to_select:
                data_table.selectRow(row_idx)

            if rows_to_select:
                data_table.setCurrentCell(rows_to_select[0], 0)

    def update_video_related_widgets_state(self, is_enabled: bool = False) -> None:
        """
        Disable annotation tables and actions until a video is open.

        Args:
            is_enabled: Whether the project has any video sessions.
        """
        self.setEnabled(is_enabled)

    def set_mask_summary(self, layer: VideoDataLayer, count: int, blur_enabled: bool) -> None:
        """Show the actual mask input independently of the active annotation tab.

        Args:
            layer: Tracking layer supplying the mask.
            count: Number of input boxes on this frame, not merged regions.
            blur_enabled: Whether the Render blur switch is on.
        """
        source = "Reviewed tracks (D)" if layer == VideoDataLayer.D else "Original tracks (C)"
        mask = f"{source}: {count} mask {'box' if count == 1 else 'boxes'}"
        if not count:
            mask = "No mask boxes on this frame"
        self.mask_summary.setText(f"{mask}  |  Export blur: {'On' if blur_enabled else 'Off'}")