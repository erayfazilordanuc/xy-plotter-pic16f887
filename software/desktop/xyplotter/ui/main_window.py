"""
ui/main_window.py - ana pencere: bağlantı çubuğu, kontrol paneli, terminal.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDockWidget, QLabel, QMainWindow, QPushButton,
                               QScrollArea, QToolBar, QWidget)

from .. import PROTOCOL_URL
from ..config import MachineConfig
from ..controller import LOG_SYSTEM, LOG_WARN, PlotterController
from .about import AboutDialog
from .control_panel import ControlPanel
from .terminal import TerminalWidget
from .theme import set_role

BAUD_RATES = [9600, 19200, 38400, 57600, 115200]


class MainWindow(QMainWindow):
    def __init__(self, cfg: MachineConfig, config_path: Path | None = None,
                 warnings: list[str] | None = None) -> None:
        super().__init__()
        self.cfg = cfg
        self.config_path = config_path
        self.setWindowTitle("XY Plotter Kontrol")
        self.resize(1100, 720)

        self.ctrl = PlotterController(cfg, self)

        # Terminal ortada; ileriki aşamalarda önizleme ve çizim sekmeleri gelecek.
        self.terminal = TerminalWidget()
        self.setCentralWidget(self.terminal)

        self.panel = ControlPanel(self.ctrl, cfg)
        scroll = QScrollArea()
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(330)
        dock = QDockWidget("Kontrol", self)
        dock.setObjectName("dock_control")
        dock.setWidget(scroll)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

        self._build_toolbar()
        self._build_menus()
        self._build_statusbar()

        # Sinyaller
        self.terminal.send_requested.connect(self.ctrl.send_line)
        self.ctrl.log.connect(self.terminal.append)
        self.ctrl.connection_changed.connect(self._on_connection)
        self.ctrl.state_changed.connect(lambda s: self.lbl_state.setText(f"Durum: {s}"))
        self.ctrl.machine_changed.connect(
            lambda st: self.lbl_pos.setText(f"X {st.x:.2f}  Y {st.y:.2f} mm"))

        self._on_connection(False, "")
        self.terminal.append(LOG_SYSTEM, "Bir port seçip Bağlan'a basın. Donanım yoksa "
                                         "'Sanal cihaz' ile deneyebilirsiniz.")
        if config_path:
            self.terminal.append(LOG_SYSTEM, f"Makine ayarları: {config_path}")
        for w in warnings or []:
            self.terminal.append(LOG_WARN, f"Ayar dosyası: {w}")

    # ------------------------------------------------------------ yapı
    def _build_toolbar(self) -> None:
        tb = QToolBar("Bağlantı")
        tb.setObjectName("toolbar_connection")
        tb.setMovable(False)
        self.addToolBar(tb)
        tb.addWidget(QLabel(" Port: "))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(280)
        tb.addWidget(self.port_combo)
        refresh = QPushButton("Yenile")
        refresh.setToolTip("Port listesini yenile")
        refresh.clicked.connect(self.refresh_ports)
        tb.addWidget(refresh)
        tb.addWidget(QLabel("  Baud: "))
        self.baud_combo = QComboBox()
        for b in BAUD_RATES:
            self.baud_combo.addItem(str(b), b)
        idx = self.baud_combo.findData(self.cfg.serial.baud)
        if idx < 0:
            self.baud_combo.addItem(str(self.cfg.serial.baud), self.cfg.serial.baud)
            idx = self.baud_combo.count() - 1
        self.baud_combo.setCurrentIndex(idx)
        self.baud_combo.setToolTip("Firmware 9600 baud kullanıyor")
        tb.addWidget(self.baud_combo)
        tb.addWidget(QLabel("  "))
        self.connect_btn = QPushButton("Bağlan")
        self.connect_btn.setMinimumWidth(90)
        self.connect_btn.clicked.connect(self._toggle_connection)
        set_role(self.connect_btn, "primary")
        tb.addWidget(self.connect_btn)
        self.refresh_ports()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&Dosya")
        quit_act = QAction("Çıkış", self)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        settings = self.menuBar().addMenu("&Ayarlar")
        open_cfg = QAction("Makine ayar dosyasını aç", self)
        open_cfg.triggered.connect(self._open_config)
        settings.addAction(open_cfg)
        show_dir = QAction("Ayar klasörünü göster", self)
        show_dir.triggered.connect(self._open_config_dir)
        settings.addAction(show_dir)

        help_menu = self.menuBar().addMenu("&Yardım")
        proto = QAction("Protokol dokümanı", self)
        proto.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(PROTOCOL_URL)))
        help_menu.addAction(proto)
        about = QAction("Hakkında", self)
        about.triggered.connect(lambda: AboutDialog(self.cfg, self).exec())
        help_menu.addAction(about)

    def _build_statusbar(self) -> None:
        sb = self.statusBar()
        self.lbl_conn = QLabel()
        self.lbl_state = QLabel("Durum: bağlı değil")
        self.lbl_pos = QLabel("X 0.00  Y 0.00 mm")
        sb.addWidget(self.lbl_conn, 1)
        sb.addPermanentWidget(self.lbl_state)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.lbl_pos)

    # ------------------------------------------------------------ olaylar
    def refresh_ports(self) -> None:
        current = self.port_combo.currentData()
        self.port_combo.clear()
        for port_id, label in self.ctrl.available_ports():
            self.port_combo.addItem(label, port_id)
        idx = self.port_combo.findData(current)
        if idx >= 0:
            self.port_combo.setCurrentIndex(idx)

    def _toggle_connection(self) -> None:
        if self.ctrl.connected:
            self.ctrl.disconnect()
        else:
            port = self.port_combo.currentData()
            if port:
                self.ctrl.connect_to(port, int(self.baud_combo.currentData()))

    def _on_connection(self, connected: bool, info: str) -> None:
        self.connect_btn.setText("Bağlantıyı kes" if connected else "Bağlan")
        # Bağlı değilken "Bağlan" öne çıkar; bağlıyken sade buton.
        set_role(self.connect_btn, "" if connected else "primary")
        self.port_combo.setEnabled(not connected)
        self.baud_combo.setEnabled(not connected)
        self.panel.set_enabled(connected)
        self.terminal.set_input_enabled(connected)
        self.lbl_conn.setText(f"Bağlı: {info}" if connected else
                              (f"Bağlantı yok ({info})" if info else "Bağlantı yok"))

    def _open_config(self) -> None:
        if self.config_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_path)))

    def _open_config_dir(self) -> None:
        if self.config_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_path.parent)))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.ctrl.disconnect()
        super().closeEvent(event)
