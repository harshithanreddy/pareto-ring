import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import copy
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from src.config import PROC, OUT, DMG_TYPES
from src import scaling as sc
from src.optimize import Context, load_boss, load_weapons, run_optimization, blessing_from_file, leaderboard, by_category, rank_shift

st.set_page_config(page_title="Pareto Ring", page_icon="💍", layout="wide")
st.title("Pareto Ring")
st.caption("Boss-aware Elden Ring build optimizer. Unofficial fan project. Proxy model on public data: estimates, not in-game numbers. See the README for assumptions.")

if not (PROC / "bosses_clean.csv").exists():
    st.error("Run the data pipeline first (python -m src.clean)."); st.stop()

bosses = pd.read_csv(PROC / "bosses_clean.csv")["name"].tolist()
weapons_all = load_weapons()
with st.sidebar:
    boss_name = st.selectbox("Boss", bosses)
    _b = load_boss(boss_name)
    _names = {"phy": "Physical", "mag": "Magic", "fire": "Fire", "ligh": "Lightning", "holy": "Holy"}
    with st.expander("Boss damage-type modifiers (1.0 = neutral)"):
        st.caption("Prefilled from boss data (usually neutral). Edit to test a boss that is weak (e.g. 1.25) or resistant (e.g. 0.75) to a damage type.")
        wk_in = tuple(st.number_input(_names[t], 0.0, 3.0, float(m), 0.05, key=f"wk_{t}_{boss_name}") for t, m in zip(DMG_TYPES, _b.wk))
    level = st.slider("Character level", 1, 250, 100)
    armor = st.slider("Armor weight (kg)", 0.0, 60.0, 15.0, 0.5)
    neg = st.slider("Armor damage negation", 0.0, 0.6, 0.35, 0.01)
    two = st.checkbox("Two-hand weapon", False)
    cats = st.multiselect("Weapon categories", sorted(weapons_all["category"].unique()), default=sorted(weapons_all["category"].unique()))
    bless = st.number_input("Scadutree Blessing level (0 = none; needs data/scadutree_blessing.csv)", 0, 20, 0)
    min_vig = st.slider("Minimum vigor", 10, 60, 25)
    infusions = st.checkbox("Allow infusions on all weapons (data can't tell which are infusable)", False)
    speed = st.checkbox("Weight damage by attack-speed factor (assumed values)", True)
    gens = st.slider("Search effort (generations)", 30, 300, 120, 10)
    go = st.button("Optimize", type="primary")

@st.cache_data(show_spinner=False)
def run(boss_name, level, armor, neg, two, cats, bless, gens, min_vig, infusions, speed, wk):
    boss = load_boss(boss_name); boss.wk = np.array(wk, float)
    table = sc.WeaponTable(load_weapons(categories=cats))
    mk = lambda b: Context(table, b, level, armor_weight=armor, armor_negation=neg, two_hand=two,
                           blessing=blessing_from_file(bless or None), min_vig=min_vig,
                           allow_infusions=infusions, use_speed=speed)
    ctx = mk(boss)
    front, eng = run_optimization(ctx, gens=gens)
    lb, lb_n = leaderboard(ctx, top=10**6), None
    if not np.allclose(boss.wk, 1.0):          # compare against a neutral boss to show the boss effect
        bn = copy.copy(boss); bn.wk = np.ones(5)
        lb_n = leaderboard(mk(bn), top=10**6)
    return boss, front, eng, lb, lb_n

if go:
    with st.spinner("Searching builds..."):
        boss, front, eng, lb, lb_n = run(boss_name, level, armor, neg, two, tuple(cats), bless, gens, min_vig, infusions, speed, wk_in)
    c1, c2 = st.columns([1, 2])
    with c1:
        st.subheader(boss.name)
        st.write(f"Estimated HP (parsed from text): **{boss.hp:,.0f}**")
        if boss.archetype: st.write(f"Archetype: **{boss.archetype}**")
        wk_now = {t: m for t, m in zip(DMG_TYPES, boss.wk) if m != 1.0}
        st.write("Damage-type modifiers in use: " + (", ".join(f"{t} x{m:g}" for t, m in wk_now.items()) if wk_now else "none (all neutral) - boss only changes the HP shown"))
        st.caption(f"Engine: {eng}")
    if front.empty:
        c2.warning("No feasible builds at this level / weight / category combination. Try a higher level or lighter armor.")
    else:
        with c2:
            ch = alt.Chart(front).mark_circle(size=90).encode(
                x=alt.X("est_dps:Q", title="Estimated damage rate (proxy)", scale=alt.Scale(zero=False)),
                y=alt.Y("ehp:Q", title="Survivability (effective HP proxy)", scale=alt.Scale(zero=False)),
                color="weapon:N", tooltip=list(front.columns)).interactive()
            st.altair_chart(ch, use_container_width=True)
        T = st.tabs(["Pareto front", "Best build per weapon", "Best per weapon class"] + (["Boss effect"] if lb_n is not None else []))
        T[0].dataframe(front, use_container_width=True, hide_index=True)
        T[1].caption("Order across classes depends on assumed attack-speed factors.")
        T[1].dataframe(lb.head(15), use_container_width=True, hide_index=True)
        T[2].caption("Order inside a class does not depend on the speed factors - the most defensible view.")
        T[2].dataframe(by_category(lb), use_container_width=True, hide_index=True)
        if lb_n is not None:
            now_l, neu_l = by_category(lb).set_index("category").weapon, by_category(lb_n).set_index("category").weapon
            changed = int((now_l != neu_l.reindex(now_l.index)).sum())
            T[3].caption(f"Ranking with these modifiers vs a neutral boss. The best weapon changes in {changed} of {len(now_l)} weapon classes. "
                         "Positive rank_change = the weapon moves up against this boss.")
            T[3].dataframe(rank_shift(lb, lb_n).head(25), use_container_width=True, hide_index=True)
        top, tank = front.iloc[0], front.iloc[-1]
        if top.weapon == tank.weapon:
            st.markdown(f"**Reading the front:** for *{top.weapon}* the trade-off runs from vigor {tank.vig} (sturdiest) to vigor {top.vig} (highest damage). "
                        "Pick a point by how forgiving you want the fight to be.")
        else:
            st.markdown(f"**Reading the front:** the trade-off runs from *{tank.weapon}* ({tank.infusion}, vig {tank.vig}) - sturdiest - "
                        f"to *{top.weapon}* ({top.infusion}, vig {top.vig}) - highest damage. Pick a point by how forgiving you want the fight to be.")
else:
    st.info("Choose a boss and level in the sidebar, then press Optimize.")