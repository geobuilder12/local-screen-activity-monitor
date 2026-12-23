# Weekly summary — how time is counted

This tracker is **local and approximate by design**. It uses **foreground window focus** and **mouse idle**, not keystroke logging or network calendars.

## What gets recorded

Each **segment** in `activity_time.db` has:

- `start_ts` / `end_ts` (ISO local timestamps)
- **Duration** = `end − start` (open segments count until now for “today” views)
- **project** (The Turn, Yard IQ, Leisure, Game, Other, Idle/Away, or your labels)
- **activity** (short phrase from window title, rules, vision, or your correction)
- **app_name** and **window_title**
- **source**: `rule`, `user_correction`, `vision`, or `idle`

`focus_events.log` records window changes and vision calls (no screenshots).  
`mouse_log.jsonl` samples pointer position every `MOUSE_LOG_INTERVAL_SECONDS` (default 30s).

## Focused hours vs idle

| Bucket | Meaning |
|--------|---------|
| **Project hours** | Segments where `idle = 0` and `project ≠ Idle/Away` |
| **Idle/Away** | Mouse unchanged ≥ `IDLE_THRESHOLD_SECONDS` (default 5 minutes) |

**Weekly focused hours for a project** = sum of that project’s segment durations in the calendar week (Monday 00:00 local through next Monday), **excluding** Idle/Away segments.

Idle is **not** subtracted from inside a project segment; instead, sustained stillness **closes** the work segment and opens Idle/Away. That keeps the math simple and auditable.

## Classification order

1. **User corrections** (from the Correct button) matched on app name + title substring  
2. **`rules.json`** patterns on app name + window title  
3. **Ollama vision** on window change (unless a confident rule matched and `SKIP_VISION_WHEN_RULE_MATCHES` is true) and on **recheck** every `RECHECK_INTERVAL_SECONDS` (default 180s) for the same window  

Vision adjusts **activity** text and may move ambiguous sessions to **Leisure** if the phrase matches `leisure_from_vision` in `rules.json`.

## Viewing the weekly report

- Click **Week** in the overlay, or run:

```bash
python -c "from weekly_summary import weekly_report; print(weekly_report())"
```

## Limits (accuracy claim)

- **Project hours** = **focused foreground-window time** from stored segments, excluding Idle/Away.
- **Editor or IDE names do not assign a project.** A title that is only a filename (e.g. `screen_monitor.py` in Cursor) counts as **Other** until you add a **Correct** rule or the title itself contains a project name (e.g. “the turn”).
- Misses very short window switches between poll ticks (default 2s).  
- Wayland may hide or freeze window titles.  
- Vision is only as good as `moondream` (or your chosen model) and a downscaled screenshot.  
- Games and browsers with generic titles (“Google Chrome”) need title-specific corrections.

## Attention & delegation (Week dialog)

The **Week** report adds local rollups from `activity_time.db`:

- Top **window titles** and **activities** by focused hours this week  
- **Possibly delegable** items: activities that repeat and match a small local keyword list (email, calendar, data entry, etc.) — a hint only, not automated advice over the network