"""투명 배경(알파) 이미지 칼선 -- core.alpha_cut (2026-12-12 멍푸: "배경색이 투명이면 이미지 외곽 밖으로 칼선")."""
import numpy as np
import cv2
import pytest

from core.alpha_cut import alpha_mask, alpha_design_boxes, alpha_cutline
from core.element_jobs import auto_item

DPI = 300.0
MM = DPI / 25.4


def _sheet(tmp_path):
    """투명 배경(투명한 곳의 색은 검정) 위에: 붙어 있는 원 2개(한 스티커), 떨어진 사각형 1개,
    사각형 옆 작은 별 장식(사각형의 일부), 그리고 그 아래 2mm 떨어진 다른 사각형."""
    h, w = int(80 * MM), int(60 * MM)
    img = np.zeros((h, w, 4), np.uint8)
    def put(m, color):
        img[m > 0, :3] = color
        img[m > 0, 3] = 255
    m = np.zeros((h, w), np.uint8)
    cv2.circle(m, (int(12 * MM), int(12 * MM)), int(7 * MM), 255, -1)
    cv2.circle(m, (int(26.5 * MM), int(12 * MM)), int(7 * MM), 255, -1)  # 틈 0.5mm
    put(m, (240, 235, 220))  # 거의 흰색 그림
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (int(10 * MM), int(30 * MM)), (int(50 * MM), int(45 * MM)), 255, -1)
    put(m, (90, 120, 200))
    m = np.zeros((h, w), np.uint8)
    cv2.circle(m, (int(53 * MM), int(28 * MM)), int(1.2 * MM), 255, -1)  # 작은 장식, 사각형에서 2mm쯤
    put(m, (0, 200, 255))
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (int(10 * MM), int(47 * MM)), (int(50 * MM), int(60 * MM)), 255, -1)  # 위 사각형과 2mm 간격
    put(m, (60, 160, 90))
    p = tmp_path / "sheet.png"
    ok, buf = cv2.imencode(".png", img)
    p.write_bytes(buf.tobytes())
    return str(p)


def test_boxes_group_touching_parts_and_keep_separate_stickers(tmp_path):
    p = _sheet(tmp_path)
    assert alpha_mask(p) is not None
    boxes = alpha_design_boxes(p, dpi=DPI, margin_mm=1.2)
    assert len(boxes) == 3  # 원 2개(한 장) + 사각형(장식 포함) + 아래 사각형


@pytest.mark.parametrize("job", ["LINE_ART", "BORDERLESS", "AUTO_STYLE"])
def test_cut_is_outside_the_art_for_every_job(tmp_path, job):
    p = _sheet(tmp_path)
    mask = alpha_mask(p)
    for box in alpha_design_boxes(p, dpi=DPI, margin_mm=1.2):
        r = auto_item(p, job, box, [], None, DPI, 1.2, 4)
        cut = r.design
        assert len(cut.geoms) == 1
        x0, y0, x1, y1 = box
        ys, xs = np.nonzero(mask[y0:y1, x0:x1])
        pts = np.stack([xs + x0 + 0.5, ys + y0 + 0.5], 1)[:: 50]
        from shapely.geometry import Point
        inside = cut.buffer(1.0)  # 이웃과 붙은 쪽은 칼선이 그림 가장자리에 딱 붙을 수 있다(1px 허용)
        assert all(inside.contains(Point(float(a), float(b))) for a, b in pts)  # 그림은 모두 칼선 안쪽
        bx0, by0, bx1, by1 = cut.bounds
        if job == "BORDERLESS":
            # 2026-12-14: 무테는 흰 여백 없이 그림 윤곽 그대로
            assert abs(x0 - bx0) < 1.0 * MM  # 흩어진 조각 스티커는 키스컷 방식(0.7mm)
        else:
            # 유테/자동은 그림 상자에서 약 1.2mm 바깥
            assert abs((x0 - bx0) - 1.2 * MM) < 0.3 * MM  # 왼쪽(이웃 없음)은 1.2mm 바깥


def test_plain_rgb_image_is_not_touched(tmp_path):
    img = np.full((200, 200, 3), 255, np.uint8)
    cv2.circle(img, (100, 100), 50, (0, 0, 255), -1)
    p = tmp_path / "rgb.png"
    p.write_bytes(cv2.imencode(".png", img)[1].tobytes())
    # 2026-12-21: 흰 바탕 이미지는 바탕을 지워 투명 배경처럼 처리한다(그림 = 빨간 원)
    m = alpha_mask(str(p))
    assert m is not None and m[100, 100] and not m[5, 5]


