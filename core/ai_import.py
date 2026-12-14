"""
Load an .ai file (saved "PDF compatible", like a real Illustrator export) as
the GUI's primary "1. 도안 파일" input -- distinct from the other two .ai-
related modules in this project: core.guide (parses a guide file's own
structural rects, not artwork) and core.ai_cutline_reader/core.ai_layer_export
(read/write an EXISTING production file's own cutline layer, which requires
the file to already have one). This module is the newest and simplest of the
three -- given ANY .ai file the artist wants to start a FRESH cutline for
(2026-08-26: "주 입력 파일은 어도비 일러스트야"), it produces one plain raster
image file that the rest of this project's pipeline (GrabCut, drag-select,
sticker/domusong generation) can work with exactly like an already-opened
PNG/JPG -- no changes needed anywhere else in the pipeline.

Prefers extracting the file's own embedded print-resolution raster (same
technique already used and verified in core.ai_cutline_reader.load_real_cutlines
against this project's real production files, which always embed one
flattened print image) so the working image is the artist's own pixels at
their own resolution -- never a re-rendered copy that could lose quality.
Falls back to flattening the whole page at the requested DPI when the file
has no embedded raster at all (a purely vector illustration with no placed
bitmap), OR (2026-09-08(10차) 피드백: "자료집에 있는 일러스트 파일 전부
칼선 분석하고 문제에 반영해") when the page embeds MORE THAN ONE distinct
raster image.

That second case was found by actually running this on every .ai file in
멍푸님's "자료집"(교재) reference folder, not just her usual single-sheet
production files: several files there (masking-tape roll templates, a
multi-motif reference sheet) place SEVERAL DIFFERENT small motif images side by side
on one page (e.g. one real file: 4 distinct dessert-character motifs, each
placed 5 times along a tape strip -- 20 placements, 4 distinct images).
`page.get_images(full=True)` lists EVERY placement, so `images[0]` there
was just whichever ONE of the 4 motifs happened to be embedded first in the
PDF's internal object order -- extracting only that xref silently discarded
the other 3 motifs entirely and returned that one motif's own raw embedded
resolution (its full original source-art size, e.g. 3500x3500px) instead of
anything resembling the actual tiny tiled strip that's really printed. The
correct working image for a page like that is the fully composited page
itself (every motif, at its real placement/size) -- exactly what
`page.get_pixmap()` already produces -- not any single embedded asset.

A page where every placement shares the SAME single embedded xref (her
normal production files, and reference files that just repeat one design
many times) is unaffected by this change: "more than one DISTINCT image"
is judged by the number of unique xrefs among all placements, not the
number of placements, so a design repeated 12 times under one xref still
takes the fast, full-resolution extraction path exactly as before.
"""

from __future__ import annotations


def load_ai_as_raster(ai_path: str, out_path: str, dpi: float = 300.0, page_index: int = 0) -> str:
    """
    Reads `ai_path` (read-only) and writes a plain raster image to
    `out_path` (PNG), returning `out_path`. Never modifies `ai_path` itself.
    """
    import fitz  # PyMuPDF; .ai saved "PDF compatible" opens fine as PDF

    doc = fitz.open(ai_path)
    try:
        if page_index >= doc.page_count:
            raise ValueError(
                f"{ai_path}: 페이지 {page_index}가 없습니다 (전체 {doc.page_count}페이지)."
            )
        page = doc[page_index]

        images = page.get_images(full=True)
        distinct_xrefs = {entry[0] for entry in images}
        if images and len(distinct_xrefs) == 1:
            # 실제 인쇄용 래스터가 이미 심겨 있고(같은 그림이 여러 번
            # 배치됐더라도 전부 같은 xref) 딱 하나뿐이면(이 프로젝트가
            # 검증한 실제 완성 파일들은 전부 이런 구조) 그 원본 픽셀을
            # 그대로 추출 -- 다시 렌더링해서 해상도/화질을 잃지 않도록.
            xref = images[0][0]
            info = doc.extract_image(xref)
            with open(out_path, "wb") as f:
                f.write(info["image"])
            # 2026-12-12 멍푸("이거 지금 당장 고쳐"): 투명 배경 그림은 .ai 안에서 색 이미지와 투명도(SMask)가 따로
            # 들어 있다. PyMuPDF 버전에 따라 extract_image가 투명도를 합쳐 주기도(개발 PC) 안 합쳐 주기도(멍푸 PC)
            # 해서, 멍푸 PC에서는 투명했던 곳이 흰 배경으로 꽉 찬 그림이 되어 투명 배경 칼선(core.alpha_cut)이
            # 동작하지 않았다. 투명도가 따로 있으면 직접 합쳐 투명 배경 PNG로 저장한다.
            try:
                _attach_smask_alpha(doc, images[0], out_path)
            except Exception:  # noqa: BLE001 -- 실패하면 예전처럼 색 이미지만
                pass
            _remove_owner_map(out_path)
            return out_path

        # 아래 두 경우 모두 페이지 자체를 통째로 래스터화(알파 유지)한다:
        #   1. 심겨 있는 래스터가 아예 없는 순수 벡터 일러스트
        #   2. 서로 다른 이미지가 2개 이상 심겨 있는 경우(예: 마스킹테이프
        #      시트에 서로 다른 모티프 여러 개가 각각 여러 번 배치된 구성)
        #      -- 이땐 그중 하나만 골라 추출하면 나머지 모티프를 전부
        #      잃어버리므로, 모든 모티프가 실제 배치대로 합성된 페이지
        #      전체를 쓰는 것만이 올바르다.
        zoom = max(dpi, 1.0) / 72.0
        _hide_non_art_layers(doc)
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=True)
        pix.save(out_path)
        try:
            _write_owner_map(doc, page, out_path, zoom, (pix.height, pix.width))
        except Exception:  # noqa: BLE001 -- 지도가 없으면 예전처럼 거리로만 스티커를 나눈다
            _remove_owner_map(out_path)
        return out_path
    finally:
        doc.close()


