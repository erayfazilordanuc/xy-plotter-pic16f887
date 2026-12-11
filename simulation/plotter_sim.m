function plotter_sim(dosya, hiz)
% PLOTTER_SIM  XY Plotter firmware simulatoru (B12 ile ayni hesap: ivme rampasi ve yay tablosu dahil)
%
% Firmware'deki Bresenham + faz biriktirici + mm/adim donusumunu birebir
% tekrarlar; G2/G3 yaylari da firmware'deki tam sayi algoritmasiyla
% parcalara bolunur. M800 firmware'deki demo cizimini calistirir. Kalemin gectigi yolu gercek zamanli canlandirir ve kalem
% hizini zamana gore cizer. Kalem asagidayken (M3) cizilen yol duz,
% yukaridayken (M5) noktali gosterilir. G28 burada anahtar olmadigi icin
% (0, 0)'a hizli gidis olarak taklit edilir.
%
% Kullanim:
%   plotter_sim                    % ornek G-code, gercek hizda canlandir
%   plotter_sim('cizim.gcode')     % dosyadaki G-code, gercek hizda
%   plotter_sim('cizim.gcode', 4)  % 4 kat hizli canlandir
%   plotter_sim([], 0)             % canlandirma yok, sadece sonuc

    if nargin < 2, hiz = 1; end
    if nargin < 1 || isempty(dosya)
        % Ornek: firmware'deki M800 demosu (kare, ucgen, daire)
        satirlar = {'G92', 'M800', 'M114'};
    else
        satirlar = strsplit(fileread(dosya), {'\r\n', '\n'});
    end

    % Plotter durumu (konum adim cinsinden, firmware gibi)
    p.x = 0;  p.y = 0;
    p.feed = 1500;                  % mm/dk
    p.seg = {};                     % {noktalar (N x 2, adim), kalem yukarida mi, zamanlar (s)}
    p.pen = false;                  % kalem asagida mi
    p.t = 0;                        % toplam gecen zaman (s)
    p.cur = 0;                      % firmware'deki cur_inc: hareketler arasi korunur

    for i = 1:numel(satirlar)
        ham = strtrim(satirlar{i});
        if isempty(ham), continue; end
        try
            [p, cikti] = komut_calistir(p, ham);
            fprintf('%-24s %s  ok\n', ham, cikti);
        catch
            fprintf('%-24s ERR\n', ham);
        end
    end

    if isempty(p.seg), return; end
    MAVI = [0 0.45 0.74];  GRI = [0.6 0.6 0.6];
    N = numel(p.seg);

    % Her hareketin noktalari (mm), zamanlari ve ortalama hizi
    S = struct('x', {}, 'y', {}, 't', {}, 'g0', {}, 'v', {}, 'h', {});
    for k = 1:N
        pts = p.seg{k}{1};  t = p.seg{k}{3};
        boy = hypot(pts(end,1) - pts(1,1), pts(end,2) - pts(1,2)) / 80;   % mm
        S(k).x = pts(:,1) / 80;  S(k).y = pts(:,2) / 80;  S(k).t = t;
        S(k).g0 = p.seg{k}{2};   S(k).v = boy / (t(end) - t(1));
    end

    % Pencere: ekranin ortasinda, ekrana sigan boyutta
    ekran = get(0, 'ScreenSize');                       % [1 1 genislik yukseklik]
    w = min(1100, ekran(3) - 100);  h = min(680, ekran(4) - 160);
    fig = figure('Name', 'XY Plotter simulasyonu', 'NumberTitle', 'off', ...
                 'Position', [(ekran(3) - w) / 2, (ekran(4) - h) / 2 + 20, w, h]);

    % --- Alt grafik: kalem hizi - zaman (her hareketin ortalamasi) ---
    ax2 = axes(fig, 'Position', [0.07 0.08 0.75 0.20]);  hold(ax2, 'on');  grid(ax2, 'on');
    for k = 1:N
        if S(k).g0, stil = ':'; renk = GRI; else, stil = '-'; renk = MAVI; end
        plot(ax2, [S(k).t(1) S(k).t(end)], [1 1] * S(k).v, stil, 'Color', renk, 'LineWidth', 2);
    end
    xlim(ax2, [0 p.t]);  ylim(ax2, [0 max([S.v]) * 1.15]);
    xlabel(ax2, 'Zaman (s)');  ylabel(ax2, 'Kalem hizi (mm/s)');
    zaman_cizgisi = plot(ax2, [0 0], ylim(ax2), 'r');   % simdiki an

    % --- Ust grafik: yol ---
    ax1 = axes(fig, 'Position', [0.07 0.38 0.75 0.56]);  hold(ax1, 'on');  grid(ax1, 'on');
    tx = vertcat(S.x);  ty = vertcat(S.y);
    xlim(ax1, [min(tx) - 2, max(tx) + 2]);  ylim(ax1, [min(ty) - 2, max(ty) + 2]);
    daspect(ax1, [1 1 1]);                              % 1 mm = 1 mm (kare kare gorunsun)
    xlabel(ax1, 'X (mm)');  ylabel(ax1, 'Y (mm)');
    title(ax1, 'XY Plotter simulasyonu (80 adim/mm)');
    h1 = plot(ax1, NaN, NaN, '-', 'Color', MAVI, 'LineWidth', 1.5);
    h0 = plot(ax1, NaN, NaN, ':', 'Color', GRI);
    lg = legend(ax1, [h1 h0], {'Kalem asagi (M3)', 'Kalem yukari (M5)'});
    set(lg, 'Units', 'normalized', 'Position', [0.84 0.84 0.14 0.08]);
    for k = 1:N
        if S(k).g0, stil = ':'; renk = GRI; lw = 0.5; else, stil = '-'; renk = MAVI; lw = 1.5; end
        S(k).h = plot(ax1, NaN, NaN, stil, 'Color', renk, 'LineWidth', lw);
    end
    kalem = plot(ax1, NaN, NaN, 'ro', 'MarkerFaceColor', 'r');
    bilgi = annotation(fig, 'textbox', [0.84 0.40 0.15 0.10], 'String', '', ...
                       'EdgeColor', 'none', 'FontName', 'Consolas');

    % --- Canlandirma ---
    % Duvar saatine bagli: cizim ne kadar yavas olursa olsun kalem her an
    % gercek zamanda olmasi gereken yerde gosterilir.
    if hiz <= 0
        ciz(p.t);
        return;
    end
    saat = tic;
    while ishandle(fig)
        tnow = min(toc(saat) * hiz, p.t);
        ciz(tnow);
        try, drawnow limitrate; catch, drawnow; end     % Octave'da limitrate yok
        pause(1/30);                                    % ~30 kare/s
        if tnow >= p.t, break; end
    end

    function ciz(tnow)
        % tnow anina kadar atilan adimlari ciz
        son = 0;  n = 0;
        for kk = 1:N
            if S(kk).t(1) > tnow, break; end
            n = find(S(kk).t <= tnow, 1, 'last');
            set(S(kk).h, 'XData', S(kk).x(1:n), 'YData', S(kk).y(1:n));
            son = kk;
        end
        if son > 0
            set(kalem, 'XData', S(son).x(n), 'YData', S(son).y(n));
            if n < numel(S(son).t)
                v_txt = sprintf('%5.1f mm/s', S(son).v);
            else
                v_txt = '   dur';
            end
            set(bilgi, 'String', {sprintf('t = %5.2f s', tnow), ['v = ' v_txt]});
        end
        set(zaman_cizgisi, 'XData', [tnow tnow]);
    end
