.class public final Lop13/PortedBy;
.super Ljava/lang/Object;
.source "PortedBy.java"

# OP13 port: adds a "Ported by / palaziks" row to About phone, directly under Processor.
# Called from the end of the Processor controller's bind method (eg.r.e(View)).
# Built in code with the same row class the layout uses, so no resource is added or changed.

.field public static final ROW_ID:I = 0x0f0a0001

.method public static add(Landroid/view/View;)V
    .registers 7

    if-nez p0, :have_row
    return-void

    :have_row
    invoke-virtual {p0}, Landroid/view/View;->getParent()Landroid/view/ViewParent;
    move-result-object v0
    instance-of v1, v0, Landroid/view/ViewGroup;
    if-nez v1, :have_parent
    return-void

    :have_parent
    check-cast v0, Landroid/view/ViewGroup;
    const v1, 0x0f0a0001
    invoke-virtual {v0, v1}, Landroid/view/ViewGroup;->findViewById(I)Landroid/view/View;
    move-result-object v2
    if-eqz v2, :create
    return-void

    :create
    new-instance v2, Lcom/vivo/settings/aboutphone/deviceinfo/VivoDeviceInfoLayout;
    invoke-virtual {p0}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v3
    invoke-direct {v2, v3}, Lcom/vivo/settings/aboutphone/deviceinfo/VivoDeviceInfoLayout;-><init>(Landroid/content/Context;)V
    invoke-virtual {v2, v1}, Landroid/view/View;->setId(I)V
    const-string v3, "Ported by"
    invoke-virtual {v2, v3}, Lcom/vivo/settings/aboutphone/deviceinfo/VivoDeviceInfoLayout;->setTitle(Ljava/lang/String;)V
    const-string v3, "palaziks"
    invoke-virtual {v2, v3}, Lcom/vivo/settings/aboutphone/deviceinfo/VivoDeviceInfoLayout;->setSummary(Ljava/lang/String;)V

    # same layout params (width/height/marginTop) as the Processor row
    invoke-virtual {v0, p0}, Landroid/view/ViewGroup;->indexOfChild(Landroid/view/View;)I
    move-result v4
    add-int/lit8 v4, v4, 0x1
    invoke-virtual {p0}, Landroid/view/View;->getLayoutParams()Landroid/view/ViewGroup$LayoutParams;
    move-result-object v3
    instance-of v5, v3, Landroid/widget/LinearLayout$LayoutParams;
    if-eqz v5, :plain
    new-instance v5, Landroid/widget/LinearLayout$LayoutParams;
    check-cast v3, Landroid/widget/LinearLayout$LayoutParams;
    invoke-direct {v5, v3}, Landroid/widget/LinearLayout$LayoutParams;-><init>(Landroid/widget/LinearLayout$LayoutParams;)V
    invoke-virtual {v0, v2, v4, v5}, Landroid/view/ViewGroup;->addView(Landroid/view/View;ILandroid/view/ViewGroup$LayoutParams;)V
    return-void

    :plain
    invoke-virtual {v0, v2, v4}, Landroid/view/ViewGroup;->addView(Landroid/view/View;I)V
    return-void
.end method
