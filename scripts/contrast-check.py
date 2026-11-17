def lum(hexs):
    h = hexs.lstrip('#')
    r, g, b = (int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = f(r), f(g), f(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def ratio(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)

pairs = [
    ("text #0F172A on bg #FFFFFF (light)", "#0F172A", "#FFFFFF"),
    ("text-muted #475569 on bg #FFFFFF", "#475569", "#FFFFFF"),
    ("primary #1D4ED8 on bg #FFFFFF (link)", "#1D4ED8", "#FFFFFF"),
    ("primary-fg #FFFFFF on primary #1D4ED8 (button)", "#FFFFFF", "#1D4ED8"),
    ("priority-high #B91C1C on #FFFFFF", "#B91C1C", "#FFFFFF"),
    ("priority-medium #B45309 on #FFFFFF", "#B45309", "#FFFFFF"),
    ("priority-low #15803D on #FFFFFF", "#15803D", "#FFFFFF"),
    ("priority-verify #6D28D9 on #FFFFFF", "#6D28D9", "#FFFFFF"),
    ("text #E6EBF5 on bg #0B1220 (dark)", "#E6EBF5", "#0B1220"),
    ("text-muted #9AA7C0 on #0B1220", "#9AA7C0", "#0B1220"),
    ("primary #6EA2FF on #0B1220 (dark link)", "#6EA2FF", "#0B1220"),
    ("primary-fg #0B1220 on primary #6EA2FF (dark button)", "#0B1220", "#6EA2FF"),
    ("priority-high #FF8A8A on #0B1220", "#FF8A8A", "#0B1220"),
    ("priority-medium #F5B454 on #0B1220", "#F5B454", "#0B1220"),
    ("priority-low #6FD39A on #0B1220", "#6FD39A", "#0B1220"),
    ("priority-verify #B79CFF on #0B1220", "#B79CFF", "#0B1220"),
    ("text #0F172A on surface #F8FAFC", "#0F172A", "#F8FAFC"),
    ("text-muted #475569 on surface #F8FAFC", "#475569", "#F8FAFC"),
]
for name, fg, bg in pairs:
    r = ratio(fg, bg)
    verdict = "PASS 4.5" if r >= 4.5 else ("PASS 3.0 (large/UI only)" if r >= 3.0 else "FAIL")
    print(f"{r:5.2f}:1  {verdict:26s} {name}")