end

% ------------------------------------------------------------------
function [p, cikti] = komut_calistir(p, ham)
    F_MIN = 10;  F_MAX = 3000;
    X_MAX = 420 * 80;  Y_MAX = 360 * 80;     % B12 calisma alani (adim): X 0..420, Y 0..360 mm
    LINE_MAX = 31;                           % B12: daha uzun satir ERR 6
    cikti = '';
    if length(ham) > LINE_MAX, error('uzun'); end
    Q14 = 16384;  TWO_PI_Q14 = 102944;

    s = upper(strtrim(strtok(ham, ';')));     % ';' sonrasi yorum
    w = strsplit(s, ' ');
    w = w(~cellfun(@isempty, w));
    cmd  = w{1}(1);
    code = cdiv(sayi_oku(w{1}(2:end)), 100);

    PEN_WAIT = 0.25;                % s, firmware'deki SERVO_WAIT_MS
    tx = p.x;  ty = p.y;  has_x = false;  has_y = false;  sval = [];
    ci = 0;  cj = 0;
    for k = 2:numel(w)
        harf = w{k}(1);
        v = sayi_oku(w{k}(2:end));
        switch harf
            case 'X', tx = cdiv(v * 4, 5);  has_x = true;   % mm x 100 -> adim
            case 'Y', ty = cdiv(v * 4, 5);  has_y = true;
            case 'I', ci = cdiv(v * 4, 5);
            case 'J', cj = cdiv(v * 4, 5);
            case 'F', p.feed = min(max(cdiv(v, 100), F_MIN), F_MAX);
            case 'S', sval = cdiv(v, 100);
            otherwise, error('parametre');
        end
    end
    if tx < 0 || tx > X_MAX || ty < 0 || ty > Y_MAX, error('sinir'); end   % B12: negatif de ERR 4

    if cmd == 'G' && (code == 0 || code == 1)
        if code == 0, f = F_MAX; else, f = p.feed; end
        [p, ms] = hareket(p, tx, ty, f);
        cikti = sprintf('T=%d ms', ms);
    elseif cmd == 'G' && (code == 2 || code == 3)
        [p, ms] = yay(p, tx, ty, ci, cj, code == 3);
        cikti = sprintf('T=%d ms', ms);
    elseif cmd == 'M' && code == 800
        demo = {'G0 X5 Y5', 'M3', 'G1 X25 Y5 F900', 'G1 X25 Y25', 'G1 X5 Y25', 'G1 X5 Y5', 'M5', ...
                'G0 X30 Y5', 'M3', 'G1 X50 Y5', 'G1 X40 Y22.32', 'G1 X30 Y5', 'M5', ...
                'G0 X55 Y15', 'M3', 'G2 I10 J0', 'M5', 'G0 X0 Y0'};
        cikti = 'DEMO';
        for k = 1:numel(demo)
            [p, c2] = komut_calistir(p, demo{k});
            cikti = sprintf('%s\n   %-22s %s  ok', cikti, demo{k}, c2);
        end
        cikti = sprintf('%s\n   DEMO bitti', cikti);
    elseif cmd == 'G' && code == 28
        if p.pen, p.pen = false; p.t = p.t + PEN_WAIT; end
        p = hareket(p, 0, 0, F_MAX);
        cikti = '(sim: anahtar yok, (0,0)''a gidildi)';
    elseif cmd == 'M' && (code == 3 || code == 5)
        if p.pen ~= (code == 3)
            p.pen = (code == 3);
            p.t = p.t + PEN_WAIT;           % servo yerine otursun diye bekleme
        end
    elseif cmd == 'M' && code == 280
        if isempty(sval) || sval < 0 || sval > 180, error('aci'); end
        p.t = p.t + PEN_WAIT;
    elseif cmd == 'G' && code == 92
        if ~has_x && ~has_y, tx = 0; ty = 0; end
        p.x = tx;  p.y = ty;
    elseif cmd == 'M' && code == 114
        cikti = sprintf('X:%.2f Y:%.2f', cdiv(p.x * 5, 4) / 100, cdiv(p.y * 5, 4) / 100);
    elseif cmd == 'M' && (code == 17 || code == 18)
        % surucu ac/kapa: simulasyonda etkisi yok
    else
        error('komut');
    end