# 2026-10-11(멍푸: "칼선 종류에 키스컷 포함해서 칼선이 왜 제대로 인식 안 되는지 파악해"): 페이지를 통째로
# 그리면 그림이 아닌 레이어(이미 그려 둔 칼선, 화이트, 참고·가이드 선, "제출시 삭제")까지 작업 이미지에
# 들어가, 자동 인식이 롤 전체를 가로지르는 가이드 선과 옛 칼선을 그림으로 봤다(실제 키스컷 롤 파일로 확인).
# 이름으로 이런 레이어를 알아보고 끈 채 그린다. 그림 레이어가 하나도 안 남으면 아무것도 끄지 않는다.
# 2026-10-27 전체 점검: 인쇄소 맞춤표(regmark)·바코드 레이어도 그림이 아니다(씰스티커 가이드 시트에서 시트 귀퉁이
# 맞춤표와 바코드에 칼선이 생겼다).
def _attach_smask_alpha(doc, img_entry, out_path: str) -> bool:
    """out_path(방금 꺼낸 색 이미지)에 알파가 없고 .ai 이미지에 SMask가 있으면 그 투명도를 붙여 RGBA PNG로
    다시 저장한다. 붙였으면 True."""
    import fitz
    import numpy as np
    from PIL import Image

    smask = img_entry[1] if len(img_entry) > 1 else 0
    if not smask:
        return False
    with Image.open(out_path) as im:
        if "A" in im.getbands():
            return False
        if im.mode == "CMYK":
            from PIL import ImageCms  # noqa: F401 -- 있으면 PIL이 알아서 쓴다
        rgb = im.convert("RGB")
    pm = fitz.Pixmap(doc, smask)
    if pm.n != 1:
        pm = fitz.Pixmap(fitz.csGRAY, pm)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w)
    alpha = Image.fromarray(a.copy(), "L")
    if alpha.size != rgb.size:
        alpha = alpha.resize(rgb.size, Image.BILINEAR)
    rgba = rgb.copy()
    rgba.putalpha(alpha)
    rgba.save(out_path, format="PNG")
    return True


OWNER_SUFFIX = ".owner.png"


def _remove_owner_map(out_path: str) -> None:
    import os

    try:
        os.remove(out_path + OWNER_SUFFIX)
    except OSError:
        pass


def _write_owner_map(doc, page, out_path: str, zoom: float, shape) -> bool:
    """2026-12-14 멍푸 '이게 무슨 칼선이야?': 페이지를 통째로 그린 작업 이미지의 각 픽셀이 *어느 배치 이미지*의
    그림인지 적은 지도(16비트 PNG, 0=이미지 아님, k=k번째 배치)를 out_path + '.owner.png'로 남긴다.
    core.alpha_cut이 서로 다른 이미지로 배치한 그림(눈사람과 진저브레드처럼 1~2mm 붙어 있어도)을 따로 자르는 데 쓴다."""
    import cv2
    import fitz
    import numpy as np

    h, w = int(shape[0]), int(shape[1])
    infos = page.get_image_info(xrefs=True)
    if len(infos) < 2 or len(infos) > 60000:
        _remove_owner_map(out_path)
        return False
    own = np.zeros((h, w), np.uint16)
    ox, oy = page.rect.x0, page.rect.y0
    cache = {}
    for k, r in enumerate(infos, start=1):
        xref = r.get("xref") or 0
        if xref <= 0:
            continue
        if xref not in cache:
            a = None
            try:
                pm = fitz.Pixmap(doc, xref)
                if pm.alpha:
                    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, pm.n)[:, :, -1].copy()
                else:
                    sm = doc.xref_get_key(xref, "SMask")
                    if sm[0] == "xref":
                        sp = fitz.Pixmap(doc, int(sm[1].split()[0]))
                        if sp.n != 1:
                            sp = fitz.Pixmap(fitz.csGRAY, sp)
                        a = np.frombuffer(sp.samples, np.uint8).reshape(sp.h, sp.w).copy()
                    else:
                        a = np.full((pm.h, pm.w), 255, np.uint8)
            except Exception:  # noqa: BLE001
                a = None
            cache[xref] = a
        a = cache[xref]
        if a is None:
            continue
        ih, iw = a.shape
        A, B, C, D, E, F = r["transform"]
        bx0, by0, bx1, by1 = r["bbox"]
        x0 = max(0, int((bx0 - ox) * zoom) - 2)
        y0 = max(0, int((by0 - oy) * zoom) - 2)
        x1 = min(w, int((bx1 - ox) * zoom) + 3)
        y1 = min(h, int((by1 - oy) * zoom) + 3)
        if x1 <= x0 or y1 <= y0:
            continue
        # 이미지가 놓인 상자 안에서만 그린다(대지 전체에 그리면 이미지 100개에 십몇 초)
        M = np.array([[A * zoom / iw, C * zoom / ih, (E - ox) * zoom - x0],
                      [B * zoom / iw, D * zoom / ih, (F - oy) * zoom - y0]], np.float32)
        warped = cv2.warpAffine(a, M, (x1 - x0, y1 - y0), flags=cv2.INTER_AREA, borderValue=0)
        sub = own[y0:y1, x0:x1]
        sub[warped > 127] = min(k, 65535)
    ok, buf = cv2.imencode(".png", own)
    if not ok:
        return False
    with open(out_path + OWNER_SUFFIX, "wb") as f:
        f.write(buf.tobytes())
    return True


