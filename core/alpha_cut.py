"""투명 배경(알파 채널) 이미지 전용 칼선.

2026-12-12 멍푸: "이거 왜 이따위야" -- 일러스트(.ai)에서 꺼낸 그림이 투명 배경 PNG(알파 채널)일 때,
기존 계산은 이미지를 색만 읽어서(cv2 IMREAD_COLOR) 투명한 곳을 검은색으로 보고 있었다(투명한 곳의
원래 색이 검정). 그래서 검은 배경 위의 그림으로 착각해 도안을 조각조각 나누고(같은 스티커가 2~4개
박스로 갈라짐), 칼선이 그림 안쪽에 엉뚱하게 생기거나 이웃 조각과 겹쳤다. 미리보기는 알파를 써서
흰 배경으로 보여 겉으로는 티가 안 났다.

투명 배경 이미지는 알파 채널이 곧 정확한 그림 윤곽이다. 그래서 이 경우에는:
- 도안 찾기: 알파 > 기준값인 곳을 칼선 간격만큼 넓혀 서로 닿는 조각은 한 스티커로 묶는다
  (복숭아 2개, 귤+귤 조각, 진저브레드 2개처럼 붙어 있는 그림은 칼선도 하나).
- 칼선: 그 스티커의 알파 윤곽을 바깥으로 margin만큼 옮긴 바깥 테두리 하나(작업 종류와 상관없이 --
  멍푸: "배경색이 투명이면 이미지 외곽 밖으로 칼선을 만들어야해"). 안쪽 구멍은 자르지 않는다.
"""
from __future__ import annotations

import os
import threading

import cv2
import numpy as np
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

ALPHA_ON = 24            # 이 값보다 불투명하면 그림으로 본다(0~255)
MIN_TRANSPARENT = 0.10   # 완전히 투명한 픽셀이 이만큼은 있어야 "투명 배경 이미지"로 본다

_lock = threading.Lock()
_cache: dict = {}


def _sig(path):
    try:
        st = os.stat(path)
        return (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return None


PLATE_MAX_ALPHA = 100  # 이보다 옅은 판만 '시트 바탕판'으로 본다
PLATE_MIN_FRAC = 0.08   # 같은 옅은 알파가 이미지의 이만큼 이상을 덮으면 바탕판
PLATE_ALPHA_ON = 127    # 바탕판이 있으면 이보다 불투명한 곳만 그림


def _alpha_threshold(a):
    """그림으로 볼 알파 기준값.

    2026-12-14 멍푸 '겨일페 씰스티커': 시트마다 아주 옅은(알파 약 10%) 흰 바탕판이 깔려 있어서
    기준값 24를 넘는 바탕판이 그림으로 잡혔다 -> 시트 7장이 통째로 한 덩어리, 칼선이 시트 테두리에만
    생겼다. 같은 옅은 알파 값이 넓게 깔려 있으면 그건 그림이 아니라 바탕판이므로 그보다 위를 기준으로 쓴다.
    """
    hist = np.bincount(a.ravel(), minlength=256)
    faint = hist[1:PLATE_MAX_ALPHA]
    if faint.size == 0 or faint.max() == 0:
        return ALPHA_ON
    lvl = int(np.argmax(faint)) + 1
    band = hist[max(1, lvl - 3): lvl + 4].sum()
    if band >= PLATE_MIN_FRAC * a.size:
        # 바탕판이 겹친 곳은 알파가 2~3배(25 -> 48 -> 67)가 되므로 반투명 영역은 모두 바탕으로 본다
        return PLATE_ALPHA_ON
    return ALPHA_ON


def alpha_mask(path):
    """투명 배경 이미지면 그림 영역(bool 배열), 아니면 None."""
    sig = _sig(path)
    if sig is None:
        return None
    with _lock:
        if sig in _cache:
            return _cache[sig]
    mask = None
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED) if data.size else None
        if img is not None and img.ndim == 3 and img.shape[2] == 4:
            a = img[:, :, 3]
            if a.dtype != np.uint8:
                a = (a / 257).astype(np.uint8)
            thr = _alpha_threshold(a)
            if (a <= thr).mean() >= MIN_TRANSPARENT and (a > thr).any():
                mask = a > thr
    except Exception:  # noqa: BLE001
        mask = None
    with _lock:
        _cache.clear()
        _cache[sig] = mask
    return mask