end

% ------------------------------------------------------------------
function [p, toplam] = yay(p, tx, ty, ci, cj, ccw)
% Firmware'deki arc_to'nun aynisi (Q14 tam sayi donus, ~1 mm parcalar)
    Q14 = 16384;  TWO_PI_Q14 = 102944;
    ARC_X_HALF = 16383;  ARC_Y_HALF = 360 * 40;   % 16 bit yay hesabi (config.h B12)
    if (ci == 0 && cj == 0) || abs(ci) > 20000 || abs(cj) > 20000, error('param'); end
    r0x = -ci;  r0y = -cj;
    rad = isqrt(r0x * r0x + r0y * r0y);
    cx = p.x + ci;  cy = p.y + cj;
    if abs(cx - ARC_X_HALF) > ARC_X_HALF - rad || abs(cy - ARC_Y_HALF) > ARC_Y_HALF - rad, error('sinir'); end
    rex = tx - cx;  rey = ty - cy;
    if abs(rex) > 32767 || abs(rey) > 32767, error('param'); end
    ARC_TAYLOR = false;                       % true: eski Taylor yontemi (config.h ARC_TAYLOR)
    ideal = cdiv(rad * 157, 2000);
    if ARC_TAYLOR
        n = min(max(ideal, 12), 400);
        a  = cdiv(TWO_PI_Q14, n);
        a2 = cdiv(a * a, Q14);  a3 = cdiv(a2 * a, Q14);  a4 = cdiv(a3 * a, Q14);  a5 = cdiv(a4 * a, Q14);
        sstep = a - cdiv(a3, 6) + cdiv(a5, 120);
        cstep = Q14 - cdiv(a2, 2) + cdiv(a4, 24);
    else
        % Parca sayisi tablosu ve cos/sin (Q14), motion.c ile ayni
        TN = [12 16 24 32 48 64 96 128 192 256 384];
        TC = [14189 15137 15826 16069 16244 16305 16349 16364 16375 16379 16382];
        TS = [8192 6270 4240 3196 2139 1606 1072 804 536 402 268];
        i = numel(TN);
        while i > 1 && TN(i) > ideal, i = i - 1; end
        n = TN(i);  cstep = TC(i);  sstep = TS(i);
    end
    if ~ccw, sstep = -sstep; end
    cosk = Q14;  sink = 0;
    cr_prev = r0x * rey - r0y * rex;
    toplam = 0;
    fl = 1;                                   % RAMP_UP: ilk parca hizlanarak
    for k = 1:n + 4
        tmp  = cdiv(cosk * cstep - sink * sstep, Q14);
        sink = cdiv(sink * cstep + cosk * sstep, Q14);
        cosk = tmp;
        if mod(k, 16) == 0
            mag = isqrt(cosk * cosk + sink * sink);
            cosk = cdiv(cosk * Q14, mag);  sink = cdiv(sink * Q14, mag);
        end
        rx = cdiv(r0x * cosk - r0y * sink, Q14);
        ry = cdiv(r0x * sink + r0y * cosk, Q14);
        cr_now = rx * rey - ry * rex;
        dt = rx * rex + ry * rey;
        if dt > 0 && ((ccw && cr_prev > 0 && cr_now <= 0) || (~ccw && cr_prev < 0 && cr_now >= 0))
            break;
        end
        [p, ms] = hareket(p, cx + rx, cy + ry, p.feed, fl);
        toplam = toplam + ms;
        fl = 0;                               % aradaki parcalar tam hizda
        cr_prev = cr_now;
    end
    [p, ms] = hareket(p, tx, ty, p.feed, bitor(fl, 2));   % son parca: RAMP_DN
    toplam = toplam + ms;