def test_neighbor_cuts_stay_2mm_apart(tmp_path):
    """그림 사이가 4mm면 칼선을 1.2mm씩 다 내면 1.6mm로 붙는다 -> 가까운 쪽만 덜 내서 칼선끼리 2mm 이상."""
    h, w = int(40 * MM), int(60 * MM)
    img = np.zeros((h, w, 4), np.uint8)
    for x0 in (5, 29):  # 폭 20mm 사각형 두 개, 사이 4mm
        img[int(10 * MM):int(30 * MM), int(x0 * MM):int((x0 + 20) * MM)] = (200, 100, 50, 255)
    p = tmp_path / "two.png"
    p.write_bytes(cv2.imencode(".png", img)[1].tobytes())
    boxes = alpha_design_boxes(str(p), dpi=DPI, margin_mm=1.2)
    assert len(boxes) == 2
    cuts = [auto_item(str(p), "LINE_ART", b, [], None, DPI, 1.2, 4).design for b in boxes]
    assert cuts[0].distance(cuts[1]) >= 1.95 * MM
    # 먼 쪽(바깥)은 그대로 1.2mm
    assert abs((boxes[0][0] - cuts[0].bounds[0]) - 1.2 * MM) < 0.3 * MM


def test_faint_sheet_plate_is_background_and_header_text_is_skipped(tmp_path):
    """2026-12-14 '겨일페 씰스티커': 시트마다 알파 약 10%의 흰 바탕판, 판이 겹친 곳은 더 진함.
    바탕판은 그림이 아니고(시트 통째 칼선 X), 작은 씰은 큰 대지에서도 빠지지 않고, 검은 안내 글자는 칼선 없음."""
    h, w = int(130 * MM), int(200 * MM)
    img = np.zeros((h, w, 4), np.uint8)
    for x0 in (5, 98):  # 시트 2장, 겹친 띠 3mm
        a = img[int(5 * MM):int(125 * MM), int(x0 * MM):int((x0 + 95) * MM)]
        a[..., :3] = 255
        a[..., 3] = np.where(a[..., 3] > 0, 48, 25)
    def put(m, color):
        img[m > 0, :3] = color
        img[m > 0, 3] = 255
    m = np.zeros((h, w), np.uint8)
    cv2.circle(m, (int(40 * MM), int(60 * MM)), int(15 * MM), 255, -1)
    cv2.circle(m, (int(140 * MM), int(60 * MM)), int(15 * MM), 255, -1)
    put(m, (230, 120, 90))
    m = np.zeros((h, w), np.uint8)
    cv2.circle(m, (int(140 * MM), int(100 * MM)), int(3.5 * MM), 255, -1)  # 작은 씰(약 38mm²)
    put(m, (120, 120, 130))
    m = np.zeros((h, w), np.uint8)
    cv2.putText(m, "AGE 14+", (int(10 * MM), int(15 * MM)), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 255, 3)
    put(m, (40, 40, 40))  # 안내 글자
    p = tmp_path / "plates.png"
    ok, buf = cv2.imencode(".png", img)
    p.write_bytes(buf.tobytes())
    p = str(p)
    mask = alpha_mask(p)
    assert mask is not None
    assert not mask[int(110 * MM), int(20 * MM)]      # 바탕판
    assert not mask[int(110 * MM), int(99 * MM)]      # 바탕판이 겹친 띠
    boxes = alpha_design_boxes(p, dpi=DPI, margin_mm=1.2)
    assert len(boxes) == 3  # 큰 원 2개 + 작은 씰, 안내 글자 제외


def test_borderless_follows_outline_and_keeps_small_seal_rows_apart(tmp_path):
    """무테: 칼선 = 그림 윤곽(여백 없음). 큰 그림 옆에 1.5mm 간격으로 줄지은 작은 씰 4개는 각각 따로."""
    h, w = int(60 * MM), int(60 * MM)
    img = np.zeros((h, w, 4), np.uint8)
    img[int(10 * MM):int(40 * MM), int(5 * MM):int(30 * MM)] = (200, 60, 60, 255)
    for k in range(4):  # 큰 그림에서 2mm, 서로 1.5mm 간격의 작은 씰
        y = int((10 + k * 6.5) * MM)
        img[y:y + int(5 * MM), int(32 * MM):int(37 * MM)] = (150, 200, 230, 255)
    p = tmp_path / "row.png"
    p.write_bytes(cv2.imencode(".png", img)[1].tobytes())
    p = str(p)
    boxes = alpha_design_boxes(p, dpi=DPI, margin_mm=1.2)
    assert len(boxes) == 5
    big = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    cut = auto_item(p, "BORDERLESS", big, [], None, DPI, 1.2, 4).offsets["cut"]
    assert abs(cut.area - 25 * 30 * MM * MM) < 0.02 * cut.area
