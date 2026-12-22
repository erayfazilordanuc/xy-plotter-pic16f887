"""
controller.py - arayüz ile alt katmanlar arasındaki köprü (Qt).

Görevleri:
  * Bağlantıyı açar/kapatır (gerçek seri port ya da sanal cihaz).
  * Taşıyıcının thread'inden gelen baytları Qt sinyaliyle ana thread'e taşır.
    Satıra bölme, echo ayıklama ve kuyruk (streamer) hep ana thread'de
    çalışır; böylece kilit gerekmez. Yük çok küçük: 9600 baud = ~1 KB/s.
  * Makinenin durumunu (konum, F, kalem) takip eder:
      confirmed : firmware'in "ok" dediği komutlara göre bilinen durum
      planned   : kuyruktaki komutlar da bittiğinde olacak durum (jog hedefi
                  için; arka arkaya basılan jog'lar doğru hedefe gitsin)
  * Her satırın zaman aşımını, satırın tahmini süresinden hesaplar.
  * Jog hedefini hesaplar ve çalışma alanı dışına çıkmasını engeller.
  * Dosya gönderimini (iş) başlatır, duraklatır, sürdürür, durdurur.
    Gönderim sürerken elle komut gönderilmez (çizimin ortasına satır
    girmesin); duraklatınca elle komut ve jog serbesttir, devam edince
    kalem ve konum dosyanın beklediği hale getirilir (gcode.resume_lines).

Arayüz yalnızca bu sınıfın metotlarını çağırır ve sinyallerini dinler.
"""
from __future__ import annotations

import time
from dataclasses import replace
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal

from . import protocol
from .config import MachineConfig
from .gcode import (GCodeSyntaxError, MachineState, Program, apply, clamp_feed, command_time,
                    describe_time, parse_line, quantize, resume_lines, serial_time)
from .streamer import Item, JobResult, Source, State, Streamer
from .transport import (MOCK_PORT_NAME, MockTransport, SerialTransport, Transport,
                        list_serial_ports)

# Terminal kayıt türleri (arayüz renklendirir)
LOG_SENT, LOG_ECHO, LOG_INFO, LOG_OK, LOG_ERR = "sent", "echo", "info", "ok", "err"
LOG_DEVICE, LOG_SYSTEM, LOG_WARN, LOG_ERROR = "device", "system", "warn", "error"

POLL_MS = 100            # zaman aşımı kontrol aralığı
BOOT_GRACE_S = 3.0       # bağlanınca kartın açılması için tanınan süre (Arduino Uno resetlenir)
# Elle harekette kuyruk sınırı: çalışan komut + en fazla bu kadar bekleyen.
# Sınırsız olunca uzun bir komut (G28 ~30 s) sürerken basılan her jog birikiyor,
# komut bitince hepsi arka arkaya çalışıyordu: makine "gecikmeli" görünüyordu.
JOG_QUEUE_MAX = 1


