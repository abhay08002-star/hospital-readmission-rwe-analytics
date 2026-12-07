Attribute VB_Name = "RefreshSummary"
Option Explicit
'=============================================================================
' RefreshSummary.bas  -  Hospital Readmission RWE workbook automation
'   RefreshSummary      : recompute rates/indices/flags, reapply conditional formatting,
'                         rebuild the "top segments" chart, stamp refresh time.
'   ImportMetricsCsv    : pick outputs\sql_all_strata.csv and load it into Cohort_Metrics,
'                         then call RefreshSummary (use after re-running the Python pipeline).
' Cohort_Metrics layout: A Dimension | B Level | C Encounters | D Readmits_30d | E Rate | F Index | G Flag
' Row 2 must be the "Overall" row.
'=============================================================================
Private Const SHEET_METRICS As String = "Cohort_Metrics"
Private Const SHEET_SUMMARY As String = "Executive Summary"
Private Const HIGH_INDEX As Double = 1.25     ' >= 125% of overall rate  -> HIGH
Private Const WATCH_INDEX As Double = 1.1     ' >= 110% of overall rate  -> WATCH
Private Const MIN_N As Long = 100             ' ignore tiny strata in the chart
Private Const TOP_N As Long = 10

Public Sub RefreshSummary()
    Dim wsM As Worksheet, wsS As Worksheet
    Dim lastRow As Long, r As Long, k As Long, j As Long, cnt As Long, highCount As Long
    Dim cs As ColorScale, fc As FormatCondition
    Dim lbl() As String, rate() As Double, tmpL As String, tmpR As Double
    Dim co As ChartObject, i As Long

    On Error GoTo Fail
    Application.ScreenUpdating = False

    Set wsM = ThisWorkbook.Worksheets(SHEET_METRICS)
    Set wsS = ThisWorkbook.Worksheets(SHEET_SUMMARY)
    lastRow = wsM.Cells(wsM.Rows.Count, "A").End(xlUp).Row
    If lastRow < 3 Then
        MsgBox "Cohort_Metrics has no data rows.", vbExclamation: GoTo Done
    End If

    ' 1) recompute derived columns --------------------------------------------
    wsM.Range("E2:E" & lastRow).Formula = "=IF(C2=0,0,D2/C2)"
    wsM.Range("F2:F" & lastRow).Formula = "=IF($E$2=0,0,E2/$E$2)"
    wsM.Range("G2:G" & lastRow).Formula = "=IF(ROW()=2,"""",IF(F2>=" & Trim(Str(HIGH_INDEX)) & _
        ",""HIGH"",IF(F2>=" & Trim(Str(WATCH_INDEX)) & ",""WATCH"","""")))"
    wsM.Range("E2:E" & lastRow).NumberFormat = "0.0%"
    wsM.Range("F2:F" & lastRow).NumberFormat = "0.00"
    Application.Calculate

    ' 2) conditional formatting ---------------------------------------------------
    wsM.Range("E2:G" & lastRow).FormatConditions.Delete
    Set cs = wsM.Range("E3:E" & lastRow).FormatConditions.AddColorScale(ColorScaleType:=2)
    cs.ColorScaleCriteria(1).FormatColor.Color = RGB(255, 255, 255)
    cs.ColorScaleCriteria(2).FormatColor.Color = RGB(232, 117, 26)
    Set fc = wsM.Range("G2:G" & lastRow).FormatConditions.Add(Type:=xlCellValue, Operator:=xlEqual, Formula1:="=""HIGH""")
    fc.Interior.Color = RGB(248, 203, 173): fc.Font.Bold = True: fc.Font.Color = RGB(156, 0, 6)
    Set fc = wsM.Range("G2:G" & lastRow).FormatConditions.Add(Type:=xlCellValue, Operator:=xlEqual, Formula1:="=""WATCH""")
    fc.Interior.Color = RGB(255, 235, 156): fc.Font.Color = RGB(156, 87, 0)

    ' 3) collect top strata (n >= MIN_N), selection-sort descending by rate ---------
    ReDim lbl(1 To lastRow): ReDim rate(1 To lastRow)
    cnt = 0
    For r = 3 To lastRow
        If wsM.Cells(r, "C").Value >= MIN_N Then
            cnt = cnt + 1
            lbl(cnt) = wsM.Cells(r, "A").Value & ": " & wsM.Cells(r, "B").Value
            rate(cnt) = wsM.Cells(r, "E").Value
        End If
    Next r
    For k = 1 To cnt - 1
        For j = k + 1 To cnt
            If rate(j) > rate(k) Then
                tmpR = rate(k): rate(k) = rate(j): rate(j) = tmpR
                tmpL = lbl(k): lbl(k) = lbl(j): lbl(j) = tmpL
            End If
        Next j
    Next k
    If cnt > TOP_N Then cnt = TOP_N
    wsM.Range("J1:K" & TOP_N + 1).ClearContents
    wsM.Range("J1").Value = "Segment": wsM.Range("K1").Value = "30-day readmission rate"
    For k = 1 To cnt
        wsM.Cells(k + 1, "J").Value = lbl(k): wsM.Cells(k + 1, "K").Value = rate(k)
    Next k
    wsM.Range("K2:K" & cnt + 1).NumberFormat = "0.0%"

    ' 4) rebuild chart (delete backwards to be safe) -----------------------------
    For i = wsS.ChartObjects.Count To 1 Step -1
        If wsS.ChartObjects(i).Name = "chtTopSegments" Then wsS.ChartObjects(i).Delete
    Next i
    Set co = wsS.ChartObjects.Add(Left:=wsS.Range("D22").Left, Top:=wsS.Range("D22").Top, Width:=440, Height:=270)
    co.Name = "chtTopSegments"
    With co.Chart
        .ChartType = xlBarClustered
        .SetSourceData Source:=wsM.Range("J1:K" & cnt + 1)
        .HasTitle = True
        .ChartTitle.Text = "Top " & cnt & " segments by 30-day readmission rate"
        .HasLegend = False
        .Axes(xlCategory).ReversePlotOrder = True
        .SeriesCollection(1).Format.Fill.ForeColor.RGB = RGB(232, 117, 26)
    End With

    ' 5) stamp ---------------------------------------------------------------------
    highCount = Application.WorksheetFunction.CountIf(wsM.Range("G2:G" & lastRow), "HIGH")
    wsS.Range("B3").Value = "Last refreshed: " & Format(Now, "yyyy-mm-dd hh:nn") & "  |  HIGH-priority strata: " & highCount
    MsgBox "Summary refreshed. HIGH-priority strata: " & highCount, vbInformation, "RefreshSummary"