def _labels(path, merge_px):
    """그림 조각들을 merge_px 거리 안이면 한 스티커로 묶은 라벨 배열과 개수."""
    mask = alpha_mask(path)
    if mask is None:
        return None, 0
    sig = (_sig(path), round(float(merge_px), 3))
    with _lock:
        hit = _cache.get(("lab",) + sig)
    if hit is not None:
        return hit
    m8 = mask.astype(np.uint8)
    r = max(1, int(round(merge_px)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    n, lab = cv2.connectedComponents(cv2.dilate(m8, k), connectivity=8)
    # 따로 떨어진 작은 장식(별·하트·글자 몇 개 등)은 가까이(FLOAT_MM 안) 있는 큰 그림의 일부로 본다
    areas = np.bincount(lab[mask].ravel(), minlength=n)
    r2 = max(r + 1, int(round(FLOAT_MM / 2.0 / 25.4 * merge_px / (MERGE_GAP_MM / 2.0 / 25.4))))
    k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r2 + 1, 2 * r2 + 1))
    n2, lab2 = cv2.connectedComponents(cv2.dilate(m8, k2), connectivity=8)
    px_per_mm = merge_px / (MERGE_GAP_MM / 2.0)
    small_abs = SMALL_MAX_MM2 * px_per_mm * px_per_mm
    remap = np.arange(n)
    for g in range(1, n2):
        ids = np.unique(lab[(lab2 == g) & mask])
        ids = ids[ids > 0]
        if ids.size < 2:
            continue
        top = areas[ids].max()
        bigs = [i for i in ids if not (areas[i] < SMALL_RATIO * top and areas[i] < small_abs)]
        smalls = [i for i in ids if i not in bigs]
        if not smalls or not bigs:
            continue
        # 작은 장식은 가장 가까운 큰 그림에 붙인다(가장 큰 그림이 아니라)
        pts = {}
        for b in bigs:
            ys, xs = np.nonzero((lab == b) & mask)
            step = max(1, len(xs) // 4000)
            pts[b] = np.stack([xs[::step], ys[::step]], 1).astype(np.float32)
        for i in smalls:
            ys, xs = np.nonzero((lab == i) & mask)
            c = np.array([xs.mean(), ys.mean()], np.float32)
            best = min(bigs, key=lambda b: float(((pts[b] - c) ** 2).sum(1).min()))
            if areas[i] < SMALL_RATIO * areas[best] and areas[i] < small_abs:
                remap[i] = best
    lab = remap[lab]
    with _lock:
        _cache[("lab",) + sig] = (lab, n)
    return lab, n


MIN_ITEM_MM2 = 4.0   # 이보다 작은 그림 조각은 칼선을 만들지 않는다(먼지, 점)
TEXT_MAX_MM2 = 40.0  # 이보다 작고 어두운 가는 글자는 시트 안내 문구로 본다
TEXT_DARK = 90       # 평균 밝기(0~255)가 이보다 어두우면 '검은 글자'


def _rgb(path):
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim != 3 or img.shape[2] < 3:
            return None
        if img.dtype != np.uint8:
            img = (img / 257).astype(np.uint8)
        return img[:, :, :3]
    except Exception:  # noqa: BLE001
        return None


FLOAT_MM = 4.0      # 작은 장식이 큰 그림에서 이만큼 안에 있으면 그 그림의 일부
SMALL_MAX_MM2 = 30.0  # 그리고 넓이가 이보다 작아야(약 5x6mm) 장식으로 본다 -- 작은 스티커 한 장을 큰 스티커에 붙이지 않게
SMALL_RATIO = 0.12  # 큰 그림 넓이의 이 비율보다 작으면 '작은 장식'
MIN_CUT_GAP_MM = 2.0  # 이웃 칼선과 최소 간격(실제 손 칼선 파일 기준, 앱의 칼선 정리 규칙과 같음)
MERGE_GAP_MM = 1.3  # 조각 사이가 이보다 좁으면 한 스티커(복숭아 2개, 진저브레드 2개처럼 붙여 그린 그림)


def merge_px_for(dpi, margin_mm):
    # 넓히는 반지름 = 틈의 절반. 간격 정돈으로 2mm 띄운 서로 다른 스티커는 합치지 않는다.
    return MERGE_GAP_MM / 2.0 / 25.4 * float(dpi)


def alpha_design_boxes(path, dpi=300.0, margin_mm=1.2, min_area_ratio=0.0004):
    """투명 배경 이미지의 스티커 박스 목록(위 줄부터, 같은 줄은 왼쪽부터). 투명 배경이 아니면 None."""
    mask = alpha_mask(path)
    if mask is None:
        return None
    lab, n = _labels(path, merge_px_for(dpi, margin_mm))
    h, w = mask.shape
    ppm = float(dpi) / 25.4
    # 2026-12-14: 시트 여러 장을 한 대지에 모은 파일은 이미지가 커서 비율 기준(0.04%)이 50mm²를 넘었다 ->
    # 작은 씰(쥐, 별, 장식 줄)이 통째로 빠졌다. 작은 쪽 기준(MIN_ITEM_MM2)을 함께 쓴다.
    min_area = min(min_area_ratio * w * h, MIN_ITEM_MM2 * ppm * ppm)
    rgb = None
    boxes = []
    for i in range(1, n):
        part = (lab == i) & mask
        ink = int(part.sum())
        if ink < min_area:
            continue
        ys, xs = np.nonzero(part)
        if ink < TEXT_MAX_MM2 * ppm * ppm:
            # 시트 머리글(제목, '사용연령 만 14세 이상' 같은 안내 문구)은 칼선 없이 인쇄만 하는 글자다:
            # 작고, 거의 검은색이고, 획이 가늘어 박스 대비 잉크가 적다.
            if rgb is None:
                rgb = _rgb(path)
            dens = ink / float((xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1))
            if rgb is not None and dens < 0.5 and float(rgb[part].mean()) < TEXT_DARK:
                continue
        boxes.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    if not boxes:
        return None
    # 읽는 순서: 줄(세로 겹침)로 묶고 줄 안에서 왼쪽부터
    boxes.sort(key=lambda b: (b[1] + b[3]) / 2)
    rows, cur = [], []
    for b in boxes:
        if cur and (b[1] + b[3]) / 2 > max(c[3] for c in cur):
            rows.append(cur)
            cur = []
        cur.append(b)
    if cur:
        rows.append(cur)
    out = []
    for r in rows:
        out.extend(sorted(r, key=lambda b: b[0]))
    return out


def _sticker_mask(path, sel, dpi, margin_mm):
    """선택 박스가 가리키는 스티커(묶인 조각 전체)의 그림 영역."""
    mask = alpha_mask(path)
    lab, n = _labels(path, merge_px_for(dpi, margin_mm))
    x0, y0, x1, y1 = [int(round(v)) for v in sel]
    h, w = mask.shape
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    sub = lab[y0:y1, x0:x1][mask[y0:y1, x0:x1]]
    if sub.size == 0:
        return None
    ids, cnt = np.unique(sub[sub > 0], return_counts=True)
    if ids.size == 0:
        return None
    keep = ids[cnt >= max(1, 0.5 * cnt.max())]   # 박스 안 그림의 대부분을 차지하는 스티커
    return np.isin(lab, keep) & mask


def _others_mask(path, own, dpi, margin_mm):
    """선택한 스티커가 아닌 다른 스티커들의 그림 영역."""
    return alpha_mask(path) & ~own


def _neighbor_allowed(own, others, d_px, gap_px):
    """칼선이 갈 수 있는 곳: 내 그림에서 d_px 안이면서, 이웃 그림까지의 거리가 (내 그림까지 거리 + gap_px)
    이상인 곳. 이웃도 같은 규칙으로 칼선을 내면 두 칼선 사이가 gap_px 이상 떨어진다(그림 사이 틈이
    gap_px보다 넓을 때). 반환: (bool 배열, 실제로 잘렸는지)."""
    if not others.any():
        return None, False
    ys, xs = np.nonzero(own)
    pad = int(2 * d_px + gap_px + 10)  # 이웃 그림이 칼선 자리에서 gap_px 안에 있는지까지 보려면 d_px 두 번
    h, w = own.shape
    y0, y1 = max(0, ys.min() - pad), min(h, ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + pad + 1)
    o = own[y0:y1, x0:x1]
    t = others[y0:y1, x0:x1]
    if not t.any():
        return None, False
    d_own = cv2.distanceTransform((~o).astype(np.uint8), cv2.DIST_L2, 5)
    d_oth = cv2.distanceTransform((~t).astype(np.uint8), cv2.DIST_L2, 5)
    near = d_own <= d_px + 1.5
    ok = near & ((d_own + gap_px <= d_oth) | o)
    if (near & ~ok).sum() == 0:
        return None, False
    full = np.zeros_like(own)
    full[y0:y1, x0:x1] = ok
    return full, True


def _outer_polys(m):
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    polys = []
    for c in cs:
        if len(c) < 3:
            continue
        p = Polygon(c[:, 0, :].astype(float) + 0.5)
        if not p.is_valid:
            p = p.buffer(0)
        if not p.is_empty and p.area > 4:
            polys.append(p)
    return polys


def alpha_cutline(path, style_name, dpi, sel, margin_mm):
    """투명 배경 이미지 칼선 CutlineResult. 투명 배경이 아니거나 찾지 못하면 None.
    style_name: "LINE_ART"(유테, 바깥으로) 또는 "BORDERLESS"(무테, 안쪽으로)."""
    from .cutline_core import CutlineResult, OffsetSpec
    from .image_style import MIN_STYLE_MARGIN_MM

    if alpha_mask(path) is None:
        return None
    margin_mm = max(float(margin_mm), MIN_STYLE_MARGIN_MM)
    m = _sticker_mask(path, sel, dpi, margin_mm)
    if m is None or not m.any():
        return None
    # 1px짜리 잔털·구멍 정리
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, k3).astype(bool)
    shape = unary_union(_outer_polys(m))
    if shape.is_empty:
        return None
    d = margin_mm / 25.4 * float(dpi)
    clipped = False
    if style_name != "BORDERLESS":
        allowed, clipped = _neighbor_allowed(m, _others_mask(path, m, dpi, margin_mm), d, MIN_CUT_GAP_MM / 25.4 * float(dpi))
    if style_name == "AUTO":
        # 무테+유테 자동: 네모난 판 스티커(배경이 꽉 찬 직사각형)는 무테(안쪽), 그 밖의 모양은 유테(바깥)
        try:
            rect = shape.minimum_rotated_rectangle
            style_name = "BORDERLESS" if rect.area > 0 and shape.area / rect.area >= 0.93 else "LINE_ART"
        except Exception:  # noqa: BLE001
            style_name = "LINE_ART"
    if style_name == "BORDERLESS":
        cut = shape.buffer(-d, join_style=1)
        note = "무테 칼선: 투명 배경 그림의 윤곽을 따라 그림 안쪽으로 줄였습니다."
    else:
        cut = shape.buffer(d, join_style=1)
        note = "투명 배경 그림이라 그림 외곽을 따라 바깥으로 칼선을 만들었습니다."
    # 이웃 스티커가 가까우면 그쪽으로는 칼선을 덜 내보낸다(칼선끼리 MIN_CUT_GAP_MM 이상 떨어지게)
    if style_name != "BORDERLESS" and clipped:
        region = unary_union(_outer_polys(allowed))
        if not region.is_empty:
            cut2 = cut.intersection(region.buffer(0))
            if not cut2.is_empty:
                # 잘린 모서리만 살짝 둥글게(안쪽으로 0.15mm 열고 다시 닫기)
                rr = 0.15 / 25.4 * float(dpi)
                cut = cut2.buffer(-rr, join_style=1).buffer(rr, join_style=1).union(shape)
                note += f" 이웃 스티커와 가까운 쪽은 칼선끼리 {MIN_CUT_GAP_MM:g}mm 이상 떨어지도록 덜 넓혔습니다."
    # 한 스티커가 떨어진 조각(장식 별, 글자 등)으로 되어 있어 칼선이 여러 개로 나뉘면, 조각 사이를
    # 메워(닫기) 칼선 하나로 잇는다 -- 한 장의 스티커는 칼선도 한 줄이어야 한다.
    if style_name != "BORDERLESS" and hasattr(cut, "geoms") and len(cut.geoms) > 1:
        px_mm = float(dpi) / 25.4
        for c_mm in (0.5, 1.0, 1.5, 2.0, 3.0):
            c = c_mm * px_mm
            joined = cut.buffer(c, join_style=1).buffer(-c, join_style=1)
            if not hasattr(joined, "geoms") or len(joined.geoms) == 1:
                cut = joined
                break
    # 바깥 테두리만(안쪽 구멍은 자르지 않음), 살짝 매끄럽게
    geoms = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
    polys = [Polygon(g.exterior).simplify(0.35, preserve_topology=True) for g in geoms if not g.is_empty and g.area > 4]
    if not polys:
        return None
    mp = MultiPolygon(polys)
    h, w = alpha_mask(path).shape
    return CutlineResult(
        dpi=dpi, width_px=w, height_px=h, design=mp, offsets={"cut": mp},
        offset_mm=OffsetSpec(safety_mm=margin_mm, cut_mm=margin_mm, bleed_mm=margin_mm),
        adjustments=[note],
    )
