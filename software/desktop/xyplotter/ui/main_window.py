"""
ui/main_window.py - ana pencere: bağlantı çubuğu, sol kontrol paneli, terminal.

Düzen: üstte tek satır bağlantı çubuğu (port, baud, Bağlan) ve sağında makine
durumu rozeti; altında sol panel | terminal, aralarında sürüklenebilir
bölücü. Eskiden sol panel kayan bir "dock" içindeydi: başlık çubuğu ve
yüzdürme düğmesi kalabalık yapıyordu, ölçekli ekranda (Windows %125-150)
iki kaydırma çubuğu çıkıyordu. Şimdi panel yalnızca dikeyde, gerekirse
kayıyor. Konum sol panelde büyük gösterildiği için alttaki durum çubuğu
kaldırıldı.

Menü satırı ve bağlantı çubuğu aynı zemindedir; ikisi tek bir başlık gibi
görünür. Menü satırının sağ üst köşesinde açık/koyu tema düğmesi var
(Ayarlar menüsünde de, Ctrl+Shift+T).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QStackedWidget, QSizePolicy, QSplitter, QToolBar, QToolButton,
                               QWidget)

from .. import PROTOCOL_URL
from ..config import MachineConfig, save_config
from ..controller import LOG_SYSTEM, LOG_WARN, PlotterController
from ..gcode.drawing import Group
from ..remote import RemoteServer, estimate_paths
from .about import AboutDialog
from .machine_dialog import firmware_notes
from .control_panel import ControlPanel
from .draw_panel import DrawPanel
from . import theme
from .icons import ON_ACCENT, app_icon, bind_icon
from .job_panel import JobPanel
from .live_view import LivePanel
from .terminal import TerminalWidget
from .theme import set_role, style_menu

BAUD_RATES = [9600, 19200, 38400, 57600, 115200]
MACHINE_PAGE, DRAW_PAGE = 0, 1

# streamer durumu (State.value) -> (rozet yazısı, rozet rengi)
STATE_PILL = {
    "bağlı değil": ("Bağlı değil", "off"),
    "hazır": ("Hazır", "ok"),
    "çalışıyor": ("Çalışıyor", "busy"),
    "duraklatıldı": ("Duraklatıldı", "warn"),
    "hata": ("Hata", "err"),
}


class AdaptiveSplitter(QSplitter):
    """3B görünüm ile terminal: yer yatıksa yan yana, değilse alt alta."""

    MIN_WIDE = 820            # bundan darda yan yana terminal satırları kırılıyor
    WIDER, NARROWER = 1.5, 1.3   # en/boy; iki eşik: sınırda ileri geri atlamasın

    def __init__(self) -> None:
        super().__init__(Qt.Vertical)
        self.setObjectName("lower_split")

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        now = self.orientation()
        limit = self.NARROWER if now == Qt.Horizontal else self.WIDER
        wide = self.width() >= self.MIN_WIDE and self.width() > limit * self.height()
        want = Qt.Horizontal if wide else Qt.Vertical
        if want != now:
            self.setOrientation(want)
            self.share()
            self.updateGeometry()                # en küçük boyut düzene göre değişir
        super().resizeEvent(event)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt adı)
        """Yan yanayken genişliklerin toplamını isteseydik pencere bir kez
        genişleyince daraltılamaz, alt alta düzene dönülemezdi."""
        hints = [w.minimumSizeHint().expandedTo(w.minimumSize())
                 for w in (self.widget(i) for i in range(self.count())) if not w.isHidden()]
        if not hints:
            return super().minimumSizeHint()
        heights = [h.height() for h in hints]
        beside = self.width() >= self.MIN_WIDE
        return QSize(max(h.width() for h in hints), max(heights) if beside else sum(heights))

    def share(self) -> None:
        """Yeri paylaştır; görünüme biraz daha fazla."""
        total = self.width() if self.orientation() == Qt.Horizontal else self.height()
        self.setSizes([round(total * 0.6), round(total * 0.4)])

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        if not event.spontaneous():              # simge durumundan dönüşte boyutlara dokunma
            self.share()


class MainWindow(QMainWindow):
    def __init__(self, cfg: MachineConfig, config_path: Path | None = None,
                 warnings: list[str] | None = None) -> None:
        super().__init__()
        self.cfg = cfg
        self.config_path = config_path
        self.setWindowTitle("XY Plotter Kontrol")
        self.setWindowIcon(app_icon())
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

        # Sağda: üstte dosya kartı, altta 3B görünüm + terminal (gönderim
        # sırasında ikisi de görünür). Aşama 4'te çizim ayrı sekmeye gelecek.
        self.terminal = TerminalWidget()
        self.job_panel = JobPanel(self.ctrl, cfg)
        right = QSplitter(Qt.Vertical)
        right.setObjectName("right_split")
        right.addWidget(self.job_panel)
        self.live_panel = LivePanel(self.ctrl, cfg)
        self.job_panel.program_changed.connect(self.live_panel.set_program)
        self.live_panel.close_requested.connect(self.toggle_live)
        self.live_panel.setVisible(theme.load_live_view())
        self.lower = AdaptiveSplitter()
        self.lower.addWidget(self.live_panel)
        self.lower.addWidget(self.terminal)
        self.lower.setCollapsible(0, False)
        self.lower.setCollapsible(1, False)
        right.addWidget(self.lower)
        right.setCollapsible(0, False)
        right.setCollapsible(1, False)
        right.setStretchFactor(0, 0)
        right.setStretchFactor(1, 1)

        # Sağ tarafın iki sayfası: Makine (dosya, 3B, terminal) ve Çizim.
        self.draw_panel = DrawPanel(cfg)
        self.draw_panel.ready.connect(self._drawing_ready)
        self.ctrl.job_started.connect(lambda *_: self.draw_panel.set_job_running(True))
        self.ctrl.job_finished.connect(lambda *_: self.draw_panel.set_job_running(False))
        self.pages = QStackedWidget()
        self.pages.addWidget(right)
        self.pages.addWidget(self.draw_panel)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(scroll)
        split.addWidget(self.pages)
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

        # Telefondan gönderme: sunucu ilk kez pencere açılınca başlar. Durum
        # sunucu thread'inden okunduğu için hazır bir sözlükte tutulur.
        self._remote_state = {"connected": False, "busy": False, "state": ""}
        m = cfg.motion
        self.remote = RemoteServer(
            (cfg.area.width_mm, cfg.area.height_mm),
            status=lambda: dict(self._remote_state),
            machine={"feed": m.feed_default, "feed_max": m.feed_max, "accel": m.accel_mm_s2,
                     "v0": m.start_speed_mm_s, "servo": cfg.pen.servo_wait_s,
                     "pen": cfg.pen.width_mm},
            estimate=lambda paths: estimate_paths(paths, cfg), parent=self)
        self.remote.drawing_received.connect(self._remote_drawing)
        self.remote.error.connect(lambda msg: self.terminal.append(LOG_WARN, msg))
        self._remote_dialog = None
        self.job_panel.image_requested.connect(self.open_image)
        self.draw_panel.image_requested.connect(self.open_image)
        self.job_panel.to_drawing.connect(self._to_drawing)
        self.job_panel.files_to_drawing.connect(self._files_to_drawing)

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
        # Dar pencerede sağdaki durum rozeti kırpılmasın: kutu küçülebilir.
        self.port_combo.setMinimumWidth(170)
        self.port_combo.setMaximumWidth(300)
        self.port_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.port_combo.setMinimumContentsLength(28)
        tb.addWidget(self.port_combo)
        refresh = QToolButton()
        bind_icon(refresh, "refresh-cw", 18)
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
        self.connect_btn.setMinimumWidth(120)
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

    def _action(self, menu, text: str, icon_name: str, slot, shortcut=None) -> QAction:
        act = QAction(text, self)
        bind_icon(act, icon_name, 16)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = style_menu(bar.addMenu("&Dosya"))
        self._action(file_menu, "G-code, SVG ya da resim aç…", "folder-open",
                     self._open_file, QKeySequence.Open)
        self._action(file_menu, "Çizime dosya ekle…", "file-plus", self._add_files, "Ctrl+Shift+O")
        self._action(file_menu, "Telefondan gönder…", "smartphone", self.open_remote, "Ctrl+M")
        file_menu.addSeparator()
        self._action(file_menu, "Çıkış", "log-out", self.close, QKeySequence.Quit)

        settings = style_menu(bar.addMenu("&Ayarlar"))
        self._action(settings, "Makine ayarları…", "file-cog", self.open_machine_settings)
        settings.addSeparator()
        self._action(settings, "Makine ayar dosyasını aç", "file-cog", self._open_config)
        self._action(settings, "Ayar klasörünü göster", "folder-open", self._open_config_dir)

        view = style_menu(bar.addMenu("&Görünüm"))
        self._action(view, "Makine", "house", lambda: self.show_page(MACHINE_PAGE), "Ctrl+1")
        self._action(view, "Çizim", "pencil", lambda: self.show_page(DRAW_PAGE), "Ctrl+2")
        view.addSeparator()
        self.live_action = self._action(view, "", "box", self.toggle_live, "Ctrl+3")
        self.theme_action = self._action(view, "", "moon", self.toggle_theme, "Ctrl+Shift+T")

        help_menu = style_menu(bar.addMenu("&Yardım"))
        self._action(help_menu, "Protokol dokümanı", "book-open",
                     lambda: QDesktopServices.openUrl(QUrl(PROTOCOL_URL)), "F1")
        self._action(help_menu, "Hakkında", "info", lambda: AboutDialog(self.cfg, self).exec())

        # Sağ üst köşe: sayfa seçici, 3B görünüm (küp) ve tema (ay = koyuya geç,
        # güneş = açığa geç)
        self.page_btns: list[QPushButton] = []
        for i, text in enumerate(("Makine", "Çizim")):
            b = QPushButton(text)
            b.setObjectName(f"page_{i}")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{text} sayfası (Ctrl+{i + 1})")
            set_role(b, "page")
            b.clicked.connect(lambda _=False, i=i: self.show_page(i))
            self.page_btns.append(b)
        self.live_btn = QToolButton()
        self.live_btn.setObjectName("live_toggle")
        self.live_btn.setIconSize(QSize(18, 18))
        self.live_btn.setCursor(Qt.PointingHandCursor)
        self.live_btn.setCheckable(True)
        bind_icon(self.live_btn, "box", 18)
        set_role(self.live_btn, "icon")
        self.live_btn.clicked.connect(self.toggle_live)
        self.theme_btn = QToolButton()
        self.theme_btn.setObjectName("theme_toggle")
        self.theme_btn.setIconSize(QSize(18, 18))
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        set_role(self.theme_btn, "icon")
        self.theme_btn.clicked.connect(self.toggle_theme)
        # Menü çubuğu kutunun sahibi olmuyor; referans tutulmazsa Python onu
        # (içindeki düğmelerle) siler.
        self.corner = corner = QWidget(self)
        row = QHBoxLayout(corner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for b in self.page_btns:
            row.addWidget(b)
        row.addSpacing(8)
        self.remote_btn = QToolButton()
        self.remote_btn.setObjectName("remote_open")
        self.remote_btn.setIconSize(QSize(18, 18))
        self.remote_btn.setCursor(Qt.PointingHandCursor)
        self.remote_btn.setToolTip("Telefondan gönder (Ctrl+M)")
        bind_icon(self.remote_btn, "smartphone", 18)
        set_role(self.remote_btn, "icon")
        self.remote_btn.clicked.connect(self.open_remote)
        row.addWidget(self.remote_btn)
        row.addWidget(self.live_btn)
        row.addWidget(self.theme_btn)
        bar.setCornerWidget(corner, Qt.TopRightCorner)
        self._show_theme()
        self._show_live()
        self.show_page(MACHINE_PAGE)

    # ------------------------------------------------------------ sayfalar
    def show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        for i, b in enumerate(self.page_btns):
            b.setChecked(i == index)
        self.live_btn.setEnabled(index == MACHINE_PAGE)      # 3B görünüm o sayfada

    def _open_file(self) -> None:
        self.show_page(MACHINE_PAGE)
        self.job_panel.open_dialog()

    def _add_files(self) -> None:
        self.show_page(DRAW_PAGE)
        self.draw_panel.open_files()

    def _to_drawing(self, text: str, name: str, offset, scale: float) -> None:
        if self.draw_panel.add_text(text, name, offset, scale):
            self.show_page(DRAW_PAGE)
            self.terminal.append(LOG_SYSTEM, f"{name} Çizim sayfasına parça olarak eklendi. "
                                             "Başka dosyalar da ekleyip 'Gönderime hazırla'ya basın.")

    def _files_to_drawing(self, paths) -> None:
        self.show_page(DRAW_PAGE)
        n = self.draw_panel.add_files(list(paths))
        if n:
            self.terminal.append(LOG_SYSTEM, f"{n} dosya Çizim sayfasına parça olarak eklendi.")

    def _drawing_ready(self, text: str, name: str) -> None:
        if self.job_panel.load_text(text, name):
            self.show_page(MACHINE_PAGE)

    # ------------------------------------------------------------ 3B görünüm
    def toggle_live(self) -> None:
        if self.pages.currentIndex() != MACHINE_PAGE:
            self.show_page(MACHINE_PAGE)                     # Ctrl+3 Çizim'deyken: önce göster
            if not self.live_panel.isHidden():
                return
        show = self.live_panel.isHidden()
        self.live_panel.setVisible(show)
        if show:
            self.lower.share()
        theme.save_live_view(show)
        self._show_live()

    def _show_live(self) -> None:
        on = not self.live_panel.isHidden()
        text = "3B görünümü kapat" if on else "3B görünümü aç"
        self.live_btn.setChecked(on)
        self.live_btn.setToolTip(f"{text}  (Ctrl+3)")
        self.live_action.setText(text)

    # ------------------------------------------------------------ tema
    def toggle_theme(self) -> None:
        new = theme.LIGHT if theme.current_name() == theme.DARK else theme.DARK
        theme.apply_theme(QApplication.instance(), new)
        theme.save_mode(new)
        self._show_theme()

    def _show_theme(self) -> None:
        dark = theme.current_name() == theme.DARK
        text = "Açık temaya geç" if dark else "Koyu temaya geç"
        bind_icon(self.theme_btn, "sun" if dark else "moon", 18)
        self.theme_btn.setToolTip(f"{text}  (Ctrl+Shift+T)")
        self.theme_action.setText(text)
        bind_icon(self.theme_action, "sun" if dark else "moon", 16)

    def showEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        super().showEvent(event)
        theme.set_title_bar_dark(self, theme.current_name() == theme.DARK)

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
            bind_icon(self.connect_btn, "unplug", 18)
            set_role(self.connect_btn, "")
        else:
            # Bağlı değilken "Bağlan" öne çıkar (sayfadaki tek mavi buton).
            self.connect_btn.setText("Bağlan")
            bind_icon(self.connect_btn, "plug", 18, ON_ACCENT)
            self.terminal.abandon_pending()          # cevap artık gelmeyecek
            set_role(self.connect_btn, "primary")
        self.port_combo.setEnabled(not connected)
        self.baud_combo.setEnabled(not connected)
        self.panel.set_enabled(connected)
        self.terminal.set_input_enabled(connected)
        self._show_state(self.ctrl.state.value if connected else "bağlı değil")

    def _show_state(self, state: str) -> None:
        self._remote_state = {"connected": self.ctrl.connected, "state": state,
                              "busy": state in ("çalışıyor", "duraklatıldı")}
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

    # ------------------------------------------------------------ makine ayarları
    def open_machine_settings(self) -> None:
        from .machine_dialog import MachineDialog
        d = MachineDialog(self.cfg, busy=self.ctrl.streamer.job_active, parent=self)
        if d.exec() != QDialog.Accepted or not d.apply():
            return
        try:
            path = save_config(self.cfg, self.config_path)
            self.terminal.append(LOG_SYSTEM, f"Makine ayarları kaydedildi: {path}")
        except OSError as e:
            self.terminal.append(LOG_WARN, f"Ayarlar kaydedilemedi: {e}")
        self.apply_machine()

    def apply_machine(self) -> None:
        """Alan ya da kalem değişti: onları önbellekte tutan görünümleri yenile."""
        a = self.cfg.area
        self.panel.show_area()
        self.draw_panel.canvas.reset_view()
        self.draw_panel._on_changed()                 # alan dışı şekiller kırmızı, süre yeniden
        canvas = self.live_panel.canvas
        canvas.cam.reset(canvas.cam.top)
        canvas._on_theme()                            # durağan katmanı baştan çiz
        self.job_panel.recheck()
        self.remote.area = (a.width_mm, a.height_mm)
        self.remote.machine["pen"] = self.cfg.pen.width_mm
        self.terminal.append(LOG_SYSTEM, f"Çalışma alanı {a.width_mm:g} × {a.height_mm:g} mm, "
                                         f"kenar payı {a.margin_mm:g} mm, "
                                         f"kalem {self.cfg.pen.width_mm:g} mm")
        for note in firmware_notes(a.width_mm, a.height_mm):
            self.terminal.append(LOG_WARN, note)

    # ------------------------------------------------------------ telefon
    def open_remote(self) -> None:
        from .remote_dialog import RemoteDialog       # segno sadece burada gerekiyor
        self.remote.start()
        if self._remote_dialog is None:
            self._remote_dialog = RemoteDialog(self.remote, self)
        self._remote_dialog.show()
        self._remote_dialog.raise_()
        self._remote_dialog.activateWindow()

    def open_image(self, path) -> None:
        """Resmi telefon sayfasının aynısında, bu bilgisayarın tarayıcısında aç:
        dönüşüm orada yapılır, çizim yine Çizim sayfasına gelir."""
        try:
            data = path.read_bytes()
            if not self.remote.start():
                return
            self.remote.offer_image(path.name, data)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Resim açılamadı", f"{path}\n\n{e}")
            return
        QDesktopServices.openUrl(QUrl(self.remote.local_url(image=True)))
        self.terminal.append(LOG_SYSTEM, f"Resim tarayıcıda açıldı: {path.name}. Çizgileri "
                                         "ayarlayıp 'Masaüstüne gönder'e basın; çizim Çizim "
                                         "sayfasına gelir.")

    def _remote_drawing(self, name: str, paths) -> None:
        self.draw_panel.add_shape(Group(tuple(tuple(p) for p in paths), name))
        self.show_page(DRAW_PAGE)
        self.terminal.append(LOG_SYSTEM, f"Telefondan / tarayıcıdan çizim geldi: {name} ({len(paths)} yol). "
                                         "Çizim sayfasında kontrol edip 'Gönderime hazırla'ya "
                                         "basın.")
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        self.remote.stop()
        self.ctrl.disconnect()
        super().closeEvent(event)
