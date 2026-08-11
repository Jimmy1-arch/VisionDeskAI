import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, 
    QListWidgetItem, QFrame, QScrollArea, QSplitter
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap
from datetime import datetime

class HistoryView(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.db = controller.db
        self.interactions = []
        
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 20, 40, 40)
        
        header = QLabel("History")
        header.setStyleSheet("color: #1E293B; font-size: 28px; font-weight: bold; margin-bottom: 20px;")
        header.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(header, stretch=0)
        
        # Splitter for master-detail
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle { background-color: #E2E8F0; width: 1px; }")
        
        # Left Panel (List)
        left_panel = QFrame()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 10, 0)
        
        # Search & Filter
        from PySide6.QtWidgets import QLineEdit, QComboBox
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search history...")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background-color: #FFFFFF;
                color: #0F172A;
                padding: 10px;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                margin-bottom: 5px;
            }
        """)
        self.search_input.textChanged.connect(self.refresh)
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All", "Text (Audio)", "Camera"])
        self.filter_combo.setStyleSheet("""
            QComboBox {
                background-color: #FFFFFF;
                color: #0F172A;
                padding: 8px;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                margin-bottom: 10px;
            }
            QComboBox::drop-down {
                border: none;
            }
        """)
        self.filter_combo.currentTextChanged.connect(self.refresh)
        
        left_layout.addWidget(self.search_input)
        left_layout.addWidget(self.filter_combo)
        
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("""
            QListWidget {
                background-color: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                background-color: #FFFFFF;
                color: #1E293B;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                padding: 15px;
                margin-bottom: 10px;
            }
            QListWidget::item:selected {
                background-color: #EFF6FF;
                border: 1px solid #3B82F6;
            }
            QListWidget::item:hover {
                background-color: #F8FAFC;
            }
        """)
        self.list_widget.itemSelectionChanged.connect(self.on_item_selected)
        left_layout.addWidget(self.list_widget)
        
        # Right Panel (Details)
        self.right_panel = QScrollArea()
        self.right_panel.setWidgetResizable(True)
        self.right_panel.setStyleSheet("""
            QScrollArea {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                margin-left: 10px;
            }
            QScrollBar:vertical {
                border: none;
                background: #F1F5F9;
                width: 10px;
            }
            QScrollBar::handle:vertical {
                background: #CBD5E1;
                border-radius: 5px;
            }
        """)
        
        self.detail_widget = QWidget()
        self.detail_widget.setStyleSheet("background-color: transparent;")
        self.detail_layout = QVBoxLayout(self.detail_widget)
        self.detail_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.detail_layout.setSpacing(15)
        
        # Detail components
        self.detail_type_label = QLabel()
        self.detail_type_label.setStyleSheet("color: #64748B; font-weight: bold;")
        
        self.detail_time_label = QLabel()
        self.detail_time_label.setStyleSheet("color: #94A3B8; font-size: 12px;")
        
        self.detail_query_label = QLabel()
        self.detail_query_label.setStyleSheet("color: #0F172A; font-size: 18px; font-weight: bold;")
        self.detail_query_label.setWordWrap(True)
        
        self.detail_answer_label = QLabel()
        self.detail_answer_label.setStyleSheet("color: #334155; font-size: 15px; line-height: 1.5;")
        self.detail_answer_label.setWordWrap(True)
        
        self.detail_image = QLabel()
        self.detail_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail_image.hide()
        
        self.detail_layout.addWidget(self.detail_type_label)
        self.detail_layout.addWidget(self.detail_time_label)
        self.detail_layout.addWidget(self.detail_query_label)
        
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #E2E8F0;")
        self.detail_layout.addWidget(divider)
        
        self.detail_layout.addWidget(self.detail_answer_label)
        self.detail_layout.addWidget(self.detail_image)
        
        self.right_panel.setWidget(self.detail_widget)
        
        # Add to splitter
        splitter.addWidget(left_panel)
        splitter.addWidget(self.right_panel)
        splitter.setSizes([300, 700])
        
        layout.addWidget(splitter, stretch=1)
        
    def refresh(self):
        self.list_widget.clear()
        all_interactions = self.db.get_all_interactions(limit=100)
        self.interactions = []
        
        search_text = self.search_input.text().lower()
        filter_text = self.filter_combo.currentText()
        
        for item in all_interactions:
            i_type = str(item.get("interaction_type", "")).split(".")[-1].lower()
            q_text = item.get("query_text", "")
            
            # Apply Filter
            if filter_text == "Text (Audio)" and i_type != "text" and i_type != "voice":
                continue
            if filter_text == "Camera" and i_type != "camera":
                continue
                
            # Apply Search
            if search_text and search_text not in q_text.lower() and search_text not in item.get("answer_text", "").lower():
                continue
                
            self.interactions.append(item)
        
        for i, item in enumerate(self.interactions):
            # Parse enum value if needed
            i_type = str(item.get("interaction_type", "")).split(".")[-1]
            q_text = item.get("query_text", "")[:50] + ("..." if len(item.get("query_text", "")) > 50 else "")
            
            timestamp = item.get("timestamp")
            if isinstance(timestamp, str):
                try:
                    dt = datetime.fromisoformat(timestamp)
                    time_str = dt.strftime("%b %d, %I:%M %p")
                except:
                    time_str = timestamp
            else:
                try:
                    time_str = timestamp.strftime("%b %d, %I:%M %p")
                except:
                    time_str = str(timestamp)
            
            display_text = f"[{i_type}] {time_str}\n{q_text}"
            
            list_item = QListWidgetItem(display_text)
            list_item.setData(Qt.ItemDataRole.UserRole, i)
            self.list_widget.addItem(list_item)
            
        self.clear_details()
            
    def on_item_selected(self):
        selected = self.list_widget.selectedItems()
        if not selected:
            self.clear_details()
            return
            
        index = selected[0].data(Qt.ItemDataRole.UserRole)
        item = self.interactions[index]
        
        i_type = str(item.get("interaction_type", "")).split(".")[-1]
        self.detail_type_label.setText(f"TYPE: {i_type.upper()}")
        
        timestamp = item.get("timestamp")
        if isinstance(timestamp, str):
            try:
                dt = datetime.fromisoformat(timestamp)
                time_str = dt.strftime("%B %d, %Y at %I:%M %p")
            except:
                time_str = timestamp
        else:
            try:
                time_str = timestamp.strftime("%B %d, %Y at %I:%M %p")
            except:
                time_str = str(timestamp)
                
        rt = item.get("response_time_ms")
        if rt:
            time_str += f"  •  {rt}ms response"
            
        self.detail_time_label.setText(time_str)
        self.detail_query_label.setText(item.get("query_text", ""))
        self.detail_answer_label.setText(item.get("answer_text", ""))
        
        img_path = item.get("image_path")
        if img_path and os.path.exists(img_path):
            pixmap = QPixmap(img_path)
            # Scale pixmap down if it's too large
            if pixmap.width() > 600:
                pixmap = pixmap.scaledToWidth(600, Qt.TransformationMode.SmoothTransformation)
            self.detail_image.setPixmap(pixmap)
            self.detail_image.show()
        else:
            self.detail_image.hide()
            
    def clear_details(self):
        self.detail_type_label.setText("")
        self.detail_time_label.setText("")
        self.detail_query_label.setText("Select an interaction to view details")
        self.detail_answer_label.setText("")
        self.detail_image.hide()
