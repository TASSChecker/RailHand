from __future__ import annotations
import ctypes
import ctypes.wintypes
import json
import sys
from pathlib import Path

import numpy as np
import trimesh
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QSurfaceFormat, QPainter, QFont, QColor, QPen
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QApplication, QMessageBox
from OpenGL.GL import *

APP_NAME = "RailHand Overlay"
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
MODEL_PATH = ROOT / "assets" / "Hand.ply"
PROFILE_PATH = Path(sys.executable).resolve().parent / "railhand_profile.json" if getattr(sys, "frozen", False) else Path(__file__).resolve().parent / "railhand_profile.json"
PROFILE_NAMES = ["Контроллер", "Кран 394", "Кран 395", "Кран 254 (ориентир)"]
DEFAULT_PROFILE = {
    "active_profile": 0,
    "profiles": [
        {"left": {"x": 0.29, "y": 0.79, "scale": 1.25, "rx": 0.0, "ry": 0.0, "rz": 0.0},
         "right": {"x": 0.72, "y": 0.79, "scale": 1.25, "rx": 0.0, "ry": 0.0, "rz": 0.0}}
        for _ in range(4)
    ]
}
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
WM_HOTKEY = 0x0312


def load_profile():
    if PROFILE_PATH.exists():
        try:
            data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
            if len(data.get("profiles", [])) == 4:
                return data
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_PROFILE))


