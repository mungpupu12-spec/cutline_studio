#target illustrator
// 멍푸의 스티커 간격 조정 스크립트 (일러스트레이터 전용 / 칼선은 만들지 않음)
// 사용법: 이미지를 2개 이상 선택 -> 파일 > 스크립트 > 기타 스크립트 -> 간격(mm) 입력 -> 확인
// - 색칠된 칸(도안 규격) 없이 선택한 이미지의 실제 그림 윤곽(투명 여백 제외)을 기준으로 잽니다.
// - 이미지를 줄과 열(표)로 나눠 열은 세로로, 줄은 가로로 반듯하게 맞추고 열·줄 사이 간격을 모두 똑같이 둡니다.
// - 표가 아닌 배치(크기가 제각각인 직사각, 여러 줄에 걸친 세로 스티커 등)는 순서를 유지한 채 이웃끼리 간격을 맞추고 왼쪽·위쪽 끝을 맞춥니다.
// - 간격은 입력한 값 그대로 붙이고, 묶음은 가이드(안내선) 안쪽 가운데에 둡니다. 가이드가 없으면 대지 가운데.
// - 대지 밖 오브젝트, 글자, 안내선, 잠긴 오브젝트는 계산에서 빼고 건드리지 않습니다.
// - 사본을 만들지 않고 지금 열려 있는 파일에 바로 적용합니다(저장은 직접, 되돌리기는 Ctrl+Z).
// - 컷라인 스튜디오의 '스티커 간격 정돈'(core/gap_tidy.py)은 아직 칸 기준 계산을 씁니다.
// 순수 계산부: 그림 상자(art box) 목록 -> 줄/칸을 유지한 채 옮길 거리
// box: {l,t,r,b} 일러스트 좌표(y 위로 +). gap: pt
// compact=false: 가까운 곳만 벌림(넓은 간격은 그대로). compact=true: 이웃한 줄/칸 사이를 정확히 gap으로 맞춤.
function planGrid(boxes, gap, opt) {
    opt = opt || {}; var compactX = !!opt.cx, compactY = !!opt.cy;
    var n = boxes.length, i, j, k, EPS = 0.01;
    var it = [];
    for (i = 0; i < n; i++) {
        var b = boxes[i];
        it.push({ i: i, l: b.l, t: b.t, r: b.r, b: b.b, cx: (b.l + b.r) / 2, cy: (b.t + b.b) / 2, row: -1, col: -1 });
    }
    var byY = it.slice().sort(function (a, c) { return c.cy - a.cy; });
    var rows = [];
    for (k = 0; k < byY.length; k++) {
        var x = byY[k], last = rows.length ? rows[rows.length - 1] : null;
        if (last && x.cy <= last.t && x.cy >= last.b) {
            last.items.push(x); x.row = rows.length - 1;
            if (x.t > last.t) { last.t = x.t; } if (x.b < last.b) { last.b = x.b; }
        } else { rows.push({ t: x.t, b: x.b, items: [x] }); x.row = rows.length - 1; }
    }
    var multi = [];
    for (k = 0; k < it.length; k++) { if (rows[it[k].row].items.length > 1) { multi.push(it[k]); } }
    var byX = multi.slice().sort(function (a, c) { return a.cx - c.cx; });
    var cols = [];
    for (k = 0; k < byX.length; k++) {
        var y = byX[k], lc = cols.length ? cols[cols.length - 1] : null;
        if (lc && y.cx >= lc.l && y.cx <= lc.r) {
            y.col = cols.length - 1; if (y.l < lc.l) { lc.l = y.l; } if (y.r > lc.r) { lc.r = y.r; }
        } else { cols.push({ l: y.l, r: y.r }); y.col = cols.length - 1; }
    }
    // 한 줄에 하나뿐인 그림은 가로 위치를 가장 가까운 칸에 붙여 함께 움직인다
    for (k = 0; k < it.length; k++) {
        if (it[k].col >= 0 || !cols.length) { continue; }
        var best = 0, bd = 1e18;
        for (var cc = 0; cc < cols.length; cc++) {
            var d0 = Math.abs((cols[cc].l + cols[cc].r) / 2 - it[k].cx);
            if (d0 < bd) { bd = d0; best = cc; }
        }
        it[k].col = best; it[k].solo = true;
    }
    var S = []; for (k = 0; k < cols.length; k++) { S.push(0); }
    for (var c = 1; c < cols.length; c++) {
        var s = compactX ? -1e18 : S[c - 1], found = false;
        for (var r = 0; r < rows.length; r++) {
            var ri = rows[r].items; if (ri.length < 2) { continue; }
            for (i = 0; i < ri.length; i++) {
                if (ri[i].col !== c) { continue; }
                for (j = 0; j < ri.length; j++) {
                    if (ri[j].col >= c) { continue; }
                    var need = S[ri[j].col] + gap - (ri[i].l - ri[j].r);
                    found = true;
                    if (need > s) { s = need; }
                }
            }
        }
        if (!found) { s = S[c - 1]; }
        S[c] = s;
    }
    if (compactX && opt.tw && cols.length > 1) {
        var L0 = 1e18, R0 = -1e18;
        for (k = 0; k < it.length; k++) { var sc = S[it[k].col]; L0 = Math.min(L0, it[k].l + sc); R0 = Math.max(R0, it[k].r + sc); }
        var ex = opt.tw - (R0 - L0);
        if (ex > 0) { for (k = 0; k < cols.length; k++) { S[k] += ex * k / (cols.length - 1); } }
    }
    var minS = 0, maxS = 0;
    for (k = 0; k < S.length; k++) { if (S[k] < minS) { minS = S[k]; } if (S[k] > maxS) { maxS = S[k]; } }
    var midS = (minS + maxS) / 2;
    function dxOf(x) { return x.col >= 0 ? S[x.col] - midS : 0; }
    var D = []; for (k = 0; k < rows.length; k++) { D.push(0); }
    for (var rr = 1; rr < rows.length; rr++) {
        var d = compactY ? -1e18 : D[rr - 1], found2 = false;
        var cur = rows[rr].items;
        for (var p = 0; p < rr; p++) {
            var up = rows[p].items;
            for (i = 0; i < cur.length; i++) {
                for (j = 0; j < up.length; j++) {
                    var a = cur[i], u = up[j];
                    var al = a.l + dxOf(a), ar = a.r + dxOf(a), ul = u.l + dxOf(u), ur = u.r + dxOf(u);
                    if (al - ur >= gap - EPS || ul - ar >= gap - EPS) { continue; }
                    var needD = D[p] + gap - (u.b - a.t);
                    found2 = true;
                    if (needD > d) { d = needD; }
                }
            }
        }
        if (!found2) { d = D[rr - 1]; }
        D[rr] = d;
    }
    if (compactY && opt.th && rows.length > 1) {
        var T0 = -1e18, B0 = 1e18;
        for (k = 0; k < it.length; k++) { var dd = D[it[k].row]; T0 = Math.max(T0, it[k].t - dd); B0 = Math.min(B0, it[k].b - dd); }
        var ey = opt.th - (T0 - B0);
        if (ey > 0) { for (k = 0; k < rows.length; k++) { D[k] += ey * k / (rows.length - 1); } }
    }
    var minD = 0, maxD = 0;
    for (k = 0; k < D.length; k++) { if (D[k] < minD) { minD = D[k]; } if (D[k] > maxD) { maxD = D[k]; } }
    var midD = (minD + maxD) / 2;
    var moves = [];
    for (k = 0; k < it.length; k++) {
        var q = it[k];
        moves[q.i] = { dx: dxOf(q), dy: -(D[q.row] - midD) };
    }
    return { moves: moves, rows: rows.length, cols: cols.length };
}
function countClose(boxes, mv, gap) {
    var cnt = 0, n = boxes.length, i, j, EPS = 0.01;
    for (i = 0; i < n; i++) for (j = i + 1; j < n; j++) {
        var A = boxes[i], B = boxes[j], ma = mv ? mv[i] : { dx: 0, dy: 0 }, mb = mv ? mv[j] : { dx: 0, dy: 0 };
        var gx = Math.max((B.l + mb.dx) - (A.r + ma.dx), (A.l + ma.dx) - (B.r + mb.dx));
        var gy = Math.max((B.b + mb.dy) - (A.t + ma.dy), (A.b + ma.dy) - (B.t + mb.dy));
        if (gx < gap - EPS && gy < gap - EPS) { cnt++; }
    }
    return cnt;
}
// 칸(cell: {l,t,r,b}) 안쪽 margin 안에 들어가게 맞춘다. 반환: {moves, mode, over:[w,h]} 또는 mode="nofit"
function fitInCell(boxes, gap, cell, margin) {
    var inL = cell.l + margin, inR = cell.r - margin, inT = cell.t - margin, inB = cell.b + margin;
    var inW = inR - inL, inH = inT - inB;
    function bbox(plan) {
        var L = 1e18, R = -1e18, T = -1e18, B = 1e18, i;
        for (i = 0; i < boxes.length; i++) {
            var m = plan.moves[i];
            L = Math.min(L, boxes[i].l + m.dx); R = Math.max(R, boxes[i].r + m.dx);
            T = Math.max(T, boxes[i].t + m.dy); B = Math.min(B, boxes[i].b + m.dy);
        }
        return { L: L, R: R, T: T, B: B };
    }
    // 1) 가까운 곳만 벌리기
    var plan = planGrid(boxes, gap, {});
    var bb = bbox(plan);
    var cx = (bb.R - bb.L) > inW + 0.01, cy = (bb.T - bb.B) > inH + 0.01;
    var mode = "spread";
    // 2) 칸보다 넓으면 그 방향만 간격을 최소로 줄인 뒤 칸 폭에 맞춰 고르게 나누기
    if (cx || cy) {
        plan = planGrid(boxes, gap, { cx: cx, cy: cy, tw: inW, th: inH });
        bb = bbox(plan);
        mode = "fit";
        var overW = (bb.R - bb.L) - inW, overH = (bb.T - bb.B) - inH;
        if (overW > 0.01 || overH > 0.01) {
            return { mode: "nofit", overW: Math.max(overW, 0), overH: Math.max(overH, 0), plan: plan };
        }
    }
    // 3) 칸 안쪽으로 밀어 넣기
    var sx = 0, sy = 0;
    if (bb.L < inL) { sx = inL - bb.L; } else if (bb.R > inR) { sx = inR - bb.R; }
    if (bb.B < inB) { sy = inB - bb.B; } else if (bb.T > inT) { sy = inT - bb.T; }
    for (var i = 0; i < boxes.length; i++) { plan.moves[i].dx += sx; plan.moves[i].dy += sy; }
    return { mode: mode, plan: plan };
}
// 윤곽 기준 간격 계산 (순수 계산부, 일러스트 없이도 돌아감)
// unit: ogMakeUnit(polys). polys = 윤곽을 촘촘히 찍은 점들의 목록 [[ [x,y], ... ], ...] (일러스트 좌표, y 위로 +)
function ogMakeUnit(polys) {
    var px = [], py = [], k, i, P, l = 1e30, r = -1e30, t = -1e30, b = 1e30;
    for (k = 0; k < polys.length; k++) {
        P = polys[k];
        for (i = 0; i < P.length; i++) {
            px.push(P[i][0]); py.push(P[i][1]);
            if (P[i][0] < l) { l = P[i][0]; } if (P[i][0] > r) { r = P[i][0]; }
            if (P[i][1] > t) { t = P[i][1]; } if (P[i][1] < b) { b = P[i][1]; }
        }
    }
    return { polys: polys, px: px, py: py, l: l, r: r, t: t, b: b, dx: 0, dy: 0 };
}

