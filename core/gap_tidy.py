"""스티커 간격 정돈(2026-12-08, 멍푸: "컷라인 스튜디에 파일 불러와서 간격 정돈하고 그 정돈한 파일 확인하고 바로
칼선 작업할 수 있게").

'멍푸의 스티커 간격 조정 스크립트'(일러스트레이터용 .jsx)와 같은 계산을 컷라인 스튜디오에서 부른다.
  - 일러스트레이터가 원본 .ai의 사본("_간격정돈.ai")을 열어, 색이 칠해진 도안 규격 칸(사각형)마다 스티커 그림
    (투명 여백을 뺀 실제 윤곽) 사이와 칸 테두리까지를 2mm 이상으로 벌린다. 손으로 맞춘 줄/칸은 유지한다.
  - 원본 파일은 열지도 바꾸지도 않는다(파일을 복사한 사본만 연다).
  - 칼선은 만들지 않는다. 칼선은 컷라인 스튜디오가 정돈한 사본을 불러와 만든다.
  - 사본 안 도안 규격 칸 위치(대지 왼쪽 위 기준 pt, 아래로 +)를 돌려줘, 컷라인 스튜디오가 칸마다 순서대로
    칼선을 만들 수 있게 한다(멍푸: "대지 한장에 6종의 각기 다른 씰스가 있으면 동시에 칼선을 생성하면 오류
    발생하니까. 개별로 순서대로 칼선 작업하게 해").

일러스트레이터 실행은 core.illustrator_bridge.run_jsx(윈도우 COM)를 그대로 쓴다.
계산부 자바스크립트(_GAP_LIB_JS)는 바탕화면용 .jsx와 같은 원본에서 만든다 -- 한쪽만 고치지 말 것.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from core.illustrator_bridge import _JSX_COMMON, _js_str, run_jsx

TIDY_SUFFIX = "_간격정돈"
DEFAULT_GAP_MM = 2.0

_GAP_LIB_JS = r"""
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
// 계산부(화면 대화상자 없음): 문서·스티커 목록·간격(mm) -> 칸별 이동 계획과 보고
// 돌려주는 값: { err: "..." } 또는
//   { head, report[], moves[{item,dx,dy}], movedCount, nofit, failed, outside, straddle, cells[{l,t,r,b,n}] }
// cells는 스티커가 들어 있는 도안 규격 칸(일러스트 좌표, y 위로 +). n = 그 칸의 스티커 수.
function gapCompute(doc, items, mm) {
    var PT = 72 / 25.4;
    var G = mm * PT;
    var i, k;

    // ---- 도안 규격 칸 찾기: 색이 칠해진 사각형 패스 (잠긴 레이어 포함) ----
    var cells = [];
    for (k = 0; k < doc.pathItems.length; k++) {
        var p = doc.pathItems[k];
        try {
            if (!p.filled || p.guides || p.clipping || !p.closed || p.hidden) { continue; }
            if (p.pathPoints.length !== 4) { continue; }
            var gb = p.geometricBounds;
            var w = gb[2] - gb[0], h = gb[1] - gb[3];
            if (w < 20 * PT || h < 20 * PT) { continue; }
            // 축에 맞춘 사각형인지 확인
            var rect = true;
            for (var pp = 0; pp < 4; pp++) {
                var an = p.pathPoints[pp].anchor;
                var onX = Math.abs(an[0] - gb[0]) < 0.5 || Math.abs(an[0] - gb[2]) < 0.5;
                var onY = Math.abs(an[1] - gb[1]) < 0.5 || Math.abs(an[1] - gb[3]) < 0.5;
                if (!onX || !onY) { rect = false; break; }
            }
            if (!rect) { continue; }
            cells.push({ l: gb[0], t: gb[1], r: gb[2], b: gb[3], area: w * h, path: p });
        } catch (e0) {}
    }
    if (cells.length === 0) { return { err: "색이 칠해진 도안 규격 칸(사각형)을 찾지 못했습니다." }; }

    // ---- 그림 윤곽 상자 ----
    var tmp = doc.layers.add(); tmp.name = "__gap_tmp";
    var failed = 0;
    function union(a, b) {
        if (!a) { return b; } if (!b) { return a; }
        return [Math.min(a[0], b[0]), Math.max(a[1], b[1]), Math.max(a[2], b[2]), Math.min(a[3], b[3])];
    }
    function traceBounds(img) {
        var dup = null, res = null;
        try {
            dup = img.duplicate(tmp, ElementPlacement.PLACEATEND);
            var pi = dup.trace();
            var o = pi.tracing.tracingOptions;
            o.tracingMode = TracingModeType.TRACINGMODEBLACKANDWHITE;
            o.threshold = 250; o.ignoreWhite = true; o.fills = true; o.strokes = false;
            app.redraw();
            var g = pi.tracing.expandTracing();
            if (g && g.pageItems && g.pageItems.length > 0) { res = g.geometricBounds; }
            try { g.remove(); } catch (e1) {}
        } catch (e) { res = null; }
        try { if (dup) { dup.remove(); } } catch (e2) {}
        return res;
    }
    function artBounds(item) {
        var t = item.typename;
        if (t === "RasterItem" || t === "PlacedItem") {
            var tb = traceBounds(item);
            if (tb) { return tb; }
            failed++; return item.visibleBounds;
        }
        if (t === "GroupItem" && !item.clipped) {
            var u = null;
            for (var q = 0; q < item.pageItems.length; q++) { u = union(u, artBounds(item.pageItems[q])); }
            return u || item.visibleBounds;
        }
        return item.visibleBounds;
    }

    // ---- 스티커를 칸에 나누기 (중심이 들어 있는 가장 작은 칸, 칸 밖은 제외) ----
    var groups = [], outside = 0, straddle = 0;
    for (k = 0; k < cells.length; k++) { groups.push({ cell: cells[k], items: [], boxes: [] }); }
    try {
        for (i = 0; i < items.length; i++) {
            var it = items[i];
            if (it.typename === "PathItem" && !it.filled && !it.stroked) { continue; }
            try { if (it.layer.name.indexOf("__") === 0) { continue; } } catch (e8) {}
            var vb0 = it.visibleBounds, cx = (vb0[0] + vb0[2]) / 2, cy = (vb0[1] + vb0[3]) / 2;
            var bi = -1, ba = 1e30;
            for (k = 0; k < cells.length; k++) {
                var C = cells[k];
                if (C.path === it) { continue; }
                if (cx > C.l && cx < C.r && cy < C.t && cy > C.b && C.area < ba) { ba = C.area; bi = k; }
            }
            if (bi < 0) { outside++; continue; }
            // 그림의 60% 미만만 이 칸 안에 있으면(칸 경계에 크게 걸침) 옮기지 않고 알림
            var C0 = cells[bi];
            var ix = Math.min(vb0[2], C0.r) - Math.max(vb0[0], C0.l), iy = Math.min(vb0[1], C0.t) - Math.max(vb0[3], C0.b);
            var area0 = (vb0[2] - vb0[0]) * (vb0[1] - vb0[3]);
            if (area0 > 0 && ix > 0 && iy > 0 && (ix * iy) / area0 < 0.6) { straddle++; continue; }
            // 칸 자체만큼 큰 오브젝트(배경)는 제외
            if ((vb0[2] - vb0[0]) > 0.9 * (cells[bi].r - cells[bi].l) && (vb0[1] - vb0[3]) > 0.9 * (cells[bi].t - cells[bi].b)) { outside++; continue; }
            var ab = artBounds(it);
            groups[bi].items.push(it);
            groups[bi].boxes.push({ l: ab[0], t: ab[1], r: ab[2], b: ab[3] });
        }
    } finally { try { tmp.remove(); } catch (e3) {} }

    // ---- 칸마다 계산 (위 줄부터, 같은 줄은 왼쪽부터) ----
    groups.sort(function (a, c) {
        if (Math.abs(a.cell.t - c.cell.t) > 1) { return c.cell.t - a.cell.t; }
        return a.cell.l - c.cell.l;
    });
    var report = [], allMoves = [], movedCount = 0, nofit = 0, cellNo = 0, usedCells = [];
    for (k = 0; k < groups.length; k++) {
        var gr = groups[k];
        if (gr.items.length === 0) { continue; }
        cellNo++;
        usedCells.push({ l: gr.cell.l, t: gr.cell.t, r: gr.cell.r, b: gr.cell.b, n: gr.items.length });
        var before = countClose(gr.boxes, null, G);
        var res = fitInCell(gr.boxes, G, gr.cell, G);
        var line = "칸" + cellNo + ": 스티커 " + gr.items.length + "개, 가까운 쌍 " + before + "쌍";
        if (res.mode === "nofit") {
            nofit++;
            line += " -> 칸에 안 들어감(가로 " + (res.overW / PT).toFixed(1) + "mm, 세로 " + (res.overH / PT).toFixed(1) + "mm 초과), 옮기지 않음";
            report.push(line); continue;
        }
        var mv = res.plan.moves, cnt = 0;
        for (i = 0; i < gr.items.length; i++) {
            if (Math.abs(mv[i].dx) > 0.01 || Math.abs(mv[i].dy) > 0.01) {
                cnt++; allMoves.push({ item: gr.items[i], dx: mv[i].dx, dy: mv[i].dy, box: gr.boxes[i] });
            }
        }
        movedCount += cnt;
        line += cnt ? (" -> " + cnt + "개 옮김" + (res.mode === "fit" ? " (칸 폭에 맞춰 줄/칸 사이를 고르게 나눔)" : "")) : " -> 그대로";
        report.push(line);
    }
    var head = "간격·여백 " + mm + "mm 기준" + (failed ? " / 윤곽을 못 읽은 이미지 " + failed + "개" : "") + (outside ? " / 칸 밖이라 제외 " + outside + "개" : "") + (straddle ? "\n※ 칸 경계에 크게 걸쳐 있어 옮기지 않은 오브젝트 " + straddle + "개 - 직접 확인해 주세요" : "");
    return { head: head, report: report, moves: allMoves, movedCount: movedCount, nofit: nofit,
             failed: failed, outside: outside, straddle: straddle, cells: usedCells };
}
"""

_JSX_TIDY = _JSX_COMMON + _GAP_LIB_JS + r"""
function collectItems(doc) {
    var out = [];
    try { doc.selection = null; app.executeMenuCommand("selectall"); } catch (e0) {}
    var sel = null;
    try { sel = doc.selection; } catch (e1) { sel = null; }
    if (sel && sel.length) { for (var i = 0; i < sel.length; i++) { out.push(sel[i]); } return out; }
    // 메뉴 명령이 안 되면: 보이고 잠기지 않은 레이어의 맨 위 오브젝트(Ctrl+A와 같은 범위)
    for (var l = 0; l < doc.layers.length; l++) {
        var L = doc.layers[l];
        if (!L.visible || L.locked || L.name.indexOf("__") === 0) { continue; }
        for (var j = 0; j < L.pageItems.length; j++) {
            var it = L.pageItems[j];
            try { if (it.locked || it.hidden) { continue; } } catch (e2) {}
            out.push(it);
        }
    }
    return out;
}
var UIL_BEFORE = app.userInteractionLevel;   // 끝나면 되돌린다(안 그러면 이후 일러스트 스크립트 대화상자가 안 뜸)
try {
    app.userInteractionLevel = UserInteractionLevel.DONTDISPLAYALERTS;
    var SRC = new File(%(src)s), OUT = new File(%(out)s), MM = %(mm)s;
    if (!SRC.exists) { throw new Error("원본 파일을 찾지 못했습니다"); }
    for (var d = app.documents.length - 1; d >= 0; d--) {   // 같은 사본이 열려 있으면 저장하지 않고 닫는다
        try { if (app.documents[d].fullName.fsName == OUT.fsName) app.documents[d].close(SaveOptions.DONOTSAVECHANGES); } catch (e3) {}
    }
    if (OUT.exists) { OUT.remove(); }
    if (!SRC.copy(OUT.fsName)) { throw new Error("사본을 만들지 못했습니다"); }
    var doc = app.open(OUT);
    var R = gapCompute(doc, collectItems(doc), MM);
    if (R.err) {
        doc.close(SaveOptions.DONOTSAVECHANGES);
        done("ERR " + R.err);
    } else {
        for (var m = 0; m < R.moves.length; m++) { R.moves[m].item.translate(R.moves[m].dx, R.moves[m].dy); }
        var ab = doc.artboards[0].artboardRect;
        var out = ["OK", "MOVED " + R.movedCount, "NOFIT " + R.nofit];
        out.push("HEAD " + R.head.replace(/\n/g, " / "));
        for (var c = 0; c < R.cells.length; c++) {
            var C = R.cells[c];
            out.push("CELL " + (C.l - ab[0]) + " " + (ab[1] - C.t) + " " + (C.r - ab[0]) + " " + (ab[1] - C.b) + " " + C.n);
        }
        for (var r = 0; r < R.report.length; r++) { out.push("LINE " + R.report[r]); }
        doc.save();
        doc.close(SaveOptions.DONOTSAVECHANGES);
        done(out.join("\n"));
    }
} catch (e) { done("ERR " + e + " (line " + e.line + ")"); }
finally { try { app.userInteractionLevel = UIL_BEFORE; } catch (eU) {} }
"""


@dataclass
class TidyResult:
    ok: bool
    out_path: str = ""
    moved: int = 0
    nofit: int = 0
    head: str = ""
    lines: List[str] = field(default_factory=list)
    # 스티커가 든 도안 규격 칸: (왼, 위, 오른, 아래) pt -- 대지 왼쪽 위 기준, 아래로 +. 위 줄부터, 왼쪽부터.
    cells_pt: List[Tuple[float, float, float, float]] = field(default_factory=list)
    cell_counts: List[int] = field(default_factory=list)
    error: str = ""
    no_app: bool = False


def default_out_path(src_ai: str) -> str:
    """원본 옆 "<이름>_간격정돈.ai". 이미 있으면 "_간격정돈_2.ai", "_간격정돈_3.ai"..."""
    folder = os.path.dirname(os.path.abspath(src_ai))
    base = os.path.splitext(os.path.basename(src_ai))[0]
    cand = os.path.join(folder, base + TIDY_SUFFIX + ".ai")
    n = 2
    while os.path.exists(cand):
        cand = os.path.join(folder, f"{base}{TIDY_SUFFIX}_{n}.ai")
        n += 1
    return cand


def build_jsx(src_ai: str, out_ai: str, mm: float = DEFAULT_GAP_MM) -> str:
    return (_JSX_TIDY.replace("%(src)s", _js_str(src_ai)).replace("%(out)s", _js_str(out_ai))
            .replace("%(mm)s", repr(float(mm))))


def parse_result(text: str, out_path: str = "") -> TidyResult:
    """run_jsx 결과 문자열 -> TidyResult."""
    text = (text or "").strip()
    if text.startswith("NOAPP"):
        return TidyResult(ok=False, out_path=out_path, error=text[5:].strip(), no_app=True)
    if not text.startswith("OK"):
        err = text[3:].strip() if text.startswith("ERR") else text
        return TidyResult(ok=False, out_path=out_path, error=err or "결과가 없습니다")
    res = TidyResult(ok=True, out_path=out_path)
    for line in text.splitlines()[1:]:
        key, _, rest = line.partition(" ")
        try:
            if key == "MOVED":
                res.moved = int(float(rest))
            elif key == "NOFIT":
                res.nofit = int(float(rest))
            elif key == "HEAD":
                res.head = rest
            elif key == "LINE":
                res.lines.append(rest)
            elif key == "CELL":
                v = [float(x) for x in rest.split()]
                if len(v) >= 4:
                    res.cells_pt.append((v[0], v[1], v[2], v[3]))
                    res.cell_counts.append(int(v[4]) if len(v) > 4 else 0)
        except ValueError:
            continue
    return res


def tidy_ai(src_ai: str, out_ai: Optional[str] = None, mm: float = DEFAULT_GAP_MM,
            timeout: float = 900.0) -> TidyResult:
    """일러스트레이터로 src_ai의 사본을 만들어 간격을 정돈한다. 원본은 바뀌지 않는다."""
    out_ai = out_ai or default_out_path(src_ai)
    res = parse_result(run_jsx(build_jsx(src_ai, out_ai, mm), timeout), out_ai)
    if res.ok and not os.path.isfile(out_ai):
        return TidyResult(ok=False, out_path=out_ai, error="정돈한 사본 파일이 만들어지지 않았습니다")
    return res


def cells_pt_to_px(cells_pt, placement: Optional[dict], image_size: Optional[Tuple[int, int]] = None,
                   dpi: float = 300.0) -> list:
    """도안 규격 칸(대지 pt) -> 작업 이미지 픽셀 상자 (x0, y0, x1, y1).

    placement는 core.ai_import.ai_raster_placement 결과(작업 이미지가 대지 어디에 어떤 배율로 놓였는지).
    없으면 대지 전체 = 이미지, 1px = 72/dpi pt로 본다. 이미지 밖으로 나간 부분은 잘라 내고, 이미지와 겹치지
    않는 칸은 뺀다."""
    pl = placement or {}
    x0 = float(pl.get("x0_pt", 0.0) or 0.0)
    y0 = float(pl.get("y0_pt", 0.0) or 0.0)
    k = float(pl.get("pt_per_px") or (72.0 / max(float(dpi), 1.0)))
    out = []
    for c in cells_pt or []:
        l, t, r, b = (float(v) for v in c[:4])
        px = [(l - x0) / k, (t - y0) / k, (r - x0) / k, (b - y0) / k]
        if image_size:
            w, h = image_size
            px = [min(max(px[0], 0.0), w), min(max(px[1], 0.0), h), min(max(px[2], 0.0), w), min(max(px[3], 0.0), h)]
        if px[2] - px[0] < 2 or px[3] - px[1] < 2:
            continue
        out.append(tuple(int(round(v)) for v in px))
    return out
