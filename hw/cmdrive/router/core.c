/* Grid maze router core: multi-source, multi-target A* over a stack of layers with through vias.
 *
 * Built into a small shared library and driven from route.py through ctypes.
 * Cells are addressed as [layer][y][x]; costs are integers (10 = one orthogonal step).
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int32_t f; int32_t g; int32_t idx; } node_t;

typedef struct { node_t *a; int n; int cap; } heap_t;

static int heap_push(heap_t *h, node_t v) {
    if (h->n == h->cap) {
        int cap = h->cap ? h->cap * 2 : 1 << 16;
        node_t *na = (node_t *)realloc(h->a, (size_t)cap * sizeof(node_t));
        if (!na) return -1;
        h->a = na; h->cap = cap;
    }
    int i = h->n++;
    while (i > 0) {
        int p = (i - 1) >> 1;
        if (h->a[p].f < v.f || (h->a[p].f == v.f && h->a[p].g >= v.g)) break;
        h->a[i] = h->a[p]; i = p;
    }
    h->a[i] = v;
    return 0;
}

static node_t heap_pop(heap_t *h) {
    node_t top = h->a[0];
    node_t v = h->a[--h->n];
    int i = 0;
    for (;;) {
        int c = 2 * i + 1;
        if (c >= h->n) break;
        if (c + 1 < h->n && (h->a[c + 1].f < h->a[c].f ||
                             (h->a[c + 1].f == h->a[c].f && h->a[c + 1].g > h->a[c].g))) c++;
        if (v.f < h->a[c].f || (v.f == h->a[c].f && v.g >= h->a[c].g)) break;
        h->a[i] = h->a[c]; i = c;
    }
    h->a[i] = v;
    return top;
}

/* valid:  [nl][H][W]  1 where a full-width track centre may be, 2 where only a narrow one fits
 *                      (costs three times as much); all zero on a non-routable layer
 * viaok:  [H][W]      1 where a via centre may be
 * src:    [nl][H][W]  1 on start cells
 * dst:    [nl][H][W]  1 on goal cells
 * plane_mode:          besides reaching a dst cell, the search may end anywhere a via fits (the net has
 *                      a plane), at the price of via_cost; *new_via tells which of the two happened
 * lcost:  [nl]        cost of an orthogonal step on each layer (10 = normal)
 * bbox:   goal bounding box x0,y0,x1,y1 for the heuristic (unused in plane mode)
 * out:    path cells as (layer, y, x) triples from the end back to the start; returns the number of
 *         cells, -1 if no path, -2 on allocation failure or if out is too small
 */