class HandOverlay(QOpenGLWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.profile = load_profile()
        self.active_profile = int(self.profile.get("active_profile", 0)) % 4
        self.edit_mode = True
        self.visible_overlay = True
        self.selected = "left"
        self.dragging = self.rotating = False
        self.last_pos = QPoint()
        self._load_model()
        self.resize_to_screen()
        self.set_edit_mode(True)
        self._register_hotkeys()
        self.hotkey_timer = QTimer(self)
        self.hotkey_timer.timeout.connect(self._poll_hotkeys)
        self.hotkey_timer.start(25)

    def resize_to_screen(self):
        screen = QApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())

    def _load_model(self):
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f"Не найдена модель руки: {MODEL_PATH}")
        mesh = trimesh.load(str(MODEL_PATH), force="mesh", process=False)
        if len(mesh.faces) == 0 or len(mesh.vertices) == 0:
            raise RuntimeError("PLY-файл не содержит корректную сетку.")
        self.center = np.asarray(mesh.centroid, dtype=np.float32)
        vertices = np.asarray(mesh.vertices, dtype=np.float32)
        # Normalize the mesh to a convenient screen-space size.
        extent = float(np.max(np.ptp(vertices, axis=0)))
        if extent <= 0:
            raise RuntimeError("Некорректный размер модели руки.")
        self.mesh_scale = 260.0 / extent
        self.vertices = (vertices - self.center) * self.mesh_scale
        self.normals = np.asarray(mesh.vertex_normals, dtype=np.float32)
        self.faces = np.asarray(mesh.faces, dtype=np.uint32).reshape(-1)
        self.index_count = int(self.faces.size)

    def initializeGL(self):
        glClearColor(0.0, 0.0, 0.0, 0.0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_NORMALIZE)
        glDisable(GL_CULL_FACE)
        glShadeModel(GL_SMOOTH)
        glLightfv(GL_LIGHT0, GL_POSITION, (0.2, 0.4, 1.0, 0.0))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.32, 0.25, 0.22, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.95, 0.82, 0.72, 1.0))
        glLightfv(GL_LIGHT0, GL_SPECULAR, (0.35, 0.30, 0.28, 1.0))
        glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, (0.22, 0.18, 0.16, 1.0))
        glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, 24.0)
        self.vbo_vertices = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo_vertices)
        glBufferData(GL_ARRAY_BUFFER, self.vertices.nbytes, self.vertices, GL_STATIC_DRAW)
        self.vbo_normals = glGenBuffers(1)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo_normals)
        glBufferData(GL_ARRAY_BUFFER, self.normals.nbytes, self.normals, GL_STATIC_DRAW)
        self.vbo_faces = glGenBuffers(1)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self.vbo_faces)
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, self.faces.nbytes, self.faces, GL_STATIC_DRAW)
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0)

    def resizeGL(self, w, h):
        glViewport(0, 0, max(1, w), max(1, h))
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(0, max(1, w), max(1, h), 0, -1500, 1500)
        glMatrixMode(GL_MODELVIEW)

    def _hand_state(self, side):
        return self.profile["profiles"][self.active_profile][side]

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glEnableClientState(GL_VERTEX_ARRAY)
        glEnableClientState(GL_NORMAL_ARRAY)
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo_vertices)
        glVertexPointer(3, GL_FLOAT, 0, ctypes.c_void_p(0))
        glBindBuffer(GL_ARRAY_BUFFER, self.vbo_normals)
        glNormalPointer(GL_FLOAT, 0, ctypes.c_void_p(0))
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, self.vbo_faces)
        glColor4f(0.88, 0.67, 0.55, 1.0)
        w, h = max(1, self.width()), max(1, self.height())
        for side, mirror in (("left", -1.0), ("right", 1.0)):
            s = self._hand_state(side)
            glPushMatrix()
            glTranslatef(float(s["x"] * w), float(s["y"] * h), 0.0)
            glScalef(float(s["scale"] * mirror), float(s["scale"]), float(s["scale"]))
            glRotatef(float(s["rz"]), 0, 0, 1)
            glRotatef(float(s["ry"]), 0, 1, 0)
            glRotatef(float(s["rx"]), 1, 0, 0)
            glDrawElements(GL_TRIANGLES, self.index_count, GL_UNSIGNED_INT, ctypes.c_void_p(0))
            glPopMatrix()
        glBindBuffer(GL_ARRAY_BUFFER, 0)
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0)
        glDisableClientState(GL_VERTEX_ARRAY)
        glDisableClientState(GL_NORMAL_ARRAY)
        if self.edit_mode:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(255, 255, 255, 230), 1))
            painter.setBrush(QColor(10, 18, 28, 185))
            painter.drawRoundedRect(18, 18, 460, 100, 12, 12)
            painter.setPen(QColor(255, 255, 255))
            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            painter.drawText(32, 42, f"RailHand Overlay | {PROFILE_NAMES[self.active_profile]} | РЕДАКТИРОВАНИЕ")
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(32, 64, "ЛКМ — переместить   ПКМ — повернуть   Колесо — размер")
            painter.drawText(32, 86, "Ctrl+Shift+F8 — фиксация   Ctrl+Shift+S — сохранить")
            painter.drawText(32, 106, "Ctrl+Shift+1–4 — профиль   Ctrl+Shift+H — скрыть")
            painter.end()

    def mousePressEvent(self, event):
        if not self.edit_mode:
            return
        self.last_pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected = self._pick_hand(self.last_pos)
            self.dragging = True
        elif event.button() == Qt.MouseButton.RightButton:
            self.selected = self._pick_hand(self.last_pos)
            self.rotating = True
        self.update()

    def mouseMoveEvent(self, event):
        if not self.edit_mode:
            return
        p = event.position().toPoint()
        dx, dy = p.x() - self.last_pos.x(), p.y() - self.last_pos.y()
        state = self._hand_state(self.selected)
        if self.dragging:
            state["x"] = float(np.clip(state["x"] + dx / max(1, self.width()), -0.2, 1.2))
            state["y"] = float(np.clip(state["y"] + dy / max(1, self.height()), -0.2, 1.2))
        elif self.rotating:
            state["rz"] = float((state["rz"] + dx * 0.65) % 360)
            state["rx"] = float(np.clip(state["rx"] + dy * 0.35, -85, 85))
        self.last_pos = p
        self.update()

    def mouseReleaseEvent(self, event):
        self.dragging = self.rotating = False

    def wheelEvent(self, event):
        if self.edit_mode:
            state = self._hand_state(self.selected)
            factor = 1.08 if event.angleDelta().y() > 0 else 1 / 1.08
            state["scale"] = float(np.clip(state["scale"] * factor, 0.15, 5.0))
            self.update()

    def _pick_hand(self, point):
        w, h = max(1, self.width()), max(1, self.height())
        best, best_dist = "left", float("inf")
        for side in ("left", "right"):
            s = self._hand_state(side)
            dx, dy = point.x() - s["x"] * w, point.y() - s["y"] * h
            d = dx * dx + dy * dy
            if d < best_dist:
                best, best_dist = side, d
        return best

    def set_edit_mode(self, enabled):
        self.edit_mode = bool(enabled)
        self._set_clickthrough(not self.edit_mode)
        self.update()

    def _set_clickthrough(self, enabled):
        if sys.platform != "win32" or not self.winId():
            return
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW
        if enabled:
            style |= WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style)
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED)

    def save_profile(self):
        self.profile["active_profile"] = self.active_profile
        PROFILE_PATH.write_text(json.dumps(self.profile, ensure_ascii=False, indent=2), encoding="utf-8")

    def switch_profile(self, index):
        self.active_profile = max(0, min(3, index))
        self.profile["active_profile"] = self.active_profile
        self.update()

    def keyPressEvent(self, event):
        key = int(event.key())
        if int(Qt.Key.Key_1) <= key <= int(Qt.Key.Key_4):
            self.switch_profile(key - int(Qt.Key.Key_1))
            return
        if key == Qt.Key.Key_Escape:
            self.set_edit_mode(False)
            return
        super().keyPressEvent(event)

    def _register_hotkeys(self):
        self.user32 = None
        if sys.platform == "win32":
            self.user32 = ctypes.windll.user32
            self.user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_SHIFT, 0x77)
            self.user32.RegisterHotKey(None, 2, MOD_CONTROL | MOD_SHIFT, 0x53)
            self.user32.RegisterHotKey(None, 3, MOD_CONTROL | MOD_SHIFT, 0x48)
            for i, vk in enumerate((0x31, 0x32, 0x33, 0x34), start=4):
                self.user32.RegisterHotKey(None, i, MOD_CONTROL | MOD_SHIFT, vk)

    def _poll_hotkeys(self):
        if not self.user32:
            return
        msg = ctypes.wintypes.MSG()
        while self.user32.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, 1):
            if msg.wParam == 1:
                self.set_edit_mode(not self.edit_mode)
            elif msg.wParam == 2:
                self.save_profile()
            elif msg.wParam == 3:
                self.visible_overlay = not self.visible_overlay
                self.setVisible(self.visible_overlay)
                if self.visible_overlay:
                    self.raise_()
            elif 4 <= msg.wParam <= 7:
                self.switch_profile(msg.wParam - 4)

    def closeEvent(self, event):
        try:
            self.save_profile()
            if self.user32:
                for i in range(1, 8):
                    self.user32.UnregisterHotKey(None, i)
        finally:
            event.accept()


def main():
    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    fmt.setVersion(2, 1)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile)
    fmt.setAlphaBufferSize(8)
    fmt.setDepthBufferSize(24)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    try:
        window = HandOverlay()
        window.show()
        window.raise_()
        window.activateWindow()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(None, APP_NAME, f"Не удалось запустить RailHand Overlay:\n{exc}\n\nПроверьте, что рядом с программой есть assets\\Hand.ply.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
