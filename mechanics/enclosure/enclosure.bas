
' =====================================================================
'  XY Cizim Makinesi - PIC16F877A elektronik kutusu + kapak
'  SOLIDWORKS 2025 VBA makrosu  (olculer mm)
'
'  KULLANIM
'   1) SOLIDWORKS > Araclar > Makro > Yeni...  -> KutuMakrosu.swp diye kaydedin
'   2) Acilan VBA penceresinde icindeki kodu tamamen silin, bu dosyanin
'      tamamini yapistirin (ya da Dosya > Dosya Al ile bu .bas dosyasini alin)
'   3) F5. Sorulan klasore KUTU.SLDPRT, KAPAK.SLDPRT ve STL'leri kaydedilir.
'
'  Olculeri degistirmek icin asagidaki Const satirlarini duzenleyin.
'  Koordinatlar: kutunun merkezi orijinde; X uzunluk, Y yukari, +Z on yuz.
' =====================================================================
Option Explicit

Const L As Double = 165   ' Dis uzunluk (X), mm
Const W As Double = 90   ' Dis genislik (Z)
Const H As Double = 50   ' Govde yuksekligi (Y), kapak haric
Const T As Double = 2.5   ' Duvar kalinligi
Const TF As Double = 2.5   ' Taban kalinligi
Const TL As Double = 2.5   ' Kapak kalinligi
Const KOLON_D As Double = 8   ' Kose kolonu capi (kapak vidalari)
Const KOLON_X As Double = 77.5   ' Kolon merkezi X (L'den hesaplandi)
Const KOLON_Z As Double = 40   ' Kolon merkezi Z
Const PILOT As Double = 2.6   ' M3 vida pilot deligi (plastige vidalanir)
Const KAPAK_DELIK As Double = 3.4   ' Kapakta M3 gecis deligi
Const KART_CX As Double = -30   ' --- 70x90 pertinaks: merkez X
Const KART_CZ As Double = 0
Const KART_DX As Double = 84   ' Pertinaks delik araligi X  (KUMPASLA OLCUN)
Const KART_DZ As Double = 64   ' Pertinaks delik araligi Z  (KUMPASLA OLCUN)
Const AYAK_H As Double = 6   ' Kartin tabandan yuksekligi
Const AYAK_D As Double = 6
Const LM_CX As Double = 48   ' --- LM2596 modulu merkezi
Const LM_CZ As Double = -18
Const LM_DX As Double = 30   ' LM2596 capraz delik araligi X (OLCUN)
Const LM_DZ As Double = 16   ' LM2596 capraz delik araligi Z (OLCUN)
Const DC_X As Double = -60   ' --- ON YUZ (+Z): 5.5x2.1 panel DC jak
Const DC_Y As Double = 27
Const DC_D As Double = 11.2
Const ANH_X As Double = -35   ' 12 V acma/kapama anahtari (KCD1 19x13)
Const ANH_Y As Double = 27
Const ANH_W As Double = 19.2
Const ANH_H As Double = 13
Const BTN_X As Double = 8   ' 12 mm panel butonu (RB0)
Const BTN_Y As Double = 27
Const BTN_D As Double = 12.2
Const LED_X As Double = 26   ' 5 mm LED
Const LED_Y As Double = 27
Const LED_D As Double = 5.2
Const USB_X As Double = 55   ' USB-TTL kablo deligi
Const USB_Y As Double = 10
Const USB_W As Double = 12
Const USB_H As Double = 8
Const KAB_X As Double = -30   ' --- ARKA YUZ (-Z): motor/servo/switch kablo cikisi
Const KAB_Y As Double = 32
Const KAB_W As Double = 50
Const KAB_H As Double = 10
Const HAV_N As Double = 5   ' --- YAN YUZLER: havalandirma yarik sayisi
Const HAV_W As Double = 2.5
Const HAV_H As Double = 25
Const HAV_ARA As Double = 6
Const HAV_Y As Double = 27
Const FAN_X As Double = -30   ' --- KAPAK: 30 mm fan
Const FAN_Z As Double = 0
Const FAN_D As Double = 28
Const FAN_VIDA As Double = 24
Const FAN_VIDA_D As Double = 3.2
Const LCD_VAR As Boolean = False   ' True yaparsaniz kapaga 16x2 LCD penceresi acilir
Const LCD_X As Double = 40
Const LCD_Z As Double = 0
Const LCD_W As Double = 71
Const LCD_H As Double = 24
Const LCD_VX As Double = 75
Const LCD_VZ As Double = 31
Const LCD_VIDA_D As Double = 3.2

