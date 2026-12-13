"""스티커 간격 정돈 -> 확인 -> 칸마다 순서대로 칼선(CutLineApp에 섞어 쓰는 mixin, 2026-12-08).

멍푸: "컷라인 스튜디에 파일 불러와서 간격 정돈하고 그 정돈한 파일 확인하고 바로 칼선 작업할 수 있게. 그리고
대지 한장에 6종의 각기 다른 씰스가 있으면 동시에 칼선을 생성하면 오류 발생하니까. 개별로 순서대로 칼선 작업하게 해"
(정한 것: 일러스트 연동 / 스튜디오 미리보기로 확인 / 자동으로 이어서 / 오류 난 칸은 건너뛰고 계속).

흐름
  1. '도안 파일' 카드의 [스티커 간격 정돈 (2mm) 후 칼선]: 지금 연 .ai를 일러스트레이터가 사본("_간격정돈.ai")으로
     만들어 도안 규격 칸마다 스티커 그림 사이·칸 테두리까지를 2mm 이상으로 벌린다(core.gap_tidy). 원본은 그대로.
  2. 정돈 전/후 그림과 칸별 보고를 한 창에 보여 준다. [이대로 칼선 만들기]를 누르면 사본을 불러온다.
  3. 사본을 불러오면 도안 규격 칸을 작업 칸으로 넣고(파일에 재단 격자가 있으면 그 격자) 자동 인식을 바로 시작한다.
     칸이 여러 개면 한 칸씩 순서대로(위 줄부터, 왼쪽부터) 만들고, 오류가 난 칸은 건너뛴 뒤 마지막에 알려 준다.
     배경 요소 묻기·칼선 정리·미리보기·결과 창은 모든 칸이 끝난 뒤 한 번만 한다.
"""
from __future__ import annotations

import os
import tempfile
import threading
import traceback

import customtkinter as ctk

# gui.app과 같은 색(그쪽 모듈을 다시 불러오지 않으려고 값만 같게 둔다)
BG_APP = "#F3F5F4"
BG_CARD = "#FFFFFF"
BORDER = "#DFE8E5"
ACCENT = "#1E8770"

PREVIEW_W = 420
PREVIEW_H = 320


