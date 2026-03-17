#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Desktop Pet Pro - 增强版桌面宠物
功能：办公辅助、互动趣味、场景适应、个性化定制
"""

import sys
import os
import random
import json
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Dict, List

try:
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QLabel, 
        QMenu, QAction, QSystemTrayIcon, QDialog, QVBoxLayout,
        QHBoxLayout, QPushButton, QSlider, QSpinBox, QCheckBox,
        QGroupBox, QTabWidget, QComboBox, QLineEdit, QTextEdit,
        QTimeEdit, QListWidget, QListWidgetItem, QMessageBox,
        QFrame, QGridLayout, QProgressBar, QScrollArea
    )
    from PyQt5.QtCore import (
        Qt, QTimer, QPoint, QSize, QRect, QBuffer, QIODevice,
        pyqtSignal, QTime, QSettings, QPropertyAnimation,
        QEasingCurve, QSequentialAnimationGroup, QObject
    )
    from PyQt5.QtGui import (
        QPixmap, QIcon, QPainter, QColor, QBrush, QPen, 
        QFont, QImage, QMovie, QCursor
    )
except ImportError:
    print("请先安装 PyQt5: pip install PyQt5")
    sys.exit(1)

try:
    from PIL import Image
    import io
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class Config:
    """配置管理类"""
    
    DEFAULT_CONFIG = {
        "pet": {
            "opacity": 0.95,
            "size": 150,
            "always_on_top": True,
            "click_through": False,
        },
        "pomodoro": {
            "work_duration": 25,
            "short_break": 5,
            "long_break": 15,
            "long_break_interval": 4,
            "auto_start_break": True,
            "enabled": True,
        },
        "reminder": {
            "drink_water_interval": 60,
            "rest_eyes_interval": 45,
            "stretch_interval": 90,
            "enabled": True,
        },
        "growth": {
            "level": 1,
            "exp": 0,
            "mood": 100,
            "hunger": 100,
            "last_feed_time": None,
            "total_interaction": 0,
        },
        "shortcuts": {
            "toggle_visibility": "Ctrl+Shift+P",
            "random_action": "Ctrl+Shift+A",
            "toggle_focus_mode": "Ctrl+Shift+F",
        },
        "appearance": {
            "theme": "default",
            "show_bubble": True,
            "show_status_bar": True,
        }
    }
    
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.config = self.load()
    
    def load(self) -> dict:
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                    merged = self._merge_config(self.DEFAULT_CONFIG.copy(), loaded)
                    return merged
            except Exception:
                return self.DEFAULT_CONFIG.copy()
        return self.DEFAULT_CONFIG.copy()
    
    def save(self):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2, ensure_ascii=False)
    
    def _merge_config(self, default: dict, loaded: dict) -> dict:
        for key, value in loaded.items():
            if key in default and isinstance(default[key], dict) and isinstance(value, dict):
                default[key] = self._merge_config(default[key], value)
            else:
                default[key] = value
        return default
    
    def get(self, *keys, default=None):
        value = self.config
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value
    
    def set(self, *keys_and_value):
        keys = keys_and_value[:-1]
        value = keys_and_value[-1]
        config = self.config
        for key in keys[:-1]:
            if key not in config:
                config[key] = {}
            config = config[key]
        config[keys[-1]] = value
        self.save()


class GrowthSystem:
    """成长系统"""
    
    EXP_TABLE = [0, 100, 300, 600, 1000, 1500, 2100, 2800, 3600, 4500, 5500]
    
    def __init__(self, config: Config):
        self.config = config
        self.level = config.get("growth", "level", default=1)
        self.exp = config.get("growth", "exp", default=0)
        self.mood = config.get("growth", "mood", default=100)
        self.hunger = config.get("growth", "hunger", default=100)
        self.total_interaction = config.get("growth", "total_interaction", default=0)
    
    def add_exp(self, amount: int) -> bool:
        self.exp += amount
        self.total_interaction += 1
        
        leveled_up = False
        while self.level < len(self.EXP_TABLE) and self.exp >= self.EXP_TABLE[self.level]:
            self.exp -= self.EXP_TABLE[self.level]
            self.level += 1
            leveled_up = True
        
        self._save()
        return leveled_up
    
    def update_mood(self, delta: int):
        self.mood = max(0, min(100, self.mood + delta))
        self._save()
    
    def update_hunger(self, delta: int):
        self.hunger = max(0, min(100, self.hunger + delta))
        self._save()
    
    def feed(self):
        self.update_hunger(30)
        self.update_mood(10)
        self.add_exp(5)
    
    def get_mood_state(self) -> str:
        if self.mood >= 80:
            return "happy"
        elif self.mood >= 50:
            return "normal"
        elif self.mood >= 20:
            return "sad"
        return "angry"
    
    def _save(self):
        self.config.set("growth", "level", self.level)
        self.config.set("growth", "exp", self.exp)
        self.config.set("growth", "mood", self.mood)
        self.config.set("growth", "hunger", self.hunger)
        self.config.set("growth", "total_interaction", self.total_interaction)


class PomodoroTimer(QObject):
    """番茄钟计时器"""
    
    state_changed = pyqtSignal(str, int)
    timer_tick = pyqtSignal(int)
    session_complete = pyqtSignal(str)
    
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        self.is_running = False
        self.is_paused = False
        self.current_mode = "work"
        self.time_remaining = 0
        self.session_count = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        
        self.work_duration = config.get("pomodoro", "work_duration", default=25) * 60
        self.short_break = config.get("pomodoro", "short_break", default=5) * 60
        self.long_break = config.get("pomodoro", "long_break", default=15) * 60
        self.long_break_interval = config.get("pomodoro", "long_break_interval", default=4)
    
    def start(self, mode: str = "work"):
        self.current_mode = mode
        self.is_running = True
        self.is_paused = False
        
        if mode == "work":
            self.time_remaining = self.work_duration
        elif mode == "short_break":
            self.time_remaining = self.short_break
        else:
            self.time_remaining = self.long_break
        
        self.timer.start(1000)
        self.state_changed.emit(mode, self.time_remaining)
    
    def pause(self):
        if self.is_running and not self.is_paused:
            self.is_paused = True
            self.timer.stop()
    
    def resume(self):
        if self.is_running and self.is_paused:
            self.is_paused = False
            self.timer.start(1000)
    
    def stop(self):
        self.is_running = False
        self.is_paused = False
        self.timer.stop()
        self.time_remaining = 0
    
    def _tick(self):
        self.time_remaining -= 1
        self.timer_tick.emit(self.time_remaining)
        
        if self.time_remaining <= 0:
            self._complete()
    
    def _complete(self):
        self.timer.stop()
        self.is_running = False
        
        if self.current_mode == "work":
            self.session_count += 1
            self.session_complete.emit("work")
            
            if self.session_count % self.long_break_interval == 0:
                next_mode = "long_break"
            else:
                next_mode = "short_break"
        else:
            self.session_complete.emit(self.current_mode)
            next_mode = "work"
        
        if self.config.get("pomodoro", "auto_start_break", default=True):
            self.start(next_mode)
    
    def get_time_string(self) -> str:
        minutes = self.time_remaining // 60
        seconds = self.time_remaining % 60
        return f"{minutes:02d}:{seconds:02d}"


class ReminderSystem(QObject):
    """提醒系统"""
    
    reminder_triggered = pyqtSignal(str, str)
    
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        self.reminders: List[Dict] = []
        self.timers: Dict[str, QTimer] = {}
        
        self._setup_default_reminders()
    
    def _setup_default_reminders(self):
        if self.config.get("reminder", "enabled", default=True):
            drink_interval = self.config.get("reminder", "drink_water_interval", default=60)
            rest_interval = self.config.get("reminder", "rest_eyes_interval", default=45)
            stretch_interval = self.config.get("reminder", "stretch_interval", default=90)
            
            if drink_interval > 0:
                self.add_interval_reminder("drink_water", "该喝水啦！💧", drink_interval * 60)
            if rest_interval > 0:
                self.add_interval_reminder("rest_eyes", "让眼睛休息一下吧！👀", rest_interval * 60)
            if stretch_interval > 0:
                self.add_interval_reminder("stretch", "起来活动一下！🤸", stretch_interval * 60)
    
    def add_interval_reminder(self, name: str, message: str, interval_seconds: int):
        timer = QTimer(self)
        timer.timeout.connect(lambda: self._trigger_reminder(name, message))
        timer.start(interval_seconds * 1000)
        self.timers[name] = timer
    
    def add_one_time_reminder(self, name: str, message: str, time_str: str):
        try:
            target_time = datetime.strptime(time_str, "%H:%M").time()
            now = datetime.now()
            target_datetime = datetime.combine(now.date(), target_time)
            
            if target_datetime <= now:
                target_datetime += timedelta(days=1)
            
            delay_ms = int((target_datetime - now).total_seconds() * 1000)
            
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: self._trigger_reminder(name, message))
            timer.start(delay_ms)
            self.timers[name] = timer
            
            self.reminders.append({
                "name": name,
                "message": message,
                "time": time_str,
                "type": "one_time"
            })
        except ValueError:
            pass
    
    def _trigger_reminder(self, name: str, message: str):
        self.reminder_triggered.emit(name, message)
    
    def stop_all(self):
        for timer in self.timers.values():
            timer.stop()
        self.timers.clear()


class BubbleWidget(QWidget):
    """气泡消息组件"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        
        self.message = ""
        self.duration = 3000
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.hide)
        
        self.setFixedHeight(40)
    
    def show_message(self, message: str, duration: int = 3000):
        self.message = message
        self.duration = duration
        
        font_metrics = self.fontMetrics()
        width = font_metrics.horizontalAdvance(message) + 40
        self.setFixedWidth(max(100, width))
        
        self.update()
        self.show()
        
        self.timer.start(duration)
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        painter.setBrush(QBrush(QColor(255, 255, 255, 230)))
        painter.setPen(QPen(QColor(200, 200, 200), 1))
        painter.drawRoundedRect(self.rect(), 10, 10)
        
        painter.setPen(QColor(50, 50, 50))
        font = QFont("Microsoft YaHei", 10)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignCenter, self.message)


