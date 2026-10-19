import os
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem, 
                               QTextBrowser, QSplitter, QLabel, QScrollArea, QPushButton,
                               QMessageBox, QCheckBox, QMenu, QWidget)
from PySide6.QtCore import Qt, QUrl, QPoint
from PySide6.QtGui import QPixmap, QDesktopServices, QAction
from database.service import DatabaseService
from datetime import datetime
from utils.logger import setup_logger

logger = setup_logger("HistoryWindow")

class ImageViewer(QDialog):
    def __init__(self, image_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Image Viewer")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.resize(1000, 800)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        
        label = QLabel()
        pixmap = QPixmap(image_path)
        
        if pixmap.isNull():
            label.setText("Failed to load image.")
        else:
            # Scale down if it's too large, but allow it to be big
            if pixmap.width() > 1920 or pixmap.height() > 1080:
                pixmap = pixmap.scaled(1920, 1080, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            label.setPixmap(pixmap)
            
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("background-color: #1e1e1e;")
        
        scroll.setWidget(label)
        scroll.setStyleSheet("background-color: #1e1e1e;")
        layout.addWidget(scroll)

class HistoryWindow(QDialog):
    def __init__(self, db_service: DatabaseService, parent=None):
        super().__init__(parent)
        self.db = db_service
        self.setWindowTitle("VisionDeskAI - Interaction History")
        self.resize(900, 650)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left side container: Session Tree + Tree action buttons
        left_container = QWidget()
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        
        tree_header = QLabel("<b>Sessions by Date</b>")
        left_layout.addWidget(tree_header)
        
        self.session_tree = QTreeWidget()
        self.session_tree.setHeaderHidden(True)
        self.session_tree.itemClicked.connect(self.on_session_selected)
        self.session_tree.itemSelectionChanged.connect(self.on_selection_changed)
        self.session_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.session_tree.customContextMenuRequested.connect(self.show_tree_context_menu)
        left_layout.addWidget(self.session_tree)
        
        left_btn_layout = QHBoxLayout()
        left_btn_layout.setSpacing(6)
        
        self.delete_session_btn = QPushButton("🗑 Delete Selected")
        self.delete_session_btn.setEnabled(False)
        self.delete_session_btn.setToolTip("Delete the selected session or date from the database")
        self.delete_session_btn.clicked.connect(self.delete_selected_item)
        left_btn_layout.addWidget(self.delete_session_btn)
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.setToolTip("Reload history from database")
        self.refresh_btn.clicked.connect(self.load_sessions)
        left_btn_layout.addWidget(self.refresh_btn)
        
        left_layout.addLayout(left_btn_layout)
        splitter.addWidget(left_container)
        
        # Right side: Interaction details
        self.details_browser = QTextBrowser()
        self.details_browser.setOpenExternalLinks(False)
        self.details_browser.anchorClicked.connect(self.on_anchor_clicked)
        splitter.addWidget(self.details_browser)
        
        splitter.setSizes([280, 620])
        main_layout.addWidget(splitter)
        
        # Bottom action bar across the whole dialog
        bottom_bar = QHBoxLayout()
        bottom_bar.setContentsMargins(0, 4, 0, 0)
        
        self.status_label = QLabel("Loading history...")
        self.status_label.setStyleSheet("color: #777777;")
        bottom_bar.addWidget(self.status_label)
        
        bottom_bar.addStretch()
        
        self.clear_all_btn = QPushButton("⚠ Delete All History from Database")
        self.clear_all_btn.setObjectName("clearAllHistoryBtn")
        self.clear_all_btn.setToolTip("Permanently delete the entire interaction history from the database")
        self.clear_all_btn.setStyleSheet("""
            QPushButton#clearAllHistoryBtn {
                background-color: #8b1e1e;
                color: #ffffff;
                border: 1px solid #b22222;
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: bold;
            }
            QPushButton#clearAllHistoryBtn:hover {
                background-color: #a93226;
                border-color: #cb4335;
            }
            QPushButton#clearAllHistoryBtn:pressed {
                background-color: #641e16;
            }
            QPushButton#clearAllHistoryBtn:disabled {
                background-color: #444444;
                color: #888888;
                border-color: #555555;
            }
        """)
        self.clear_all_btn.clicked.connect(self.confirm_clear_all_history)
        bottom_bar.addWidget(self.clear_all_btn)
        
        self.close_btn = QPushButton("Close")
        self.close_btn.setStyleSheet("padding: 6px 16px;")
        self.close_btn.clicked.connect(self.accept)
        bottom_bar.addWidget(self.close_btn)
        
        main_layout.addLayout(bottom_bar)
        
        self.load_sessions()
        
    def load_sessions(self):
        self.session_tree.clear()
        sessions = self.db.get_recent_sessions(limit=200)
        stats = self.db.get_statistics()
        total_count = stats.get("total", 0)
        
        if not sessions or total_count == 0:
            self.status_label.setText("No saved history in database")
            self.delete_session_btn.setEnabled(False)
            self.clear_all_btn.setEnabled(False)
            self.details_browser.setHtml(
                "<div style='text-align: center; color: #888888; margin-top: 120px; font-family: sans-serif;'>"
                "<h2>No History Available</h2>"
                "<p>Your interaction history will appear here once you interact with Clicky.</p>"
                "</div>"
            )
            return

        self.clear_all_btn.setEnabled(True)
        self.status_label.setText(f"Total: {total_count} interactions across {len(sessions)} sessions")
        
        groups = {}
        for s in sessions:
            if not s.get("last_active"):
                continue
                
            last_active = s["last_active"]
            if isinstance(last_active, str):
                try:
                    last_active = datetime.fromisoformat(last_active)
                except Exception:
                    continue
                    
            date_str = last_active.strftime("%Y-%m-%d")
            if date_str not in groups:
                groups[date_str] = []
            groups[date_str].append(s["session_id"])
            
        for date_str, session_ids in groups.items():
            date_item = QTreeWidgetItem([f"📅 {date_str} ({len(session_ids)} sessions)"])
            date_item.setData(0, Qt.ItemDataRole.UserRole, None)
            date_item.setData(0, Qt.ItemDataRole.UserRole + 1, date_str)
            font = date_item.font(0)
            font.setBold(True)
            date_item.setFont(0, font)
            
            self.session_tree.addTopLevelItem(date_item)
            
            for i, session_id in enumerate(session_ids):
                session_item = QTreeWidgetItem([f"Session {len(session_ids)-i} ({session_id[:8]}...)"])
                session_item.setData(0, Qt.ItemDataRole.UserRole, session_id)
                session_item.setData(0, Qt.ItemDataRole.UserRole + 1, date_str)
                date_item.addChild(session_item)
                
            date_item.setExpanded(True)
            
        self.on_selection_changed()

    def on_selection_changed(self):
        item = self.session_tree.currentItem()
        if not item:
            self.delete_session_btn.setEnabled(False)
            self.delete_session_btn.setText("🗑 Delete Selected")
            return
            
        session_id = item.data(0, Qt.ItemDataRole.UserRole)
        if session_id:
            self.delete_session_btn.setEnabled(True)
            self.delete_session_btn.setText("🗑 Delete Session")
        else:
            # Date item
            self.delete_session_btn.setEnabled(True)
            self.delete_session_btn.setText("🗑 Delete Day")
            
    def on_session_selected(self, item: QTreeWidgetItem, column: int):
        session_id = item.data(0, Qt.ItemDataRole.UserRole)
        if not session_id:
            date_str = item.data(0, Qt.ItemDataRole.UserRole + 1)
            self.details_browser.setHtml(
                f"<div style='text-align: center; color: #888888; margin-top: 100px; font-family: sans-serif;'>"
                f"<h2>Date: {date_str}</h2>"
                f"<p>Select a session under this date from the list to view its interaction details.</p>"
                f"</div>"
            )
            return
            
        interactions = self.db.get_interactions_by_session(session_id)
        
        # Group interactions by type
        grouped = {
            "VOICE": [],
            "TEXT": [],
            "CAMERA": []
        }
        
        for ix in interactions:
            itype = str(ix.get('interaction_type', 'text')).upper()
            if itype not in grouped:
                grouped[itype] = []
            grouped[itype].append(ix)
            
        html = f"<h2>Session Details ({session_id[:8]}...)</h2>"
        
        for itype in ["VOICE", "TEXT", "CAMERA"]:
            if not grouped.get(itype):
                continue
                
            html += f"<hr><h2>{itype.capitalize()} Interactions</h2>"
            
            for i, ix in enumerate(grouped[itype]):
                html += f"<h3>Step {i+1}</h3>"
                html += f"<p><b>Time:</b> {ix['timestamp']}<br>"
                if ix.get('response_time_ms'):
                    html += f"<b>Response Time:</b> {ix['response_time_ms']} ms<br>"
                
                mode_str = ix.get('mode', 'cloud').capitalize()
                model_str = ix.get('model_name', 'gemini')
                html += f"<b>Mode:</b> {mode_str} ({model_str})</p>"
                
                html += f"<p><b>User Query:</b><br>{ix['query_text']}</p>"
                
                if ix.get('image_path') and os.path.exists(ix['image_path']):
                    img_path = os.path.abspath(ix['image_path']).replace("\\", "/")
                    html += f"<div><a href='file:///{img_path}'><img src='file:///{img_path}' width='400' style='cursor: pointer; border: 1px solid #ccc;'></a></div><br>"
                    
                html += f"<p><b>AI Response:</b><br>{ix['answer_text']}</p>"
            
        self.details_browser.setHtml(html)

    def delete_selected_item(self):
        item = self.session_tree.currentItem()
        if not item:
            return
            
        session_id = item.data(0, Qt.ItemDataRole.UserRole)
        if session_id:
            self._confirm_and_delete_session(session_id)
        else:
            date_str = item.data(0, Qt.ItemDataRole.UserRole + 1)
            if date_str:
                self._confirm_and_delete_date(date_str)

    def _confirm_and_delete_session(self, session_id: str):
        msg = QMessageBox(self)
        msg.setWindowTitle("Delete Session")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(f"Delete session {session_id[:8]}... from the database?")
        msg.setInformativeText("This will permanently remove this session and all its interactions from the database.")
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        msg.setDefaultButton(QMessageBox.StandardButton.Cancel)

        img_cb = QCheckBox("Also delete associated screenshot/camera images from disk")
        img_cb.setChecked(True)
        msg.setCheckBox(img_cb)

        if msg.exec() == QMessageBox.StandardButton.Yes:
            delete_images = img_cb.isChecked()
            success, count = self.db.delete_session(session_id, delete_images=delete_images)
            if success:
                self.load_sessions()
                self.details_browser.clear()
            else:
                QMessageBox.critical(self, "Error", "Failed to delete session from database.")

    def _confirm_and_delete_date(self, date_str: str):
        msg = QMessageBox(self)
        msg.setWindowTitle("Delete Date History")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(f"Delete all interactions for {date_str} from the database?")
        msg.setInformativeText(f"This will permanently remove all interactions recorded on {date_str}.")
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        msg.setDefaultButton(QMessageBox.StandardButton.Cancel)

        img_cb = QCheckBox("Also delete associated screenshot/camera images from disk")
        img_cb.setChecked(True)
        msg.setCheckBox(img_cb)

        if msg.exec() == QMessageBox.StandardButton.Yes:
            delete_images = img_cb.isChecked()
            success, count = self.db.delete_sessions_by_date(date_str, delete_images=delete_images)
            if success:
                self.load_sessions()
                self.details_browser.clear()
            else:
                QMessageBox.critical(self, "Error", "Failed to delete date interactions from database.")

    def confirm_clear_all_history(self):
        stats = self.db.get_statistics()
        total_count = stats.get("total", 0)
        if total_count == 0:
            QMessageBox.information(
                self,
                "History is Empty",
                "There is no interaction history in the database to delete."
            )
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Delete All History Entirely")
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setText(f"Are you sure you want to permanently delete all {total_count} interactions entirely from the database?")
        msg.setInformativeText(
            "This will completely erase all stored interaction history, prompts, responses, and metrics from the database.\n\n"
            "This action CANNOT be undone."
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        msg.setDefaultButton(QMessageBox.StandardButton.Cancel)

        img_cb = QCheckBox("Also delete associated screenshot and camera capture files from disk")
        img_cb.setChecked(True)
        msg.setCheckBox(img_cb)

        if msg.exec() == QMessageBox.StandardButton.Yes:
            delete_images = img_cb.isChecked()
            success, count = self.db.delete_all_history(delete_images=delete_images)
            if success:
                self.load_sessions()
                self.details_browser.setHtml(
                    "<div style='text-align: center; color: #888888; margin-top: 120px; font-family: sans-serif;'>"
                    "<h2>Database Cleared</h2>"
                    "<p>All interaction records have been permanently deleted from the database.</p>"
                    "</div>"
                )
                QMessageBox.information(
                    self,
                    "History Deleted",
                    f"Successfully deleted {count} interaction records entirely from the database."
                )
            else:
                QMessageBox.critical(
                    self,
                    "Error",
                    "Failed to delete history from the database. Please check application logs."
                )

    def show_tree_context_menu(self, pos: QPoint):
        item = self.session_tree.itemAt(pos)
        menu = QMenu(self)

        if item:
            session_id = item.data(0, Qt.ItemDataRole.UserRole)
            if session_id:
                del_sess_action = menu.addAction("🗑 Delete This Session")
                del_sess_action.triggered.connect(lambda: self._confirm_and_delete_session(session_id))
            else:
                date_str = item.data(0, Qt.ItemDataRole.UserRole + 1)
                if date_str:
                    del_date_action = menu.addAction(f"🗑 Delete All Sessions for {date_str}")
                    del_date_action.triggered.connect(lambda: self._confirm_and_delete_date(date_str))

        if not menu.isEmpty():
            menu.addSeparator()

        clear_all_action = menu.addAction("⚠ Delete All History from Database...")
        clear_all_action.triggered.connect(self.confirm_clear_all_history)

        refresh_action = menu.addAction("🔄 Refresh")
        refresh_action.triggered.connect(self.load_sessions)

        menu.exec(self.session_tree.viewport().mapToGlobal(pos))

    def on_anchor_clicked(self, url: QUrl):
        if url.isLocalFile():
            img_path = url.toLocalFile()
            if os.path.exists(img_path):
                viewer = ImageViewer(img_path, self)
                viewer.exec()
        else:
            QDesktopServices.openUrl(url)

