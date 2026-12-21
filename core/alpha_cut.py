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


def _drop_vector_text(path, img, mask):
    """2026-12-14 멍푸 '제목은 왜 갑자기 인식해': 시트 머리글(제목·안내 문구)은 이미지가 아니라 일러스트의 글자(벡터)다.
    배치 이미지 지도가 있으면, 이미지가 아닌 곳의 어두운 글자는 그림에서 뺀다(옆 스티커와 붙어도 칼선에 안 들어가게)."""
    om = _owner_map(path, mask.shape)
    if om is None:
        return mask
    u = (om + 1).astype(np.uint16)
    k3 = np.ones((3, 3), np.uint8)
    for _ in range(4):  # 이미지 가장자리 반올림 차이(몇 px)는 이미지로 본다
        u = np.where(mask & (u == 0), cv2.dilate(u, k3), u)
    vec = mask & (u == 0)
    if not vec.any():
        return mask
    k = np.ones((7, 7), np.uint8)
    n, lab = cv2.connectedComponents(cv2.dilate(vec.astype(np.uint8), k), connectivity=8)
    lab = np.where(vec, lab, 0)
    # 메모리 절약(2026-12-14: 작업 프로세스 여러 개가 큰 배열을 만들다 "Unable to allocate 135 MiB"): 글자 픽셀만 본다
    lv = lab[vec]
    lum = img[vec][:, :3].mean(axis=1)
    sums = np.bincount(lv, weights=lum, minlength=n)
    cnt = np.bincount(lv, minlength=n)
    dark = np.zeros(n, bool)
    dark[1:] = (cnt[1:] > 0) & (sums[1:] / np.maximum(cnt[1:], 1) < TEXT_DARK)
    out = mask.copy()
    out[vec] = ~dark[lv]
    return out


_PHOTO: set = set()     # 바탕을 지워 만든(사진 스티커) 이미지
PHOTO_NOTE = "사진 스티커: 그림 바깥 0.2mm를 따라 칼선을 만들었습니다(사이는 투명)."
PHOTO_DECO_RATIO = 0.25  # 사진 스티커: 옆 그림 넓이의 이 비율보다 작은 조각은 그 그림의 장식
PHOTO_MARGIN_MM = 0.2  # 사진 스티커 유테 칼선: 그림 외곽에서 띄우는 거리(자동, 2026-12-21 멍푸 "여백 자동으로 들어가야지")
FLOOD_TOL = 4          # 바탕 지우기: 가장자리 바탕색에서 이만큼(0~255) 안의 색만 바탕
FLOOD_MIN_BG = 0.25    # 지운 바탕이 이미지의 이만큼은 돼야 '흰 바탕 위 그림'으로 본다