class SettingsDialog(QDialog):
    """设置对话框"""
    
    settings_changed = pyqtSignal()
    
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("桌面宠物设置")
        self.setMinimumSize(500, 600)
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        tabs = QTabWidget()
        tabs.addTab(self._create_general_tab(), "常规")
        tabs.addTab(self._create_pomodoro_tab(), "番茄钟")
        tabs.addTab(self._create_reminder_tab(), "提醒")
        tabs.addTab(self._create_shortcut_tab(), "快捷键")
        tabs.addTab(self._create_about_tab(), "关于")
        
        layout.addWidget(tabs)
        
        button_layout = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self._save_settings)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addStretch()
        button_layout.addWidget(save_btn)
        button_layout.addWidget(cancel_btn)
        layout.addLayout(button_layout)
    
    def _create_general_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        appearance_group = QGroupBox("外观设置")
        appearance_layout = QGridLayout(appearance_group)
        
        appearance_layout.addWidget(QLabel("透明度:"), 0, 0)
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(20, 100)
        self.opacity_slider.setValue(int(self.config.get("pet", "opacity", default=0.95) * 100))
        appearance_layout.addWidget(self.opacity_slider, 0, 1)
        self.opacity_label = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(lambda v: self.opacity_label.setText(f"{v}%"))
        appearance_layout.addWidget(self.opacity_label, 0, 2)
        
        appearance_layout.addWidget(QLabel("大小:"), 1, 0)
        self.size_spin = QSpinBox()
        self.size_spin.setRange(80, 300)
        self.size_spin.setValue(self.config.get("pet", "size", default=150))
        appearance_layout.addWidget(self.size_spin, 1, 1)
        
        self.always_on_top = QCheckBox("始终置顶")
        self.always_on_top.setChecked(self.config.get("pet", "always_on_top", default=True))
        appearance_layout.addWidget(self.always_on_top, 2, 0, 1, 3)
        
        layout.addWidget(appearance_group)
        
        behavior_group = QGroupBox("行为设置")
        behavior_layout = QVBoxLayout(behavior_group)
        
        self.show_bubble = QCheckBox("显示气泡消息")
        self.show_bubble.setChecked(self.config.get("appearance", "show_bubble", default=True))
        behavior_layout.addWidget(self.show_bubble)
        
        self.show_status = QCheckBox("显示状态栏")
        self.show_status.setChecked(self.config.get("appearance", "show_status_bar", default=True))
        behavior_layout.addWidget(self.show_status)
        
        layout.addWidget(behavior_group)
        layout.addStretch()
        
        return widget
    
    def _create_pomodoro_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        self.pomodoro_enabled = QCheckBox("启用番茄钟")
        self.pomodoro_enabled.setChecked(self.config.get("pomodoro", "enabled", default=True))
        layout.addWidget(self.pomodoro_enabled)
        
        timer_group = QGroupBox("时间设置 (分钟)")
        timer_layout = QGridLayout(timer_group)
        
        timer_layout.addWidget(QLabel("工作时长:"), 0, 0)
        self.work_duration = QSpinBox()
        self.work_duration.setRange(1, 60)
        self.work_duration.setValue(self.config.get("pomodoro", "work_duration", default=25))
        timer_layout.addWidget(self.work_duration, 0, 1)
        
        timer_layout.addWidget(QLabel("短休息:"), 1, 0)
        self.short_break = QSpinBox()
        self.short_break.setRange(1, 30)
        self.short_break.setValue(self.config.get("pomodoro", "short_break", default=5))
        timer_layout.addWidget(self.short_break, 1, 1)
        
        timer_layout.addWidget(QLabel("长休息:"), 2, 0)
        self.long_break = QSpinBox()
        self.long_break.setRange(1, 60)
        self.long_break.setValue(self.config.get("pomodoro", "long_break", default=15))
        timer_layout.addWidget(self.long_break, 2, 1)
        
        timer_layout.addWidget(QLabel("长休息间隔:"), 3, 0)
        self.long_break_interval = QSpinBox()
        self.long_break_interval.setRange(1, 10)
        self.long_break_interval.setValue(self.config.get("pomodoro", "long_break_interval", default=4))
        timer_layout.addWidget(self.long_break_interval, 3, 1)
        
        layout.addWidget(timer_group)
        
        self.auto_start_break = QCheckBox("自动开始休息")
        self.auto_start_break.setChecked(self.config.get("pomodoro", "auto_start_break", default=True))
        layout.addWidget(self.auto_start_break)
        
        layout.addStretch()
        return widget
    
    def _create_reminder_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        self.reminder_enabled = QCheckBox("启用提醒功能")
        self.reminder_enabled.setChecked(self.config.get("reminder", "enabled", default=True))
        layout.addWidget(self.reminder_enabled)
        
        interval_group = QGroupBox("间隔提醒 (分钟，0表示禁用)")
        interval_layout = QGridLayout(interval_group)
        
        interval_layout.addWidget(QLabel("喝水提醒:"), 0, 0)
        self.drink_interval = QSpinBox()
        self.drink_interval.setRange(0, 180)
        self.drink_interval.setValue(self.config.get("reminder", "drink_water_interval", default=60))
        interval_layout.addWidget(self.drink_interval, 0, 1)
        
        interval_layout.addWidget(QLabel("护眼提醒:"), 1, 0)
        self.rest_interval = QSpinBox()
        self.rest_interval.setRange(0, 180)
        self.rest_interval.setValue(self.config.get("reminder", "rest_eyes_interval", default=45))
        interval_layout.addWidget(self.rest_interval, 1, 1)
        
        interval_layout.addWidget(QLabel("活动提醒:"), 2, 0)
        self.stretch_interval = QSpinBox()
        self.stretch_interval.setRange(0, 180)
        self.stretch_interval.setValue(self.config.get("reminder", "stretch_interval", default=90))
        interval_layout.addWidget(self.stretch_interval, 2, 1)
        
        layout.addWidget(interval_group)
        layout.addStretch()
        return widget
    
    def _create_shortcut_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        info_label = QLabel("快捷键设置 (修改后需重启生效)")
        layout.addWidget(info_label)
        
        shortcut_group = QGroupBox("全局快捷键")
        shortcut_layout = QGridLayout(shortcut_group)
        
        shortcuts = self.config.get("shortcuts", default={})
        
        shortcut_layout.addWidget(QLabel("显示/隐藏:"), 0, 0)
        self.toggle_visibility = QLineEdit(shortcuts.get("toggle_visibility", "Ctrl+Shift+P"))
        shortcut_layout.addWidget(self.toggle_visibility, 0, 1)
        
        shortcut_layout.addWidget(QLabel("随机动作:"), 1, 0)
        self.random_action = QLineEdit(shortcuts.get("random_action", "Ctrl+Shift+A"))
        shortcut_layout.addWidget(self.random_action, 1, 1)
        
        shortcut_layout.addWidget(QLabel("专注模式:"), 2, 0)
        self.focus_mode = QLineEdit(shortcuts.get("toggle_focus_mode", "Ctrl+Shift+F"))
        shortcut_layout.addWidget(self.focus_mode, 2, 1)
        
        layout.addWidget(shortcut_group)
        layout.addStretch()
        return widget
    
    def _create_about_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        
        about_text = QTextEdit()
        about_text.setReadOnly(True)
        about_text.setHtml("""
        <h2>桌面宠物 Pro</h2>
        <p>版本: 2.0</p>
        <hr>
        <h3>功能特性</h3>
        <ul>
            <li>🍅 番茄钟计时器 - 专注工作，劳逸结合</li>
            <li>⏰ 智能提醒 - 喝水、护眼、活动提醒</li>
            <li>🎮 成长系统 - 互动升级，养成乐趣</li>
            <li>🎭 多样动作 - 丰富的互动体验</li>
            <li>⚙️ 个性化设置 - 自定义外观和行为</li>
        </ul>
        <hr>
        <p>💡 <b>使用提示:</b></p>
        <ul>
            <li>左键拖拽移动宠物位置</li>
            <li>双击触发互动动作</li>
            <li>右键打开菜单</li>
        </ul>
        """)
        layout.addWidget(about_text)
        return widget
    
    def _save_settings(self):
        self.config.set("pet", "opacity", self.opacity_slider.value() / 100)
        self.config.set("pet", "size", self.size_spin.value())
        self.config.set("pet", "always_on_top", self.always_on_top.isChecked())
        
        self.config.set("pomodoro", "enabled", self.pomodoro_enabled.isChecked())
        self.config.set("pomodoro", "work_duration", self.work_duration.value())
        self.config.set("pomodoro", "short_break", self.short_break.value())
        self.config.set("pomodoro", "long_break", self.long_break.value())
        self.config.set("pomodoro", "long_break_interval", self.long_break_interval.value())
        self.config.set("pomodoro", "auto_start_break", self.auto_start_break.isChecked())
        
        self.config.set("reminder", "enabled", self.reminder_enabled.isChecked())
        self.config.set("reminder", "drink_water_interval", self.drink_interval.value())
        self.config.set("reminder", "rest_eyes_interval", self.rest_interval.value())
        self.config.set("reminder", "stretch_interval", self.stretch_interval.value())
        
        self.config.set("appearance", "show_bubble", self.show_bubble.isChecked())
        self.config.set("appearance", "show_status_bar", self.show_status.isChecked())
        
        self.settings_changed.emit()
        self.accept()