// 점 (x, y)가 U의 윤곽 안에 있는가 (짝-홀 규칙, 구멍은 바깥으로 침)
function ogInside(U, x, y) {
    var qx = x - U.dx, qy = y - U.dy, inside = false, k, i, j, P, n, xi, yi, xj, yj;
    for (k = 0; k < U.polys.length; k++) {
        P = U.polys[k]; n = P.length;
        if (n < 3) { continue; }
        for (i = 0, j = n - 1; i < n; j = i++) {
            xi = P[i][0]; yi = P[i][1]; xj = P[j][0]; yj = P[j][1];
            if (((yi > qy) !== (yj > qy)) && (qx < (xj - xi) * (qy - yi) / (yj - yi) + xi)) { inside = !inside; }
        }
    }
    return inside;
}

// A, B 윤곽 사이의 가장 가까운 점 쌍. lim 이상 떨어져 있으면 null
function ogClosest(A, B, lim) {
    var ia = [], ib = [], i, j, x, y;
    var bl = B.l + B.dx - lim, br = B.r + B.dx + lim, bt = B.t + B.dy + lim, bb = B.b + B.dy - lim;
    for (i = 0; i < A.px.length; i++) {
        x = A.px[i] + A.dx; y = A.py[i] + A.dy;
        if (x >= bl && x <= br && y <= bt && y >= bb) { ia.push(i); }
    }
    if (ia.length === 0) { return null; }
    var al = A.l + A.dx - lim, ar = A.r + A.dx + lim, at = A.t + A.dy + lim, ab = A.b + A.dy - lim;
    for (j = 0; j < B.px.length; j++) {
        x = B.px[j] + B.dx; y = B.py[j] + B.dy;
        if (x >= al && x <= ar && y <= at && y >= ab) { ib.push(j); }
    }
    if (ib.length === 0) { return null; }
    var best = 1e30, bi = -1, bj = -1, ax, ay, bx, by, ddx, ddy, d2;
    for (i = 0; i < ia.length; i++) {
        ax = A.px[ia[i]] + A.dx; ay = A.py[ia[i]] + A.dy;
        for (j = 0; j < ib.length; j++) {
            bx = B.px[ib[j]] + B.dx; by = B.py[ib[j]] + B.dy;
            ddx = bx - ax; ddy = by - ay; d2 = ddx * ddx + ddy * ddy;
            if (d2 < best) { best = d2; bi = ia[i]; bj = ib[j]; }
        }
    }
    if (bi < 0) { return null; }
    return { d: Math.sqrt(best), ax: A.px[bi] + A.dx, ay: A.py[bi] + A.dy, bx: B.px[bj] + B.dx, by: B.py[bj] + B.dy };
}

// 두 그림이 서로 겹쳐 있는가 (윤곽 점 일부가 상대 윤곽 안에 있으면 겹친 것)
function ogOverlap(A, B) {
    if (A.l + A.dx > B.r + B.dx || B.l + B.dx > A.r + A.dx || A.b + A.dy > B.t + B.dy || B.b + B.dy > A.t + A.dy) { return false; }
    var i, s, n;
    n = A.px.length; s = Math.max(1, Math.floor(n / 16));
    for (i = 0; i < n; i += s) { if (ogInside(B, A.px[i] + A.dx, A.py[i] + A.dy)) { return true; } }
    n = B.px.length; s = Math.max(1, Math.floor(n / 16));
    for (i = 0; i < n; i += s) { if (ogInside(A, B.px[i] + B.dx, B.py[i] + B.dy)) { return true; } }
    return false;
}