Dim swApp As Object
Dim m As Object
Dim Atlanan As String
Dim Notlar As String

Function MM(v As Double) As Double
    MM = v / 1000#
End Function

' Ust duzlem taslaginda taslak Y = model -Z
Function TZ(z As Double) As Double
    TZ = -z
End Function

' Dil bagimsiz: agactaki 1.,2.,3. duzlem = On, Ust, Sag
Function Duzlem(idx As Integer) As Object
    Dim f As Object, n As Integer
    Set f = m.FirstFeature
    Do While Not f Is Nothing
        If f.GetTypeName2 = "RefPlane" Then
            n = n + 1
            If n = idx Then
                Set Duzlem = f
                Exit Function
            End If
        End If
        Set f = f.GetNextFeature
    Loop
    Set Duzlem = Nothing
End Function

Sub TaslakAc(idx As Integer, adim As String)
    Dim p As Object
    m.ClearSelection2 True
    Set p = Duzlem(idx)
    If p Is Nothing Then Hata adim & " (duzlem bulunamadi)"
    p.Select2 False, 0
    m.SketchManager.InsertSketch True
    m.SketchManager.AddToDB = True
    m.SketchManager.DisplayWhenAdded = False
End Sub

Sub TaslakKapat()
    m.SketchManager.AddToDB = False
    m.SketchManager.DisplayWhenAdded = True
    m.SketchManager.InsertSketch True
    m.ClearSelection2 True
    m.FeatureByPositionReverse(0).Select2 False, 0
End Sub

Sub Dikdortgen(cx As Double, cy As Double, w As Double, h As Double)
    m.SketchManager.CreateCenterRectangle MM(cx), MM(cy), 0, MM(cx + w / 2), MM(cy + h / 2), 0
End Sub

Sub Daire(cx As Double, cy As Double, d As Double)
    m.SketchManager.CreateCircleByRadius MM(cx), MM(cy), 0, MM(d / 2)
End Sub

Sub Govde(derinlik As Double, ters As Boolean, adim As String)
    Dim f As Object
    Set f = m.FeatureManager.FeatureExtrusion3(True, False, ters, 0, 0, MM(derinlik), MM(derinlik), _
        False, False, False, False, 0, 0, False, False, False, False, True, True, True, 0, 0, False)
    If f Is Nothing Then Hata adim
    m.ClearSelection2 True
End Sub

' Kesmeyi sirayla dener: 1) tamamen kes  2) tamamen kes, ters yon
' 3) 200 mm kor kes  4) 200 mm kor kes, ters yon. (2 ve 4 sadece tersDene=True ise)
Function KesDene(ters As Boolean, adim As String, tersDene As Boolean) As Boolean
    Dim f As Object, k As Integer, d As Boolean, uc As Integer, sk As Object
    Set sk = m.FeatureByPositionReverse(0)
    For k = 1 To 4
        d = ters
        If k = 2 Or k = 4 Then
            If Not tersDene Then GoTo sonraki
            d = Not ters
        End If
        If k <= 2 Then uc = 1 Else uc = 0
        m.ClearSelection2 True
        sk.Select2 False, 0
        Set f = m.FeatureManager.FeatureCut4(True, False, d, uc, 0, 0.2, 0.2, _
            False, False, False, False, 0, 0, False, False, False, False, False, True, True, True, True, False, 0, 0, False, False)
        If Not f Is Nothing Then
            If k > 1 Then Notlar = Notlar & "- " & adim & ": " & k & ". yontemle acildi" & vbCrLf
            m.ClearSelection2 True
            KesDene = True
            Exit Function
        End If
sonraki:
    Next k
    m.ClearSelection2 True
    Atlanan = Atlanan & "- " & adim & vbCrLf
    KesDene = False
End Function

Sub KesZorunlu(ters As Boolean, adim As String)
    If Not KesDene(ters, adim, False) Then Hata adim
End Sub

Sub Hata(adim As String)
    MsgBox "Makro su adimda durdu: " & adim & vbCrLf & _
           "Bu mesaji ve SOLIDWORKS surumunu Claude'a iletin.", vbExclamation, "Kutu makrosu"
    End
End Sub

Function YeniParca() As Object
    Dim sablon As String
    sablon = swApp.GetUserPreferenceStringValue(8)   ' swDefaultTemplatePart
    If sablon = "" Then
        sablon = InputBox("Varsayilan parca sablonu bulunamadi. Bir .prtdot dosyasinin tam yolunu girin:", "Kutu makrosu")
    End If
    Set YeniParca = swApp.NewDocument(sablon, 0, 0, 0)
    If YeniParca Is Nothing Then Hata "Yeni parca acilamadi (sablon: " & sablon & ")"
