"""
ui/main_window.py - ana pencere: bağlantı çubuğu, sol kontrol paneli, terminal.

Düzen: üstte tek satır bağlantı çubuğu (port, baud, Bağlan) ve sağında makine
durumu rozeti; altında sol panel | terminal, aralarında sürüklenebilir
bölücü. Eskiden sol panel kayan bir "dock" içindeydi: başlık çubuğu ve
yüzdürme düğmesi kalabalık yapıyordu, ölçekli ekranda (Windows %125-150)
iki kaydırma çubuğu çıkıyordu. Şimdi panel yalnızca dikeyde, gerekirse
kayıyor. Konum sol panelde büyük gösterildiği için alttaki durum çubuğu
kaldırıldı.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFrame, QLabel, QMainWindow, QPushButton,
                               QScrollArea, QSizePolicy, QSplitter, QToolBar, QToolButton,
                               QWidget)

from .. import PROTOCOL_URL
from ..config import MachineConfig
from ..controller import LOG_SYSTEM, LOG_WARN, PlotterController
from .about import AboutDialog
from .control_panel import ControlPanel
from .icons import icon
from .terminal import TerminalWidget
from .theme import ACCENT, set_role

BAUD_RATES = [9600, 19200, 38400, 57600, 115200]

# streamer durumu (State.value) -> (rozet yazısı, rozet rengi)
STATE_PILL = {
    "bağlı değil": ("Bağlı değil", "off"),
    "hazır": ("Hazır", "ok"),
    "çalışıyor": ("Çalışıyor", "busy"),
    "duraklatıldı": ("Duraklatıldı", "warn"),
    "hata": ("Hata", "err"),
}


class MainWindow(QMainWindow):
    def __init__(self, cfg: MachineConfig, config_path: Path | None = None,
                 warnings: list[str] | None = None) -> None:
        super().__init__()
        self.cfg = cfg
        self.config_path = config_path
        self.setWindowTitle("XY Plotter Kontrol")
        self.setWindowIcon(icon("pen-tool", ACCENT, 64))
        self.resize(1200, 760)

        self.ctrl = PlotterController(cfg, self)
        self._conn_info = ""

        self.panel = ControlPanel(self.ctrl, cfg)
        scroll = QScrollArea()
        scroll.setObjectName("sidebar")
        scroll.setWidget(self.panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # Yatay kaydırma hiç olmasın: panel genişliği içeriğe göre ayarlanır.
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(self.panel.sizeHint().width() + 14)

        # Terminal sağda; ileriki aşamalarda önizleme ve çizim sekmeleri gelecek.
        self.terminal = TerminalWidget()

        split = QSplitter(Qt.Horizontal)
        split.addWidget(scroll)
        split.addWidget(self.terminal)
        split.setCollapsible(0, False)
        split.setCollapsible(1, False)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([scroll.minimumWidth(), 900])
        self.setCentralWidget(split)

        self._build_toolbar()
        self._build_menus()

        # Sinyaller
        self.terminal.send_requested.connect(self.ctrl.send_line)
        self.ctrl.log.connect(self.terminal.append)
        self.ctrl.connection_changed.connect(self._on_connection)
        self.ctrl.state_changed.connect(self._show_state)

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
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        tb.addWidget(QLabel("Port"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(260)
        tb.addWidget(self.port_combo)
        refresh = QToolButton()
        refresh.setIcon(icon("refresh-cw", size=18))
        refresh.setToolTip("Port listesini yenile")
        set_role(refresh, "icon")
        refresh.clicked.connect(self.refresh_ports)
        tb.addWidget(refresh)

        gap = QWidget()
        gap.setFixedWidth(10)
        tb.addWidget(gap)
        tb.addWidget(QLabel("Baud"))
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

        gap2 = QWidget()
        gap2.setFixedWidth(10)
        tb.addWidget(gap2)
        self.connect_btn = QPushButton("Bağlan")
        self.connect_btn.setMinimumWidth(130)
        self.connect_btn.setIconSize(QSize(18, 18))
        self.connect_btn.clicked.connect(self._toggle_connection)
        tb.addWidget(self.connect_btn)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        self.state_pill = QLabel()
        self.state_pill.setObjectName("state_pill")
        tb.addWidget(self.state_pill)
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
        self._conn_info = info
        if connected:
            self.connect_btn.setText("Bağlantıyı kes")
            self.connect_btn.setIcon(icon("unplug", size=18))
            set_role(self.connect_btn, "")
        else:
            # Bağlı değilken "Bağlan" öne çıkar (sayfadaki tek mavi buton).
            self.connect_btn.setText("Bağlan")
            self.connect_btn.setIcon(icon("plug", "#ffffff", 18))
            set_role(self.connect_btn, "primary")
        self.port_combo.setEnabled(not connected)
        self.baud_combo.setEnabled(not connected)
        self.panel.set_enabled(connected)
        self.terminal.set_input_enabled(connected)
        self._show_state(self.ctrl.state.value if connected else "bağlı değil")

    def _show_state(self, state: str) -> None:
        text, kind = STATE_PILL.get(state, (state, "off"))
        self.state_pill.setText(f"●  {text}")
        self.state_pill.setProperty("state", kind)
        set_role(self.state_pill, "pill")
        if self._conn_info:
            self.state_pill.setToolTip(("Bağlı: " if self.ctrl.connected else "Son durum: ")
                                       + self._conn_info)
        else:
            self.state_pill.setToolTip("")

    def _open_config(self) -> None:
        if self.config_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_path)))

    def _open_config_dir(self) -> None:
        if self.config_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config_path.parent)))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.ctrl.disconnect()
        super().closeEvent(event)