// 기준 간격 T보다 가까우면 {overlap, c}, 아니면 null
function ogViol(A, B, T) {
    var gx = Math.max((B.l + B.dx) - (A.r + A.dx), (A.l + A.dx) - (B.r + B.dx));
    var gy = Math.max((B.b + B.dy) - (A.t + A.dy), (A.b + A.dy) - (B.t + B.dy));
    if (gx >= T || gy >= T) { return null; }
    if (ogOverlap(A, B)) { return { overlap: true, c: null }; }
    var c = ogClosest(A, B, T);
    if (c && c.d < T) { return { overlap: false, c: c }; }
    return null;
}

// 읽는 순서(위 줄 먼저, 같은 줄은 왼쪽 먼저)로 a가 b보다 앞이면 true
function ogEarlier(a, b) {
    var cya = (a.t + a.b) / 2 + a.dy, cyb = (b.t + b.b) / 2 + b.dy;
    var ha = a.t - a.b, hb = b.t - b.b;
    if (Math.abs(cya - cyb) > 0.5 * Math.min(ha, hb)) { return cya > cyb; }
    return ((a.l + a.r) / 2 + a.dx) < ((b.l + b.r) / 2 + b.dx);
}

function ogCountClose(units, G) {
    var n = 0, i, j;
    for (i = 0; i < units.length; i++) {
        for (j = i + 1; j < units.length; j++) { if (ogViol(units[i], units[j], G)) { n++; } }
    }
    return n;
}

