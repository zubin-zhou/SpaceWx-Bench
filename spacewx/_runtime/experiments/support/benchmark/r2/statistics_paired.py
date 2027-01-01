"""Registered, paired AlphaSolar historical RMSE comparisons."""
import numpy as np


YEARS = (2023, 2024, 2025, 2026)
HOUR = 3_600_000_000_000
DAY = 24 * HOUR
GRID = 3 * HOUR
LAST_C2 = int(np.datetime64('2026-10-15T03:00:00', 'ns').astype('i8'))
SEED = 314159
SELECTIONS = {'pooled': YEARS, **{str(yr): (yr,) for yr in YEARS}, 'omit_2025': (2023, 2024, 2026)}


def year_start(year):
    return int(np.datetime64(f'{year}-01-01', 'ns').astype('i8'))


def c1_draws(clock, errors, by_year):
    draw_count = 2000
    origin_rng, calendar_rng = np.random.default_rng(SEED), np.random.default_rng(SEED)
    result = {}
    for year, mask in by_year.items():
        values = errors[mask]
        n = len(values)
        starts = origin_rng.integers(n, size=(draw_count, (n + 13) // 14))
        indices = ((starts[..., None] + np.arange(14)) % n).reshape(draw_count, -1)[:, :n]
        origin_weights = np.zeros((draw_count, n), dtype=np.int16)
        np.add.at(origin_weights, (np.arange(draw_count)[:, None], indices), 1)
        groups, inverse = np.unique((clock[mask] - year_start(year)) // (27 * DAY), return_inverse=True)
        picks = calendar_rng.integers(len(groups), size=(draw_count, len(groups)))
        group_weights = np.zeros((draw_count, len(groups)), dtype=np.int16)
        np.add.at(group_weights, (np.arange(draw_count)[:, None], picks), 1)
        weights = {'14_origin': origin_weights, '27_day_calendar': group_weights[:, inverse]}
        result[year] = {method: np.column_stack((w @ values, w.sum(axis=1))) for method, w in weights.items()}
    return result


def c2_draws(clock, errors, by_year):
    rng = np.random.default_rng(SEED)
    result = {}
    block = 28 * DAY // GRID
    for year, mask in by_year.items():
        start = year_start(year)
        end = LAST_C2 if year == 2026 else year_start(year + 1)
        slots = (end - start) // GRID
        positions = (clock[mask] - start) // GRID
        if not np.all((clock[mask] >= start) & (clock[mask] < end) & ((clock[mask] - start) % GRID == 0)):
            raise ValueError(f'C2 scoring clock is outside the registered 3-hour grid: {year}')
        table = np.zeros((slots, errors.shape[1] + 1))
        table[positions, :-1] = errors[mask]
        table[positions, -1] = 1
        cumulative = np.vstack((np.zeros((1, table.shape[1])), np.tile(table, (2, 1)).cumsum(axis=0)))
        lengths = np.minimum(block, slots - np.arange(0, slots, block))
        offsets = rng.integers(0, slots, size=(4000, len(lengths)))
        result[year] = {'28_day_calendar': (cumulative[offsets + lengths] - cumulative[offsets]).sum(axis=1)}
    return result


def summarize(errors, arms, pairs, totals):
    points = np.sqrt(errors.mean(axis=0))
    simulations = {}
    for method, values in totals.items():
        values = values[values[:, -1] > 0]
        simulations[method] = np.sqrt(values[:, :-1] / values[:, -1, None])
    contrasts = {}
    for name, (left, right) in pairs.items():
        a, b = arms.index(left), arms.index(right)
        comparisons = {}
        for method, draw in simulations.items():
            ok = draw[:, b] > 0
            contrasts_pct = 100 * (1 - draw[ok, a] / draw[ok, b])
            comparisons[method] = {
                'delta_rmse_ci95_nt': np.quantile(draw[:, a] - draw[:, b], [.025, .975]).tolist(),
                'relative_gain_ci95_percent': np.quantile(contrasts_pct, [.025, .975]).tolist() if ok.any() else None,
            }
        contrasts[name] = {'delta_rmse_nt': float(points[a] - points[b]),
                           'relative_rmse_gain_percent': float(100 * (1 - points[a] / points[b])) if points[b] else None,
                           'paired_intervals': comparisons}
    return {'n': len(errors), 'rmse_nt': dict(zip(arms, points.tolist())), 'contrasts': contrasts}


def assert_reference(task, name, actual, reference):
    if task == 'c1_wind_b72':
        old = reference['annual'][name] if name in reference['annual'] else reference[name]
        old = old['two_seed_forecast_mean']
        check_rmse, check_n = old['rmse_nt'], old['n_origins']
        intervals = {k: v['paired_intervals'] for k, v in old['contrasts'].items()}
    else:
        old = reference[name]
        check_rmse, check_n = old['rmse_nT'], old['n']
        intervals = {k: {'28_day_calendar': {'delta_rmse_ci95_nt': v['paired_ci95_nT']}}
                     for k, v in old['comparisons'].items()}
    if actual['n'] != check_n:
        raise ValueError(f'Paired case count changed: {task}/{name}')
    for arm, value in check_rmse.items():
        np.testing.assert_allclose(actual['rmse_nt'][arm], value, rtol=0, atol=1e-12)
    for contrast, methods in intervals.items():
        for method, bounds in methods.items():
            for kind, expected in bounds.items():
                np.testing.assert_allclose(actual['contrasts'][contrast]['paired_intervals'][method][kind],
                                           expected, rtol=0, atol=1e-10)


def historical_scores(task, clock, labels, estimates, arms, quality, reference):
    errors = (estimates - labels[:, None]) ** 2
    issue_year = clock.astype('datetime64[ns]').astype('datetime64[Y]').astype(int) + 1970
    masks = {year: issue_year == year for year in YEARS}
    if task == 'c1_wind_b72':
        pairs = {'real_minus_zero': (arms[2], arms[1]), 'real_minus_wind96': (arms[2], arms[0]),
                 'zero_minus_wind96': (arms[1], arms[0])}
        draws = c1_draws(clock, errors, masks)
    else:
        pairs = {arm: (arms[-1], arm) for arm in arms[:-1]}
        draws = c2_draws(clock, errors, masks)
    result = {}
    for name, years in SELECTIONS.items():
        keep = np.isin(issue_year, years)
        totals = {method: sum(draws[year][method] for year in years) for method in draws[years[0]]}
        result[name] = summarize(errors[keep], arms, pairs, totals)
        assert_reference(task, name, result[name], reference)
    if task == 'c2_dst24':
        if not np.isin(quality, ['final', 'provisional', 'quicklook']).all():
            raise ValueError('Unknown registered Dst quality')
        subset = quality != 'quicklook'
        filtered = c2_draws(clock[subset], errors[subset], {year: mask[subset] for year, mask in masks.items()})
        totals = {'28_day_calendar': sum(piece['28_day_calendar'] for piece in filtered.values())}
        result['label_quality_counts'] = {str(q): int((quality == q).sum()) for q in np.unique(quality)}
        result['excluding_quicklook'] = summarize(errors[subset], arms, pairs, totals)
    return result