end

% ------------------------------------------------------------------
function [p, ms] = hareket(p, tx, ty, f, flags)
    if nargin < 5, flags = 3; end             % RAMP_UP | RAMP_DN
    [ms, pts, t, p.cur] = git(p.x, p.y, tx, ty, f, flags, p.cur);
    p.x = tx;  p.y = ty;
    if ~isempty(pts)
        p.seg{end+1} = {pts, ~p.pen, p.t + t};
        p.t = p.t + t(end);
    end
end

% ------------------------------------------------------------------
function [ms, pts, zaman, cur] = git(x, y, tx, ty, f, flags, cur)
% Firmware'deki move_to + run_motion + tick_isr'in aynisi, tik tik.
% zaman: her noktaya ulasilan an (s), hareketin basindan itibaren
% cur: faz artisi (rampa); bir hareketten digerine tasinir
    ACC_DINC = 262;  START_INC = 2621;        % config.h: 500 mm/s^2, 5 mm/s
    dx = tx - x;  dy = ty - y;
    ms = 0;  pts = [];  zaman = [];
    if dx == 0 && dy == 0, return; end
    sx = 1 - 2 * (dx < 0);   sy = 1 - 2 * (dy < 0);
    ax = abs(dx);  ay = abs(dy);
    x_uzun = ax >= ay;
    if x_uzun, major = ax; minor = ay; else, major = ay; minor = ax; end

    % Cizginin boyu (adim), 32 bite sigdirma dahil
    a = ax;  b = ay;  sh = 0;
    while a > 32767 || b > 32767
        a = floor(a / 2);  b = floor(b / 2);  sh = sh + 1;
    end
    len = max(isqrt(a*a + b*b) * 2^sh, major);

    % Hiz -> hedef faz artisi
    v    = floor(f * 4 / 3);                 % adim/s
    base = floor(v * 65536 / 10000);
    inc  = min(max(floor(base * major / len), 1), 32768);

    % run_motion: rampa baslangici
    min_inc = min(inc, START_INC);
    if bitand(flags, 1) || cur < min_inc, cur = min_inc; end
    if cur > inc, cur = inc; end
    decel = false;  dec_on = bitand(flags, 2) ~= 0;  acc_steps = 0;
    if dec_on && ~bitand(flags, 1)
        n = floor((cur - min_inc) / ACC_DINC);
        acc_steps = floor(n * (cur + min_inc) * 5 / 65536);
    end

    diff = major - minor;  acc = floor(major / 2);
    faz = 0;  tik = 0;  kalan = major;  k = 1;
    pts = zeros(major + 1, 2);  pts(1,:) = [x y];
    zaman = zeros(major + 1, 1);
    while kalan > 0
        tik = tik + 1;
        faz = faz + cur;                      % motion_isr_step
        if faz >= 65536
            faz = faz - 65536;
            kisa = acc >= diff;               % Bresenham
            if kisa, acc = acc - diff; else, acc = acc + minor; end
            if x_uzun
                x = x + sx;  if kisa, y = y + sy; end
            else
                y = y + sy;  if kisa, x = x + sx; end
            end
            k = k + 1;
            pts(k,:) = [x y];
            zaman(k) = tik * 1e-4;            % 1 tik = 100 us
            kalan = kalan - 1;
            if kalan == 0, break; end
            if ~decel
                if cur < inc, acc_steps = acc_steps + 1; end
                if dec_on && kalan <= acc_steps, decel = true; end
            end
        end
        if mod(tik, 10) == 0                  % motion_isr_ms (1 ms)
            ms = ms + 1;
            if decel
                if cur >= min_inc + ACC_DINC, cur = cur - ACC_DINC; else, cur = min_inc; end
            elseif cur < inc
                cur = min(cur + ACC_DINC, inc);
            end
        end
    end
end

% ------------------------------------------------------------------
function v = sayi_oku(s)
% '12.5' -> 1250  (firmware gibi: mm x 100, en fazla 2 ondalik)
    neg = ~isempty(s) && s(1) == '-';
    s = regexprep(s, '^[+-]', '');
    if isempty(s) || isempty(regexp(s, '^\d*\.?\d*$', 'once')) || strcmp(s, '.')
        error('sayi');
    end
    parca = strsplit(s, '.');
    tam = str2double(parca{1});  if isnan(tam), tam = 0; end
    kes = 0;
    if numel(parca) > 1
        d = [parca{2} '00'];
        kes = str2double(d(1:2));
    end
    v = tam * 100 + kes;
    if neg, v = -v; end
end

function q = cdiv(a, b)
% C'deki gibi sifira dogru yuvarlayan tam sayi bolme
    q = fix(a / b);
end

function r = isqrt(n)
% Tam sayi karekok (asagi yuvarlanmis)
    r = floor(sqrt(n));
    while r * r > n, r = r - 1; end
    while (r + 1) * (r + 1) <= n, r = r + 1; end
end
