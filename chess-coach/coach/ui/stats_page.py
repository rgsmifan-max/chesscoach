"""Page « Statistiques » : tout sur ton jeu, en chiffres et en graphiques."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..chessutil import san_fr
from ..plans import PLANS, plan_history
from ..progress import before_after, compute_progress, theme_history
from ..stats import compute_stats
from . import theme
from .widgets import TREND_STYLE, BarChart, Card, CompareCard, MultiLineChart, StatCard, label

RESULT_FR = {"win": "victoire", "loss": "défaite", "draw": "nulle", "": "?"}


def make_table(headers: list[str], rows: list[list], stretch_first: bool = True) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setAlternatingRowColors(True)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            it = QTableWidgetItem(str(v))
            if c > 0:
                it.setTextAlignment(Qt.AlignCenter)
            t.setItem(r, c, it)
    hh = t.horizontalHeader()
    for c in range(len(headers)):
        hh.setSectionResizeMode(c, QHeaderView.Stretch if (c == 0 and stretch_first) else QHeaderView.ResizeToContents)
    t.resizeRowsToContents()
    h = t.horizontalHeader().sizeHint().height() + sum(t.rowHeight(r) for r in range(len(rows))) + 8
    t.setMinimumHeight(min(420, h))
    t.setMaximumHeight(max(60, h))
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    return t


def _rolling(vals: list, k: int = 5) -> list:
    out = []
    for i in range(len(vals)):
        window = [v for v in vals[max(0, i - k + 1): i + 1] if v is not None]
        out.append(sum(window) / len(window) if window else None)
    return out


def _epg(x) -> str:
    """Nombre d'erreurs par partie, en mots simples."""
    if not x:
        return "0 erreur"
    v = _num(x)
    return f"{v} erreur{'s' if x >= 2 else ''}"


def _num(x) -> str:
    return f"{x or 0:.1f}".replace(".", ",").replace(",0", "")


def _score_row(name: str, sc: dict) -> list:
    if not sc["games"]:
        return [name, 0, "—", "—", "—"]
    return [name, sc["games"], f"{sc['wins']} / {sc['draws']} / {sc['losses']}", f"{sc['score']:.0f}%", f"{sc['accuracy']:.0f}%"]


class StatsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll)
        self._dirty = True
        self._show_adv = False
        self._notion = None

    def showEvent(self, e):
        super().showEvent(e)
        if self._dirty:
            self.refresh()

    def mark_dirty(self):
        self._dirty = True
        if self.isVisible():
            self.refresh()

    def refresh(self):
        self._dirty = False
        body = QWidget()
        body.setObjectName("page")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(16)
        head = QHBoxLayout()
        head.addWidget(label("📊 Mes statistiques", "h1"), 1)
        b = QPushButton("↻ Actualiser")
        b.clicked.connect(self.refresh)
        head.addWidget(b)
        lay.addLayout(head)
        s = compute_stats(self.ctx.db)
        if not s.get("n"):
            lay.addWidget(label("Analyse quelques parties : tes statistiques apparaîtront ici.", "muted", wrap=True))
            lay.addStretch()
            self.scroll.setWidget(body)
            return

        self._simple(lay, s)
        self.adv_btn = QPushButton("📊 Voir toutes les statistiques détaillées  ▼")
        self.adv_btn.setCheckable(True)
        lay.addWidget(self.adv_btn)
        adv = QWidget()
        adv.setObjectName("page")
        alay = QVBoxLayout(adv)
        alay.setContentsMargins(0, 0, 0, 0)
        alay.setSpacing(16)
        adv.setVisible(self._show_adv)
        self.adv_btn.setChecked(self._show_adv)

        def toggle(on):
            self._show_adv = on
            adv.setVisible(on)
            self.adv_btn.setText("📊 Masquer les statistiques détaillées  ▲" if on else
                                 "📊 Voir toutes les statistiques détaillées  ▼")
        self.adv_btn.toggled.connect(toggle)
        toggle(self._show_adv)
        lay.addWidget(adv)

        # ----- ce qu'il faut retenir
        c = Card("🧠 Ce que disent tes statistiques")
        for t in s["insights"]:
            c.lay.addWidget(label("• " + t, wrap=True))
        alay.addWidget(c)

        # ----- chiffres clés
        o = s["overall"]
        row = QHBoxLayout()
        st = s["streak"]
        streak_txt = {"win": "victoire(s)", "loss": "défaite(s)", "draw": "nulle(s)"}.get(st["type"], "")
        for cap, val, sub in (
            ("Parties analysées", str(s["n"]), f"{o['wins']} V · {o['draws']} N · {o['losses']} D"),
            ("Score", f"{o['score']:.0f}%", "victoire = 1, nulle = ½"),
            ("Précision moyenne", f"{o['accuracy']:.0f}%", "sur tous tes coups"),
            ("Perte moyenne", f"{s['acpl']:.0f}", "centipions perdus par coup (plus c'est bas, mieux c'est)"),
            ("Parties sans grosse erreur", str(s["clean_games"]), "aucune gaffe, erreur ou occasion manquée"),
            ("Série en cours", f"{st['current']} {streak_txt}", f"meilleure série de victoires : {st['best_win']}"),
        ):
            row.addWidget(StatCard(cap, val, sub))
        alay.addLayout(row)

        # ----- précision par phase et évolution
        grid = QGridLayout()
        grid.setSpacing(16)
        c1 = Card("Précision par phase de jeu")
        bc = BarChart("", "%")
        pa = s["phase_acc"]
        bc.set_items([(n, pa[k], c) for k, n, c in (("ouverture", "Ouverture", "#5aa9ff"), ("milieu", "Milieu de jeu", "#f0c15c"),
                                                     ("finale", "Finale", "#81b64c")) if k in pa])
        c1.lay.addWidget(bc)
        c1.lay.addWidget(label("La précision va de 0 à 100 % : 100 % = tous les coups de l'ordinateur. Vers 1000 Elo, "
                               "on tourne autour de 70 %.", "muted", wrap=True))
        grid.addWidget(c1, 0, 0)
        c2 = Card("Évolution de ta précision par phase (moyenne sur 5 parties)")
        ser = s["series"]
        labels = [dt.datetime.fromtimestamp(x["date"]).strftime("%d/%m") if x["date"] else "?" for x in ser]
        ch = MultiLineChart("", "%")
        ch.set_data([("Ouverture", _rolling([x["open"] for x in ser]), "#5aa9ff"),
                     ("Milieu", _rolling([x["mid"] for x in ser]), "#f0c15c"),
                     ("Finale", _rolling([x["end"] for x in ser]), "#81b64c"),
                     ("Globale", _rolling([x["accuracy"] for x in ser]), "#e6e6e6")], labels, y_range=(0, 100),
                    ref=70, ref_label="niveau ~1000 Elo")
        c2.lay.addWidget(ch)
        grid.addWidget(c2, 0, 1)
        c3 = Card("Gaffes par partie et perte moyenne (moyenne sur 5 parties)")
        ch2 = MultiLineChart("", "")
        ch2.set_data([("Gaffes par partie", _rolling([x["blunders"] for x in ser]), theme.BAD)], labels, ref=1,
                     ref_label="objectif : moins de 1")
        c3.lay.addWidget(ch2)
        ch3 = MultiLineChart("", "")
        ch3.set_data([("Perte moyenne (centipions)", _rolling([x["acpl"] for x in ser]), "#c77dff")], labels)
        c3.lay.addWidget(ch3)
        grid.addWidget(c3, 1, 0)
        c4 = Card("Elo Chess.com au fil des parties")
        ch4 = MultiLineChart("", "")
        ratings = [x["rating"] for x in ser]
        ch4.set_data([("Elo", ratings, theme.ACCENT)], labels, ref=self.ctx.settings.target_elo,
                     ref_label=f"objectif {self.ctx.settings.target_elo}")
        c4.lay.addWidget(ch4)
        grid.addWidget(c4, 1, 1)
        for c in (c1, c2, c3, c4):
            c.lay.addStretch()
        alay.addLayout(grid)

        # ----- quand et avec quoi tu te trompes
        grid2 = QGridLayout()
        grid2.setSpacing(16)
        c5 = Card("Quand fais-tu tes erreurs ?")
        bm = BarChart("", "")
        bm.set_items([(lbl, n, theme.BAD) for lbl, n, _, _ in s["moments"]])
        c5.lay.addWidget(bm)
        c5.lay.addWidget(make_table(["Moment", "Erreurs", "Précision"],
                                    [[lbl, n, f"{acc:.0f}%" if acc is not None else "—"] for lbl, n, acc, _ in s["moments"]]))
        grid2.addWidget(c5, 0, 0)
        c6 = Card("Avec quelle pièce te trompes-tu ?")
        bp = BarChart("", "")
        bp.set_items([(n, v, "#e58f2a") for n, v in s["piece_err"]])
        c6.lay.addWidget(bp)
        c6.lay.addWidget(label("Compte les gaffes, erreurs et occasions manquées selon la pièce que tu as bougée.", "muted", wrap=True))
        grid2.addWidget(c6, 0, 1)
        for c in (c5, c6):
            c.lay.addStretch()
        alay.addLayout(grid2)

        # ----- types de coups
        c7 = Card("Tes coups, classés")
        c7.lay.addWidget(make_table(["Type de coup", "Total", "Par partie", "% de tes coups"],
                                    [[n, v, f"{pg:.1f}", f"{pc:.1f}%"] for n, v, pg, pc in s["classes"]]))
        alay.addWidget(c7)

        # ----- résultats détaillés
        grid3 = QGridLayout()
        grid3.setSpacing(16)
        hdr = ["", "Parties", "V / N / D", "Score", "Précision"]
        c8 = Card("Par couleur et par cadence")
        rows = [_score_row("Avec les Blancs", s["by_color"]["white"]), _score_row("Avec les Noirs", s["by_color"]["black"])]
        rows += [_score_row(f"Cadence : {t}", sc) for t, sc in s["by_time_class"].items()]
        c8.lay.addWidget(make_table(hdr, rows))
        grid3.addWidget(c8, 0, 0)
        c9 = Card("Selon le niveau de l'adversaire")
        c9.lay.addWidget(make_table(hdr, [_score_row(lbl, sc) for lbl, sc in s["by_diff"]]))
        grid3.addWidget(c9, 0, 1)
        c10 = Card("Selon l'heure de la partie")
        c10.lay.addWidget(make_table(hdr, [_score_row(lbl, sc) for lbl, sc in s["by_hour"]]))
        grid3.addWidget(c10, 1, 0)
        c11 = Card("Selon la longueur de la partie")
        c11.lay.addWidget(make_table(hdr, [_score_row(lbl, sc) for lbl, sc in s["by_length"]]))
        grid3.addWidget(c11, 1, 1)
        for c in (c8, c9, c10, c11):
            c.lay.addStretch()
        alay.addLayout(grid3)

        # ----- conversion
        cv, cb = s["conversion"], s["comebacks"]
        c12 = Card("Positions gagnantes et retours")
        c12.lay.addWidget(label(
            f"<b>Positions gagnantes</b> (au moins 80 % de chances à un moment) : {cv['winning_games']} parties → "
            f"<span style='color:{theme.GOOD}'>{cv['converted']} gagnées</span>, {cv['drawn']} nulles, "
            f"<span style='color:{theme.BAD}'>{cv['thrown']} perdues</span>.<br>"
            f"<b>Positions perdantes</b> (20 % de chances ou moins à un moment) : {cb['losing_games']} parties → "
            f"{cb['saved']} sauvées dont <span style='color:{theme.GOOD}'>{cb['won']} gagnées</span>.", wrap=True))
        alay.addWidget(c12)

        # ----- mois par mois
        c13 = Card("Mois par mois")
        c13.lay.addWidget(make_table(
            ["Mois", "Parties", "Score", "Précision", "Ouverture", "Milieu", "Finale", "Gaffes / partie", "Perte moy."],
            [[m["month"], m["games"], f"{m['score']:.0f}%", f"{m['accuracy']:.0f}%",
              *(f"{m['phase_acc'][p]:.0f}%" if p in m["phase_acc"] else "—" for p in ("ouverture", "milieu", "finale")),
              f"{m['blunders']:.1f}", f"{m['acpl']:.0f}"] for m in s["months"]]))
        alay.addWidget(c13)

        # ----- plans de jeu
        ph = plan_history(self.ctx.db)
        c14 = Card("🧭 Tes plans de jeu")
        agg = ph["plans"]
        rows = []
        for k, a in sorted(agg.items(), key=lambda kv: -kv[1]["segments"]):
            rows.append([PLANS[k][0], a["segments"], f"{a['success'] / a['segments'] * 100:.0f}%",
                         f"{a['delta_sum'] / a['segments']:+.1f}"])
        c14.lay.addWidget(label("Pour chaque tranche de 5 coups, ton plan principal et si tes chances ont augmenté pendant ce temps.",
                                "muted", wrap=True))
        c14.lay.addWidget(make_table(["Plan", "Tranches", "Réussite", "Évolution moyenne des chances"], rows))
        bp2 = QHBoxLayout()
        for phase, title in (("ouverture", "En ouverture"), ("milieu", "Au milieu de jeu"), ("finale", "En finale")):
            tags = ph["by_phase"].get(phase, {})
            tot = sum(tags.values()) or 1
            ch = BarChart(title, "%")
            top = sorted(((PLANS[k][0], v / tot * 100, PLANS[k][1]) for k, v in tags.items() if k != "manoeuvre"),
                         key=lambda t: -t[1])[:5]
            ch.set_items(top)
            ch.setMinimumHeight(220)
            bp2.addWidget(ch)
        c14.lay.addLayout(bp2)
        # évolution de la part de chaque plan au fil des parties
        tl = ph["timeline"]
        if tl:
            keys = [k for k, _ in sorted(agg.items(), key=lambda kv: -kv[1]["segments"])][:5]
            series = []
            for k in keys:
                vals = []
                for g in tl:
                    tot = sum(g["tags"].values()) or 1
                    vals.append(g["tags"].get(k, 0) / tot * 100)
                series.append((PLANS[k][0], _rolling(vals), PLANS[k][1]))
            ch = MultiLineChart("Évolution de tes plans au fil des parties (% de tes coups, moyenne sur 5 parties)", "%")
            ch.set_data(series, [dt.datetime.fromtimestamp(g["date"]).strftime("%d/%m") if g["date"] else "?" for g in tl])
            c14.lay.addWidget(ch)
        alay.addWidget(c14)

        # ----- erreurs les plus coûteuses
        c15 = Card("💸 Tes erreurs les plus coûteuses (double-clic pour revoir)")
        lst = QListWidget()
        for e in s["costly"]:
            num = f"{e['move_number']}{'.' if e['color'] == 'white' else '...'}"
            when = dt.datetime.fromtimestamp(e["date"]).strftime("%d/%m/%Y") if e.get("date") else ""
            it = QListWidgetItem(f"{num}{san_fr(e['san'])} — −{e['loss']:.0f} points de chances · le meilleur était "
                                 f"{san_fr(e['best'])}   ({when}{' · contre ' + e['opp'] if e.get('opp') else ''})")
            it.setData(Qt.UserRole, (e["game_id"], e["ply"]))
            lst.addItem(it)
        lst.setMinimumHeight(min(320, 40 * max(1, len(s["costly"]))))
        lst.itemDoubleClicked.connect(lambda it: self.ctx.openGameAt.emit(*it.data(Qt.UserRole)))
        c15.lay.addWidget(lst)
        alay.addWidget(c15)
        lay.addStretch()
        self.scroll.setWidget(body)

    # ------------------------------------------------------------------ vue simple
    def _simple(self, lay, s):
        lay.addWidget(label("En un coup d'œil : est-ce que tu progresses ? Vert = mieux qu'avant, rouge = moins bien.",
                            "muted", wrap=True))
        ba = before_after(self.ctx.db)
        c = Card("📈 Est-ce que je progresse ?")
        if ba:
            c.lay.addWidget(label(f"Tes {ba['k']} premières parties comparées à tes {ba['k']} dernières.", "muted", wrap=True))
            row = QHBoxLayout()
            shown = [it for it in ba["items"] if it["key"] != "errors"][:4]
            for it in shown:
                dec = 1 if it["key"] == "blunders" else 0
                row.addWidget(CompareCard(it["name"], it["before"], it["now"], it["suffix"], it["trend"], dec))
            c.lay.addLayout(row)
            ups = [it["name"].lower() for it in shown if it["trend"] == "up"]
            downs = [it["name"].lower() for it in shown if it["trend"] == "down"]
            if ups and not downs:
                verdict = "👏 Tout va dans le bon sens : continue comme ça !"
            elif ups:
                verdict = f"👍 En progrès : {', '.join(ups)}. ⚠ À surveiller : {', '.join(downs)}."
            elif downs:
                verdict = f"⚠ Moins bien qu'au début : {', '.join(downs)}. Reprends les exercices sur tes points faibles."
            else:
                verdict = "➡ Pour l'instant, c'est stable. Les progrès se voient souvent après 15-20 parties analysées."
            c.lay.addWidget(label(f"<b>{verdict}</b>", wrap=True))
        else:
            c.lay.addWidget(label("Analyse au moins 4 parties pour comparer ton début et aujourd'hui.", "muted", wrap=True))
        lay.addWidget(c)

        # ----- les notions dans le temps
        hist = theme_history(self.ctx.db)
        prog = compute_progress(self.ctx.db)
        c2 = Card("🧩 Mes notions dans le temps")
        if hist["games"] < 6:
            c2.lay.addWidget(label("Il faut au moins 6 parties analysées pour voir l'évolution de tes notions.", "muted", wrap=True))
        else:
            ths = hist["themes"]
            cols = QHBoxLayout()
            for trend, title in (("up", "Ça progresse"), ("down", "Ça recule"), ("flat", "Stable")):
                arrow, col, _ = TREND_STYLE[trend]
                items = sorted((t for t in ths.values() if t["trend"] == trend), key=lambda t: -abs(t["delta"]))
                box = Card()
                box.lay.addWidget(label(f"<span style='color:{col}'>{arrow}</span> <b>{title}</b>", wrap=True))
                if items:
                    for t in items:
                        if trend != "flat":
                            d = f" ({_num(t['epg_before'])} → {_epg(t['epg_now'])} par partie)"
                        else:
                            d = f" ({_epg(t['epg_now'])} par partie)"
                        box.lay.addWidget(label(f"• {t['label']}<span style='color:{theme.MUTED}'>{d}</span>", wrap=True))
                else:
                    box.lay.addWidget(label("—", "muted"))
                box.lay.addStretch()
                cols.addWidget(box)
            c2.lay.addLayout(cols)
            pick = QHBoxLayout()
            pick.addWidget(label("Voir la courbe de :"))
            combo = QComboBox()
            combo.addItem("Mes 3 notions les plus faibles", "__weak__")
            for k, v in ths.items():
                combo.addItem(v["label"], k)
            if self._notion:
                i = combo.findData(self._notion)
                if i >= 0:
                    combo.setCurrentIndex(i)
            pick.addWidget(combo)
            pick.addStretch()
            c2.lay.addLayout(pick)
            chart = MultiLineChart("", "")
            chart.setMinimumHeight(240)
            palette = ["#e0533d", "#f0c15c", "#5aa9ff"]

            def show(*_):
                key = combo.currentData()
                self._notion = key
                if key == "__weak__":
                    keys = [t.theme for t in sorted(prog.themes, key=lambda t: t.mastery)
                            if t.status != "à découvrir"][:3]
                else:
                    keys = [key]
                series = [(ths[k]["label"], ths[k]["points"], palette[i % 3]) for i, k in enumerate(keys) if k in ths]
                chart.set_data(series, hist["labels"], y_range=(0, 100), ref=50, ref_label="1 erreur par partie")
            combo.currentIndexChanged.connect(show)
            show()
            c2.lay.addWidget(chart)
            c2.lay.addWidget(label("Chaque point = ton niveau sur tes 10 parties précédentes : 100 = aucune erreur de ce "
                                   "type, 50 = une erreur par partie, 25 = deux erreurs par partie. Plus la courbe monte, "
                                   "mieux c'est.", "muted", wrap=True))
        lay.addWidget(c2)

        # ----- précision dans le temps
        ser = s["series"]
        c3 = Card("🎯 Ma précision au fil des parties")
        labels = [dt.datetime.fromtimestamp(x["date"]).strftime("%d/%m") if x["date"] else "?" for x in ser]
        ch = MultiLineChart("", "%")
        ch.set_data([("Précision (moyenne sur 5 parties)", _rolling([x["accuracy"] for x in ser]), theme.ACCENT2)],
                    labels, y_range=(0, 100), ref=70, ref_label="niveau ~1000 Elo")
        ch.setMinimumHeight(220)
        c3.lay.addWidget(ch)
        lay.addWidget(c3)

        # ----- gestion du temps (parties avec pendule)
        try:
            from ..clock import FAST, clock_stats
            cs = clock_stats(self.ctx.db)
        except Exception:  # noqa: BLE001
            cs = None
        if cs:
            c5 = Card("⏱ Ma gestion du temps")
            c5.lay.addWidget(label(f"D'après la pendule de {cs['games']} partie(s) ({cs['moves']} de tes coups).", "muted", wrap=True))
            row = QHBoxLayout()
            fe, se = cs["fast_error_rate"], cs["slow_error_rate"]
            row.addWidget(StatCard("Temps moyen par coup", f"{cs['avg_spent']:.0f} s",
                                   " · ".join(f"{k} {v:.0f} s" for k, v in cs["by_phase"].items())))
            row.addWidget(StatCard(f"Coups joués en moins de {FAST} s", f"{cs['fast_share']:.0f}%",
                                   "plus c'est haut, plus tu joues « à l'instinct »"))
            row.addWidget(StatCard("Erreurs : coups rapides / réfléchis",
                                   f"{fe:.0f}% / {se:.0f}%" if fe is not None and se is not None else "—",
                                   "part de coups qui sont des erreurs"))
            row.addWidget(StatCard("Parties perdues au temps", str(cs["lost_on_time"]), ""))
            c5.lay.addLayout(row)
            bc = BarChart("Part d'erreurs selon le temps passé sur le coup", "%")
            bc.set_items([(b["name"], b["error_rate"] or 0, theme.BAD if (b["error_rate"] or 0) >= 15 else theme.WARN)
                          for b in cs["buckets"] if b["moves"] >= 3])
            bc.setMinimumHeight(200)
            c5.lay.addWidget(bc)
            for t in cs["advice"][:3]:
                c5.lay.addWidget(label("• " + t, wrap=True))
            lay.addWidget(c5)

        # ----- à retenir (3 phrases max)
        c4 = Card("🧠 À retenir")
        for t in s["insights"][:3]:
            c4.lay.addWidget(label("• " + t, wrap=True))
        weak = [t for t in sorted(prog.themes, key=lambda t: t.mastery) if t.status == "à travailler"][:3]
        if weak:
            row = QHBoxLayout()
            row.addWidget(label("S'entraîner maintenant :"))
            for t in weak:
                b = QPushButton(f"🎯 {t.label}")
                b.clicked.connect(lambda _=False, k=t.theme: self.ctx.trainTheme.emit(k))
                row.addWidget(b)
            row.addStretch()
            c4.lay.addLayout(row)
        lay.addWidget(c4)