def _flood_background_mask(bgr):
    """가장자리가 고른 밝은 바탕(흰색·연회색)이면 네 모서리에서 바탕을 채워 지운 그림 영역, 아니면 None.
    바탕과 이어진 곳만 지우므로 그림 안의 흰 털·흰 테두리는 그대로 남는다(흰 테두리 바깥 그림자에서 멈춤)."""
    h, w = bgr.shape[:2]
    b = max(1, min(h, w) // 100)
    edge = np.concatenate([bgr[:b].reshape(-1, 3), bgr[-b:].reshape(-1, 3),
                           bgr[:, :b].reshape(-1, 3), bgr[:, -b:].reshape(-1, 3)]).astype(np.float32)
    if edge.mean() < 230 or edge.std(axis=0).mean() > 3.0:
        return None  # 밝고 고른 바탕이 아님(사진 배경, 색 바탕 등) -- 예전 방식 그대로
    m = np.zeros((h + 2, w + 2), np.uint8)
    flags = 4 | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY | (255 << 8)
    work = bgr.copy()
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if m[seed[1] + 1, seed[0] + 1] == 0:
            cv2.floodFill(work, m, seed, (0, 0, 0), (FLOOD_TOL,) * 3, (FLOOD_TOL,) * 3, flags)
    bg = m[1:-1, 1:-1] > 0
    if bg.mean() < FLOOD_MIN_BG:
        return None
    art = (~bg).astype(np.uint8)
    # 바탕 속 점·먼지는 그림이 아니다(그림 안 구멍은 그대로 그림)
    n, lab, st, _ = cv2.connectedComponentsWithStats(art, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= max(30, int(h * w * 0.00005))
    return keep[lab]


def alpha_mask(path):
    """투명 배경 이미지면 그림 영역(bool 배열), 아니면 None."""
    sig = _sig(path)
    if sig is None:
        return None
    with _lock:
        if sig in _cache:
            return _cache[sig]
    disk = _disk_get(path, "mask", sig)
    if disk is not None:
        mask = disk[0] if disk[1].get("ok") else None
        if disk[1].get("photo"):
            _PHOTO.add(sig)
        with _lock:
            _cache.clear()
            _cache[sig] = mask
        return mask
    mask = None
    try:
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED) if data.size else None
        if img is not None and img.ndim == 3 and (img.shape[2] == 3 or (img.shape[2] == 4 and img[:, :, 3].min() > 250)):
            # 2026-12-21 멍푸 제보(흰 개 사진 스티커): 투명도가 없는 흰 바탕 이미지는 흰 그림과 흰 바탕을 색으로 못 나눠
            # 칼선이 그림 안에서 터졌다. 포토샵 자동 선택처럼 가장자리 바탕만 지워 투명 배경으로 보고 알파 방식으로 처리한다.
            mask = _flood_background_mask(img[:, :, :3])
            if mask is not None:
                _PHOTO.add(sig)
        elif img is not None and img.ndim == 3 and img.shape[2] == 4:
            a = img[:, :, 3]
            if a.dtype != np.uint8:
                a = (a / 257).astype(np.uint8)
            thr = _alpha_threshold(a)
            if (a <= thr).mean() >= MIN_TRANSPARENT and (a > thr).any():
                mask = a > thr
                try:
                    mask = _drop_vector_text(path, img, mask)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        mask = None
    _disk_put(path, "mask", sig, mask if mask is not None else np.zeros((1, 1), bool), ok=mask is not None,
              photo=sig in _PHOTO)
    with _lock:
        _cache.clear()
        _cache[sig] = mask
    return mask


OWNER_SUFFIX = ".owner.png"   # core.ai_import가 남기는 '어느 픽셀이 어느 배치 이미지인지' 지도(16비트, 0=없음)


def _owner_map(path, shape):
    """일러스트에서 배치 이미지마다 번호를 매긴 지도(int32, -1=이미지 아님). 없거나 크기가 다르면 None."""
    try:
        data = np.fromfile(path + OWNER_SUFFIX, dtype=np.uint8)
        om = cv2.imdecode(data, cv2.IMREAD_UNCHANGED) if data.size else None
    except Exception:  # noqa: BLE001
        om = None
    if om is None or om.shape[:2] != tuple(shape):
        return None
    if om.ndim == 3:
        om = om[:, :, 0]
    return om.astype(np.int32) - 1


def _same_owner(owner_of, a, b):
    if owner_of is None:
        return True
    oa, ob = owner_of.get(int(a), -1), owner_of.get(int(b), -1)
    return oa < 0 or ob < 0 or oa == ob


def _split_by_owner(path, mask, lab, n):
    """2026-12-14 멍푸 '이게 무슨 칼선이야?': 눈사람과 진저브레드처럼 *다른 이미지*로 배치한 그림이 1.3mm 안에
    있다고 한 스티커로 묶였다. 일러스트에서 따로 배치한 이미지는 따로 자른다(그림이 실제로 닿거나 겹치면 하나)."""
    own = _owner_map(path, mask.shape)
    if own is None:
        return lab, n, None
    # 이미지 가장자리 몇 px(지도와 실제 그림의 반올림 차이)는 바로 옆 이미지 번호로 채운다 -- 비워 두면 '이미지 아님'
    # 조각끼리 한 덩어리가 되어 이웃 스티커 둘을 잇는 다리가 됐다
    u = (own + 1).astype(np.uint16)
    k3 = np.ones((3, 3), np.uint8)
    for _ in range(4):
        hole = mask & (u == 0)
        if not hole.any():
            break
        grown = cv2.dilate(u, k3)
        u = np.where(hole, grown, u)
    own = u.astype(np.int32) - 1
    # 메모리 절약: 그림 픽셀만 1차원으로 다룬다(예전엔 대지 전체 int64 배열 여러 개 -> 작업 프로세스에서 메모리 부족)
    base = int(own.max()) + 3
    key = lab[mask].astype(np.int64) * base + (own[mask] + 2)
    uniq, inv = np.unique(key, return_inverse=True)
    lab2 = np.zeros(mask.shape, np.int32)
    lab2[mask] = inv.astype(np.int32) + 1
    del key, inv
    n2 = len(uniq) + 1
    owner_of = {i + 1: int(kv % base) - 2 for i, kv in enumerate(uniq)}
    # 서로 다른 이미지라도 그림이 실제로 닿아 있으면(2px 안) 한 스티커
    parent = list(range(n2))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    k5 = np.ones((5, 5), np.uint8)
    from scipy import ndimage as _ndi

    for g, sl in enumerate(_ndi.find_objects(lab), start=1):
        if sl is None:
            continue
        sub = lab2[sl]
        ids = np.unique(sub[(lab[sl] == g) & mask[sl]])
        ids = ids[ids > 0]
        if ids.size < 2:
            continue
        for a in ids:
            if owner_of.get(int(a), -1) < 0:
                continue  # 이미지가 아닌 조각(글자 등)은 두 이미지를 잇는 다리가 되지 않는다
            grown = cv2.dilate((sub == a).astype(np.uint8), k5).astype(bool)
            for b in np.unique(sub[grown]):
                if b > 0 and b != a and owner_of.get(int(b), -1) >= 0:
                    parent[find(int(b))] = find(int(a))
    remap = np.array([find(i) for i in range(n2)], np.int32)
    lab2 = remap[lab2]
    owner_of = {int(remap[i]): v for i, v in owner_of.items()}
    return lab2, n2, owner_of


CACHE_VER = "2026-12-21b"  # 계산 규칙을 바꾸면 올린다 -- 예전 규칙으로 저장된 결과를 다시 쓰지 않게


def _cache_base(path):
    """나눠 쓰는 계산 결과 파일 위치. 사용자 그림 폴더가 아니라 임시 폴더(그림 경로별로 따로).
    2026-12-21: 예전엔 그림 옆에 저장해서, PNG를 바로 연 경우 사용자 폴더에 파일이 생기고 규칙을 고친 뒤에도
    예전 결과(스티커 두 장이 한 칼선)를 그대로 다시 썼다."""
    import hashlib
    import tempfile

    d = os.path.join(tempfile.gettempdir(), "CutLineStudio_cache")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, hashlib.sha1(os.path.abspath(path).encode("utf-8")).hexdigest()[:16])