int route_astar(int W, int H, int nl, const uint8_t *valid, const uint8_t *viaok, const uint8_t *src,
                const uint8_t *dst, int plane_mode, const int32_t *lcost, int via_cost, const int32_t *bbox,
                int32_t *out, int max_out, int max_expand, int32_t *new_via)
{
    const int plane = W * H;
    const int total = plane * nl;
    int32_t *g = (int32_t *)malloc((size_t)total * sizeof(int32_t));
    int32_t *from = (int32_t *)malloc((size_t)total * sizeof(int32_t));
    uint8_t *closed = (uint8_t *)calloc((size_t)total, 1);
    heap_t heap = {0, 0, 0};
    int result = -1;
    int end_idx = -1, via_flag = 0;
    int best_via_g = 1 << 30, best_via_idx = -1;
    static const int ddx[8] = {1, -1, 0, 0, 1, 1, -1, -1};
    static const int ddy[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    int expanded = 0;
    int minl = 1 << 30;
    const int bx0 = bbox[0], by0 = bbox[1], bx1 = bbox[2], by1 = bbox[3];

    if (!g || !from || !closed) { result = -2; goto done; }
    memset(g, 0x7f, (size_t)total * sizeof(int32_t));
    for (int l = 0; l < nl; l++) if (lcost[l] < minl) minl = lcost[l];

#define DX(x) ((x) < bx0 ? bx0 - (x) : ((x) > bx1 ? (x) - bx1 : 0))
#define DY(y) ((y) < by0 ? by0 - (y) : ((y) > by1 ? (y) - by1 : 0))
#define HEUR(dx, dy) (plane_mode ? 0 : (minl * ((dx) > (dy) ? (dx) : (dy)) + (minl * 4 / 10) * ((dx) < (dy) ? (dx) : (dy))))

    for (int i = 0; i < total; i++) {
        if (src[i]) {
            int x = (i % plane) % W, y = (i % plane) / W;
            int dx = DX(x), dy = DY(y);
            node_t n = {HEUR(dx, dy), 0, i};
            g[i] = 0; from[i] = -1;
            if (heap_push(&heap, n)) { result = -2; goto done; }
        }
    }
    while (heap.n > 0) {
        node_t cur = heap_pop(&heap);
        int i = cur.idx;
        if (closed[i] || cur.g != g[i]) continue;
        if (plane_mode && best_via_idx >= 0 && cur.g >= best_via_g) break;   /* a new via is the cheapest end */
        closed[i] = 1;
        int l = i / plane, p = i % plane, x = p % W, y = p / W;
        if (dst[i]) { end_idx = i; break; }
        if (plane_mode && viaok[p] && valid[i] && cur.g + via_cost < best_via_g) {
            best_via_g = cur.g + via_cost; best_via_idx = i;
        }
        if (++expanded > max_expand) break;
        for (int d = 0; d < 8; d++) {
            int nx = x + ddx[d], ny = y + ddy[d];
            if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
            int j = l * plane + ny * W + nx;
            if (closed[j] || !(valid[j] || dst[j])) continue;
            if (d >= 4) {   /* no diagonal squeeze between two blocked cells */
                if (!valid[l * plane + y * W + nx] && !valid[l * plane + ny * W + x]) continue;
            }
            int step = (d < 4 ? lcost[l] : lcost[l] * 14 / 10);
            if (valid[j] == 2) step *= 3;      /* cells where only a narrow track fits */
            else if (valid[j] == 3) step *= 8; /* another pin's escape lane: cross only if there is no other way */
            else if (valid[j] == 4) step *= 25; /* occupied by a routed track that could be ripped up */
            int ng = cur.g + step;
            if (from[i] >= 0) {                /* small penalty for bends keeps tracks straight */
                int pi = from[i];
                if (pi / plane == l) {
                    int px = (pi % plane) % W, py = (pi % plane) / W;
                    if (x - px != ddx[d] || y - py != ddy[d]) ng += 3;
                }
            }
            if (ng < g[j]) {
                int dx = DX(nx), dy = DY(ny);
                node_t n = {ng + HEUR(dx, dy), ng, j};
                g[j] = ng; from[j] = i;
                if (heap_push(&heap, n)) { result = -2; goto done; }
            }
        }
        if (viaok[p]) {
            for (int l2 = 0; l2 < nl; l2++) {
                int j = l2 * plane + p;
                if (l2 == l || closed[j] || !(valid[j] || dst[j])) continue;
                int ng = cur.g + via_cost * (viaok[p] == 2 ? 6 : 1);   /* 2: a via here needs a rip-up */
                if (ng < g[j]) {
                    int dx = DX(x), dy = DY(y);
                    node_t n = {ng + HEUR(dx, dy), ng, j};
                    g[j] = ng; from[j] = i;
                    if (heap_push(&heap, n)) { result = -2; goto done; }
                }
            }
        }
    }
    if (end_idx < 0 && plane_mode && best_via_idx >= 0) { end_idx = best_via_idx; via_flag = 1; }
    if (end_idx >= 0) {
        int n = 0, k = end_idx;
        while (k >= 0) {
            if (n >= max_out) { result = -2; goto done; }
            out[3 * n] = k / plane; out[3 * n + 1] = (k % plane) / W; out[3 * n + 2] = (k % plane) % W;
            n++; k = from[k];
        }
        result = n;
        if (new_via) *new_via = via_flag;
    }
done:
    free(g); free(from); free(closed); free(heap.a);
    return result;
}