class PlotterController(QObject):
    # --- arayüze giden sinyaller ---
    log = Signal(str, str)                   # (tür, metin)
    connection_changed = Signal(bool, str)   # (bağlı mı, port adı ya da kopma sebebi)
    state_changed = Signal(str)              # streamer durumu (State.value)
    machine_changed = Signal(object)         # MachineState (confirmed)
    endstops_changed = Signal(dict)          # M119 sonucu
    line_sent = Signal(object)               # Item
    line_done = Signal(object, object)       # (Item, Reply)
    job_progress = Signal(int, int)          # (biten, toplam)
    job_finished = Signal(object)            # JobResult
    job_started = Signal(object)             # Program

    # Taşıyıcı thread'inden ana thread'e (Qt sinyali kuyruklu bağlantıyla taşır)
    _bytes_from_port = Signal(bytes)
    _closed_from_port = Signal(str)

    def __init__(self, cfg: MachineConfig, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.transport: Optional[Transport] = None
        self.splitter = protocol.LineSplitter()
        self.streamer = Streamer(timeout_for=self._timeout_for)
        self.confirmed = MachineState.power_on(cfg)
        self.planned = self.confirmed
        self.firmware_version: Optional[str] = None
        self._syncing = False                 # bağlanınca M114 cevabı bekleniyor
        self._boot_grace_until = 0.0          # bu ana kadar zaman aşımına açılış payı eklenir
        self._last_device_cmd: Optional[str] = None   # buton komutunu izlemek için
        self.job: Optional[Program] = None    # gönderilen (ya da en son gönderilen) dosya
        self._job_started_at = 0.0

        self._bytes_from_port.connect(self._on_bytes)
        self._closed_from_port.connect(self._on_closed)

        s = self.streamer
        s.sent.connect(self._on_sent)
        s.echo.connect(lambda item, rx: self.log.emit(LOG_ECHO, rx))
        s.info.connect(self._on_info)
        s.reply.connect(self._on_reply)
        s.unsolicited.connect(self._on_unsolicited)
        s.timeout.connect(self._on_timeout)
        s.state_changed.connect(lambda st: self.state_changed.emit(st.value))
        s.job_progress.connect(self.job_progress.emit)
        s.job_finished.connect(self._on_job_finished)

        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self.streamer.poll)

    # ================================================================ bağlantı
    @staticmethod
    def available_ports() -> list[tuple[str, str]]:
        """(port kimliği, gösterilecek ad) listesi. Sonda sanal cihaz var."""
        ports = [(p.device, p.label) for p in list_serial_ports()]
        ports.append((MOCK_PORT_NAME, "Sanal cihaz (donanımsız deneme)"))
        return ports

    @property
    def connected(self) -> bool:
        return self.transport is not None and self.transport.is_open

    def connect_to(self, port: str, baud: Optional[int] = None,
                   transport: Optional[Transport] = None) -> bool:
        """Porta bağlan. transport verilirse onu kullanır (testler için)."""
        if self.connected:
            self.disconnect()
        baud = baud or self.cfg.serial.baud
        if transport is None:
            transport = (MockTransport(threaded=True) if port == MOCK_PORT_NAME
                         else SerialTransport(port, baud))
        transport.on_bytes = self._bytes_from_port.emit       # başka thread'den
        transport.on_closed = self._closed_from_port.emit
        try:
            transport.open()
        except Exception as exc:                               # noqa: BLE001
            self.log.emit(LOG_ERROR, f"{port} açılamadı: {exc}")
            return False
        self.transport = transport
        self.splitter.reset()
        self.confirmed = self.planned = MachineState.power_on(self.cfg)
        self.streamer.connect(transport.write)
        self._poll.start()
        self.log.emit(LOG_SYSTEM, f"Bağlandı: {transport.name}")
        self.connection_changed.emit(True, transport.name)
        # Firmware'in bildiği konumu öğren. Port açmak PIC'i resetlemediği için
        # firmware daha önceki bir konumda olabilir. Arduino Uno ise port açılınca
        # resetlenir: açılış ~1-2 s sürer. Bu süre içinde gönderilen satır
        # kaybolur; açılış mesajı gelince yeniden gönderilir (_on_unsolicited).
        # Zaman aşımı da bu süre kadar uzatılır, yoksa mesajdan önce dolabilir.
        self._boot_grace_until = time.monotonic() + BOOT_GRACE_S
        self._syncing = True
        self._submit("M114")
        self.machine_changed.emit(self.confirmed)
        return True

    def disconnect(self) -> None:
        t, self.transport = self.transport, None
        self._poll.stop()
        self.streamer.disconnect()
        if t is not None:
            t.on_closed = None
            t.close()
            self.log.emit(LOG_SYSTEM, "Bağlantı kapatıldı")
        self.connection_changed.emit(False, "")

    def _on_closed(self, reason: str) -> None:
        """Bağlantı beklenmedik biçimde koptu (kablo çıktı vb.)."""
        if self.transport is None:
            return
        self.transport = None
        self._poll.stop()
        self.streamer.disconnect()
        self.log.emit(LOG_ERROR, reason)
        self.connection_changed.emit(False, reason)

    # ================================================================ komutlar
    def send_line(self, text: str) -> bool:
        """Terminalden yazılan satırı gönder. Hata varsa terminale yazar."""
        text = text.strip()
        if not text:
            return False
        if not self.connected:
            self.log.emit(LOG_ERROR, "Önce bir porta bağlanın")
            return False
        if self._job_running():
            self.log.emit(LOG_WARN, "Dosya gönderiliyor; komut göndermek için önce duraklatın")
            return False
        try:
            cmd = parse_line(text)
        except GCodeSyntaxError:
            cmd = None                    # ham terminal: yine de gönder, firmware karar versin
        if cmd is not None and cmd.name not in protocol.SUPPORTED_COMMANDS:
            self.log.emit(LOG_WARN, f"{cmd.name} firmware'de yok; büyük olasılıkla ERR 1 döner")
        return self._submit(text)

    def jog(self, dx: float, dy: float, feed: Optional[float] = None) -> bool:
        """Elle hareket: bulunulan noktadan (dx, dy) mm git."""
        if not self.connected:
            self.log.emit(LOG_ERROR, "Önce bir porta bağlanın")
            return False
        if self._job_running():
            self.log.emit(LOG_WARN, "Dosya gönderilirken elle hareket yapılamaz; önce duraklatın")
            return False
        if self._syncing:
            self.log.emit(LOG_WARN, "Konum okunuyor, biraz bekleyin")
            return False
        busy = self.streamer.inflight
        if busy is not None and busy.line.strip().upper().startswith("G28"):
            self.log.emit(LOG_WARN, "Sıfırlama (G28) sürüyor; bitince tekrar deneyin")
            return False
        if self.streamer.pending_manual > JOG_QUEUE_MAX:
            self.log.emit(LOG_WARN, "Önceki hareket bitmedi; en fazla bir hareket sıraya girer")
            return False
        base = self.planned
        w, h = self.cfg.area.width_mm, self.cfg.area.height_mm
        # Kalem kağıttayken kenar payına girilmez; kalkıkken alanın tamamı serbest
        # (köşeye gidip konum tanımlamak için).
        x0, y0, x1, y1 = (self.cfg.area.drawable() if base.pen_down and base.pen_known
                          else (0.0, 0.0, w, h))
        tx = quantize(min(max(base.x + dx, min(x0, base.x)), max(x1, base.x)), self.cfg)
        ty = quantize(min(max(base.y + dy, min(y0, base.y)), max(y1, base.y)), self.cfg)
        if (tx, ty) == (base.x, base.y):
            if not base.position_known:
                self.log.emit(LOG_WARN, "Konum bilinmiyor ve (0, 0) kabul ediliyor: eksi yöne "
                              "gidilemez. Önce G28 yapın ya da 'Konumu tanımla' ile G92 verin.")
            elif (x0, y0) != (0.0, 0.0):
                self.log.emit(LOG_WARN, f"Kalem aşağıda: kenar payına ({self.cfg.area.margin_mm:g} mm) "
                              "girilmez. Kenara gitmek için önce kalemi kaldırın.")
            else:
                self.log.emit(LOG_WARN, f"Çalışma alanının kenarındasınız "
                              f"(X 0–{w:g}, Y 0–{h:g} mm)")
            return False
        if (tx, ty) != (quantize(base.x + dx, self.cfg), quantize(base.y + dy, self.cfg)):
            self.log.emit(LOG_WARN, "Kalem aşağıda: hedef kenar payının sınırına kırpıldı"
                          if (x0, y0) != (0.0, 0.0) else "Hedef çalışma alanının kenarına kırpıldı")
        feed = feed or self.cfg.jog.feed_mm_min
        # X ve Y her zaman birlikte gönderilir (docs/protocol.md §7).
        return self._submit(protocol.build_line("G1", X=tx, Y=ty, F=feed))

    def set_position(self, x: float = 0.0, y: float = 0.0) -> bool:
        """G92: bulunulan noktayı (x, y) kabul et."""
        if self._job_running():
            self.log.emit(LOG_WARN, "Dosya gönderilirken konum tanımlanamaz; önce duraklatın")
            return False
        return self._submit(protocol.build_line("G92", X=x, Y=y))

    # ================================================================ iş
    def _job_running(self) -> bool:
        return self.streamer.job_active and not self.streamer.paused

    def start_job(self, program: Program, force: bool = False) -> bool:
        """Dosyayı göndermeye başla. force: firmware'in de reddedeceği hatalar
        varken yine de gönder (ERR'de durmayı denemek için)."""
        if not self.connected:
            self.log.emit(LOG_ERROR, "Önce bir porta bağlanın")
            return False
        if self.streamer.job_active:
            self.log.emit(LOG_WARN, "Zaten bir dosya gönderiliyor")
            return False
        if program.errors and not (force and program.sendable_anyway):
            self.log.emit(LOG_ERROR, f"Dosyada {len(program.errors)} hata var; gönderilmedi")
            return False
        if not program.lines:
            self.log.emit(LOG_ERROR, "Dosyada gönderilecek satır yok")
            return False
        if self._syncing or self.streamer.inflight is not None or self.streamer.pending_manual:
            self.log.emit(LOG_WARN, "Önce bekleyen komutlar bitsin")
            return False
        if not program.homes_first and not self.planned.position_known:
            # Dosyanın koordinatları mutlak: konum bilinmeden başlarsa çizim
            # kalem neredeyse oradan (0, 0) sayılarak kayar, alan dışına taşabilir.
            self.log.emit(LOG_WARN, "Konum bilinmiyor: önce Sıfırla (G28) ya da 'Konumu tanımla' "
                          "(G92). Dosya G28 ile başlasaydı gerekmezdi.")
            return False
        self.streamer.clear_error()
        self.job = program
        self._job_started_at = time.monotonic()
        self.log.emit(LOG_SYSTEM, f"Gönderim başladı: {program.name or 'dosya'} — "
                      f"{len(program.lines)} satır, tahmini {program.describe_total()}")
        self.job_started.emit(program)
        self.streamer.start_job(program.lines)
        return True

    def pause_job(self) -> None:
        if self._job_running():
            self.streamer.pause()
            self.log.emit(LOG_SYSTEM, "Duraklatıldı: çalışan satır bitince durur. "
                          "Elle komut ve jog serbest.")

    def resume_job(self) -> None:
        if not (self.streamer.job_active and self.streamer.paused) or self.job is None:
            return
        prep = resume_lines(self.job, self.streamer.next_job_index, self.planned, self.cfg)
        if prep:
            self.log.emit(LOG_SYSTEM, "Devam: kalem ve konum dosyanın kaldığı yere getiriliyor ("
                          + ", ".join(prep) + ")")
        for line in prep:
            if not self._submit(line):
                return
        self.streamer.resume()

    def stop_job(self) -> None:
        if self.streamer.job_active:
            self.streamer.stop()

    def job_source_line(self, index: Optional[int]) -> Optional[int]:
        """İş satırının dosyadaki satır numarası (0 = uygulamanın eklediği)."""
        if self.job is None or index is None or not 0 <= index < len(self.job.source_lines):
            return None
        return self.job.source_lines[index]

    def _submit(self, line: str) -> bool:
        if self.streamer.state is State.ERROR:
            self.streamer.clear_error()           # yeni komut: önceki işin hatası görüldü sayılır
        # Plan, kuyruğa vermeden ÖNCE güncellenir: cevap submit() içinden
        # gelebilir (senkron taşıyıcı) ve ERR'de plan 'confirmed'e geri alınır;
        # sonra güncellense hatalı hedef plana geri yazılırdı.
        before = self.planned
        try:
            cmd = parse_line(line)
            if cmd is not None:
                self.planned = apply(self.planned, cmd, self.cfg)
        except GCodeSyntaxError:
            pass
        try:
            self.streamer.submit(line)
        except (ValueError, RuntimeError) as exc:
            self.planned = before
            self.log.emit(LOG_ERROR, f"Gönderilmedi: {exc}")
            return False
        return True

    # ============================================================ zaman aşımı
    def _timeout_for(self, line: str) -> float:
        """Satırın zaman aşımı = tahmini süre x katsayı + pay + seri hat süresi.

        Gönderildiği anda çağrılır. O anda önceki bütün satırlar bitmiş olduğu
        için 'confirmed' durum, bu satırın başlangıç durumudur.
        """
        try:
            cmd = parse_line(line)
        except GCodeSyntaxError:
            cmd = None
        est = command_time(cmd, self.confirmed, self.cfg, worst_case=True) if cmd else 0.0
        est += max(0.0, self._boot_grace_until - time.monotonic())   # bağlanırken açılış payı
        # Hatta: giden satır + echo + bilgi satırları ve sonuç için ~40 karakter.
        line_s = serial_time(2 * (len(line) + 2) + 40, self.cfg.serial.baud)
        return est * self.cfg.stream.timeout_factor + self.cfg.stream.timeout_margin_s + line_s

    # ============================================================ gelen veri
    def _on_bytes(self, data: bytes) -> None:
        for line in self.splitter.feed(data):
            self.streamer.feed_line(line)

    def _on_sent(self, item: Item) -> None:
        if item.source is Source.STOP:
            self.log.emit(LOG_SYSTEM, "Durduruldu, kalem kaldırılıyor (M5)")
        elif item.source is Source.LIFT:
            self.log.emit(LOG_SYSTEM, "Hata yüzünden gönderim durdu, kalem kaldırılıyor (M5)")
        self.log.emit(LOG_SENT, item.line)
        self.line_sent.emit(item)

    def _on_info(self, item: Item, rx: str) -> None:
        self.log.emit(LOG_INFO, rx)
        pos = protocol.parse_position(rx)
        if pos is not None:
            self.confirmed = replace(self.confirmed, x=pos[0], y=pos[1])
            if self._syncing:
                self.planned = self.confirmed
                self._syncing = False
            self.machine_changed.emit(self.confirmed)
        stops = protocol.parse_endstops(rx)
        if stops is not None:
            self.endstops_changed.emit(stops)

    def _on_reply(self, item: Item, reply: protocol.Reply) -> None:
        if reply.ok:
            self.log.emit(LOG_OK, "ok")
            try:
                cmd = parse_line(item.line)
            except GCodeSyntaxError:
                cmd = None
            if cmd is not None and cmd.name != "M114":
                self.confirmed = apply(self.confirmed, cmd, self.cfg)
                if item.source is Source.JOB and self.streamer.pending_manual == 0:
                    self.planned = self.confirmed     # iş satırları planı _submit'ten geçmiyor
                self.machine_changed.emit(self.confirmed)
        else:
            self.log.emit(LOG_ERR, f"ERR {reply.code}: {protocol.error_text(reply.code or 0)}"
                          f"  ← {item.line}")
            # Komut çalışmadı: planlanan durumu bilinene geri al. (F yine de
            # kaydedilmiş olabilir; firmware ayrıştırırken F'yi hemen yazar.)
            cmd = None
            try:
                cmd = parse_line(item.line)
            except GCodeSyntaxError:
                pass
            if cmd is not None and "F" in cmd.params:
                self.confirmed = replace(self.confirmed, feed=clamp_feed(cmd.params["F"], self.cfg))
            self.planned = self.confirmed
        if item.line == "M114" and self._syncing:
            self._syncing = False
        self.line_done.emit(item, reply)

    def _on_unsolicited(self, rx: str) -> None:
        """Bize ait olmayan satır: açılış mesajı, butonlar, demo, geç gelen cevap."""
        version = protocol.parse_banner(rx)
        if version is not None:
            self.firmware_version = version
            self.confirmed = self.planned = MachineState.power_on(self.cfg)
            self.log.emit(LOG_DEVICE, rx)
            self.log.emit(LOG_SYSTEM, f"Firmware {version} başladı: konum (0, 0) kabul edildi, "
                          "gerçek konum için G28 yapın")
            if version != "B12":
                self.log.emit(LOG_WARN, f"Uygulama firmware B12 için yazıldı, bu kart {version}")
            self.machine_changed.emit(self.confirmed)
            what, item = self.streamer.device_restarted()
            if what == "resent":
                self.log.emit(LOG_SYSTEM, f"Kart yeniden başladığı için {item.line} tekrar gönderildi")
            elif what == "interrupted" and item is not None:
                self.log.emit(LOG_WARN, f"Kart yeniden başladı; {item.line} yarıda kaldı ya da "
                              "hiç çalışmadı. Bekleyen komutlar silindi.")
            elif what == "interrupted":
                self.log.emit(LOG_WARN, "Kart yeniden başladı; bekleyen komutlar silindi.")
            return
        self.log.emit(LOG_DEVICE, rx)
        # Karttaki buton komutlarını izle: "G28" / "M3" / "M5" satırı, ardından "ok".
        result = protocol.parse_result(rx)
        if result is None:
            try:
                cmd = parse_line(rx)
                self._last_device_cmd = rx if cmd is not None else None
            except GCodeSyntaxError:
                self._last_device_cmd = None
        else:
            if result.ok and self._last_device_cmd:
                cmd = parse_line(self._last_device_cmd)
                if cmd is not None:
                    self.confirmed = apply(self.confirmed, cmd, self.cfg)
                    if not self.streamer.inflight and self.streamer.pending_manual == 0:
                        self.planned = self.confirmed
                    self.machine_changed.emit(self.confirmed)
            self._last_device_cmd = None

    def _on_timeout(self, item: Item) -> None:
        waited = item.deadline - item.sent_at
        self.log.emit(LOG_ERROR, f"Zaman aşımı: '{item.line}' için {waited:.1f} s içinde cevap "
                      "gelmedi. Bağlantıyı ve kartı kontrol edin; konumu M114 ile doğrulayın.")
        self.planned = self.confirmed
        self._syncing = False

    def _on_job_finished(self, result: JobResult) -> None:
        if self.streamer.pending_manual == 0:
            self.planned = self.confirmed
        took = describe_time(time.monotonic() - self._job_started_at)
        n = f"{result.done}/{result.total} satır"
        if result.status == "done":
            self.log.emit(LOG_SYSTEM, f"Gönderim bitti: {n}, {took}")
        elif result.status == "stopped":
            self.log.emit(LOG_WARN, f"Gönderim durduruldu: {n}")
        elif result.status == "error" and result.item is not None:
            src = self.job_source_line(result.item.index)
            where = f"dosyanın {src}. satırı" if src else "uygulamanın eklediği satır"
            code = result.reply.code if result.reply else None
            self.log.emit(LOG_ERROR, f"Gönderim durdu: {where} ({result.item.line}) "
                          f"ERR {code}: {protocol.error_text(code or 0)}")
        elif result.status == "timeout":
            self.log.emit(LOG_ERROR, f"Gönderim zaman aşımıyla durdu ({n}). Konumu M114 ile "
                          "doğrulayın, gerekirse G28 yapın.")
        elif result.status in ("disconnected", "reset"):
            self.log.emit(LOG_ERROR, f"Gönderim yarıda kaldı ({n}): "
                          + ("bağlantı koptu" if result.status == "disconnected"
                             else "kart yeniden başladı"))
        self.job_finished.emit(result)

    # ============================================================ yardımcı
    @property
    def state(self) -> State:
        return self.streamer.state