def _disk_get(path, name, sig):
    """작업 프로세스끼리 같은 계산 결과를 파일로 나눠 쓴다(메모리 매핑 -- 프로세스마다 큰 배열을 따로 만들지 않음).
    2026-12-14: 작업 프로세스 여러 개가 각자 대지 전체 배열을 만들다 메모리가 부족해 첫 시트 칼선이 빠졌다."""
    import json

    try:
        base = _cache_base(path)
        with open(base + "." + name + ".json", "r", encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("sig") != [str(v) for v in sig] or meta.get("ver") != CACHE_VER:
            return None
        return np.load(base + "." + name + ".npy", mmap_mode="r"), meta
    except Exception:  # noqa: BLE001
        return None


def _disk_put(path, name, sig, arr, **extra):
    import json

    try:
        base = _cache_base(path)
        tmp = base + "." + name + "." + str(os.getpid()) + ".npy"
        np.save(tmp, arr)
        os.replace(tmp, base + "." + name + ".npy")
        with open(base + "." + name + ".json", "w", encoding="utf-8") as f:
            json.dump(dict(sig=[str(v) for v in sig], ver=CACHE_VER, **extra), f)
    except Exception:  # noqa: BLE001
        pass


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
    disk = _disk_get(path, "lab", sig)
    if disk is not None:
        res = (disk[0], int(disk[1]["n"]))
        with _lock:
            _cache[("lab",) + sig] = res
        return res
    m8 = mask.astype(np.uint8)
    r = max(1, int(round(merge_px)))
    photo = _sig(path) in _PHOTO
    if photo:
        # 2026-12-21 멍푸 "묶는 문제부터 해결": 흰 바탕 사진 스티커는 배경을 지우고 남은 덩어리 하나가 스티커 한 장이다.
        # 흰 테두리 스티커끼리 1.3mm보다 가까워 두 장이 한 칼선으로 묶였다 -- 가까워도 묶지 않는다(작은 장식만 붙임).
        r = 1
        # 흰 테두리 안쪽 그림이 가는 선으로 테두리와 떨어져 있어도 같은 스티커(테두리 안을 채워서 묶는다)
        cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        m8 = np.zeros_like(m8)
        cv2.drawContours(m8, cs, -1, 1, thickness=-1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    n, lab = cv2.connectedComponents(cv2.dilate(m8, k), connectivity=8)
    lab, n, owner_of = _split_by_owner(path, mask, lab, n)
    # 따로 떨어진 작은 장식(별·하트·글자 몇 개 등)은 가까이(FLOAT_MM 안) 있는 큰 그림의 일부로 본다
    areas = np.bincount(lab[mask].ravel(), minlength=n)
    r2 = max(r + 1, int(round(FLOAT_MM / 2.0 / 25.4 * merge_px / (MERGE_GAP_MM / 2.0 / 25.4))))
    k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r2 + 1, 2 * r2 + 1))
    n2, lab2 = cv2.connectedComponents(cv2.dilate(m8, k2), connectivity=8)
    px_per_mm = merge_px / (MERGE_GAP_MM / 2.0)
    small_abs = SMALL_MAX_MM2 * px_per_mm * px_per_mm
    remap = np.arange(n, dtype=np.int32)
    from scipy import ndimage as _ndi

    # 2026-12-14 속도(멍푸: "칼선 만드는데 왜 이렇게 오래 걸려"): 묶음·조각마다 그림 전체를 훑던 것을
    # 그 묶음이 있는 상자 안에서만 본다(시트 6장 파일 37초 -> 몇 초)
    sl2 = _ndi.find_objects(lab2)
    for g in range(1, n2):
        sg = sl2[g - 1] if g - 1 < len(sl2) else None
        if sg is None:
            continue
        ids = np.unique(lab[sg][(lab2[sg] == g) & mask[sg]])
        ids = ids[ids > 0]
        if ids.size < 2:
            continue
        top = areas[ids].max()
        # 사진 스티커: 옆 큰 그림의 PHOTO_DECO_RATIO보다 작은 조각(ZZZ, 반짝 표시)은 크기와 상관없이 그 그림의 장식
        _small_cap = float("inf") if photo else small_abs
        _ratio = PHOTO_DECO_RATIO if photo else SMALL_RATIO
        bigs = [i for i in ids if not (areas[i] < _ratio * top and areas[i] < _small_cap)]
        smalls = [i for i in ids if i not in bigs]
        if not smalls or not bigs:
            continue
        # 작은 장식은 가장 가까운 큰 그림에 붙인다(가장 큰 그림이 아니라)
        pts = {}
        y_off, x_off = sg[0].start, sg[1].start
        lab_g, mask_g = lab[sg], mask[sg]
        for b in list(bigs) + list(smalls):
            ys, xs = np.nonzero((lab_g == b) & mask_g)
            ys = ys + y_off
            xs = xs + x_off
            step = max(1, len(xs) // 4000)
            pts[b] = np.stack([xs[::step], ys[::step]], 1).astype(np.float32)

        def _dist(a, b):
            pa, pb = pts[a], pts[b]
            if len(pa) > len(pb):
                pa, pb = pb, pa
            step = max(1, len(pa) // 400)
            best_d = 1e18
            for q in pa[::step]:
                best_d = min(best_d, float(((pb - q) ** 2).sum(1).min()))
            return best_d ** 0.5

        item_abs = MIN_ITEM_MM2 * px_per_mm * px_per_mm
        # 2026-12-14 마법사 시트 '별똥별' 씰: 점·점선·작은 별 여러 조각이 모여 한 장인데, 조각마다 가까운
        # 달/빗자루에 나눠 붙어 칼선이 엉망이었다. 작은 조각끼리 촘촘히 모인 무리(3조각 이상, 아주 작은
        # 조각 포함)가 큰 그림의 영역 밖에 있으면 그 무리를 따로 한 장으로 본다.
        boxes_big = {}
        for b in bigs:
            pb = pts[b]
            boxes_big[b] = (pb[:, 0].min(), pb[:, 1].min(), pb[:, 0].max(), pb[:, 1].max())
        link = CLUSTER_LINK_MM * px_per_mm
        cl = {i: i for i in smalls}

        def _root(a):
            while cl[a] != a:
                a = cl[a]
            return a

        for ai, a in enumerate(smalls):
            for b in smalls[ai + 1:]:
                if _same_owner(owner_of, a, b) and _dist(a, b) <= link:
                    cl[_root(b)] = _root(a)
        clusters = {}
        for i in smalls:
            clusters.setdefault(_root(i), []).append(i)
        taken = set()
        for root, members in clusters.items():
            if photo or len(members) < 3 or not any(areas[i] < item_abs for i in members):
                continue
            if sum(int(areas[i]) for i in members) < item_abs:
                continue
            allp = np.concatenate([pts[i] for i in members])
            cb = (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())
            if any(cb[0] < bb[2] and bb[0] < cb[2] and cb[1] < bb[3] and bb[1] < cb[3]
                   for b, bb in boxes_big.items() if _same_owner(owner_of, root, b)):
                continue
            for i in members:
                remap[i] = root
                taken.add(i)
        for i in smalls:
            if i in taken:
                continue
            mine = [b for b in bigs if _same_owner(owner_of, i, b)]
            if not mine:
                continue  # 다른 그림(이미지)의 일부가 아니다
            best = min(mine, key=lambda b: _dist(i, b))
            # 2026-12-14 크리스마스 시트: 세로로 줄지은 작은 눈송이 씰들이 옆 큰 스티커에 붙어 칼선이 하나로
            # 뭉쳤다. 큰 그림보다 *비슷한 크기의 다른 작은 그림*이 더 가까우면 장식이 아니라 작은 씰 여러 장이다.
            if areas[i] >= item_abs and not photo:  # 사진 스티커의 작은 장식(ZZZ, 반짝 표시)은 늘 옆 스티커에 붙인다
                d_big = _dist(i, best)
                twins = [j for j in smalls if j != i and areas[j] >= item_abs and _same_owner(owner_of, i, j)
                         and 0.33 <= areas[j] / float(areas[i]) <= 3.0]
                if twins and min(_dist(i, j) for j in twins) < d_big:
                    continue
            if areas[i] < _ratio * areas[best] and areas[i] < _small_cap:
                remap[i] = best
    lab = remap[lab]
    _disk_put(path, "lab", sig, lab, n=int(n))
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
    from scipy import ndimage as _ndi

    lab_m = np.where(mask, lab, 0)
    for i, sl in enumerate(_ndi.find_objects(lab_m), start=1):
        if sl is None:
            continue
        part_s = lab_m[sl] == i
        ink = int(part_s.sum())
        if ink < min_area:
            continue
        ys, xs = np.nonzero(part_s)
        ys = ys + sl[0].start
        xs = xs + sl[1].start
        if ink < TEXT_MAX_MM2 * ppm * ppm:
            # 시트 머리글(제목, '사용연령 만 14세 이상' 같은 안내 문구)은 칼선 없이 인쇄만 하는 글자다:
            # 작고, 거의 검은색이고, 획이 가늘어 박스 대비 잉크가 적다.
            if rgb is None:
                rgb = _rgb(path)
            dens = ink / float((xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1))
            if rgb is not None and dens < 0.5 and float(rgb[sl][part_s].mean()) < TEXT_DARK:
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


CLUSTER_LINK_MM = 3.0  # 작은 조각끼리 이만큼 안이면 같은 무리
BRIDGE_MIN_MM = 3.0  # 무테(키스컷 방식): 오목한 곳·조각 사이를 둥글게 메우는 최소 반지름 -- 클수록 더 둥글다
RECT_FILL = 0.93     # 무테: 그림이 감싸는 직사각형을 이만큼 이상 채우면 네모 칼선(모서리 직각)
KISS_GAP_MM = 1.0    # 무테(키스컷 방식): 옆 스티커 칼선과 최소 간격
KISS_MM = 0.7        # 무테(키스컷 방식): 그림에서 띄우는 거리 -- 볼록한 끝의 둥근 반지름도 이 값
SMOOTH_MM = 0.8      # 무테: 한 조각 그림은 이보다 좁은 틈·톱니만 메운다
EXACT_NOTE = "무테 칼선: 투명 배경 그림의 윤곽을 그대로 따라 만들었습니다(흰 여백 없음)."


def _bridge_pieces(shape, dpi):
    """무테 칼선 모양: 그림 윤곽을 부드럽게 감싼다(닫기 = 넓혔다가 같은 만큼 다시 줄이기 -- 그림 안쪽으로는 절대 안 들어감).

    2026-12-14 멍푸 '이게 무슨 칼선이야?': 윤곽을 1px 단위로 그대로 따라가니 별 줄·글자 밑·반짝이 사이가
    톱니·물결처럼 찌그러졌다. 한 조각 그림은 SMOOTH_MM(0.8mm)보다 좁은 틈만 메워 매끈하게, 떨어진 조각(별, 글자)이
    있는 스티커는 조각들이 하나로 이어지는 반지름(최소 BRIDGE_MIN_MM)으로 감싼다."""
    px_mm = float(dpi) / 25.4
    parts = [g for g in getattr(shape, "geoms", [shape]) if not g.is_empty]
    if len(parts) < 2:
        r = SMOOTH_MM * px_mm
        return shape.buffer(r, join_style=1).buffer(-r, join_style=1)
    # 2026-12-14 멍푸 "이런건 그냥 키스컷 기준으로 칼선을 만들자 둥글게 하되 가깝게": 흩어진 조각이 있는 스티커는
    # 그림에서 KISS_MM만큼 고르게 띄운 둥근 칼선(키스컷 방식)으로 감싸고, 조각 사이만 부드럽게 잇는다.
    shape = shape.buffer(KISS_MM * px_mm, join_style=1)
    for c_mm in (BRIDGE_MIN_MM, 4.0, 6.0, 8.0, 12.0):
        c = c_mm * px_mm
        joined = shape.buffer(c, join_style=1).buffer(-c, join_style=1)
        if not hasattr(joined, "geoms") or len(joined.geoms) == 1:
            return joined
    return joined


SHARP_MM = 0.5       # 이 반지름의 원이 못 들어가는 뾰족한 곳(별 끝, 모서리)은
TIP_OUT_MM = 0.2     # 그림 밖으로 이만큼 둥글게 돌린다


def _round_sharp(cut, dpi):
    """2026-12-14 멍푸: "칼선은 최대한 둥글게 해야 안 찢어져... 뾰족해지면 0.2mm 그림 밖에 칼선을 둥글게".
    뾰족한 끝·모서리만 그림 밖 TIP_OUT_MM로 둥글게 감싸고, 나머지는 그림 윤곽 그대로."""
    px = float(dpi) / 25.4
    r = SHARP_MM * px
    opened = cut.buffer(-r, join_style=1).buffer(r, join_style=1)
    sharp = cut.difference(opened.buffer(0.5))
    if sharp.is_empty:
        return cut
    out = unary_union([cut, sharp.buffer(TIP_OUT_MM * px, join_style=1)])
    c = 0.3 * px  # 붙인 자리의 오목한 꺾임도 둥글게
    return out.buffer(c, join_style=1).buffer(-c, join_style=1)


def _exact_outline_result(shape, path, dpi, margin_mm, own=None):
    from .cutline_core import CutlineResult, OffsetSpec

    # 2026-12-15 멍푸 "직사각 형태는 네모로 칼선 만들어야지 끝부분을 둥글게 하면 안돼": 네모난 카드형 스티커는
    # 그림을 감싸는 가장 작은 (기울어진) 직사각형 그대로 -- 모서리를 둥글리지 않는다.
    try:
        rect = unary_union(list(getattr(shape, "geoms", [shape]))).minimum_rotated_rectangle
        if rect.area > 0 and shape.area / rect.area >= RECT_FILL:
            mp = MultiPolygon([Polygon(rect.exterior)])
            h, w = alpha_mask(path).shape
            return CutlineResult(
                dpi=dpi, width_px=w, height_px=h, design=mp, offsets={"cut": mp},
                offset_mm=OffsetSpec(safety_mm=0.0, cut_mm=0.0, bleed_mm=0.0),
                adjustments=[EXACT_NOTE],
            )
    except Exception:  # noqa: BLE001
        pass
    cut = _round_sharp(_bridge_pieces(shape, dpi), dpi)
    # 키스컷 방식으로 띄운 칼선이 옆 스티커 쪽으로 너무 다가가지 않게(칼선끼리 KISS_GAP_MM 이상)
    if own is not None and hasattr(shape, "geoms") and len(shape.geoms) > 1:
        try:
            px = float(dpi) / 25.4
            allowed, clipped = _neighbor_allowed(own, _others_mask(path, own, dpi, margin_mm),
                                                 (KISS_MM + SMOOTH_MM + 1.0) * px, KISS_GAP_MM * px)
            if clipped:
                region = unary_union(_outer_polys(allowed))
                if not region.is_empty:
                    c2 = cut.intersection(region.buffer(0))
                    if not c2.is_empty:
                        cut = unary_union([c2, shape]).buffer(0.2 * px, join_style=1).buffer(-0.2 * px, join_style=1)
        except Exception:  # noqa: BLE001
            pass
    geoms = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
    polys = [Polygon(g.exterior).simplify(0.5, preserve_topology=True) for g in geoms if not g.is_empty and g.area > 4]
    if not polys:
        return None
    mp = MultiPolygon(polys)
    h, w = alpha_mask(path).shape
    return CutlineResult(
        dpi=dpi, width_px=w, height_px=h, design=mp, offsets={"cut": mp},
        offset_mm=OffsetSpec(safety_mm=0.0, cut_mm=0.0, bleed_mm=0.0),
        adjustments=[EXACT_NOTE],
    )


def is_exact_outline(result):
    """투명 배경 무테(그림 윤곽 그대로) 칼선인지 -- 앱의 칼선 정리에서 깎거나 끊지 않게."""
    try:
        adj = result.adjustments or []
        return EXACT_NOTE in adj or PHOTO_NOTE in adj  # 사진 스티커 칼선도 앱 정리에서 깎지 않는다(효과음이 다시 잘림)
    except Exception:  # noqa: BLE001
        return False


def alpha_cutline(path, style_name, dpi, sel, margin_mm):
    """투명 배경 이미지 칼선 CutlineResult. 투명 배경이 아니거나 찾지 못하면 None.
    style_name: "LINE_ART"(유테, 바깥으로) 또는 "BORDERLESS"(무테, 안쪽으로)."""
    from .cutline_core import CutlineResult, OffsetSpec
    from .image_style import MIN_STYLE_MARGIN_MM

    if alpha_mask(path) is None:
        return None
    margin_mm = max(float(margin_mm), MIN_STYLE_MARGIN_MM)
    if _sig(path) in _PHOTO:
        margin_mm = PHOTO_MARGIN_MM  # 흰 바탕 사진 스티커: 그림 바깥 0.2mm(사이는 투명)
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
    if _sig(path) in _PHOTO and style_name != "BORDERLESS":
        # 2026-12-21 멍푸 "유테로 하면 효과음이 칼선 밖으로 나와": 사진 스티커는 그림(효과음·ZZZ 포함) 바깥 0.2mm를
        # 고르게 띄우고, 떨어진 조각 사이는 둥글게 이어 칼선 하나로 감싼다.
        px = float(dpi) / 25.4
        cut = shape.buffer(d, join_style=1)
        for c_mm in (1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0):
            c = c_mm * px
            joined = cut.buffer(c, join_style=1).buffer(-c, join_style=1)
            if not hasattr(joined, "geoms") or len(joined.geoms) == 1:
                cut = joined
                break
        geoms = list(cut.geoms) if hasattr(cut, "geoms") else [cut]
        polys = [Polygon(g.exterior).simplify(0.35, preserve_topology=True) for g in geoms if not g.is_empty and g.area > 4]
        if polys:
            mp = MultiPolygon(polys)
            h, w = alpha_mask(path).shape
            return CutlineResult(
                dpi=dpi, width_px=w, height_px=h, design=mp, offsets={"cut": mp},
                offset_mm=OffsetSpec(safety_mm=margin_mm, cut_mm=margin_mm, bleed_mm=margin_mm),
                adjustments=[PHOTO_NOTE],
            )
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
        # 2026-12-14 멍푸: "무테 칼선인데 왜 외곽으로 칼선을 만들고 칼선이 뭉개지고 찌그러져?"
        # 무테 = 흰 여백 없이 그림 윤곽 그대로. 한 스티커의 떨어진 조각(별, 글자)은 조각 사이만 메워 잇는다.
        return _exact_outline_result(shape, path, dpi, margin_mm, own=m)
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
