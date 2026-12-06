.class public Lcom/vivo/port/AodNit;
.super Ljava/lang/Object;

# OP13 port: the OnePlus panel's hardware AOD mode has two fixed levels (aod_light_mode_set:
# 1 = low ~10 nit, 0 = high ~50 nit) and ignores the backlight once in AOD. It enters that mode
# ~0.83 s after vivo starts its full-AOD fade, which always lasts 1200 ms here (vivo-services
# SmoothStep fallback, linear in log2(nit)). So the fade is aimed at T = S * (P/S)^(1/0.69):
# it then passes the panel level P exactly when the panel takes over -> no visible step.
# S = screen nit when the fade starts (FullAodBrightnessUtilsKt.brightnessNitToLevel input).

.field public static sNit:F

.method public static setNit(F)V
    .registers 1
    sput p0, Lcom/vivo/port/AodNit;->sNit:F
    return-void
.end method

.method public static map(FZ)F
    .registers 12
    const/4 v0, 0x0
    cmpg-float v0, p0, v0
    if-gez v0, :ok
    return p0
    :ok
    const/high16 v0, 0x41e80000    # 29.0f
    cmpg-float v0, p0, v0
    if-gtz v0, :high
    const-string v1, "persist.sys.port.aod_low_nit"
    const/high16 v2, 0x41200000    # 10.0f
    invoke-static {v1, v2}, Lcom/vivo/port/AodNit;->prop(Ljava/lang/String;F)F
    move-result v1
    const-string v2, "1"
    goto :write
    :high
    const-string v1, "persist.sys.port.aod_high_nit"
    const/high16 v2, 0x42480000    # 50.0f
    invoke-static {v1, v2}, Lcom/vivo/port/AodNit;->prop(Ljava/lang/String;F)F
    move-result v1
    const-string v2, "0"
    :write
    :try_start
    new-instance v0, Ljava/io/FileOutputStream;
    const-string v3, "/sys/kernel/oplus_display/aod_light_mode_set"
    invoke-direct {v0, v3}, Ljava/io/FileOutputStream;-><init>(Ljava/lang/String;)V
    invoke-virtual {v2}, Ljava/lang/String;->getBytes()[B
    move-result-object v3
    invoke-virtual {v0, v3}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v0}, Ljava/io/FileOutputStream;->close()V
    :try_end
    .catch Ljava/lang/Throwable; {:try_start .. :try_end} :written
    :written
    if-nez p1, :frompower
    return v1
    :frompower
    sget v0, Lcom/vivo/port/AodNit;->sNit:F
    const/high16 v2, 0x3f800000    # 1.0f
    cmpg-float v3, v0, v2
    if-gez v3, :have
    return v1
    :have
    # T = S * pow(P / S, 1 / 0.69)
    div-float v3, v1, v0
    float-to-double v4, v3
    const-wide v6, 0x3ff7303b5cc0ed74L    # 1.4492753623188406 = 1/0.69
    invoke-static {v4, v5, v6, v7}, Ljava/lang/Math;->pow(DD)D
    move-result-wide v4
    double-to-float v3, v4
    mul-float v3, v3, v0
    cmpg-float v4, v3, v2
    if-gez v4, :notlow
    move v3, v2
    :notlow
    const/high16 v2, 0x43fa0000    # 500.0f
    cmpl-float v4, v3, v2
    if-lez v4, :nothigh
    move v3, v2
    :nothigh
    return v3
.end method

# Panel AOD level in vivo nits (what vivo's backlight shows as that nit value); tunable live.
.method public static prop(Ljava/lang/String;F)F
    .registers 4
    :try_start
    const-string v0, ""
    invoke-static {p0, v0}, Landroid/os/SystemProperties;->get(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v0
    invoke-virtual {v0}, Ljava/lang/String;->isEmpty()Z
    move-result v1
    if-nez v1, :def
    invoke-static {v0}, Ljava/lang/Float;->parseFloat(Ljava/lang/String;)F
    move-result v0
    return v0
    :try_end
    .catch Ljava/lang/Throwable; {:try_start .. :try_end} :def
    :def
    return p1
.end method