// 가까운(겹친) 쌍만 밀어낸다. 줄/열이 틀어지지 않게 가로 또는 세로 한 방향으로만 민다.
// 반환: { moves[{idx,dx,dy}], before, after, passes, overlapFix }
function ogPlan(units, G, margin) {
    var T = G + margin, i, j, pass, changed, overlapFix = 0;
    var before = ogCountClose(units, G);
    var maxPass = 200;
    for (pass = 0; pass < maxPass; pass++) {
        changed = false;
        for (i = 0; i < units.length; i++) {
            for (j = i + 1; j < units.length; j++) {
                var A = units[i], B = units[j];
                var v = ogViol(A, B, T);
                if (!v) { continue; }
                var E = ogEarlier(A, B) ? A : B, M = (E === A) ? B : A;
                var ex, ey, mx, my, need, axis, sgn;
                if (v.overlap) {
                    overlapFix++;
                    var cxE = (E.l + E.r) / 2 + E.dx, cxM = (M.l + M.r) / 2 + M.dx;
                    var cyE = (E.t + E.b) / 2 + E.dy, cyM = (M.t + M.b) / 2 + M.dy;
                    // 겹쳤으면 중심이 벌어진 쪽(가로/세로)으로 조금씩 밀어 겹침부터 푼다. 이후 가까운 쌍 처리가 정확한 간격을 맞춘다.
                    var rx = Math.abs(cxM - cxE) / ((E.r - E.l) + (M.r - M.l)), ry = Math.abs(cyM - cyE) / ((E.t - E.b) + (M.t - M.b));
                    if (rx >= ry) { M.dx += ((cxM >= cxE) ? 1 : -1) * T * 0.5; } else { M.dy += ((cyM >= cyE) ? 1 : -1) * T * 0.5; }
                    changed = true; continue;
                }
                if (E === A) { ex = v.c.ax; ey = v.c.ay; mx = v.c.bx; my = v.c.by; }
                else { ex = v.c.bx; ey = v.c.by; mx = v.c.ax; my = v.c.ay; }
                var vx = mx - ex, vy = my - ey;
                var needX = Math.sqrt(Math.max(0, T * T - vy * vy)) - Math.abs(vx);
                var needY = Math.sqrt(Math.max(0, T * T - vx * vx)) - Math.abs(vy);
                var sx = (Math.abs(vx) > 1e-6) ? (vx > 0 ? 1 : -1) : ((((M.l + M.r) / 2 + M.dx) >= ((E.l + E.r) / 2 + E.dx)) ? 1 : -1);
                var sy = (Math.abs(vy) > 1e-6) ? (vy > 0 ? 1 : -1) : ((((M.t + M.b) / 2 + M.dy) >= ((E.t + E.b) / 2 + E.dy)) ? 1 : -1);
                if (needX <= needY) { M.dx += sx * needX; } else { M.dy += sy * needY; }
                changed = true;
            }
        }
        if (!changed) { break; }
    }
    var moves = [];
    for (i = 0; i < units.length; i++) {
        if (Math.abs(units[i].dx) > 0.01 || Math.abs(units[i].dy) > 0.01) { moves.push({ idx: i, dx: units[i].dx, dy: units[i].dy }); }
    }
    return { moves: moves, before: before, after: ogCountClose(units, G - 0.01), passes: pass, overlapFix: overlapFix };
}
// 줄 단위 정돈: 같은 줄의 이웃 이미지 사이를 정확히 gap으로 붙이고(줄은 묶음 가운데에 맞춤),
// 위아래 줄은 가장 가까운 이미지끼리 정확히 gap이 되게 맞춘다. 묶음 전체의 가운데 위치는 그대로.
// box: {l,t,r,b} 일러스트 좌표(y 위로 +). 반환: { moves[{dx,dy}], rows }
function planRows(boxes, gap) {
    var n = boxes.length, i, j, k, EPS = 0.01;
    var it = [], L0 = 1e18, R0 = -1e18, T0 = -1e18, B0 = 1e18;
    for (i = 0; i < n; i++) {
        var b = boxes[i];
        it.push({ i: i, l: b.l, t: b.t, r: b.r, b: b.b, cy: (b.t + b.b) / 2, row: -1, dx: 0, dy: 0 });
        L0 = Math.min(L0, b.l); R0 = Math.max(R0, b.r); T0 = Math.max(T0, b.t); B0 = Math.min(B0, b.b);
    }
    // 줄 나누기: 중심 높이가 앞 줄의 높이 범위 안이면 같은 줄
    var byY = it.slice().sort(function (a, c) { return c.cy - a.cy; });
    var rows = [];
    for (k = 0; k < byY.length; k++) {
        var x = byY[k], last = rows.length ? rows[rows.length - 1] : null;
        if (last && x.cy <= last.t && x.cy >= last.b) {
            last.items.push(x); x.row = rows.length - 1;
            if (x.t > last.t) { last.t = x.t; } if (x.b < last.b) { last.b = x.b; }
        } else { rows.push({ t: x.t, b: x.b, items: [x] }); x.row = rows.length - 1; }
    }
    // 가로: 줄마다 왼쪽부터 gap 간격으로 붙이고, 줄 가운데를 묶음 가운데에 맞춘다
    var cxAll = (L0 + R0) / 2;
    for (k = 0; k < rows.length; k++) {
        var ri = rows[k].items.slice().sort(function (a, c) { return (a.l + a.r) - (c.l + c.r); });
        var W = 0;
        for (i = 0; i < ri.length; i++) { W += ri[i].r - ri[i].l; }
        W += gap * (ri.length - 1);
        var xpos = cxAll - W / 2;
        for (i = 0; i < ri.length; i++) { ri[i].dx = xpos - ri[i].l; xpos += (ri[i].r - ri[i].l) + gap; }
    }
    // 세로: 위 줄과 가로로 가까운(겹치거나 gap 안쪽) 이미지 중 가장 가까운 쌍이 정확히 gap이 되게
    var D = []; for (k = 0; k < rows.length; k++) { D.push(0); }
    for (var rr = 1; rr < rows.length; rr++) {
        var d = -1e18, found = false, cur = rows[rr].items;
        for (var p = 0; p < rr; p++) {
            var up = rows[p].items;
            for (i = 0; i < cur.length; i++) {
                for (j = 0; j < up.length; j++) {
                    var a = cur[i], u = up[j];
                    var al = a.l + a.dx, ar = a.r + a.dx, ul = u.l + u.dx, ur = u.r + u.dx;
                    if (al - ur >= gap - EPS || ul - ar >= gap - EPS) { continue; }
                    var need = D[p] + gap - (u.b - a.t);
                    found = true;
                    if (need > d) { d = need; }
                }
            }
        }
        if (!found) { d = D[rr - 1] + gap - (rows[rr - 1].b - rows[rr].t); }
        D[rr] = d;
    }
    // 세로 가운데 유지
    var T1 = -1e18, B1 = 1e18;
    for (k = 0; k < it.length; k++) { T1 = Math.max(T1, it[k].t - D[it[k].row]); B1 = Math.min(B1, it[k].b - D[it[k].row]); }
    var sy = (T0 + B0) / 2 - (T1 + B1) / 2;
    var moves = [];
    for (k = 0; k < it.length; k++) { moves[it[k].i] = { dx: it[k].dx, dy: -D[it[k].row] + sy }; }
    return { moves: moves, rows: rows.length };
}
// 격자(표) 정돈: 이미지를 줄과 열로 나눈 뒤, 열 폭 = 그 열에서 가장 넓은 그림, 줄 높이 = 그 줄에서 가장 높은 그림.
// 열과 열, 줄과 줄 사이를 똑같은 간격으로 두고 그림은 자기 칸 가운데에 놓는다.
// fill=true : 지금 이미지들이 차지한 영역을 고르게 채운다(간격은 최소 gap 이상).
// fill=false: 간격을 정확히 gap으로 붙이고 묶음은 원래 가운데에 둔다.
// box: {l,t,r,b} 일러스트 좌표(y 위로 +). 반환: { moves[{dx,dy}], rows, cols, gx, gy } 또는 { err }
function planBands(boxes, gap, fill) {
    var n = boxes.length, i, k, it = [], L0 = 1e18, R0 = -1e18, T0 = -1e18, B0 = 1e18;
    for (i = 0; i < n; i++) {
        var b = boxes[i];
        it.push({ i: i, w: b.r - b.l, h: b.t - b.b, cx: (b.l + b.r) / 2, cy: (b.t + b.b) / 2, row: -1, col: -1 });
        L0 = Math.min(L0, b.l); R0 = Math.max(R0, b.r); T0 = Math.max(T0, b.t); B0 = Math.min(B0, b.b);
    }
    // 줄 나누기: 위에서부터, 중심 높이가 그 줄 평균 중심에서 평균 높이의 절반 넘게 벗어나면 새 줄
    var byY = it.slice().sort(function (a, c) { return c.cy - a.cy; });
    var rows = [];
    for (k = 0; k < byY.length; k++) {
        var x = byY[k], R = rows.length ? rows[rows.length - 1] : null;
        if (R && (R.sy / R.n) - x.cy < 0.5 * (R.sh / R.n)) { R.n++; R.sy += x.cy; R.sh += x.h; x.row = rows.length - 1; }
        else { rows.push({ n: 1, sy: x.cy, sh: x.h }); x.row = rows.length - 1; }
    }
    // 열 나누기: 왼쪽부터 같은 방식
    var byX = it.slice().sort(function (a, c) { return a.cx - c.cx; });
    var cols = [];
    for (k = 0; k < byX.length; k++) {
        var y = byX[k], C = cols.length ? cols[cols.length - 1] : null;
        if (C && y.cx - (C.sx / C.n) < 0.5 * (C.sw / C.n)) { C.n++; C.sx += y.cx; C.sw += y.w; y.col = cols.length - 1; }
        else { cols.push({ n: 1, sx: y.cx, sw: y.w }); y.col = cols.length - 1; }
    }
    // 한 칸에 그림이 둘 이상이면 표로 볼 수 없음
    var seen = {};
    for (k = 0; k < it.length; k++) {
        var key = it[k].row + "_" + it[k].col;
        if (seen[key]) { return { err: "같은 자리에 이미지 2개" }; }
        seen[key] = true;
    }
    var W = [], H = [], sW = 0, sH = 0;
    for (k = 0; k < cols.length; k++) { W.push(0); }
    for (k = 0; k < rows.length; k++) { H.push(0); }
    for (k = 0; k < it.length; k++) {
        if (it[k].w > W[it[k].col]) { W[it[k].col] = it[k].w; }
        if (it[k].h > H[it[k].row]) { H[it[k].row] = it[k].h; }
    }
    for (k = 0; k < W.length; k++) { sW += W[k]; }
    for (k = 0; k < H.length; k++) { sH += H[k]; }
    var gx = gap, gy = gap;
    if (fill) {
        if (cols.length > 1) { gx = Math.max(gap, ((R0 - L0) - sW) / (cols.length - 1)); }
        if (rows.length > 1) { gy = Math.max(gap, ((T0 - B0) - sH) / (rows.length - 1)); }
    }
    var TW = sW + gx * (cols.length - 1), TH = sH + gy * (rows.length - 1);
    var xc = [], yc = [], pos = (L0 + R0) / 2 - TW / 2;
    for (k = 0; k < cols.length; k++) { xc.push(pos + W[k] / 2); pos += W[k] + gx; }
    pos = (T0 + B0) / 2 + TH / 2;
    for (k = 0; k < rows.length; k++) { yc.push(pos - H[k] / 2); pos -= H[k] + gy; }
    var moves = [];
    for (k = 0; k < it.length; k++) { moves[it[k].i] = { dx: xc[it[k].col] - it[k].cx, dy: yc[it[k].row] - it[k].cy }; }
    var rowOf = [], colOf = [];
    for (k = 0; k < it.length; k++) { rowOf[it[k].i] = it[k].row; colOf[it[k].i] = it[k].col; }
    return { moves: moves, rows: rows.length, cols: cols.length, gx: gx, gy: gy, rowOf: rowOf, colOf: colOf };
}
// 일러스트레이터 스크립트(ExtendScript)는 오래된 자바스크립트라 배열 indexOf가 없다 -- 직접 찾는다
function ogHas(arr, v) {
    for (var z = 0; z < arr.length; z++) { if (arr[z] === v) { return true; } }
    return false;
}
// 표 모양이 아닌 자유 배치(크기가 제각각인 직사각 스티커, 여러 줄에 걸친 세로 스티커 등)용 정돈.
// 지금 배치의 앞뒤·위아래 순서는 그대로 두고, 이웃한 그림끼리 가로 간격 gx, 세로 간격 gy로 맞춘다.
// 가로: 왼쪽에 있는 이웃(세로 범위가 겹치는 그림) 오른쪽 끝 + gx 위치로 붙인다(왼쪽 끝 기준).
// 세로: 위에 있는 이웃(가로 범위가 겹치는 그림) 아래 끝 - gy 위치로 붙인다(위쪽 끝 기준).
function ogFreeOnce(it, gx, gy) {
    var n = it.length, i, j, k, L0 = 1e18, T0 = -1e18;
    for (i = 0; i < n; i++) { L0 = Math.min(L0, it[i].l); T0 = Math.max(T0, it[i].t); }
    var byL = [], byT = [];
    for (i = 0; i < n; i++) { byL.push(i); byT.push(i); }
    byL.sort(function (a, c) { return it[a].cx - it[c].cx; });
    byT.sort(function (a, c) { return it[c].cy - it[a].cy; });
    // 처음 제약: 지금 배치에서 세로 범위가 겹치는 좌우 이웃, 가로 범위가 겹치는 위아래 이웃
    var cx = [], cy = [];
    for (i = 0; i < n; i++) { cx.push([]); cy.push([]); }
    for (i = 0; i < n; i++) for (j = 0; j < n; j++) {
        if (i === j) { continue; }
        if (it[i].rel[j] === "L" && Math.min(it[i].t, it[j].t) > Math.max(it[i].b, it[j].b)) { cx[j].push(i); }
        if (it[i].rel[j] === "U" && Math.min(it[i].r, it[j].r) > Math.max(it[i].l, it[j].l)) { cy[j].push(i); }
    }
    var x = [], y = [], guard;
    for (guard = 0; guard < 200; guard++) {
        x = []; y = [];
        for (i = 0; i < n; i++) { x.push(L0); y.push(T0); }
        for (k = 0; k < n; k++) { j = byL[k]; for (var q = 0; q < cx[j].length; q++) { i = cx[j][q]; x[j] = Math.max(x[j], x[i] + it[i].w + gx); } }
        for (k = 0; k < n; k++) { j = byT[k]; for (var q2 = 0; q2 < cy[j].length; q2++) { i = cy[j][q2]; y[j] = Math.min(y[j], (y[i] - it[i].h) - gy); } }
        // 붙인 뒤 새로 가까워진 쌍이 있으면 원래 관계대로 제약을 더하고 다시 계산
        var added = false;
        for (i = 0; i < n; i++) for (j = 0; j < n; j++) {
            if (i === j) { continue; }
            var sxg = Math.max(x[j] - (x[i] + it[i].w), x[i] - (x[j] + it[j].w));
            var syg = Math.max((y[i] - it[i].h) - y[j], (y[j] - it[j].h) - y[i]);
            if (sxg >= gx - 0.01 || syg >= gy - 0.01) { continue; }
            if (it[i].rel[j] === "L" && !ogHas(cx[j], i)) { cx[j].push(i); added = true; }
            else if (it[i].rel[j] === "U" && !ogHas(cy[j], i)) { cy[j].push(i); added = true; }
        }
        if (!added) { break; }
    }
    var L = 1e18, R = -1e18, T = -1e18, B = 1e18;
    for (i = 0; i < n; i++) { L = Math.min(L, x[i]); R = Math.max(R, x[i] + it[i].w); T = Math.max(T, y[i]); B = Math.min(B, y[i] - it[i].h); }
    return { x: x, y: y, W: R - L, H: T - B, L: L, T: T };
}
// fill=true: 지금 영역 폭·높이를 넘지 않는 한 간격을 넓혀 채운다(최소 gap). 상하좌우 간격은 같은 값.
function planFree(boxes, gap, fill) {
    var n = boxes.length, i, j, it = [], L0 = 1e18, R0 = -1e18, T0 = -1e18, B0 = 1e18;
    for (i = 0; i < n; i++) {
        var b = boxes[i];
        it.push({ l: b.l, t: b.t, r: b.r, b: b.b, w: b.r - b.l, h: b.t - b.b, cx: (b.l + b.r) / 2, cy: (b.t + b.b) / 2, rel: [] });
        L0 = Math.min(L0, b.l); R0 = Math.max(R0, b.r); T0 = Math.max(T0, b.t); B0 = Math.min(B0, b.b);
    }
    // 두 그림의 관계를 지금 배치에서 한 번 정한다: 가로로 더 떨어져 있으면 좌우 관계, 아니면 위아래 관계
    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            if (i === j) { it[i].rel.push(""); continue; }
            var A = it[i], C = it[j];
            var sx = Math.max(C.l - A.r, A.l - C.r), sy = Math.max(A.b - C.t, C.b - A.t);
            if (sx >= sy) { it[i].rel.push(A.cx < C.cx ? "L" : ""); }
            else { it[i].rel.push(A.cy > C.cy ? "U" : ""); }
        }
    }
    var gx = gap, gy = gap, res = ogFreeOnce(it, gx, gy);
    if (fill) {
        // 가로 간격: 폭이 지금 영역 폭을 넘지 않는 가장 큰 값 (반씩 나눠 찾기)
        var lo = gap, hi = gap + (R0 - L0), k;
        if (ogFreeOnce(it, lo, gy).W < (R0 - L0)) {
            for (k = 0; k < 30; k++) { var mid = (lo + hi) / 2; if (ogFreeOnce(it, mid, gy).W <= (R0 - L0)) { lo = mid; } else { hi = mid; } }
            gx = lo;
        }
        lo = gap; hi = gap + (T0 - B0);
        if (ogFreeOnce(it, gx, lo).H < (T0 - B0)) {
            for (k = 0; k < 30; k++) { var mid2 = (lo + hi) / 2; if (ogFreeOnce(it, gx, mid2).H <= (T0 - B0)) { lo = mid2; } else { hi = mid2; } }
            gy = lo;
        }
        // 자유 배치는 상하좌우 간격을 똑같이: 둘 중 작은 값으로 통일
        gx = gy = Math.min(gx, gy);
        res = ogFreeOnce(it, gx, gy);
    }
    // 묶음을 원래 영역 가운데에 둔다
    var sx0 = (L0 + R0) / 2 - (res.L + res.W / 2), sy0 = (T0 + B0) / 2 - (res.T - res.H / 2);
    var moves = [];
    for (i = 0; i < n; i++) { moves.push({ dx: res.x[i] + sx0 - it[i].l, dy: res.y[i] + sy0 - it[i].t }); }
    return { moves: moves, gx: gx, gy: gy };
}
// 배치 판정: 줄끼리(열끼리) 높이(폭) 범위가 크게 겹치면 줄(열)로 나눌 수 없음 (여러 줄에 걸친 그림 등)
// 반환: { rows: 줄로 나눌 수 있음, cols: 열로도 나눌 수 있음 }
function ogLayoutKind(boxes, plan) {
    var res = { rows: true, cols: true };
    if (!plan.rowOf) { return { rows: false, cols: false }; }
    var rowsR = [], colsR = [], i, k, m;
    for (i = 0; i < boxes.length; i++) {
        var r = plan.rowOf[i], c = plan.colOf[i], b = boxes[i];
        if (!rowsR[r]) { rowsR[r] = { t: b.t, b: b.b }; } else { rowsR[r].t = Math.max(rowsR[r].t, b.t); rowsR[r].b = Math.min(rowsR[r].b, b.b); }
        if (!colsR[c]) { colsR[c] = { l: b.l, r: b.r }; } else { colsR[c].l = Math.min(colsR[c].l, b.l); colsR[c].r = Math.max(colsR[c].r, b.r); }
    }
    for (k = 0; k < rowsR.length; k++) for (m = k + 1; m < rowsR.length; m++) {
        var ov = Math.min(rowsR[k].t, rowsR[m].t) - Math.max(rowsR[k].b, rowsR[m].b);
        if (ov > 0.25 * Math.min(rowsR[k].t - rowsR[k].b, rowsR[m].t - rowsR[m].b)) { res.rows = false; }
    }
    for (k = 0; k < colsR.length; k++) for (m = k + 1; m < colsR.length; m++) {
        var ov2 = Math.min(colsR[k].r, colsR[m].r) - Math.max(colsR[k].l, colsR[m].l);
        if (ov2 > 0.25 * Math.min(colsR[k].r - colsR[k].l, colsR[m].r - colsR[m].l)) { res.cols = false; }
    }
    if (plan.err) { res.cols = false; }
    if (!res.rows) { res.cols = false; }
    return res;
}

