"""
streamer.py - gönderim kuyruğu ve durum makinesi.

Kurallar (docs/protocol.md §9):
  * Firmware'e aynı anda yalnızca TEK satır gider. Cevabı (ok / ERR) gelmeden
    yenisi gönderilmez. Firmware'in alım tamponu 31 bayt; doldurursak bayt düşer.
  * Bir "ok", ancak gönderilen satırın echo'su görüldükten sonra o satırın
    cevabı sayılır (protocol.Exchange).
  * Her satırın kendi zaman aşımı var: satırın tahmini süresinden hesaplanır
    (timeout_for). G28 ~100 s sürebilirken M114 anında biter; sabit bir süre
    ya gereksiz bekletir ya da uzun hareketlerde yanlış alarm verir.

İki kuyruk var:
  * manual : terminal, hızlı butonlar, jog. Önceliklidir.
  * job    : dosyadan gönderilen satırlar. Duraklatılabilir. ERR ya da zaman
             aşımında iş durur ve kalan satırlar silinir. ERR'de firmware
             cevap verdiğine göre ayaktadır: kalem M5 ile kaldırılır (kağıtta
             mürekkep yayılmasın). Zaman aşımında kartın durumu bilinmediği
             için bir şey gönderilmez.

Durumlar:
  DISCONNECTED -> bağlantı yok
  IDLE         -> bağlı, gönderilecek satır yok
  RUNNING      -> bir satır cevap bekliyor ya da kuyrukta satır var
  PAUSED       -> iş duraklatıldı (o an çalışan satır yine de biter)
  ERROR        -> iş ERR ya da zaman aşımıyla durdu; clear_error() ile IDLE'a döner

Bu sınıf saf Python'dur: Qt'ye, seri porta ve gerçek saate bağlı değildir.
Baytları write ile gönderir, gelen satırları feed_line() ile alır, zamanı
clock'tan okur. Zaman aşımını kontrol etmek için düzenli aralıkla poll()
çağrılmalıdır (arayüzde 100 ms'lik bir QTimer çağırıyor).
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional

from . import protocol
from .protocol import Exchange, Feed, Reply


class Signal:
    """Qt'siz küçük sinyal: connect() ile bağlanan fonksiyonlar emit() ile çağrılır.
    (Streamer'ı Qt'den bağımsız tutmak ve testte kolayca dinlemek için.)"""

    def __init__(self) -> None:
        self._slots: list[Callable] = []

    def connect(self, fn: Callable) -> None:
        self._slots.append(fn)

    def emit(self, *args) -> None:
        for fn in list(self._slots):
            fn(*args)


class State(Enum):
    DISCONNECTED = "bağlı değil"
    IDLE = "hazır"
    RUNNING = "çalışıyor"
    PAUSED = "duraklatıldı"
    ERROR = "hata"


class Source(Enum):
    MANUAL = "manual"      # terminal, hızlı buton, jog
    JOB = "job"            # dosyadan gönderim
    STOP = "stop"          # durdurunca gönderilen kalem kaldırma (M5)
    LIFT = "lift"          # iş ERR ile durunca gönderilen kalem kaldırma (M5)


@dataclass
class Item:
    line: str
    source: Source = Source.MANUAL
    index: Optional[int] = None         # iş içindeki satır numarası (0'dan)
    sent_at: float = 0.0
    deadline: float = 0.0
    info: list[str] = field(default_factory=list)


@dataclass
class JobResult:
    status: str                          # "done" | "stopped" | "error" | "timeout" | "disconnected" | "reset"
    done: int                            # cevabı alınan iş satırı sayısı
    total: int
    item: Optional[Item] = None          # hatayı veren satır
    reply: Optional[Reply] = None


class Streamer:
    STOP_LINE = "M5"                     # durdurunca kalemi kaldır

    def __init__(self, timeout_for: Callable[[str], float],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._timeout_for = timeout_for
        self._clock = clock
        self._write: Optional[Callable[[bytes], None]] = None
        self._manual: deque[Item] = deque()
        self._job: deque[Item] = deque()
        self._inflight: Optional[Item] = None
        self._exchange: Optional[Exchange] = None
        self._paused = False
        self._error = False
        self._job_total = 0
        self._job_done = 0
        self._job_active = False
        self._stopping = False
        self._pumping = False            # _pump yeniden giriş koruması
        self._pump_again = False
        self._state = State.DISCONNECTED

        # Sinyaller (arayüz ve testler dinler)
        self.sent = Signal()          # (Item)          satır porta yazıldı
        self.echo = Signal()          # (Item, str)     satırın yansıması geldi
        self.info = Signal()          # (Item, str)     bilgi satırı (T=, M114, M119)
        self.reply = Signal()         # (Item, Reply)   ok / ERR geldi
        self.unsolicited = Signal()   # (str)           bize ait olmayan satır
        self.timeout = Signal()       # (Item)          cevap süresinde gelmedi
        self.state_changed = Signal() # (State)
        self.job_progress = Signal()  # (done, total)
        self.job_finished = Signal()  # (JobResult)

    # ----------------------------------------------------------- özellikler
    @property
    def state(self) -> State:
        return self._state

    @property
    def inflight(self) -> Optional[Item]:
        return self._inflight

    @property
    def job_active(self) -> bool:
        return self._job_active

    @property
    def job_counts(self) -> tuple[int, int]:
        return self._job_done, self._job_total

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def next_job_index(self) -> int:
        """Sıradaki (henüz gönderilmemiş) iş satırının numarası."""
        return self._job[0].index if self._job else self._job_total

    @property
    def pending_manual(self) -> int:
        return len(self._manual) + (1 if self._inflight and self._inflight.source != Source.JOB else 0)

    # -------------------------------------------------------- bağlantı
    def connect(self, write: Callable[[bytes], None]) -> None:
        self._write = write
        self._reset_queues()
        self._error = False
        self._update_state()

    def disconnect(self) -> None:
        job_was_active = self._job_active
        done, total, item = self._job_done, self._job_total, self._inflight
        self._write = None
        self._reset_queues()
        self._update_state()
        if job_was_active:
            self.job_finished.emit(JobResult("disconnected", done, total, item))

    # -------------------------------------------------------- komut ekleme
    def submit(self, line: str) -> Item:
        """Elle bir satır gönder (terminal, buton, jog). Kuyruğun önceliklisidir."""
        if self._write is None:
            raise RuntimeError("Bağlı değil")
        problems = protocol.check_line(line)
        if problems:
            raise ValueError("; ".join(problems))
        item = Item(line=line, source=Source.MANUAL)
        self._manual.append(item)
        self._pump()
        return item

    def start_job(self, lines: list[str]) -> None:
        """Bir dosyanın satırlarını gönder. Satırlar önceden doğrulanmış olmalı."""
        if self._write is None:
            raise RuntimeError("Bağlı değil")
        if self._job_active:
            raise RuntimeError("Zaten bir gönderim sürüyor")
        for i, line in enumerate(lines):
            problems = protocol.check_line(line)
            if problems:
                raise ValueError(f"Satır {i + 1}: " + "; ".join(problems))
        self._job = deque(Item(line=l, source=Source.JOB, index=i) for i, l in enumerate(lines))
        self._job_total = len(lines)
        self._job_done = 0
        self._job_active = len(lines) > 0
        self._paused = False
        self._error = False
        self._stopping = False
        self.job_progress.emit(0, self._job_total)
        self._pump()
        self._finish_job_if_done()

    def pause(self) -> None:
        """İşi duraklat. O an çalışan satır biter (firmware'de anlık durdurma yok)."""
        if self._job_active and not self._stopping:
            self._paused = True
            self._update_state()

    def resume(self) -> None:
        if self._job_active and self._paused:
            self._paused = False
            self._pump()

    def stop(self) -> None:
        """İşi durdur: kuyruğu boşalt, çalışan satır bitince M5 ile kalemi kaldır."""
        if not self._job_active or self._stopping:
            return
        self._job.clear()
        self._paused = False
        self._stopping = True
        # M5 elle gönderilenlerin de önüne geçer: kalem bir an önce kalksın.
        self._manual.appendleft(Item(line=self.STOP_LINE, source=Source.STOP))
        self._pump()

    #: Kart yeniden başlarsa kaybolan satırı tekrar göndermek güvenli olan
    #: komutlar: makinenin konumunu ya da kalemi değiştirmeyen sorgular.
    #: Hareket komutları eski konuma göre hesaplandığı için tekrar gönderilmez.
    SAFE_TO_RESEND = ("M114", "M119")

    def device_restarted(self) -> tuple[str, Optional[Item]]:
        """Kart yeniden başladı (açılış mesajı geldi). Ne olduğunu döndürür.

        Neden: Arduino Uno port açılınca kendini resetler (USB'nin DTR hattı);
        PIC'te de reset butonu ya da besleme düşmesi aynı şeyi yapar. Reset
        anında hatta olan satır firmware'e ulaşmamış olabilir; beklemek yalnızca
        zaman aşımı üretir.
          "resent"      : satırın echo'su gelmemişti ve sorgu komutuydu ->
                          firmware görmedi, aynı satır yeniden gönderildi.
          "interrupted" : satır yarıda kaldı ya da hareket komutuydu; düşürüldü.
                          Bekleyen elle komutlar da silindi (eski konuma göre
                          hesaplanmışlardı). İş varsa "reset" ile bitti.
          "idle"        : hatta bir şey yoktu.
        """
        item = self._inflight
        echo_seen = self._exchange.echo_seen if self._exchange is not None else False
        if (item is not None and not echo_seen and not self._job_active
                and item.line in self.SAFE_TO_RESEND):
            self._inflight = None
            self._exchange = None
            self._send(item)
            return "resent", item
        if item is None and not self._job_active and not self._manual:
            return "idle", None
        self._inflight = None
        self._exchange = None
        self._manual.clear()
        if self._job_active:
            self._end_job_with("reset", item, None)
        else:
            self._update_state()
        return "interrupted", item

    def clear_error(self) -> None:
        self._error = False
        self._update_state()

    # -------------------------------------------------------- gelen veri
    def feed_line(self, rx: str) -> None:
        """Seri porttan gelen tam bir satırı işle."""
        if self._exchange is None or self._inflight is None:
            self.unsolicited.emit(rx)
            return
        result = self._exchange.feed(rx)
        if result is Feed.UNSOLICITED:
            self.unsolicited.emit(rx)
        elif result is Feed.INFO:
            self._inflight.info.append(rx)
            self.info.emit(self._inflight, rx)
        elif result is Feed.DONE:
            assert self._exchange.reply is not None
            self._complete(self._exchange.reply)
        elif result is Feed.ECHO:
            self.echo.emit(self._inflight, rx)     # artık cevabı bekliyoruz

    def poll(self) -> None:
        """Zaman aşımını kontrol et. Düzenli aralıkla çağrılmalı."""
        item = self._inflight
        if item is None or self._clock() < item.deadline:
            return
        self._inflight = None
        self._exchange = None
        self.timeout.emit(item)
        # Firmware'in ne durumda olduğunu bilmiyoruz: bekleyen her şeyi sil.
        self._manual.clear()
        if self._job_active:
            self._end_job_with("timeout", item, None)
        else:
            self._update_state()

    # -------------------------------------------------------- iç işleyiş
    def _pump(self) -> None:
        """Hat boşsa sıradaki satırı gönder."""
        # Yeniden girişe karşı koruma: senkron bir taşıyıcı (testlerdeki sahte
        # cihaz) cevabı write() içinden hemen geri besler; o da _complete ->
        # _pump zincirini çağırır. Koruma olmasa her satır yığına bir kat ekler
        # ve binlerce satırlık işte RecursionError olur. Bunun yerine iç çağrı
        # sadece "tekrar bak" işareti bırakır, döngüyü dıştaki çağrı sürdürür.
        if self._pumping:
            self._pump_again = True
            return
        self._pumping = True
        try:
            while True:
                self._pump_again = False
                if self._write is not None and self._inflight is None:
                    nxt: Optional[Item] = None
                    if self._manual:
                        nxt = self._manual.popleft()
                    elif self._job and not self._paused and not self._error:
                        nxt = self._job.popleft()
                    if nxt is not None:
                        self._send(nxt)
                if not self._pump_again:
                    break
        finally:
            self._pumping = False
        self._update_state()
        self._finish_job_if_done()

    def _send(self, item: Item) -> None:
        assert self._write is not None
        now = self._clock()
        item.sent_at = now
        item.deadline = now + self._timeout_for(item.line)
        self._inflight = item
        self._exchange = Exchange(item.line)
        # Önce sinyal, sonra yazma: senkron taşıyıcıda cevap write() içinde
        # gelir; sinyal sonra atılsa dinleyiciler "gönderildi"yi cevaptan
        # sonra görürdü.
        self.sent.emit(item)
        self._write(protocol.encode(item.line))

    def _complete(self, reply: Reply) -> None:
        item = self._inflight
        assert item is not None
        self._inflight = None
        self._exchange = None
        self.reply.emit(item, reply)
        if item.source is Source.JOB:
            self._job_done += 1
            self.job_progress.emit(self._job_done, self._job_total)
            if not reply.ok:
                self._end_job_with("error", item, reply)
                return
        elif item.source is Source.STOP:
            self._stopping = False
            done, total = self._job_done, self._job_total
            self._job_active = False
            self.job_finished.emit(JobResult("stopped", done, total))
        self._pump()
        self._finish_job_if_done()

    def _finish_job_if_done(self) -> None:
        if (self._job_active and not self._job and self._inflight is None
                and not self._stopping and self._job_done == self._job_total):
            self._job_active = False
            self._update_state()
            self.job_finished.emit(JobResult("done", self._job_done, self._job_total))

    def _end_job_with(self, status: str, item: Item, reply: Optional[Reply]) -> None:
        self._job.clear()
        if status == "error" and self._write is not None:
            self._manual.appendleft(Item(line=self.STOP_LINE, source=Source.LIFT))
        self._job_active = False
        self._paused = False
        self._stopping = False
        self._error = True
        self._update_state()
        self.job_finished.emit(JobResult(status, self._job_done, self._job_total, item, reply))
        self._pump()          # varsa elle gönderilenler devam etsin

    def _reset_queues(self) -> None:
        self._manual.clear()
        self._job.clear()
        self._inflight = None
        self._exchange = None
        self._paused = False
        self._stopping = False
        self._job_active = False
        self._job_total = self._job_done = 0

    def _update_state(self) -> None:
        if self._write is None:
            new = State.DISCONNECTED
        elif self._error and not self._job_active:
            new = State.ERROR if self._inflight is None and not self._manual else State.RUNNING
        elif self._paused:
            new = State.PAUSED
        elif self._inflight is not None or self._manual or self._job:
            new = State.RUNNING
        else:
            new = State.IDLE
        if new is not self._state:
            self._state = new
            self.state_changed.emit(new)
