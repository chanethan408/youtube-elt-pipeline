# Power BI measures

The report uses these five DAX measures. All respect the current filter context.
Measures guarded by `HASONEVALUE` return blank unless exactly one observation
date is in context.

## Observed Videos

Distinct videos observed on the selected date.

```dax
Observed Videos =
IF(
    HASONEVALUE(ObservationDates[Date]),
    DISTINCTCOUNT(Performance[VIDEO_ID])
)
```

## Tracked Video Views

Sum of cumulative view counts for videos observed on the selected date.

```dax
Tracked Video Views =
IF(
    HASONEVALUE(ObservationDates[Date]),
    SUM(Performance[CUMULATIVE_VIEWS])
)
```

## Net Daily Views

Sum of signed view changes with valid consecutive-date comparisons.

```dax
Net Daily Views =
IF(
    HASONEVALUE(ObservationDates[Date]),
    SUM(Performance[DAILY_VIEWS])
)
```

## Videos With Daily Comparison

Count of observations with a nonblank daily view change, including zero and
negative changes. At the video/date fact grain, this counts comparable videos.

```dax
Videos With Daily Comparison =
IF(
    HASONEVALUE(ObservationDates[Date]),
    COUNT(Performance[DAILY_VIEWS])
)
```

## Snapshot Count

Number of video/date fact rows in context, including across multiple dates.
The date slicer uses this measure to show dates with observations.

```dax
Snapshot Count = COUNTROWS(Performance)
```
