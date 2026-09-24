import os
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QTreeWidget, QTreeWidgetItem, 
                               QTextBrowser, QSplitter, QLabel, QScrollArea)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices
from database.service import DatabaseService
from datetime import datetime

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
        self.resize(800, 600)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        
        layout = QVBoxLayout(self)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left side: Session Tree (Grouped by Day)
        self.session_tree = QTreeWidget()
        self.session_tree.setHeaderHidden(True)
        self.session_tree.itemClicked.connect(self.on_session_selected)
        splitter.addWidget(self.session_tree)
        
        # Right side: Interaction details
        self.details_browser = QTextBrowser()
        self.details_browser.setOpenExternalLinks(False)
        self.details_browser.anchorClicked.connect(self.on_anchor_clicked)
        splitter.addWidget(self.details_browser)
        
        splitter.setSizes([250, 550])
        layout.addWidget(splitter)
        
        self.load_sessions()
        
    def load_sessions(self):
        self.session_tree.clear()
        sessions = self.db.get_recent_sessions(limit=100)
        
        groups = {}
        for s in sessions:
            if not s.get("last_active"):
                continue
                
            last_active = s["last_active"]
            if isinstance(last_active, str):
                try:
                    last_active = datetime.fromisoformat(last_active)
                except:
                    continue
                    
            date_str = last_active.strftime("%Y-%m-%d")
            if date_str not in groups:
                groups[date_str] = []
            groups[date_str].append(s["session_id"])
            
        for date_str, session_ids in groups.items():
            date_item = QTreeWidgetItem([date_str])
            # Set font bold for dates
            font = date_item.font(0)
            font.setBold(True)
            date_item.setFont(0, font)
            
            self.session_tree.addTopLevelItem(date_item)
            
            for i, session_id in enumerate(session_ids):
                session_item = QTreeWidgetItem([f"Session {len(session_ids)-i} ({session_id[:8]}...)"])
                session_item.setData(0, Qt.ItemDataRole.UserRole, session_id)
                date_item.addChild(session_item)
                
            date_item.setExpanded(True)
            
    def on_session_selected(self, item: QTreeWidgetItem, column: int):
        session_id = item.data(0, Qt.ItemDataRole.UserRole)
        if not session_id:
            return # It's a date node
            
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
            
        html = f"<h2>Session Details</h2>"
        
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
                    # Make the image clickable by wrapping it in an anchor
                    html += f"<div><a href='file:///{img_path}'><img src='file:///{img_path}' width='400' style='cursor: pointer; border: 1px solid #ccc;'></a></div><br>"
                    
                html += f"<p><b>AI Response:</b><br>{ix['answer_text']}</p>"
            
        self.details_browser.setHtml(html)

    def on_anchor_clicked(self, url: QUrl):
        if url.isLocalFile():
            img_path = url.toLocalFile()
            if os.path.exists(img_path):
                viewer = ImageViewer(img_path, self)
                viewer.exec()
        else:
            QDesktopServices.openUrl(url)