class DesktopPet(QMainWindow):
    """桌面宠物主窗口"""
    
    def __init__(self):
        super().__init__()
        
        self.assets_dir = Path(__file__).parent / "assets"
        self.config_dir = Path.home() / ".desktop_pet"
        self.config = Config(self.config_dir / "config.json")
        
        self.current_action = "idle"
        self.is_dragging = False
        self.drag_position = QPoint()
        self.animation_frames = {}
        self.current_frame_index = 0
        self.is_random_mode = False
        
        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.update_animation)
        self.animation_timer.start(100)
        
        self.random_action_timer = QTimer(self)
        self.random_action_timer.timeout.connect(self.do_random_action)
        
        self.mood_timer = QTimer(self)
        self.mood_timer.timeout.connect(self._update_mood_decay)
        self.mood_timer.start(60000)
        
        self.growth = GrowthSystem(self.config)
        self.pomodoro = PomodoroTimer(self.config, self)
        self.reminders = ReminderSystem(self.config, self)
        
        self.pomodoro.timer_tick.connect(self._on_pomodoro_tick)
        self.pomodoro.session_complete.connect(self._on_pomodoro_complete)
        self.reminders.reminder_triggered.connect(self._on_reminder)
        
        self.init_ui()
        self.load_assets()
        self.setup_animations()
        self.setup_tray_icon()
        self.setup_bubble()
        
        self._apply_settings()
    
    def init_ui(self):
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        
        size = self.config.get("pet", "size", default=150)
        self.setFixedSize(size, size)
        
        self.pet_label = QLabel(self)
        self.pet_label.setAlignment(Qt.AlignCenter)
        self.pet_label.setFixedSize(size, size)
        self.pet_label.setStyleSheet("background: transparent;")
        
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)
        
        screen = QApplication.primaryScreen().geometry()
        self.move(
            screen.width() - self.width() - 100,
            screen.height() - self.height() - 100
        )
    
    def setup_bubble(self):
        self.bubble = BubbleWidget()
    
    def show_bubble_message(self, message: str, duration: int = 3000):
        if self.config.get("appearance", "show_bubble", default=True):
            pet_pos = self.pos()
            pet_size = self.size()
            bubble_size = self.bubble.sizeHint()
            
            x = pet_pos.x() + (pet_size.width() - bubble_size.width()) // 2
            y = pet_pos.y() - bubble_size.height() - 10
            
            self.bubble.move(x, y)
            self.bubble.show_message(message, duration)
    
    def load_assets(self):
        self.assets = {
            "idle": self.load_gif("idle.gif"),
            "walk": self.load_gif("walk.gif"),
            "sit": self.load_gif("sit.gif"),
            "sleep": self.load_gif("sleep.gif"),
            "wave": self.load_gif("wave.gif"),
            "dance": self.load_gif("dance.gif"),
            "eat": self.load_gif("eat.gif"),
        }
    
    def load_gif(self, filename: str) -> Optional[List[QPixmap]]:
        gif_path = self.assets_dir / filename
        
        if gif_path.exists():
            if PIL_AVAILABLE:
                try:
                    frames = []
                    with Image.open(gif_path) as img:
                        try:
                            while True:
                                frame = img.copy()
                                frame = frame.convert('RGBA')
                                buffer = io.BytesIO()
                                frame.save(buffer, format='PNG')
                                buffer.seek(0)
                                qimage = QImage()
                                qimage.loadFromData(buffer.getvalue(), 'PNG')
                                frames.append(QPixmap.fromImage(qimage))
                                img.seek(img.tell() + 1)
                        except EOFError:
                            pass
                    
                    if frames:
                        return frames
                except Exception as e:
                    print(f"加载GIF失败 {filename}: {e}")
            else:
                pixmap = QPixmap(str(gif_path))
                if not pixmap.isNull():
                    return [pixmap]
        
        return None
    
    def setup_animations(self):
        if self.assets["idle"] is None:
            self.create_default_pet()
        else:
            self.show_animation("idle")
    
    def create_default_pet(self):
        self.default_pet_states = {
            "idle": self.draw_default_pet("idle"),
            "walk": self.draw_default_pet("walk"),
            "sit": self.draw_default_pet("sit"),
            "sleep": self.draw_default_pet("sleep"),
            "wave": self.draw_default_pet("wave"),
            "dance": self.draw_default_pet("dance"),
            "eat": self.draw_default_pet("eat"),
        }
        self.pet_label.setPixmap(self.default_pet_states["idle"])
    
    def draw_default_pet(self, state: str) -> QPixmap:
        size = self.config.get("pet", "size", default=150)
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        
        scale = size / 150
        
        body_color = QColor(255, 182, 193)
        eye_color = QColor(0, 0, 0)
        cheek_color = QColor(255, 150, 150)
        
        painter.setBrush(QBrush(body_color))
        painter.setPen(Qt.NoPen)
        
        if state == "sleep":
            painter.drawEllipse(int(50*scale), int(70*scale), int(50*scale), int(40*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(45*scale), int(85*scale), int(15*scale), int(10*scale))
            painter.drawEllipse(int(90*scale), int(85*scale), int(15*scale), int(10*scale))
            painter.setPen(eye_color)
            painter.drawLine(int(60*scale), int(85*scale), int(75*scale), int(85*scale))
            painter.drawLine(int(75*scale), int(85*scale), int(90*scale), int(85*scale))
        elif state == "sit":
            painter.drawEllipse(int(40*scale), int(50*scale), int(70*scale), int(60*scale))
            painter.drawEllipse(int(55*scale), int(95*scale), int(20*scale), int(25*scale))
            painter.drawEllipse(int(80*scale), int(95*scale), int(20*scale), int(25*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(70*scale), int(8*scale), int(8*scale))
            painter.drawEllipse(int(82*scale), int(70*scale), int(8*scale), int(8*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(80*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(80*scale), int(12*scale), int(8*scale))
        elif state == "wave":
            painter.drawEllipse(int(40*scale), int(40*scale), int(70*scale), int(70*scale))
            painter.drawEllipse(int(30*scale), int(100*scale), int(20*scale), int(30*scale))
            painter.drawEllipse(int(100*scale), int(100*scale), int(20*scale), int(30*scale))
            painter.drawEllipse(int(105*scale), int(50*scale), int(15*scale), int(40*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.drawEllipse(int(82*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(75*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(75*scale), int(12*scale), int(8*scale))
        elif state == "dance":
            painter.drawEllipse(int(45*scale), int(35*scale), int(60*scale), int(60*scale))
            painter.drawEllipse(int(35*scale), int(90*scale), int(25*scale), int(35*scale))
            painter.drawEllipse(int(90*scale), int(90*scale), int(25*scale), int(35*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(55*scale), int(10*scale), int(10*scale))
            painter.drawEllipse(int(80*scale), int(55*scale), int(10*scale), int(10*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(70*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(70*scale), int(12*scale), int(8*scale))
        elif state == "eat":
            painter.drawEllipse(int(40*scale), int(45*scale), int(70*scale), int(65*scale))
            painter.drawEllipse(int(35*scale), int(105*scale), int(25*scale), int(25*scale))
            painter.drawEllipse(int(90*scale), int(105*scale), int(25*scale), int(25*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(65*scale), int(8*scale), int(8*scale))
            painter.drawEllipse(int(82*scale), int(65*scale), int(8*scale), int(8*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(80*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(80*scale), int(12*scale), int(8*scale))
            painter.setBrush(QBrush(QColor(255, 100, 100)))
            painter.drawEllipse(int(65*scale), int(90*scale), int(20*scale), int(10*scale))
        elif state == "walk":
            painter.drawEllipse(int(45*scale), int(40*scale), int(60*scale), int(60*scale))
            painter.drawEllipse(int(40*scale), int(95*scale), int(20*scale), int(35*scale))
            painter.drawEllipse(int(90*scale), int(95*scale), int(20*scale), int(35*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.drawEllipse(int(82*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(75*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(75*scale), int(12*scale), int(8*scale))
        else:
            painter.drawEllipse(int(45*scale), int(40*scale), int(60*scale), int(60*scale))
            painter.drawEllipse(int(40*scale), int(95*scale), int(20*scale), int(35*scale))
            painter.drawEllipse(int(90*scale), int(95*scale), int(20*scale), int(35*scale))
            painter.setBrush(QBrush(eye_color))
            painter.drawEllipse(int(60*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.drawEllipse(int(82*scale), int(60*scale), int(8*scale), int(8*scale))
            painter.setBrush(QBrush(cheek_color))
            painter.drawEllipse(int(50*scale), int(75*scale), int(12*scale), int(8*scale))
            painter.drawEllipse(int(88*scale), int(75*scale), int(12*scale), int(8*scale))
        
        painter.end()
        return pixmap
    
    def show_animation(self, action: str):
        self.is_random_mode = False
        self.random_action_timer.stop()
        self.current_action = action
        
        asset = self.assets.get(action)
        if asset is None:
            if hasattr(self, 'default_pet_states'):
                self.pet_label.setPixmap(self.default_pet_states.get(action, self.default_pet_states["idle"]))
            return
            
        if isinstance(asset, list) and len(asset) > 0:
            self.animation_frames[action] = asset
            self.current_frame_index = 0
        
        self.growth.add_exp(1)
        self.growth.update_mood(2)
    
    def update_animation(self):
        if self.current_action in self.animation_frames:
            frames = self.animation_frames[self.current_action]
            if frames:
                frame = frames[self.current_frame_index % len(frames)]
                if isinstance(frame, QPixmap):
                    size = self.config.get("pet", "size", default=150)
                    self.pet_label.setPixmap(frame.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.current_frame_index += 1
    
    def do_random_action(self):
        actions = ["idle", "sit", "walk", "wave", "dance", "sleep", "eat"]
        action = random.choice(actions)
        self.current_action = action
        
        asset = self.assets.get(action)
        if asset is None:
            if hasattr(self, 'default_pet_states'):
                self.pet_label.setPixmap(self.default_pet_states.get(action, self.default_pet_states["idle"]))
        elif isinstance(asset, list) and len(asset) > 0:
            self.animation_frames[action] = asset
            self.current_frame_index = 0
    
    def start_random_mode(self):
        self.is_random_mode = True
        self.do_random_action()
        self.random_action_timer.start(15000)
    
    def _update_mood_decay(self):
        self.growth.update_mood(-1)
        self.growth.update_hunger(-1)
        
        if self.growth.hunger < 20:
            self.show_bubble_message("我饿了... 😢")
    
    def _on_pomodoro_tick(self, remaining: int):
        pass
    
    def _on_pomodoro_complete(self, mode: str):
        if mode == "work":
            self.show_bubble_message("🍅 专注时间结束！休息一下吧~", 5000)
            self.show_animation("wave")
        else:
            self.show_bubble_message("💪 休息结束，继续加油！", 5000)
            self.show_animation("dance")
    
    def _on_reminder(self, name: str, message: str):
        self.show_bubble_message(message, 5000)
        self.show_animation("wave")
    
    def _apply_settings(self):
        opacity = self.config.get("pet", "opacity", default=0.95)
        self.setWindowOpacity(opacity)
        
        if self.config.get("pet", "always_on_top", default=True):
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        else:
            flags = self.windowFlags()
            flags &= ~Qt.WindowStaysOnTopHint
            self.setWindowFlags(flags)
    
    def setup_tray_icon(self):
        icon_path = self.assets_dir / "icon.ico"
        if icon_path.exists():
            tray_icon = QSystemTrayIcon(QIcon(str(icon_path)), self)
        else:
            default_icon = self.draw_default_pet("idle")
            tray_icon = QSystemTrayIcon(QIcon(default_icon), self)
            
        tray_menu = QMenu()
        
        show_action = QAction("显示", self)
        show_action.triggered.connect(self.show)
        tray_menu.addAction(show_action)
        
        hide_action = QAction("隐藏", self)
        hide_action.triggered.connect(self.hide)
        tray_menu.addAction(hide_action)
        
        tray_menu.addSeparator()
        
        settings_action = QAction("设置", self)
        settings_action.triggered.connect(self.show_settings)
        tray_menu.addAction(settings_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self.close_app)
        tray_menu.addAction(quit_action)
        
        tray_icon.setContextMenu(tray_menu)
        tray_icon.show()
        tray_icon.showMessage("桌面宠物 Pro", "宠物已启动！右键点击可交互", QSystemTrayIcon.Information, 2000)
        
        self.tray_icon = tray_icon
    
    def show_context_menu(self, position):
        menu = QMenu(self)
        
        actions_menu = menu.addMenu("动作")
        actions_data = [
            ("待机", "idle"),
            ("唱歌", "walk"),
            ("飞吻", "sit"),
            ("小花花", "sleep"),
            ("挥手", "wave"),
            ("跳舞", "dance"),
            ("吃东西", "eat"),
        ]
        
        for text, action in actions_data:
            act = QAction(text, self)
            act.triggered.connect(lambda checked, a=action: self.show_animation(a))
            actions_menu.addAction(act)
        
        random_act = QAction("随机动作", self)
        random_act.triggered.connect(self.start_random_mode)
        menu.addAction(random_act)
        
        menu.addSeparator()
        
        pomodoro_menu = menu.addMenu("番茄钟")
        
        if self.pomodoro.is_running:
            if self.pomodoro.is_paused:
                resume_act = QAction("继续", self)
                resume_act.triggered.connect(self.pomodoro.resume)
                pomodoro_menu.addAction(resume_act)
            else:
                pause_act = QAction("暂停", self)
                pause_act.triggered.connect(self.pomodoro.pause)
                pomodoro_menu.addAction(pause_act)
            
            stop_act = QAction("停止", self)
            stop_act.triggered.connect(self.pomodoro.stop)
            pomodoro_menu.addAction(stop_act)
            
            time_str = self.pomodoro.get_time_string()
            mode_str = "工作中" if self.pomodoro.current_mode == "work" else "休息中"
            status_act = QAction(f"{mode_str}: {time_str}", self)
            status_act.setEnabled(False)
            pomodoro_menu.addAction(status_act)
        else:
            start_work = QAction("开始专注", self)
            start_work.triggered.connect(lambda: self.pomodoro.start("work"))
            pomodoro_menu.addAction(start_work)
            
            start_short = QAction("短休息", self)
            start_short.triggered.connect(lambda: self.pomodoro.start("short_break"))
            pomodoro_menu.addAction(start_short)
            
            start_long = QAction("长休息", self)
            start_long.triggered.connect(lambda: self.pomodoro.start("long_break"))
            pomodoro_menu.addAction(start_long)
        
        menu.addSeparator()
        
        feed_act = QAction("喂食 🍖", self)
        feed_act.triggered.connect(self._feed_pet)
        menu.addAction(feed_act)
        
        menu.addSeparator()
        
        status_menu = menu.addMenu("状态")
        level_act = QAction(f"等级: {self.growth.level}", self)
        level_act.setEnabled(False)
        status_menu.addAction(level_act)
        
        exp_act = QAction(f"经验: {self.growth.exp}", self)
        exp_act.setEnabled(False)
        status_menu.addAction(exp_act)
        
        mood_act = QAction(f"心情: {self.growth.mood}%", self)
        mood_act.setEnabled(False)
        status_menu.addAction(mood_act)
        
        hunger_act = QAction(f"饱食度: {self.growth.hunger}%", self)
        hunger_act.setEnabled(False)
        status_menu.addAction(hunger_act)
        
        menu.addSeparator()
        
        settings_act = QAction("⚙️ 设置", self)
        settings_act.triggered.connect(self.show_settings)
        menu.addAction(settings_act)
        
        move_center = QAction("移动到屏幕中央", self)
        move_center.triggered.connect(self.move_to_center)
        menu.addAction(move_center)
        
        menu.addSeparator()
        
        hide_act = QAction("隐藏", self)
        hide_act.triggered.connect(self.hide)
        menu.addAction(hide_act)
        
        quit_act = QAction("退出", self)
        quit_act.triggered.connect(self.close_app)
        menu.addAction(quit_act)
        
        menu.exec_(self.mapToGlobal(position))
    
    def _feed_pet(self):
        self.growth.feed()
        self.show_animation("eat")
        self.show_bubble_message("好吃！谢谢主人~ 😊")
    
    def show_settings(self):
        dialog = SettingsDialog(self.config, self)
        dialog.settings_changed.connect(self._apply_settings)
        dialog.exec_()
    
    def move_to_center(self):
        screen = QApplication.primaryScreen().geometry()
        self.move(
            (screen.width() - self.width()) // 2,
            (screen.height() - self.height()) // 2
        )
    
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragging = True
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            
    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.is_dragging:
            self.move(event.globalPos() - self.drag_position)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragging = False
            
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.show_animation("wave")
            self.show_bubble_message("你好呀~ 👋")
            
    def close_app(self):
        self.reminders.stop_all()
        if hasattr(self, 'tray_icon'):
            self.tray_icon.hide()
        QApplication.quit()


def main():
    print("正在启动桌面宠物 Pro...")
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        
        print("创建宠物实例...")
        pet = DesktopPet()
        pet.show()
        print("宠物已显示在桌面上！")
        print("右键点击宠物可打开菜单，双击可互动")
        
        sys.exit(app.exec_())
    except Exception as e:
        print(f"发生错误: {e}")
        import traceback
        traceback.print_exc()
        input("按回车键退出...")
        sys.exit(1)


if __name__ == "__main__":
    main()
