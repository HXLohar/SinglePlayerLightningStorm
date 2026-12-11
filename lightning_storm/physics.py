"""A reproducible 2-D rolling/collision prior for Fireball, not a recovered 3-D engine."""
from collections import defaultdict
from math import cos, floor, hypot, pi, sin, sqrt
from random import Random


def geometry(rows):
    if len(rows) != 16 or [len(r) for r in rows] != [10 if r % 2 == 0 else 9 for r in range(16)]:
        raise ValueError('Reference Fireball geometry requires 16 staggered rows')
    pockets = []
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            if value != 'blocked':
                pockets.append({'row': row, 'column': column, 'x': column-(len(values)-1)/2,
                                'y': (row-7.5)*sqrt(3)/2, 'value': value})
    if len(pockets) != 149:
        raise ValueError('Reference must contain 149 pockets after excluding the central deflector')
    return pockets


def estimate_landings(rows, *, trials=5000, seed=20261210):
    """Approximate wall/peg/central-deflector collisions followed by low-speed capture.

    Launch spread, drag, restitution, circular peg proxies and capture thresholds are
    assumptions. Empirical outcome-class calibration is performed separately.
    """
    if type(trials) is not int or trials < 1:
        raise ValueError('A positive trial count is required')
    pockets = geometry(rows)
    points = [(p['x'], p['y']) for p in pockets]
    pegs = []
    for i, (x, y) in enumerate(points):
        for x2, y2 in points[i+1:]:
            if .95 < hypot(x-x2, y-y2) < 1.05:
                px, py = (x+x2)/2, (y+y2)/2
                if hypot(px, py-.14) > 1.05:
                    pegs.append((px, py))
    bins = defaultdict(list)
    for peg in pegs:
        bins[(floor(peg[0]), floor(peg[1]))].append(peg)
    by_row = defaultdict(list)
    for i, pocket in enumerate(pockets):
        by_row[pocket['row']].append(i)
    counts = [0]*149
    rng = Random(seed)
    fallback = 0
    steps_total = 0
    def nearest(x, y):
        row = max(0, min(15, round(y/(sqrt(3)/2)+7.5)))
        candidates = (i for r in range(max(0, row-1), min(16, row+2)) for i in by_row[r])
        return min(candidates, key=lambda i: (x-points[i][0])**2+(y-points[i][1])**2)
    for _ in range(trials):
        # The overhead funnel feeds the central deflector; this begins at its outgoing rim.
        angle, speed = rng.uniform(0, 2*pi), rng.uniform(8, 15)
        x, y = 1.06*cos(angle), .14+1.06*sin(angle)
        vx, vy = speed*cos(angle), speed*sin(angle)
        captured = False
        for step in range(450):
            x += vx*.025
            y += vy*.025
            vx *= .975
            vy *= .975
            if abs(x) > 4.9:
                x = max(-4.9, min(4.9, x))
                vx = -vx*.75
            if abs(y) > 6.9:
                y = max(-6.9, min(6.9, y))
                vy = -vy*.75
            bx, by = floor(x), floor(y)
            obstacles = [(0, .14, 1.05)]
            for gx in range(bx-1, bx+2):
                for gy in range(by-1, by+2):
                    obstacles.extend((px, py, .18) for px, py in bins.get((gx, gy), ()))
            for ox, oy, radius in obstacles:
                dx, dy = x-ox, y-oy
                distance = hypot(dx, dy)
                if distance < radius:
                    nx, ny = (dx/distance, dy/distance) if distance > 1e-9 else (1, 0)
                    dot = vx*nx+vy*ny
                    x, y = ox+nx*(radius+.001), oy+ny*(radius+.001)
                    if dot < 0:
                        vx -= 1.65*dot*nx
                        vy -= 1.65*dot*ny
                        jitter = rng.gauss(0, .12)
                        vx -= jitter*ny
                        vy += jitter*nx
            index = nearest(x, y)
            distance_to_hole = hypot(x-points[index][0], y-points[index][1])
            if hypot(vx, vy) < 3:
                # A low-speed ball settles down the local pocket rim rather than stopping on a flat floor.
                vx += (points[index][0]-x)*.125
                vy += (points[index][1]-y)*.125
            if hypot(vx, vy) < 3 and distance_to_hole < .30:
                counts[index] += 1
                captured = True
                break
        steps_total += step+1
        if not captured:
            fallback += 1
            counts[nearest(x, y)] += 1
    # The geometric launch prior is left/right symmetric; average mirror counts to reduce MC noise.
    lookup = {(round(p['x'], 6), round(p['y'], 6)): i for i, p in enumerate(pockets)}
    weights = []
    for i, p in enumerate(pockets):
        other = lookup[(-round(p['x'], 6), round(p['y'], 6))]
        weights.append(((counts[i]+counts[other])/2+.25)/(trials+149*.25))
    return {'version': 'rolling-2d-reference-v1', 'seed': seed, 'trials': trials, 'pockets': pockets,
            'raw_counts': counts, 'physical_prior_weights': weights, 'fallback_captures': fallback,
            'mean_steps': steps_total/trials, 'smoothing_per_pocket': .25,
            'assumptions': ['2-D rolling, no measured 3-D restitution or ball spin',
                            'isotropic outgoing launch from the overhead central deflector is an assumption',
                            'circular proxies for diamond pegs and central deflector',
                            'low-speed attraction approximates settling into the local pocket rim',
                            'launch spread, drag and capture thresholds are adjustable approximations',
                            'not enough video trajectories to validate all landing probabilities']}
