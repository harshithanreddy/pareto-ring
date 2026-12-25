import numpy as np, pandas as pd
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