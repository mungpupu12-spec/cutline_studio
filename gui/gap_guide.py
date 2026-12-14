"""스티커 간격 안내 팝업 (2026-12-12, 멍푸: "간격 조정 안내 문구를 팝업으로 띄워서 내가 만든 일러스트 간격 조절 스크립트까지").

칼선을 만든 뒤 칼선끼리 2mm보다 가까운 곳이 있으면(core.cut_check) 안내 팝업을 한 번 띄운다.
팝업에서 '멍푸의 스티커 간격 조정 스크립트'(assets/gap_script/*.jsx, 설치 파일에 함께 들어 있음)를
원하는 폴더에 저장할 수 있다. 팝업이 안 떠도 프로그램 동작은 그대로다(실패해도 조용히 넘어간다).
"""
from __future__ import annotations

import os
import shutil
import traceback
from tkinter import filedialog

import customtkinter as ctk

SCRIPT_NAME = "멍푸의 스티커 간격 조정 스크립트.jsx"
MIN_GAP_MM = 2.0


class GapGuideMixin:
    def _gap_guide_script_path(self):
        from gui.app import _resource_dir

        return os.path.join(_resource_dir(), "assets", "gap_script", SCRIPT_NAME)

    def _maybe_show_gap_guide(self, combined):
        """칼선 생성 직후 부른다. 칼선 사이가 2mm보다 좁은 곳이 있으면 안내 팝업을 띄운다."""
        try:
            from core.alpha_cut import EXACT_NOTE

            # 2026-12-14 멍푸 '간격을 스크립트로 조정했는데 왜 오히려 가깝다는 거야': 투명 배경 무테 칼선은 그림 윤곽
            # 그대로라 칼선 사이 = 그림 사이다. 간격 스크립트로 이미 맞춘 그림을 다시 좁다고 하지 않는다.
            if any(EXACT_NOTE in (a or "") for a in (combined.adjustments or [])):
                return
        except Exception:  # noqa: BLE001
            pass
        try:
            from core.cut_check import check_cut_spacing

            report = check_cut_spacing(combined.offsets.get("cut"), combined.dpi, min_gap_mm=MIN_GAP_MM)
            n = len(report.get("too_close", []))
        except Exception:  # noqa: BLE001 -- 점검이 실패해도 작업은 계속한다
            traceback.print_exc()
            return
        if n <= 0:
            return
        self.after(500, self._show_gap_guide_dialog, n)

    def _show_gap_guide_dialog(self, n_close):
        from gui.app import ACCENT, APP_TITLE, BG_APP, BG_CARD, BORDER

        try:
            dialog = ctk.CTkToplevel(self)
            dialog.title(APP_TITLE)
            dialog.resizable(False, False)
            try:
                dialog.configure(fg_color=BG_APP)
                dialog.transient(self)
            except Exception:  # noqa: BLE001
                pass
            wrap = ctk.CTkFrame(dialog, fg_color=BG_CARD, corner_radius=16, border_width=1, border_color=BORDER)
            wrap.pack(fill="both", expand=True, padx=14, pady=14)

            ctk.CTkLabel(
                wrap, text=f"스티커 사이가 {MIN_GAP_MM:g}mm보다 가까운 곳이 {n_close}군데 있습니다.",
                font=self.font_section, text_color=ACCENT, anchor="w", justify="left", wraplength=380,
            ).pack(fill="x", padx=18, pady=(16, 8))

            lines = [
                f"간격이 {MIN_GAP_MM:g}mm보다 좁으면 스티커를 떼는 여백이 가늘어져서, 떼다가 끊어질 수 있습니다.",
                "일러스트레이터에서 '멍푸의 스티커 간격 조정 스크립트'로 간격을 다시 맞춘 뒤 칼선을 만드세요.",
                "스크립트는 파일 > 스크립트 > 기타 스크립트에서 .jsx 파일을 골라 실행합니다.",
                f"간격은 mm로 입력합니다. 기본값은 {MIN_GAP_MM:g}mm입니다.",
                "배치 방식(채우기 또는 압축)을 고르면 열려 있는 파일에 바로 적용됩니다.",
            ]
            self._add_dialog_lines(wrap, lines)

            def _save_script():
                src = self._gap_guide_script_path()
                if not os.path.isfile(src):
                    self._show_note_dialog(
                        "스크립트 파일을 찾지 못했습니다",
                        ["설치 파일에 스크립트가 들어 있지 않습니다. 멍푸에게 문의해 주세요."], kind="error")
                    return
                dest = filedialog.asksaveasfilename(
                    parent=dialog, title="간격 조정 스크립트 저장", defaultextension=".jsx",
                    initialfile=SCRIPT_NAME, filetypes=[("일러스트레이터 스크립트", "*.jsx")])
                if not dest:
                    return
                try:
                    shutil.copyfile(src, dest)
                except Exception as e:  # noqa: BLE001
                    self._show_note_dialog("저장하지 못했습니다", [str(e)], kind="error")
                    return
                self.status.set(f"간격 조정 스크립트를 저장했습니다: {dest}")

            def _close():
                try:
                    dialog.destroy()
                except Exception:  # noqa: BLE001
                    pass

            self._btn_primary(wrap, "간격 조정 스크립트 저장하기", _save_script).pack(fill="x", padx=18, pady=(12, 6))
            self._btn_secondary(wrap, "닫기", _close).pack(fill="x", padx=18, pady=(0, 16))
            try:
                dialog.lift()
                dialog.focus_force()
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            traceback.print_exc()