_NON_ART_LAYER_WORDS = ("칼선", "刀线", "화이트", "白墨", "参考", "참고", "삭제", "가이드", "guide", "재단",
                        "cut", "white", "regmark", "바코드", "barcode")


def _is_non_art_layer(name: str) -> bool:
    n = (name or "").lower()
    return any(w in n for w in _NON_ART_LAYER_WORDS)


def _hide_non_art_layers(doc) -> list:
    """그림이 아닌 레이어를 끈다(이 열린 문서 안에서만, 파일은 그대로). 끈 레이어 이름 목록."""
    try:
        cfgs = doc.layer_ui_configs()
    except Exception:  # noqa: BLE001
        return []
    if not cfgs:
        return []
    hide = [c for c in cfgs if _is_non_art_layer(c.get("text", ""))]
    if not hide or len(hide) == len(cfgs):
        return []
    for c in cfgs:
        try:
            doc.set_layer_ui_config(c["number"], action=2 if c in hide else 0)
        except Exception:  # noqa: BLE001
            pass
    return [c.get("text", "") for c in hide]


def ai_raster_placement(ai_path: str, dpi: float = 300.0, page_index: int = 0) -> dict:
    """load_ai_as_raster가 만든 이미지의 픽셀이 AI 대지(페이지) 어디에, 어떤 크기로
    놓이는지(2026-09-29, 멍푸: "svg 파일 원본 이미지 크기에 맞게 적용되게 해줘").

    심긴 인쇄 이미지를 그대로 꺼낸 경우 그 이미지는 대지 전체가 아니라 대지 안의 한
    자리에 놓여 있다(예: 대지 1315x893pt 중 왼쪽 위 (74.6, 66.2)pt부터). 그래서 SVG를
    원본 대지와 겹치게 저장하려면 이 위치와 배율이 필요하다. 페이지를 통째로 렌더링한
    경우는 대지 전체 = 이미지이고 1px = 72/dpi pt.

    Returns dict: page_w_pt, page_h_pt, x0_pt, y0_pt(이미지 왼쪽 위, 대지 왼쪽 위 기준),
    pt_per_px, placements(같은 이미지가 대지에 놓인 횟수)."""
    import fitz

    doc = fitz.open(ai_path)
    try:
        page = doc[page_index]
        pr = page.rect
        out = {"page_w_pt": pr.width, "page_h_pt": pr.height, "x0_pt": 0.0, "y0_pt": 0.0,
               "pt_per_px": 72.0 / max(float(dpi), 1.0), "placements": 1}
        images = page.get_images(full=True)
        distinct_xrefs = {entry[0] for entry in images}
        if images and len(distinct_xrefs) == 1:
            xref = images[0][0]
            info = doc.extract_image(xref)
            rects = page.get_image_rects(xref)
            if rects and info.get("width"):
                r = rects[0]
                out.update({
                    "x0_pt": r.x0 - pr.x0, "y0_pt": r.y0 - pr.y0,
                    "pt_per_px": r.width / float(info["width"]), "placements": len(rects),
                })
                # 2026-10-05: 같은 이미지가 대지에 여러 번 놓인 경우(마스킹테이프 롤처럼 같은 그림을
                # 이어 붙인 구성) 놓인 자리마다 칼선·화이트를 넣을 수 있게 모든 자리를 기억한다. 크기가
                # 첫 자리와 같은(돌리거나 키우지 않은) 자리만 -- 다르면 그 자리는 넣지 않는다.
                same = [q for q in rects
                        if abs(q.width - r.width) <= 0.01 * r.width and abs(q.height - r.height) <= 0.01 * r.height]
                if len(same) > 1:
                    out["tiles"] = [(q.x0 - pr.x0, q.y0 - pr.y0) for q in same]
                    out["tiles_skipped"] = len(rects) - len(same)
        return out
    finally:
        doc.close()