End Function

Sub Kaydet(klasor As String, ad As String)
    Dim e As Long
    m.ForceRebuild3 False
    e = m.SaveAs3(klasor & "\" & ad & ".SLDPRT", 0, 1)
    If e <> 0 Then MsgBox ad & ".SLDPRT kaydedilemedi (kod " & e & ")", vbExclamation
    e = m.SaveAs3(klasor & "\" & ad & ".STL", 0, 1)
End Sub

' ------------------------------------------------------------------ KUTU
Sub Kutu()
    Dim i As Integer, z0 As Double
    Set m = YeniParca()

    ' 1) Dis blok
    TaslakAc 2, "dis blok"
    Dikdortgen 0, 0, L, W
    TaslakKapat
    Govde H, False, "dis blok"

    ' 2) Ic bosluk (alttan yukari tamamen)
    TaslakAc 2, "ic bosluk"
    Dikdortgen 0, 0, L - 2 * T, W - 2 * T
    TaslakKapat
    KesZorunlu False, "ic bosluk"

    ' 3) Taban
    TaslakAc 2, "taban"
    Dikdortgen 0, 0, L - 2 * T, W - 2 * T
    TaslakKapat
    Govde TF, False, "taban"

    ' 4) Kose kolonlari (kapak vidalari)
    TaslakAc 2, "kose kolonlari"
    Daire KOLON_X, TZ(KOLON_Z), KOLON_D
    Daire -KOLON_X, TZ(KOLON_Z), KOLON_D
    Daire KOLON_X, TZ(-KOLON_Z), KOLON_D
    Daire -KOLON_X, TZ(-KOLON_Z), KOLON_D
    TaslakKapat
    Govde H, False, "kose kolonlari"

    ' 5) Kart ve LM2596 ayaklari
    TaslakAc 2, "kart ayaklari"
    Daire KART_CX - KART_DX / 2, TZ(KART_CZ - KART_DZ / 2), AYAK_D
    Daire KART_CX + KART_DX / 2, TZ(KART_CZ - KART_DZ / 2), AYAK_D
    Daire KART_CX - KART_DX / 2, TZ(KART_CZ + KART_DZ / 2), AYAK_D
    Daire KART_CX + KART_DX / 2, TZ(KART_CZ + KART_DZ / 2), AYAK_D
    Daire LM_CX - LM_DX / 2, TZ(LM_CZ + LM_DZ / 2), AYAK_D
    Daire LM_CX + LM_DX / 2, TZ(LM_CZ - LM_DZ / 2), AYAK_D
    TaslakKapat
    Govde TF + AYAK_H, False, "kart ayaklari"

    ' 6) Pilot delikleri: kolonlar, kart ayaklari, LM2596 ayaklari (ayri ayri)
    TaslakAc 2, "pilot: kose kolonlari"
    Daire KOLON_X, TZ(KOLON_Z), PILOT
    Daire -KOLON_X, TZ(KOLON_Z), PILOT
    Daire KOLON_X, TZ(-KOLON_Z), PILOT
    Daire -KOLON_X, TZ(-KOLON_Z), PILOT
    TaslakKapat
    KesDene True, "pilot: kose kolonlari", True

    TaslakAc 2, "pilot: kart ayaklari"
    Daire KART_CX - KART_DX / 2, TZ(KART_CZ - KART_DZ / 2), PILOT
    Daire KART_CX + KART_DX / 2, TZ(KART_CZ - KART_DZ / 2), PILOT
    Daire KART_CX - KART_DX / 2, TZ(KART_CZ + KART_DZ / 2), PILOT
    Daire KART_CX + KART_DX / 2, TZ(KART_CZ + KART_DZ / 2), PILOT
    TaslakKapat
    KesDene True, "pilot: kart ayaklari", True

    TaslakAc 2, "pilot: LM2596 ayaklari"
    Daire LM_CX - LM_DX / 2, TZ(LM_CZ + LM_DZ / 2), PILOT
    Daire LM_CX + LM_DX / 2, TZ(LM_CZ - LM_DZ / 2), PILOT
    TaslakKapat
    KesDene True, "pilot: LM2596 ayaklari", True

    ' 7) On yuz (+Z): DC jak, anahtar, buton, LED, USB
    TaslakAc 1, "on yuz delikleri"
    Daire DC_X, DC_Y, DC_D
    Dikdortgen ANH_X, ANH_Y, ANH_W, ANH_H
    Daire BTN_X, BTN_Y, BTN_D
    Daire LED_X, LED_Y, LED_D
    Dikdortgen USB_X, USB_Y, USB_W, USB_H
    TaslakKapat
    KesDene False, "on yuz delikleri", False

    ' 8) Arka yuz (-Z): kablo cikisi
    TaslakAc 1, "arka kablo cikisi"
    Dikdortgen KAB_X, KAB_Y, KAB_W, KAB_H
    TaslakKapat
    KesDene True, "arka kablo cikisi", False

    ' 9) Yan yuzler: havalandirma (+X ve -X)
    z0 = -(HAV_N - 1) * HAV_ARA / 2
    TaslakAc 3, "sag havalandirma"
    For i = 0 To HAV_N - 1
        Dikdortgen z0 + i * HAV_ARA, HAV_Y, HAV_W, HAV_H
    Next i
    TaslakKapat
    KesDene False, "sag havalandirma", False
    TaslakAc 3, "sol havalandirma"
    For i = 0 To HAV_N - 1
        Dikdortgen z0 + i * HAV_ARA, HAV_Y, HAV_W, HAV_H
    Next i
    TaslakKapat
    KesDene True, "sol havalandirma", False
End Sub

' ------------------------------------------------------------------ KAPAK
Sub Kapak()
    Set m = YeniParca()
    TaslakAc 2, "kapak plakasi"
    Dikdortgen 0, 0, L, W
    TaslakKapat
    Govde TL, False, "kapak plakasi"

    TaslakAc 2, "kapak delikleri"
    Daire KOLON_X, TZ(KOLON_Z), KAPAK_DELIK
    Daire -KOLON_X, TZ(KOLON_Z), KAPAK_DELIK
    Daire KOLON_X, TZ(-KOLON_Z), KAPAK_DELIK
    Daire -KOLON_X, TZ(-KOLON_Z), KAPAK_DELIK
    Daire FAN_X, TZ(FAN_Z), FAN_D
    Daire FAN_X - FAN_VIDA / 2, TZ(FAN_Z - FAN_VIDA / 2), FAN_VIDA_D
    Daire FAN_X + FAN_VIDA / 2, TZ(FAN_Z - FAN_VIDA / 2), FAN_VIDA_D
    Daire FAN_X - FAN_VIDA / 2, TZ(FAN_Z + FAN_VIDA / 2), FAN_VIDA_D
    Daire FAN_X + FAN_VIDA / 2, TZ(FAN_Z + FAN_VIDA / 2), FAN_VIDA_D
    If LCD_VAR Then
        Dikdortgen LCD_X, TZ(LCD_Z), LCD_W, LCD_H
        Daire LCD_X - LCD_VX / 2, TZ(LCD_Z - LCD_VZ / 2), LCD_VIDA_D
        Daire LCD_X + LCD_VX / 2, TZ(LCD_Z - LCD_VZ / 2), LCD_VIDA_D
        Daire LCD_X - LCD_VX / 2, TZ(LCD_Z + LCD_VZ / 2), LCD_VIDA_D
        Daire LCD_X + LCD_VX / 2, TZ(LCD_Z + LCD_VZ / 2), LCD_VIDA_D
    End If
    TaslakKapat
    KesDene False, "kapak delikleri", True
End Sub

' ------------------------------------------------------------------ ANA
Sub main()
    Dim klasor As String
    Atlanan = "": Notlar = ""
    Set swApp = Application.SldWorks
    klasor = InputBox("Dosyalar hangi klasore kaydedilsin?", "Kutu makrosu", "C:\CizimMakinesi")
    If klasor = "" Then Exit Sub
    If Right(klasor, 1) = "\" Then klasor = Left(klasor, Len(klasor) - 1)
    If Dir(klasor, vbDirectory) = "" Then MkDir klasor

    Kutu
    Kaydet klasor, "KUTU"
    Kapak
    Kaydet klasor, "KAPAK"

    Dim msj As String
    msj = "Tamam. Olusturulan dosyalar:" & vbCrLf & _
          klasor & "\KUTU.SLDPRT ve KUTU.STL" & vbCrLf & _
          klasor & "\KAPAK.SLDPRT ve KAPAK.STL"
    If Notlar <> "" Then msj = msj & vbCrLf & vbCrLf & "Notlar:" & vbCrLf & Notlar
    If Atlanan <> "" Then
        msj = msj & vbCrLf & "ACILAMAYAN DELIKLER (elle acin, Claude'a bildirin):" & vbCrLf & Atlanan
        MsgBox msj, vbExclamation, "Kutu makrosu"
    Else
        MsgBox msj, vbInformation, "Kutu makrosu"
    End If
End Sub