// 줄 정돈: 줄은 반듯한데 열이 맞지 않는 배치(줄마다 크기·개수가 다른 직사각 스티커 등)
// 줄마다 왼쪽부터 놓고, fill이면 줄의 양 끝을 묶음 폭에 맞춰 사이를 고르게(최소 gap), 아니면 gap으로 붙여 가운데 정렬.
// 줄과 줄 사이도 fill이면 높이에 맞춰 고르게(최소 gap), 아니면 gap. 그림은 줄 높이 가운데.
function planRowsJ(boxes, gap, fill, rowOf) {
    var n = boxes.length, i, k, L0 = 1e18, R0 = -1e18, T0 = -1e18, B0 = 1e18, nr = 0;
    for (i = 0; i < n; i++) {
        L0 = Math.min(L0, boxes[i].l); R0 = Math.max(R0, boxes[i].r); T0 = Math.max(T0, boxes[i].t); B0 = Math.min(B0, boxes[i].b);
        nr = Math.max(nr, rowOf[i] + 1);
    }
    var rows = [];
    for (k = 0; k < nr; k++) { rows.push({ idx: [], w: 0, h: 0 }); }
    for (i = 0; i < n; i++) {
        var R = rows[rowOf[i]];
        R.idx.push(i); R.w += boxes[i].r - boxes[i].l; R.h = Math.max(R.h, boxes[i].t - boxes[i].b);
    }
    var maxNat = 0, sH = 0;
    for (k = 0; k < nr; k++) {
        rows[k].idx.sort(function (a, c) { return (boxes[a].l + boxes[a].r) - (boxes[c].l + boxes[c].r); });
        maxNat = Math.max(maxNat, rows[k].w + gap * (rows[k].idx.length - 1));
        sH += rows[k].h;
    }
    var W = fill ? Math.max(R0 - L0, maxNat) : maxNat;
    var cx = (L0 + R0) / 2, left = cx - W / 2;
    var gy = gap;
    if (fill && nr > 1) { gy = Math.max(gap, ((T0 - B0) - sH) / (nr - 1)); }
    var TH = sH + gy * (nr - 1), top = (T0 + B0) / 2 + TH / 2;
    var moves = [], minGx = 1e18, maxGx = 0;
    for (k = 0; k < nr; k++) {
        var Rk = rows[k], m = Rk.idx.length, g = gap, x;
        if (fill && m > 1) { g = Math.max(gap, (W - Rk.w) / (m - 1)); }
        var rowW = Rk.w + g * (m - 1);
        x = (fill && m > 1) ? left : cx - rowW / 2;
        if (m > 1) { minGx = Math.min(minGx, g); maxGx = Math.max(maxGx, g); }
        var yc = top - Rk.h / 2;
        for (var q = 0; q < m; q++) {
            var bi = boxes[Rk.idx[q]];
            moves[Rk.idx[q]] = { dx: x - bi.l, dy: yc - (bi.t + bi.b) / 2 };
            x += (bi.r - bi.l) + g;
        }
        top -= Rk.h + gy;
    }
    if (minGx > 1e17) { minGx = gap; maxGx = gap; }
    return { moves: moves, rows: nr, gx: minGx, gxMax: maxGx, gy: gy };
}
// 일러스트 쪽: 선택한 오브젝트의 실제 그림 윤곽(투명 여백 제외) 상자를 읽어 planGrid로 줄/열 간격을 정확히 맞춘다. (칸/사각형 필요 없음)
// 돌려주는 값: { err } 또는 { head, report[], moves[{item,dx,dy}], movedCount, unresolved, failed }
function outlineCompute(doc, items, mm, fill) {
    var PT = 72 / 25.4;
    var G = mm * PT, MARGIN = 0.15 * PT, STEP = 0.4 * PT, MAXPTS = 2500;
    var failed = 0, skipped = 0, i, k;
    var tmp = doc.layers.add(); tmp.name = "__gap_tmp";

    function dist(a, b) { var x = a[0] - b[0], y = a[1] - b[1]; return Math.sqrt(x * x + y * y); }
    // 패스를 촘촘한 점들로 편다 (곡선 포함)
    function flatten(p, step) {
        var out = [], pts, n, s, a, b, p0, c0, c1, p1, len, m, t, u, q;
        try { pts = p.pathPoints; n = pts.length; } catch (e) { return out; }
        if (n === 0) { return out; }
        var segs = p.closed ? n : n - 1;
        for (s = 0; s < segs; s++) {
            a = pts[s]; b = pts[(s + 1) % n];
            p0 = a.anchor; c0 = a.rightDirection; c1 = b.leftDirection; p1 = b.anchor;
            len = dist(p0, c0) + dist(c0, c1) + dist(c1, p1);
            m = Math.max(1, Math.ceil(len / step)); if (m > 60) { m = 60; }
            for (q = 0; q < m; q++) {
                t = q / m; u = 1 - t;
                out.push([u * u * u * p0[0] + 3 * u * u * t * c0[0] + 3 * u * t * t * c1[0] + t * t * t * p1[0],
                          u * u * u * p0[1] + 3 * u * u * t * c0[1] + 3 * u * t * t * c1[1] + t * t * t * p1[1]]);
            }
        }
        if (!p.closed) { out.push([pts[n - 1].anchor[0], pts[n - 1].anchor[1]]); }
        return out;
    }
    function rectPoly(vb) { // [l, t, r, b]
        var out = [], s = STEP * 2, x, y;
        for (x = vb[0]; x < vb[2]; x += s) { out.push([x, vb[1]]); }
        for (y = vb[1]; y > vb[3]; y -= s) { out.push([vb[2], y]); }
        for (x = vb[2]; x > vb[0]; x -= s) { out.push([x, vb[3]]); }
        for (y = vb[3]; y < vb[1]; y += s) { out.push([vb[0], y]); }
        return out;
    }
    function collectPaths(it, polys) {
        var t = it.typename, q;
        if (t === "PathItem") { var f = flatten(it, STEP); if (f.length >= 3) { polys.push(f); } }
        else if (t === "CompoundPathItem") { for (q = 0; q < it.pathItems.length; q++) { collectPaths(it.pathItems[q], polys); } }
        else if (t === "GroupItem") { for (q = 0; q < it.pageItems.length; q++) { collectPaths(it.pageItems[q], polys); } }
    }
    // 래스터 이미지: 복제해서 흑백으로 따라 그린 뒤 그 윤곽을 읽는다 (투명 여백 제외)
    function traceOutline(img) {
        var dup = null, polys = [], g = null;
        try {
            dup = img.duplicate(tmp, ElementPlacement.PLACEATEND);
            var pi = dup.trace();
            var o = pi.tracing.tracingOptions;
            o.tracingMode = TracingModeType.TRACINGMODEBLACKANDWHITE;
            o.threshold = 250; o.ignoreWhite = true; o.fills = true; o.strokes = false;
            app.redraw();
            g = pi.tracing.expandTracing();
            if (g) { collectPaths(g, polys); }
            // 이미지 속 먼지(투명 영역에 남은 작은 점)는 윤곽에서 뺀다: 가로·세로 모두 0.8mm 미만인 조각
            var keepP = [], qq, P0, mnx, mxx, mny, mxy, kk;
            for (qq = 0; qq < polys.length; qq++) {
                P0 = polys[qq]; mnx = 1e18; mxx = -1e18; mny = 1e18; mxy = -1e18;
                for (kk = 0; kk < P0.length; kk++) { mnx = Math.min(mnx, P0[kk][0]); mxx = Math.max(mxx, P0[kk][0]); mny = Math.min(mny, P0[kk][1]); mxy = Math.max(mxy, P0[kk][1]); }
                if ((mxx - mnx) >= 0.8 * PT || (mxy - mny) >= 0.8 * PT) { keepP.push(P0); }
            }
            if (keepP.length > 0) { polys = keepP; }
        } catch (e) { polys = []; }
        try { if (g) { g.remove(); } } catch (e1) {}
        try { if (dup) { dup.remove(); } } catch (e2) {}
        return polys;
    }
    function gather(it, polys) {
        var t = it.typename, q;
        if (t === "RasterItem" || t === "PlacedItem") {
            var tp = traceOutline(it);
            if (tp.length > 0) { for (q = 0; q < tp.length; q++) { polys.push(tp[q]); } }
            else { failed++; polys.push(rectPoly(it.visibleBounds)); }
        } else if (t === "PathItem") {
            if (it.guides || (!it.filled && !it.stroked)) { return; }
            var f = flatten(it, STEP); if (f.length >= 3) { polys.push(f); }
        } else if (t === "CompoundPathItem") {
            for (q = 0; q < it.pathItems.length; q++) { var f2 = flatten(it.pathItems[q], STEP); if (f2.length >= 3) { polys.push(f2); } }
        } else if (t === "GroupItem" && !it.clipped) {
            for (q = 0; q < it.pageItems.length; q++) { gather(it.pageItems[q], polys); }
        } else {
            polys.push(rectPoly(it.visibleBounds));
        }
    }
    function thin(polys) { // 점이 너무 많으면 솎아 낸다
        var n = 0, q, k2;
        for (q = 0; q < polys.length; q++) { n += polys[q].length; }
        if (n <= MAXPTS) { return polys; }
        var every = Math.ceil(n / MAXPTS), out = [], P, R2;
        for (q = 0; q < polys.length; q++) {
            P = polys[q]; R2 = [];
            for (k2 = 0; k2 < P.length; k2 += every) { R2.push(P[k2]); }
            if (R2.length >= 3) { out.push(R2); }
        }
        return out;
    }

    var units = [], srcs = [], frames = 0, texts = 0, offBoard = 0, abRect = null;
    try { abRect = doc.artboards[doc.artboards.getActiveArtboardIndex()].artboardRect; } catch (eA) { abRect = null; }
    try {
        var keep = [];
        for (i = 0; i < items.length; i++) { keep.push(items[i]); }
        for (i = 0; i < keep.length; i++) {
            var it = keep[i], polys = [];
            try { if (it.layer.name.indexOf("__") === 0) { continue; } } catch (e8) {}
            // 글자(제목·안내문), 안내선, 잠긴/숨긴 오브젝트는 스티커가 아니므로 건드리지 않는다
            var tn0 = it.typename;
            if (tn0 === "TextFrame" || tn0 === "LegacyTextItem") { texts++; continue; }
            try { if (it.guides || it.locked || it.hidden) { skipped++; continue; } } catch (e9) {}
            try { gather(it, polys); } catch (eg) { polys = []; }
            polys = thin(polys);
            if (polys.length === 0) { skipped++; continue; }
            var U0 = ogMakeUnit(polys);
            // 지금 대지 밖에 있는 오브젝트(대지 옆에 놓아 둔 작은 도형, 메모 등)는 빼고 계산한다
            if (abRect) {
                var ucx = (U0.l + U0.r) / 2, ucy = (U0.t + U0.b) / 2;
                if (ucx < abRect[0] || ucx > abRect[2] || ucy > abRect[1] || ucy < abRect[3]) { offBoard++; continue; }
            }
            units.push(U0); srcs.push(it);
        }
    } finally { try { tmp.remove(); } catch (e3) {} }

    // 틀(색칠된 칸 등) 제외: 실제 윤곽 상자가 다른 그림 2개 이상의 중심을 감싸는 '패스' 오브젝트만.
    // 이미지(래스터)와 그룹은 투명 여백 때문에 상자가 커 보여도 틀로 보지 않는다.
    var keepU = [], keepS = [];
    for (i = 0; i < units.length; i++) {
        var tn = srcs[i].typename, inside = 0;
        if (tn === "PathItem" || tn === "CompoundPathItem") {
            for (k = 0; k < units.length; k++) {
                if (k === i) { continue; }
                var ccx = (units[k].l + units[k].r) / 2, ccy = (units[k].t + units[k].b) / 2;
                if (ccx > units[i].l && ccx < units[i].r && ccy < units[i].t && ccy > units[i].b) { inside++; }
            }
        }
        if (inside >= 2) { frames++; continue; }
        keepU.push(units[i]); keepS.push(srcs[i]);
    }
    units = keepU; srcs = keepS;
    if (units.length < 2) { return { err: "간격을 맞출 이미지가 2개 이상 선택되어야 합니다." }; }

    // 표 모양(같은 줄·같은 열에 반듯이 놓인 배치)이면 표 정돈, 아니면 자유 배치 정돈
    var boxes = [];
    for (i = 0; i < units.length; i++) { boxes.push({ l: units[i].l, t: units[i].t, r: units[i].r, b: units[i].b }); }
    var plan = planBands(boxes, G, fill), mode = "grid";
    var kind = ogLayoutKind(boxes, plan);
    if (!kind.cols && kind.rows) { plan = planRowsJ(boxes, G, fill, plan.rowOf); mode = "rows"; }
    else if (!kind.cols) { plan = planFree(boxes, G, fill); mode = "free"; }
    // 묶음을 가이드(안내선) 안쪽 가운데에 둔다. 가이드가 없는 쪽은 대지 가장자리를 쓴다.
    var BL = 1e18, BR = -1e18, BT = -1e18, BB = 1e18, OL = 1e18, OR = -1e18, OT = -1e18, OB = 1e18;
    for (i = 0; i < boxes.length; i++) {
        var mv0 = plan.moves[i];
        BL = Math.min(BL, boxes[i].l + mv0.dx); BR = Math.max(BR, boxes[i].r + mv0.dx);
        BT = Math.max(BT, boxes[i].t + mv0.dy); BB = Math.min(BB, boxes[i].b + mv0.dy);
        OL = Math.min(OL, boxes[i].l); OR = Math.max(OR, boxes[i].r); OT = Math.max(OT, boxes[i].t); OB = Math.min(OB, boxes[i].b);
    }
    var ocx = (OL + OR) / 2, ocy = (OT + OB) / 2;
    var vx = [], hy = [];
    try {
        for (k = 0; k < doc.pathItems.length; k++) {
            var gp = doc.pathItems[k];
            if (!gp.guides) { continue; }
            var gb2 = gp.geometricBounds;
            if (Math.abs(gb2[2] - gb2[0]) < 0.5 && (gb2[1] - gb2[3]) > 10) { vx.push(gb2[0]); }
            else if (Math.abs(gb2[1] - gb2[3]) < 0.5 && (gb2[2] - gb2[0]) > 10) { hy.push(gb2[1]); }
        }
    } catch (eG) {}
    function nearest(list, want, okFn) {
        var best = null, bd = 1e18;
        for (var z = 0; z < list.length; z++) { if (!okFn(list[z])) { continue; } var dd = Math.abs(list[z] - want); if (dd < bd) { bd = dd; best = list[z]; } }
        return best;
    }
    var aL = nearest(vx, OL, function (v) { return v < ocx; }), aR = nearest(vx, OR, function (v) { return v > ocx; });
    var aT = nearest(hy, OT, function (v) { return v > ocy; }), aB = nearest(hy, OB, function (v) { return v < ocy; });
    var usedGuide = (aL !== null || aR !== null || aT !== null || aB !== null);
    if (abRect) {
        if (aL === null) { aL = abRect[0]; } if (aR === null) { aR = abRect[2]; }
        if (aT === null) { aT = abRect[1]; } if (aB === null) { aB = abRect[3]; }
    }
    var shX = 0, shY = 0, overW = 0, overH = 0;
    if (aL !== null && aR !== null) { shX = (aL + aR) / 2 - (BL + BR) / 2; overW = (BR - BL) - (aR - aL); }
    if (aT !== null && aB !== null) { shY = (aT + aB) / 2 - (BT + BB) / 2; overH = (BT - BB) - (aT - aB); }
    for (i = 0; i < plan.moves.length; i++) { plan.moves[i].dx += shX; plan.moves[i].dy += shY; }
    var after = countClose(boxes, plan.moves, G);
    var moves = [], maxMove = 0;
    for (i = 0; i < boxes.length; i++) {
        var mv = plan.moves[i];
        if (Math.abs(mv.dx) > 0.01 || Math.abs(mv.dy) > 0.01) {
            moves.push({ item: srcs[i], dx: mv.dx, dy: mv.dy });
            maxMove = Math.max(maxMove, Math.sqrt(mv.dx * mv.dx + mv.dy * mv.dy));
        }
    }
    var head = "그림 윤곽 기준 " + (mode === "grid" ? "표 정돈 / 이미지 " + units.length + "개 (" + plan.rows + "줄 x " + plan.cols + "열)" : mode === "rows" ? "줄 정돈 / 이미지 " + units.length + "개 (" + plan.rows + "줄)" : "자유 배치 정돈 / 이미지 " + units.length + "개")
        + (failed ? " / 윤곽을 못 읽어 사각형으로 계산한 이미지 " + failed + "개" : "")
        + (frames ? " / 틀(배경 상자)로 보고 제외 " + frames + "개" : "")
        + (texts ? " / 글자라서 제외 " + texts + "개" : "")
        + (offBoard ? " / 대지 밖이라 제외 " + offBoard + "개" : "")
        + (skipped ? " / 건너뜀 " + skipped + "개" : "");
    var report = [];
    if (mode === "grid") {
        report.push("열 사이 간격 " + (plan.gx / PT).toFixed(1) + "mm, 줄 사이 간격 " + (plan.gy / PT).toFixed(1) + "mm (모든 열·줄이 같은 간격)");
        report.push("열은 세로로, 줄은 가로로 반듯하게 맞추고 그림은 자기 칸 가운데에 놓습니다.");
    } else if (mode === "rows") {
        report.push("줄마다 그림 크기·개수가 달라 줄 단위로 정돈합니다. 줄 순서와 줄 안의 좌우 순서는 그대로입니다.");
        report.push("좌우 간격 " + (plan.gx / PT).toFixed(1) + "mm, 줄 사이 간격 " + (plan.gy / PT).toFixed(1) + "mm. 줄마다 가운데 정렬합니다.");
    } else {
        report.push("여러 줄에 걸친 그림이 있어 자유 배치로 정돈합니다. 지금의 좌우·위아래 순서는 그대로 둡니다.");
        report.push("이웃한 그림끼리 상하좌우 " + (plan.gx / PT).toFixed(1) + "mm 간격으로 붙이고, 왼쪽·위쪽 끝을 맞춥니다.");
    }
    report.push("묶음은 " + (usedGuide ? "가이드(안내선)" : "대지") + " 안쪽 가운데에 둡니다.");
    if (overW > 0.05 * PT || overH > 0.05 * PT) {
        report.push("※ 간격 " + mm + "mm로 붙여도 " + (usedGuide ? "가이드" : "대지") + "보다 " + (overW > 0.05 * PT ? "가로 " + (overW / PT).toFixed(1) + "mm " : "") + (overH > 0.05 * PT ? "세로 " + (overH / PT).toFixed(1) + "mm " : "") + "커서 벗어납니다. 간격을 줄이거나 스티커를 줄여 주세요.");
    }
    report.push("옮길 이미지: " + moves.length + "개" + (moves.length ? " (가장 많이 옮기는 거리 " + (maxMove / PT).toFixed(1) + "mm)" : ""));
    if (after) { report.push("※ 정돈 뒤에도 " + mm + "mm보다 가까운 쌍 " + after + "쌍 - 직접 확인해 주세요"); }
    return { head: head, report: report, moves: moves, movedCount: moves.length, unresolved: after, failed: failed };
}
// ---- 일러스트레이터에서 직접 실행할 때(파일 > 스크립트 > 기타 스크립트) ----
var GAP_TITLE = "멍푸의 스티커 간격 조정 스크립트";
function gapMain() {
    // 다른 프로그램이 일러스트 경고창을 꺼 두었으면 확인 창이 안 떠서 아무것도 안 하고 끝난다 -- 다시 켠다.
    try { app.userInteractionLevel = UserInteractionLevel.DISPLAYALERTS; } catch (eU) {}
    if (app.documents.length === 0) { alert("열려 있는 문서가 없습니다.", GAP_TITLE); return; }
    var doc = app.activeDocument;
    var sel = doc.selection;
    if (!sel || sel.length < 2) { alert("간격을 맞출 이미지를 2개 이상 선택한 뒤 다시 실행해 주세요.", GAP_TITLE); return; }
    var s = prompt("이미지 사이 간격(mm) - 상하좌우", "2", GAP_TITLE);
    if (s === null) { return; }
    var mm = parseFloat(s);
    if (isNaN(mm) || mm < 0) { alert("숫자를 다시 확인해 주세요.", GAP_TITLE); return; }

    var fill = false; // 간격은 항상 입력값 그대로(넓히지 않음)
    var items = [], i;
    for (i = 0; i < sel.length; i++) { items.push(sel[i]); }
    var R = outlineCompute(doc, items, mm, fill);
    if (R.err) { alert(R.err, GAP_TITLE); return; }
    var msg = R.head + "\n\n" + R.report.join("\n");
    if (R.movedCount === 0) { alert(msg + "\n\n옮길 이미지가 없어 아무것도 바꾸지 않았습니다.", GAP_TITLE); return; }
    if (!confirm(msg + "\n\n지금 열려 있는 파일(원본)에 바로 적용합니다. 사본은 만들지 않고, 저장도 하지 않습니다.\n마음에 안 들면 저장하지 말고 Ctrl+Z로 되돌리거나 파일을 닫으세요.\n진행할까요?", false, GAP_TITLE)) { return; }

    var failedMove = 0;
    for (i = 0; i < R.moves.length; i++) {
        try { R.moves[i].item.translate(R.moves[i].dx, R.moves[i].dy); } catch (eM) { failedMove++; }
    }
    app.redraw();
    alert("완료: " + (R.movedCount - failedMove) + "개를 옮겼습니다." + (failedMove ? "\n※ 잠겨 있어 못 옮긴 오브젝트 " + failedMove + "개" : "") + (R.unresolved ? "\n※ 아직 가까운 쌍 " + R.unresolved + "쌍 - 직접 확인해 주세요" : "") + "\n열려 있는 파일에 적용했습니다. 저장은 직접 해 주세요(Ctrl+S).", GAP_TITLE);
}
gapMain();
