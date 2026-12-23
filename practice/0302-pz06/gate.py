"""Evaluate the recorded FC03 load tests. All decisions use integer ns."""
import json
import sys
from pathlib import Path
from statistics import median

BASE, NEW = "568e17f", "92c5f5b"
MS = 1_000_000
TOLERANCE = 5 * MS


def regression(old, new):
    if any(max(s) - min(s) > TOLERANCE for s in (old, new)):
        return "REPEAT"
    return "PASS" if median(new) <= median(old) + TOLERANCE else "RECHECK"


def evaluate(folder):
    data = [json.loads((folder / f"{v}-load.json").read_text()) for v in (BASE, NEW)]
    for key in ("python", "kernel", "cpu", "memory"):
        if data[0][key] != data[1][key]:
            raise ValueError(f"Different {key}")
    times = []
    for version, series in zip((BASE, NEW), data):
        rows = series["rows"]
        if (series["version"] != version or series["mode"] != "load"
                or [r["step"] for r in rows] != ["warmup", "1", "2", "3", "4", "5"]
                or not all(r["delay_ms"] == 200 and r["valid"] and r["complete"] == 1
                           and not r["error"] and len(r["tags"]) == 5 for r in rows)):
            raise ValueError(f"Incomplete or invalid series: {version}")
        times.append([r["time_ns"] for r in rows[1:]])
    old, new = times
    limits = {"period_ns": 1000*MS, "gap_ns": 5*MS, "time_ns": 2000*MS, "peak_kib": 64*1024}
    checks = {}
    for key, limit in limits.items():
        peak = max(r[key] for r in data[1]["rows"][1:])
        checks[key] = dict(peak=peak, limit=limit, passed=peak <= limit)
    return dict(base=BASE, candidate=NEW, delay_ms=200, acceptance=checks,
                medians_ns=list(map(median, times)),
                spans_ns=[max(t)-min(t) for t in times],
                limit_ns=median(old)+TOLERANCE, delta_ns=median(new)-median(old),
                regression=regression(old, new), blocking=False)


def run(folder):
    report = evaluate(folder)
    (folder / "gate.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def show(folder):
    import tkinter as tk
    from tkinter import ttk

    win = tk.Tk()
    win.title("mini-scada    /    Quality Gate v2")
    win.geometry("832x340+0+0")
    win.option_add("*Font", "DejaVu\\ Sans 12")
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview", rowheight=39, font=("DejaVu Sans", 12))
    style.configure("Treeview.Heading", font=("DejaVu Sans", 11, "bold"))
    bar = ttk.Frame(win)
    bar.pack(fill="x", padx=12, pady=9)
    ttk.Label(bar, text=f"FC03   /   200 мс      {BASE}  →  {NEW}").pack(side="left")
    table = ttk.Treeview(win, columns=list("abcd"), show="headings", height=5)
    for col, width, title in zip("abcd", (270, 162, 155, 175),
                                 ("Проверка", "Замер", "Предел", "Решение")):
        table.heading(col, text=title)
        table.column(col, width=width, anchor="center")
    table.pack(fill="x", padx=12)
    status = ttk.Label(win, text="Выберите «Рассчитать»")
    status.pack(pady=9)
    table.tag_configure("pass", foreground="#155845", background="#eef8f3")
    table.tag_configure("fail", foreground="#923d20", background="#fff2e8")

    def refresh():
        table.delete(*table.get_children())
        result = run(folder)
        for key, name, div, unit in [
            ("period_ns", "FR-01 · период", MS, "мс"),
            ("gap_ns", "NFR-01 · пауза", MS, "мс"),
            ("time_ns", "Обмен FC03", MS, "мс"),
            ("peak_kib", "Пик RSS", 1024, "МиБ"),
        ]:
            c = result["acceptance"][key]
            ok = c["passed"]
            table.insert("", "end", values=(name, f"{c['peak']/div:.3f} {unit}",
                         f"≤ {c['limit']/div:g} {unit}", "Пройдено" if ok else "Превышение"),
                         tags=("pass" if ok else "fail",))
        ok = result["regression"] == "PASS"
        old, new = result["medians_ns"]
        table.insert("", "end", values=("PERF-01 · медиана", f"{new/MS:.3f} мс",
                     f"≤ {result['limit_ns']/MS:.3f} мс",
                     "Без регрессии" if ok else "Перепроверить"), tags=("pass" if ok else "fail",))
        status.configure(text=f"База {old/MS:.3f} мс     Допуск +5 мс     Изменение "
                         f"{(new-old)/MS:+.3f} мс     Без блокировки")

    ttk.Button(bar, text="Рассчитать", command=refresh).pack(side="right")
    win.mainloop()


if __name__ == "__main__":
    path = Path("results")
    if "--gui" in sys.argv:
        show(path)
    else:
        print(json.dumps(run(path), indent=2))