Done:
    Application.ScreenUpdating = True
    Exit Sub
Fail:
    Application.ScreenUpdating = True
    MsgBox "RefreshSummary failed: " & Err.Number & " - " & Err.Description, vbCritical
End Sub

Public Sub ImportMetricsCsv()
    Dim fd As FileDialog, wsM As Worksheet, wbSrc As Workbook
    Dim lastSrc As Long, lastOld As Long
    On Error GoTo Fail
    Set fd = Application.FileDialog(msoFileDialogFilePicker)
    fd.Title = "Select outputs\sql_all_strata.csv"
    fd.Filters.Clear: fd.Filters.Add "CSV files", "*.csv"
    If fd.Show <> -1 Then Exit Sub

    Set wsM = ThisWorkbook.Worksheets(SHEET_METRICS)
    Set wbSrc = Workbooks.Open(fd.SelectedItems(1), ReadOnly:=True)
    lastSrc = wbSrc.Worksheets(1).Cells(wbSrc.Worksheets(1).Rows.Count, "A").End(xlUp).Row
    lastOld = wsM.Cells(wsM.Rows.Count, "A").End(xlUp).Row
    If lastOld >= 2 Then wsM.Range("A2:G" & lastOld).ClearContents
    wsM.Range("A2:D" & lastSrc).Value = wbSrc.Worksheets(1).Range("A2:D" & lastSrc).Value
    wbSrc.Close SaveChanges:=False
    RefreshSummary
    Exit Sub
Fail:
    MsgBox "Import failed: " & Err.Number & " - " & Err.Description, vbCritical
End Sub