class GapTidyMixin:
    def _gap_init_state(self):
        self._tidy_pending = None      # 정돈 사본을 불러오는 중이면 그 정돈 결과(core.gap_tidy.TidyResult)
        self._seq_cells_mode = False   # True면 자동 인식을 칸마다 순서대로
        self._gap_running = False

    # ---- 1. 정돈 -----------------------------------------------------------------------------
    def _on_gap_tidy(self):
        src = getattr(self, "_ai_source_path", None)
        if not src or not os.path.isfile(src):
            self._show_note_dialog(
                "먼저 일러스트 파일을 여세요",
                ["'도안 파일'의 '찾아보기'로 .ai 파일을 연 뒤 다시 눌러 주세요.",
                 "원본은 바뀌지 않고, 정돈한 사본(_간격정돈.ai)이 원본 옆에 저장됩니다."],
                kind="error",
            )
            return
        if self._gap_running:
            return
        self._gap_running = True
        self._gap_btn_state("disabled")
        self.status.set("일러스트레이터에서 스티커 간격을 정돈하는 중... 그림이 많으면 몇 분 걸립니다.")
        threading.Thread(target=self._run_gap_tidy, args=(src,), daemon=True).start()

    def _gap_btn_state(self, state):
        try:
            self.gap_tidy_btn.configure(state=state)
        except Exception:  # noqa: BLE001
            pass

    def _run_gap_tidy(self, src):
        try:
            from core import gap_tidy
            from core.ai_import import load_ai_as_raster

            res = gap_tidy.tidy_ai(src)
            if not res.ok:
                self.after(0, self._on_gap_tidy_failed, res)
                return
            work = tempfile.mkdtemp(prefix="cutline_gap_")
            before_png = after_png = None
            try:
                before_png = load_ai_as_raster(src, os.path.join(work, "before.png"), dpi=60.0)
                after_png = load_ai_as_raster(res.out_path, os.path.join(work, "after.png"), dpi=60.0)
            except Exception:  # noqa: BLE001 -- 그림을 못 그려도 보고와 버튼은 보여 준다
                traceback.print_exc()
            self.after(0, self._show_gap_tidy_dialog, src, res, before_png, after_png)
        except Exception as e:  # noqa: BLE001
            try:
                self._report_exception_to_server("스티커 간격 정돈 중")
            except Exception:  # noqa: BLE001
                pass
            from core.gap_tidy import TidyResult

            self.after(0, self._on_gap_tidy_failed, TidyResult(ok=False, error=str(e)))

    def _on_gap_tidy_failed(self, res):
        self._gap_running = False
        self._gap_btn_state("normal")
        if res.no_app:
            lines = ["일러스트레이터를 찾지 못했습니다. 일러스트레이터가 설치된 PC에서 다시 시도해 주세요.",
                     "원본 파일은 바뀌지 않았습니다."]
        else:
            lines = [f"정돈하지 못했습니다: {self._friendly_error_text(res.error)}",
                     "원본 파일은 바뀌지 않았습니다."]
        self.status.set("스티커 간격 정돈 실패. 원본은 그대로입니다.")
        self._show_note_dialog("스티커 간격을 정돈하지 못했습니다", lines, kind="error")

    # ---- 2. 확인 -----------------------------------------------------------------------------
    def _gap_ctk_image(self, png):
        if not png or not os.path.isfile(png):
            return None
        try:
            from PIL import Image as _Img

            with _Img.open(png) as im:
                im = im.convert("RGBA")
                bg = _Img.new("RGBA", im.size, (255, 255, 255, 255))
                bg.alpha_composite(im)
                im = bg.convert("RGB")
                im.thumbnail((PREVIEW_W, PREVIEW_H))
                return ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return None

    def _show_gap_tidy_dialog(self, src, res, before_png, after_png):
        self._gap_running = False
        self._gap_btn_state("normal")
        name = os.path.basename(res.out_path)
        self.status.set(f"스티커 간격 정돈 완료: {name}. 확인 후 '이대로 칼선 만들기'를 누르세요.")

        dialog = ctk.CTkToplevel(self)
        dialog.title("스티커 간격 정돈 결과 확인")
        try:
            dialog.configure(fg_color=BG_APP)
            dialog.transient(self)
        except Exception:  # noqa: BLE001
            pass
        wrap = ctk.CTkFrame(dialog, fg_color=BG_CARD, corner_radius=16, border_width=1, border_color=BORDER)
        wrap.pack(fill="both", expand=True, padx=14, pady=14)

        head = (f"스티커 {res.moved}개를 옮겼습니다." if res.moved
                else "옮길 스티커가 없습니다. 이미 2mm 이상 떨어져 있습니다.")
        ctk.CTkLabel(wrap, text=head, font=self.font_section, text_color=ACCENT, anchor="w", justify="left").pack(
            fill="x", padx=18, pady=(16, 8))

        pics = ctk.CTkFrame(wrap, fg_color="transparent")
        pics.pack(fill="x", padx=18)
        dialog._gap_imgs = []  # CTkImage 참조 유지(안 그러면 그림이 사라짐)
        for col, (label, png) in enumerate((("정돈 전 (원본)", before_png), ("정돈 후 (사본)", after_png))):
            box = ctk.CTkFrame(pics, fg_color="transparent")
            box.grid(row=0, column=col, padx=(0 if col == 0 else 10, 0), sticky="n")
            ctk.CTkLabel(box, text=label, font=self.font_body, anchor="w").pack(fill="x")
            img = self._gap_ctk_image(png)
            if img is not None:
                dialog._gap_imgs.append(img)
                ctk.CTkLabel(box, text="", image=img).pack()
            else:
                ctk.CTkLabel(box, text="(그림을 그리지 못했습니다)", font=self.font_caption,
                             width=PREVIEW_W, height=60).pack()

        lines = []
        if res.head:
            lines.append(res.head)
        lines.extend(res.lines)
        if res.nofit:
            lines.append(f"칸에 다 들어가지 않아 옮기지 않은 칸이 {res.nofit}개 있습니다. 사본에서 직접 확인해 주세요.")
        lines.append(f"사본: {name} (원본 옆에 저장, 원본은 그대로)")
        n_cells = len(res.cells_pt)
        if n_cells > 1:
            lines.append(f"칼선은 도안 규격 {n_cells}칸을 한 칸씩 순서대로 만듭니다(위 줄부터, 왼쪽부터).")
        self._add_dialog_lines(wrap, lines)

        def _accept():
            try:
                dialog.destroy()
            except Exception:  # noqa: BLE001
                pass
            self._open_path(res.out_path, tidy=res)

        def _cancel():
            try:
                dialog.destroy()
            except Exception:  # noqa: BLE001
                pass
            self.status.set(f"칼선은 만들지 않았습니다. 정돈한 사본은 저장돼 있습니다: {name}")

        self._btn_primary(wrap, "이대로 칼선 만들기", _accept).pack(fill="x", padx=18, pady=(12, 6))
        self._btn_secondary(wrap, "취소 (사본만 남기기)", _cancel).pack(fill="x", padx=18, pady=(0, 16))
        try:
            dialog.lift()
            dialog.focus_force()
            dialog.grab_set()
        except Exception:  # noqa: BLE001
            pass

    # ---- 3. 정돈 사본 불러오기 -> 칸마다 순서대로 칼선 ----------------------------------------
    def _gap_on_open_path(self, tidy):
        """파일을 열 때마다(찾아보기 포함) 부른다. 정돈 사본이 아니면 순서대로 모드를 끈다."""
        self._tidy_pending = tidy
        self._seq_cells_mode = False

    def _gap_after_ai_loaded(self, raster_path, grid_cells):
        res = self._tidy_pending
        self._tidy_pending = None
        if res is None:
            return
        if not grid_cells and res.cells_pt:
            try:
                from PIL import Image as _Img
                from core.gap_tidy import cells_pt_to_px

                with _Img.open(raster_path) as im:
                    size = im.size
                cells_px = cells_pt_to_px(res.cells_pt, getattr(self, "_ai_placement", None), size,
                                          dpi=getattr(self, "_source_raster_dpi", None) or 300.0)
                if cells_px:
                    self._real_grid_cells_px = cells_px
            except Exception:  # noqa: BLE001 -- 칸을 못 넣으면 예전처럼 시트 전체에서 자동 인식
                traceback.print_exc()
        n = len(self._real_grid_cells_px or [])
        self._seq_cells_mode = n > 1
        if n > 1:
            self.status.set(f"정돈한 사본을 불러왔습니다: 도안 규격 {n}칸. 한 칸씩 순서대로 칼선을 만듭니다.")
        else:
            self.status.set("정돈한 사본을 불러왔습니다. 칼선을 만듭니다.")
        self.after(300, self._auto_detect_and_add_all)

    def _run_auto_dispatch(self, path):
        """자동 인식 버튼의 작업 스레드. 정돈 사본(칸 여러 개)이면 칸마다 순서대로, 아니면 예전 그대로."""
        cells = list(self._real_grid_cells_px or [])
        if self._seq_cells_mode and len(cells) > 1:
            return self._run_auto_cells_in_order(path, cells)
        return self._run_auto_detect_and_add_all(path)

    def _run_auto_cells_in_order(self, path, cells):
        run_start = len(self._accumulated)
        added = n_total = 0
        errors: list = []
        suspicious: list = []
        try:
            for i, cell in enumerate(cells, start=1):
                self.after(0, self.status.set, f"칸 {i}/{len(cells)} 칼선 만드는 중...")
                self._real_grid_cells_px = [cell]
                try:
                    st = self._run_auto_detect_and_add_all(path, finish=False)
                except Exception as e:  # noqa: BLE001 -- 이 칸만 건너뛰고 다음 칸
                    traceback.print_exc()
                    errors.append(f"{i}번째 칸: {self._friendly_error_text(str(e))}")
                    continue
                if not st:
                    continue
                if st.get("fatal"):
                    errors.append(f"{i}번째 칸: {st['fatal']}")
                    continue
                added += st.get("added", 0)
                n_total += st.get("n_total", 0)
                suspicious.extend(st.get("suspicious", []))
                errors.extend(f"{i}번째 칸 - {e}" for e in st.get("errors", []))
        finally:
            self._real_grid_cells_px = list(cells)
            self._selection_px = None
            self._auto_precomputed = None
        self._auto_detect_all_boxes_px = list(cells)
        if added == 0 and not errors:
            self.after(0, self._on_auto_detect_none)
            return
        self._finish_auto_add(path, run_start, added, n_total, errors, suspicious)
