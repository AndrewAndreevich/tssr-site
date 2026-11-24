"""Removes the haze from the scan: splats floating over the roofs, the sky, and big faint blobs.

    python tools/splat/clean.py SRC.ply OUT.ply [--margin 0.04] [--haze-size 0.03] [--haze-alpha 0.35] [--stats]

Works in the page's frame (NORM, as in heights.py; z up, 1 unit ~ 100 m). A grid over x, y holds the highest
solid splat (opaque and small) of each cell, taken as the top of what stands there - a roof, a tower, a tree - and
widened by a cell so the edges of walls stay. A splat goes when:
  - its cell (or the cells round it) has something solid, and it sits more than --margin above that top;
  - it is big and faint (largest axis over --haze-size and opacity under --haze-alpha): fog, sky;
  - its cell has nothing solid at all and it is not opaque (opacity under 0.5): loose splats in the air.
The PLY is written back with every property it had, only the rows that stay.
"""
import argparse
import numpy as np

NORM = np.array([
    [0.00782547, 0.00120170, -0.00578411, -0.23978075],
    [0.00587534, -0.00258524, 0.00741180, -0.02114386],
    [-0.00061669, -0.00938139, -0.00278339, -0.26418384],
    [0, 0, 0, 1]])
SCALE = np.cbrt(abs(np.linalg.det(NORM[:3, :3])))
R, N = 4.0, 400                                     # grid over [-R, R]^2, 2 cm (~2 m) cells


def read_ply(path):
    with open(path, 'rb') as f:
        head, names, count = [], [], 0
        while True:
            line = f.readline()
            head.append(line)
            s = line.decode().strip()
            if s == 'end_header':
                break
            parts = s.split()
            if parts[:2] == ['element', 'vertex']:
                count = int(parts[2])
            elif parts and parts[0] == 'property':
                if parts[1] != 'float':
                    raise SystemExit(f'only float properties are handled, not {s}')
                names.append(parts[2])
        data = np.fromfile(f, dtype=np.float32, count=count * len(names)).reshape(count, len(names))
    return head, names, data


def write_ply(path, head, data):
    with open(path, 'wb') as f:
        for line in head:
            s = line.decode()
            if s.startswith('element vertex'):
                line = f'element vertex {len(data)}\n'.encode()
            f.write(line)
        data.tofile(f)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('src'); a.add_argument('out', nargs='?')
    a.add_argument('--margin', type=float, default=.04)
    a.add_argument('--haze-size', type=float, default=.03)
    a.add_argument('--haze-alpha', type=float, default=.35)
    a.add_argument('--stats', action='store_true')
    o = a.parse_args()
    head, names, data = read_ply(o.src)
    col = {n: i for i, n in enumerate(names)}
    opacity = 1 / (1 + np.exp(-data[:, col['opacity']]))
    size = np.exp(data[:, [col['scale_0'], col['scale_1'], col['scale_2']]].max(1)) * SCALE
    p = np.c_[data[:, col['x']], data[:, col['y']], data[:, col['z']], np.ones(len(data))] @ NORM.T
    i = np.floor((p[:, 0] + R) / (2 * R) * N).astype(int)
    j = np.floor((p[:, 1] + R) / (2 * R) * N).astype(int)
    inside = (i >= 0) & (i < N) & (j >= 0) & (j < N)
    ic, jc = np.clip(i, 0, N - 1), np.clip(j, 0, N - 1)

    solid = inside & (opacity > .5) & (size < .03)
    top = np.full((N, N), -np.inf)
    np.maximum.at(top, (jc[solid], ic[solid]), p[solid, 2])
    wide = top.copy()                                # a cell round, so walls' edges and eaves keep
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            wide = np.maximum(wide, np.roll(np.roll(top, dj, 0), di, 1))
    t = wide[jc, ic]

    above = inside & np.isfinite(t) & (p[:, 2] > t + o.margin)
    haze = (size > o.haze_size) & (opacity < o.haze_alpha)
    loose = inside & ~np.isfinite(t) & (opacity < .5)
    drop = above | haze | loose
    n = len(data)
    print(f'{n} splats: above the roofs {above.sum()} ({above.mean():.1%}), big and faint {haze.sum()} ({haze.mean():.1%}), '
          f'loose {loose.sum()} ({loose.mean():.1%}); dropped {drop.sum()} ({drop.mean():.1%}), {(~drop).sum()} stay')
    print(f'outside the grid: {(~inside).sum()} ({(~inside).mean():.1%}); grid cells with something solid: {np.isfinite(top).mean():.0%}')
    if o.stats or not o.out:
        return
    write_ply(o.out, head, data[~drop])
    print(f'wrote {o.out}')


if __name__ == '__main__':
    main()
