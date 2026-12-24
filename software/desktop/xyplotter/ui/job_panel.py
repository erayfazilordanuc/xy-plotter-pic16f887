"""
ui/job_panel.py - "Dosya" kartı: G-code dosyası açma, kontrol, gönderme.

Akış:
  1. Aç (ya da dosyayı karta sürükle) -> gcode.load_program dosyayı okur,
     firmware biçimine çevirir ve kontrol eder. Özet (satır, tahmini süre,
     kapladığı alan) ve sorun listesi gösterilir.
  2. Hata yoksa Gönder etkin olur. Firmware'in de reddedeceği hatalar
     varsa (alan dışı, bilinmeyen komut) "Yine de gönder" çıkar: firmware o
     satırda ERR verir, gönderim durur, kalem kalkar. Gerçek bir ERR'de
     durmayı denemenin yolu bu.
  3. Gönderim sırasında: ilerleme, sıradaki satır (dosyadaki numarasıyla),
     geçen ve kalan süre. Kalan süre tahmini, o ana kadarki gerçek hız ile
     düzeltilir (Proteus ya da yavaş bir bağlantıda tahmin şaşmasın diye).
  4. Duraklat / Devam / Durdur. Bittiğinde sonuç kartta kalır.
  5. Kapat (x) dosyayı karttan kaldırır. Birkaç dosyayı üst üste koymak için
     "Çizime ekle": dosya Çizim sayfasına parça olarak gider (birden çok dosya
     karta bırakılırsa hepsi oraya gider), birleşik çizim oradan gelir.

Arayüz yalnızca controller'ı çağırır; dosya okuma mantığı gcode/program.py'de.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QSplitter, QToolButton, QVBoxLayout, QWidget)

from ..config import MachineConfig
from ..controller import PlotterController
from ..gcode.program import (ERROR, INFO, WARNING, Program, describe_time, frame_lines,
                             load_program)
from ..streamer import JobResult, State
from . import theme
from .icons import ON_ACCENT, bind_icon, icon
from .position_dialog import apply_choice, ask_position
from .theme import set_role

# Resimler tarayıcıda (telefon sayfasının aynısı) çizgiye çevrilir: image_requested
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")
_IMG = " ".join("*" + e for e in IMAGE_EXTS)
FILE_FILTER = (f"Çizim dosyaları (*.gcode *.nc *.ngc *.gc *.g *.txt *.svg {_IMG});;"
               f"G-code (*.gcode *.nc *.ngc *.gc *.g *.txt);;SVG (*.svg);;Resim ({_IMG});;"
               "Tüm dosyalar (*)")
MAX_ISSUES_SHOWN = 200          # çok bozuk dosyada liste binlerce satır olmasın
ISSUE_ROWS_VISIBLE = 3          # liste en çok bu kadar satır boyu; fazlası kaydırılır
EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"
EMPTY_TEXT = "G-code ya da SVG dosyası açın, isterseniz buraya sürükleyin"


def _clock(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class JobPanel(QWidget):
    program_changed = Signal(object)         # Program: dosya açıldı / yeniden okundu
    image_requested = Signal(object)         # Path: resim seçildi, tarayıcıda çizgiye çevrilecek
    to_drawing = Signal(str, str, object, float)   # (metin, ad, offset, scale): Çizim sayfasına parça
    files_to_drawing = Signal(object)        # [Path]: birden çok dosya bırakıldı, Çizim sayfasına

    def __init__(self, ctrl: PlotterController, cfg: MachineConfig, parent=None) -> None:
        super().__init__(parent)
        self.ctrl = ctrl
        self.cfg = cfg
        self.path: Optional[Path] = None
        self._text = ""                            # diskte olmayan G-code (Çizim sayfası)
        self._source = ""                          # son okunan metin (kaydırılmamış)
        #: Çizimi kağıtta kaydırma (mm), "Yerleştir" ile seçilir. Dosya değişmez,
        #: okurken uygulanır; yeniden okuma ve gönderimde korunur, yeni dosyada sıfırlanır.
        self.offset: tuple[float, float] = (0.0, 0.0)
        self.scale = 1.0                           # "Yerleştir" > Boyut; offset gibi korunur
        self.program: Optional[Program] = None
        self._sending: Optional[Program] = None    # gönderilen sürüm (başlarken yeniden okunur)
        self._done = 0
        self._active_s = 0.0                       # duraklatmalar hariç geçen süre
        self._home_s = 0.0                         # süresi bilinmeyen G28'in bittiği an
        self._line_s = 0.0                         # son satırın bittiği an
        self._run_since: Optional[float] = None
        self.setAcceptDrops(True)

        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 12, 12)
        lay.setSpacing(8)

        # --- başlık: DOSYA  ad.gcode            [yenile] [Aç]
        head = QHBoxLayout()
        title = QLabel("DOSYA")
        set_role(title, "section")
        head.addWidget(title)
        head.addSpacing(8)
        self.lbl_name = QLabel(EMPTY_TEXT)
        set_role(self.lbl_name, "muted")
        self.lbl_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.addWidget(self.lbl_name, 1)
        self.btn_to_draw = QToolButton()
        self.btn_to_draw.setObjectName("job_to_draw")
        bind_icon(self.btn_to_draw, "layers", 18)
        self.btn_to_draw.setToolTip("Çizime ekle: bu dosyayı Çizim sayfasına parça olarak koy. "
                                    "Orada başka dosyalarla üst üste yerleştirip taşıyabilir, "
                                    "boyutlandırabilir, silebilirsiniz")
        set_role(self.btn_to_draw, "icon")
        self.btn_to_draw.clicked.connect(self.send_to_drawing)
        head.addWidget(self.btn_to_draw)
        self.btn_reload = QToolButton()
        self.btn_reload.setObjectName("job_reload")
        bind_icon(self.btn_reload, "rotate-ccw", 18)
        self.btn_reload.setToolTip("Dosyayı yeniden oku (başka programda değiştirdiyseniz)")
        set_role(self.btn_reload, "icon")
        self.btn_reload.clicked.connect(self.reload)
        head.addWidget(self.btn_reload)
        self.btn_close = QToolButton()
        self.btn_close.setObjectName("job_close")
        bind_icon(self.btn_close, "x", 18)
        self.btn_close.setToolTip("Dosyayı kapat (karttan kaldır; dosyanın kendisi silinmez)")
        set_role(self.btn_close, "icon")
        self.btn_close.clicked.connect(self.close_file)
        head.addWidget(self.btn_close)
        self.btn_open = QPushButton("Aç")
        self.btn_open.setObjectName("job_open")
        bind_icon(self.btn_open, "folder-open", 18)
        self.btn_open.setIconSize(QSize(18, 18))
        self.btn_open.setToolTip("G-code ya da SVG dosyası aç (Ctrl+O)")
        self.btn_open.clicked.connect(self.open_dialog)
        head.addWidget(self.btn_open)
        lay.addLayout(head)

        # --- özet çipleri
        self.summary = QHBoxLayout()
        self.summary.setSpacing(6)
        self.chips: list[QLabel] = []
        self.summary.addStretch(1)
        lay.addLayout(self.summary)

        # --- sorunlar
        self.issues = QListWidget()
        self.issues.setObjectName("issues")
        self.issues.setFocusPolicy(Qt.NoFocus)
        self.issues.setWordWrap(True)
        lay.addWidget(self.issues)

        # --- ilerleme
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        lay.addWidget(self.progress)
        self.lbl_progress = QLabel("")
        set_role(self.lbl_progress, "muted")
        self.lbl_progress.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.lbl_progress)
        # Boşken yer kaplamasın (yoksa sorun listesiyle düğmeler arasında boşluk kalıyor).
        self.lbl_progress.setVisible(False)

        # --- düğmeler                       sonuç yazısı
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_send = QPushButton("Gönder")
        self.btn_send.setObjectName("job_send")
        bind_icon(self.btn_send, "play", 18, ON_ACCENT)
        self.btn_send.setIconSize(QSize(18, 18))
        set_role(self.btn_send, "primary")
        self.btn_send.clicked.connect(lambda: self._send_clicked(force=False))
        self.btn_frame = QPushButton("Çerçeveyi gez")
        self.btn_frame.setObjectName("job_frame")
        bind_icon(self.btn_frame, "scan", 18)
        self.btn_frame.setIconSize(QSize(18, 18))
        self.btn_frame.setToolTip("Kalem kalkık, çizimin (kalemin kağıda değeceği yerlerin) "
                                  "kapladığı dikdörtgenin köşelerini gezer. "
                                  "Göndermeden önce kağıt doğru yerde mi, makine bir yere "
                                  "çarpıyor mu görün. Durdur ile kesilebilir.")
        self.btn_frame.clicked.connect(self._trace_frame)
        self.btn_place = QPushButton("Yerleştir")
        self.btn_place.setObjectName("job_place")
        bind_icon(self.btn_place, "move", 18)
        self.btn_place.setIconSize(QSize(18, 18))
        self.btn_place.setToolTip("Çizimin kağıtta nereye geleceğini seçin: hazır konumlar, "
                                  "X/Y ya da fareyle sürükleme; Boyut ile büyütüp küçültme. Kenar payının içinde kalır")
        self.btn_place.clicked.connect(self.place_dialog)
        self.btn_pause = QPushButton("Duraklat")
        self.btn_pause.setObjectName("job_pause")
        bind_icon(self.btn_pause, "pause", 18)
        self.btn_pause.setIconSize(QSize(18, 18))
        self.btn_pause.setToolTip("Çalışan satır bitince durur. Duraklatınca elle komut ve jog "
                                  "serbest; devam edince kalem ve konum geri getirilir.")
        self.btn_pause.clicked.connect(self._pause_or_resume)
        self.btn_stop = QPushButton("Durdur")
        self.btn_stop.setObjectName("job_stop")
        bind_icon(self.btn_stop, "square", 18)
        self.btn_stop.setIconSize(QSize(18, 18))
        self.btn_stop.setToolTip("Kalan satırlar silinir, çalışan satır bitince kalem kalkar (M5)")
        set_role(self.btn_stop, "danger")
        self.btn_stop.clicked.connect(self.ctrl.stop_job)
        self.btn_force = QPushButton("Yine de gönder…")
        self.btn_force.setObjectName("job_force")
        set_role(self.btn_force, "link")
        self.btn_force.setToolTip("Firmware hatalı satırda ERR verip durur; ERR'de durmayı "
                                  "denemek için")
        self.btn_force.clicked.connect(self._confirm_force)
        for b in (self.btn_send, self.btn_place, self.btn_frame, self.btn_pause, self.btn_stop,
                  self.btn_force):
            row.addWidget(b)
        row.addStretch(1)
        self.lbl_result = QLabel("")
        self.lbl_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.lbl_result)
        lay.addLayout(row)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 12, 12, 0)
        outer.addWidget(card)

        self._tick = QTimer(self)
        self._tick.setInterval(500)
        self._tick.timeout.connect(self._update_progress_text)

        self._after_position: Optional[bool] = None   # konum bilinince gönder (değeri: force)
        ctrl.line_done.connect(self._on_line_done)
        ctrl.connection_changed.connect(lambda *_: (self._forget_send(), self._update_buttons()))
        ctrl.state_changed.connect(self._on_state)
        ctrl.job_started.connect(self._on_started)
        ctrl.job_progress.connect(self._on_progress)
        ctrl.job_finished.connect(self._on_finished)
        self._result_tone = "ok_text"              # sonuç yazısının renk adı (temaya göre)
        theme.signals.changed.connect(lambda *_: self._on_theme())
        self._show_program()

    # ============================================================ dosya
    def open_dialog(self) -> None:
        if self.ctrl.streamer.job_active:
            return
        settings = theme.app_settings()
        start = settings.value("job/last_dir", "")
        if not Path(str(start)).is_dir():        # silinmiş klasör (exe'nin geçici klasörü de öyle)
            start = ""
        if not start and EXAMPLES_DIR.is_dir():
            start = str(EXAMPLES_DIR)
        path, _ = QFileDialog.getOpenFileName(self, "G-code, SVG ya da resim aç", start,
                                              FILE_FILTER)
        if path:
            settings.setValue("job/last_dir", str(Path(path).parent))
            self.open_path(Path(path))

    def open_path(self, path: Path) -> bool:
        """Seçilen ya da sürüklenen dosya: SVG önce ayar penceresinden geçer,
        resim tarayıcıdaki dönüştürme sayfasına gider."""
        if path.suffix.lower() in IMAGE_EXTS:
            self.image_requested.emit(path)
            return True
        if path.suffix.lower() != ".svg":
            return self.load_file(path)
        from .svg_dialog import open_svg          # yalnızca gerekince yükle
        text = open_svg(path, self.cfg, self.window())
        return text is not None and self.load_text(text, path.name)

    def load_file(self, path: Path) -> bool:
        try:
            # Başka programların dosyalarında Türkçe yorum ya da Windows-1254
            # olabilir: yorumlar atılacağı için çözülemeyen bayt sorun değil.
            text = path.read_bytes().decode("utf-8", errors="replace")
        except OSError as exc:
            QMessageBox.warning(self, "Dosya açılamadı", f"{path}\n\n{exc}")
            return False
        if path != self.path:
            self.offset = (0.0, 0.0)              # başka dosya: eski kaydırma ona ait değil
            self.scale = 1.0
        self.path, self._text = path, ""
        return self._load(text, path.name)

    def load_text(self, text: str, name: str) -> bool:
        """Diskte olmayan G-code (Çizim sayfasından). Dosyayla aynı yoldan geçer."""
        if self.ctrl.streamer.job_active:
            return False
        self.path, self._text = None, text
        self.offset = (0.0, 0.0)
        self.scale = 1.0
        return self._load(text, name)

    def _load(self, text: str, name: str) -> bool:
        self._after_position = None               # başka dosya: bekleyen gönderim geçersiz
        self._source = text
        self.program = load_program(text, self.cfg, self.ctrl.planned, name=name,
                                    offset=self.offset, scale=self.scale)
        self.lbl_result.setText("")
        self._done = 0
        self._show_program()
        self.program_changed.emit(self.program)
        return True

    def close_file(self) -> None:
        """Dosyayı karttan kaldır (diskteki dosyaya dokunmaz)."""
        if self.program is None or self.ctrl.streamer.job_active:
            return
        self._after_position = None
        self.path, self._text, self._source = None, "", ""
        self.offset, self.scale = (0.0, 0.0), 1.0
        self.program = None
        self._done = 0
        self.lbl_result.setText("")
        self.lbl_name.setText(EMPTY_TEXT)
        self.lbl_name.setToolTip("")
        self._show_program()
        self.program_changed.emit(None)

    def send_to_drawing(self) -> None:
        """Açık dosyayı (Yerleştir'deki yeri ve boyuyla) Çizim sayfasına parça olarak ver."""
        if self.program is not None:
            self.to_drawing.emit(self._source, self.program.name, self.offset, self.scale)

    def recheck(self) -> None:
        """Makine ayarları değişti: açık programı yeni alana göre yeniden kontrol et."""
        if self.program is None or self.ctrl.streamer.job_active:
            return
        if self.path is not None:
            self.load_file(self.path)
        else:
            self._load(self._text, self.program.name)

    def reload(self) -> None:
        if self.path is not None and not self.ctrl.streamer.job_active:
            self.load_file(self.path)

    def place_dialog(self) -> None:
        """"Yerleştir": çizimin kağıttaki yerini seç."""
        if self.program is None or self.ctrl.streamer.job_active:
            return
        from .place_dialog import ask_offset      # yalnızca gerekince yükle
        res = ask_offset(self._source, self.program.name, self.cfg, self.offset, self.window(),
                         scale=self.scale)
        if res is not None:
            self.set_offset(*res)

    def set_offset(self, dx: float, dy: float, scale: Optional[float] = None) -> None:
        """Çizimi dosyadaki yerinden (dx, dy) mm kaydırıp (ve scale ile ölçekleyip)
        yeniden kontrol et."""
        if self.program is None or self.ctrl.streamer.job_active:
            return
        self.offset = (dx, dy)
        if scale is not None:
            self.scale = scale
        self._load(self._source, self.program.name)

    # Sürükle-bırak
    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        urls = event.mimeData().urls()
        if urls and all(u.isLocalFile() for u in urls) and not self.ctrl.streamer.job_active:
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 (Qt adı)
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()]
        event.acceptProposedAction()
        # Pencere, sürükle-bırak bittikten sonra açılsın: yoksa dosyayı bırakan
        # program (Dosya Gezgini) pencere kapanana kadar kilitli kalır. Birden çok
        # dosya tek kartta durmaz: üst üste konsunlar diye Çizim sayfasına gider.
        if len(paths) == 1:
            QTimer.singleShot(0, lambda: self.open_path(paths[0]))
        else:
            QTimer.singleShot(0, lambda: self.files_to_drawing.emit(paths))

    # ============================================================ gönderim
    def send(self, force: bool = False) -> bool:
        if self.program is None or self.ctrl.streamer.job_active:
            return False
        # Başlarken yeniden oku: makinenin şimdiki konumu ilk hareketin süresini
        # ve "konum biliniyor mu" kontrolünü etkiliyor; dosya da değişmiş olabilir.
        loaded = (self.load_file(self.path) if self.path is not None
                  else self._load(self._text, self.program.name))
        if not loaded:
            return False
        return self.ctrl.start_job(self.program, force=force)

    def _send_clicked(self, force: bool) -> None:
        """Gönder düğmesi. Konum bilinmiyorsa ve dosya G28 ile başlamıyorsa önce
        konumu sor; G28/G92 başarıyla bitince gönderimi başlat."""
        p, s = self.program, self.ctrl.streamer
        if (p is None or p.homes_first or self.ctrl.planned.position_known
                or s.inflight is not None or s.pending_manual):
            self.send(force)                      # başka engel varsa controller söyler
            return
        choice = ask_position(self.cfg, for_send=True, parent=self.window())
        # Pencere açıkken bağlantı kopmuş ya da dosya değişmiş olabilir.
        if choice is None or self.program is not p or not self.ctrl.connected:
            return
        self._after_position = force
        self._set_progress_text("Konum belirleniyor; bitince gönderim başlayacak")
        self._fit_later()
        if not apply_choice(self.ctrl, choice):
            self._forget_send()

    def trace_frame(self) -> bool:
        """Açık dosyanın kapladığı alanı kalem kalkıkken gez (küçük bir iş olarak:
        ilerleme, Duraklat ve Durdur aynen çalışır)."""
        p = self.program
        if p is None or not p.bbox or self.ctrl.streamer.job_active:
            return False
        if not self.ctrl.planned.position_known:
            # Konum bilinmeden gezmek anlamsız: çerçeve kağıdın değil, kalemin
            # rastgele durduğu yere göre olurdu (ve alan dışına taşabilirdi).
            QMessageBox.information(
                self, "Konum bilinmiyor",
                "Çerçeveyi gezmeden önce konumu belirleyin: Sıfırla (G28) ya da kalemi "
                "kağıdın sol alt köşesine getirip 'Konumu tanımla' (G92).")
            return False
        # Mürekkebin düşeceği alan; kalemsiz dosyada (yalnız boşta hareket) tüm hareketler.
        text = "\n".join(frame_lines(p.ink_bbox or p.bbox, self.cfg.jog.feed_mm_min))
        frame = load_program(text, self.cfg, self.ctrl.planned, name=f"Çerçeve: {p.name}")
        return frame.ok and self.ctrl.start_job(frame)

    def _trace_frame(self) -> None:
        self.trace_frame()

    def _forget_send(self) -> None:
        if self._after_position is not None:
            self._after_position = None
            self._set_progress_text("")

    def _on_line_done(self, item, reply) -> None:
        """Konum komutu (G28/G92) bittiyse bekleyen gönderimi başlat."""
        if self._after_position is None or not item.line.startswith(("G28", "G92")):
            return
        force = self._after_position
        self._forget_send()
        if reply.ok:
            # Cevap işlenirken değil, hemen ardından: kuyruk o sırada hâlâ meşgul.
            QTimer.singleShot(0, lambda: self.send(force))

    def _confirm_force(self) -> None:
        if self.program is None or not self.program.sendable_anyway:
            return
        first = self.program.errors[0]
        ans = QMessageBox.question(
            self, "Hatalı dosyayı gönder",
            f"Dosyada {len(self.program.errors)} hata var (ilki satır {first.line_no}: "
            f"{first.message}).\n\nFirmware o satıra gelince ERR verecek ve gönderim orada "
            "duracak, kalem kalkacak. Hatalı satır çalışmaz, makine alan dışına gitmez.\n\n"
            "Göndermek istiyor musunuz?")
        if ans == QMessageBox.Yes:
            self._send_clicked(force=True)

    def _pause_or_resume(self) -> None:
        if self.ctrl.streamer.paused:
            self.ctrl.resume_job()
        else:
            self.ctrl.pause_job()

    # ============================================================ görünüm
    def _set_chips(self, chips: list[tuple[str, str, str]]) -> None:
        for c in self.chips:
            # deleteLater tek başına yetmiyor: aynı olay içinde dosya iki kez
            # okununca (send) eski çipler silinene kadar yanlarında duruyordu.
            self.summary.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self.chips = []
        for text, role, tip in chips:
            lbl = QLabel(text)
            set_role(lbl, role)
            lbl.setToolTip(tip)
            self.summary.insertWidget(len(self.chips), lbl)
            self.chips.append(lbl)

    def _show_program(self) -> None:
        p = self.program
        self.issues.clear()
        if p is None:
            self._set_chips([])
            self.issues.hide()
            self.progress.setValue(0)
            self.progress.hide()
            self._set_progress_text("Örnek dosyalar: software/desktop/examples/")
            self._update_buttons()
            self._fit_later()
            return
        self.lbl_name.setText(p.name)
        self.lbl_name.setToolTip(str(self.path) if self.path else "")
        chips = [(f"{len(p.lines)} satır", "chip", "Firmware'e gidecek satır sayısı"),
                 (f"~{p.describe_total()}", "chip",
                  "Tahmini süre: firmware'in hız ve ivme hesabıyla (seri hat hariç)."
                  + (" G28'in süresi taşıyıcının o anki yerine bağlı, önceden bilinemez "
                     f"(en çok ~{describe_time(p.times[p.uncertain[0]])})" if p.uncertain else ""))]
        if p.bbox:
            x0, y0, x1, y1 = p.bbox
            chips.append((f"X {x0:.0f}–{x1:.0f} · Y {y0:.0f}–{y1:.0f} mm", "chip",
                          f"Hareketlerin kapladığı alan: X {x0:g}–{x1:g}, Y {y0:g}–{y1:g} mm"))
        if self.offset != (0.0, 0.0):
            dx, dy = self.offset
            chips.append((f"kaydırıldı X {dx:+g} · Y {dy:+g}", "chip",
                          "Yerleştir ile seçildi: dosya değişmedi, çizim kağıtta bu kadar "
                          "kaydırılarak gönderilecek"))
        if self.scale != 1.0:
            chips.append((f"boyut %{self.scale * 100:.0f}", "chip",
                          "Yerleştir ile seçildi: dosya değişmedi, çizim bu boyda gönderilecek"))
        if p.draw_mm:
            chips.append((f"çizgi {p.draw_mm / 1000:.2f} m" if p.draw_mm >= 1000
                          else f"çizgi {p.draw_mm:.0f} mm", "chip", "Kalem aşağıdayken gidilen yol"))
        if p.errors:
            chips.append((f"{len(p.errors)} hata", "chip-err", "Hata varken gönderilmez"))
        if p.warnings:
            chips.append((f"{len(p.warnings)} uyarı", "chip-warn",
                          "Satır değiştirildi ya da atlandı; listeye bakın"))
        if p.ok and not p.warnings:
            chips.append(("gönderilmeye hazır", "chip-ok", ""))
        self._set_chips(chips)

        c = theme.current()
        look = {ERROR: ("circle-x", c.err_text), WARNING: ("triangle-alert", c.warn_text),
                INFO: ("info", c.muted)}
        for issue in p.issues[:MAX_ISSUES_SHOWN]:
            where = f"Satır {issue.line_no}" if issue.line_no else "Dosya"
            more = f"  (×{issue.count}, ilki burada)" if issue.count > 1 else ""
            item = QListWidgetItem(f"{where}: {issue.message}{more}")
            name, color = look[issue.level]
            item.setIcon(icon(name, color, 16))
            self.issues.addItem(item)
        if len(p.issues) > MAX_ISSUES_SHOWN:
            self.issues.addItem(f"… ve {len(p.issues) - MAX_ISSUES_SHOWN} sorun daha")
        self.issues.setVisible(bool(p.issues))
        self._size_issue_list()
        if not self.ctrl.streamer.job_active:
            self.progress.hide()
            self._set_progress_text("")
        self._update_buttons()
        self._fit_later()

    def _set_progress_text(self, text: str) -> None:
        self.lbl_progress.setText(text)
        self.lbl_progress.setVisible(bool(text))

    def _size_issue_list(self) -> None:
        # Tek uyarı için koca bir kutu boş durmasın, çok uyarıda da terminali
        # ezmesin: satır sayısı kadar, en çok ISSUE_ROWS_VISIBLE satır.
        rows = min(self.issues.count(), ISSUE_ROWS_VISIBLE)
        if rows == 0:
            return
        h = sum(max(self.issues.sizeHintForRow(i), 20) for i in range(rows))
        self.issues.setFixedHeight(h + 2 * self.issues.frameWidth() + 6)

    def _fit_later(self) -> None:
        # Düzen yeni içeriğe göre hesaplandıktan sonra boyutla.
        QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        """Kartı içeriği kadar uzat ya da kısalt; kalan yer terminalin.

        Kart bir QSplitter içinde. Splitter, içerik sonradan büyüyünce (ilerleme
        çubuğu, sorun listesi) kartı kendiliğinden büyütmüyor ve düğmeler
        eziliyordu. Kullanıcı ayırıcıyı sürükleyebilir; içerik değişince yine
        içeriğe göre ayarlanır.
        """
        split = self.parentWidget()
        if not isinstance(split, QSplitter):
            return
        sizes = split.sizes()
        if len(sizes) != 2 or sum(sizes) <= 0:
            return
        need = self.sizeHint().height()
        total = sum(sizes)
        top = min(need, total - split.widget(1).minimumSizeHint().height())
        if top > 0 and top != sizes[0]:
            split.setSizes([top, total - top])

    def _update_buttons(self) -> None:
        connected = self.ctrl.connected
        active = self.ctrl.streamer.job_active
        p = self.program
        self.btn_open.setEnabled(not active)
        self.btn_reload.setEnabled(not active and self.path is not None)
        self.btn_reload.setVisible(self.path is not None)
        self.btn_close.setVisible(p is not None)
        self.btn_close.setEnabled(not active)
        self.btn_to_draw.setVisible(p is not None)
        self.btn_send.setVisible(not active)
        self.btn_send.setEnabled(connected and p is not None and p.ok)
        self.btn_send.setToolTip("" if connected else "Önce bağlanın")
        self.btn_place.setVisible(not active and p is not None and bool(p.bbox))
        self.btn_frame.setVisible(not active and p is not None and bool(p.bbox))
        self.btn_frame.setEnabled(connected and p is not None and p.ok)
        self.btn_force.setVisible(not active and p is not None and p.sendable_anyway)
        self.btn_force.setEnabled(connected)
        self.btn_pause.setVisible(active)
        self.btn_stop.setVisible(active)
        paused = self.ctrl.streamer.paused
        self.btn_pause.setText("Devam" if paused else "Duraklat")
        bind_icon(self.btn_pause, "play" if paused else "pause", 18)

    # ============================================================ olaylar
    def _on_started(self, program: Program) -> None:
        self._sending = program
        self._done = 0
        self._active_s = self._home_s = self._line_s = 0.0
        self._run_since = time.monotonic()
        self.progress.setRange(0, max(1, len(program.lines)))
        self.progress.setValue(0)
        self.progress.show()
        self.issues.hide()                 # gönderilirken yer 3B görünüm ve terminalin
        self.lbl_result.setText("")
        self._tick.start()
        self._update_progress_text()
        self._update_buttons()
        self._fit_later()

    def _on_state(self, state: str) -> None:
        now = time.monotonic()
        if state == State.PAUSED.value and self._run_since is not None:
            self._active_s += now - self._run_since
            self._run_since = None
        elif state != State.PAUSED.value and self._run_since is None and self.ctrl.streamer.job_active:
            self._run_since = now
        self._update_buttons()
        self._update_progress_text()

    def _active_elapsed(self) -> float:
        extra = time.monotonic() - self._run_since if self._run_since is not None else 0.0
        return self._active_s + extra

    def _on_progress(self, done: int, total: int) -> None:
        self._line_s = self._active_elapsed()
        if self._sending is not None and (done - 1) in self._sending.uncertain:
            self._home_s = self._line_s             # buraya kadarki süre hız ölçümüne girmez
        self._done = done
        self.progress.setValue(done)
        self._update_progress_text()

    def _remaining(self, p: Program, done: int) -> tuple[float, bool]:
        """(kalan süre, süresi bilinmeyen G28 daha bitmedi mi)"""
        est_done = p.time_before(done)
        homing = any(i >= done for i in p.uncertain)
        # Gerçek hız tahminden farklıysa (seri hat, Proteus) kalan süreyi düzelt.
        # Oran yalnızca BİTEN satırlardan ölçülür: süren satırın geçen kısmı da
        # katılırsa uzun bir çizgide kalan süre azalacağına artıyordu.
        factor = (min(max((self._line_s - self._home_s) / est_done, 0.5), 3.0)
                  if est_done > 3 and not homing else 1.0)
        left = (p.total_time - est_done) * factor
        if done < len(p.lines) and done not in p.uncertain:
            left -= min(self._active_elapsed() - self._line_s, p.times[done] * factor)
        return max(left, 0.0), homing

    def _update_progress_text(self) -> None:
        p = self._sending
        if p is None or not self.ctrl.streamer.job_active:
            return
        done, total = self._done, len(p.lines)
        elapsed = self._active_elapsed()
        left, homing = self._remaining(p, done)
        nxt = min(done, total - 1)
        src = p.source_lines[nxt] if total else 0
        where = f"dosyada {src}. satır" if src else "eklenen satır"
        state = "  ·  DURAKLATILDI" if self.ctrl.streamer.paused else ""
        self._set_progress_text(
            f"{done} / {total} satır  ·  sıradaki: {p.lines[nxt]} ({where})  ·  "
            f"geçen {_clock(elapsed)}  ·  kalan ~{_clock(left)}{' + G28' if homing else ''}{state}")

    def _on_theme(self) -> None:
        self._show_program()                       # sorun ikonlarının rengi
        self._color_result()

    def _color_result(self) -> None:
        color = getattr(theme.current(), self._result_tone)
        self.lbl_result.setStyleSheet(f"color: {color}; font-weight: 600;")

    def _on_finished(self, result: JobResult) -> None:
        self._tick.stop()
        elapsed = self._active_elapsed()
        self._run_since = None
        if result.status == "done":
            text, color = f"✓ Bitti — {_clock(elapsed)}", "ok_text"
            self.progress.setValue(self.progress.maximum())
        elif result.status == "stopped":
            text, color = f"■ Durduruldu ({result.done}/{result.total})", "warn_text"
        elif result.status == "error" and result.item is not None:
            src = self.ctrl.job_source_line(result.item.index)
            code = result.reply.code if result.reply else "?"
            text, color = f"✗ Satır {src}: ERR {code} — gönderim durdu, kalem kalktı", "err_text"
        elif result.status == "timeout":
            text, color = "✗ Zaman aşımı — gönderim durdu", "err_text"
        else:
            text, color = "✗ Yarıda kaldı (bağlantı / kart)", "err_text"
        self.lbl_result.setText(text)
        self._result_tone = color
        self._color_result()
        self._set_progress_text(f"{result.done} / {result.total} satır  ·  {_clock(elapsed)}")
        self.issues.setVisible(self.issues.count() > 0)
        self._update_buttons()
        self._fit_later()
