import numpy as np, pandas as pd
import pytest
from src import scaling as sc
from src.optimize import allocate, nondominated, Context, Boss, evaluate, run_optimization
from src.clean import parse_hp, weakness_mults


def test_allocate_spends_exact_budget_and_respects_caps():
    for pool in (0, 50, 149, 400, 534):
        for w in (np.ones(6), np.array([100, 0, 0, 0, 0, 0]), np.random.default_rng(0).integers(0, 101, 6)):
            a = allocate(w, pool)
            assert (a >= 10).all() and (a <= 99).all() and a.sum() - 60 == min(pool, 534)


def test_mapping_sampler_is_monotone():
    m = sc.sample_mapping(np.random.default_rng(1)); v = [m[l] for l in "-EDCBAS"]
    assert v == sorted(v)


def test_damage_increases_with_scaling_stat():
    base = np.array([100, 0, 0, 0, 0.]); k = np.array([1.0, 0, 0, 0])
    assert sc.estimate_damage(base, k, np.array([40, 10, 10, 10.])) > sc.estimate_damage(base, k, np.array([20, 10, 10, 10.]))


def test_pareto_filter():
    F = np.array([[3, 1], [2, 2], [1, 3], [1, 1], [2, 1.5]])
    assert nondominated(F).tolist() == [True, True, True, False, False]


def test_parsers():
    assert parse_hp("~3,000 (NG) / 5,000") == [3000.0, 5000.0]
    assert weakness_mults("He is weak to fire and resistant to holy.")["fire"] > 1
    assert weakness_mults("He is weak to fire and resistant to holy.")["holy"] < 1


def _toy_table():
    rows = []
    for i, (c, s) in enumerate([("Dagger", "D"), ("Colossal Sword", "B"), ("Katana", "C")]):
        r = {"name": f"W{i}", "category": c, "weight": 5.0 + 8 * i, "dlc": False}
        r.update({f"atk_{t}": (100.0 if t == "phy" else 0.0) for t in "phy mag fire ligh holy".split()})
        r.update({"scl_str": s, "scl_dex": s, "scl_int": "-", "scl_fai": "-", "scl_arc": "-",
                  "req_str": 10.0 * i, "req_dex": 10.0, "req_int": 0.0, "req_fai": 0.0, "req_arc": 0.0})
        rows.append(r)
    return sc.WeaponTable(pd.DataFrame(rows))


def test_optimizer_returns_feasible_nondominated_builds():
    ctx = Context(_toy_table(), Boss(), level=80)
    front, _ = run_optimization(ctx, engine="auto")
    assert len(front) > 0 and (front["equip_ratio"] <= 1.0).all()
    assert (front["level"] == 80).all()
    assert (front[["vig", "end", "str", "dex", "int", "fai"]].sum(axis=1) - 60 == 79).all()


def test_rank_shift_and_boss_modifier():
    from src.optimize import rank_shift, leaderboard
    rows = []
    for i, e in enumerate([0.0, 60.0]):
        r = {"name": f"W{i}", "category": "Dagger", "weight": 3.0, "dlc": False}
        r.update({"atk_phy": 100.0, "atk_mag": 0.0, "atk_fire": e, "atk_ligh": 0.0, "atk_holy": 0.0})
        r.update({"scl_str": "D", "scl_dex": "D", "scl_int": "-", "scl_fai": "-", "scl_arc": "-",
                  "req_str": 5.0, "req_dex": 5.0, "req_int": 0.0, "req_fai": 0.0, "req_arc": 0.0}); rows.append(r)
    t = sc.WeaponTable(pd.DataFrame(rows)); neutral = Boss(); weak = Boss(wk=np.array([1, 1, 1.5, 1, 1.0]))
    a = leaderboard(Context(t, weak, 60), top=10); b = leaderboard(Context(t, neutral, 60), top=10)
    sh = rank_shift(a, b)
    assert sh.iloc[0].weapon == "W1" and sh.iloc[0].rank_change >= 0      # fire-damage weapon rises vs a fire-weak boss
    assert a.est_dps.max() > b.est_dps.max()


def _clean_table():
    from src.optimize import load_weapons
    return sc.WeaponTable(load_weapons())


@pytest.mark.parametrize("infusions,two_hand", [(False, False), (True, False), (False, True)])
def test_leaderboard_matches_a_plain_loop(infusions, two_hand):
    """leaderboard() scores all allocations at once. This checks it against evaluating them one by one."""
    from src.optimize import leaderboard, evaluate_stats
    ctx = Context(_clean_table(), Boss(wk=np.array([0.9, 0.8, 0.8, 1, 0.6])), 60, min_vig=25, allow_infusions=infusions, two_hand=two_hand)
    lb = leaderboard(ctx, k=60, seed=3, top=10**6).set_index("weapon")
    st = [allocate(w, ctx.pool) for w in np.random.default_rng(3).dirichlet(np.full(6, 0.6), size=60) * 100]
    want = {}
    for wi, name in enumerate(ctx.table.names):
        for ii in range(len(ctx.table.inf_names)):
            for s in st:
                r = evaluate_stats(ctx, wi, ii, s)
                if r["short"] > 0 or r["ratio"] > 1 or r["bad_inf"] > 0: continue
                want[name] = max(want.get(name, 0), r["dps"])
    assert set(lb.index) == set(want)
    assert all(abs(lb.est_dps[n] - v) < 0.051 for n, v in want.items())


def test_boss_effects_leaves_infusions_off(monkeypatch, tmp_path):
    """The first boss table was made with infusions switched on by mistake, unlike every other result."""
    import src.boss_effects as be
    seen = []
    real = be.leaderboard
    monkeypatch.setattr(be, "leaderboard", lambda ctx, **kw: seen.append(ctx.allow_infusions) or real(ctx, **{**kw, "k": 60}))
    monkeypatch.setattr(be, "OUT", tmp_path); monkeypatch.setattr("sys.argv", ["boss_effects", "--real"])
    be.main()
    assert seen and not any(seen)


def test_no_screened_build_beats_the_front():
    """The search once settled on Meteoric Ore Blade although Grafted Dragon beat it on damage and health."""
    from src.optimize import leaderboard, load_boss
    ctx = Context(_clean_table(), load_boss("Margit"), 60, min_vig=25, allow_infusions=False)
    front, _ = run_optimization(ctx, gens=60); lb = leaderboard(ctx, top=10**6)
    for _, b in lb.iterrows():
        assert not ((front.est_dps < b.est_dps) & (front.ehp <= b.ehp)).any(), b.weapon


def test_front_matches_the_exact_search():
    from src.exact_front import exact_front
    from src.optimize import load_boss
    ctx = Context(_clean_table(), load_boss("Margit"), 60, min_vig=25, allow_infusions=False)
    front, _ = run_optimization(ctx, gens=60); x = exact_front(ctx)
    for r in front.itertuples():                                        # nothing in the search result can beat the exact front
        assert (x[x.ehp >= r.ehp - 1].est_dps.max()) >= r.est_dps - 0.15
    assert abs(front.est_dps.max() - x.est_dps.max()) < 1               # and it reaches the same best damage
